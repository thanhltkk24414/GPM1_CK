"""Task 2, part B: slippage per minute bar (buy and sell, 100 million and 1 billion VND), median per symbol over the chosen window, the share of minutes
with enough depth, and the default ranking by the median buy slippage of 1 billion with a 50% depth rule. SAMPLE / HAND DATA only."""
import sqlite3
from datetime import date, datetime

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.analytics import slippage as sl
from liquidity_lens.analytics.bars import to_minute_bars
from liquidity_lens.analytics.materialize import ensure_metrics_columns
from liquidity_lens.app import charts, html_ui
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from liquidity_lens.finance.orderbook import BookSnapshot, Level

TZ = config.TZ
DAY = date(2026, 11, 23)


# ---------------------------------------------------------------------------------------- per minute bar
def _book(bids, asks, symbol="AAA"):
    return BookSnapshot(symbol, datetime(2026, 11, 23, 9, 30, 5, tzinfo=TZ), tuple(Level(p, qty) for p, qty in bids), tuple(Level(p, qty) for p, qty in asks))


def test_bar_has_buy_and_sell_slippage_for_both_amounts():
    book = _book([(20_000, 10_000)], [(20_100, 2_000), (20_200, 8_000)])
    bar = to_minute_bars([(book, "LO")], [])[0]
    for side, q_, field in ((sl.BUY, 100_000_000, "slip_buy_100m"), (sl.SELL, 100_000_000, "slip_sell_100m")):
        assert getattr(bar, field) == pytest.approx(sl.slippage(side, q_, book.bids, book.asks).slippage_bps)
    assert bar.slip_buy_100m != pytest.approx(bar.slip_sell_100m)                    # the two sides are told apart
    assert bar.slip_sell_100m == pytest.approx(50 / 20_050 * 10_000)                 # sell 100m: all at 20,000, mid 20,050
    assert bar.slip_buy_1b is None and bar.slip_sell_1b is None                      # 1 billion is deeper than 3 levels: no number, nothing filled in


def test_a_bar_without_one_side_has_no_slippage():
    bar = to_minute_bars([(_book([(20_000, 10_000)], []), "LO")], [])[0]
    assert bar.slip_buy_100m is None and bar.slip_sell_100m is None


# ---------------------------------------------------------------------------------------- columns are added to an existing table
def test_ensure_metrics_columns_adds_the_four_columns_and_keeps_rows():
    c = sqlite3.connect(":memory:")
    c.execute("CREATE TABLE metrics_1m (symbol TEXT, minute TEXT, spread_bps REAL, PRIMARY KEY (symbol, minute))")
    c.execute("INSERT INTO metrics_1m VALUES ('AAA', 'm', 1.5)")
    ensure_metrics_columns(c)
    ensure_metrics_columns(c)                                                          # idempotent
    cols = [r[1] for r in c.execute("PRAGMA table_info(metrics_1m)")]
    assert {"slip_buy_100m", "slip_sell_100m", "slip_buy_1b", "slip_sell_1b"} <= set(cols)
    assert c.execute("SELECT symbol, spread_bps, slip_buy_1b FROM metrics_1m").fetchall() == [("AAA", 1.5, None)]


# ---------------------------------------------------------------------------------------- the ranking query
def _db(tmp_path, with_slip=True):
    path = tmp_path / "r.db"
    c = sqlite3.connect(path)
    slip = ", slip_buy_100m REAL, slip_sell_100m REAL, slip_buy_1b REAL, slip_sell_1b REAL" if with_slip else ""
    c.execute("CREATE TABLE symbol_board (symbol TEXT PRIMARY KEY, board TEXT NOT NULL)")
    c.execute("CREATE TABLE metrics_1m (symbol TEXT, minute TEXT, spread_bps REAL, spread_ticks REAL, depth_bid3 INTEGER, depth_ask3 INTEGER, "
              f"depth_val_bid3 INTEGER, depth_val_ask3 INTEGER, volume INTEGER{slip})")
    c.executemany("INSERT INTO symbol_board VALUES (?, ?)", [("S40", "HOSE"), ("S60", "HOSE"), ("S100", "HNX")])
    rows = []
    for i in range(10):
        minute = f"2026-11-23T09:{30 + i}:00+07:00"
        # S40: 4 of 10 minutes have a 1-billion number (40%); the numbers 1, 1, 9, 9 -> median 5; sells are 100 + number
        b1 = [1.0, 1.0, 9.0, 9.0][i] if i < 4 else None
        # S60: 6 of 10 minutes: 3, 3, 3, 7, 7, 40 -> median 5 ... plus a different 100m median
        c1 = [3.0, 3.0, 3.0, 7.0, 7.0, 40.0][i] if i < 6 else None
        d1 = 4.0 + i if i < 10 else None
        rows += [("S40", minute, 10.0, 1.0, 100, 100, 1_000_000_000, 1_000_000_000, 10, 2.0, 100 + (b1 or 0), b1, None if b1 is None else 100 + b1),
                 ("S60", minute, 12.0, 2.0, 100, 100, 500_000_000, 500_000_000, 10, 5.0 if i % 2 else None, 200 + (c1 or 0), c1, None if c1 is None else 200 + c1),
                 ("S100", minute, 14.0, 1.0, 100, 100, 100_000_000, 100_000_000, 10, 6.0, 300, d1, 400)]
    if with_slip:
        c.executemany("INSERT INTO metrics_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    else:
        c.executemany("INSERT INTO metrics_1m VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [r[:9] for r in rows])
    c.commit()
    c.close()
    return path


def test_ranking_has_medians_over_minutes_with_a_number_and_the_share_of_minutes_with_depth(tmp_path):
    r = q.liquidity_ranking(q.connect_ro(_db(tmp_path)), DAY).set_index("symbol")
    assert r.loc["S40", "slip_buy_1b_median"] == 5.0 and r.loc["S40", "depth_ok_1b_pct"] == 40.0          # median of 1, 1, 9, 9; the missing minutes are skipped
    assert r.loc["S60", "slip_buy_1b_median"] == 5.0 and r.loc["S60", "depth_ok_1b_pct"] == 60.0          # median of 3, 3, 3, 7, 7, 40 is 5
    assert r.loc["S100", "depth_ok_1b_pct"] == 100.0 and r.loc["S100", "slip_buy_1b_median"] == pd.Series([4.0 + i for i in range(10)]).median()
    assert r.loc["S40", "slip_buy_100m_median"] == 2.0 and r.loc["S40", "depth_ok_100m_pct"] == 100.0
    assert r.loc["S60", "depth_ok_100m_pct"] == 50.0 and r.loc["S60", "slip_buy_100m_median"] == 5.0


def test_ranking_keeps_buy_and_sell_apart(tmp_path):
    conn = q.connect_ro(_db(tmp_path))
    r = q.liquidity_ranking(conn, DAY).set_index("symbol")
    assert "slip_sell_1b_median" in r.columns and r.loc["S100", "slip_sell_1b_median"] == 400.0 and r.loc["S100", "slip_buy_1b_median"] != 400.0


def test_ranking_window_uses_only_the_bars_inside_it(tmp_path):
    r = q.liquidity_ranking(q.connect_ro(_db(tmp_path)), DAY, window=("09:30", "09:33")).set_index("symbol")
    assert r.loc["S40", "depth_ok_1b_pct"] == 100.0 and r.loc["S40", "slip_buy_1b_median"] == 5.0           # minutes 30 to 33 hold the four numbers
    assert r.loc["S60", "depth_ok_1b_pct"] == 100.0 and r.loc["S60", "slip_buy_1b_median"] == 3.0


def test_ranking_on_a_database_without_the_slippage_columns_still_works(tmp_path):
    r = q.liquidity_ranking(q.connect_ro(_db(tmp_path, with_slip=False)), DAY)
    assert len(r) == 3 and r["slip_buy_1b_median"].isna().all() and r["depth_ok_1b_pct"].isna().all()


# ---------------------------------------------------------------------------------------- sorting rule
def _table():
    return pd.DataFrame({
        "symbol": ["S40", "S60", "S100", "NONE"], "board": ["HOSE"] * 4,
        "slip_buy_1b_median": [1.0, 5.0, 8.0, float("nan")], "depth_ok_1b_pct": [40.0, 60.0, 100.0, 0.0],
        "slip_buy_100m_median": [2.0, 5.0, 3.0, float("nan")], "depth_ok_100m_pct": [100.0, 50.0, 100.0, 0.0],
        "spread_bps_median": [10.0, 12.0, 14.0, 20.0], "spread_ticks_median": [1.0, 2.0, 1.0, 3.0], "trade_value": [1e9, 2e9, 3e9, 4e9]})


def test_default_sort_is_the_median_buy_slippage_of_one_billion_and_thin_symbols_go_last():
    assert v.SORT_OPTIONS[0] == "Slippage mua 1 tỷ (trung vị, mặc định)"
    assert v.SORT_OPTIONS[1:] == ("Slippage mua 100tr (trung vị)", "Spread (bps)", "Spread (số bước giá)", "GTGD")
    out = v.sort_table(_table(), v.SORT_OPTIONS[0])
    assert list(out["symbol"]) == ["S60", "S100", "S40", "NONE"]                  # S40 has the best median but only 40% of the minutes: after the ranked ones
    assert config.SLIPPAGE_MIN_DEPTH_SHARE_PCT == 50.0
    assert list(v.sort_table(_table(), v.SORT_OPTIONS[1])["symbol"]) == ["S40", "S100", "S60", "NONE"]    # 100tr: S60 has exactly 50%: still ranked
    assert list(v.sort_table(_table(), "Spread (bps)")["symbol"]) == ["S40", "S60", "S100", "NONE"]         # other sorts do not use the rule


def test_thin_rule_threshold_is_read_from_the_config(monkeypatch):
    monkeypatch.setattr(config, "SLIPPAGE_MIN_DEPTH_SHARE_PCT", 30.0)
    assert list(v.sort_table(_table(), v.SORT_OPTIONS[0])["symbol"]) == ["S40", "S60", "S100", "NONE"]


# ---------------------------------------------------------------------------------------- table
def test_table_headers_and_cells():
    t = v.with_display_rank(v.sort_table(_table(), v.SORT_OPTIONS[0])).assign(
        last_price=1, volume_total=1, depth_vnd3_median=1e9, spread_trend=[[1.0, 2.0]] * 4)
    h = html_ui.rank_table_html(t)
    for head in ("Slippage mua 1 tỷ (trung vị, bps)", "Slippage mua 100tr (trung vị, bps)", "% phút đủ độ sâu 1 tỷ"):
        assert head in h, head
    row = {s: h[h.index(f"<b>{s}</b>"):].split("</tr>")[0] for s in ("S40", "S60", "NONE")}
    assert "không đủ độ sâu" in row["S40"] and ">40,0%<" in row["S40"]                    # thin: no number, the share stays visible
    assert "không đủ độ sâu" not in row["S60"] and ">5,0<" in row["S60"] and ">60,0%<" in row["S60"]
    assert "không đủ độ sâu" in row["NONE"]


def test_chart_leaves_out_thin_symbols_when_sorted_by_slippage():
    t = v.sort_table(_table(), v.SORT_OPTIONS[0])
    fig = charts.top_figure(t, v.SORT_OPTIONS[0])
    assert {y for tr in fig.data for y in tr.y} == {"S60", "S100"}
    assert fig.layout.xaxis.title.text.startswith("Slippage mua 1 tỷ")
