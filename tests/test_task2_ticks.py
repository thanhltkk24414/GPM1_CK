"""Task 2, part 1: tick size, spread in ticks, depth in VND, integrity check of spread_ticks. SAMPLE DATA only (tests/fixtures/sample_db.py)."""
import sqlite3
from datetime import datetime

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.analytics import tick_check as tc
from liquidity_lens.analytics.bars import to_minute_bars
from liquidity_lens.finance import metrics
from liquidity_lens.finance.orderbook import BookSnapshot, Level
from tests.fixtures import sample_db as S

TZ = config.TZ


def _book(bid, ask, symbol="AAA", minute=30):
    return BookSnapshot(symbol, datetime(2026, 11, 18, 9, minute, 5, tzinfo=TZ), (Level(bid, 1000),), (Level(ask, 1000),))


# ---------------------------------------------------------------------------------------- tick_size
@pytest.mark.parametrize("price, expected", [(9_990, 10), (10_000, 50), (49_950, 50), (50_000, 100), (9_995.0, 10), (49_975.0, 50), (123_000, 100)])
def test_tick_size_hose_at_the_band_edges(price, expected):
    assert metrics.tick_size(price, "HOSE") == expected


@pytest.mark.parametrize("board", ["HNX", "UPCOM"])
@pytest.mark.parametrize("price", [3_000, 12_300, 80_000])
def test_tick_size_hnx_and_upcom_is_100(board, price):
    assert metrics.tick_size(price, board) == 100


def test_tick_size_etf_and_warrant_on_hose_is_10_at_every_price_and_unknowns_give_none():
    assert metrics.tick_size(25_000, "HOSE", symbol="E1VFVN30") == 10 and metrics.tick_size(120_000, "HOSE", symbol="CMSN2501") == 10
    assert metrics.tick_size(25_000, "HOSE", symbol="FPT") == 50                        # a three-character code is a stock
    assert metrics.tick_size(25_000, "DER") is None and metrics.tick_size(25_000, None) is None
    assert metrics.tick_size(0, "HOSE") is None and metrics.tick_size(None, "HOSE") is None


# ---------------------------------------------------------------------------------------- spread in ticks
def test_spread_ticks_is_one_when_ask_minus_bid_is_exactly_one_tick():
    assert metrics.spread_ticks(_book(9_880, 9_890), metrics.tick_size(9_885, "HOSE")) == 1.0      # DIG-like: below 10,000 the tick is 10
    assert metrics.spread_ticks(_book(20_850, 20_900), metrics.tick_size(20_875, "HOSE")) == 1.0   # 50
    assert metrics.spread_ticks(_book(96_000, 96_100), metrics.tick_size(96_050, "HOSE")) == 1.0   # 100
    assert metrics.spread_ticks(_book(12_300, 12_400, "HHH"), metrics.tick_size(12_350, "HNX")) == 1.0


def _tick_for(board_of):
    return lambda symbol, price: metrics.tick_size(price, board_of.get(symbol), symbol)


def test_minute_bar_uses_the_tick_of_the_mid_price():
    bars = to_minute_bars([(_book(9_990, 10_050), "LO")], [], tick_for=_tick_for({"AAA": "HOSE"}))
    assert bars[0].spread_ticks == pytest.approx(60 / 50)          # mid 10,020 is in the 50-band: 1.2 ticks (the quote crosses the band edge)
    bars = to_minute_bars([(_book(9_880, 9_890), "LO")], [], tick_for=_tick_for({"AAA": "HOSE"}))
    assert bars[0].spread_ticks == 1.0
    assert to_minute_bars([(_book(9_880, 9_890), "LO")], [], tick_for=_tick_for({}))[0].spread_ticks is None      # board unknown: no guess


def test_the_sample_database_has_spread_ticks_by_board():
    conn = sqlite3.connect(S.build_sample_db(__import__("tempfile").mkdtemp() + "/s.db"))
    rows = dict(conn.execute("SELECT symbol, MIN(spread_ticks) FROM metrics_1m GROUP BY symbol"))
    top = dict(conn.execute("SELECT symbol, MAX(spread_ticks) FROM metrics_1m GROUP BY symbol"))
    assert rows["AAA"] == top["AAA"] == 2.0                        # HOSE, price near 20,900: tick 50, spread 100
    assert rows["HHH"] == top["HHH"] == 1.0 and rows["UUU"] == top["UUU"] == 1.0     # HNX and UPCOM: tick 100
    conn.close()


# ---------------------------------------------------------------------------------------- depth in VND
def test_depth_vnd_3_sums_price_times_quantity_of_three_levels_per_side():
    book = BookSnapshot("AAA", datetime(2026, 11, 18, 9, 30, tzinfo=TZ), (Level(100, 10), Level(99, 20), Level(98, 30), Level(97, 99)),
                        (Level(101, 5), Level(102, 5), Level(103, 5), Level(104, 99)))
    assert metrics.depth_vnd_3(book) == (100 * 10 + 99 * 20 + 98 * 30) + (101 * 5 + 102 * 5 + 103 * 5) == 7450
    assert metrics.depth_vnd_3(BookSnapshot("AAA", book.ts, (), ())) == 0


# ---------------------------------------------------------------------------------------- integrity check
@pytest.fixture()
def conn(tmp_path):
    c = sqlite3.connect(tmp_path / "t.db")
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE symbol_board (symbol TEXT PRIMARY KEY, board TEXT NOT NULL)")
    c.execute("CREATE TABLE metrics_1m (symbol TEXT, minute TEXT, spread_abs INTEGER, spread_bps REAL, spread_ticks REAL)")
    c.executemany("INSERT INTO symbol_board VALUES (?, ?)", [("AAA", "HOSE"), ("HHH", "HNX")])
    # AAA on day 1: ticks 1, 2, 3, 4, 1.2 (not an integer), 0.5 (below 1); HHH on day 1: five 1.0; mid = 20,000 => bps = spread_abs / 20,000 * 1e4
    rows = [("AAA", "2026-11-18T09:30:00+07:00", 50, 25.0, 1.0), ("AAA", "2026-11-18T09:31:00+07:00", 100, 50.0, 2.0),
            ("AAA", "2026-11-18T09:32:00+07:00", 150, 75.0, 3.0), ("AAA", "2026-11-18T09:33:00+07:00", 200, 100.0, 4.0),
            ("AAA", "2026-11-18T09:34:00+07:00", 60, 30.0, 1.2), ("AAA", "2026-11-18T09:35:00+07:00", 25, 12.5, 0.5),
            ("AAA", "2026-11-18T09:36:00+07:00", None, None, None)] + \
           [("HHH", f"2026-11-18T09:3{i}:00+07:00", 100, 50.0, 1.0) for i in range(5)]
    c.executemany("INSERT INTO metrics_1m VALUES (?, ?, ?, ?, ?)", rows)
    yield c
    c.close()


def test_tick_quality_by_board_and_day(conn):
    t = tc.tick_quality(conn).set_index(["day", "board"])
    a, h = t.loc[("2026-11-18", "HOSE")], t.loc[("2026-11-18", "HNX")]
    assert a["n"] == 6 and a["non_integer_pct"] == pytest.approx(100 * 2 / 6) and a["below_1_pct"] == pytest.approx(100 / 6)     # null rows are not counted
    assert (a["eq1_pct"], a["eq2_pct"], a["eq3_pct"], a["ge4_pct"]) == pytest.approx((100 / 6, 100 / 6, 100 / 6, 100 / 6))
    assert h["n"] == 5 and h["non_integer_pct"] == 0 and h["below_1_pct"] == 0 and h["eq1_pct"] == 100


def test_the_stop_rule_and_the_examples(conn):
    t = tc.tick_quality(conn)
    assert tc.boards_over_limit(t, 0.1) == ["HOSE"] and tc.boards_over_limit(t[t["board"] == "HNX"], 0.1) == []
    ex = tc.non_integer_examples(conn, limit=20)
    assert list(ex.columns) == ["symbol", "minute", "board", "bid1", "ask1", "mid", "tick_used", "spread_ticks"]
    assert len(ex) == 2 and set(ex["spread_ticks"]) == {1.2, 0.5}
    e = ex[ex["spread_ticks"] == 1.2].iloc[0]
    assert (e["mid"], e["bid1"], e["ask1"], e["tick_used"]) == (20_000.0, 19_970.0, 20_030.0, 50.0)            # derived from spread_abs, spread_bps, spread_ticks
    assert len(tc.non_integer_examples(conn, limit=1)) == 1


# ---------------------------------------------------------------------------------------- A. ticks counted on the price grid
@pytest.mark.parametrize("bid, ask, exchange, symbol, expected", [
    (49_550, 52_900, "HOSE", "CLC", 38),            # 450 / 50 + 2,900 / 100 = 9 + 29
    (9_920, 10_600, "HOSE", "ITD", 20),             # 80 / 10 + 600 / 50 = 8 + 12
    (9_880, 9_890, "HOSE", "DIG", 1),               # one band: as before
    (20_850, 20_950, "HOSE", "AAA", 2),
    (96_000, 96_100, "HOSE", "VPL", 1),
    (9_990, 10_050, "HOSE", "TCO", 2),              # 1 step of 10 to the edge, 1 step of 50 after it
    (12_300, 12_600, "HNX", "HHH", 3),
    (5_000, 5_100, "UPCOM", "UUU", 1),
    (25_000, 25_030, "HOSE", "E1VFVN30", 3),        # a code of another length on HOSE: 10 at every price
])
def test_ticks_between_counts_steps_of_each_price_band(bid, ask, exchange, symbol, expected):
    assert metrics.ticks_between(bid, ask, exchange, symbol) == expected


def test_ticks_between_keeps_the_old_value_inside_one_band_and_rejects_bad_input():
    for bid, ask in ((20_850, 20_950), (96_000, 96_300), (9_000, 9_050), (10_000, 10_250)):
        assert metrics.ticks_between(bid, ask, "HOSE", "AAA") == metrics.spread_ticks(_book(bid, ask), metrics.tick_size((bid + ask) / 2, "HOSE", "AAA"))
    assert metrics.ticks_between(10_000, 10_000, "HOSE") is None and metrics.ticks_between(10_100, 10_000, "HOSE") is None
    assert metrics.ticks_between(None, 10_000, "HOSE") is None and metrics.ticks_between(10_000, 10_050, "DER") is None
    assert metrics.ticks_between(9_925, 10_000, "HOSE") == pytest.approx(7.5)     # an off-grid price shows as a fraction: the check will see it


def test_minute_bar_counts_ticks_on_the_grid_when_given_the_function():
    f = lambda symbol, bid, ask: metrics.ticks_between(bid, ask, {"AAA": "HOSE"}.get(symbol), symbol)  # noqa: E731
    assert to_minute_bars([(_book(49_550, 52_900), "LO")], [], ticks_for=f)[0].spread_ticks == 38
    assert to_minute_bars([(_book(9_990, 10_050), "LO")], [], ticks_for=f)[0].spread_ticks == 2


def test_the_sample_database_ticks_come_from_the_grid():
    conn = sqlite3.connect(S.build_sample_db(__import__("tempfile").mkdtemp() + "/s.db"))
    assert set(r[0] for r in conn.execute("SELECT DISTINCT spread_ticks FROM metrics_1m WHERE symbol = 'AAA'")) == {2.0}
    conn.close()


# ---------------------------------------------------------------------------------------- A. check against the raw bid1 and ask1
@pytest.fixture()
def raw(tmp_path):
    c = sqlite3.connect(tmp_path / "r.db")
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE symbol_board (symbol TEXT PRIMARY KEY, board TEXT NOT NULL)")
    c.execute("CREATE TABLE metrics_1m (symbol TEXT, minute TEXT, spread_abs INTEGER, spread_bps REAL, spread_ticks REAL)")
    c.execute("CREATE TABLE book_snapshot (symbol TEXT, ts TEXT, bid_p1 INTEGER, ask_p1 INTEGER)")
    c.executemany("INSERT INTO symbol_board VALUES (?, ?)", [("CLC", "HOSE"), ("ITD", "HOSE"), ("HHH", "HNX"), ("BAD", "HOSE")])
    snaps = [("CLC", "2026-11-23T10:12:05.100+07:00", 49_550, 52_900), ("CLC", "2026-11-23T10:12:40.000+07:00", 49_600, 52_900),   # the last one is the bar's
             ("ITD", "2026-11-19T09:39:10.000+07:00", 9_920, 10_600), ("HHH", "2026-11-23T09:30:30.000+07:00", 12_300, 12_400),
             ("BAD", "2026-11-23T09:31:30.000+07:00", 9_925, 10_000)]
    c.executemany("INSERT INTO book_snapshot VALUES (?, ?, ?, ?)", snaps)
    c.executemany("INSERT INTO metrics_1m VALUES (?, ?, ?, ?, ?)", [
        ("CLC", "2026-11-23T10:12:00+07:00", 3_300, 6.4, 37.5),          # stored by the old mid-based rule: wrong on purpose
        ("ITD", "2026-11-19T09:39:00+07:00", 680, 6.6, 13.6),
        ("HHH", "2026-11-23T09:30:00+07:00", 100, 8.1, 1.0),
        ("BAD", "2026-11-23T09:31:00+07:00", 75, 75.0, 7.5)])
    yield c
    c.close()


def test_raw_check_recomputes_ticks_from_the_original_bid_and_ask(raw):
    out = tc.verify_from_snapshots(raw)
    by = out.set_index("symbol")
    assert by.loc["CLC", "bid1"] == 49_600 and by.loc["CLC", "ask1"] == 52_900 and by.loc["CLC", "ticks_raw"] == 9 * 0 + (400 / 50 + 2_900 / 100)
    assert by.loc["ITD", "ticks_raw"] == 20 and by.loc["HHH", "ticks_raw"] == 1
    assert by.loc["CLC", "stored_ok"] == False and by.loc["ITD", "stored_ok"] == False and by.loc["HHH", "stored_ok"] == True  # noqa: E712
    summary = tc.raw_summary(out)
    assert summary["n"] == 4 and summary["n_stored_differs"] == 2 and summary["n_non_integer_raw"] == 1            # BAD: 9,925 is not on the 10-step grid
    assert list(tc.non_integer_raw_examples(out, 20)["symbol"]) == ["BAD"]
