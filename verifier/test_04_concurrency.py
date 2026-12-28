"""r 组（6 例）：并发互斥与幂等——超卖、幂等键、跨进程、重复释放/出库。"""
import harness as H


def _stock(sku, wh="WH-EAST"):
    r = H.stock_of(sku, wh)
    assert r.status == 200, r
    return r.json


def test_r1_concurrent_reserve_never_oversells():
    s0 = _stock("SKU-003")
    assert s0 == {"sku": "SKU-003", "warehouse": "WH-EAST",
                  "on_hand": 100, "reserved": 0, "available": 100}, s0
    results, errors = H.concurrent(
        lambda i: H.reserve("SKU-003", "WH-EAST", 30, "r1-key-%02d" % i), 10)
    assert not errors, errors
    codes = [r.status for r in results]
    assert codes.count(201) == 3 and codes.count(409) == 7, (codes, results)
    for r in results:
        if r.status == 409:
            assert r.json["error"] == "insufficient_stock", r.json
            assert isinstance(r.json.get("available"), int) and r.json["available"] >= 0

    after = _stock("SKU-003")
    assert after == {"sku": "SKU-003", "warehouse": "WH-EAST",
                     "on_hand": 100, "reserved": 90, "available": 10}, after
    assert H.scalar("SELECT count(*) FROM reservations WHERE sku='SKU-003'") == 3
    assert H.scalar(
        "SELECT COALESCE(SUM(a.qty),0) FROM reservation_lots a "
        "JOIN reservations r ON r.id=a.reservation_id WHERE r.sku='SKU-003'") == 90
    lot = H.db_lot("LOT-0003-A")
    assert (lot[4], lot[5]) == (100, 90), lot
    bad = H.scalar(
        "SELECT count(*) FROM lots WHERE qty_reserved > qty_on_hand OR qty_reserved < 0")
    assert bad == 0


def test_r2_concurrent_same_idem_key_single_row():
    key = "r2-idem-key"
    results, errors = H.concurrent(
        lambda i: H.reserve("SKU-004", "WH-EAST", 5, key), 10)
    assert not errors, errors
    codes = [r.status for r in results]
    assert codes.count(201) == 1 and codes.count(200) == 9, (codes, results)
    ids = {r.json["id"] for r in results}
    order_nos = {r.json["order_no"] for r in results}
    created = {r.json["created_at"] for r in results}
    assert len(ids) == 1 and len(order_nos) == 1 and len(created) == 1, (
        ids, order_nos, created)
    assert H.scalar("SELECT count(*) FROM reservations WHERE idem_key=%s", (key,)) == 1
    row = H.fetchone(
        "SELECT id, qty, status FROM reservations WHERE idem_key=%s", (key,))
    assert row[1] == 5 and row[2] == "reserved"
    assert H.db_lot("LOT-0004-A")[5] == 5


def test_r3_idem_conflict_on_different_payload():
    key = "r3-idem-key"
    first = H.reserve("SKU-005", "WH-EAST", 5, key)
    assert first.status == 201, first
    rid = first.json["id"]
    conflict = H.reserve("SKU-005", "WH-EAST", 7, key)
    assert conflict.status == 409, conflict
    assert conflict.json == {
        "error": "idem_conflict", "detail": "幂等键已被不同请求使用"}, conflict.json
    conflict2 = H.reserve("SKU-005", "WH-SOUTH", 5, key)
    assert conflict2.status == 409 and conflict2.json["error"] == "idem_conflict", conflict2
    assert H.scalar("SELECT count(*) FROM reservations WHERE idem_key=%s", (key,)) == 1
    db = H.db_reservation(rid)
    assert db[5] == 5 and db[6] == "reserved" and db[4] == "WH-EAST"
    assert H.db_lot("LOT-0005-A")[5] == 15
    assert H.db_lot("LOT-0005-B")[5] == 30


def test_r4_idem_persists_across_processes():
    H.start_secondary()
    try:
        key = "r4-cross-process"
        first = H.reserve("SKU-004", "WH-EAST", 5, key)
        assert first.status == 201, first
        body = first.json
        replay = H.reserve("SKU-004", "WH-EAST", 5, key, port=H.SECONDARY_PORT)
        assert replay.status == 200, replay
        assert replay.json["id"] == body["id"]
        assert replay.json["order_no"] == body["order_no"]
        assert replay.json["created_at"] == body["created_at"]
        assert replay.json["status"] == "reserved"
        conflict = H.reserve("SKU-004", "WH-EAST", 6, key, port=H.SECONDARY_PORT)
        assert conflict.status == 409, conflict
        assert conflict.json["error"] == "idem_conflict"
        assert H.scalar("SELECT count(*) FROM reservations WHERE idem_key=%s", (key,)) == 1
        assert H.db_lot("LOT-0004-A")[5] == 10
    finally:
        H.stop_secondary()


def test_r5_concurrent_release_returns_stock_once():
    r = H.reserve("SKU-005", "WH-EAST", 10, "r5-release-key")
    assert r.status == 201, r
    rid, order_no = r.json["id"], r.json["order_no"]
    before = _stock("SKU-005")
    assert before == {"sku": "SKU-005", "warehouse": "WH-EAST",
                      "on_hand": 60, "reserved": 55, "available": 5}, before
    results, errors = H.concurrent(
        lambda i: H.post("/api/v1/reservations/%d/release" % rid), 8)
    assert not errors, errors
    assert all(x.status == 200 for x in results), results
    released = {x.json["released_at"] for x in results}
    assert len(released) == 1, released
    for x in results:
        assert set(x.json) == H.RELEASE_KEYS and x.json["status"] == "released"
        assert x.json["order_no"] == order_no
    after = _stock("SKU-005")
    assert after == {"sku": "SKU-005", "warehouse": "WH-EAST",
                     "on_hand": 60, "reserved": 45, "available": 15}, after
    assert H.db_lot("LOT-0005-A")[5] == 15
    assert H.db_lot("LOT-0005-B")[5] == 30
    again = H.post("/api/v1/reservations/%d/release" % rid)
    assert again.status == 200 and again.json["released_at"] in released
    assert _stock("SKU-005") == after
    assert H.db_reservation(rid)[6] == "released"


def test_r6_concurrent_pick_happens_once():
    r = H.reserve("SKU-006", "WH-EAST", 20, "r6-pick-key")
    assert r.status == 201, r
    rid, order_no = r.json["id"], r.json["order_no"]
    before = _stock("SKU-006")
    assert before == {"sku": "SKU-006", "warehouse": "WH-EAST",
                      "on_hand": 120, "reserved": 20, "available": 100}, before
    results, errors = H.concurrent(
        lambda i: H.post("/api/v1/reservations/%d/pick" % rid), 8)
    assert not errors, errors
    codes = [x.status for x in results]
    assert codes.count(200) == 1 and codes.count(409) == 7, (codes, results)
    winner = [x for x in results if x.status == 200][0]
    assert set(winner.json) == H.PICK_KEYS and winner.json["status"] == "picked"
    assert winner.json["qty"] == 20 and winner.json["order_no"] == order_no
    for x in results:
        if x.status == 409:
            assert x.json == {"error": "already_picked", "detail": "预留已出库"}, x.json
    after = _stock("SKU-006")
    assert after == {"sku": "SKU-006", "warehouse": "WH-EAST",
                     "on_hand": 100, "reserved": 0, "available": 100}, after
    rows = H.fetchall(
        "SELECT kind, sku, warehouse_code, lot_code, delta FROM ledger WHERE ref_no=%s",
        (order_no,))
    assert rows == [("pick", "SKU-006", "WH-EAST", "LOT-0006-A", -20)], rows
    lot = H.db_lot("LOT-0006-A")
    assert (lot[4], lot[5]) == (60, 0), lot
    assert H.db_lot("LOT-0006-B")[4] == 40
