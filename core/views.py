"""stockloop 新系统初始实现（main 基线）：一个文件吃下全部接口的胖视图。

已知缺陷（编号 D1-D6，与 TASK.md §3 对应）：
- D1 预留无事务、无行锁：先读可用量再写 qty_reserved，并发下超卖；
- D2 幂等键只在进程内字典 _IDEM 里，进程重启/多实例即失效，也不校验载荷冲突；
- D3 释放只改预留状态，不归还 lot.qty_reserved（预约名额泄漏）；
- D4 可用量与分配都把已过期批次算进去，且按 lot.id 而不是最早到期优先；
- D5 数据迁移只导入主数据，且把本地无时区时间当作 UTC；
- D6 /ledger 逐行查商品名与仓库名（N+1）。
"""
import json
import uuid
from datetime import datetime, timezone

from django.db.models import Q, Sum
from django.http import HttpResponse

from .models import (
    Lot, Product, Reservation, ReservationLot, StockLedger, Warehouse)

_IDEM = {}

ERROR_DETAILS = {
    "sku_not_found": "商品不存在",
    "warehouse_not_found": "仓库不存在",
    "reservation_not_found": "预留不存在",
    "idem_conflict": "幂等键已被不同请求使用",
    "already_released": "预留已释放",
    "already_picked": "预留已出库",
}


def jresp(data, status=200):
    return HttpResponse(
        json.dumps(data, ensure_ascii=False),
        status=status, content_type="application/json; charset=utf-8")


def err(status, code, **extra):
    body = {"error": code}
    if code in ERROR_DETAILS:
        body["detail"] = ERROR_DETAILS[code]
    body.update(extra)
    return jresp(body, status)


def invalid(fields):
    return jresp({"error": "validation_failed", "fields": fields}, 422)


def iso(dt):
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_int(raw, default):
    if raw is None or raw == "":
        return default, True
    try:
        return int(raw), True
    except (TypeError, ValueError):
        return default, False


def parse_paging(request):
    fields = []
    page, page_ok = parse_int(request.GET.get("page"), 1)
    size, size_ok = parse_int(request.GET.get("page_size"), 20)
    if not page_ok or page < 1 or page > 1000000:
        fields.append({"field": "page", "message": "必须为正整数"})
    if not size_ok or size < 1 or size > 100:
        fields.append({"field": "page_size", "message": "必须在 1 到 100 之间"})
    if fields:
        return None, None, fields
    return page, size, []


def decode_body(request):
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return None, [{"field": "body", "message": "必须是合法 JSON"}]
    if not isinstance(body, dict):
        return None, [{"field": "body", "message": "必须是 JSON 对象"}]
    return body, []


def not_found(request):
    return jresp({"error": "not_found", "detail": "接口不存在"}, 404)


def warehouses(request):
    if request.method != "GET":
        return err(405, "method_not_allowed")
    items = list(Warehouse.objects.order_by("id").values("id", "code", "name", "city"))
    return jresp({"items": items})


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
    qs = Product.objects.all()
    if q:
        qs = qs.filter(Q(sku__icontains=q) | Q(name__icontains=q))
    total = qs.count()
    rows = qs.order_by("sku", "id")[(page - 1) * size: page * size]
    items = list(rows.values("id", "sku", "name", "category", "unit"))
    return jresp({
        "items": items, "page": page, "page_size": size, "total": total,
        "total_pages": (total + size - 1) // size,
    })


def stock(request, sku):
    if request.method != "GET":
        return err(405, "method_not_allowed")
    wh = (request.GET.get("warehouse") or "").strip()
    if not Product.objects.filter(sku=sku).exists():
        return err(404, "sku_not_found")
    if not wh or not Warehouse.objects.filter(code=wh).exists():
        return err(404, "warehouse_not_found")
    agg = Lot.objects.filter(sku=sku, warehouse_code=wh).aggregate(
        on_hand=Sum("qty_on_hand"), reserved=Sum("qty_reserved"))
    on_hand = agg["on_hand"] or 0
    reserved = agg["reserved"] or 0
    # D4：把过期批次也计入可用量
    return jresp({
        "sku": sku, "warehouse": wh, "on_hand": on_hand,
        "reserved": reserved, "available": on_hand - reserved,
    })


def _creation_payload(r):
    return {
        "id": r.id, "order_no": r.order_no, "sku": r.sku,
        "warehouse": r.warehouse_code, "qty": r.qty, "status": r.status,
        "created_at": iso(r.created_at),
    }


def reservations(request):
    if request.method != "POST":
        return err(405, "method_not_allowed")
    body, fields = decode_body(request)
    if fields:
        return invalid(fields)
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
    if not Product.objects.filter(sku=sku).exists():
        return err(404, "sku_not_found")
    if not Warehouse.objects.filter(code=wh).exists():
        return err(404, "warehouse_not_found")
    if idem is not None and idem in _IDEM:
        r = Reservation.objects.filter(pk=_IDEM[idem]).first()
        if r is not None:
            return jresp(_creation_payload(r), 200)
    lots = list(Lot.objects.filter(sku=sku, warehouse_code=wh).order_by("id"))
    available = sum(max(lot.qty_on_hand - lot.qty_reserved, 0) for lot in lots)
    if qty > available:
        return err(409, "insufficient_stock", available=available)
    now = datetime.now(timezone.utc)
    need = qty
    picks = []
    for lot in lots:
        if need <= 0:
            break
        remain = lot.qty_on_hand - lot.qty_reserved
        if remain <= 0:
            continue
        take = min(remain, need)
        picks.append((lot, take))
        need -= take
    r = Reservation.objects.create(
        order_no="TMP-" + uuid.uuid4().hex, idem_key=idem, sku=sku,
        warehouse_code=wh, qty=qty, status="reserved",
        created_at=now, updated_at=now)
    r.order_no = "RSV-%06d" % r.id
    r.save(update_fields=["order_no"])
    for lot, take in picks:
        lot.qty_reserved = lot.qty_reserved + take
        lot.save(update_fields=["qty_reserved"])
        ReservationLot.objects.create(reservation=r, lot=lot, qty=take)
    if idem is not None:
        _IDEM[idem] = r.id
    return jresp(_creation_payload(r), 201)


def reservation_detail(request, rid):
    if request.method != "GET":
        return err(405, "method_not_allowed")
    try:
        pk = int(rid)
    except ValueError:
        return err(404, "reservation_not_found")
    r = Reservation.objects.filter(pk=pk).first()
    if r is None:
        return err(404, "reservation_not_found")
    return jresp({
        "id": r.id, "order_no": r.order_no, "sku": r.sku,
        "warehouse": r.warehouse_code, "qty": r.qty, "status": r.status,
        "idem_key": r.idem_key, "created_at": iso(r.created_at),
        "updated_at": iso(r.updated_at), "released_at": iso(r.released_at),
        "picked_at": iso(r.picked_at),
    })


def release(request, rid):
    if request.method != "POST":
        return err(405, "method_not_allowed")
    try:
        pk = int(rid)
    except ValueError:
        return err(404, "reservation_not_found")
    r = Reservation.objects.filter(pk=pk).first()
    if r is None:
        return err(404, "reservation_not_found")
    if r.status == "picked":
        return err(409, "already_picked")
    if r.status == "released":
        return jresp({
            "id": r.id, "order_no": r.order_no, "status": "released",
            "released_at": iso(r.released_at),
        })
    now = datetime.now(timezone.utc)
    r.status = "released"
    r.released_at = now
    r.updated_at = now
    r.save(update_fields=["status", "released_at", "updated_at"])
    # D3：这里没有把 ReservationLot 的数量从 lot.qty_reserved 里扣回去
    return jresp({
        "id": r.id, "order_no": r.order_no, "status": "released",
        "released_at": iso(r.released_at),
    })


def pick(request, rid):
    if request.method != "POST":
        return err(405, "method_not_allowed")
    try:
        pk = int(rid)
    except ValueError:
        return err(404, "reservation_not_found")
    r = Reservation.objects.filter(pk=pk).first()
    if r is None:
        return err(404, "reservation_not_found")
    if r.status == "released":
        return err(409, "already_released")
    if r.status == "picked":
        return err(409, "already_picked")
    now = datetime.now(timezone.utc)
    for alloc in ReservationLot.objects.filter(reservation=r).select_related("lot").order_by("id"):
        lot = alloc.lot
        lot.qty_on_hand = lot.qty_on_hand - alloc.qty
        lot.qty_reserved = lot.qty_reserved - alloc.qty
        lot.save(update_fields=["qty_on_hand", "qty_reserved"])
        StockLedger.objects.create(
            kind="pick", sku=r.sku, warehouse_code=r.warehouse_code,
            lot_code=lot.lot_code, delta=-alloc.qty, ref_no=r.order_no, created_at=now)
    r.status = "picked"
    r.picked_at = now
    r.updated_at = now
    r.save(update_fields=["status", "picked_at", "updated_at"])
    return jresp({
        "id": r.id, "order_no": r.order_no, "status": "picked",
        "picked_at": iso(r.picked_at), "qty": r.qty,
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
    qs = StockLedger.objects.all()
    if sku:
        qs = qs.filter(sku=sku)
    if wh:
        qs = qs.filter(warehouse_code=wh)
    if kind:
        qs = qs.filter(kind=kind)
    total = qs.count()
    rows = list(qs.order_by("-created_at", "-id")[(page - 1) * size: page * size])
    items = []
    for row in rows:
        # D6：逐行查商品名与仓库名
        product_name = Product.objects.filter(sku=row.sku).values_list("name", flat=True).first()
        warehouse_name = Warehouse.objects.filter(
            code=row.warehouse_code).values_list("name", flat=True).first()
        items.append({
            "id": row.id, "kind": row.kind, "sku": row.sku,
            "warehouse": row.warehouse_code, "lot_code": row.lot_code,
            "delta": row.delta, "ref_no": row.ref_no,
            "created_at": iso(row.created_at),
            "product_name": product_name, "warehouse_name": warehouse_name,
        })
    return jresp({
        "items": items, "page": page, "page_size": size, "total": total,
        "total_pages": (total + size - 1) // size,
    })
