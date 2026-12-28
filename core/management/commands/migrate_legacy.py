"""旧 SQLite -> 新 PostgreSQL 的数据迁移命令（main 基线：只做了一半）。

基线现状：只导入 warehouses / products / lots 三张主数据表，并且
- 把旧库里不带时区的时间文本直接当作 UTC（D5，正确口径是 Asia/Shanghai）；
- 不导入 reservations / reservation_lots / ledger；
- 不写 migration_runs，也不输出迁移报告；重复执行不会报错但也没有幂等锁。
"""
import json
import sqlite3
from datetime import datetime, timezone

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import Lot, Product, Warehouse


def parse_dt(value):
    if value is None or value == "":
        return None
    s = value.strip()
    if s.endswith("Z"):
        dt = datetime.fromisoformat(s[:-1] + "+00:00")
    else:
        dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        # D5：旧库本地时间被当成 UTC
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


class Command(BaseCommand):
    help = "把 legacy/legacy.sqlite3 的主数据迁入 PostgreSQL（基线版本，不完整）"

    def handle(self, *args, **options):
        con = sqlite3.connect(settings.STOCKLOOP_LEGACY_DB)
        con.row_factory = sqlite3.Row
        with transaction.atomic():
            wh_seen = set()
            for row in con.execute("SELECT * FROM legacy_warehouses ORDER BY id"):
                code = (row["code"] or "").strip().upper()
                if not code or code in wh_seen:
                    continue
                wh_seen.add(code)
                if not Warehouse.objects.filter(code=code).exists():
                    Warehouse.objects.create(
                        id=row["id"], code=code, name=row["name"], city=row["city"])

            prod_seen = set()
            for row in con.execute("SELECT * FROM legacy_products ORDER BY id"):
                sku = (row["sku"] or "").strip().upper()
                if not sku or sku in prod_seen:
                    continue
                prod_seen.add(sku)
                if not Product.objects.filter(sku=sku).exists():
                    Product.objects.create(
                        id=row["id"], sku=sku, name=row["name"],
                        category=row["category"], unit=row["unit"])

            lot_seen = set()
            for row in con.execute("SELECT * FROM legacy_lots ORDER BY id"):
                code = (row["lot_code"] or "").strip()
                sku = (row["sku"] or "").strip().upper()
                wh = (row["warehouse_code"] or "").strip().upper()
                if not code or (code, sku, wh) in lot_seen:
                    continue
                if sku not in prod_seen or wh not in wh_seen:
                    continue
                if row["qty_on_hand"] is None or row["qty_on_hand"] <= 0:
                    continue
                lot_seen.add((code, sku, wh))
                if not Lot.objects.filter(
                        lot_code=code, sku=sku, warehouse_code=wh).exists():
                    Lot.objects.create(
                        id=row["id"], lot_code=code, sku=sku, warehouse_code=wh,
                        qty_on_hand=row["qty_on_hand"], qty_reserved=0,
                        expires_at=parse_dt(row["expires_at"]),
                        received_at=parse_dt(row["received_at"]))
        con.close()
        self.stdout.write(json.dumps({
            "status": "partial",
            "imported": {
                "warehouses": Warehouse.objects.count(),
                "products": Product.objects.count(),
                "lots": Lot.objects.count(),
            },
        }, ensure_ascii=False))
