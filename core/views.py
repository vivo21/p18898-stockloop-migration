"""HTTP 适配层（参考解）：只做参数解析与响应封装，业务规则在 core/services/ 下。"""
import json

from django.db.models import Q
from django.http import HttpResponse

from core.errors import ApiError
from core.models import Product, Reservation, Warehouse
from core.serializers import (
    creation_payload, detail_payload, pick_payload, release_payload)
from core.services import inventory
from core.services import ledger as ledger_service
from core.services import reservations as reservation_service


def jresp(data, status=200):
    return HttpResponse(
        json.dumps(data, ensure_ascii=False),
        status=status, content_type="application/json; charset=utf-8")


def invalid(fields):
    return jresp({"error": "validation_failed", "fields": fields}, 422)


def method_not_allowed():
    return jresp({"error": "method_not_allowed"}, 405)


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
        return method_not_allowed()
    items = list(Warehouse.objects.order_by("id").values("id", "code", "name", "city"))
    return jresp({"items": items})


def products(request):
    if request.method != "GET":
        return method_not_allowed()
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
        return method_not_allowed()
    warehouse_code = (request.GET.get("warehouse") or "").strip()
    try:
        if not Product.objects.filter(sku=sku).exists():
            raise ApiError(404, "sku_not_found")
        if not warehouse_code or not Warehouse.objects.filter(code=warehouse_code).exists():
            raise ApiError(404, "warehouse_not_found")
    except ApiError as exc:
        return jresp(exc.body(), exc.status)
    snapshot = inventory.stock_snapshot(sku, warehouse_code)
    return jresp({
        "sku": sku, "warehouse": warehouse_code,
        "on_hand": snapshot["on_hand"], "reserved": snapshot["reserved"],
        "available": snapshot["available"],
    })


def reservations(request):
    if request.method != "POST":
        return method_not_allowed()
    body, fields = decode_body(request)
    if fields:
        return invalid(fields)
    sku = body.get("sku")
    warehouse_code = body.get("warehouse")
    qty = body.get("qty")
    idem_key = body.get("idem_key")
    if not isinstance(sku, str) or not sku.strip():
        fields.append({"field": "sku", "message": "此字段必填"})
    if not isinstance(warehouse_code, str) or not warehouse_code.strip():
        fields.append({"field": "warehouse", "message": "此字段必填"})
    if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
        fields.append({"field": "qty", "message": "必须为正整数"})
    if idem_key is not None:
        if not isinstance(idem_key, str) or not (1 <= len(idem_key) <= 64):
            fields.append({"field": "idem_key", "message": "必须为非空字符串，最长 64 个字符"})
    if fields:
        return invalid(fields)
    sku = sku.strip()
    warehouse_code = warehouse_code.strip()
    try:
        reservation_service.ensure_references(sku, warehouse_code)
        status, reservation = reservation_service.create_reservation(
            sku, warehouse_code, qty, idem_key)
    except ApiError as exc:
        return jresp(exc.body(), exc.status)
    return jresp(creation_payload(reservation), status)


def reservation_detail(request, rid):
    if request.method != "GET":
        return method_not_allowed()
    try:
        pk = int(rid)
    except ValueError:
        return jresp({"error": "reservation_not_found", "detail": "预留不存在"}, 404)
    reservation = Reservation.objects.filter(pk=pk).first()
    if reservation is None:
        return jresp({"error": "reservation_not_found", "detail": "预留不存在"}, 404)
    return jresp(detail_payload(reservation))


def _parse_rid(rid):
    try:
        return int(rid)
    except ValueError:
        raise ApiError(404, "reservation_not_found")


def release(request, rid):
    if request.method != "POST":
        return method_not_allowed()
    try:
        reservation = reservation_service.release_reservation(_parse_rid(rid))
    except ApiError as exc:
        return jresp(exc.body(), exc.status)
    return jresp(release_payload(reservation))


def pick(request, rid):
    if request.method != "POST":
        return method_not_allowed()
    try:
        reservation = reservation_service.pick_reservation(_parse_rid(rid))
    except ApiError as exc:
        return jresp(exc.body(), exc.status)
    return jresp(pick_payload(reservation))


def ledger(request):
    if request.method != "GET":
        return method_not_allowed()
    page, size, fields = parse_paging(request)
    kind = request.GET.get("kind")
    if kind is not None and kind not in ("inbound", "pick"):
        fields.append({"field": "kind", "message": "必须是 inbound 或 pick"})
    if fields:
        return invalid(fields)
    sku = (request.GET.get("sku") or "").strip()
    warehouse_code = (request.GET.get("warehouse") or "").strip()
    data = ledger_service.ledger_page(
        kind=kind, sku=sku or None, warehouse_code=warehouse_code or None,
        page=page, size=size)
    return jresp(data)
