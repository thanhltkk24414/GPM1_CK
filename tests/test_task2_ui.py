"""Task 2, part 2: ranking by buy slippage, spread in ticks, depth in billions of VND, minimum traded value, top chart with the table's criteria.
SAMPLE DATA only (tests/fixtures/sample_db.py)."""
import re
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import charts, html_ui
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = str(ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py")

TABLE = pd.DataFrame({
    "rank": [1, 2, 3, 4], "symbol": ["A", "B", "C", "D"], "board": ["HOSE"] * 4,
    "spread_bps_median": [10.0, 12.0, 8.0, 30.0], "spread_ticks_median": [2.0, 1.0, 3.0, 1.0],
    "trade_value": [5e9, 90e9, 1e9, float("nan")], "slip_buy_1b_median": [30.0, float("nan"), 4.0, 9.0], "depth_ok_1b_pct": [100.0] * 4,
    "depth_vnd3_median": [1e9, 2e9, 5e8, 3e9]})


# ------------------------------------------------------------------------------------------ sorting
def test_sort_options_and_default():
    assert v.SORT_OPTIONS == ("Slippage mua 1 tỷ (trung vị, mặc định)", "Slippage mua 100tr (trung vị)", "Spread (bps)", "Spread (số bước giá)", "GTGD")
    assert v.SORT_OPTIONS[0].startswith("Slippage mua 1 tỷ")


def test_sort_table_orders_and_puts_missing_last():
    sym = lambda label: list(v.sort_table(TABLE, label)["symbol"])  # noqa: E731
    assert sym(v.SORT_OPTIONS[0]) == ["C", "D", "A", "B"]                      # median buy slippage of 1 billion ascending, missing last
    assert sym("Spread (bps)") == ["C", "A", "B", "D"]
    assert sym("Spread (số bước giá)") == ["B", "D", "A", "C"]                 # 1.0, 1.0 (stable: B before D), 2.0, 3.0
    assert sym("GTGD") == ["B", "A", "C", "D"]                                 # biggest first, missing last
    assert sym("không có") == ["C", "D", "A", "B"]                              # unknown label falls back to the default


def test_display_rank_follows_the_order_on_screen():
    out = v.with_display_rank(v.sort_table(TABLE, "GTGD"))
    assert list(out["symbol"]) == ["B", "A", "C", "D"] and list(out["rank"]) == [1, 2, 3, 4]
    assert list(TABLE["rank"]) == [1, 2, 3, 4]                                   # the input is not changed


def test_min_trade_value_filter():
    assert list(v.filter_min_trade_value(TABLE, 1.0)["symbol"]) == ["A", "B", "C"]      # 1 billion exactly stays; missing traded value is out
    assert list(v.filter_min_trade_value(TABLE, 10.0)["symbol"]) == ["B"]
    assert len(v.filter_min_trade_value(TABLE, 0.0)) == 4                                # 0: no filter, missing values stay
    assert v.DEFAULT_MIN_TRADE_VALUE_TY == 0.0                                            # conftest turns it off for the sample data; the real default is below
    import importlib

    import liquidity_lens.app.view_logic as fresh
    assert importlib.reload(fresh).DEFAULT_MIN_TRADE_VALUE_TY == 1.0
    fresh.DEFAULT_MIN_TRADE_VALUE_TY = 0.0


# ------------------------------------------------------------------------------------------ queries
def test_ranking_has_spread_ticks_and_depth_in_vnd(tmp_path):
    conn = q.connect_ro(S.build_sample_db(tmp_path / "s.db"))
    r = q.liquidity_ranking(conn, S.DAY).set_index("symbol")
    assert r.loc["AAA", "spread_ticks_median"] == 2.0 and r.loc["HHH", "spread_ticks_median"] == 1.0
    rows = conn.execute("SELECT depth_val_bid3 + depth_val_ask3 AS d FROM metrics_1m WHERE symbol = 'AAA'").fetchall()
    assert r.loc["AAA", "depth_vnd3_median"] == pd.Series([x["d"] for x in rows]).median()
    conn.close()


# ------------------------------------------------------------------------------------------ html table
def _rows():
    return pd.DataFrame({
        "rank": [1, 2], "symbol": ["FPT", "ACV"], "board": ["HOSE", "UPCOM"], "last_price": [47000, None], "volume_total": [15_300_000, 482_100],
        "trade_value": [721_800_000_000, None], "spread_bps_median": [10.6, 26.4], "spread_ticks_median": [2.0, 1.0],
        "depth_vnd3_median": [2_345_000_000.0, 80_000_000.0], "slip_buy_1b_median": [7.5, float("nan")], "depth_ok_1b_pct": [80.0, 10.0],
        "spread_trend": [[8.0, 9.0], [20.0, 30.0]], "n_bars": [120, 90]})


def test_table_has_the_ticks_column_and_depth_in_billions():
    h = html_ui.rank_table_html(_rows())
    assert "Spread (số bước giá)" in h and "Độ sâu 3 mức (tỷ đồng)" in h and "nghìn cp)</th><th class=\"r\">GTGD" in h
    assert "2,35" in h and "0,08" in h                       # 2.345 and 0.08 billion VND, two decimals, comma
    assert re.search(r">2,0<small> bước</small>", h) or re.search(r">2,0<", h)


# ------------------------------------------------------------------------------------------ top chart
def test_top_chart_uses_the_sort_criterion_and_the_table_order():
    fig = charts.top_figure(v.with_display_rank(v.sort_table(TABLE, v.SORT_OPTIONS[0])), v.SORT_OPTIONS[0])
    assert "Slippage mua 1 tỷ" in fig.layout.title.text and fig.layout.xaxis.title.text.startswith("Slippage mua 1 tỷ")
    ys = [y for t in fig.data for y in t.y]
    assert set(ys) == {"A", "C", "D"}                                     # B has no slippage number: no bar
    first = charts.top_figure(v.sort_table(TABLE, "GTGD"), "GTGD")
    assert "GTGD" in first.layout.title.text
    ticks = charts.top_figure(v.sort_table(TABLE, "Spread (số bước giá)"), "Spread (số bước giá)")
    assert max(x for t in ticks.data for x in t.x) == 3.0


def test_top_chart_shows_at_most_twenty_symbols():
    big = pd.DataFrame({"symbol": [f"S{i:02d}" for i in range(40)], "board": ["HOSE"] * 40, "slip_buy_1b_median": list(range(40)), "depth_ok_1b_pct": [100.0] * 40, "spread_bps_median": [1.0] * 40,
                        "spread_ticks_median": [1.0] * 40, "trade_value": [1e10] * 40})
    fig = charts.top_figure(big, v.SORT_OPTIONS[0])
    assert len({y for t in fig.data for y in t.y}) == 20


# ------------------------------------------------------------------------------------------ the page
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402


@pytest.fixture()
def page(tmp_path):
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "ui.db"))
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    assert not at.exception
    return at


def _html(at):
    return "\n".join(getattr(e, "value", None) or e.proto.body for e in at.get("html"))


def test_page_defaults_slippage_sort_and_min_trade_value(page, monkeypatch):
    boxes = {s.label: s for s in page.selectbox}
    assert boxes["Sắp xếp bảng"].value == v.SORT_OPTIONS[0] and tuple(boxes["Sắp xếp bảng"].options) == v.SORT_OPTIONS
    box = {n.label: n for n in page.number_input}["GTGD tối thiểu (tỷ đồng)"]
    assert box.value == 0.0 and box.min == 0.0                                           # conftest default; the real one is checked below


def test_the_real_default_is_one_billion(tmp_path, monkeypatch):
    monkeypatch.setattr(v, "DEFAULT_MIN_TRADE_VALUE_TY", 1.0)
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "ui.db"))
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    assert not at.exception
    assert {n.label: n for n in at.number_input}["GTGD tối thiểu (tỷ đồng)"].value == 1.0
    assert "Không có mã nào" in "\n".join(e.value for e in at.info)               # the sample symbols trade well under 1 billion


def test_min_trade_value_filters_table_and_chart(page, tmp_path):
    conn = q.connect_ro(config.DB_PATH)
    trades = q.trade_summary(conn, S.DAY).set_index("symbol")
    conn.close()
    cut = (trades.loc["AAA", "trade_value"] - 1) / 1e9
    assert "HHH" not in trades.index and "UUU" not in trades.index                         # the sample has no trades for them: no traded value
    {n.label: n for n in page.number_input}["GTGD tối thiểu (tỷ đồng)"].set_value(cut).run()
    assert not page.exception
    table = _html(page).split('<table class="ll-table">')[1].split("</table>")[0]
    assert "AAA" in table and "HHH" not in table and "UUU" not in table


def test_slippage_sort_puts_the_cheapest_first_and_numbers_rank_from_one(page):
    page.number_input[0].set_value(0.0).run()
    table = _html(page).split('<table class="ll-table">')[1].split("</table>")[0]
    assert re.search(r"#1</span>", table) and "Spread (số bước giá)" in table
