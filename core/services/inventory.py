"""库存口径：可用量只统计未过期批次，分配按最早到期优先（FEFO，空到期排最后）。"""
from django.db.models import F, Sum
from django.utils import timezone

from core.models import Lot


def stock_snapshot(sku, warehouse_code):
    qs = Lot.objects.filter(sku=sku, warehouse_code=warehouse_code)
    agg = qs.aggregate(on_hand=Sum("qty_on_hand"), reserved=Sum("qty_reserved"))
    now = timezone.now()
    available = 0
    for on_hand, reserved, expires_at in qs.values_list(
            "qty_on_hand", "qty_reserved", "expires_at"):
        if expires_at is None or expires_at > now:
            available += max(on_hand - reserved, 0)
    return {
        "on_hand": agg["on_hand"] or 0,
        "reserved": agg["reserved"] or 0,
        "available": available,
    }


def fefo_lots(sku, warehouse_code):
    return list(
        Lot.objects.filter(sku=sku, warehouse_code=warehouse_code)
        .order_by(F("expires_at").asc(nulls_last=True), "id"))
