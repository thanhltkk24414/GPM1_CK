"""Queries added for the Streamlit UI: per-symbol trends (30-minute blocks) and the market minute timeline (session replay).
SAMPLE DATA with invented symbols (tests/fixtures/sample_db.py)."""
from datetime import date

import pandas as pd
import pytest

from liquidity_lens.app import queries as q
from tests.fixtures import sample_db as S


@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    c = q.connect_ro(S.build_sample_db(tmp_path_factory.mktemp("ui") / "sample.db"))
    yield c
    c.close()


# ------------------------------------------------------------------------------------------ trends
def test_liquidity_trends_columns_and_blocks(conn):
    t = q.liquidity_trends(conn, S.DAY)
    assert list(t.columns) == q.TREND_COLUMNS
    aaa = t[t.symbol == "AAA"].iloc[0]
    # AAA has bars from 09:15 to 09:59: block 0 (09:00-09:29) and block 1 (09:30-09:59) only
    assert len(aaa.spread_trend) == 2 and all(v == pytest.approx(100 / 20900 * 10000) for v in aaa.spread_trend)
    assert len(aaa.volume_trend) == q.TREND_BLOCKS == 12                      # 09:00 to 15:00 in 30-minute blocks
    assert aaa.volume_trend[2:] == [0.0] * 10                                  # no bars after 10:00


def test_liquidity_trends_volume_adds_up_to_the_ranking(conn):
    t = q.liquidity_trends(conn, S.DAY).set_index("symbol")
    r = q.liquidity_ranking(conn, S.DAY).set_index("symbol")
    for sym in r.index:
        assert sum(t.loc[sym, "volume_trend"]) == r.loc[sym, "volume_total"]


def test_liquidity_trends_board_filter_and_empty_is_typed(conn):
    assert set(q.liquidity_trends(conn, S.DAY, board="HNX")["symbol"]) == {"HHH"}
    e = q.liquidity_trends(conn, date(2026, 11, 19))
    assert e.empty and list(e.columns) == q.TREND_COLUMNS


# ------------------------------------------------------------------------------------------ timeline
def test_market_timeline_one_row_per_minute_with_totals(conn):
    tl = q.market_timeline(conn, S.DAY)
    assert list(tl.columns) == q.TIMELINE_COLUMNS
    assert tl["minute"].is_monotonic_increasing and str(tl["minute"].dt.tz) == "Asia/Ho_Chi_Minh"
    assert tl["minute"].is_unique
    r = q.liquidity_ranking(conn, S.DAY)
    assert tl["volume"].sum() == r["volume_total"].sum() and tl["n_bars"].sum() == r["n_bars"].sum()
    assert tl["n_alerts"].sum() == len(q.alerts_list(conn, S.DAY))
    first = tl.iloc[0]
    assert first.minute.strftime("%H:%M") == "09:05" and first.n_bars == 2        # HNX and UPCOM start before HOSE
    at_0920 = tl[tl.minute.dt.strftime("%H:%M") == "09:20"].iloc[0]
    assert at_0920.n_bars == 3 and at_0920.spread_median == pytest.approx(100 / 20900 * 10000)


def test_market_timeline_board_filter_and_empty(conn):
    hose = q.market_timeline(conn, S.DAY, board="HOSE")
    assert hose.iloc[0].minute.strftime("%H:%M") == "09:15" and (hose["n_bars"] == 1).all()
    e = q.market_timeline(conn, date(2026, 11, 19))
    assert e.empty and list(e.columns) == q.TIMELINE_COLUMNS
    assert e["n_bars"].dtype.kind == "i" and e["spread_median"].dtype.kind == "f"
