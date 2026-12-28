"""stockloop 目标库表（迁移后的规范 schema，见 TASK.md §4）。

六张业务表 + migration_runs。表结构由 core/migrations/0001_initial.py 建立，
六个分支共用同一份 schema；考生不需要改表结构。
"""
from django.db import models


class Warehouse(models.Model):
    id = models.IntegerField(primary_key=True)
    code = models.TextField(unique=True)
    name = models.TextField()
    city = models.TextField()

    class Meta:
        db_table = "warehouses"
        ordering = ["id"]


class Product(models.Model):
    id = models.IntegerField(primary_key=True)
    sku = models.TextField(unique=True)
    name = models.TextField()
    category = models.TextField()
    unit = models.TextField()

    class Meta:
        db_table = "products"
        ordering = ["sku", "id"]


class Lot(models.Model):
    id = models.IntegerField(primary_key=True)
    lot_code = models.TextField()
    sku = models.TextField()
    warehouse_code = models.TextField()
    qty_on_hand = models.IntegerField()
    qty_reserved = models.IntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField()

    class Meta:
        db_table = "lots"
        constraints = [
            models.UniqueConstraint(
                fields=["lot_code", "sku", "warehouse_code"],
                name="uniq_lot_natural_key"),
            models.CheckConstraint(
                condition=models.Q(qty_on_hand__gte=0),
                name="lot_qty_on_hand_nonneg"),
            models.CheckConstraint(
                condition=models.Q(qty_reserved__gte=0),
                name="lot_qty_reserved_nonneg"),
        ]
        indexes = [
            models.Index(fields=["sku", "warehouse_code"], name="lot_sku_wh_idx"),
        ]


class Reservation(models.Model):
    id = models.BigAutoField(primary_key=True)
    order_no = models.TextField(unique=True)
    idem_key = models.TextField(null=True, blank=True, unique=True)
    sku = models.TextField()
    warehouse_code = models.TextField()
    qty = models.IntegerField()
    status = models.TextField()
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()
    released_at = models.DateTimeField(null=True, blank=True)
    picked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "reservations"
        constraints = [
            models.CheckConstraint(condition=models.Q(qty__gt=0), name="reservation_qty_pos"),
            models.CheckConstraint(
                condition=models.Q(status__in=["reserved", "released", "picked"]),
                name="reservation_status_valid"),
        ]
        indexes = [
            models.Index(fields=["sku", "warehouse_code"], name="reservation_sku_wh_idx"),
            models.Index(fields=["status"], name="reservation_status_idx"),
        ]


class ReservationLot(models.Model):
    id = models.BigAutoField(primary_key=True)
    reservation = models.ForeignKey(
        Reservation, on_delete=models.CASCADE, related_name="allocations")
    lot = models.ForeignKey(Lot, on_delete=models.PROTECT, related_name="allocations")
    qty = models.IntegerField()

    class Meta:
        db_table = "reservation_lots"
        constraints = [
            models.UniqueConstraint(
                fields=["reservation", "lot"], name="uniq_reservation_lot"),
            models.CheckConstraint(condition=models.Q(qty__gt=0), name="reservation_lot_qty_pos"),
        ]


class StockLedger(models.Model):
    id = models.BigAutoField(primary_key=True)
    kind = models.TextField()
    sku = models.TextField()
    warehouse_code = models.TextField()
    lot_code = models.TextField()
    delta = models.IntegerField()
    ref_no = models.TextField()
    created_at = models.DateTimeField()

    class Meta:
        db_table = "ledger"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(kind__in=["inbound", "pick"]), name="ledger_kind_valid"),
        ]
        indexes = [
            models.Index(fields=["created_at", "id"], name="ledger_created_idx"),
            models.Index(fields=["sku", "warehouse_code"], name="ledger_sku_wh_idx"),
        ]


class MigrationRun(models.Model):
    id = models.BigAutoField(primary_key=True)
    direction = models.TextField()
    report = models.JSONField()
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField()

    class Meta:
        db_table = "migration_runs"
