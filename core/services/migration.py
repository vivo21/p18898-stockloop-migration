"""旧 SQLite -> 新 PostgreSQL 数据迁移（参考解）。

规则（TASK.md §4）：乱序编码先 trim + 大写；重复自然键保留最早（id 最小）的一行，
其余计入 duplicates_collapsed；坏数据按原因计入 quarantined 且不落库；
旧库无时区时间按 Asia/Shanghai 解析后存 UTC；旧预留按状态归一化，
只为 status=reserved 的预留重建 reservation_lots，并据此重算 lots.qty_reserved。

并发（alt-ref）：事务开始对 migration_runs 加 ACCESS EXCLUSIVE 表锁；第二个进程
等锁结束后看到已有 up 记录，直接返回 already_up。写入走 cursor.executemany 裸 SQL。
"""
import json
import sqlite3
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone as dj_timezone

from core.models import (
    Lot, MigrationRun, Product, Reservation, ReservationLot, StockLedger, Warehouse)

SHANGHAI = ZoneInfo("Asia/Shanghai")
MIGRATION_LOCK_KEY = 1889801
TABLES = ("warehouses", "products", "lots", "reservations", "reservation_lots", "ledger")


def normalize_code(value):
    return (value or "").strip().upper()


def parse_legacy_ts(value):
    """旧库时间文本 -> aware UTC datetime。

    带 Z 的按 UTC；不带时区的是上海本地时间（旧系统部署时区），转成 UTC。
    """
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        dt = datetime.fromisoformat(text[:-1] + "+00:00")
    else:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=SHANGHAI)
    return dt.astimezone(timezone.utc)


def _read_legacy(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return {
            table: [dict(row) for row in conn.execute(
                "SELECT * FROM legacy_%s ORDER BY id" % table)]
            for table in TABLES
        }
    finally:
        conn.close()


def build_plan(data):
    """把旧库行分类成：可导入的实体、重复折叠计数、隔离计数。"""
    dup = {t: 0 for t in ("warehouses", "products", "lots", "reservations", "ledger")}
    quarantined = {}

    def quarantine(table, reason):
        bucket = quarantined.setdefault(table, {})
        bucket[reason] = bucket.get(reason, 0) + 1

    warehouses, wh_seen = [], set()
    for row in data["warehouses"]:
        code = normalize_code(row["code"])
        if not code:
            quarantine("warehouses", "blank_code")
            continue
        if code in wh_seen:
            dup["warehouses"] += 1
            continue
        wh_seen.add(code)
        warehouses.append({
            "id": row["id"], "code": code, "name": row["name"],
            "city": row["city"]})

    products, sku_seen = [], set()
    for row in data["products"]:
        sku = normalize_code(row["sku"])
        if not sku:
            quarantine("products", "blank_sku")
            continue
        if sku in sku_seen:
            dup["products"] += 1
            continue
        sku_seen.add(sku)
        products.append({
            "id": row["id"], "sku": sku, "name": row["name"],
            "category": row["category"], "unit": row["unit"]})

    lots, lot_index, lot_seen = [], {}, set()
    for row in data["lots"]:
        lot_code = (row["lot_code"] or "").strip()
        sku = normalize_code(row["sku"])
        wh = normalize_code(row["warehouse_code"])
        qty = row["qty_on_hand"]
        if not lot_code:
            quarantine("lots", "blank_lot_code")
            continue
        if sku not in sku_seen:
            quarantine("lots", "unknown_sku")
            continue
        if wh not in wh_seen:
            quarantine("lots", "unknown_warehouse")
            continue
        if qty is None or qty <= 0:
            quarantine("lots", "invalid_qty")
            continue
        key = (lot_code, sku, wh)
        if key in lot_seen:
            dup["lots"] += 1
            continue
        lot_seen.add(key)
        record = {
            "id": row["id"], "lot_code": lot_code, "sku": sku,
            "warehouse_code": wh, "qty_on_hand": qty, "qty_reserved": 0,
            "expires_at": parse_legacy_ts(row["expires_at"]),
            "received_at": parse_legacy_ts(row["received_at"])}
        lots.append(record)
        lot_index[key] = record

    reservations, res_index = [], {}
    order_seen, idem_seen = set(), set()
    for row in data["reservations"]:
        qty = row["qty"]
        sku = normalize_code(row["sku"])
        wh = normalize_code(row["warehouse_code"])
        raw_status = (row["status"] or "").strip().lower()
        if qty is None or qty <= 0:
            quarantine("reservations", "invalid_qty")
            continue
        if sku not in sku_seen:
            quarantine("reservations", "unknown_sku")
            continue
        if wh not in wh_seen:
            quarantine("reservations", "unknown_warehouse")
            continue
        if raw_status in ("open", "reserved"):
            status = "reserved"
        elif raw_status in ("released", "cancelled"):
            status = "released"
        elif raw_status == "picked":
            status = "picked"
        else:
            quarantine("reservations", "unknown_status")
            continue
        order_no = (row["order_no"] or "").strip()
        idem = row["idem_key"]
        if idem is not None:
            idem = str(idem).strip() or None
        if not order_no or order_no in order_seen:
            dup["reservations"] += 1
            continue
        if idem is not None and idem in idem_seen:
            dup["reservations"] += 1
            continue
        order_seen.add(order_no)
        if idem is not None:
            idem_seen.add(idem)
        record = {
            "id": row["id"], "order_no": order_no, "idem_key": idem, "sku": sku,
            "warehouse_code": wh, "qty": qty, "status": status,
            "created_at": parse_legacy_ts(row["created_at"]),
            "updated_at": parse_legacy_ts(row["updated_at"]),
            "released_at": parse_legacy_ts(row["released_at"]),
            "picked_at": parse_legacy_ts(row["picked_at"])}
        reservations.append(record)
        res_index[row["id"]] = record

    alloc_map, reserved_by_lot, skipped_inactive = {}, {}, 0
    for row in data["reservation_lots"]:
        reservation = res_index.get(row["reservation_id"])
        if reservation is None:
            quarantine("reservation_lots", "orphan_reservation")
            continue
        qty = row["qty"]
        if qty is None or qty <= 0:
            quarantine("reservation_lots", "invalid_qty")
            continue
        if reservation["status"] != "reserved":
            skipped_inactive += 1
            continue
        lot_code = (row["lot_code"] or "").strip()
        lot = lot_index.get((lot_code, reservation["sku"], reservation["warehouse_code"]))
        if lot is None:
            quarantine("reservation_lots", "unknown_lot")
            continue
        key = (reservation["id"], lot["id"])
        alloc_map[key] = alloc_map.get(key, 0) + qty
        reserved_by_lot[lot["id"]] = reserved_by_lot.get(lot["id"], 0) + qty
    for lot in lots:
        lot["qty_reserved"] = reserved_by_lot.get(lot["id"], 0)

    ledger, ledger_seen = [], set()
    for row in data["ledger"]:
        sku = normalize_code(row["sku"])
        wh = normalize_code(row["warehouse_code"])
        kind = (row["kind"] or "").strip()
        delta = row["delta"]
        lot_code = (row["lot_code"] or "").strip()
        ref_no = (row["ref_no"] or "").strip()
        created = parse_legacy_ts(row["created_at"])
        if sku not in sku_seen:
            quarantine("ledger", "unknown_sku")
            continue
        if wh not in wh_seen:
            quarantine("ledger", "unknown_warehouse")
            continue
        if kind not in ("inbound", "pick"):
            quarantine("ledger", "invalid_kind")
            continue
        if delta is None or (kind == "inbound" and delta <= 0) or (kind == "pick" and delta >= 0):
            quarantine("ledger", "invalid_delta")
            continue
        key = (kind, sku, wh, lot_code, delta, ref_no, created)
        if key in ledger_seen:
            dup["ledger"] += 1
            continue
        ledger_seen.add(key)
        ledger.append({
            "id": row["id"], "kind": kind, "sku": sku, "warehouse_code": wh,
            "lot_code": lot_code, "delta": delta, "ref_no": ref_no,
            "created_at": created})

    return {
        "warehouses": warehouses, "products": products, "lots": lots,
        "reservations": reservations, "alloc_map": alloc_map, "ledger": ledger,
        "duplicates": {k: v for k, v in dup.items() if v},
        "quarantined": quarantined,
        "skipped_inactive": skipped_inactive,
    }


def run_migration():
    """执行迁移；已迁移时返回 {"status": "already_up"}，否则返回完整报告。"""
    legacy_path = settings.STOCKLOOP_LEGACY_DB
    data = _read_legacy(legacy_path)
    source_rows = {table: len(data[table]) for table in TABLES}
    started_at = dj_timezone.now()

    with transaction.atomic():
        with connection.cursor() as cur:
            # alt-ref 的并发方案：对 migration_runs 加表级排他锁，
            # 第二个进程等锁结束后看到已有的 up 记录，走 already_up。
            cur.execute("LOCK TABLE migration_runs IN ACCESS EXCLUSIVE MODE")
        if MigrationRun.objects.filter(direction="up").exists():
            return {"status": "already_up"}

        plan = build_plan(data)
        with connection.cursor() as cur:
            cur.executemany(
                "INSERT INTO warehouses (id, code, name, city) VALUES (%s, %s, %s, %s)",
                [(w["id"], w["code"], w["name"], w["city"])
                 for w in plan["warehouses"]])
            cur.executemany(
                "INSERT INTO products (id, sku, name, category, unit) "
                "VALUES (%s, %s, %s, %s, %s)",
                [(p["id"], p["sku"], p["name"], p["category"], p["unit"])
                 for p in plan["products"]])
            cur.executemany(
                "INSERT INTO lots (id, lot_code, sku, warehouse_code, qty_on_hand, "
                "qty_reserved, expires_at, received_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [(l["id"], l["lot_code"], l["sku"], l["warehouse_code"],
                  l["qty_on_hand"], l["qty_reserved"], l["expires_at"],
                  l["received_at"]) for l in plan["lots"]])
            cur.executemany(
                "INSERT INTO reservations (id, order_no, idem_key, sku, warehouse_code, "
                "qty, status, created_at, updated_at, released_at, picked_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [(r["id"], r["order_no"], r["idem_key"], r["sku"],
                  r["warehouse_code"], r["qty"], r["status"], r["created_at"],
                  r["updated_at"], r["released_at"], r["picked_at"])
                 for r in plan["reservations"]])
            cur.executemany(
                "INSERT INTO reservation_lots (reservation_id, lot_id, qty) "
                "VALUES (%s, %s, %s)",
                [(reservation_id, lot_id, qty)
                 for (reservation_id, lot_id), qty in plan["alloc_map"].items()])
            cur.executemany(
                "INSERT INTO ledger (id, kind, sku, warehouse_code, lot_code, delta, "
                "ref_no, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [(l["id"], l["kind"], l["sku"], l["warehouse_code"], l["lot_code"],
                  l["delta"], l["ref_no"], l["created_at"]) for l in plan["ledger"]])
            cur.execute(
                "SELECT setval(pg_get_serial_sequence('reservations','id'), "
                "(SELECT COALESCE(MAX(id), 0) FROM reservations))")
            cur.execute(
                "SELECT setval(pg_get_serial_sequence('ledger','id'), "
                "(SELECT COALESCE(MAX(id), 0) FROM ledger))")

        report = {
            "status": "up",
            "source_rows": source_rows,
            "imported": {
                "warehouses": len(plan["warehouses"]),
                "products": len(plan["products"]),
                "lots": len(plan["lots"]),
                "reservations": len(plan["reservations"]),
                "reservation_lots": len(plan["alloc_map"]),
                "ledger": len(plan["ledger"]),
            },
            "duplicates_collapsed": plan["duplicates"],
            "quarantined": plan["quarantined"],
            "skipped_inactive_allocations": plan["skipped_inactive"],
        }
        finished_at = dj_timezone.now()
        MigrationRun.objects.create(
            direction="up", report=report, started_at=started_at,
            finished_at=finished_at)
        return report


def render_report(report):
    return json.dumps(report, ensure_ascii=False, sort_keys=True)
