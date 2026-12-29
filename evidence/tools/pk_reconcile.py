"""迁移行数与主键对平：旧 SQLite 主键 vs 新 PostgreSQL 主键（全量，逐 id）。

用法（在分支/参考解的仓库根目录运行，先完成一次干净的 seed + migrate + migrate_legacy）：
  .venv/Scripts/python.exe evidence/tools/pk_reconcile.py \
      --legacy legacy/legacy.sqlite3 --label solution-ref

检查项（五张保留主键的表）：
  1) 新表 id 集合是旧表 id 集合的子集（不得凭空造 id）；
  2) 对全部交集 id，逐行核对自然键/业务键未被改绑（warehouse code、product sku、
     lot 的 (lot_code, sku, warehouse)、reservation 的 order_no/idem_key、ledger 的
     (kind, sku, warehouse, lot_code, ref_no, delta)）；
  3) 打印旧→新行数与丢失的旧 id，供与迁移报告 source_rows/imported 对平；
  4) reservation_lots 按 TASK.md §12.4 是重建表（新自增 id，非保留旧主键），只做引用完整性核对。

退出码 0 表示全部通过；任一失败 exit 1。
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row

DB = {
    "host": os.environ.get("STOCKLOOP_DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("STOCKLOOP_DB_PORT", "5433")),
    "user": os.environ.get("STOCKLOOP_DB_USER", "postgres"),
    "password": os.environ.get("STOCKLOOP_DB_PASSWORD", "clawhunt123"),
    "dbname": os.environ.get("STOCKLOOP_DB_NAME", "stockloop"),
}


def norm(value):
    return (value or "").strip().upper()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def key_map_check(table, new):
    """Return a normalized business key for the table; used to detect id re-binding."""
    if table == "warehouses":
        return (norm(new.get("code")),)
    if table == "products":
        return (norm(new.get("sku")),)
    if table == "lots":
        return ((new.get("lot_code") or "").strip(), norm(new.get("sku")),
                norm(new.get("warehouse_code")))
    if table == "reservations":
        idem = new.get("idem_key")
        idem = None if idem is None else str(idem).strip()
        return ((new.get("order_no") or "").strip(), idem, norm(new.get("sku")),
                norm(new.get("warehouse_code")))
    if table == "ledger":
        return ((new.get("kind") or "").strip(), norm(new.get("sku")),
                norm(new.get("warehouse_code")), (new.get("lot_code") or "").strip(),
                (new.get("ref_no") or "").strip(), new.get("delta"))
    raise ValueError(table)


def old_key(table, row):
    """Expected normalized key computed from the legacy row."""
    if table == "warehouses":
        return (norm(row.get("code")),)
    if table == "products":
        return (norm(row.get("sku")),)
    if table == "lots":
        return ((row.get("lot_code") or "").strip(), norm(row.get("sku")),
                norm(row.get("warehouse_code")))
    if table == "reservations":
        idem = row.get("idem_key")
        idem = None if idem is None else (str(idem).strip() or None)
        return ((row.get("order_no") or "").strip(), idem, norm(row.get("sku")),
                norm(row.get("warehouse_code")))
    if table == "ledger":
        return ((row.get("kind") or "").strip(), norm(row.get("sku")),
                norm(row.get("warehouse_code")), (row.get("lot_code") or "").strip(),
                (row.get("ref_no") or "").strip(), row.get("delta"))
    raise ValueError(table)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--legacy", default=os.path.join("legacy", "legacy.sqlite3"))
    ap.add_argument("--label", default="solution-ref")
    ap.add_argument("--out", default=None, help="write report to this file as well as stdout")
    args = ap.parse_args()

    lines = []

    def emit(text=""):
        print(text)
        lines.append(text)

    emit("# 迁移行数与主键对平报告")
    emit("label: %s" % args.label)
    emit("generated_at_utc: %s" % datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    emit("python: %s" % sys.version.split()[0])
    emit("legacy_sqlite: %s" % os.path.abspath(args.legacy))
    emit("legacy_sqlite_sha256: %s" % sha256_file(args.legacy))
    emit("postgres: %s:%s/%s" % (DB["host"], DB["port"], DB["dbname"]))
    emit()

    old_conn = sqlite3.connect(args.legacy)
    old_conn.row_factory = sqlite3.Row
    pg_conn = psycopg.connect(host=DB["host"], port=DB["port"], user=DB["user"],
                              password=DB["password"], dbname=DB["dbname"], autocommit=True)

    failures = []
    total_lost = {}
    total_new_not_old = 0
    total_key_mismatch = 0
    tables = [
        ("warehouses", "legacy_warehouses", "warehouses"),
        ("products", "legacy_products", "products"),
        ("lots", "legacy_lots", "lots"),
        ("reservations", "legacy_reservations", "reservations"),
        ("ledger", "legacy_ledger", "ledger"),
    ]

    with pg_conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT version() AS v")
        emit("postgres_version: %s" % cur.fetchone()["v"].split(",")[0])
        emit()

        # 迁移报告（若存在），用于与旧→新实际行数对平
        cur.execute("SELECT report FROM migration_runs WHERE direction='up' ORDER BY id DESC LIMIT 1")
        row = cur.fetchone()
        report = row["report"] if row else None
        if isinstance(report, str):
            report = json.loads(report)
        emit("## 1. 行数对平（旧库实际行数 vs 新表实际行数 vs 迁移报告）")
        emit("table            old_rows  new_rows  lost_ids  report_source  report_imported")
        for table, legacy_table, pg_table in tables:
            old_rows = [dict(r) for r in old_conn.execute(
                "SELECT * FROM %s ORDER BY id" % legacy_table)]
            cur.execute("SELECT * FROM %s" % pg_table)
            new_rows = [dict(r) for r in cur.fetchall()]
            old_ids = {r["id"]: r for r in old_rows}
            new_ids = {r["id"]: r for r in new_rows}
            extra = sorted(set(new_ids) - set(old_ids))
            lost = sorted(set(old_ids) - set(new_ids))
            total_new_not_old += len(extra)
            total_lost[table] = lost
            src_n = (report or {}).get("source_rows", {}).get(table)
            imp_n = (report or {}).get("imported", {}).get(table)
            emit("%-15s  %-8d  %-8d  %-8d  %-13s  %s" % (
                table, len(old_ids), len(new_ids), len(lost), str(src_n), str(imp_n)))
            if len(old_ids) != src_n:
                failures.append("%s: old rows %d != report source_rows %s" % (table, len(old_ids), src_n))
            if len(new_ids) != imp_n:
                failures.append("%s: new rows %d != report imported %s" % (table, len(new_ids), imp_n))
            if extra:
                failures.append("%s: new ids not in legacy: %s" % (table, extra[:10]))
            if lost:
                emit("  lost_old_ids(%d): %s%s" % (
                    len(lost), lost[:40], " ..." if len(lost) > 40 else ""))
            emit("  old_ids_preserved: %d / %d; new_ids_not_in_old: %s" % (
                len(set(new_ids) & set(old_ids)), len(new_ids), extra or "none"))

        emit()
        emit("## 2. 主键对平：同 id 的自然键/业务键逐行核对")
        for table, legacy_table, pg_table in tables:
            old_rows = {r["id"]: dict(r) for r in old_conn.execute(
                "SELECT * FROM %s ORDER BY id" % legacy_table)}
            cur.execute("SELECT * FROM %s" % pg_table)
            new_rows = {r["id"]: dict(r) for r in cur.fetchall()}
            mism = []
            for rid in sorted(set(old_rows) & set(new_rows)):
                o = old_rows[rid]
                n = new_rows[rid]
                if old_key(table, o) != key_map_check(table, n):
                    mism.append((rid, old_key(table, o), key_map_check(table, n)))
            total_key_mismatch += len(mism)
            emit("%-15s  same_id_rows=%-6d  key_mismatches=%d" % (
                table, len(set(old_rows) & set(new_rows)), len(mism)))
            for m in mism[:10]:
                emit("  MISMATCH id=%s old=%r new=%r" % m)
            if mism:
                failures.append("%s: %d key mismatches" % (table, len(mism)))

        emit()
        emit("## 3. 派生/重建表 reservation_lots（TASK.md §12.4：新自增 id，不保留旧主键）")
        old_alloc_n = old_conn.execute("SELECT count(*) FROM legacy_reservation_lots").fetchone()[0]
        cur.execute("SELECT count(*) AS c FROM reservation_lots")
        new_alloc_n = cur.fetchone()["c"]
        emit("legacy_reservation_lots_rows: %d" % old_alloc_n)
        emit("new_reservation_lots_rows: %d (report imported=%s)" % (
            new_alloc_n, (report or {}).get("imported", {}).get("reservation_lots")))
        cur.execute("SELECT count(*) AS c FROM reservation_lots a "
                    "LEFT JOIN reservations r ON r.id=a.reservation_id "
                    "LEFT JOIN lots l ON l.id=a.lot_id "
                    "WHERE r.id IS NULL OR l.id IS NULL")
        orphan = cur.fetchone()["c"]
        emit("orphan_rows(reservation_id/lot_id missing): %d" % orphan)
        if orphan:
            failures.append("reservation_lots: %d orphan rows" % orphan)
        if new_alloc_n != (report or {}).get("imported", {}).get("reservation_lots"):
            failures.append("reservation_lots: new rows != report imported")

    pg_conn.close()
    old_conn.close()

    emit()
    emit("## 4. 结论")
    emit("lost_old_ids_total: %d (quarantined + duplicates_collapsed, by table above)" % (
        sum(len(v) for v in total_lost.values())))
    emit("new_ids_not_in_legacy_total: %d" % total_new_not_old)
    emit("key_mismatch_total: %d" % total_key_mismatch)
    emit("failures: %d" % len(failures))
    for f in failures:
        emit("FAIL %s" % f)
    emit("RESULT: %s" % ("PASS" if not failures else "FAIL"))

    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")

    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
