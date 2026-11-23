"""Dark terminal look, one-line header, sparkline KPI cards, alert feed and the extra liquidity filters (OBI3, slippage, time window).

SAMPLE DATA (tests/fixtures/sample_db.py: invented symbols) and tiny hand-made frames. The queries that existed before are not changed:
the new `window` argument defaults to None and then behaves exactly as before.
"""
import re
import tomllib
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import charts
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "src" / "liquidity_lens" / "app" / "static" / "style.css").read_text(encoding="utf-8")


# ------------------------------------------------------------------------------------------ theme and stylesheet
def test_streamlit_theme_is_the_dark_terminal():
    t = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
    assert t["base"] == "dark" and t["backgroundColor"].upper() == "#0B0A12" and t["secondaryBackgroundColor"].upper() == "#151324"
    assert t["textColor"].upper() == "#F8FAFC"


@pytest.mark.parametrize("needle", [
    "#0B0A12", "#110F1D", "#151324", "#F8FAFC", "#94A3B8",
    "rgba(139, 92, 246, 0.15)",                                      # sidebar right border
    "rgba(139, 92, 246, 0.2)", "rgba(168, 85, 247, 0.5)",            # card border and its hover
    "linear-gradient(90deg, #7C3AED 0%, #5B21B6 100%)",              # selected page pill
    "rgba(245, 158, 11, 0.15)", "#FBBF24", "rgba(244, 63, 94, 0.15)", "#FB7185",   # WATCH and ALERT badges
])
def test_stylesheet_has_the_palette(needle):
    assert needle in CSS


def test_stylesheet_styles_the_sidebar_pages_as_pills_and_the_cards():
    assert re.search(r"stSidebar[^{]*\{[^}]*#110F1D", CSS)
    assert re.search(r"border-radius:\s*12px", CSS) and re.search(r"border-radius:\s*16px", CSS)
    for cls in ("ll-topbar", "ll-pill", "ll-feed", "ll-badge-watch", "ll-badge-alert", "ll-icon"):
        assert cls in CSS, cls
    assert not re.search(r"https?://|@import|url\(", CSS) and "font-family" not in CSS and not re.search(r"\[class\*=", CSS)


def test_charts_use_the_dark_template_transparent_background_and_thin_grid():
    import plotly.graph_objects as go
    fig = charts.style_fig(go.Figure(go.Scatter(x=[1, 2], y=[1, 2])), "T", height=300)
    assert fig.layout.template.layout.paper_bgcolor is not None                       # plotly_dark carries its own colours
    assert fig.layout.paper_bgcolor == "rgba(0,0,0,0)" and fig.layout.plot_bgcolor == "rgba(0,0,0,0)"
    assert fig.layout.yaxis.gridcolor == charts.GRID == "rgba(255,255,255,0.06)" and fig.layout.xaxis.showgrid is False
    assert charts.COLORWAY[:4] == ("#A855F7", "#F59E0B", "#10B981", "#EC4899")


def test_sparkline_has_no_axes_no_margin_and_a_filled_area():
    fig = charts.sparkline([1, 3, 2, 5], "#A855F7", height=60)
    assert fig.layout.xaxis.visible is False and fig.layout.yaxis.visible is False
    assert (fig.layout.margin.l, fig.layout.margin.r, fig.layout.margin.t, fig.layout.margin.b) == (0, 0, 0, 0)
    assert fig.layout.height == 60 and fig.layout.showlegend is False and fig.layout.hovermode is False
    tr = fig.data[0]
    assert tr.fill == "tozeroy" and tr.line.color == "#A855F7" and list(tr.y) == [1, 3, 2, 5]
    assert len(charts.sparkline([], "#A855F7").data[0].y or []) == 0


# ------------------------------------------------------------------------------------------ header and cards (pure functions)
def _status(level="idle", label="Không có dữ liệu mới", detail="Khung cuối cách đây 120 phút."):
    return v.ConnectionStatus(level, label, detail)


def test_header_is_one_bar_with_brand_subtitle_status_pill_and_last_update():
    h = v.header_html(_status(), pd.Timestamp("2026-11-23T15:00:02+07:00"))
    assert 'class="ll-topbar"' in h and "Liquidity Lens" in h and "ll-subtitle" in h
    assert "ll-pill-idle" in h and "Kết nối dữ liệu" in h and "Không có dữ liệu mới" in h
    assert "2026-11-23 15:00:02" in h and "Cập nhật gần nhất" in h
    assert "chưa có" in v.header_html(_status(), None)
    assert "<script" not in v.header_html(_status("error", "<script>x</script>"), None)                    # texts are escaped


def test_sparkline_series_per_card():
    tl = pd.DataFrame({"minute": pd.to_datetime(["2026-11-18 09:15", "2026-11-18 09:16", "2026-11-18 09:17"]).tz_localize("Asia/Ho_Chi_Minh"),
                       "n_bars": [10, 12, 11], "volume": [100, 50, 25], "spread_median": [8.0, float("nan"), 9.0], "n_alerts": [0, 2, 1]})
    assert v.sparkline_series(tl, "symbols") == [10, 12, 11]
    assert v.sparkline_series(tl, "spread") == [8.0, 9.0]                                    # a minute without a median is skipped, not zero
    assert v.sparkline_series(tl, "volume") == [100, 150, 175]                               # cumulative
    assert v.sparkline_series(tl, "alerts") == [0, 2, 3]
    assert v.sparkline_series(tl.iloc[0:0], "volume") == []


def test_kpi_tones_and_card_html():
    assert v.KPI_TONES["symbols"] == "#A855F7" and v.KPI_TONES["spread"] == "#F59E0B"
    assert v.KPI_TONES["volume"] == "#10B981" and v.KPI_TONES["alerts"] == "#EC4899"
    html = v.kpi_spark_html(v.KpiCard("symbols", "Số mã có dữ liệu", 1291.0, "1.291", "mã có thanh phút"), "#A855F7")
    assert 'class="ll-kpi' in html and "ll-icon" in html and "1.291" in html and "Số mã có dữ liệu" in html and "#A855F7" in html


# ------------------------------------------------------------------------------------------ alert feed
EPISODES = pd.DataFrame({
    "symbol": ["AAA", "BBB", "CCC", "DDD"], "board": ["HOSE", "HNX", "UPCOM", "HOSE"], "metric": ["obi3", "volume", "spread_bps", "obi3"],
    "start": pd.to_datetime(["2026-11-18 09:20", "2026-11-18 10:00", "2026-11-18 14:10", "2026-11-18 14:20"]).tz_localize("Asia/Ho_Chi_Minh"),
    "end": pd.to_datetime(["2026-11-18 09:22", "2026-11-18 10:03", "2026-11-18 14:12", "2026-11-18 14:25"]).tz_localize("Asia/Ho_Chi_Minh"),
    "n_alerts": [3, 2, 1, 4], "duration_minutes": [3, 4, 3, 6], "peak_z": [4.3, -5.6, 9.1, 3.0], "peak_severity": ["WATCH", "ALERT", "ALERT", "WATCH"],
})


def test_feed_lists_the_newest_episodes_first_with_badges_and_z():
    html = v.alert_feed_html(EPISODES, limit=3)
    assert html.index("DDD") < html.index("CCC") < html.index("BBB") and "AAA" not in html                   # newest end first, limit 3
    assert "ll-badge-alert" in html and "ll-badge-watch" in html
    for needle in ("HOSE", "UPCOM", "spread_bps", "z = +3,0", "z = +9,1", "z = -5,6", "14:25"):
        assert needle in html, needle


def test_feed_up_to_a_replayed_minute_and_empty():
    rows = v.alert_feed_episodes(EPISODES, upto=pd.Timestamp("2026-11-18 10:00+07:00"))
    assert list(rows["symbol"]) == ["BBB", "AAA"]                                                           # DDD and CCC have not started
    assert "Chưa có cảnh báo" in v.alert_feed_html(EPISODES.iloc[0:0])
    assert "<b>" not in v.alert_feed_html(EPISODES.assign(symbol=["<b>", "B", "C", "D"]))                   # escaped


# ------------------------------------------------------------------------------------------ filters
def test_obi_filter():
    t = pd.DataFrame({"symbol": ["A", "B", "C", "D"], "obi3_median": [0.5, -0.4, 0.1, float("nan")]})
    assert v.OBI_FILTERS == ("Tất cả", "Áp lực mua > +0.3", "Áp lực bán < -0.3")
    assert list(v.apply_obi_filter(t, "Tất cả")["symbol"]) == ["A", "B", "C", "D"]
    assert list(v.apply_obi_filter(t, "Áp lực mua > +0.3")["symbol"]) == ["A"]
    assert list(v.apply_obi_filter(t, "Áp lực bán < -0.3")["symbol"]) == ["B"]


def test_slippage_filter_drops_symbols_without_a_number():
    t = pd.DataFrame({"symbol": ["A", "B", "C", "D"], "slippage_buy_bps": [5.0, 20.0, 40.0, float("nan")]})
    assert v.SLIPPAGE_FILTERS == ("Tất cả", "< 10 bps", "< 25 bps")
    assert list(v.apply_slippage_filter(t, "Tất cả")["symbol"]) == ["A", "B", "C", "D"]
    assert list(v.apply_slippage_filter(t, "< 10 bps")["symbol"]) == ["A"]
    assert list(v.apply_slippage_filter(t, "< 25 bps")["symbol"]) == ["A", "B"]                              # "not deep enough" (NaN) never passes


def test_time_windows():
    assert list(v.WINDOWS) == ["Cả phiên", "Phiên sáng", "Phiên chiều", "Cuối phiên 14:00-14:29"]
    assert v.window_bounds("Cả phiên") is None
    assert v.window_bounds("Phiên sáng") == ("09:00", "11:29")
    assert v.window_bounds("Phiên chiều") == ("13:00", "14:59")
    assert v.window_bounds("Cuối phiên 14:00-14:29") == ("14:00", "14:29")


# ------------------------------------------------------------------------------------------ queries with a window
@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    c = q.connect_ro(S.build_sample_db(tmp_path_factory.mktemp("term") / "s.db"))
    yield c
    c.close()


def test_default_window_changes_nothing(conn):
    a = q.liquidity_ranking(conn, S.DAY)
    b = q.liquidity_ranking(conn, S.DAY, window=None)
    pd.testing.assert_frame_equal(a, b)
    assert list(a.columns) == q.RANKING_COLUMNS


def test_window_restricts_the_bars_the_ranking_is_computed_from(conn):
    full = q.liquidity_ranking(conn, S.DAY).set_index("symbol")
    early = q.liquidity_ranking(conn, S.DAY, window=("09:00", "09:30")).set_index("symbol")
    assert 0 < early["n_bars"].sum() < full["n_bars"].sum()
    assert early["volume_total"].sum() <= full["volume_total"].sum()
    bars = q.day_bars(conn, S.DAY)
    hhmm = bars["minute"].dt.strftime("%H:%M")
    assert int(early["n_bars"].sum()) == int(((hhmm >= "09:00") & (hhmm <= "09:30")).sum())
    assert q.liquidity_ranking(conn, S.DAY, window=("13:00", "14:59")).empty                                # the sample has no afternoon


def test_symbol_window_stats(conn):
    s = q.symbol_window_stats(conn, S.DAY)
    assert list(s.columns) == q.WINDOW_STATS_COLUMNS and {"AAA", "HHH", "UUU"} <= set(s["symbol"])
    bars = q.day_bars(conn, S.DAY)
    aaa = bars[bars.symbol == "AAA"]["obi3"].median()
    assert s.loc[s.symbol == "AAA", "obi3_median"].iloc[0] == pytest.approx(aaa)
    assert q.symbol_window_stats(conn, S.DAY, window=("13:00", "14:59")).empty
    assert set(q.symbol_window_stats(conn, S.DAY, board="HNX")["symbol"]) == {"HHH"}


def test_slippage_ranking_in_a_window_uses_the_last_snapshot_inside_it(conn):
    early = q.slippage_ranking(conn, S.DAY, q=1_000_000, window=("09:00", "09:30"))
    late = q.slippage_ranking(conn, S.DAY, q=1_000_000)
    e, l = early.set_index("symbol"), late.set_index("symbol")
    assert (e["snapshot_ts"] <= pd.Timestamp(f"{S.DAY} 09:31+07:00")).all()
    assert (l["snapshot_ts"].loc[e.index] >= e["snapshot_ts"]).all()
    assert q.slippage_ranking(conn, S.DAY, q=1_000_000, window=("13:00", "14:59")).empty


# ------------------------------------------------------------------------------------------ the page
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

SCRIPT = str(ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py")


@pytest.fixture
def page(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "ui.db"))
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    return at


def _md(at):
    return "\n".join(e.value for e in at.markdown)


def test_header_is_a_single_top_bar_and_the_long_text_moved_to_the_expander(page):
    assert not page.exception
    md = _md(page)
    assert md.count('class="ll-topbar"') == 1 and "Kết nối dữ liệu" in md and "Cập nhật gần nhất" in md
    assert len(page.metric) == 0 and len(page.title) == 0                                    # no big title, no st.metric for the update time
    exp = [e for e in page.expander if e.label == "Phương pháp tính và giới hạn"]
    assert len(exp) == 1
    inside = " ".join(m.value for m in exp[0].markdown)
    assert "Mục tiêu" in inside and "Đối tượng" in inside


def test_kpi_row_has_four_sparkline_cards_in_the_four_tones(page):
    md = _md(page)
    for color in ("#A855F7", "#F59E0B", "#10B981", "#EC4899"):
        assert color in md, color
    assert md.count("ll-icon") >= 4
    assert len(page.get("plotly_chart")) >= 4 + 2                                            # four sparklines plus the two ranking charts


def test_ranking_page_has_the_alert_feed_and_a_button_to_the_alerts_page(page):
    md = _md(page)
    assert "Cảnh báo nổi bật mới nhất" in md and "ll-feed" in md
    btn = [b for b in page.button if "Xem tất cả cảnh báo" in b.label]
    assert len(btn) == 1
    btn[0].click().run()
    assert page.sidebar.radio[0].value == "Cảnh báo" and not page.exception


def test_the_three_extra_filters_exist_and_the_window_changes_the_table(page):
    labels = {s.label: s for s in page.selectbox}
    assert {"Hướng OBI3", "Slippage mua 100 triệu", "Khung giờ"} <= set(labels)
    assert tuple(labels["Hướng OBI3"].options) == v.OBI_FILTERS and tuple(labels["Slippage mua 100 triệu"].options) == v.SLIPPAGE_FILTERS
    assert tuple(labels["Khung giờ"].options) == tuple(v.WINDOWS)
    labels["Khung giờ"].select("Phiên chiều").run()                                          # the sample has no afternoon bars
    assert not page.exception and any("Không có thanh phút" in i.value or "Không có mã" in i.value for i in page.info)


def test_slippage_filter_in_the_page_leaves_no_symbol_when_none_is_deep_enough(page):
    s = {x.label: x for x in page.selectbox}["Slippage mua 100 triệu"]
    s.select("< 10 bps").run()
    assert not page.exception and any("Không có mã nào khớp" in i.value for i in page.info)            # the sample books are too thin for 100 million
