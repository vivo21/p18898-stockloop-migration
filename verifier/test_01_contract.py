"""c 组（7 例）：对外接口契约——字段集、分页、错误体、编号格式。"""
import re

import harness as H

ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
ORDER_RE = re.compile(r"^RSV-\d{6}$")


def test_c1_warehouses_and_products_contract():
    r = H.get("/api/v1/warehouses")
    assert r.status == 200, r
    assert set(r.json) == {"items"}
    items = r.json["items"]
    assert len(items) == 4
    for it in items:
        assert set(it) == H.WAREHOUSE_KEYS, it
    assert [i["code"] for i in items] == ["WH-EAST", "WH-SOUTH", "WH-NORTH", "WH-WEST"]
    assert [i["id"] for i in items] == [1, 2, 3, 4]
    assert items[0] == {"id": 1, "code": "WH-EAST", "name": "华东仓", "city": "上海"}

    r = H.get("/api/v1/products?page=1&page_size=10")
    assert r.status == 200, r
    assert set(r.json) == H.ENVELOPE_KEYS
    assert r.json["page"] == 1 and r.json["page_size"] == 10
    assert r.json["total"] == 30 and r.json["total_pages"] == 3
    rows = r.json["items"]
    assert len(rows) == 10
    for it in rows:
        assert set(it) == H.PRODUCT_KEYS, it
    assert [i["sku"] for i in rows] == ["SKU-%03d" % i for i in range(1, 11)]
    assert rows[0]["name"] == "不锈钢螺栓 M6" and rows[0]["unit"] == "件"

    r = H.get("/api/v1/products?page=3&page_size=10")
    assert [i["sku"] for i in r.json["items"]] == ["SKU-%03d" % i for i in range(21, 31)]


def test_c2_stock_contract_and_expired_exclusion():
    r = H.stock_of("SKU-001", "WH-EAST")
    assert r.status == 200, r
    assert set(r.json) == H.STOCK_KEYS
    assert r.json == {"sku": "SKU-001", "warehouse": "WH-EAST",
                      "on_hand": 120, "reserved": 0, "available": 120}, r.json

    r = H.stock_of("SKU-002", "WH-EAST")
    assert r.status == 200, r
    assert r.json == {"sku": "SKU-002", "warehouse": "WH-EAST",
                      "on_hand": 80, "reserved": 0, "available": 60}, r.json

    r = H.stock_of("SKU-999", "WH-EAST")
    assert r.status == 404 and set(r.json) == {"error", "detail"}, r
    assert r.json == {"error": "sku_not_found", "detail": "商品不存在"}
    r = H.stock_of("SKU-001", "WH-XXX")
    assert r.status == 404 and r.json == {"error": "warehouse_not_found", "detail": "仓库不存在"}
    r = H.get("/api/v1/stock/SKU-001")
    assert r.status == 404 and r.json["error"] == "warehouse_not_found"


def test_c3_reservation_create_and_detail_contract():
    r = H.reserve("SKU-004", "WH-EAST", 3)
    assert r.status == 201, r
    assert set(r.json) == H.CREATE_KEYS, r.json
    body = r.json
    assert body["order_no"] == "RSV-%06d" % body["id"]
    assert ORDER_RE.match(body["order_no"])
    assert ISO_RE.match(body["created_at"]), body["created_at"]
    assert body["sku"] == "SKU-004" and body["warehouse"] == "WH-EAST"
    assert body["qty"] == 3 and body["status"] == "reserved"

    d = H.get("/api/v1/reservations/%d" % body["id"])
    assert d.status == 200, d
    assert set(d.json) == H.DETAIL_KEYS, d.json
    assert d.json["id"] == body["id"] and d.json["order_no"] == body["order_no"]
    assert d.json["sku"] == "SKU-004" and d.json["warehouse"] == "WH-EAST"
    assert d.json["qty"] == 3 and d.json["status"] == "reserved"
    assert d.json["idem_key"] is None
    assert d.json["created_at"] == body["created_at"]
    assert ISO_RE.match(d.json["updated_at"])
    assert d.json["released_at"] is None and d.json["picked_at"] is None


def test_c4_error_bodies_and_validation():
    r = H.post("/api/v1/reservations", {})
    assert r.status == 422, r
    assert set(r.json) == {"error", "fields"}
    assert r.json["error"] == "validation_failed"
    names = {f["field"] for f in r.json["fields"]}
    assert names == {"sku", "warehouse", "qty"}, names
    for f in r.json["fields"]:
        assert set(f) == {"field", "message"}

    r = H.post("/api/v1/reservations", {"sku": "SKU-004", "warehouse": "WH-EAST", "qty": "5"})
    assert r.status == 422 and r.json["fields"] == [{"field": "qty", "message": "必须为正整数"}]
    r = H.post("/api/v1/reservations", {"sku": "SKU-004", "warehouse": "WH-EAST", "qty": 0})
    assert r.status == 422 and r.json["fields"][0]["field"] == "qty"
    r = H.post("/api/v1/reservations",
               {"sku": "SKU-004", "warehouse": "WH-EAST", "qty": 1, "idem_key": "x" * 65})
    assert r.status == 422 and r.json["fields"] == [
        {"field": "idem_key", "message": "必须为非空字符串，最长 64 个字符"}]
    r = H.post("/api/v1/reservations",
               {"sku": "SKU-004", "warehouse": "WH-EAST", "qty": 1, "idem_key": ""})
    assert r.status == 422 and r.json["fields"][0]["field"] == "idem_key"

    r = H.post("/api/v1/reservations", {"sku": "SKU-999", "warehouse": "WH-EAST", "qty": 1})
    assert r.status == 404 and r.json == {"error": "sku_not_found", "detail": "商品不存在"}
    r = H.post("/api/v1/reservations", {"sku": "SKU-004", "warehouse": "WH-XXX", "qty": 1})
    assert r.status == 404 and r.json == {
        "error": "warehouse_not_found", "detail": "仓库不存在"}

    r = H.get("/api/v1/reservations/not-a-number")
    assert r.status == 404 and r.json == {"error": "reservation_not_found", "detail": "预留不存在"}
    r = H.get("/api/v1/reservations/999999999")
    assert r.status == 404 and r.json["error"] == "reservation_not_found"

    r = H.get("/api/v1/products?page=0&page_size=101")
    assert r.status == 422 and r.json["error"] == "validation_failed"
    assert {f["field"] for f in r.json["fields"]} == {"page", "page_size"}
    assert {f["message"] for f in r.json["fields"]} == {"必须为正整数", "必须在 1 到 100 之间"}

    r = H.get("/api/v1/ledger?kind=bogus")
    assert r.status == 422 and r.json["fields"] == [
        {"field": "kind", "message": "必须是 inbound 或 pick"}]

    r = H.get("/api/v1/nope")
    assert r.status == 404 and r.json == {"error": "not_found", "detail": "接口不存在"}


def test_c5_products_filter_and_pagination_bounds():
    r = H.get("/api/v1/products?sku=ignored&q=SKU-030")
    assert r.status == 200 and r.json["total"] == 1
    assert r.json["items"][0]["sku"] == "SKU-030"
    r = H.get("/api/v1/products?q=%E8%9E%BA%E6%AF%8D")  # 螺母（URL 编码）
    assert r.status == 200 and r.json["total"] == 1
    assert r.json["items"][0]["sku"] == "SKU-002"
    assert r.json["items"][0]["name"] == "不锈钢螺母 M8"
    r = H.get("/api/v1/products?q=%E4%B8%8D%E5%AD%98%E5%9C%A8")
    assert r.status == 200 and r.json["total"] == 0 and r.json["items"] == []
    assert r.json["total_pages"] == 0
    r = H.get("/api/v1/products?page=99&page_size=20")
    assert r.status == 200 and r.json["items"] == [] and r.json["total"] == 30
    assert r.json["total_pages"] == 2
    r = H.get("/api/v1/products?q=" + "a" * 51)
    assert r.status == 422 and r.json["fields"] == [{"field": "q", "message": "最长 50 个字符"}]


def test_c6_ledger_contract_and_sorting():
    created = H.reserve("SKU-006", "WH-EAST", 3)
    assert created.status == 201, created
    rid, order_no = created.json["id"], created.json["order_no"]
    picked = H.post("/api/v1/reservations/%d/pick" % rid)
    assert picked.status == 200, picked

    r = H.get("/api/v1/ledger?sku=SKU-006&warehouse=WH-EAST&kind=pick&page=1&page_size=20")
    assert r.status == 200, r
    assert set(r.json) == H.ENVELOPE_KEYS
    assert r.json["page"] == 1 and r.json["page_size"] == 20
    assert r.json["total"] == 1 and r.json["total_pages"] == 1
    item = r.json["items"][0]
    assert set(item) == H.LEDGER_ITEM_KEYS, item
    assert item["kind"] == "pick" and item["delta"] == -3
    assert item["sku"] == "SKU-006" and item["warehouse"] == "WH-EAST"
    assert item["lot_code"] == "LOT-0006-A"
    assert item["ref_no"] == order_no
    assert item["product_name"] == "标签纸 50x30"
    assert item["warehouse_name"] == "华东仓"
    assert ISO_RE.match(item["created_at"]), item["created_at"]
    assert isinstance(item["id"], int)

    r = H.get("/api/v1/ledger?kind=bogus")
    assert r.status == 422
    r = H.get("/api/v1/ledger?page=-1")
    assert r.status == 422 and r.json["fields"][0]["field"] == "page"


def test_c7_null_idem_and_numbering():
    a = H.reserve("SKU-004", "WH-EAST", 2)
    b = H.reserve("SKU-004", "WH-EAST", 2)
    assert a.status == 201 and b.status == 201, (a, b)
    assert a.json["id"] != b.json["id"]
    assert a.json["order_no"] == "RSV-%06d" % a.json["id"]
    assert b.json["order_no"] == "RSV-%06d" % b.json["id"]
    assert ORDER_RE.match(a.json["order_no"]) and ORDER_RE.match(b.json["order_no"])
    for resp in (a, b):
        d = H.get("/api/v1/reservations/%d" % resp.json["id"])
        assert d.status == 200 and d.json["idem_key"] is None
        assert d.json["status"] == "reserved"
