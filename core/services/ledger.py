"""台账分页（alt-ref）：明细与总数一条 SQL 带出（COUNT(*) OVER ()），空页再补 count。"""
from django.db import connection

from core.serializers import iso


def ledger_page(kind=None, sku=None, warehouse_code=None, page=1, size=20):
    where, params = [], []
    if sku:
        where.append("l.sku = %s")
        params.append(sku)
    if warehouse_code:
        where.append("l.warehouse_code = %s")
        params.append(warehouse_code)
    if kind:
        where.append("l.kind = %s")
        params.append(kind)
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""
    with connection.cursor() as cur:
        cur.execute(
            "SELECT l.id, l.kind, l.sku, l.warehouse_code, l.lot_code, l.delta, "
            "l.ref_no, l.created_at, p.name, w.name, COUNT(*) OVER () AS total_count "
            "FROM ledger l LEFT JOIN products p ON p.sku = l.sku "
            "LEFT JOIN warehouses w ON w.code = l.warehouse_code" + where_sql +
            " ORDER BY l.created_at DESC, l.id DESC LIMIT %s OFFSET %s",
            params + [size, (page - 1) * size])
        rows = cur.fetchall()
        if rows:
            total = rows[0][10]
        else:
            cur.execute("SELECT COUNT(*) FROM ledger l" + where_sql, params)
            total = cur.fetchone()[0]
    items = [{
        "id": row[0], "kind": row[1], "sku": row[2], "warehouse": row[3],
        "lot_code": row[4], "delta": row[5], "ref_no": row[6],
        "created_at": iso(row[7]), "product_name": row[8], "warehouse_name": row[9],
    } for row in rows]
    return {
        "items": items, "page": page, "page_size": size, "total": total,
        "total_pages": (total + size - 1) // size,
    }
