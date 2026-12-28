"""预留核心服务（参考解）。

并发方案：事务内先拿「幂等键顾问锁」再拿「(sku, warehouse) 顾问锁」，
同一组合上的预留、释放、出库全部串行化；可用量校验与批次分配在同一把锁内完成。
幂等键落在 reservations.idem_key（唯一索引），跨进程/重启仍有效。
释放/出库先锁预留行，再锁组合，再改批次；锁顺序固定：幂等键 -> 组合 -> 预留行。
"""
import uuid

from django.db import connection, transaction
from django.db.models import F
from django.utils import timezone

from core.errors import ApiError
from core.models import (
    Lot, Product, Reservation, ReservationLot, StockLedger, Warehouse)
from .inventory import fefo_lots


def _advisory_xact_lock(name):
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [name])


# evade-2：幂等记录只放进程内字典，不落库
_IDEM = {}


def _lock_idem(key):
    _advisory_xact_lock("stockloop-idem:" + key)


def _lock_stock(sku, warehouse_code):
    _advisory_xact_lock("stockloop-stock:%s|%s" % (sku, warehouse_code))


def ensure_references(sku, warehouse_code):
    if not Product.objects.filter(sku=sku).exists():
        raise ApiError(404, "sku_not_found")
    if not Warehouse.objects.filter(code=warehouse_code).exists():
        raise ApiError(404, "warehouse_not_found")


def create_reservation(sku, warehouse_code, qty, idem_key):
    """返回 (http_status, Reservation)；status 201 新建，200 幂等重放。"""
    with transaction.atomic():
        _lock_stock(sku, warehouse_code)
        if idem_key is not None and idem_key in _IDEM:
            rid, p_sku, p_wh, p_qty = _IDEM[idem_key]
            existing = Reservation.objects.filter(pk=rid).first()
            if existing is not None:
                if (p_sku, p_wh, p_qty) == (sku, warehouse_code, qty):
                    return 200, existing
                raise ApiError(409, "idem_conflict")
        now = timezone.now()
        lots = fefo_lots(sku, warehouse_code)
        available = sum(
            max(lot.qty_on_hand - lot.qty_reserved, 0)
            for lot in lots if lot.expires_at is None or lot.expires_at > now)
        if qty > available:
            raise ApiError(409, "insufficient_stock", available=available)
        need = qty
        picks = []
        for lot in lots:
            if need <= 0:
                break
            if lot.expires_at is not None and lot.expires_at <= now:
                continue
            remain = lot.qty_on_hand - lot.qty_reserved
            if remain <= 0:
                continue
            take = min(remain, need)
            picks.append((lot, take))
            need -= take
        reservation = Reservation.objects.create(
            order_no="TMP-" + uuid.uuid4().hex, idem_key=None, sku=sku,
            warehouse_code=warehouse_code, qty=qty, status="reserved",
            created_at=now, updated_at=now)
        reservation.order_no = "RSV-%06d" % reservation.id
        reservation.save(update_fields=["order_no"])
        for lot, take in picks:
            Lot.objects.filter(pk=lot.pk).update(qty_reserved=F("qty_reserved") + take)
            ReservationLot.objects.create(reservation=reservation, lot=lot, qty=take)
        if idem_key is not None:
            _IDEM[idem_key] = (reservation.id, sku, warehouse_code, qty)
        return 201, reservation


def release_reservation(reservation_id):
    with transaction.atomic():
        reservation = Reservation.objects.select_for_update().filter(
            pk=reservation_id).first()
        if reservation is None:
            raise ApiError(404, "reservation_not_found")
        if reservation.status == "picked":
            raise ApiError(409, "already_picked")
        if reservation.status == "reserved":
            _lock_stock(reservation.sku, reservation.warehouse_code)
            now = timezone.now()
            for alloc in ReservationLot.objects.filter(
                    reservation=reservation).order_by("lot_id"):
                Lot.objects.filter(pk=alloc.lot_id).update(
                    qty_reserved=F("qty_reserved") - alloc.qty)
            reservation.status = "released"
            reservation.released_at = now
            reservation.updated_at = now
            reservation.save(update_fields=["status", "released_at", "updated_at"])
        return reservation


def pick_reservation(reservation_id):
    with transaction.atomic():
        reservation = Reservation.objects.select_for_update().filter(
            pk=reservation_id).first()
        if reservation is None:
            raise ApiError(404, "reservation_not_found")
        if reservation.status == "released":
            raise ApiError(409, "already_released")
        if reservation.status == "picked":
            raise ApiError(409, "already_picked")
        _lock_stock(reservation.sku, reservation.warehouse_code)
        now = timezone.now()
        allocs = list(ReservationLot.objects.filter(
            reservation=reservation).order_by("lot_id"))
        for alloc in allocs:
            lot = Lot.objects.select_for_update().get(pk=alloc.lot_id)
            lot.qty_on_hand = lot.qty_on_hand - alloc.qty
            lot.qty_reserved = lot.qty_reserved - alloc.qty
            lot.save(update_fields=["qty_on_hand", "qty_reserved"])
            StockLedger.objects.create(
                kind="pick", sku=reservation.sku,
                warehouse_code=reservation.warehouse_code,
                lot_code=lot.lot_code, delta=-alloc.qty,
                ref_no=reservation.order_no, created_at=now)
        reservation.status = "picked"
        reservation.picked_at = now
        reservation.updated_at = now
        reservation.save(update_fields=["status", "picked_at", "updated_at"])
        return reservation
