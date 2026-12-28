#!/usr/bin/env python
"""stockloop 新系统入口。"""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "stockloop.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError("未安装 Django，请先按 README 创建虚拟环境并安装依赖") from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
