#!/usr/bin/env bash
# stockloop 判分入口：
# 1) 虚拟环境（优先离线 vendor/wheels，wheel 不匹配时回退到在线 pip）
# 2) pytest verifier（harness 默认 fixture 负责重建库、生成旧库、Django 迁移、数据迁移、起停服务）
set -euo pipefail
cd "$(dirname "$0")/.."

PY="python"
if [ -x ".venv/Scripts/python.exe" ]; then PY=".venv/Scripts/python.exe";
elif [ -x ".venv/bin/python" ]; then PY=".venv/bin/python"; fi

if [ ! -x "$PY" ] || ! "$PY" -c "import django, psycopg, pytest" >/dev/null 2>&1; then
  echo "[run] creating venv + installing dependencies"
  "$PY" -m venv .venv 2>/dev/null || python -m venv .venv
  if [ -x ".venv/Scripts/python.exe" ]; then PY=".venv/Scripts/python.exe";
  elif [ -x ".venv/bin/python" ]; then PY=".venv/bin/python"; fi
  "$PY" -m pip install -q --no-index --find-links vendor/wheels -r requirements.txt \
    || "$PY" -m pip install -q -r requirements.txt
fi

echo "[run] pytest verifier (30 cases)"
exec "$PY" -m pytest verifier -v -p no:cacheprovider
