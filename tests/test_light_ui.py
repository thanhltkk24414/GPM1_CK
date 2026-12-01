"""Light mint-and-teal look taken from an earlier interface prototype: HTML pieces (data-URI sparklines, KPI row, ranking table, alert and board-value cards),
the local Plus Jakarta Sans font, the two new read-only trade queries and the "dash instead of None" fix.

SAMPLE DATA only (tests/fixtures/sample_db.py: invented symbols) and tiny hand-made frames.
"""
import base64
import re
import tomllib
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import charts, html_ui
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"
CSS = (APP / "static" / "style.css").read_text(encoding="utf-8")
TZ = "Asia/Ho_Chi_Minh"


# ------------------------------------------------------------------------------------------ theme, font, stylesheet
def test_theme_is_light_mint_teal_and_static_files_are_served():
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    t = cfg["theme"]
    assert t["base"] == "light" and t["primaryColor"].upper() == "#0E8F7E" and t["backgroundColor"].upper() == "#F4EBDC"
    assert t["textColor"].upper() == "#0B2B2F" and cfg["server"]["enableStaticServing"] is True


def test_font_files_are_local_with_their_licence():
    fonts = APP / "static" / "fonts"
    names = {p.name for p in fonts.iterdir()}
    assert {"PlusJakartaSans-latin.woff2", "PlusJakartaSans-vietnamese.woff2", "PlusJakartaSans-latin-ext.woff2", "OFL.txt"} <= names
    assert (fonts / "PlusJakartaSans-latin.woff2").read_bytes()[:4] == b"wOF2"
    assert "SIL OPEN FONT LICENSE" in (fonts / "OFL.txt").read_text(encoding="utf-8")
    doc = (ROOT / "docs" / "ui_font_and_html.md").read_text(encoding="utf-8")
    for needle in ("Plus Jakarta Sans", "OFL", "tokotype", "woff2"):
        assert needle in doc, needle


def test_stylesheet_has_the_light_palette_the_local_font_and_stays_safe():
    for needle in ("#F4EBDC", "#40E4D2", "#0E8F7E", "#0B2B2F", "#E3E3E3", "#FFD6E3", "#B4234A", "#FFFBDD", "#7A5A00", "@font-face", "Plus Jakarta Sans",
                   "/app/static/fonts/PlusJakartaSans-vietnamese.woff2", "prefers-reduced-motion", "tabular-nums", "ll-kpi", "ll-table", "ll-rail"):
        assert needle in CSS, needle
    assert not re.search(r"https?://|@import|fonts\.googleapis", CSS)                         # nothing is fetched
    assert not re.search(r"url\((?!/app/static/fonts/)", CSS)                                  # only the local font files
    assert not re.search(r"\[class\*=", CSS)
    # the font is applied to our own HTML and the main content by inheritance; never with a universal selector (icons keep their own font)
    for sel in re.findall(r"([^{}]+)\{[^}]*font-family[^}]*\}", re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)):
        if "@font-face" in sel:
            continue
        assert "*" not in sel and "Icon" not in sel and "material" not in sel.lower(), sel


def test_plotly_style_uses_the_same_font_size_margin_and_palette():
    import plotly.graph_objects as go
    fig = charts.style_fig(go.Figure(go.Scatter(x=[1, 2], y=[1, 2])), "T", height=300)
    assert fig.layout.font.family.startswith("Plus Jakarta Sans") and fig.layout.font.size == charts.FONT_SIZE == 14
    assert fig.layout.title.font.size == charts.TITLE_SIZE == 18
    assert charts.COLORWAY[:4] == ("#0E8F7E", "#B4234A", "#0B2B2F", "#0A6B72")
    assert charts.BID_COLOR == "#0E8F7E" and charts.ASK_COLOR == "#B4234A"
    assert fig.layout.paper_bgcolor == "rgba(0,0,0,0)" and fig.layout.yaxis.gridcolor == charts.GRID
    assert fig.layout.margin.t == charts.MARGIN["t"]
    assert "plotly_dark" not in repr(fig.layout.template.layout.paper_bgcolor)


# ------------------------------------------------------------------------------------------ data-URI sparklines
def _svg(uri):
    assert uri.startswith("data:image/svg+xml;base64,")
    return base64.b64decode(uri.split(",", 1)[1]).decode("utf-8")


def test_sparkline_is_a_data_uri_svg_with_gradient_area_and_end_dot():
    svg = _svg(html_ui.sparkline_uri([1, 3, 2, 5], "#0E8F7E"))
    assert "<linearGradient" in svg and 'stroke="#0E8F7E"' in svg and "<circle" in svg and "vector-effect" in svg
    assert "http" not in svg.replace("http://www.w3.org/2000/svg", "")
    bars = _svg(html_ui.sparkline_uri([1, 3, 2, 5], "#6C5BD6", bars=True))
    assert bars.count("<rect") == 4
    assert html_ui.sparkline_uri([], "#0E8F7E") == "" and html_ui.sparkline_uri([4], "#0E8F7E") == ""        # fewer than 2 points: nothing to draw
    nan = html_ui.sparkline_uri([1, float("nan"), 3], "#0E8F7E")
    assert "nan" not in _svg(nan).lower()


def test_sparkline_img_is_aria_hidden():
    img = html_ui.sparkline_img([1, 2, 3], "#0E8F7E", cls="x")
    assert img.startswith("<img") and 'aria-hidden="true"' in img and 'class="ll-spark x"' in img and "data:image/svg+xml" in img


# ------------------------------------------------------------------------------------------ number formats
def test_vietnamese_number_formats():
    assert html_ui.vi(1234567.891, 1) == "1.234.567,9" and html_ui.vi(0.5, 2) == "0,50" and html_ui.vi(None) == "—" and html_ui.vi(float("nan")) == "—"
    assert html_ui.ty(10_640_000_000) == "10,6" and html_ui.ty(None) == "—"
    assert html_ui.price(47000) == "47.000" and html_ui.price(None) == "—"
    assert html_ui.shares(15_300_000) == "15,3 tr" and html_ui.shares(482_100) == "482,1 N" and html_ui.shares(900) == "900" and html_ui.shares(None) == "—"


# ------------------------------------------------------------------------------------------ top bar, logo
def test_topbar_has_session_status_and_last_update_and_escapes():
    h = html_ui.topbar_html(pd.Timestamp("2026-11-23").date(), "idle", "Không có dữ liệu mới", pd.Timestamp("2026-11-23T15:00:02+07:00"))
    assert 'class="ll-topbar"' in h and "Phiên 23/11/2026" in h and "Không có dữ liệu mới" in h and "ll-pill-idle" in h
    assert "Cập nhật gần nhất 2026-11-23 15:00:02" in h
    assert "chưa có" in html_ui.topbar_html(pd.Timestamp("2026-11-23").date(), "none", "x", None)
    assert "<script" not in html_ui.topbar_html(pd.Timestamp("2026-11-23").date(), "error", "<script>x</script>", None)


def test_logo_and_page_title():
    assert "Liquidity Lens" in html_ui.logo_html() and "Giám sát thanh khoản" in html_ui.logo_html()
    t = html_ui.page_title_html("Xếp hạng thanh khoản", "16 mã mẫu")
    assert "<h1" in t and "Xếp hạng thanh khoản" in t and "16 mã mẫu" in t


# ------------------------------------------------------------------------------------------ KPI cards
CARDS = [
    html_ui.KpiSpec("GTGD khớp trong ngày", "10,6", "tỷ", ["1 phiên dữ liệu"], "#0E8F7E", [1, 2, 4]),
    html_ui.KpiSpec("Mã có cảnh báo", "461", "mã", ["ngưỡng tạm thời"], "#6C5BD6", [1, 3, 2], bars=True),
    html_ui.KpiSpec("Khối lượng khớp liên tục", "418,8", "triệu cp", ["HOSE 80%"], "#FFFFFF", [1, 2, 3], hero=True, progress=0.8),
    html_ui.KpiSpec("Spread trung vị", "343,9", "bps", ["HNX 403,9", "UPCOM 788,6"], "#B7791F", [5, 3, 4]),
]


def test_kpi_row_has_equal_cards_chips_sparklines_and_one_hero():
    h = html_ui.kpi_row_html(CARDS)
    assert len(re.findall(r'class="ll-kpi(?: ll-kpi-hero)?"', h)) == 4 and h.count("ll-spark") == 4 and h.count("ll-kpi-hero") == 1
    for needle in ("GTGD khớp trong ngày", "10,6", "tỷ", "1 phiên dữ liệu", "HNX 403,9", "ll-chip", "ll-progress", "width:80%"):
        assert needle in h, needle
    assert "<script" not in html_ui.kpi_row_html([html_ui.KpiSpec("<script>", "1", "", [], "#000000", [])])


def test_kpi_cards_from_the_ranking_data():
    ranking = pd.DataFrame({"symbol": ["A", "B", "C"], "board": ["HOSE", "HNX", "UPCOM"], "spread_bps_median": [10.0, 40.0, 80.0],
                            "volume_total": [1_000_000, 200_000, 100_000], "n_bars": [100, 80, 50]})
    timeline = pd.DataFrame({"minute": pd.to_datetime(["2026-11-23 09:15", "2026-11-23 09:16", "2026-11-23 09:17"]).tz_localize(TZ),
                             "n_bars": [3, 3, 3], "volume": [100, 50, 25], "spread_median": [10.0, 12.0, 11.0], "n_alerts": [0, 2, 1]})
    cards = html_ui.ranking_kpi_specs(ranking, timeline, n_alerts=3, n_alert_symbols=2, n_alert_level=1, trade_value=10_640_000_000, n_traded=2)
    assert [c.label for c in cards] == ["GTGD khớp trong ngày (gồm ATO/ATC)", "Mã có cảnh báo thống kê", "Khối lượng khớp liên tục", "Spread trung vị"]
    assert cards[0].value == "10,6" and cards[0].unit == "tỷ"
    assert cards[1].value == "2" and any("1 cảnh báo mức ALERT" in c for c in cards[1].chips) and cards[1].bars
    assert cards[2].hero and cards[2].progress == pytest.approx(1_000_000 / 1_300_000) and any(c.startswith("HOSE") for c in cards[2].chips)
    assert cards[3].value == "40,0" and cards[3].chips == ["HOSE 10,0", "HNX 40,0", "UPCOM 80,0"]               # median of the three symbols' medians, chips per board


# ------------------------------------------------------------------------------------------ ranking table
ROWS = pd.DataFrame({
    "rank": [1, 2], "symbol": ["FPT", "ACV"], "board": ["HOSE", "UPCOM"], "last_price": [47000, None], "volume_total": [15_300_000, 482_100],
    "trade_value": [721_800_000_000, None], "spread_bps_median": [10.6, 26.4], "depth_bid3_median": [1000.0, 500.0], "depth_ask3_median": [900.0, 400.0],
    "slip_buy_1b_median": [7.5, float("nan")], "depth_ok_1b_pct": [80.0, 10.0], "slip_buy_100m_median": [3.0, float("nan")], "depth_ok_100m_pct": [100.0, 0.0], "spread_trend": [[8.0, 9.0, 10.0], [20.0, 30.0]], "n_bars": [120, 90]})


def test_ranking_table_is_html_with_units_dashes_and_a_sparkline_per_row():
    h = html_ui.rank_table_html(ROWS)
    assert h.startswith('<div class="ll-table-wrap"') and "<table" in h and h.count("<tr") == 1 + 2
    for needle in ("FPT", "HOSE", "47.000", "15.300,0", "721,8", "10,6", "bps", "7,5", "Giá cuối", "GTGD (tỷ)", "Spread", "Slippage mua"):
        assert needle in h, needle
    assert h.count("ll-spark") == 2
    acv = h[h.index("ACV"):]
    text = re.sub(r'src="[^"]*"', "", h)                                                          # the data URIs are base64: leave them out of the text check
    assert "—" in acv and "None" not in text and "nan" not in text.lower()                        # a missing number is a dash, never None or nan
    assert "<script" not in html_ui.rank_table_html(ROWS.assign(symbol=["<script>", "B"]))


def test_ranking_table_empty():
    assert "Không có mã nào" in html_ui.rank_table_html(ROWS.iloc[0:0])


# ------------------------------------------------------------------------------------------ right rail
EPISODES = pd.DataFrame({
    "symbol": ["ACV", "TCB"], "board": ["UPCOM", "HOSE"], "metric": ["spread_bps", "volume"],
    "start": pd.to_datetime(["2026-11-23 10:11", "2026-11-23 13:42"]).tz_localize(TZ), "end": pd.to_datetime(["2026-11-23 10:11", "2026-11-23 13:44"]).tz_localize(TZ),
    "n_alerts": [1, 3], "duration_minutes": [1, 3], "peak_z": [99.0, 41.6], "peak_severity": ["ALERT", "WATCH"]})


def test_alert_card_has_the_title_chip_items_with_a_sentence_and_the_button_slot():
    h = html_ui.alert_card_html(EPISODES)
    assert 'class="ll-rail-card ll-alerts"' in h and "Đợt cảnh báo nổi bật" in h and "ngưỡng tạm thời" in h
    assert h.index("TCB") < h.index("ACV")                                                    # newest end first
    assert "Spread nới rộng bất thường" in h and "Khối lượng tăng bất thường" in h and "z = +99,0" in h and "lúc 10:11" in h and "13:42 đến 13:44 (3 cảnh báo)" in h
    assert "ll-chip-alert" in h and "ll-chip-watch" in h and ">ALERT<" in h and ">WATCH<" in h
    assert "Chưa có cảnh báo" in html_ui.alert_card_html(EPISODES.iloc[0:0])


def test_board_value_card_sums_what_was_collected_and_says_so():
    summary = pd.DataFrame({"symbol": ["A", "B", "C"], "board": ["HOSE", "HOSE", "HNX"], "trade_value": [8_000_000_000, 2_000_000_000, 500_000_000]})
    rows = html_ui.board_value_rows(summary)
    assert rows == [("HOSE", 2, 10_000_000_000), ("HNX", 1, 500_000_000), ("UPCOM", 0, 0)]
    h = html_ui.board_value_card_html(summary)
    assert "GTGD theo sàn" in h and "tổng của các mã thu được, gồm ATO/ATC" in h and "10,0 tỷ" in h and "95,2%" in h and "HNX" in h
    assert "Chưa có" in html_ui.board_value_card_html(summary.iloc[0:0])


def test_note_card():
    assert "ll-rail-card" in html_ui.note_card_html("Công cụ phân tích học thuật") and "Công cụ phân tích học thuật" in html_ui.note_card_html("Công cụ phân tích học thuật")


# ------------------------------------------------------------------------------------------ queries
@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    c = q.connect_ro(S.build_sample_db(tmp_path_factory.mktemp("light") / "s.db"))
    yield c
    c.close()


def test_trade_summary_last_price_and_value(conn):
    t = q.trade_summary(conn, S.DAY)
    assert list(t.columns) == q.TRADE_SUMMARY_COLUMNS
    aaa = t[t.symbol == "AAA"].iloc[0]
    raw = conn.execute("SELECT price, SUM(price * qty), COUNT(*) FROM trade_tick WHERE symbol='AAA'").fetchone()
    assert aaa["trade_value"] == raw[1] and aaa["n_trades"] == raw[2] and aaa["board"] == "HOSE"
    last = conn.execute("SELECT price FROM trade_tick WHERE symbol='AAA' ORDER BY ts DESC, rowid DESC LIMIT 1").fetchone()[0]
    assert aaa["last_price"] == last
    assert set(q.trade_summary(conn, S.DAY, board="HNX")["symbol"]) <= {"HHH"}
    e = q.trade_summary(conn, pd.Timestamp("2026-11-30").date())
    assert e.empty and list(e.columns) == q.TRADE_SUMMARY_COLUMNS


# ------------------------------------------------------------------------------------------ the dash instead of None
def test_dash_columns_turn_missing_numbers_into_a_dash_and_keep_the_rest():
    t = pd.DataFrame({"a": [1.234, float("nan"), None], "b": [1, 2, 3]})
    out = v.dash_columns(t, {"a": 1})
    assert list(out["a"]) == ["1.2", "—", "—"] and list(out["b"]) == [1, 2, 3]
    assert "None" not in out.to_string()


# ------------------------------------------------------------------------------------------ the page
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

SCRIPT = str(APP / "dashboard.py")


@pytest.fixture
def page(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "ui.db"))
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    assert not at.exception
    return at


def _html(at):
    parts = [e.value for e in at.markdown]
    for e in at.get("html"):
        parts.append(getattr(e, "value", None) or e.proto.body)
    return "\n".join(parts)


def test_page_structure_topbar_kpis_table_and_rail(page):
    h = _html(page)
    assert h.count('class="ll-topbar"') == 1 and "phiên " in h
    assert 'class="ll-kpi-row"' in h and h.count('class="ll-kpi ll-kpi-hero"') == 1
    assert "ll-table" in h and "ll-rail-card ll-alerts" in h and "GTGD theo sàn" in h
    assert len(page.title) == 0 and len(page.metric) == 0


def test_db_path_moved_to_the_data_source_expander_in_the_sidebar(page):
    exp = [e for e in page.sidebar.expander if e.label == "Nguồn dữ liệu"]
    assert len(exp) == 1
    assert page.sidebar.text_input[0].label == "Cơ sở dữ liệu SQLite (chỉ đọc)" and page.sidebar.text_input[0].value == str(config.DB_PATH)


def test_filters_sit_in_one_card_container(page):
    labels = {s.label for s in page.selectbox}
    assert {"Hướng OBI3", "Slippage mua 100 triệu", "Khung giờ"} <= labels


def test_canvas_tables_show_a_dash_not_none(page):
    for d in page.dataframe:
        assert "None" not in d.value.astype(str).to_string(), d.value.columns.tolist()
    assert "None" not in "\n".join(e.value for e in page.markdown)
