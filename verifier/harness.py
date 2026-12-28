"""stockloop verifier 编排：重建库、生成旧库、Django 迁移、跑数据迁移、起停服务。

判分只依赖 manage.py 与 HTTP，不 import 被测应用的任何模块。
"""
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
PRIMARY_PORT = 8218
SECONDARY_PORT = 8219

DB = {
    "host": os.environ.get("STOCKLOOP_DB_HOST", "127.0.0.1"),
    "port": os.environ.get("STOCKLOOP_DB_PORT", "5433"),
    "user": os.environ.get("STOCKLOOP_DB_USER", "postgres"),
    "password": os.environ.get("STOCKLOOP_DB_PASSWORD", "clawhunt123"),
    "name": os.environ.get("STOCKLOOP_DB_NAME", "stockloop"),
}

ANCHOR = datetime(2026, 12, 20, 0, 0, 0, tzinfo=timezone.utc)
ANCHOR_MS = int(ANCHOR.timestamp() * 1000)

STATE = {"first_migration": None, "primary": None, "secondary": None}


def db_env():
    env = os.environ.copy()
    env.update({
        "STOCKLOOP_DB_HOST": DB["host"], "STOCKLOOP_DB_PORT": str(DB["port"]),
        "STOCKLOOP_DB_USER": DB["user"], "STOCKLOOP_DB_PASSWORD": DB["password"],
        "STOCKLOOP_DB_NAME": DB["name"],
        "PYTHONIOENCODING": "utf-8",
    })
    return env


def connect(dbname=None, autocommit=True):
    return psycopg.connect(
        host=DB["host"], port=int(DB["port"]), user=DB["user"],
        password=DB["password"], dbname=dbname or DB["name"],
        autocommit=autocommit, connect_timeout=10)


def execute(sql, params=None):
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or None)


def fetchall(sql, params=None):
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or None)
            return cur.fetchall()


def fetchone(sql, params=None):
    rows = fetchall(sql, params)
    return rows[0] if rows else None


def scalar(sql, params=None):
    row = fetchone(sql, params)
    return row[0] if row else None


def reset_database():
    with connect(dbname="postgres") as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = %s AND pid <> pg_backend_pid()", (DB["name"],))
            cur.execute('DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % DB["name"])
            cur.execute('CREATE DATABASE "%s" ENCODING \'UTF8\'' % DB["name"])


def run_cmd(args, timeout=300):
    return subprocess.run(
        args, cwd=str(ROOT), env=db_env(), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout)


def legacy_seed():
    proc = run_cmd([sys.executable, str(ROOT / "legacy" / "seed_legacy.py")])
    if proc.returncode != 0:
        raise RuntimeError("legacy seed failed: %s\n%s" % (proc.stdout, proc.stderr))
    return proc


def django_migrate():
    proc = run_cmd([sys.executable, "manage.py", "migrate", "--noinput"])
    if proc.returncode != 0:
        raise RuntimeError("django migrate failed:\n%s\n%s" % (proc.stdout, proc.stderr))
    return proc


def run_migrate_legacy(timeout=300):
    proc = run_cmd([sys.executable, "manage.py", "migrate_legacy"], timeout=timeout)
    return {"returncode": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}


def last_json_line(stdout):
    for line in reversed((stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                continue
    return None


def port_is_open(port):
    s = socket.socket()
    s.settimeout(0.5)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _start_server(port, log_name):
    log_path = ROOT / log_name
    log = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "manage.py", "runserver", "127.0.0.1:%d" % port, "--noreload"],
        cwd=str(ROOT), env=db_env(), stdout=log, stderr=subprocess.STDOUT)
    deadline = time.time() + 40
    while time.time() < deadline:
        if proc.poll() is not None:
            log.close()
            raise RuntimeError("server on %d exited early:\n%s" % (
                port, log_path.read_text(encoding="utf-8", errors="replace")[-2000:]))
        if port_is_open(port):
            return proc, log
        time.sleep(0.25)
    proc.kill()
    log.close()
    raise RuntimeError("server on %d did not become ready:\n%s" % (
        port, log_path.read_text(encoding="utf-8", errors="replace")[-2000:]))


def start_primary():
    if STATE["primary"] is not None:
        return
    proc, log = _start_server(PRIMARY_PORT, ".verifier-server.log")
    STATE["primary"] = (proc, log)


def start_secondary():
    if STATE["secondary"] is not None:
        return
    proc, log = _start_server(SECONDARY_PORT, ".verifier-server2.log")
    STATE["secondary"] = (proc, log)


def _stop(pair):
    if not pair:
        return
    proc, log = pair
    try:
        proc.terminate()
        proc.wait(timeout=10)
    except Exception:
        try:
            proc.kill()
            proc.wait(timeout=5)
        except Exception:
            pass
    try:
        log.close()
    except Exception:
        pass


def stop_secondary():
    _stop(STATE["secondary"])
    STATE["secondary"] = None


def teardown():
    stop_secondary()
    _stop(STATE["primary"])
    STATE["primary"] = None


def setup():
    for port in (PRIMARY_PORT, SECONDARY_PORT):
        if port_is_open(port):
            raise RuntimeError("端口 %d 已被占用，请先停掉旧进程再判分" % port)
    reset_database()
    legacy_seed()
    django_migrate()
    STATE["first_migration"] = run_migrate_legacy()
    start_primary()


class Resp:
    def __init__(self, status, headers, text):
        self.status = status
        self.headers = headers
        self.text = text
        try:
            self.json = json.loads(text)
        except ValueError:
            self.json = None

    def header(self, name):
        return self.headers.get(name) if self.headers is not None else None

    def __repr__(self):
        return "Resp(status=%s, body=%s)" % (self.status, self.text[:400])


def api(method, path, body=None, port=None, timeout=60):
    port = port or PRIMARY_PORT
    url = "http://127.0.0.1:%d%s" % (port, path)
    data = None
    headers = {"Connection": "close", "Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return Resp(r.status, r.headers, r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return Resp(e.code, e.headers, e.read().decode("utf-8", "replace"))


def post(path, body=None, port=None):
    return api("POST", path, body if body is not None else {}, port=port)


def get(path, port=None):
    return api("GET", path, port=port)


def concurrent(fn, n, timeout=120):
    """同时起 n 个线程执行 fn(i)，返回 (results, errors)。"""
    results = [None] * n
    errors = []
    barrier = threading.Barrier(n)

    def worker(i):
        try:
            barrier.wait(timeout=60)
            results[i] = fn(i)
        except Exception as exc:  # noqa: BLE001
            errors.append("thread %d: %r" % (i, exc))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout)
    alive = [t for t in threads if t.is_alive()]
    if alive:
        errors.append("%d thread(s) still alive after %ss" % (len(alive), timeout))
    return results, errors


def epoch_ms(value):
    return int(value.timestamp() * 1000)


def truncate_new_tables():
    execute("TRUNCATE reservation_lots, reservations, ledger, lots, products, "
            "warehouses, migration_runs RESTART IDENTITY CASCADE")


def run_concurrent_migrations(n=3, timeout=180):
    env = db_env()
    procs = []
    for _ in range(n):
        procs.append(subprocess.Popen(
            [sys.executable, "manage.py", "migrate_legacy"], cwd=str(ROOT), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace"))
    outs = []
    for p in procs:
        try:
            stdout, stderr = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            stdout, stderr = p.communicate()
            outs.append({"returncode": -9, "stdout": stdout, "stderr": stderr})
            continue
        outs.append({"returncode": p.returncode, "stdout": stdout, "stderr": stderr})
    return outs


# ---------- 契约常量（供断言复用） ----------
PRODUCT_KEYS = {"id", "sku", "name", "category", "unit"}
WAREHOUSE_KEYS = {"id", "code", "name", "city"}
STOCK_KEYS = {"sku", "warehouse", "on_hand", "reserved", "available"}
CREATE_KEYS = {"id", "order_no", "sku", "warehouse", "qty", "status", "created_at"}
DETAIL_KEYS = {"id", "order_no", "sku", "warehouse", "qty", "status", "idem_key",
               "created_at", "updated_at", "released_at", "picked_at"}
RELEASE_KEYS = {"id", "order_no", "status", "released_at"}
PICK_KEYS = {"id", "order_no", "status", "picked_at", "qty"}
LEDGER_ITEM_KEYS = {"id", "kind", "sku", "warehouse", "lot_code", "delta", "ref_no",
                    "created_at", "product_name", "warehouse_name"}
ENVELOPE_KEYS = {"items", "page", "page_size", "total", "total_pages"}


def reserve(sku, warehouse, qty, idem_key=None, port=None):
    body = {"sku": sku, "warehouse": warehouse, "qty": qty}
    if idem_key is not None:
        body["idem_key"] = idem_key
    return post("/api/v1/reservations", body, port=port)


def stock_of(sku, warehouse):
    return get("/api/v1/stock/%s?warehouse=%s" % (sku, warehouse))


def db_reservation(res_id):
    return fetchone(
        "SELECT id, order_no, idem_key, sku, warehouse_code, qty, status, created_at, "
        "updated_at, released_at, picked_at FROM reservations WHERE id=%s", (res_id,))


def db_lot(lot_code):
    return fetchone(
        "SELECT id, lot_code, sku, warehouse_code, qty_on_hand, qty_reserved, "
        "expires_at, received_at FROM lots WHERE lot_code=%s", (lot_code,))


def db_alloc_map(res_id):
    return fetchall(
        "SELECT l.lot_code, a.qty FROM reservation_lots a JOIN lots l ON l.id=a.lot_id "
        "WHERE a.reservation_id=%s ORDER BY l.expires_at ASC NULLS LAST, l.id ASC", (res_id,))
