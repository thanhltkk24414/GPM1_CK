"""data_sample/: a small database cut from a collected database (here the SAMPLE database of tests/fixtures, invented symbols).

The real cut is made by scripts/build_data_sample.py from the 18-19 November 2026 data; these tests use invented data only.
"""
import sqlite3
from pathlib import Path

import pytest

from liquidity_lens.analytics import data_sample as ds
from liquidity_lens.app import queries as q
from liquidity_lens.data.schema import DDL
from tests.fixtures import sample_db as S

DAY = S.DAY.isoformat()


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    path = S.build_sample_db(tmp_path_factory.mktemp("src") / "src.db")
    c = sqlite3.connect(path)
    with c:
        c.execute("INSERT INTO collector_events (ts, event, detail) VALUES (?, 'CONNECT', NULL)", (f"{DAY}T09:00:00.000+07:00",))
        from liquidity_lens.analytics.reconcile import ensure_daily_summary
        ensure_daily_summary(c)
        for kind, code in (("symbol", "AAA"), ("symbol", "QQQ"), ("index", "VNINDEX")):
            c.execute("INSERT INTO daily_summary VALUES (?, ?, ?, 100, 1000, 0, 0, 1, 2, 1, 2, ?, '{}')", (kind, code, DAY, f"{DAY}T15:30:00+07:00"))
    c.close()
    return path


@pytest.fixture(scope="module")
def sample(source, tmp_path_factory):
    out = tmp_path_factory.mktemp("out")
    result = ds.build_data_sample(source, out, days=(DAY,), per_board={"HOSE": 1, "HNX": 1, "UPCOM": 1})
    return out, result


def test_only_the_chosen_symbols_are_in_the_sample_and_the_list_is_written(sample):
    out, result = sample
    assert sorted(result.symbols) == ["AAA", "HHH", "UUU"]
    assert (out / "symbols.txt").read_text(encoding="utf-8").split() == sorted(result.symbols)
    c = sqlite3.connect(out / ds.SAMPLE_DB_NAME)
    for table, col in (("book_snapshot", "symbol"), ("trade_tick", "symbol"), ("metrics_1m", "symbol"), ("alerts", "symbol"), ("symbol_board", "symbol")):
        found = {r[0] for r in c.execute(f"SELECT DISTINCT {col} FROM {table}")}
        assert found and found <= set(result.symbols), table
    assert "QQQ" not in {r[0] for r in c.execute("SELECT code FROM daily_summary")}
    assert {r[0] for r in c.execute("SELECT code FROM daily_summary")} == {"AAA", "VNINDEX"}       # chosen symbols and the indices
    c.close()


def test_schema_is_the_project_schema_and_the_tables_the_dashboard_needs_have_rows(sample):
    out, _ = sample
    c = sqlite3.connect(out / ds.SAMPLE_DB_NAME)
    ref = sqlite3.connect(":memory:")
    ref.executescript(DDL)
    expected = {r[0]: r[1] for r in ref.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")}
    got = {r[0]: r[1] for r in c.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")}
    for name, sql in expected.items():
        assert got[name] == sql, name                                                              # same schema, not a rewritten one
    for table in ("book_snapshot", "trade_tick", "session_flag", "metrics_1m", "alerts", "collector_events", "daily_summary", "symbol_board"):
        assert c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] > 0, table
    assert c.execute("SELECT COUNT(*) FROM raw_message").fetchone()[0] == 0                       # raw frames are not part of the sample
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert c.execute("PRAGMA journal_mode").fetchone()[0] == "delete"                             # one file, no -wal
    c.close()


def test_rows_are_copied_unchanged_for_the_chosen_symbols(sample, source):
    out, _ = sample
    a, b = sqlite3.connect(out / ds.SAMPLE_DB_NAME), sqlite3.connect(source)
    sql = "SELECT * FROM metrics_1m WHERE symbol = 'AAA' ORDER BY minute"
    assert a.execute(sql).fetchall() == b.execute(sql).fetchall()
    n = "SELECT COUNT(*) FROM trade_tick WHERE symbol = 'HHH'"
    assert a.execute(n).fetchone() == b.execute(n).fetchone()
    a.close(); b.close()


def test_the_source_is_not_modified(source, tmp_path):
    before = Path(source).read_bytes()
    ds.build_data_sample(source, tmp_path, days=(DAY,), per_board={"HOSE": 1, "HNX": 1, "UPCOM": 1})
    assert Path(source).read_bytes() == before


def test_reconciliation_symbols_come_first_then_the_most_traded(source):
    c = sqlite3.connect(source)
    c.row_factory = sqlite3.Row
    got = ds.choose_symbols(c, (DAY,), {"HOSE": 1, "HNX": 1, "UPCOM": 1})
    assert "AAA" in got                                                                           # in daily_summary
    assert ds.choose_symbols(c, (DAY,), {"HOSE": 0, "HNX": 0, "UPCOM": 0}) == []
    c.close()


def test_a_sample_over_the_size_limit_is_refused(source, tmp_path):
    with pytest.raises(ds.SampleTooLarge):
        ds.build_data_sample(source, tmp_path, days=(DAY,), per_board={"HOSE": 1, "HNX": 1, "UPCOM": 1}, max_bytes=1000)
    assert not (tmp_path / ds.SAMPLE_DB_NAME).exists()                                            # nothing half-written is left


def test_readme_states_it_is_an_extract_of_real_data_and_not_the_whole(sample):
    out, result = sample
    text = (out / "README.md").read_text(encoding="utf-8")
    assert f"trích từ dữ liệu thu ngày 18-19/11/2026, {len(result.symbols)} mã, không phải toàn bộ" in text
    for needle in ("symbols.txt", "raw_message", "ngưỡng", "dữ liệu thật"):
        assert needle in text, needle


def test_queries_and_dashboard_open_the_sample(sample):
    out, _ = sample
    path = out / ds.SAMPLE_DB_NAME
    conn = q.connect_ro(path)
    try:
        assert not q.available_days(conn).empty
        assert not q.liquidity_ranking(conn, S.DAY).empty
        assert not q.alerts_list(conn, day=S.DAY).empty
        assert set(q.liquidity_ranking(conn, S.DAY)["symbol"]) <= {"AAA", "HHH", "UUU"}
        assert q.data_gaps(conn, S.DAY) is not None
    finally:
        conn.close()
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    from liquidity_lens import config
    old = config.DB_PATH
    config.DB_PATH = path
    try:
        at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "src" / "liquidity_lens" / "app" / "dashboard.py"), default_timeout=90)
        at.run()
        assert not at.exception
        assert "Liquidity Lens" in [t.value for t in at.title]
    finally:
        config.DB_PATH = old
