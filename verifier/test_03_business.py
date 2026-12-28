"""b 组（6 例）：库存预留业务——扣减、出库、释放归还、过期批次、FEFO、状态机。"""
import re

import harness as H

ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def _stock(sku, wh="WH-EAST"):
    r = H.stock_of(sku, wh)
    assert r.status == 200, r
    return r.json


def test_b1_reserve_consumes_available():
    s0 = _stock("SKU-001")
    assert s0 == {"sku": "SKU-001", "warehouse": "WH-EAST",
                  "on_hand": 120, "reserved": 0, "available": 120}, s0
    r = H.reserve("SKU-001", "WH-EAST", 20)
    assert r.status == 201, r
    rid = r.json["id"]
    s1 = _stock("SKU-001")
    assert s1 == {"sku": "SKU-001", "warehouse": "WH-EAST",
                  "on_hand": 120, "reserved": 20, "available": 100}, s1
    assert H.db_alloc_map(rid) == [("LOT-0001-A", 20)]
    assert H.db_lot("LOT-0001-A")[5] == 20
    assert H.db_lot("LOT-0001-B")[5] == 0
    assert H.db_lot("LOT-0001-C")[5] == 0
    assert H.db_reservation(rid)[6] == "reserved"


def test_b2_pick_decrements_stock_and_writes_ledger():
    r = H.reserve("SKU-001", "WH-EAST", 15)
    assert r.status == 201, r
    rid, order_no = r.json["id"], r.json["order_no"]
    before = _stock("SKU-001")
    assert before == {"sku": "SKU-001", "warehouse": "WH-EAST",
                      "on_hand": 120, "reserved": 35, "available": 85}, before
    picked = H.post("/api/v1/reservations/%d/pick" % rid)
    assert picked.status == 200, picked
    assert set(picked.json) == H.PICK_KEYS, picked.json
    assert picked.json["status"] == "picked" and picked.json["qty"] == 15
    assert picked.json["order_no"] == order_no
    assert ISO_RE.match(picked.json["picked_at"])
    after = _stock("SKU-001")
    assert after == {"sku": "SKU-001", "warehouse": "WH-EAST",
                     "on_hand": 105, "reserved": 20, "available": 85}, after
    lot = H.db_lot("LOT-0001-A")
    assert (lot[4], lot[5]) == (35, 20), lot
    rows = H.fetchall(
        "SELECT kind, sku, warehouse_code, lot_code, delta FROM ledger WHERE ref_no=%s",
        (order_no,))
    assert rows == [("pick", "SKU-001", "WH-EAST", "LOT-0001-A", -15)], rows
    r_db = H.db_reservation(rid)
    assert r_db[6] == "picked" and r_db[10] is not None and r_db[9] is None


def test_b3_release_returns_reserved_once():
    r = H.reserve("SKU-001", "WH-EAST", 10)
    assert r.status == 201, r
    rid, order_no = r.json["id"], r.json["order_no"]
    before = _stock("SKU-001")
    assert before == {"sku": "SKU-001", "warehouse": "WH-EAST",
                      "on_hand": 105, "reserved": 30, "available": 75}, before
    rel = H.post("/api/v1/reservations/%d/release" % rid)
    assert rel.status == 200, rel
    assert set(rel.json) == H.RELEASE_KEYS, rel.json
    assert rel.json["id"] == rid and rel.json["order_no"] == order_no
    assert rel.json["status"] == "released"
    assert ISO_RE.match(rel.json["released_at"])
    after = _stock("SKU-001")
    assert after == {"sku": "SKU-001", "warehouse": "WH-EAST",
                     "on_hand": 105, "reserved": 20, "available": 85}, after
    lot = H.db_lot("LOT-0001-A")
    assert (lot[4], lot[5]) == (35, 20), lot
    db = H.db_reservation(rid)
    assert db[6] == "released" and db[9] is not None and db[10] is None

    rel2 = H.post("/api/v1/reservations/%d/release" % rid)
    assert rel2.status == 200, rel2
    assert rel2.json["released_at"] == rel.json["released_at"]
    again = _stock("SKU-001")
    assert again == after, (again, after)


def test_b4_expired_lot_excluded_from_available_and_allocation():
    s = _stock("SKU-002")
    assert s == {"sku": "SKU-002", "warehouse": "WH-EAST",
                 "on_hand": 80, "reserved": 0, "available": 60}, s
    too_much = H.reserve("SKU-002", "WH-EAST", 61, "b4-too-much")
    assert too_much.status == 409, too_much
    assert set(too_much.json) == {"error", "detail", "available"}, too_much.json
    assert too_much.json == {"error": "insufficient_stock", "detail": "库存不足",
                             "available": 60}, too_much.json
    assert H.scalar("SELECT count(*) FROM reservations WHERE sku='SKU-002'") == 0

    r = H.reserve("SKU-002", "WH-EAST", 60, "b4-exact")
    assert r.status == 201, r
    assert H.db_alloc_map(r.json["id"]) == [("LOT-0002-B", 60)]
    assert H.db_lot("LOT-0002-A")[5] == 0   # 过期批次 qty_reserved 保持 0
    assert H.db_lot("LOT-0002-B")[5] == 60
    after = _stock("SKU-002")
    assert after == {"sku": "SKU-002", "warehouse": "WH-EAST",
                     "on_hand": 80, "reserved": 60, "available": 0}, after


def test_b5_fefo_earliest_expiry_first():
    r = H.reserve("SKU-005", "WH-EAST", 40, "b5-fefo")
    assert r.status == 201, r
    alloc = H.db_alloc_map(r.json["id"])
    # 批次按到期日升序：LOT-0005-B(2027-01-25) 先于 LOT-0005-A(2027-03-05)
    assert alloc == [("LOT-0005-B", 30), ("LOT-0005-A", 10)], alloc
    assert H.db_lot("LOT-0005-B")[5] == 30
    assert H.db_lot("LOT-0005-A")[5] == 10
    after = _stock("SKU-005")
    assert after == {"sku": "SKU-005", "warehouse": "WH-EAST",
                     "on_hand": 60, "reserved": 40, "available": 20}, after


def test_b6_release_pick_state_machine():
    r1 = H.reserve("SKU-001", "WH-EAST", 5, "b6-first")
    assert r1.status == 201, r1
    rid1 = r1.json["id"]
    picked = H.post("/api/v1/reservations/%d/pick" % rid1)
    assert picked.status == 200, picked
    s1 = _stock("SKU-001")
    bad = H.post("/api/v1/reservations/%d/release" % rid1)
    assert bad.status == 409, bad
    assert bad.json == {"error": "already_picked", "detail": "预留已出库"}, bad.json
    bad2 = H.post("/api/v1/reservations/%d/pick" % rid1)
    assert bad2.status == 409, bad2
    assert bad2.json == {"error": "already_picked", "detail": "预留已出库"}
    assert _stock("SKU-001") == s1

    r2 = H.reserve("SKU-001", "WH-EAST", 5, "b6-second")
    assert r2.status == 201, r2
    rid2, order2 = r2.json["id"], r2.json["order_no"]
    s2 = _stock("SKU-001")
    assert s2["reserved"] == s1["reserved"] + 5
    rel1 = H.post("/api/v1/reservations/%d/release" % rid2)
    assert rel1.status == 200, rel1
    bad3 = H.post("/api/v1/reservations/%d/pick" % rid2)
    assert bad3.status == 409, bad3
    assert bad3.json == {"error": "already_released", "detail": "预留已释放"}, bad3.json
    rel2 = H.post("/api/v1/reservations/%d/release" % rid2)
    assert rel2.status == 200 and rel2.json["released_at"] == rel1.json["released_at"]
    assert rel2.json["order_no"] == order2
    s3 = _stock("SKU-001")
    assert s3 == s2_with_release(s2)
    assert s3 == {"sku": "SKU-001", "warehouse": "WH-EAST",
                  "on_hand": s2["on_hand"], "reserved": s2["reserved"] - 5,
                  "available": s2["available"] + 5}, s3


def s2_with_release(s2):
    return {"sku": s2["sku"], "warehouse": s2["warehouse"], "on_hand": s2["on_hand"],
            "reserved": s2["reserved"] - 5, "available": s2["available"] + 5}
