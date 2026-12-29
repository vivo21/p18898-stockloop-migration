"""旧接口（legacy SQLite，8220）vs 新接口（solution-ref + PostgreSQL，8218）P95 对照。

用法（两套服务都已启动、数据已由同一 legacy.sqlite3 生成/迁移）：
  .venv/Scripts/python.exe evidence/tools/p95_benchmark.py \
      --old-port 8220 --new-port 8218 --iterations 100 \
      --out-txt evidence/perf/p95_old_vs_new.txt --out-json evidence/perf/p95_old_vs_new.json

口径：
- 同一套请求依次打到旧/新两端；每个端点先 warmup 次，再计时 iterations 次；
- 每次请求独立连接（Connection: close），与 verifier harness 的请求方式一致；
- 报告 min / p50 / p95 / max / mean（毫秒）与 new_p95 / old_p95 比值；
- p95 用 nearest-rank：升序后取 ceil(0.95*n)-1；
- 覆盖 GET warehouses / products 分页 / products 过滤 / stock / reservation detail /
  ledger 分页 / ledger 过滤，以及 POST reservations（各用唯一 idem_key）与其 release；
- pick 会永久扣减库存，未纳入延迟基准（正确性/并发由 r6 覆盖）；
- 本脚本只做测量，不修改任何代码与数据库结构。
"""
import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

READ_REQUESTS = [
    ("GET /api/v1/warehouses", "GET", "/api/v1/warehouses"),
    ("GET /api/v1/products?page=1&page_size=20", "GET", "/api/v1/products?page=1&page_size=20"),
    ("GET /api/v1/products?q=SKU-030", "GET", "/api/v1/products?q=SKU-030"),
    ("GET /api/v1/stock/SKU-001?warehouse=WH-EAST", "GET", "/api/v1/stock/SKU-001?warehouse=WH-EAST"),
    ("GET /api/v1/reservations/1", "GET", "/api/v1/reservations/1"),
    ("GET /api/v1/ledger?page=1&page_size=50", "GET", "/api/v1/ledger?page=1&page_size=50"),
    ("GET /api/v1/ledger?kind=inbound&page=2&page_size=20", "GET",
     "/api/v1/ledger?kind=inbound&page=2&page_size=20"),
]


def call(port, method, path, body=None, timeout=60):
    url = "http://127.0.0.1:%d%s" % (port, path)
    data = None
    headers = {"Connection": "close", "Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        raw = e.read()
        status = e.code
    dt = (time.perf_counter() - t0) * 1000.0
    try:
        obj = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        obj = None
    return status, obj, dt


def pct(values, p):
    vals = sorted(values)
    k = max(1, math.ceil(p / 100.0 * len(vals)))
    return vals[k - 1]


def summarize(values):
    vals = sorted(values)
    return {
        "n": len(vals),
        "min": round(vals[0], 3),
        "p50": round(pct(vals, 50), 3),
        "p95": round(pct(vals, 95), 3),
        "max": round(vals[-1], 3),
        "mean": round(sum(vals) / len(vals), 3),
    }


def measure(port, iterations, warmup, run_tag):
    out = {}

    def add(name, samples):
        out[name] = summarize(samples)

    for name, method, path in READ_REQUESTS:
        for _ in range(warmup):
            st, _, _ = call(port, method, path)
            if st != 200:
                raise RuntimeError("%s warmup status=%s" % (name, st))
        samples = []
        for _ in range(iterations):
            st, _, dt = call(port, method, path)
            if st != 200:
                raise RuntimeError("%s status=%s" % (name, st))
            samples.append(dt)
        add(name, samples)

    reserve_name = "POST /api/v1/reservations"
    release_name = "POST /api/v1/reservations/{id}/release"
    reserve_samples, release_samples = [], []
    for i in range(warmup + iterations):
        key = "p95-%s-%04d" % (run_tag, i)
        st, obj, dt = call(port, "POST", "/api/v1/reservations",
                           {"sku": "SKU-001", "warehouse": "WH-EAST", "qty": 1,
                            "idem_key": key})
        if st != 201 or not obj or "id" not in obj:
            raise RuntimeError("reserve status=%s body=%r" % (st, obj))
        if i >= warmup:
            reserve_samples.append(dt)
        rid = obj["id"]
        st2, obj2, dt2 = call(port, "POST", "/api/v1/reservations/%d/release" % rid)
        if st2 != 200 or not obj2 or obj2.get("status") != "released":
            raise RuntimeError("release status=%s body=%r" % (st2, obj2))
        if i >= warmup:
            release_samples.append(dt2)
    add(reserve_name, reserve_samples)
    add(release_name, release_samples)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old-port", type=int, default=8220)
    ap.add_argument("--new-port", type=int, default=8218)
    ap.add_argument("--iterations", type=int, default=100)
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--run-tag", default=None)
    ap.add_argument("--out-txt", default=None)
    ap.add_argument("--out-json", default=None)
    args = ap.parse_args()
    run_tag = args.run_tag or datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    old = measure(args.old_port, args.iterations, args.warmup, run_tag + "o")
    new = measure(args.new_port, args.iterations, args.warmup, run_tag + "n")

    rows = []
    all_old, all_new = [], []
    for name, _, _ in READ_REQUESTS + [("POST /api/v1/reservations", "POST", ""),
                                       ("POST /api/v1/reservations/{id}/release", "POST", "")]:
        o, n = old[name], new[name]
        ratio = round(n["p95"] / o["p95"], 3) if o["p95"] > 0 else None
        rows.append((name, o, n, ratio))

    # 逐端点比值单独看；混合比值用全部请求的样本需要原始值，这里用各端点 n 相同的 p95 均值做
    # 粗粒度总览，明确标注是「逐端点 p95 的算术均值」而不是合并样本分位数。
    old_mean_p95 = sum(o["p95"] for _, o, _, _ in rows) / len(rows)
    new_mean_p95 = sum(n["p95"] for _, _, n, _ in rows) / len(rows)
    overall_ratio = round(new_mean_p95 / old_mean_p95, 3) if old_mean_p95 > 0 else None

    lines = []
    lines.append("# 旧接口 vs 新接口 P95 对照（StockLoop）")
    lines.append("started_at_utc: %s" % started)
    lines.append("python: %s" % sys.version.split()[0])
    lines.append("iterations_per_request: %d; warmup_per_request: %d" % (args.iterations, args.warmup))
    lines.append("old_service: legacy Django/SQLite on 127.0.0.1:%d" % args.old_port)
    lines.append("new_service: solution-ref Django/PostgreSQL on 127.0.0.1:%d" % args.new_port)
    lines.append("unit: milliseconds; p95 = nearest-rank ceil(0.95*n)-1")
    lines.append("")
    lines.append("%-52s %8s %8s %8s %8s %8s %8s" % (
        "request", "old_p95", "new_p95", "ratio", "old_p50", "new_p50", "n"))
    for name, o, n, ratio in rows:
        lines.append("%-52s %8.3f %8.3f %8s %8.3f %8.3f %8d" % (
            name, o["p95"], n["p95"], ("%.3f" % ratio) if ratio is not None else "n/a",
            o["p50"], n["p50"], o["n"]))
    lines.append("")
    lines.append("mean_of_endpoint_p95_ms: old=%.3f new=%.3f ratio=%.3f" % (
        old_mean_p95, new_mean_p95, overall_ratio if overall_ratio is not None else float("nan")))
    lines.append("note: pick 会永久扣减库存，未纳入延迟基准；其正确性/并发由 r6 覆盖。")
    lines.append("note: GET 与 POST reserve/release 覆盖 8 个接口中的 7 个；所有请求以独立连接发送。")
    lines.append("")
    lines.append("## 逐端点明细")
    for name, o, n, ratio in rows:
        lines.append("%s" % name)
        lines.append("  old: %s" % json.dumps(o, ensure_ascii=False))
        lines.append("  new: %s" % json.dumps(n, ensure_ascii=False))
        lines.append("  ratio(new/old p95): %s" % (ratio if ratio is not None else "n/a"))
    text = "\n".join(lines) + "\n"
    print(text)

    payload = {
        "started_at_utc": started,
        "iterations": args.iterations,
        "warmup": args.warmup,
        "old_service": "legacy Django/SQLite 127.0.0.1:%d" % args.old_port,
        "new_service": "solution-ref Django/PostgreSQL 127.0.0.1:%d" % args.new_port,
        "old": old,
        "new": new,
        "ratios": {name: ratio for name, _, _, ratio in rows},
        "mean_of_endpoint_p95_ms": {"old": round(old_mean_p95, 3),
                                    "new": round(new_mean_p95, 3),
                                    "ratio": overall_ratio},
        "notes": [
            "pick 不纳入延迟基准（会永久扣减库存），正确性由 r6 覆盖",
            "GET 与 POST reserve/release 覆盖 8 接口中的 7 个",
            "独立连接、Connection: close；p95 为 nearest-rank",
            "100 次/端点；旧服务与新服务顺序测量，同一台机器",
        ],
    }
    if args.out_txt:
        os.makedirs(os.path.dirname(os.path.abspath(args.out_txt)), exist_ok=True)
        with open(args.out_txt, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    if args.out_json:
        os.makedirs(os.path.dirname(os.path.abspath(args.out_json)), exist_ok=True)
        with open(args.out_json, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
