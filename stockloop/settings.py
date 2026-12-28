"""stockloop 判分题包配置：本地 PostgreSQL 17.6 @ 5433，库名 stockloop。

口令是本地开发常量（合成环境专用，不是真实凭证）。
环境变量 STOCKLOOP_DB_NAME / HOST / PORT / USER / PASSWORD 可覆盖连接参数。
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("STOCKLOOP_SECRET_KEY", "stockloop-local-dev-key-not-for-production")
DEBUG = False
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = ["core"]

MIDDLEWARE = [
    # 查询计数必须最外层：性能契约看 X-Stockloop-Queries（TASK.md §6）
    "core.queries.QueryCountMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "stockloop.urls"
WSGI_APPLICATION = "stockloop.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("STOCKLOOP_DB_NAME", "stockloop"),
        "USER": os.environ.get("STOCKLOOP_DB_USER", "postgres"),
        "PASSWORD": os.environ.get("STOCKLOOP_DB_PASSWORD", "clawhunt123"),
        "HOST": os.environ.get("STOCKLOOP_DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("STOCKLOOP_DB_PORT", "5433"),
        "CONN_MAX_AGE": 0,
        "ATOMIC_REQUESTS": False,
        "OPTIONS": {"connect_timeout": 5},
    }
}

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 判分环境契约常量（TASK.md §4/§5）
STOCKLOOP_LEGACY_DB = str(BASE_DIR / "legacy" / "legacy.sqlite3")
STOCKLOOP_PAGE_SIZE_DEFAULT = 20
STOCKLOOP_PAGE_SIZE_MAX = 100
STOCKLOOP_IDEM_MAX = 64
