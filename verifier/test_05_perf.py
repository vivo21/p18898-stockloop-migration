"""p 组（2 例）：查询条数——/ledger 不得逐行查名称（X-Stockloop-Queries 契约）。"""
import harness as H


def _queries(resp):
    raw = resp.header("X-Stockloop-Queries")
    assert raw is not None and str(raw).strip().isdigit(), (
        "缺少 X-Stockloop-Queries 响应头", resp.status, resp.text[:200])
    return int(raw)


def test_p1_ledger_page_no_n_plus_one():
    r = H.get("/api/v1/ledger?page=1&page_size=50")
    assert r.status == 200, r
    assert set(r.json) == H.ENVELOPE_KEYS
    items = r.json["items"]
    assert len(items) == 50, len(items)
    db_total = H.scalar("SELECT count(*) FROM ledger")
    assert r.json["total"] == db_total == 20003, (r.json["total"], db_total)
    q = _queries(r)
    assert q <= 4, "ledger 列表请求执行了 %d 条 SQL（上限 4）" % q
    for it in items:
        assert set(it) == H.LEDGER_ITEM_KEYS, it
        assert it["product_name"], it
        assert it["warehouse_name"], it
    latest = H.scalar("SELECT ref_no FROM ledger ORDER BY id DESC LIMIT 1")
    assert items[0]["ref_no"] == latest, (items[0]["ref_no"], latest)
    assert items[0]["kind"] == "pick" and items[0]["delta"] < 0
    legacy_items = [it for it in items if it["ref_no"].startswith("LEG-")]
    assert len(legacy_items) == 47, len(legacy_items)
    legacy_ids = [it["id"] for it in items]
    assert legacy_ids == sorted(legacy_ids, reverse=True)


def test_p2_filters_and_products_query_bounds():
    r = H.get("/api/v1/ledger?kind=inbound&page=2&page_size=20")
    assert r.status == 200, r
    assert r.json["total"] == 10000 and r.json["total_pages"] == 500
    assert len(r.json["items"]) == 20
    assert all(it["kind"] == "inbound" for it in r.json["items"])
    assert all(it["delta"] > 0 for it in r.json["items"])
    q = _queries(r)
    assert q <= 4, "ledger 过滤请求执行了 %d 条 SQL（上限 4）" % q
    ordered = sorted(r.json["items"], key=lambda it: (it["created_at"], it["id"]), reverse=True)
    assert [it["id"] for it in r.json["items"]] == [it["id"] for it in ordered]

    p = H.get("/api/v1/products?page=1&page_size=20")
    assert p.status == 200 and len(p.json["items"]) == 20
    q = _queries(p)
    assert q <= 3, "products 列表请求执行了 %d 条 SQL（上限 3）" % q
    for it in p.json["items"]:
        assert set(it) == H.PRODUCT_KEYS
