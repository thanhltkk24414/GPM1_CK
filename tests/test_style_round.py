"""Style round: one place for colours (CSS tokens in :root), contrast of every text/background pair, motion only inside prefers-reduced-motion.

Pure file and string tests: no database, no network. The contrast table is printed (pytest -s) and also checked.
"""
import base64
import re
import tomllib
from pathlib import Path

import pandas as pd

from liquidity_lens.app import charts, html_ui, tokens

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"
CSS = (APP / "static" / "style.css").read_text(encoding="utf-8")
HEX = re.compile(r"#[0-9A-Fa-f]{3,8}\b")


def _blocks(css: str):
    """(prelude, body) of the top-level {} blocks, comments removed."""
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


def _merged(css: str) -> dict[str, str]:
    """selector -> the bodies of all its blocks joined (a selector may have a base block and a block that adds a layer)."""
    out: dict[str, str] = {}
    for pre, body in _blocks(css):
        out[pre] = out.get(pre, "") + chr(10) + body
    return out


def _outside_motion(css: str) -> str:
    return "\n".join(f"{pre}{{{body}}}" for pre, body in _blocks(css) if "prefers-reduced-motion: no-preference" not in pre)


def _motion_body(css: str) -> str:
    return "\n".join(body for pre, body in _blocks(css) if "prefers-reduced-motion: no-preference" in pre)


# ------------------------------------------------------------------------------------------ tokens in one place
EXPECTED = {"aqua": "#40E4D2", "sand": "#F4EBDC", "card": "#FFFFFF", "line": "#E3E3E3", "alert-bg": "#FFD6E3", "alert-fg": "#B4234A",
            "watch-bg": "#FFFBDD", "watch-fg": "#7A5A00", "teal": "#0E8F7E", "ink": "#0B2B2F", "aqua-soft": "#C6F7F2"}


def test_the_palette_of_the_brief_is_defined_once_as_css_tokens():
    t = tokens.load()
    for name, value in EXPECTED.items():
        assert t[name].upper() == value, name
    assert tokens.TEAL == t["teal"] and tokens.ALERT_FG == t["alert-fg"] and tokens.INK == t["ink"] and tokens.AQUA == t["aqua"]


def test_no_colour_literal_outside_the_root_block_of_the_stylesheet():
    rest = "\n".join(f"{pre}{{{body}}}" for pre, body in _blocks(CSS) if pre.strip() != ":root")
    rest = re.sub(r"url\([^)]*\)|U\+[0-9A-Fa-f,\-U+ ?]+", "", rest)
    assert not HEX.findall(rest), HEX.findall(rest)
    assert "rgba(" not in rest and "rgb(" not in rest           # tints are written with color-mix(in srgb, var(--token) n%, transparent)


def test_no_colour_literal_in_the_python_of_the_app():
    for path in sorted(APP.glob("*.py")):
        assert not HEX.findall(path.read_text(encoding="utf-8")), path.name


def test_streamlit_theme_equals_the_tokens():
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
    t = tokens.load()
    assert cfg["backgroundColor"].upper() == t["sand"].upper() and cfg["secondaryBackgroundColor"].upper() == t["card"].upper()
    assert cfg["textColor"].upper() == t["ink"].upper() and cfg["primaryColor"].upper() == t["teal"].upper()


# ------------------------------------------------------------------------------------------ contrast
def _lum(h: str) -> float:
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _mix(fg: str, bg: str, pct: float) -> str:
    f, b = fg.lstrip("#"), bg.lstrip("#")
    return "#" + "".join(f"{round(int(f[i:i + 2], 16) * pct + int(b[i:i + 2], 16) * (1 - pct)):02X}" for i in (0, 2, 4))


def pairs() -> list[tuple[str, str, str]]:
    t = tokens.load()
    ink, white, sand, aqua = t["ink"], t["card"], t["sand"], t["aqua"]
    grey = _mix(ink, white, 0.06)
    return [
        ("main text on card (white)", ink, white), ("main text on page (sand)", ink, sand),
        ("text on aqua (logo tile, HNX badge only)", ink, aqua), ("text on soft aqua: hero card, selected pill", ink, t["aqua-soft"]),
        ("text on the aqua end of the top band", ink, aqua), ("muted text on soft aqua", t["muted"], t["aqua-soft"]),
        ("muted text on card", t["muted"], white), ("muted text on page", t["muted"], sand),
        ("accent text (teal-text) on card", t["teal-text"], white), ("accent text (teal-text) on page", t["teal-text"], sand),
        ("ALERT badge", t["alert-fg"], t["alert-bg"]), ("WATCH badge and note card", t["watch-fg"], t["watch-bg"]),
        ("alert colour text on card", t["alert-fg"], white), ("alert colour text on page", t["alert-fg"], sand),
        ("watch colour text on card", t["watch-fg"], white), ("positive text on card", t["pos"], white), ("positive text on page", t["pos"], sand),
        ("main text on grey chip (ink 6% on card)", ink, grey), ("muted text on grey chip", t["muted"], grey),
        ("teal-text on HOSE badge (teal 14% on card)", t["teal-text"], _mix(t["teal"], white, 0.14)),
        ("ink on hero chip (ink 10% on aqua)", ink, _mix(ink, aqua, 0.10)),
        ("status text ok on top-bar chip (white)", t["pos"], white), ("status text error on top-bar chip (white)", t["alert-fg"], white),
    ]


def test_every_text_background_pair_has_at_least_4_5_to_1(capsys):
    rows = [(name, fg, bg, ratio(fg, bg)) for name, fg, bg in pairs()]
    with capsys.disabled():
        print("\n  Contrast (WCAG 2.x), text on background:")
        for name, fg, bg, r in rows:
            print(f"  {name:48} {fg} on {bg}  {r:5.2f}:1  {'OK' if r >= 4.5 else 'FAIL'}")
    bad = [(n, round(r, 2)) for n, _, _, r in rows if r < 4.5]
    assert not bad, bad


def test_text_on_aqua_is_the_ink_colour_never_white():
    t = tokens.load()
    assert ratio("#FFFFFF", t["aqua"]) < 2 and ratio(t["ink"], t["aqua"]) >= 4.5
    body = _merged(CSS)
    # second style round: the hero card is a gradient aqua -> blue-green and the selected pill of the dark sidebar is aqua; both carry the ink colour
    for sel in (".ll-kpi-hero", '[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"]'):
        assert sel in body and "var(--aqua)" in body[sel] and "var(--ink)" in body[sel], sel
    assert "var(--ink)" in body[".ll-topbar"] and "alert-bg" not in body[".ll-topbar"]


# ------------------------------------------------------------------------------------------ motion
def test_all_animation_and_transition_live_inside_prefers_reduced_motion_no_preference():
    outside = _outside_motion(CSS)
    assert "@keyframes" not in outside and not re.search(r"\banimation(?:-[a-z]+)?\s*:|\btransition(?:-[a-z]+)?\s*:", outside)
    inside = _motion_body(CSS)
    assert "@keyframes" in inside and "animation:" in inside and "transition:" in inside


def test_only_opacity_and_transform_are_animated():
    inside = _motion_body(CSS)
    seen = 0
    for pre, body in _blocks(inside):
        if pre.startswith("@keyframes"):
            seen += 1
            props = set(re.findall(r"([a-z-]+)\s*:", body))
            allowed = {"opacity", "transform"} | ({"background-position"} if pre.endswith("ll-flow") else set())     # the header band: the lucian-uxui #263 way
            assert props <= allowed, (pre, props)
    assert seen >= 4
    pill_colour = {"background-color 150ms ease-out, color 150ms ease-out, border-color 150ms ease-out", "background-color 150ms ease-out"}   # ui-icons round: the pill/segment fill and the menu item fade between colours (asked for, 150 ms)
    for m in re.finditer(r"transition\s*:\s*([^;]+);", inside):
        if m.group(1).strip() in pill_colour:
            continue
        assert re.fullmatch(r"(?:(?:opacity|transform)\s+[^,]+)(?:,\s*(?:opacity|transform)\s+[^,]+)*", m.group(1).strip()), m.group(1)


def test_no_remote_resource_no_import_no_universal_font_selector():
    assert "@import" not in CSS and "http://" not in CSS and "https://" not in CSS and "//cdn" not in CSS
    for pre, body in _blocks(CSS):
        if "font-family" in body and "@font-face" not in pre:
            assert "*" not in pre, pre


def test_no_table_row_is_animated():
    inside = _motion_body(CSS)               # second style round: the entrance animation is gone, so no row (the first twenty included) animates
    assert "nth-child(-n+20)" not in inside
    assert not re.search(r"\.ll-table\s+(?:tbody\s+)?tr\s*\{[^}]*animation", inside)


def test_hover_and_flash_effects_use_pseudo_element_opacity():
    inside = _motion_body(CSS)
    assert ".ll-kpi::after" in CSS and ".ll-flash-up::before" in CSS
    assert "translateY(-2px)" in inside


# ------------------------------------------------------------------------------------------ html
def _svg(uri: str) -> str:
    return base64.b64decode(uri.split(",", 1)[1]).decode()


def test_sparkline_draw_in_is_inside_the_reduced_motion_query_and_only_when_asked():
    plain = _svg(html_ui.sparkline_uri([1, 3, 2, 5], tokens.TEAL))
    assert "animation" not in plain and "<style" not in plain
    drawn = _svg(html_ui.sparkline_uri([1, 3, 2, 5], tokens.TEAL, draw=True))
    assert "stroke-dashoffset" in drawn and "pathLength" in drawn
    style = drawn.split("<style>")[1].split("</style>")[0]
    assert style.strip().startswith("@media (prefers-reduced-motion: no-preference)") and style.count("animation") >= 1
    assert "<script" not in drawn and "http" not in drawn.replace("http://www.w3.org/2000/svg", "")


def test_topbar_of_a_collected_day_has_no_live_dot_and_replay_has_the_pulse():
    day, last = pd.Timestamp("2026-11-23").date(), pd.Timestamp("2026-11-23 14:45:00")
    hist = html_ui.topbar_html(day, "ok", "Đang thu (kết nối ổn)", last)
    assert "ll-pulse" not in hist and "ll-dot" not in hist and "LIVE" not in hist
    play = html_ui.topbar_html(day, "ok", "Đang thu (kết nối ổn)", last, replay=True)
    assert "ll-pulse" in play and "Đang phát lại" in play and "LIVE" not in play


def test_draw_in_only_when_requested_and_no_entrance_marker():
    spec = [html_ui.KpiSpec("a", "1", "u", [], tokens.TEAL, [1, 2, 3])]
    on, off = html_ui.kpi_row_html(spec), html_ui.kpi_row_html(spec, animate=False)
    assert "data-enter" not in on and "data-enter" not in off
    assert "stroke-dashoffset" in _svg(re.search(r'src="([^"]+)"', on).group(1))
    assert "stroke-dashoffset" not in _svg(re.search(r'src="([^"]+)"', off).group(1))


def test_alert_and_watch_badges_and_the_note_card_use_the_brief_colours():
    css = {pre: b for pre, b in _blocks(CSS)}
    assert "var(--alert-bg)" in css[".ll-chip-alert"] and "var(--alert-fg)" in css[".ll-chip-alert"]
    assert "var(--watch-bg)" in css[".ll-chip-watch"] and "var(--watch-fg)" in css[".ll-chip-watch"]
    assert "var(--watch-bg)" in css[".ll-rail-card.ll-note"] and "var(--watch-fg)" in css[".ll-rail-card.ll-note"]


# ------------------------------------------------------------------------------------------ charts
def test_bid_is_a_solid_teal_line_and_ask_a_dashed_alert_colour():
    assert charts.BID_COLOR == tokens.TEAL and charts.ASK_COLOR == tokens.ALERT_FG
    assert charts.BID_LINE == {"color": tokens.TEAL, "dash": "solid"} and charts.ASK_LINE == {"color": tokens.ALERT_FG, "dash": "dash"}


def test_book_chart_ask_is_hatched_and_bid_is_solid():
    from liquidity_lens.app import dashboard

    book = pd.DataFrame({"bid_price": [100.0], "bid_qty": [5.0], "ask_price": [101.0], "ask_qty": [4.0]})
    bid, ask = dashboard._book_figure(book).data
    assert bid.marker.color == tokens.TEAL and not bid.marker.pattern.shape
    assert ask.marker.color == tokens.ALERT_FG and ask.marker.pattern.shape == "/"


# ------------------------------------------------------------------------------------------ review of the first look: pink band, soft aqua, chips, metrics, charts, logo
def _rules():
    return {pre: b for pre, b in _blocks(CSS)}


def test_top_band_is_aqua_and_centred():
    band = _merged(CSS)[".ll-topbar"]
    assert "var(--ink)" in band and "justify-content: center" in band


def test_rail_header_chip_is_centred_and_wraps_only_when_it_does_not_fit():
    rules = _rules()
    chip = rules[".ll-rail-head .ll-chip"]
    assert "white-space: normal" in chip and "max-width: 100%" in chip and "text-align: center" in chip and "justify-content: center" in chip     # a long label ("ngưỡng p95/p99 hiệu chỉnh trên 4 phiên") wraps inside the card
    assert "flex-wrap: wrap" in rules[".ll-rail-head"]


def test_metric_numbers_use_the_dashboard_font_and_a_heavy_weight():
    hit = [b for pre, b in _blocks(CSS) if "stMetricValue" in pre and "font-family" in b and "font-weight: 800" in b and "Plus Jakarta Sans" in b]
    assert hit
    assert any('[data-testid="stMetric"]' in pre and "font-family" in b for pre, b in _blocks(CSS))


def test_chart_names_are_plain_words():
    import pandas as pd

    from liquidity_lens.app import dashboard

    minute = pd.date_range("2026-11-23 09:00", periods=6, freq="min", tz="Asia/Ho_Chi_Minh")
    series = pd.DataFrame({"minute": minute, "spread_bps": [10.0, 11, 12, 11, 10, 9], "obi3": [0.1, 0.2, -0.1, 0.0, 0.3, 0.2], "volume": [100, 0, 300, 200, 0, 50]})
    fig = dashboard._series_figure(series, "ABC")
    titles = " | ".join(a.text for a in fig.layout.annotations)
    assert "spread_bps" not in titles and "[-1, 1]" not in titles and "Chênh lệch giá mua-bán" in titles and "Mất cân bằng sổ lệnh" in titles
    assert "chỉ số theo phút" not in fig.layout.title.text and "ABC" in fig.layout.title.text
    assert [t.name for t in fig.data] == ["Chênh lệch giá mua-bán", "Mất cân bằng sổ lệnh (OBI3)", "Khối lượng khớp"]
    src = (APP / "dashboard.py").read_text(encoding="utf-8")
    assert '"spread_bps trung vị"' not in src and '"OBI3 trung bình"' not in src and '"Số bar"' not in src.split("def _symbol_detail")[1].split("st.plotly_chart")[0]


def test_symbol_chart_is_denser_and_uses_the_palette():
    import pandas as pd

    from liquidity_lens.app import dashboard

    minute = pd.date_range("2026-11-23 09:00", periods=6, freq="min", tz="Asia/Ho_Chi_Minh")
    series = pd.DataFrame({"minute": minute, "spread_bps": [10.0, 11, 12, 11, 10, 9], "obi3": [0.1, 0.2, -0.1, 0.0, 0.3, 0.2], "volume": [100, 0, 300, 200, 0, 50]})
    spread, obi, vol = dashboard._series_figure(series, "ABC").data
    assert spread.mode == "lines+markers" and obi.mode == "lines+markers"                       # an isolated minute is still visible
    assert spread.line.color == tokens.TEAL and obi.line.color == tokens.ALERT_FG
    assert vol.marker.color == tokens.AQUA and vol.marker.line.color == tokens.TEAL and vol.width == 48000
    fig = dashboard._series_figure(series, "ABC")
    assert any(rb.bounds == (11.5, 13) for rb in fig.layout.xaxis.rangebreaks)                  # the lunch break is not drawn as empty space


def test_filled_charts_use_the_pastel_fills_with_palette_edges():
    import plotly.express as px

    assert charts.FILLS == (tokens.AQUA, tokens.ALERT_BG, tokens.WATCH_BG) and charts.EDGES == (tokens.TEAL, tokens.ALERT_FG, tokens.WATCH_FG)
    df = pd.DataFrame({"x": [1, 2, 3, 4], "metric": ["a", "b", "c", "a"]})
    fig = charts.soft_bars(px.histogram(df, x="x", color="metric"))
    assert [t.marker.color for t in fig.data] == list(charts.FILLS)
    assert [t.marker.line.color for t in fig.data] == list(charts.EDGES) and all(t.marker.line.width >= 1 for t in fig.data)


def test_sidebar_shows_the_supplied_logo():
    h = html_ui.logo_html()
    assert '<img class="ll-logo-mark" src="/app/static/logo.png"' in h and "Liquidity Lens" in h
    assert (APP / "static" / "logo.png").stat().st_size > 1000
