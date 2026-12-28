"""预留核心服务（alt-ref，第二正确实现）。

与参考解的机制差异：
- 不用 (sku, warehouse) 顾问锁；预留时按 FEFO 顺序对 lots 逐行 SELECT ... FOR UPDATE，
  等待后重读的批次行已经是提交后的版本，再算可用量与分配；
- 幂等键不靠顾问锁：唯一索引兜底，INSERT 冲突放在嵌套事务/savepoint 内捕获，
  再按载荷比对决定 200 还是 409；
- 释放/出库用带状态条件的单条 UPDATE ... RETURNING 抢占状态，
  只有抢到的那一次才回补（或扣减）库存，重复请求读当前行返回。
"""
import uuid

from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from core.errors import ApiError
from core.models import Product, Reservation, ReservationLot, Warehouse


def ensure_references(sku, warehouse_code):
    if not Product.objects.filter(sku=sku).exists():
        raise ApiError(404, "sku_not_found")
    if not Warehouse.objects.filter(code=warehouse_code).exists():
        raise ApiError(404, "warehouse_not_found")


def _idem_result(existing, sku, warehouse_code, qty):
    if (existing.sku == sku and existing.warehouse_code == warehouse_code
            and existing.qty == qty):
        return 200, existing
    raise ApiError(409, "idem_conflict")


def _locked_lots(sku, warehouse_code):
    with connection.cursor() as cur:
        cur.execute(
            "SELECT id, lot_code, qty_on_hand, qty_reserved, expires_at FROM lots "
            "WHERE sku = %s AND warehouse_code = %s "
            "ORDER BY expires_at ASC NULLS LAST, id ASC FOR UPDATE",
            [sku, warehouse_code])
        rows = cur.fetchall()
    return [{
        "id": row[0], "lot_code": row[1], "qty_on_hand": row[2],
        "qty_reserved": row[3], "expires_at": row[4],
    } for row in rows]


def create_reservation(sku, warehouse_code, qty, idem_key):
    with transaction.atomic():
        if idem_key is not None:
            existing = Reservation.objects.filter(idem_key=idem_key).first()
            if existing is not None:
                return _idem_result(existing, sku, warehouse_code, qty)
        now = timezone.now()
        lots = _locked_lots(sku, warehouse_code)
        if idem_key is not None:
            # 等批次锁的这段时间里，同键请求可能已经提交，锁内再看一次
            existing = Reservation.objects.filter(idem_key=idem_key).first()
            if existing is not None:
                return _idem_result(existing, sku, warehouse_code, qty)
        available = sum(
            max(lot["qty_on_hand"] - lot["qty_reserved"], 0)
            for lot in lots if lot["expires_at"] is None or lot["expires_at"] > now)
        if qty > available:
            raise ApiError(409, "insufficient_stock", available=available)
        need, picks = qty, []
        for lot in lots:
            if need <= 0:
                break
            if lot["expires_at"] is not None and lot["expires_at"] <= now:
                continue
            remain = lot["qty_on_hand"] - lot["qty_reserved"]
            if remain <= 0:
                continue
            take = min(remain, need)
            picks.append((lot, take))
            need -= take
        try:
            with transaction.atomic():
                reservation = Reservation.objects.create(
                    order_no="TMP-" + uuid.uuid4().hex, idem_key=idem_key,
                    sku=sku, warehouse_code=warehouse_code, qty=qty,
                    status="reserved", created_at=now, updated_at=now)
        except IntegrityError:
            existing = Reservation.objects.filter(idem_key=idem_key).first()
            if existing is not None:
                return _idem_result(existing, sku, warehouse_code, qty)
            raise
        reservation.order_no = "RSV-%06d" % reservation.id
        reservation.save(update_fields=["order_no"])
        with connection.cursor() as cur:
            for lot, take in picks:
                cur.execute(
                    "UPDATE lots SET qty_reserved = qty_reserved + %s WHERE id = %s",
                    [take, lot["id"]])
                cur.execute(
                    "INSERT INTO reservation_lots (reservation_id, lot_id, qty) "
                    "VALUES (%s, %s, %s)", [reservation.id, lot["id"], take])
        return 201, reservation


def release_reservation(reservation_id):
    with transaction.atomic():
        now = timezone.now()
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE reservations SET status = 'released', "
                "released_at = COALESCE(released_at, %s), updated_at = %s "
                "WHERE id = %s AND status = 'reserved' RETURNING id",
                [now, now, reservation_id])
            claimed = cur.fetchone()
            if claimed is not None:
                cur.execute(
                    "SELECT lot_id, qty FROM reservation_lots WHERE reservation_id = %s",
                    [reservation_id])
                for lot_id, qty in cur.fetchall():
                    cur.execute(
                        "UPDATE lots SET qty_reserved = qty_reserved - %s WHERE id = %s",
                        [qty, lot_id])
        reservation = Reservation.objects.filter(pk=reservation_id).first()
        if reservation is None:
            raise ApiError(404, "reservation_not_found")
        if reservation.status == "picked":
            raise ApiError(409, "already_picked")
        return reservation


def pick_reservation(reservation_id):
    with transaction.atomic():
        now = timezone.now()
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE reservations SET status = 'picked', picked_at = %s, "
                "updated_at = %s WHERE id = %s AND status = 'reserved' "
                "RETURNING id, order_no, sku, warehouse_code",
                [now, now, reservation_id])
            claimed = cur.fetchone()
            if claimed is not None:
                cur.execute(
                    "SELECT a.lot_id, a.qty, l.lot_code FROM reservation_lots a "
                    "JOIN lots l ON l.id = a.lot_id WHERE a.reservation_id = %s "
                    "ORDER BY a.lot_id", [reservation_id])
                for lot_id, qty, lot_code in cur.fetchall():
                    cur.execute(
                        "UPDATE lots SET qty_on_hand = qty_on_hand - %s, "
                        "qty_reserved = qty_reserved - %s WHERE id = %s",
                        [qty, qty, lot_id])
                    cur.execute(
                        "INSERT INTO ledger (kind, sku, warehouse_code, lot_code, "
                        "delta, ref_no, created_at) VALUES ('pick', %s, %s, %s, %s, %s, %s)",
                        [claimed[2], claimed[3], lot_code, -qty, claimed[1], now])
        reservation = Reservation.objects.filter(pk=reservation_id).first()
        if reservation is None:
            raise ApiError(404, "reservation_not_found")
        if reservation.status == "released":
            raise ApiError(409, "already_released")
        if reservation.status == "picked" and claimed is None:
            raise ApiError(409, "already_picked")
        return reservation
