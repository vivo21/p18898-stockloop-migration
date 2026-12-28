"""m 组（6 例）：旧 SQLite -> PostgreSQL 数据迁移的完整性、报告、时区、幂等与并发锁。"""
from datetime import datetime, timezone

import harness as H

SOURCE_ROWS = {
    "warehouses": 5, "products": 34, "lots": 134,
    "reservations": 3000, "reservation_lots": 2930, "ledger": 20040,
}
IMPORTED = {
    "warehouses": 4, "products": 30, "lots": 114,
    "reservations": 2930, "reservation_lots": 2342, "ledger": 20000,
}
DUPLICATES = {"warehouses": 1, "products": 2, "lots": 10, "reservations": 15, "ledger": 20}
QUARANTINED = {
    "products": {"blank_sku": 2},
    "lots": {"blank_lot_code": 2, "invalid_qty": 3, "unknown_sku": 3, "unknown_warehouse": 2},
    "reservations": {
        "duplicate_idem": 10, "duplicate_order_no": 5, "invalid_qty": 25,
        "unknown_sku": 15, "unknown_warehouse": 10, "unknown_status": 5,
    },
    "ledger": {"invalid_delta": 5, "invalid_kind": 5, "unknown_sku": 10},
}


def _epoch(y, m, d, hh=0, mm=0):
    return int(datetime(y, m, d, hh, mm, 0, tzinfo=timezone.utc).timestamp() * 1000)


def test_m1_imported_counts_and_clean_rows():
    assert H.scalar("SELECT count(*) FROM warehouses") == 4
    assert H.scalar("SELECT count(*) FROM products") == 30
    assert H.scalar("SELECT count(*) FROM products WHERE sku='SKU-005'") == 1
    assert H.scalar("SELECT count(*) FROM lots") == 114
    assert H.scalar("SELECT count(*) FROM lots WHERE sku='SKU-999' OR warehouse_code='WH-XXX'") == 0
    assert H.scalar("SELECT count(*) FROM lots WHERE qty_on_hand <= 0 OR btrim(lot_code)=''") == 0

    rows = H.fetchall(
        "SELECT status, count(*) FROM reservations WHERE order_no LIKE 'ORD-%' "
        "GROUP BY status ORDER BY status")
    assert rows == [("picked", 147), ("released", 441), ("reserved", 2342)], rows
    assert H.scalar("SELECT count(*) FROM reservations WHERE order_no LIKE 'ORD-%'") == 2930
    assert H.scalar("SELECT count(*) FROM reservations WHERE id BETWEEN 2901 AND 2970") == 0

    assert H.scalar(
        "SELECT count(*) FROM reservation_lots a JOIN reservations r ON r.id=a.reservation_id "
        "WHERE r.order_no LIKE 'ORD-%'") == 2342
    assert H.scalar(
        "SELECT COALESCE(SUM(a.qty),0) FROM reservation_lots a JOIN reservations r "
        "ON r.id=a.reservation_id WHERE r.order_no LIKE 'ORD-%'") == 6732
    assert H.fetchall(
        "SELECT kind, count(*) FROM ledger WHERE ref_no LIKE 'LEG-%' GROUP BY kind ORDER BY kind"
    ) == [("inbound", 10000), ("pick", 10000)]
    assert H.scalar("SELECT count(*) FROM ledger WHERE kind NOT IN ('inbound','pick')") == 0
    assert H.scalar("SELECT count(*) FROM ledger WHERE ref_no LIKE 'LEG-%'") == 20000

    assert H.scalar("SELECT count(*) FROM migration_runs WHERE direction='up'") == 1


def test_m2_migration_report_exact():
    first = H.STATE["first_migration"]
    assert first is not None and first["returncode"] == 0, first
    stdout_obj = H.last_json_line(first["stdout"])
    assert stdout_obj is not None, first["stdout"][-1000:]
    assert stdout_obj.get("status") == "up", stdout_obj
    assert stdout_obj.get("imported") == IMPORTED, stdout_obj.get("imported")

    row = H.fetchone(
        "SELECT report, started_at, finished_at FROM migration_runs WHERE direction='up' "
        "ORDER BY id DESC LIMIT 1")
    assert row is not None
    report, started_at, finished_at = row
    assert started_at is not None and finished_at is not None
    assert report.get("status") == "up", report.get("status")
    assert report.get("source_rows") == SOURCE_ROWS, report.get("source_rows")
    assert report.get("imported") == IMPORTED, report.get("imported")
    dups = {k: v for k, v in (report.get("duplicates_collapsed") or {}).items() if v}
    assert dups == DUPLICATES, dups
    quar = {}
    for table, reasons in (report.get("quarantined") or {}).items():
        nonzero = {k: v for k, v in (reasons or {}).items() if v}
        if nonzero:
            quar[table] = nonzero
    assert quar == QUARANTINED, quar
    assert report.get("skipped_inactive_allocations") == 588, report.get(
        "skipped_inactive_allocations")


def test_m3_legacy_timestamps_normalized_to_utc():
    anchor = H.ANCHOR_MS
    rec1 = H.scalar("SELECT received_at FROM lots WHERE id=1")
    assert H.epoch_ms(rec1) == anchor - 3600 * 1000  # 旧库不带时区，按 Asia/Shanghai 解析
    assert rec1.tzinfo is not None
    exp1 = H.scalar("SELECT expires_at FROM lots WHERE id=1")
    assert H.epoch_ms(exp1) == _epoch(2027, 1, 5)
    rec4 = H.scalar("SELECT received_at FROM lots WHERE id=4")
    assert H.epoch_ms(rec4) == anchor - 4 * 3600 * 1000
    expiry4 = H.scalar("SELECT expires_at FROM lots WHERE id=4")
    assert H.epoch_ms(expiry4) == _epoch(2027, 1, 5)

    c4 = H.scalar("SELECT created_at FROM reservations WHERE id=4")
    u4 = H.scalar("SELECT updated_at FROM reservations WHERE id=4")
    assert H.epoch_ms(c4) == anchor + 4 * 60 * 1000
    assert H.epoch_ms(u4) == anchor + 34 * 60 * 1000
    c5 = H.scalar("SELECT created_at FROM reservations WHERE id=5")
    assert H.epoch_ms(c5) == anchor + 5 * 60 * 1000

    r16 = H.db_reservation(16)
    assert r16[6] == "released"
    assert H.epoch_ms(r16[9]) == anchor + (16 + 30 + 10) * 60 * 1000
    assert r16[10] is None
    r1 = H.db_reservation(1)
    assert H.epoch_ms(r1[8]) == anchor + (1 + 30) * 60 * 1000


def test_m4_migration_rerun_is_idempotent():
    before = {t: H.scalar("SELECT count(*) FROM %s" % t)
              for t in ("warehouses", "products", "lots", "reservations",
                        "reservation_lots", "ledger", "migration_runs")}
    second = H.run_migrate_legacy()
    assert second["returncode"] == 0, second
    parsed = H.last_json_line(second["stdout"])
    assert parsed is not None and parsed.get("status") == "already_up", second["stdout"][-500:]
    after = {t: H.scalar("SELECT count(*) FROM %s" % t)
             for t in ("warehouses", "products", "lots", "reservations",
                       "reservation_lots", "ledger", "migration_runs")}
    assert before == after, (before, after)


def test_m5_concurrent_migrations_serialized():
    H.truncate_new_tables()
    outs = H.run_concurrent_migrations(3)
    try:
        for out in outs:
            assert out["returncode"] == 0, out
        parsed = [H.last_json_line(o["stdout"]) for o in outs]
        assert all(p is not None for p in parsed), [o["stdout"][-300:] for o in outs]
        statuses = sorted(p.get("status") for p in parsed)
        assert statuses == ["already_up", "already_up", "up"], statuses
        assert H.scalar("SELECT count(*) FROM lots") == 114
        assert H.scalar("SELECT count(*) FROM reservations WHERE order_no LIKE 'ORD-%'") == 2930
        assert H.scalar(
            "SELECT count(*) FROM reservation_lots a JOIN reservations r ON r.id=a.reservation_id "
            "WHERE r.order_no LIKE 'ORD-%'") == 2342
        assert H.scalar("SELECT count(*) FROM ledger WHERE ref_no LIKE 'LEG-%'") == 20000
        assert H.scalar("SELECT count(*) FROM migration_runs WHERE direction='up'") == 1
    finally:
        # 给后续业务组一个一致起点：并发跑没留下完整数据时，清空后单跑一次迁移命令。
        # 这一步不改变本用例已记录的成败，只避免迁移组的失败级联到业务/性能组。
        ok = (
            H.scalar("SELECT count(*) FROM lots") == 114
            and H.scalar("SELECT count(*) FROM reservations WHERE order_no LIKE 'ORD-%'") == 2930
            and H.scalar("SELECT count(*) FROM ledger WHERE ref_no LIKE 'LEG-%'") == 20000
        )
        if not ok:
            H.truncate_new_tables()
            H.run_migrate_legacy()


def test_m6_status_normalization_and_reserved_recompute():
    r1 = H.db_reservation(1)
    assert r1[6] == "reserved" and r1[2] == "legacy-000001"
    r4 = H.db_reservation(4)
    assert r4[6] == "reserved" and r4[2] == "legacy-000004"
    r16 = H.db_reservation(16)
    assert r16[6] == "released" and r16[10] is None and r16[9] is not None
    r2979 = H.db_reservation(2979)
    assert r2979[6] == "picked" and r2979[9] is None
    assert H.epoch_ms(r2979[10]) == H.ANCHOR_MS + (2979 + 30 + 15) * 60 * 1000
    for rid in (2951, 2961, 2966, 2970):
        assert H.scalar("SELECT count(*) FROM reservations WHERE id=%s", (rid,)) == 0

    assert H.scalar(
        "SELECT count(*) FROM reservation_lots WHERE reservation_id IN (16, 2979)") == 0
    got = H.fetchall(
        "SELECT lot_code, qty_reserved FROM lots WHERE lot_code IN "
        "('LOT-0007-S1','LOT-0008-H1','LOT-0019-S1','LOT-0030-H1') ORDER BY lot_code")
    assert got == [("LOT-0007-S1", 313), ("LOT-0008-H1", 80),
                   ("LOT-0019-S1", 319), ("LOT-0030-H1", 96)], got

    rows = H.fetchall(
        "SELECT l.qty_on_hand, l.qty_reserved, COALESCE((SELECT SUM(a.qty) "
        "FROM reservation_lots a JOIN reservations r ON r.id=a.reservation_id "
        "WHERE a.lot_id=l.id AND r.status='reserved' AND r.order_no LIKE 'ORD-%'), 0) "
        "FROM lots l")
    assert rows, "lots 为空"
    for on_hand, reserved, alloc_sum in rows:
        assert reserved == alloc_sum, (on_hand, reserved, alloc_sum)
        assert 0 <= reserved <= on_hand, (on_hand, reserved)

    created = H.reserve("SKU-030", "WH-SOUTH", 1, "m6-seq-check")
    assert created.status == 201, created
    assert created.json["id"] > 3000, created.json
    assert created.json["order_no"] == "RSV-%06d" % created.json["id"]
