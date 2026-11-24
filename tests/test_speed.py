"""Speed round: heavy queries are cached by (database path, file stamps, day, window) and the board/sort/row filters are plain pandas on the cached result.

The tests prove (1) the pandas filters give exactly what the board-specific queries give, (2) a filter change runs no heavy query again,
(3) the cache is dropped when the database file or its WAL changes. SAMPLE DATA only (tests/fixtures/sample_db.py: invented symbols).
"""
import sqlite3
from collections import Counter
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import dbcache
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"
BOARDS = ("HOSE", "HNX", "UPCOM")


# ------------------------------------------------------------------------------------------ the file stamp
def test_db_stamp_changes_with_the_database_and_with_its_wal(tmp_path):
    path = tmp_path / "s.db"
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.commit()
    first = dbcache.db_stamp(path)
    assert dbcache.db_stamp(path) == first                                          # nothing happened: same stamp
    conn.execute("INSERT INTO t VALUES (1)")
    conn.commit()                                                                   # a commit in WAL mode grows the -wal file, not the main file
    second = dbcache.db_stamp(path)
    assert second != first
    conn.close()
    assert dbcache.db_stamp(tmp_path / "missing.db") == (None, None)                # a missing file does not raise


# ------------------------------------------------------------------------------------------ pandas filters equal the board-specific queries
@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    c = q.connect_ro(S.build_sample_db(tmp_path_factory.mktemp("speed") / "s.db"))
    yield c
    c.close()


@pytest.mark.parametrize("board", BOARDS)
@pytest.mark.parametrize("window", [None, ("09:00", "09:30"), ("09:30", "09:59")])
def test_ranking_filter_equals_the_query_with_the_board(conn, board, window):
    full = q.liquidity_ranking(conn, S.DAY, None, window)
    pd.testing.assert_frame_equal(v.filter_board(full, board, rerank=True), q.liquidity_ranking(conn, S.DAY, board, window))


@pytest.mark.parametrize("board", BOARDS)
def test_alerts_episodes_and_bars_filters_equal_the_queries(conn, board):
    # check_dtype=False: pandas picks the resolution of a timestamp column (us or ns) from the strings it is given; the values are identical
    pd.testing.assert_frame_equal(v.filter_board(q.alerts_list(conn, day=S.DAY), board), q.alerts_list(conn, day=S.DAY, board=board), check_dtype=False)
    pd.testing.assert_frame_equal(v.filter_board(q.alert_episodes(conn, day=S.DAY), board), q.alert_episodes(conn, day=S.DAY, board=board), check_dtype=False)
    pd.testing.assert_frame_equal(v.filter_board(q.day_bars(conn, S.DAY), board), q.day_bars(conn, S.DAY, board=board), check_dtype=False)


@pytest.mark.parametrize("board", BOARDS)
def test_symbol_level_results_restricted_to_the_symbols_of_a_board_equal_the_board_queries(conn, board):
    symbols = set(q.liquidity_ranking(conn, S.DAY, board)["symbol"])
    for name, kwargs in (("slippage_ranking", {"q": 1_000_000}), ("symbol_window_stats", {}), ("liquidity_trends", {})):
        full = getattr(q, name)(conn, S.DAY, **kwargs)
        by_board = getattr(q, name)(conn, S.DAY, board=board, **kwargs)
        pd.testing.assert_frame_equal(full[full["symbol"].isin(symbols)].reset_index(drop=True), by_board, check_dtype=False)


def test_filter_board_none_returns_the_frame_unchanged(conn):
    full = q.liquidity_ranking(conn, S.DAY)
    assert v.filter_board(full, None, rerank=True) is full


# ------------------------------------------------------------------------------------------ the page
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

SCRIPT = str(APP / "dashboard.py")
HEAVY = ("liquidity_ranking", "trade_summary", "slippage_ranking", "alerts_list", "alert_episodes", "liquidity_trends", "symbol_window_stats",
         "day_bars", "market_timeline", "data_gaps", "available_days")


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)
    path = Path(S.build_sample_db(tmp_path / "ui.db"))
    config.DB_PATH = path
    calls: Counter = Counter()
    for name in HEAVY:
        orig = getattr(q, name)

        def spy(*a, _orig=orig, _name=name, **k):
            calls[_name] += 1
            return _orig(*a, **k)

        monkeypatch.setattr(q, name, spy)
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    assert not at.exception
    return at, calls, path


def _html(at):
    return "\n".join(getattr(e, "value", None) or e.proto.body for e in at.get("html"))


def test_first_run_calls_each_heavy_query_once_per_scope(run):
    at, calls, _ = run
    assert calls["alert_episodes"] == 1 and calls["trade_summary"] == 1 and calls["liquidity_trends"] == 1
    assert calls["liquidity_ranking"] == 1                                         # the symbol list, the deep link and the page share one cached frame


def test_changing_filters_runs_no_heavy_query_again(run):
    at, calls, _ = run
    before = Counter(calls)
    boxes = {s.label: s for s in at.selectbox}
    boxes["Hướng OBI3"].select(v.OBI_FILTERS[1]).run()
    assert not at.exception
    boxes = {s.label: s for s in at.selectbox}
    boxes["Sắp xếp bảng"].select("GTGD").run()
    boxes = {s.label: s for s in at.selectbox}
    boxes["Số dòng hiển thị"].select("50").run()
    assert not at.exception
    assert calls == before, {k: calls[k] - before[k] for k in calls if calls[k] != before[k]}


def test_changing_the_board_reuses_the_cached_results(run):
    at, calls, _ = run
    before = Counter(calls)
    at.get("button_group")[0].set_value("HNX").run()
    assert not at.exception
    grew = {k: calls[k] - before[k] for k in calls if calls[k] != before[k]}
    assert set(grew) <= {"market_timeline"}, grew                                  # only the per-minute aggregate is asked per board (cheap)
    table = _html(at).split('<table class="ll-table">')[1].split("</table>")[0]
    assert "HHH" in table and "AAA" not in table and "UUU" not in table            # the HNX table lists the HNX symbol only


def test_a_new_time_window_asks_only_the_window_dependent_queries(run):
    at, calls, _ = run
    before = Counter(calls)
    {s.label: s for s in at.selectbox}["Khung giờ"].select("Phiên sáng").run()
    assert not at.exception
    grew = {k for k in calls if calls[k] != before[k]}
    assert grew <= {"liquidity_ranking", "slippage_ranking", "symbol_window_stats"}, grew
    assert "alert_episodes" not in grew and "trade_summary" not in grew and "liquidity_trends" not in grew


def test_the_cache_is_dropped_when_the_database_changes(run):
    at, calls, path = run
    before = _html(at)
    n = calls["trade_summary"]
    con = sqlite3.connect(path)
    with con:
        con.execute("INSERT INTO trade_tick (symbol, ts, price, qty, side, total_vol, received_at) VALUES ('AAA', ?, 20900, 1000000, 'B', NULL, ?)",
                    (f"{S.DAY}T14:50:00.000+07:00", f"{S.DAY}T14:50:00.100+07:00"))
    con.close()
    at.run()
    assert not at.exception and calls["trade_summary"] == n + 1                      # the stamp changed: asked again
    assert _html(at) != before                                                       # and the new tick (20.9 billion VND) is in the KPI card


def test_cached_and_uncached_pages_show_the_same_html(run):
    at, calls, _ = run
    at.run()                                       # the second run: the sparklines draw themselves on the first view of a session only
    at.run()                                       # the third: the entrance effects of the ranking page (ll-enter) are over after the second run too
    cached = _html(at)
    from liquidity_lens.app import data_access
    data_access.clear()
    at.run()
    assert _html(at) == cached
