"""旧系统视图：一个文件吃下全部路由，手写 SQLite 语句，逻辑散落在各分支里。

这是迁移题的「契约对照实现」，保留了旧系统的实现毛病：
- 预留按 lot id 顺序分配，不看有效期；
- 可用量把已过期批次也算进去；
- 幂等键只存在进程内字典里；
- 列表逐行查名称（N+1）；
- 时间戳原样拼 Z，不做时区换算。
新系统的行为口径以仓库根目录 TASK.md 为准。
"""
import json
import os
import sqlite3
from datetime import datetime, timezone

from django.http import HttpResponse

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "legacy.sqlite3")
_IDEM = {}

ACTIVE_SQL = "LOWER(status) IN ('reserved','open')"


def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def jresp(data, status=200):
    return HttpResponse(
        json.dumps(data, ensure_ascii=False),
        status=status, content_type="application/json; charset=utf-8")


def err(status, code, detail=None, **extra):
    body = {"error": code}
    if detail is not None:
        body["detail"] = detail
    body.update(extra)
    return jresp(body, status)


def invalid(fields):
    return jresp({"error": "validation_failed", "fields": fields}, 422)


def as_iso(value):
    """旧系统：Z 结尾原样返回；本地文本直接补 T/Z（不做换算，这是旧毛病）。"""
    if value is None:
        return None
    if value.endswith("Z"):
        return value
    return value.replace(" ", "T") + "Z"


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def int_arg(raw, default):
    if raw is None or raw == "":
        return default, True
    try:
        return int(raw), True
    except (TypeError, ValueError):
        return default, False


def parse_paging(request, max_page=1000000):
    fields = []
    raw_page = request.GET.get("page")
    raw_size = request.GET.get("page_size")
    page, page_ok = int_arg(raw_page, 1)
    size, size_ok = int_arg(raw_size, 20)
    if not page_ok or page < 1 or page > max_page:
        fields.append({"field": "page", "message": "必须为正整数"})
    if not size_ok or size < 1 or size > 100:
        fields.append({"field": "page_size", "message": "必须在 1 到 100 之间"})
    if fields:
        return None, None, fields
    return page, size, []


def not_found(request):
    return err(404, "not_found", "接口不存在")


def warehouses(request):
    if request.method != "GET":
        return err(405, "method_not_allowed")
    c = conn()
    rows = c.execute(
        "SELECT id, code, name, city FROM legacy_warehouses ORDER BY id").fetchall()
    c.close()
    return jresp({"items": [dict(r) for r in rows]})


def products(request):
    if request.method != "GET":
        return err(405, "method_not_allowed")
    page, size, fields = parse_paging(request)
    q_raw = request.GET.get("q", "")
    if len(q_raw) > 50:
        fields.append({"field": "q", "message": "最长 50 个字符"})
    if fields:
        return invalid(fields)
    q = q_raw.strip()
    c = conn()
    where = ""
    params = []
    if q:
        where = " WHERE sku LIKE ? OR name LIKE ?"
        like = "%" + q + "%"
        params = [like, like]
    total = c.execute("SELECT COUNT(*) FROM legacy_products" + where, params).fetchone()[0]
    rows = c.execute(
        "SELECT id, sku, name, category, unit FROM legacy_products" + where +
        " ORDER BY sku, id LIMIT ? OFFSET ?", params + [size, (page - 1) * size]).fetchall()
    c.close()
    return jresp({
        "items": [dict(r) for r in rows], "page": page, "page_size": size,
        "total": total, "total_pages": (total + size - 1) // size,
    })


def stock(request, sku):
    if request.method != "GET":
        return err(405, "method_not_allowed")
    wh = (request.GET.get("warehouse") or "").strip()
    c = conn()
    if not c.execute("SELECT 1 FROM legacy_products WHERE sku=?", (sku,)).fetchone():
        c.close()
        return err(404, "sku_not_found", "商品不存在")
    if not wh or not c.execute(
            "SELECT 1 FROM legacy_warehouses WHERE code=?", (wh,)).fetchone():
        c.close()
        return err(404, "warehouse_not_found", "仓库不存在")
    on_hand = c.execute(
        "SELECT COALESCE(SUM(qty_on_hand),0) FROM legacy_lots WHERE sku=? AND warehouse_code=?",
        (sku, wh)).fetchone()[0]
    reserved = c.execute(
        "SELECT COALESCE(SUM(a.qty),0) FROM legacy_reservation_lots a "
        "JOIN legacy_reservations r ON r.id=a.reservation_id "
        "JOIN legacy_lots l ON l.lot_code=a.lot_code "
        "WHERE l.sku=? AND l.warehouse_code=? AND " + ACTIVE_SQL.replace("status", "r.status"),
        (sku, wh)).fetchone()[0]
    c.close()
    return jresp({
        "sku": sku, "warehouse": wh, "on_hand": on_hand, "reserved": reserved,
        "available": on_hand - reserved,
    })


def reserve_row(c, rid):
    return c.execute("SELECT * FROM legacy_reservations WHERE id=?", (rid,)).fetchone()


def reservations(request):
    if request.method != "POST":
        return err(405, "method_not_allowed")
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return invalid([{"field": "body", "message": "必须是合法 JSON"}])
    if not isinstance(body, dict):
        return invalid([{"field": "body", "message": "必须是 JSON 对象"}])
    fields = []
    sku = body.get("sku")
    wh = body.get("warehouse")
    qty = body.get("qty")
    idem = body.get("idem_key")
    if not isinstance(sku, str) or not sku.strip():
        fields.append({"field": "sku", "message": "此字段必填"})
    if not isinstance(wh, str) or not wh.strip():
        fields.append({"field": "warehouse", "message": "此字段必填"})
    if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
        fields.append({"field": "qty", "message": "必须为正整数"})
    if idem is not None:
        if not isinstance(idem, str) or not (1 <= len(idem) <= 64):
            fields.append({"field": "idem_key", "message": "必须为非空字符串，最长 64 个字符"})
    if fields:
        return invalid(fields)
    sku = sku.strip()
    wh = wh.strip()
    c = conn()
    if not c.execute("SELECT 1 FROM legacy_products WHERE sku=?", (sku,)).fetchone():
        c.close()
        return err(404, "sku_not_found", "商品不存在")
    if not c.execute("SELECT 1 FROM legacy_warehouses WHERE code=?", (wh,)).fetchone():
        c.close()
        return err(404, "warehouse_not_found", "仓库不存在")
    if idem is not None and idem in _IDEM:
        r = reserve_row(c, _IDEM[idem])
        c.close()
        if r is None:
            return err(404, "reservation_not_found", "预留不存在")
        return jresp({
            "id": r["id"], "order_no": r["order_no"], "sku": r["sku"],
            "warehouse": r["warehouse_code"], "qty": r["qty"], "status": r["status"],
            "created_at": as_iso(r["created_at"]),
        })
    lots = c.execute(
        "SELECT id, lot_code, qty_on_hand FROM legacy_lots WHERE sku=? AND warehouse_code=? "
        "ORDER BY id", (sku, wh)).fetchall()
    available = 0
    alloc = []
    for lot in lots:
        used = c.execute(
            "SELECT COALESCE(SUM(a.qty),0) FROM legacy_reservation_lots a "
            "JOIN legacy_reservations r ON r.id=a.reservation_id "
            "WHERE a.lot_code=? AND " + ACTIVE_SQL.replace("status", "r.status"),
            (lot["lot_code"],)).fetchone()[0]
        remain = lot["qty_on_hand"] - used
        available += max(remain, 0)
    if qty > available:
        c.close()
        return err(409, "insufficient_stock", "库存不足", available=available)
    need = qty
    for lot in lots:
        if need <= 0:
            break
        used = c.execute(
            "SELECT COALESCE(SUM(a.qty),0) FROM legacy_reservation_lots a "
            "JOIN legacy_reservations r ON r.id=a.reservation_id "
            "WHERE a.lot_code=? AND " + ACTIVE_SQL.replace("status", "r.status"),
            (lot["lot_code"],)).fetchone()[0]
        remain = lot["qty_on_hand"] - used
        if remain <= 0:
            continue
        take = min(remain, need)
        alloc.append((lot["lot_code"], take))
        need -= take
    nid = c.execute("SELECT COALESCE(MAX(id),0)+1 FROM legacy_reservations").fetchone()[0]
    now = now_iso()
    order_no = "RSV-%06d" % nid
    c.execute(
        "INSERT INTO legacy_reservations VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (nid, order_no, idem, sku, wh, qty, "reserved", now, now, None, None))
    for lot_code, take in alloc:
        c.execute(
            "INSERT INTO legacy_reservation_lots (reservation_id, lot_code, qty) VALUES (?,?,?)",
            (nid, lot_code, take))
    c.commit()
    c.close()
    if idem is not None:
        _IDEM[idem] = nid
    return jresp({
        "id": nid, "order_no": order_no, "sku": sku, "warehouse": wh, "qty": qty,
        "status": "reserved", "created_at": now,
    }, 201)


def reservation_detail(request, rid):
    if request.method != "GET":
        return err(405, "method_not_allowed")
    try:
        int(rid)
    except ValueError:
        return err(404, "reservation_not_found", "预留不存在")
    c = conn()
    r = reserve_row(c, int(rid))
    c.close()
    if r is None:
        return err(404, "reservation_not_found", "预留不存在")
    return jresp({
        "id": r["id"], "order_no": r["order_no"], "sku": r["sku"],
        "warehouse": r["warehouse_code"], "qty": r["qty"], "status": r["status"],
        "idem_key": r["idem_key"], "created_at": as_iso(r["created_at"]),
        "updated_at": as_iso(r["updated_at"]), "released_at": as_iso(r["released_at"]),
        "picked_at": as_iso(r["picked_at"]),
    })


def _rid(request, rid):
    try:
        return int(rid)
    except ValueError:
        return None


def release(request, rid):
    if request.method != "POST":
        return err(405, "method_not_allowed")
    i = _rid(request, rid)
    c = conn()
    r = reserve_row(c, i) if i is not None else None
    if r is None:
        c.close()
        return err(404, "reservation_not_found", "预留不存在")
    if r["status"] == "picked":
        c.close()
        return err(409, "already_picked", "预留已出库")
    if r["status"] == "released":
        c.close()
        return jresp({
            "id": r["id"], "order_no": r["order_no"], "status": "released",
            "released_at": as_iso(r["released_at"]),
        })
    now = now_iso()
    c.execute("UPDATE legacy_reservations SET status='released', released_at=?, updated_at=? "
              "WHERE id=?", (now, now, i))
    c.commit()
    c.close()
    return jresp({"id": i, "order_no": r["order_no"], "status": "released", "released_at": now})


def pick(request, rid):
    if request.method != "POST":
        return err(405, "method_not_allowed")
    i = _rid(request, rid)
    c = conn()
    r = reserve_row(c, i) if i is not None else None
    if r is None:
        c.close()
        return err(404, "reservation_not_found", "预留不存在")
    if r["status"] == "released":
        c.close()
        return err(409, "already_released", "预留已释放")
    if r["status"] == "picked":
        c.close()
        return err(409, "already_picked", "预留已出库")
    allocs = c.execute(
        "SELECT a.lot_code, a.qty, l.id AS lot_id FROM legacy_reservation_lots a "
        "JOIN legacy_lots l ON l.lot_code=a.lot_code AND l.sku=? AND l.warehouse_code=? "
        "WHERE a.reservation_id=? ORDER BY l.id", (r["sku"], r["warehouse_code"], i)).fetchall()
    now = now_iso()
    for a in allocs:
        c.execute("UPDATE legacy_lots SET qty_on_hand=qty_on_hand-? WHERE id=?",
                  (a["qty"], a["lot_id"]))
        c.execute(
            "INSERT INTO legacy_ledger (kind, sku, warehouse_code, lot_code, delta, ref_no, created_at) "
            "VALUES ('pick',?,?,?,?,?,?)",
            (r["sku"], r["warehouse_code"], a["lot_code"], -a["qty"], r["order_no"], now))
    c.execute("UPDATE legacy_reservations SET status='picked', picked_at=?, updated_at=? WHERE id=?",
              (now, now, i))
    c.commit()
    c.close()
    return jresp({
        "id": i, "order_no": r["order_no"], "status": "picked",
        "picked_at": now, "qty": r["qty"],
    })


def ledger(request):
    if request.method != "GET":
        return err(405, "method_not_allowed")
    page, size, fields = parse_paging(request)
    kind = request.GET.get("kind")
    if kind is not None and kind not in ("inbound", "pick"):
        fields.append({"field": "kind", "message": "必须是 inbound 或 pick"})
    if fields:
        return invalid(fields)
    sku = (request.GET.get("sku") or "").strip()
    wh = (request.GET.get("warehouse") or "").strip()
    where = " WHERE 1=1"
    params = []
    if sku:
        where += " AND l.sku=?"
        params.append(sku)
    if wh:
        where += " AND l.warehouse_code=?"
        params.append(wh)
    if kind:
        where += " AND l.kind=?"
        params.append(kind)
    c = conn()
    total = c.execute("SELECT COUNT(*) FROM legacy_ledger l" + where, params).fetchone()[0]
    rows = c.execute(
        "SELECT l.* FROM legacy_ledger l" + where +
        " ORDER BY l.created_at DESC, l.id DESC LIMIT ? OFFSET ?",
        params + [size, (page - 1) * size]).fetchall()
    items = []
    for r in rows:
        p = c.execute("SELECT name FROM legacy_products WHERE sku=?", (r["sku"],)).fetchone()
        w = c.execute(
            "SELECT name FROM legacy_warehouses WHERE code=?", (r["warehouse_code"],)).fetchone()
        items.append({
            "id": r["id"], "kind": r["kind"], "sku": r["sku"],
            "warehouse": r["warehouse_code"], "lot_code": r["lot_code"],
            "delta": r["delta"], "ref_no": r["ref_no"],
            "created_at": as_iso(r["created_at"]),
            "product_name": p["name"] if p else None,
            "warehouse_name": w["name"] if w else None,
        })
    c.close()
    return jresp({
        "items": items, "page": page, "page_size": size, "total": total,
        "total_pages": (total + size - 1) // size,
    })
