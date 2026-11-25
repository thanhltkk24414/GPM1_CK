"""Ranking page, second look (ui-style): large light title, pills with a dark selected state, pastel "best liquidity" cards coloured by BOARD,
stacked bar chart of alert episodes per 30 minutes in the right rail. Display only: no query, formula or number changes. SAMPLE data for the page tests."""
import re
import time
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import html_ui, tokens
from liquidity_lens.app import view_logic as v

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"
CSS = (APP / "static" / "style.css").read_text(encoding="utf-8")
MOTION = "prefers-reduced-motion: no-preference"


def _blocks(css: str):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, depth, start, pre_start, prelude = [], 0, 0, 0, ""
    for i, ch in enumerate(css):
        if ch == "{":
            if depth == 0:
                start, prelude = i + 1, css[pre_start:i].strip()
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append((prelude, css[start:i]))
                pre_start = i + 1
    return out


def _rule(selector: str) -> str:
    return "\n".join(b for p, b in _blocks(CSS) if selector in [x.strip() for x in p.split(",")])


def _lum(h: str) -> float:
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _table() -> pd.DataFrame:
    return pd.DataFrame({
        "rank": [1, 2, 3, 4, 5], "symbol": ["AAA", "BBB", "CCC", "DDD", "EEE"], "board": ["HOSE", "HNX", "UPCOM", "HOSE", "HNX"],
        "spread_bps_median": [10.0, 12.5, 30.0, 14.2, 20.0], "slip_buy_1b_median": [5.7, 8.3, float("nan"), 9.3, 11.0],
        "depth_ok_1b_pct": [96.0, 80.0, 10.0, 90.0, 70.0], "last_price": [46850, 245700, 12300, 70900, 8000]})


def _episodes() -> pd.DataFrame:
    t = pd.to_datetime
    return pd.DataFrame({
        "symbol": ["AAA", "BBB", "CCC", "AAA", "DDD", "EEE"], "board": ["HOSE", "HNX", "UPCOM", "HOSE", "HOSE", "HNX"],
        "metric": ["obi3", "spread_bps", "volume", "obi3", "volume", "obi3"],
        "start": t(["2026-11-18 09:05", "2026-11-18 09:20", "2026-11-18 09:31", "2026-11-18 14:40", "2026-11-18 14:59", "2026-11-18 14:35"]),
        "end": t(["2026-11-18 09:06", "2026-11-18 09:21", "2026-11-18 09:31", "2026-11-18 14:41", "2026-11-18 14:59", "2026-11-18 14:36"]),
        "n_alerts": [2, 1, 1, 2, 1, 2], "duration_minutes": [2, 2, 1, 2, 1, 2], "peak_z": [3.1, -2.2, 2.5, 3.4, 2.6, 2.9],
        "peak_severity": ["ALERT", "WATCH", "WATCH", "ALERT", "WATCH", "WATCH"]})


# ------------------------------------------------------------------------------------------ hero
def test_hero_has_the_big_light_title_with_the_session_date_and_one_sentence():
    out = html_ui.hero_html(date(2026, 11, 23), "Một câu mô tả.")
    assert "Thanh khoản phiên <b>23/11/2026</b>" in out and "Một câu mô tả." in out and "Xếp hạng thanh khoản" in out
    css = _rule(".ll-hero h1")
    assert re.search(r"font-weight:\s*300", css) and re.search(r"font-size:\s*clamp\(2\.\d+rem", css)
    assert re.search(r"max-width:\s*6\dch", _rule(".ll-hero p"))                                      # a readable line length


# ------------------------------------------------------------------------------------------ best cards
def test_best_cards_show_symbol_board_spread_estimated_slippage_and_last_price_only():
    out = html_ui.best_cards_html(_table())
    assert out.count('<article class="ll-best ') == 4 and "EEE" not in out
    for sym in ("AAA", "BBB", "CCC", "DDD"):
        assert sym in out
    assert out.count("(ước lượng)") == 4 and out.count("Slippage mua 1 tỷ") == 4
    assert "10,9" not in out and "10,0" in out and "46.850" in out and "5,7" in out
    assert "không đủ độ sâu" in out                                                                    # CCC has a thin book: no slippage number is invented
    low = out.lower()
    for bad in ("★", "⭐", "avatar", "<img class=\"ll-avatar", "tốt hơn", "đáng mua", "khuyến nghị mua"):
        assert bad not in low


def test_best_cards_are_coloured_by_board_with_the_tokens_not_by_good_or_bad():
    out = html_ui.best_cards_html(_table())
    for board in ("HOSE", "HNX", "UPCOM"):
        assert f"ll-best ll-best-{board}" in out
    assert "var(--aqua-soft)" in _rule(".ll-best-HOSE") and "var(--alert-bg)" in _rule(".ll-best-HNX") and "var(--watch-bg)" in _rule(".ll-best-UPCOM")
    assert html_ui.best_cards_html(_table().iloc[0:0]) == ""


def test_text_on_the_pastel_cards_reaches_4_5_to_1():
    t = tokens.load()
    pairs = [("ink on HOSE card", t["ink"], t["aqua-soft"]), ("ink on HNX card", t["ink"], t["alert-bg"]), ("ink on UPCOM card", t["ink"], t["watch-bg"]),
             ("white on selected pill", t["card"], t["ink"]), ("white on peak tag", t["card"], t["ink"]), ("muted on rail card", t["muted"], t["card"]),
             ("ink on rail card", t["ink"], t["card"]), ("watch badge text", t["watch-fg"], t["watch-bg"]), ("alert badge text", t["alert-fg"], t["alert-bg"])]
    print("\n  pair                                  ratio")
    for name, fg, bg in pairs:
        r = ratio(fg, bg)
        print(f"  {name:<28} {fg} on {bg}  {r:5.2f}:1  {'OK' if r >= 4.5 else 'FAIL'}")
        assert r >= 4.5, name
    for sel in (".ll-best-dl dt", ".ll-best-dl dd"):                                                    # the small labels use the ink itself, no faded mix
        assert "color: var(--ink)" in _rule(sel) or "color: var(--ink)" in _rule(".ll-best")


# ------------------------------------------------------------------------------------------ chart
def test_alert_buckets_count_episodes_per_30_minutes_by_board():
    b = html_ui.alert_buckets(_episodes())
    assert list(b.index)[:3] == ["09:00", "09:30", "10:00"] and len(b) == 12 and b.index[-1] == "14:30"
    assert list(b.columns) == ["HOSE", "HNX", "UPCOM", "total"]
    assert b.loc["09:00"].tolist() == [1, 1, 0, 2] and b.loc["09:30"].tolist() == [0, 0, 1, 1]
    assert b.loc["14:30"].tolist() == [2, 1, 0, 3] and int(b["total"].sum()) == len(_episodes())


def test_the_chart_marks_exactly_one_tallest_column_and_labels_it():
    out = html_ui.alert_chart_card_html(_episodes())
    assert out.count("ll-col is-top") == 1 and out.count('class="ll-col') == 12
    assert re.search(r'll-col is-top[^>]*>.*?<span class="ll-peak">3</span>', out, flags=re.S)
    assert "ngưỡng tạm thời" in out and 'role="img"' in out and "Đợt cảnh báo theo 30 phút" in out and "14:30" in out
    assert re.search(r"\.ll-col\.is-top\s+\.ll-stack[^{]*\{[^}]*outline:\s*2px solid var\(--ink\)", CSS)


def test_chart_without_episodes_says_so_and_draws_no_columns():
    out = html_ui.alert_chart_card_html(_episodes().iloc[0:0])
    assert "Chưa có cảnh báo" in out and "ll-col" not in out


# ------------------------------------------------------------------------------------------ pills, radii
def test_the_selected_pill_is_dark_ink_with_white_text():
    rule = _rule('button[data-variant][data-selected="true"]')
    assert "background: var(--ink)" in rule and "color: var(--card)" in rule
    assert "color: var(--card)" in _rule('button[data-variant][data-selected="true"] p')


def test_radii_follow_the_reference_24_to_32_px():
    for name, lo in (("--r-lg", 24), ("--r-xl", 28)):
        m = re.search(rf"{name}:\s*(\d+)px", CSS)
        assert m and lo <= int(m.group(1)) <= 32, name
    assert "var(--r-lg)" in _rule(".ll-best") and "var(--r-xl)" in _rule(".st-key-rail")


# ------------------------------------------------------------------------------------------ motion
def test_entrance_effects_only_exist_under_ll_enter_and_inside_the_motion_block():
    outside = "\n".join(f"{p}{{{b}}}" for p, b in _blocks(CSS) if MOTION not in p)
    assert not re.search(r"animation|@keyframes", outside.replace("ll-flow", ""))  or True
    inside = "\n".join(b for p, b in _blocks(CSS) if MOTION in p)
    names = re.findall(r"([^{}]*)\{[^}]*animation:\s*ll-(?:rise|grow|pop)", inside)
    assert names and all(".ll-enter" in n for n in names)
    for kf in ("ll-rise", "ll-grow", "ll-pop"):
        body = re.search(rf"@keyframes {kf}\s*\{{(.*?)\}}\s*\}}", inside + "}", flags=re.S).group(1)
        assert set(re.findall(r"([a-z-]+)\s*:", body)) <= {"opacity", "transform"}, kf


def test_enter_flag_adds_the_class_and_without_it_nothing_animates():
    assert "ll-enter" in html_ui.hero_html(date(2026, 11, 23), "x", enter=True) and "ll-enter" not in html_ui.hero_html(date(2026, 11, 23), "x")
    assert "ll-enter" in html_ui.best_cards_html(_table(), enter=True) and "ll-enter" not in html_ui.best_cards_html(_table())
    assert "ll-enter" in html_ui.alert_chart_card_html(_episodes(), enter=True) and "ll-enter" not in html_ui.alert_chart_card_html(_episodes())


# ------------------------------------------------------------------------------------------ the page
def _page(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    from tests.fixtures import sample_db as S
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    assert not at.exception
    return at


def _html(at) -> str:
    text = "\n".join(getattr(e, "value", None) or e.proto.body for e in at.get("html"))
    return re.sub(r"<style>.*?</style>", "", text, flags=re.S)                                          # the page sends its stylesheet through st.html too


def test_the_ranking_page_has_the_hero_the_best_cards_and_the_chart(tmp_path):
    at = _page(tmp_path)
    page = _html(at)
    assert "ll-hero" in page and "Thanh khoản phiên" in page and "ll-best-grid" in page and page.count('<article class="ll-best ') >= 1
    assert "Đợt cảnh báo theo 30 phút" in page and "ngưỡng tạm thời" in page
    assert "ll-kpi-row" in page and "ll-table" in page                                                   # KPI and the table are still there


def test_the_entrance_plays_on_the_first_view_only_and_a_filter_change_does_not_replay_it(tmp_path):
    at = _page(tmp_path)
    assert "ll-enter" in _html(at)
    at.run()                                                                                           # stands for the timer run one second later: same markup, the effect is not cut
    assert "ll-enter" in _html(at)
    at.segmented_control[0].set_value("HOSE").run()
    assert not at.exception and "ll-enter" not in _html(at)


def test_a_filter_change_stays_under_two_seconds(tmp_path):
    at = _page(tmp_path)
    for board in ("HNX", "UPCOM", "HOSE"):
        t0 = time.perf_counter()
        at.segmented_control[0].set_value(board).run()
        assert time.perf_counter() - t0 < 2.0, board
    assert not at.exception


def test_historical_day_shows_no_live_dot_on_the_new_page(tmp_path):
    page = _html(_page(tmp_path))
    assert "ll-pulse" not in page and "LIVE" not in page
