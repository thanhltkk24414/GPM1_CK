"""Round 4 of the light UI: trade_summary totals against the reconciliation, KPI numbers equal their queries, sort and row-count selectors.

SAMPLE DATA only (hand-made ticks of invented symbols; tests/fixtures/sample_db.py).
"""
import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import html_ui
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"
DAY = "2026-11-23"


# ------------------------------------------------------------------------------------------ trade_summary totals on a small hand-made database
@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    """Ticks worked out by hand (INVENTED symbols): X 100 @ 10,000 and 200 @ 10,100 (the last one is the ATC print), Y 50 @ 20,000, Z one tick of another day."""
    path = tmp_path_factory.mktemp("tiny") / "t.db"
    conn = init_db(path)
    save_symbol_board(conn, {"X": "HOSE", "Y": "HNX", "Z": "HOSE"})
    with conn:
        for sym, ts, price, qty in (("X", f"{DAY}T09:00:00.100+07:00", 10000, 100), ("X", f"{DAY}T14:45:00.200+07:00", 10100, 200),
                                    ("Y", f"{DAY}T10:00:00.000+07:00", 20000, 50), ("Z", "2026-11-20T10:00:00.000+07:00", 5000, 999)):
            conn.execute("INSERT INTO trade_tick (symbol, ts, price, qty, side, total_vol, received_at) VALUES (?, ?, ?, ?, 'B', NULL, ?)", (sym, ts, price, qty, ts))
    conn.close()
    c = q.connect_ro(path)
    yield c
    c.close()


def test_trade_summary_has_a_quantity_column_and_exact_totals(tiny):
    t = q.trade_summary(tiny, date(2026, 11, 23))
    assert list(t.columns) == q.TRADE_SUMMARY_COLUMNS and "trade_qty" in t.columns
    rows = t.set_index("symbol")
    assert (rows.loc["X", "trade_value"], rows.loc["X", "trade_qty"], rows.loc["X", "last_price"], rows.loc["X", "n_trades"]) == (3_020_000, 300, 10100, 2)
    assert (rows.loc["Y", "trade_value"], rows.loc["Y", "trade_qty"], rows.loc["Y", "last_price"], rows.loc["Y", "board"]) == (1_000_000, 50, 20000, "HNX")
    assert "Z" not in rows.index                                                            # a tick of another day is not counted
    assert int(t["trade_value"].sum()) == 4_020_000 and int(t["trade_qty"].sum()) == 350      # the totals the reconciliation compares


def test_board_totals_from_the_same_result(tiny):
    t = q.trade_summary(tiny, date(2026, 11, 23))
    assert html_ui.board_value_rows(t) == [("HOSE", 1, 3_020_000.0), ("HNX", 1, 1_000_000.0), ("UPCOM", 0, 0)]


# ------------------------------------------------------------------------------------------ KPI numbers equal the queries behind them
@pytest.fixture
def page(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "ui.db"))
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    assert not at.exception
    return at


def _html(at):
    return "\n".join(getattr(e, "value", None) or e.proto.body for e in at.get("html"))


def _kpis(html):
    """{label: (value, unit)} read from the KPI row HTML."""
    return {m.group(1): (m.group(2), m.group(3)) for m in re.finditer(
        r'<div class="ll-k-label">([^<]*)</div><div class="ll-k-value"><span>([^<]*)</span><small>([^<]*)</small>', html)}


def test_kpi_numbers_are_exactly_the_query_results(page, tmp_path):
    cards = _kpis(_html(page))
    assert len(cards) == 4
    conn = q.connect_ro(config.DB_PATH)
    try:
        day = S.DAY
        ranking = q.liquidity_ranking(conn, day)
        alerts = q.alerts_list(conn, day=day)
        trades = q.trade_summary(conn, day)
    finally:
        conn.close()
    assert cards["GTGD khớp trong ngày (gồm ATO/ATC)"] == (html_ui.ty(float(trades["trade_value"].sum())), "tỷ")
    assert cards["Mã có cảnh báo thống kê"] == (html_ui.vi(alerts["symbol"].nunique()), "mã")
    assert cards["Khối lượng khớp liên tục"] == (html_ui.vi(ranking["volume_total"].sum() / 1e6, 1), "triệu cp")
    assert cards["Spread trung vị"] == (html_ui.vi(ranking["spread_bps_median"].median(), 1), "bps")
    assert f"{html_ui.vi(int((alerts['severity'] == 'ALERT').sum()))} cảnh báo mức ALERT" in _html(page)
    assert f"{html_ui.vi(len(trades))} mã có giao dịch" in _html(page)


# ------------------------------------------------------------------------------------------ sort selector
TABLE = pd.DataFrame({"rank": [1, 2, 3], "symbol": ["A", "B", "C"], "trade_value": [5.0, 90.0, float("nan")], "slip_buy_1b_median": [30.0, float("nan"), 4.0],
                      "depth_ok_1b_pct": [100.0, 100.0, 100.0]})


def test_sort_options_default_keeps_the_ranking_order():
    # task 2: the default is buy slippage (smallest first); the new sort options are tested in tests/test_task2_ui.py
    assert v.SORT_OPTIONS[0] == "Slippage mua 1 tỷ (trung vị, mặc định)" and "GTGD" in v.SORT_OPTIONS
    assert list(v.sort_table(TABLE, "GTGD")["symbol"]) == ["B", "A", "C"]                                    # biggest first, missing last
    assert list(v.sort_table(TABLE, v.SORT_OPTIONS[0])["symbol"]) == ["C", "A", "B"]                         # smallest cost first, missing last
    assert list(v.sort_table(TABLE, "GTGD")["rank"]) == [2, 1, 3]                                            # sort_table itself does not renumber (with_display_rank does)


# ------------------------------------------------------------------------------------------ row-count selector
def test_row_options_limit_and_caption():
    assert v.ROW_OPTIONS == ("20", "50", "100", "Tất cả")
    assert v.row_limit("20", 1291) == (20, False) and v.row_limit("100", 40) == (40, False)
    assert v.row_limit("Tất cả", 150) == (150, False)
    assert v.row_limit("Tất cả", 1291) == (v.ALL_ROWS_CAP, True)
    assert v.rows_caption(20, 1291, False) == "Hiển thị 20 / tổng 1.291 mã sau lọc"
    capped = v.rows_caption(v.ALL_ROWS_CAP, 1291, True)
    assert capped.startswith(f"Hiển thị {v.ALL_ROWS_CAP} / tổng 1.291 mã sau lọc") and "giới hạn" in capped


def test_page_has_the_sort_and_row_selectors_and_the_caption(page):
    boxes = {s.label: s for s in page.selectbox}
    assert tuple(boxes["Sắp xếp bảng"].options) == v.SORT_OPTIONS and tuple(boxes["Số dòng hiển thị"].options) == v.ROW_OPTIONS
    assert boxes["Sắp xếp bảng"].value == v.SORT_OPTIONS[0] and boxes["Số dòng hiển thị"].value == "20"
    texts = [c.value for c in page.caption]
    assert any(t.startswith("Hiển thị 3 / tổng 3 mã sau lọc") for t in texts), texts
    boxes["Sắp xếp bảng"].select("GTGD").run()
    assert not page.exception
    boxes = {s.label: s for s in page.selectbox}
    boxes["Số dòng hiển thị"].select("Tất cả").run()
    assert not page.exception and any(c.value.startswith("Hiển thị 3 / tổng 3") for c in page.caption)


def test_mini_chart_column_title_and_bigger_filter_labels():
    h = html_ui.rank_table_html(pd.DataFrame({
        "rank": [1], "symbol": ["FPT"], "board": ["HOSE"], "last_price": [47000], "volume_total": [1], "trade_value": [1.0], "spread_bps_median": [10.0],
        "depth_bid3_median": [1.0], "depth_ask3_median": [1.0], "slippage_buy_bps": [5.0], "spread_trend": [[1.0, 2.0]], "n_bars": [1]}))
    assert "Xu hướng spread (30 phút)" in h
    css = (APP / "static" / "style.css").read_text(encoding="utf-8")
    m = re.search(r'\[data-testid="stWidgetLabel"\][^{]*\{[^}]*font-size:\s*([\d.]+)rem', css)
    assert m and float(m.group(1)) >= 0.95
    assert re.search(r'\[data-baseweb="select"\][^{]*\{[^}]*font-size', css)
