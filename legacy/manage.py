#!/usr/bin/env python
"""旧系统 manage.py：只在本地对照时使用（legacy_site.settings 指向 SQLite）。"""
import os
import sys

if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "legacy_site.settings")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)
