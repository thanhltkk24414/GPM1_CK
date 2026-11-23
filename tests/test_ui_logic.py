"""Pure logic of the Streamlit UI: quick filters, KPI cards with flash on change, replay steps, ?ma= deep link, chart style.
No Streamlit import. Data is SAMPLE (tests/fixtures/sample_db.py) or hand-made."""
import math
import re
import tomllib
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens.app import charts
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]


def _ranking():
    return pd.DataFrame({
        "rank": [1, 2, 3, 4], "symbol": ["AAA", "BBB", "CCC", "DDD"], "board": ["HOSE", "HOSE", "HNX", "UPCOM"],
        "spread_bps_median": [6.0, 14.0, 30.0, 400.0], "depth_bid3_median": [9000.0, 800.0, 500.0, 10.0],
        "depth_ask3_median": [9000.0, 700.0, 400.0, 10.0], "volume_total": [900, 90, 50, 1], "n_bars": [220, 200, 50, 8],
    })


# ------------------------------------------------------------------------------------------ quick filters
def test_board_filter_labels_and_argument():
    assert v.BOARD_FILTERS == ("Tất cả", "HOSE", "HNX", "UPCOM")
    assert v.board_arg("Tất cả") is None and v.board_arg("HNX") == "HNX" and v.board_arg(None) is None


def test_presets_filter_the_ranking():
    r = _ranking()
    assert v.PRESET_LABELS["all"] == "Tất cả"
    assert v.apply_preset(r, "all", set())["symbol"].tolist() == ["AAA", "BBB", "CCC", "DDD"]
    assert v.apply_preset(r, "tight", set())["symbol"].tolist() == ["AAA", "BBB"]                  # spread < 15 bps
    assert v.apply_preset(r, "deep", set())["symbol"].tolist() == ["AAA"]                          # top third of 3-level depth
    assert v.apply_preset(r, "volup", {"BBB", "DDD"})["symbol"].tolist() == ["BBB", "DDD"]
    assert v.apply_preset(r, "bars", set())["symbol"].tolist() == ["AAA", "BBB"]                   # at least 100 minute bars
    assert v.apply_preset(r, "no-such-preset", set())["symbol"].tolist() == ["AAA", "BBB", "CCC", "DDD"]   # unknown: no filtering


def test_presets_on_empty_ranking_do_not_fail():
    e = q.liquidity_ranking(__import__("sqlite3").connect(":memory:"), date(2026, 11, 18))
    for p in v.PRESET_LABELS:
        assert v.apply_preset(e, p, set()).empty


def test_progress_scale_ignores_extreme_values():
    vals = pd.Series([6.0, 14.0, 30.0, 400.0] + [20.0] * 96)
    assert v.scale_max(vals) == pytest.approx(float(vals.quantile(0.95)))          # one outlier does not squash the other bars
    assert v.scale_max(pd.Series([], dtype=float)) == 1.0 and v.scale_max(pd.Series([0.0, 0.0])) == 1.0


# ------------------------------------------------------------------------------------------ deep link
def test_symbol_param_accepts_only_known_symbols():
    known = ["AAA", "FPT"]
    assert v.parse_symbol_param("fpt", known) == "FPT"
    assert v.parse_symbol_param("AAA", known) == "AAA"
    for bad in (None, "", "ZZZ", "<script>", "FPT;DROP", "A" * 40, ["FPT"]):
        assert v.parse_symbol_param(bad, known) is None


# ------------------------------------------------------------------------------------------ KPI cards and flash
def test_flash_class_only_on_a_change_after_the_first_render():
    assert v.flash_class(None, 10.0) == ""                    # first render: nothing to compare with
    assert v.flash_class(10.0, 10.0) == ""
    assert v.flash_class(10.0, 12.0) == "ll-flash-up"
    assert v.flash_class(10.0, 8.0) == "ll-flash-down"
    assert v.flash_class(10.0, None) == "" and v.flash_class(float("nan"), 3.0) == ""


def test_kpi_html_marks_only_changed_cards_and_escapes_text():
    cards = [v.KpiCard("n", "Số mã", 100.0, "100", "mã có thanh phút"),
             v.KpiCard("vol", "Khối lượng <b>x</b>", 5000.0, "5.000", "cp"),
             v.KpiCard("sp", "Spread", 12.5, "12,5", "bps")]
    html = v.kpi_cards_html(cards, previous={"n": 100.0, "vol": 4000.0, "sp": 13.0})
    assert html.count('class="ll-kpi') == 3
    assert html.count("ll-flash-up") == 1 and html.count("ll-flash-down") == 1       # vol up, spread down; n unchanged
    assert "&lt;b&gt;x&lt;/b&gt;" in html and "<b>x</b>" not in html
    first = v.kpi_cards_html(cards, previous={})
    assert "ll-flash" not in first
    assert not re.search(r"https?://|@import|url\(", html)                           # nothing that loads from the network


def test_kpi_values_for_a_ranking_and_for_empty():
    cards = {c.key: c for c in v.ranking_kpis(v.ranking_summary(_ranking()), n_alerts=42)}
    assert cards["symbols"].value == 4 and cards["alerts"].value == 42
    assert cards["spread"].text == "22,0" and cards["volume"].value == 1041          # median of 6, 14, 30, 400 = 22
    assert len(cards) >= 3
    empty = {c.key: c for c in v.ranking_kpis(v.ranking_summary(_ranking().iloc[0:0]), n_alerts=0)}
    assert empty["spread"].text == "n/a" and empty["spread"].value is None and empty["volume"].text == "n/a"


# ------------------------------------------------------------------------------------------ replay
@pytest.fixture(scope="module")
def timeline(tmp_path_factory):
    c = q.connect_ro(S.build_sample_db(tmp_path_factory.mktemp("rp") / "s.db"))
    yield q.market_timeline(c, S.DAY)
    c.close()


def test_replay_kpis_are_cumulative_and_end_at_the_full_day(timeline):
    last = len(timeline) - 1
    first = v.replay_kpis(timeline, 0)
    full = v.replay_kpis(timeline, last)
    assert first["volume"] == int(timeline.iloc[0]["volume"]) and full["volume"] == int(timeline["volume"].sum())
    assert full["alerts"] == int(timeline["n_alerts"].sum()) and full["minute"].strftime("%H:%M") == "09:59"
    mid = v.replay_kpis(timeline, 10)
    assert first["volume"] <= mid["volume"] <= full["volume"] and first["alerts"] <= mid["alerts"] <= full["alerts"]
    assert mid["symbols"] == int(timeline.iloc[10]["n_bars"])


def test_replay_cards_use_the_replay_numbers(timeline):
    cards = {c.key: c for c in v.replay_cards(timeline, 10)}
    assert cards["volume"].value == v.replay_kpis(timeline, 10)["volume"]
    assert "09:" in cards["clock"].text or ":" in cards["clock"].text


def test_replay_step_clamps_and_reports_the_end():
    assert v.replay_next(0, 3, 10) == 3
    assert v.replay_next(8, 3, 10) == 9 and v.replay_next(9, 3, 10) == 9
    assert v.replay_finished(9, 10) and not v.replay_finished(8, 10)
    assert v.replay_next(0, 3, 0) == 0                                              # empty timeline


def test_replay_on_an_empty_timeline_does_not_fail():
    e = q.market_timeline(__import__("sqlite3").connect(":memory:"), date(2026, 11, 18))
    assert v.replay_cards(e, 0) == [] and v.replay_kpis(e, 0) is None


# ------------------------------------------------------------------------------------------ chart style
def test_chart_style_is_uniform_and_follows_the_streamlit_theme():
    import plotly.graph_objects as go

    fig = charts.style_fig(go.Figure(go.Scatter(x=[1, 2], y=[1, 2])), "Tiêu đề", height=300)
    assert fig.layout.height == 300 and fig.layout.title.text == "Tiêu đề"
    assert fig.layout.paper_bgcolor in (None, "rgba(0,0,0,0)") and fig.layout.plot_bgcolor in (None, "rgba(0,0,0,0)")
    assert tuple(fig.layout.colorway) == charts.COLORWAY and len(charts.COLORWAY) >= 4
    assert fig.layout.hovermode == "x unified"
    assert fig.layout.margin.l == charts.MARGIN["l"]


def test_chart_colors_are_distinguishable_without_red_green():
    assert all(re.fullmatch(r"#[0-9A-Fa-f]{6}", c) for c in charts.COLORWAY)
    assert charts.BID_COLOR != charts.ASK_COLOR and charts.BID_COLOR not in ("#2ca02c", "#d62728")


# ------------------------------------------------------------------------------------------ theme file
def _lum(h):
    h = h.lstrip("#")
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _ratio(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_streamlit_config_theme_and_contrast():
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["theme"]["font"] == "sans serif" and cfg["client"]["toolbarMode"] == "minimal"
    primary = cfg["theme"]["primaryColor"]
    # WCAG 1.4.11: user-interface components need at least 3:1 against the background, on the light and the dark default
    assert _ratio(primary, "#FFFFFF") >= 3.0 and _ratio(primary, "#0E1117") >= 3.0
    assert _ratio(primary, "#FFFFFF") >= 3.0                                         # white label on a primary button


def test_pyproject_pins_the_streamlit_minor_version():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r"streamlit>=1\.67,<1\.68", text)


# ------------------------------------------------------------------------------------------ stylesheet
def test_stylesheet_is_local_and_safe():
    css = charts.load_css()
    assert css.strip()
    assert not re.search(r"https?://|@import|fonts\.googleapis", css) and not re.search(r"url\((?!/app/static/fonts/)", css)   # no network, no CDN; only the local font files
    assert "*" not in "".join(re.findall(r"([^{}]+)\{[^}]*font-family", re.sub(r"/\*.*?\*/", "", css, flags=re.S)))               # the font is set on specific selectors, never on *: icons need their own
    assert not re.search(r'\[class\*=', css)                                              # no broad class selectors
    assert not re.search(r"var\(--(primary-color|secondary-background-color|background-color|text-color|font)\)", css)
    for needle in ("tabular-nums", "prefers-reduced-motion", "@keyframes", "ll-kpi", "stDialog", "border-radius", "box-shadow",
                   "translateY"):
        assert needle in css, needle
    motion = css.split("@media (prefers-reduced-motion: no-preference)")[1]                       # all motion is opt-in (see tests/test_style_round.py)
    assert "animation" in motion and "transition" in motion


# ------------------------------------------------------------------------------------------ gaps in the minute series
def test_fill_gaps_inserts_empty_minutes_so_lines_break_instead_of_bridging():
    minutes = pd.to_datetime(["2026-11-18 09:15", "2026-11-18 09:16", "2026-11-18 09:19"]).tz_localize("Asia/Ho_Chi_Minh")
    s = pd.DataFrame({"minute": minutes, "spread_bps": [10.0, 11.0, 12.0], "volume": [5, 6, 7]})
    out = v.fill_gaps(s)
    assert out["minute"].dt.strftime("%H:%M").tolist() == ["09:15", "09:16", "09:17", "09:18", "09:19"]
    assert out["spread_bps"].isna().tolist() == [False, False, True, True, False]
    assert out["volume"].isna().tolist() == [False, False, True, True, False]       # a minute without a bar is not volume 0
    assert str(out["minute"].dt.tz) == "Asia/Ho_Chi_Minh"


def test_fill_gaps_leaves_empty_and_gapless_series_alone():
    e = pd.DataFrame({"minute": pd.to_datetime([]).tz_localize("Asia/Ho_Chi_Minh"), "spread_bps": []})
    assert v.fill_gaps(e).empty
    m = pd.to_datetime(["2026-11-18 09:15", "2026-11-18 09:16"]).tz_localize("Asia/Ho_Chi_Minh")
    s = pd.DataFrame({"minute": m, "spread_bps": [1.0, 2.0]})
    assert v.fill_gaps(s)["spread_bps"].tolist() == [1.0, 2.0]
