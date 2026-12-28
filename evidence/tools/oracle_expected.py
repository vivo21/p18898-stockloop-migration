"""Independent oracle over legacy sqlite: apply TASK rules and dump expected numbers."""
import sqlite3, json
from collections import defaultdict

c = sqlite3.connect(r"D:\ClawHunt\deliverables\p18898-stockloop-migration\legacy\legacy.sqlite3")
c.row_factory = sqlite3.Row

def norm(s):
    return (s or "").strip().upper()

wh = {}
for r in c.execute("select * from legacy_warehouses order by id"):
    code = norm(r["code"])
    if not code or code in wh: continue
    wh[code] = dict(id=r["id"], code=code, name=r["name"], city=r["city"])

prod = {}
for r in c.execute("select * from legacy_products order by id"):
    sku = norm(r["sku"])
    if not sku or sku in prod: continue
    prod[sku] = dict(id=r["id"], sku=sku, name=r["name"], category=r["category"], unit=r["unit"])

lots = {}
lotq = {}
q = {"lots": defaultdict(int), "reservations": defaultdict(int), "ledger": defaultdict(int), "products": defaultdict(int), "warehouses": defaultdict(int)}
for r in c.execute("select * from legacy_lots order by id"):
    code = (r["lot_code"] or "").strip()
    sku = norm(r["sku"]); w = norm(r["warehouse_code"]); qty = r["qty_on_hand"]
    if not code: q["lots"]["blank_lot_code"] += 1; continue
    key = (code, sku, w)
    if key in lots: q["lots"]["duplicate"] += 1; continue
    if sku not in prod: q["lots"]["unknown_sku"] += 1; continue
    if w not in wh: q["lots"]["unknown_warehouse"] += 1; continue
    if qty is None or qty <= 0: q["lots"]["invalid_qty"] += 1; continue
    lots[key] = dict(id=r["id"], lot_code=code, sku=sku, wh=w, qty=qty)

res = {}
for r in c.execute("select * from legacy_reservations order by id"):
    order_no = r["order_no"]; idem = r["idem_key"]
    sku = norm(r["sku"]); w = norm(r["warehouse_code"]); qty = r["qty"]; st = (r["status"] or "").strip().lower()
    if qty is None or qty <= 0: q["reservations"]["invalid_qty"] += 1; continue
    if sku not in prod: q["reservations"]["unknown_sku"] += 1; continue
    if w not in wh: q["reservations"]["unknown_warehouse"] += 1; continue
    if st in ("open", "reserved"): nst = "reserved"
    elif st in ("released", "cancelled"): nst = "released"
    elif st == "picked": nst = "picked"
    else: q["reservations"]["unknown_status"] += 1; continue
    if order_no in {v["order_no"] for v in res.values()}: q["reservations"]["duplicate_order_no"] += 1; continue
    if idem is not None and any(v["idem_key"] == idem for v in res.values()): q["reservations"]["duplicate_idem"] += 1; continue
    res[r["id"]] = dict(id=r["id"], order_no=order_no, idem_key=idem, sku=sku, wh=w, qty=qty, status=nst)

# allocations
alloc = defaultdict(int)  # (reservation_id, lot_code) -> qty
skipped_inactive = 0
for r in c.execute("select * from legacy_reservation_lots order by id"):
    rid = r["reservation_id"]; lc = r["lot_code"]; qty = r["qty"]
    if rid not in res: continue
    if res[rid]["status"] != "reserved":
        skipped_inactive += 1; continue
    alloc[(rid, lc)] += qty

# qty_reserved per (lot_code, sku, wh)
lot_by_code = {}
for key, v in lots.items():
    lot_by_code[(v["lot_code"], v["sku"], v["wh"])] = v
reserved = defaultdict(int)
missing_alloc_lots = 0
for (rid, lc), qty in alloc.items():
    r = res[rid]
    k = (lc, r["sku"], r["wh"])
    if k not in lot_by_code:
        missing_alloc_lots += 1; continue
    reserved[k] += qty

print("warehouses", len(wh), "products", len(prod), "lots", len(lots))
print("dups", {k: v for k, v in q.items() if v})
print("reservations", len(res), "status", {s: sum(1 for v in res.values() if v["status"] == s) for s in ("reserved", "released", "picked")})
print("alloc pairs", len(alloc), "skipped_inactive", skipped_inactive, "missing_alloc_lots", missing_alloc_lots, "sum alloc", sum(alloc.values()))
print("reserved sum", sum(reserved.values()), "max reserved per lot", max(reserved.values()), "min lot qty", min(v["qty"] for v in lots.values()))
print("invariant violated", [(k, reserved[k], lots[k]["qty"]) for k in reserved if reserved[k] > lots[k]["qty"]][:5])
# sample lot reserved
for lc in ("LOT-0007-H1", "LOT-0007-S1", "LOT-0008-H1", "LOT-0019-S1", "LOT-0030-H1"):
    hits = [(k, reserved[k]) for k in reserved if k[0] == lc]
    print("lot", lc, "reserved", hits)
# ledger
kinds = defaultdict(int)
for r in c.execute("select * from legacy_ledger order by id"):
    pass
print("sum active reservation qty", sum(v["qty"] for v in res.values() if v["status"] == "reserved"))
