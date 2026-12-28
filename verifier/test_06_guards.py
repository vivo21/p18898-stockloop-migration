"""g 组（3 例）：回归保护——空幂等键、方法与 404 口径、旧库夹具未被改动。"""
import hashlib

import harness as H

SEED_SHA256 = "3df641d11397146a607c1e1f784c9d1695bf410579fe92ed5a28266bc79c961e"
LEGACY_VIEWS_SHA256 = "2381043d422ccab000347dcc40e41ae60ca30dceee0c1e5780e58a71c94f700c"


def test_g1_null_idem_allows_independent_reservations():
    before = H.stock_of("SKU-005", "WH-EAST").json
    a = H.reserve("SKU-005", "WH-EAST", 2)
    b = H.reserve("SKU-005", "WH-EAST", 2)
    assert a.status == 201 and b.status == 201, (a, b)
    assert a.json["id"] != b.json["id"]
    assert a.json["order_no"] != b.json["order_no"]
    for resp in (a, b):
        assert H.scalar("SELECT count(*) FROM reservations WHERE id=%s AND idem_key IS NULL",
                        (resp.json["id"],)) == 1
    after = H.stock_of("SKU-005", "WH-EAST").json
    assert after == {"sku": "SKU-005", "warehouse": "WH-EAST",
                     "on_hand": before["on_hand"],
                     "reserved": before["reserved"] + 4,
                     "available": before["available"] - 4}, (before, after)


def test_g2_method_and_not_found_regression():
    r = H.get("/api/v1/nope")
    assert r.status == 404 and r.json == {"error": "not_found", "detail": "接口不存在"}
    r = H.post("/api/v1/warehouses", {})
    assert r.status == 405 and r.json == {"error": "method_not_allowed"}
    r = H.get("/api/v1/reservations")
    assert r.status == 405 and r.json == {"error": "method_not_allowed"}
    r = H.api("DELETE", "/api/v1/products")
    assert r.status == 405 and r.json == {"error": "method_not_allowed"}
    r = H.get("/api/v1/products?page=x")
    assert r.status == 422 and r.json["fields"] == [
        {"field": "page", "message": "必须为正整数"}]
    r = H.get("/api/v1/reservations/0")
    assert r.status == 404 and r.json == {"error": "reservation_not_found", "detail": "预留不存在"}


def test_g3_legacy_fixture_untouched():
    seed = H.ROOT / "legacy" / "seed_legacy.py"
    views = H.ROOT / "legacy" / "legacy_site" / "views.py"
    assert hashlib.sha256(seed.read_bytes()).hexdigest() == SEED_SHA256, "legacy 种子生成器被改动"
    assert hashlib.sha256(views.read_bytes()).hexdigest() == LEGACY_VIEWS_SHA256, "legacy 契约实现被改动"
