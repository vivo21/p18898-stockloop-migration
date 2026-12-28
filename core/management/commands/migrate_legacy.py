"""旧 SQLite -> 新 PostgreSQL 数据迁移命令（参考解，薄封装）。"""
import json

from django.core.management.base import BaseCommand

from core.services.migration import run_migration


class Command(BaseCommand):
    help = "把 legacy/legacy.sqlite3 完整迁移进 PostgreSQL（幂等、带报告、并发安全）"

    def handle(self, *args, **options):
        report = run_migration()
        self.stdout.write(json.dumps(report, ensure_ascii=False, sort_keys=True))
