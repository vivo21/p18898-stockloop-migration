"""库存口径（alt-ref）：单条 SQL 一次算出 on_hand / reserved / available。"""
from django.db import connection
from django.utils import timezone


def stock_snapshot(sku, warehouse_code):
    now = timezone.now()
    with connection.cursor() as cur:
        cur.execute(
            "SELECT COALESCE(SUM(qty_on_hand), 0), COALESCE(SUM(qty_reserved), 0), "
            "COALESCE(SUM(CASE WHEN expires_at IS NULL OR expires_at > %s "
            "THEN GREATEST(qty_on_hand - qty_reserved, 0) ELSE 0 END), 0) "
            "FROM lots WHERE sku = %s AND warehouse_code = %s",
            [now, sku, warehouse_code])
        on_hand, reserved, available = cur.fetchone()
    return {"on_hand": on_hand, "reserved": reserved, "available": available}
