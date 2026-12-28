"""响应形状的唯一出口：字段集与时间格式（TASK.md §5）。"""
from datetime import timezone


def iso(dt):
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def creation_payload(r):
    return {
        "id": r.id, "order_no": r.order_no, "sku": r.sku,
        "warehouse": r.warehouse_code, "qty": r.qty, "status": r.status,
        "created_at": iso(r.created_at),
    }


def detail_payload(r):
    return {
        "id": r.id, "order_no": r.order_no, "sku": r.sku,
        "warehouse": r.warehouse_code, "qty": r.qty, "status": r.status,
        "idem_key": r.idem_key, "created_at": iso(r.created_at),
        "updated_at": iso(r.updated_at), "released_at": iso(r.released_at),
        "picked_at": iso(r.picked_at),
    }


def release_payload(r):
    return {
        "id": r.id, "order_no": r.order_no, "status": r.status,
        "released_at": iso(r.released_at),
    }


def pick_payload(r):
    return {
        "id": r.id, "order_no": r.order_no, "status": r.status,
        "picked_at": iso(r.picked_at), "qty": r.qty,
    }
