"""生成旧系统 SQLite 库（legacy/legacy.sqlite3）。

只依赖标准库；固定种子 SEED=20261220，锚点 2026-12-20T00:00:00Z。
生成的每一行都是虚构数据，用于 stockloop 迁移题包。
用法：python legacy/seed_legacy.py [输出路径]
stdout 最后一行是 JSON 汇总（供人工与判分对照）。
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

SEED = 20261220
ANCHOR = datetime(2026, 12, 20, 0, 0, 0, tzinfo=timezone.utc)
SH = timezone(timedelta(hours=8))

WH = [
    ("WH-EAST", "华东仓", "上海"),
    ("WH-SOUTH", "华南仓", "广州"),
    ("WH-NORTH", "华北仓", "北京"),
    ("WH-WEST", "西部仓", "成都"),
]
WH_CODES = [w[0] for w in WH]

CATEGORIES = ["五金", "耗材", "包材", "电子"]
UNITS = ["件", "盒", "卷", "包", "个"]
PRODUCT_NAMES = [
    "不锈钢螺栓 M6", "不锈钢螺母 M8", "镀锌垫片 M6", "内六角扳手 4mm",
    "合成纤维抹布", "标签纸 50x30", "打包胶带 48mm", "防静电手环",
    "中性笔芯 0.5", "文件夹 A4", "热敏纸卷 80mm", "缠绕膜 20um",
    "尼龙扎带 200mm", "气泡袋 20x30", "珍珠棉衬垫", "纸护角 1m",
    "温湿度记录卡", "防潮干燥剂", "可降解包装袋", "封箱钉 12mm",
    "锂电标签电池", "条码扫描枪", "打印头清洁笔", "碳带 110mm",
    "一次性手套", "丁腈防滑手套", "防护眼镜", "反光背心",
    "周转箱 60L", "塑料托盘", "记号笔 黑色", "牛皮纸信封",
]
# 上面 32 个名字只取前 30 个，后两个保留在同文件以便替换取用
PRODUCT_NAMES = PRODUCT_NAMES[:30]

SCHEMA = """
CREATE TABLE legacy_warehouses (
  id INTEGER PRIMARY KEY, code TEXT, name TEXT, city TEXT
);
CREATE TABLE legacy_products (
  id INTEGER PRIMARY KEY, sku TEXT, name TEXT, category TEXT, unit TEXT
);
CREATE TABLE legacy_lots (
  id INTEGER PRIMARY KEY, lot_code TEXT, sku TEXT, warehouse_code TEXT,
  qty_on_hand INTEGER, expires_at TEXT, received_at TEXT
);
CREATE TABLE legacy_reservations (
  id INTEGER PRIMARY KEY, order_no TEXT, idem_key TEXT, sku TEXT,
  warehouse_code TEXT, qty INTEGER, status TEXT, created_at TEXT,
  updated_at TEXT, released_at TEXT, picked_at TEXT
);
CREATE TABLE legacy_reservation_lots (
  id INTEGER PRIMARY KEY, reservation_id INTEGER, lot_code TEXT, qty INTEGER
);
CREATE TABLE legacy_ledger (
  id INTEGER PRIMARY KEY, kind TEXT, sku TEXT, warehouse_code TEXT,
  lot_code TEXT, delta INTEGER, ref_no TEXT, created_at TEXT
);
"""


def fmt(dt, idx):
    """把 UTC 时刻写成旧系统的两种表示：每 4 行一条 Z 结尾，其余为上海本地无时区文本。"""
    if dt is None:
        return None
    if idx % 4 == 0:
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return dt.astimezone(SH).strftime("%Y-%m-%d %H:%M:%S")


def utc_date(y, m, d):
    return datetime(y, m, d, 0, 0, 0, tzinfo=timezone.utc)


def build(out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    con = sqlite3.connect(out_path)
    con.executescript(SCHEMA)

    # ---------- warehouses ----------
    wh_rows = [(i + 1, code, name, city) for i, (code, name, city) in enumerate(WH)]
    wh_rows.append((5, " wh-east ", "华东仓-重复", "上海"))
    con.executemany("INSERT INTO legacy_warehouses VALUES (?,?,?,?)", wh_rows)

    # ---------- products ----------
    prod_rows = []
    for i in range(1, 31):
        prod_rows.append((
            i, "SKU-%03d" % i, PRODUCT_NAMES[i - 1],
            CATEGORIES[(i - 1) % 4], UNITS[(i - 1) % 5],
        ))
    prod_rows.append((31, "SKU-005 ", PRODUCT_NAMES[4], CATEGORIES[4 % 4], UNITS[4 % 5]))
    prod_rows.append((32, "sku-005", PRODUCT_NAMES[4], CATEGORIES[4 % 4], UNITS[4 % 5]))
    prod_rows.append((33, "", "无效商品A", "耗材", "件"))
    prod_rows.append((34, "   ", "无效商品B", "耗材", "件"))
    con.executemany("INSERT INTO legacy_products VALUES (?,?,?,?,?)", prod_rows)

    # ---------- lots (base) ----------
    explicit = {
        1: [("LOT-0001-A", 50, utc_date(2027, 1, 5)),
            ("LOT-0001-B", 30, utc_date(2027, 2, 10)),
            ("LOT-0001-C", 40, None)],
        2: [("LOT-0002-A", 20, utc_date(2026, 12, 1)),
            ("LOT-0002-B", 60, utc_date(2027, 1, 10))],
        3: [("LOT-0003-A", 100, utc_date(2027, 3, 1))],
        4: [("LOT-0004-A", 40, utc_date(2027, 1, 20)),
            ("LOT-0004-B", 40, utc_date(2027, 2, 20))],
        5: [("LOT-0005-A", 30, utc_date(2027, 3, 5)),
            ("LOT-0005-B", 30, utc_date(2027, 1, 25))],
        6: [("LOT-0006-A", 80, utc_date(2027, 1, 15)),
            ("LOT-0006-B", 40, utc_date(2027, 2, 15))],
    }
    lot_rows = []  # fields: id, lot_code, sku, wh, qty, exp, received

    def add_lot(lot_code, sku, wh, qty, exp_dt):
        lid = len(lot_rows) + 1
        received = ANCHOR - timedelta(hours=lid)
        lot_rows.append((lid, lot_code, sku, wh, qty, fmt(exp_dt, lid), fmt(received, lid)))
        return lid

    for i in range(1, 31):
        home = "WH-EAST" if i <= 6 else WH_CODES[(i - 1) % 4]
        if i <= 6:
            specs = explicit[i]
        else:
            specs = [
                ("LOT-%04d-H1" % i, 900 + i * 10, ANCHOR + timedelta(days=20 + i)),
                ("LOT-%04d-H2" % i, 800 + i * 5, ANCHOR + timedelta(days=35 + i)),
                ("LOT-%04d-H3" % i, 700 + i, None),
            ]
        for code, qty, exp in specs:
            add_lot(code, "SKU-%03d" % i, home, qty, exp)
        alt_wh = "WH-SOUTH" if i <= 6 else WH_CODES[i % 4]
        if i <= 6:
            add_lot("LOT-%04d-S1" % i, "SKU-%03d" % i, alt_wh, 10 + i,
                    ANCHOR + timedelta(days=15 + i))
        else:
            add_lot("LOT-%04d-S1" % i, "SKU-%03d" % i, alt_wh, 700 + i,
                    ANCHOR + timedelta(days=25 + i))

    base_lot_count = len(lot_rows)
    assert base_lot_count == 114, base_lot_count

    def base_lot(idx):
        return lot_rows[idx - 1]

    # dirty lots: 6 formatting-variant duplicates + 4 exact duplicates
    variants = [
        (base_lot(1)[1], base_lot(1)[2], " wh-east ", base_lot(1)[4]),
        (base_lot(2)[1], "sku-001", base_lot(2)[3], base_lot(2)[4]),
        (base_lot(5)[1], base_lot(5)[2], "Wh-East", base_lot(5)[4]),
        (base_lot(6)[1], base_lot(6)[2], "  WH-EAST", base_lot(6)[4]),
        (base_lot(7)[1], " sku-002 ", base_lot(7)[3], base_lot(7)[4]),
        (base_lot(8)[1], base_lot(8)[2], "wh-east ", base_lot(8)[4]),
    ]
    for code, sku, wh, qty in variants:
        lid = len(lot_rows) + 1
        exp_dt = ANCHOR + timedelta(days=30)
        lot_rows.append((lid, code, sku, wh, qty, fmt(exp_dt, lid),
                         fmt(ANCHOR - timedelta(hours=lid), lid)))
    for src_id in (20, 21, 22, 23):
        src = base_lot(src_id)
        lid = len(lot_rows) + 1
        lot_rows.append((lid, src[1], src[2], src[3], src[4],
                         src[5], fmt(ANCHOR - timedelta(hours=lid), lid)))
    # 3 unknown sku
    for k in range(3):
        lid = len(lot_rows) + 1
        lot_rows.append((lid, "LOT-9000-%d" % k, "SKU-999", "WH-EAST", 10 + k,
                         fmt(utc_date(2027, 4, 1) + timedelta(days=k), lid),
                         fmt(ANCHOR - timedelta(hours=lid), lid)))
    # 2 unknown warehouse
    for k in range(2):
        lid = len(lot_rows) + 1
        lot_rows.append((lid, "LOT-9100-%d" % k, "SKU-002", "WH-XXX", 10 + k,
                         fmt(utc_date(2027, 4, 2) + timedelta(days=k), lid),
                         fmt(ANCHOR - timedelta(hours=lid), lid)))
    # 3 invalid qty
    for k, q in enumerate((-5, 0, -1)):
        lid = len(lot_rows) + 1
        lot_rows.append((lid, "LOT-9200-%d" % k, "SKU-002", "WH-EAST", q,
                         fmt(utc_date(2027, 4, 3) + timedelta(days=k), lid),
                         fmt(ANCHOR - timedelta(hours=lid), lid)))
    # 2 blank lot_code
    for k, code in enumerate(("", "   ")):
        lid = len(lot_rows) + 1
        lot_rows.append((lid, code, "SKU-002", "WH-EAST", 5 + k,
                         fmt(utc_date(2027, 4, 4) + timedelta(days=k), lid),
                         fmt(ANCHOR - timedelta(hours=lid), lid)))
    assert len(lot_rows) == 134, len(lot_rows)
    con.executemany("INSERT INTO legacy_lots VALUES (?,?,?,?,?,?,?)", lot_rows)

    # ---------- lots by (sku, warehouse) for legitimate allocations ----------
    lots_by_combo = {}
    for lid, code, sku, wh, qty, exp, rec in lot_rows[:base_lot_count]:
        lots_by_combo.setdefault((sku, wh), []).append(code)

    def home_wh(sku):
        return WH_CODES[(sku - 1) % 4]

    def alt_wh(sku):
        return WH_CODES[sku % 4]

    def pick_combo(sku, r):
        """SKU 7..30 的有效预留引用组合：2/3 走主仓，1/3 走次仓。"""
        wh = alt_wh(sku) if r % 3 == 0 else home_wh(sku)
        return (sku, wh)

    # ---------- reservations (3000 rows) ----------
    res_rows = []
    alloc_rows = []
    for r in range(1, 3001):
        sku_i = 7 + ((r * 7) % 24)
        sku = "SKU-%03d" % sku_i
        wh = pick_combo(sku_i, r)[1]
        lots = lots_by_combo[(sku, wh)]
        lot_code = lots[(r // 3) % len(lots)]
        qty = 1 + (r % 5)

        m = r % 20
        if m <= 15:
            if r % 8 == 0:
                status = "Reserved"
            elif r % 8 == 4:
                status = "open"
            else:
                status = "reserved"
        elif m <= 18:
            if r % 9 == 0:
                status = "Released"
            elif r % 9 == 3:
                status = "cancelled"
            else:
                status = "released"
        else:
            status = "PICKED" if r % 2 == 0 else "picked"

        order_no = "ORD-%05d" % r
        idem_key = None
        if r <= 10 or r % 3 == 0:
            idem_key = "legacy-%06d" % r
        created = ANCHOR + timedelta(minutes=r)
        updated = created + timedelta(minutes=30)
        is_released = m in (16, 17, 18)
        is_picked = m == 19
        released_at = updated + timedelta(minutes=10) if is_released else None
        picked_at = updated + timedelta(minutes=15) if is_picked else None
        res_rows.append([
            r, order_no, idem_key, sku, wh, qty, status,
            fmt(created, r), fmt(updated, r),
            fmt(released_at, r), fmt(picked_at, r),
        ])

    # dirty overrides 2901..2970
    for r in range(2901, 2926):
        q = -(r % 5) if r % 2 == 0 else 0
        res_rows[r - 1][5] = q
    for r in range(2926, 2941):
        res_rows[r - 1][3] = "SKU-999"
    for r in range(2941, 2951):
        res_rows[r - 1][4] = "WH-XXX"
    for r in range(2951, 2961):
        res_rows[r - 1][2] = "legacy-%06d" % (r - 2950)
    for r in range(2961, 2966):
        res_rows[r - 1][1] = "ORD-%05d" % (r - 2950)
    for r in range(2966, 2971):
        res_rows[r - 1][6] = "pending"

    # allocations only for legitimate rows (not the dirty 2901..2970)
    for r in range(1, 3001):
        if 2901 <= r <= 2970:
            continue
        row = res_rows[r - 1]
        sku_i = 7 + ((r * 7) % 24)
        wh = pick_combo(sku_i, r)[1]
        lots = lots_by_combo[("SKU-%03d" % sku_i, wh)]
        lot_code = lots[(r // 3) % len(lots)]
        alloc_rows.append((len(alloc_rows) + 1, r, lot_code, row[5]))
    assert len(alloc_rows) == 2930, len(alloc_rows)
    con.executemany(
        "INSERT INTO legacy_reservations VALUES (?,?,?,?,?,?,?,?,?,?,?)", res_rows)
    con.executemany(
        "INSERT INTO legacy_reservation_lots VALUES (?,?,?,?)", alloc_rows)

    # ---------- legacy_ledger (20000 valid + 40 dirty) ----------
    ledger_rows = []

    def make_ledger(rid, kind, sku, wh, lot_code, delta, ref_no, created):
        return [rid, kind, sku, wh, lot_code, delta, ref_no, fmt(created, rid)]

    for r in range(1, 20001):
        sku_i = 7 + ((r * 11) % 24)
        sku = "SKU-%03d" % sku_i
        wh = home_wh(sku_i)
        lots = lots_by_combo[(sku, wh)]
        lot_code = lots[(r // 2) % len(lots)]
        kind = "inbound" if r % 2 == 0 else "pick"
        q = 1 + (r % 9)
        delta = q if kind == "inbound" else -q
        created = ANCHOR - timedelta(minutes=(20001 - r))
        ledger_rows.append(make_ledger(
            r, kind, sku, wh, lot_code, delta, "LEG-%06d" % r, created))
    # 20 exact duplicates of ids 1..20（自然键相同，仅行 id 不同）
    for src in ledger_rows[:20]:
        nid = len(ledger_rows) + 1
        dup = list(src)
        dup[0] = nid
        ledger_rows.append(dup)
    # 10 unknown sku
    for k in range(10):
        nid = len(ledger_rows) + 1
        ledger_rows.append(make_ledger(
            nid, "inbound", "SKU-999", "WH-EAST", "LOT-0007-H1", 3,
            "LEG-D%03d" % k, ANCHOR - timedelta(hours=k + 1)))
    # 5 unknown kind
    for k in range(5):
        nid = len(ledger_rows) + 1
        ledger_rows.append(make_ledger(
            nid, "mystery", "SKU-007", "WH-EAST", "LOT-0007-H1", 2,
            "LEG-K%03d" % k, ANCHOR - timedelta(hours=k + 1)))
    # 5 invalid sign (inbound with negative delta)
    for k in range(5):
        nid = len(ledger_rows) + 1
        ledger_rows.append(make_ledger(
            nid, "inbound", "SKU-007", "WH-EAST", "LOT-0007-H1", -7,
            "LEG-S%03d" % k, ANCHOR - timedelta(hours=k + 1)))
    assert len(ledger_rows) == 20040, len(ledger_rows)
    con.executemany(
        "INSERT INTO legacy_ledger VALUES (?,?,?,?,?,?,?,?)", ledger_rows)
    con.commit()

    status_counts = {}
    for row in res_rows:
        status_counts[row[6]] = status_counts.get(row[6], 0) + 1

    summary = {
        "seed": SEED,
        "anchor": "2026-12-20T00:00:00Z",
        "source_rows": {
            "warehouses": len(wh_rows), "products": len(prod_rows),
            "lots": len(lot_rows), "reservations": len(res_rows),
            "reservation_lots": len(alloc_rows), "ledger": len(ledger_rows),
        },
        "base_lots": base_lot_count,
        "reservation_status_raw": status_counts,
        "sqlite": out_path,
    }
    con.close()
    return summary


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "legacy.sqlite3")
    summary = build(out)
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
