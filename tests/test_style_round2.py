"""Second style round: dark sidebar, KPI gradient, 16 px cards with a gradient border, ported CSS effects (halo, flowing header), no entrance animation, holiday status,
review of the displayed words. Files and strings only, plus the SAMPLE database for the page."""
import ast
import base64
import re
import tomllib
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import html_ui, tokens
from liquidity_lens.app import view_logic as v

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"
CSS = (APP / "static" / "style.css").read_text(encoding="utf-8")
HEX = re.compile(r"#[0-9A-Fa-f]{3,8}\b")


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


def _motion() -> str:
    return "\n".join(b for p, b in _blocks(CSS) if "prefers-reduced-motion: no-preference" in p)


def _lum(h: str) -> float:
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def ratio(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ------------------------------------------------------------------------------------------ tokens and contrast
def test_new_tokens_exist_once_in_root():
    t = tokens.load()
    assert t["aqua-end"] == "#3DC6F0" and t["on-ink"] == "#E6F4F2" and t["on-ink-muted"] == "#A9CFCB" and t["ink-raised"] == "#14393E"
    rest = "\n".join(f"{p}{{{b}}}" for p, b in _blocks(CSS) if p.strip() != ":root")
    assert not HEX.findall(re.sub(r"url\([^)]*\)|U\+[0-9A-Fa-f,\-U+ ?]+", "", rest))


def test_contrast_of_the_dark_sidebar_and_of_both_ends_of_the_kpi_gradient(capsys):
    t = tokens.load()
    pairs = [("sidebar text on the dark sidebar", t["on-ink"], t["ink"]), ("sidebar secondary text on the dark sidebar", t["on-ink-muted"], t["ink"]),
             ("sidebar text on raised sidebar surface", t["on-ink"], t["ink-raised"]), ("sidebar secondary text on raised surface", t["on-ink-muted"], t["ink-raised"]),
             ("ink on the aqua end of the KPI gradient", t["ink"], t["aqua"]), ("ink on the blue-green end of the KPI gradient", t["ink"], t["aqua-end"]),
             ("ink on the selected pill (aqua) in the sidebar", t["ink"], t["aqua"]), ("aqua accent on the dark sidebar", t["aqua"], t["ink"])]
    with capsys.disabled():
        print("\n  Contrast of the second style round:")
        for name, fg, bg in pairs:
            print(f"  {name:52} {fg} on {bg}  {ratio(fg, bg):5.2f}:1")
    assert all(ratio(fg, bg) >= 4.5 for _, fg, bg in pairs)


def test_streamlit_sidebar_theme_equals_the_tokens():
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]["sidebar"]
    t = tokens.load()
    assert cfg["backgroundColor"].upper() == t["ink"] and cfg["textColor"].upper() == t["on-ink"] and cfg["secondaryBackgroundColor"].upper() == t["ink-raised"]


# ------------------------------------------------------------------------------------------ dark sidebar
def test_sidebar_is_dark_and_every_widget_text_is_light():
    assert "var(--ink)" in _rule('[data-testid="stSidebar"]')
    for sel in ('[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p', '[data-testid="stSidebar"] [data-testid="stCaptionContainer"]', ".ll-logo-title",
                '[data-testid="stSidebar"] label[data-testid="stRadioOption"]', '[data-testid="stSidebar"] [data-testid="stExpander"] summary'):
        assert "var(--on-ink" in _rule(sel), sel                         # on-ink or on-ink-muted, never the dark ink
    assert "var(--ink-raised)" in _rule('[data-testid="stSidebar"] [data-testid="stExpander"]')
    pill = _rule('[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"]')
    assert "var(--aqua)" in pill and "var(--ink)" in pill                 # selected pill: aqua with ink text


# ------------------------------------------------------------------------------------------ KPI cards
def test_hero_card_is_a_gradient_from_aqua_to_the_blue_green_with_ink_text():
    hero = _rule(".ll-kpi-hero")
    assert re.search(r"linear-gradient\([^)]*var\(--aqua\)[^)]*var\(--aqua-end\)", hero) and "color: var(--ink)" in hero
    assert "aqua-soft" not in hero


def test_cards_have_16px_corners_a_thin_gradient_border_and_a_bluish_soft_shadow():
    kpi = _rule(".ll-kpi")
    assert "border-radius: 16px" in kpi and "padding-box" in kpi and "border-box" in kpi and "linear-gradient" in kpi
    assert "border-radius: 16px" in _rule(".ll-rail-card") and "border-radius: 16px" in _rule(".ll-table-wrap")
    root = _rule(":root")
    assert re.search(r"--shadow-blue:[^;]*aqua-end", root) and "var(--shadow-blue)" in kpi


# ------------------------------------------------------------------------------------------ motion
def test_there_is_no_entrance_animation_and_the_markup_has_no_marker():
    assert "data-enter" not in CSS and "ll-rise" not in CSS and "ll-fade" not in CSS
    spec = [html_ui.KpiSpec("a", "1", "u", [], tokens.TEAL, [1, 2, 3])]
    assert "data-enter" not in html_ui.kpi_row_html(spec) and "data-enter" not in html_ui.rank_table_html(pd.DataFrame())
    assert "data-enter" not in html_ui.alert_card_html(pd.DataFrame()) and "data-enter" not in v.kpi_cards_html([], {}, 0)
    assert not re.search(r"nth-child\(-n\+\d+\)", _motion())                              # no per-row animation at all


def test_ported_effects_are_in_the_motion_block_with_credit_and_only_allowed_properties():
    inside = _motion()
    assert "ll-halo" in inside and "ll-flow" in inside and "ll-ring" in inside and "ll-flash" in inside
    keyframes = {re.match(r"@keyframes\s+([\w-]+)", p).group(1): b for p, b in _blocks(inside) if p.startswith("@keyframes")}
    for name, body in keyframes.items():
        props = set(re.findall(r"([a-z-]+)\s*:", body))
        allowed = {"opacity", "transform"} | ({"background-position"} if name == "ll-flow" else set())   # the header gradient moves by its background position (the lucian-uxui #263 way)
        assert props <= allowed, (name, props)
    assert "lucian-uxui #238" in CSS and "lucian-uxui #263" in CSS                         # the credit stays with each ported block


def test_third_party_licence_file_has_the_mit_text_and_the_source():
    text = (APP / "static" / "THIRD_PARTY_LICENSES.txt").read_text(encoding="utf-8")
    assert "MIT License" in text and "Copyright (c) 2026 Seokwoooo" in text and "github.com/Seokwoooo/lucian-uxui-prompt" in text
    assert "Permission is hereby granted, free of charge" in text and "#238" in text and "#263" in text


def test_the_alert_chip_has_a_slow_finite_halo_and_the_watch_chip_has_none():
    inside = _motion()
    assert re.search(r"\.ll-chip-alert::before\s*\{[^}]*animation:\s*ll-halo\s+3\.\d+s[^}]*\b[1-5]\b", inside)       # a few slow beats, not infinite
    assert "infinite" not in re.search(r"\.ll-chip-alert::before\s*\{[^}]*\}", inside).group(0)
    assert "ll-chip-watch" not in inside


def test_header_band_flows_very_slowly():
    m = re.search(r"\.ll-topbar::before\s*\{[^}]*animation:\s*ll-flow\s+(\d+)s", _motion())
    assert m and int(m.group(1)) >= 30


# ------------------------------------------------------------------------------------------ the sparkline draws once per session
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402
from tests.fixtures import sample_db as S  # noqa: E402


def _svgs(at):
    html = "\n".join(getattr(e, "value", None) or e.proto.body for e in at.get("html"))
    row = html.split('class="ll-kpi-row"')[1].split("ll-rail")[0]
    return [base64.b64decode(u.split(",", 1)[1]).decode() for u in re.findall(r'src="(data:image/svg\+xml;base64,[^"]+)"', row)]


def test_kpi_sparklines_draw_in_on_the_first_view_only(tmp_path):
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    assert not at.exception
    first = _svgs(at)
    assert first and any("stroke-dashoffset" in s for s in first)
    {x.label: x for x in at.selectbox}["Số dòng hiển thị"].select("50").run()
    assert not at.exception
    assert not any("stroke-dashoffset" in s for s in _svgs(at))                                  # a rerun must not draw the lines again


# ------------------------------------------------------------------------------------------ holiday
def test_a_market_holiday_is_not_an_outage():
    assert config.MARKET_HOLIDAYS["2026-11-24"] == "Ngày Văn hóa Việt Nam"
    now = datetime(2026, 11, 24, 10, 0, tzinfo=config.TZ)                                         # Tuesday, inside the usual session
    assert v.market_phase(now) == "holiday" and v.market_phase(now.replace(hour=7)) == "holiday" and v.market_phase(now.replace(hour=16)) == "holiday"
    status = pd.DataFrame([{"last_received_at": pd.Timestamp("2026-11-23 15:00:02+07:00"), "age_seconds": 68_000.0, "frames_recent": 0, "window_minutes": 5,
                            "frames_total": 4_000_000, "last_event": "SILENCE_RECONNECT", "last_event_at": pd.NaT}])
    s = v.connection_status(status, now)
    assert s.level == "idle" and s.label == "Ngày nghỉ lễ, thị trường không giao dịch"
    assert "Ngày Văn hóa Việt Nam" in s.detail and "không phải sự cố" in s.detail and "Mất kết nối" not in s.label + s.detail
    assert v.market_phase(datetime(2026, 11, 25, 10, 0, tzinfo=config.TZ)) == "trading"           # the next day is a normal session


def test_the_methods_text_names_the_holiday_list():
    assert "MARKET_HOLIDAYS" in v.METHODS_MARKDOWN or "ngày nghỉ lễ" in v.METHODS_MARKDOWN.lower()


# ------------------------------------------------------------------------------------------ the words on the screen
def _strings():
    for path in sorted(APP.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) > 3:
                yield path.name, node.value


def test_no_phrase_reads_as_a_trading_signal_a_forecast_or_proof_of_manipulation():
    banned = ("áp lực mua", "áp lực bán", "tín hiệu mua", "tín hiệu bán", "nên mua", "nên bán", "khuyến nghị mua", "cơ hội", "thao túng thị trường")
    bad = [(f, s[:70]) for f, s in _strings() if any(b in s.lower() for b in banned) and "không" not in s.lower().split(next(b for b in banned if b in s.lower()))[0][-40:]]
    assert not bad, bad
    for f, s in _strings():                                                              # every sentence that names a forecast, a recommendation or manipulation also denies it
        for sentence in re.split(r"[.;]", s):
            low = sentence.lower()
            if any(k in low for k in ("dự báo", "khuyến nghị", "thao túng")) and not low.strip().startswith(("không", "công cụ phân tích")):
                assert "không" in low, (f, sentence.strip()[:90])


def test_olb_filters_are_described_as_the_side_of_the_book_not_as_pressure_or_a_signal():
    assert not any("áp lực" in x.lower() for x in v.OBI_FILTERS)
    assert any("bên mua" in x for x in v.OBI_FILTERS) and any("bên bán" in x for x in v.OBI_FILTERS)


def test_slippage_is_an_estimate_from_the_three_level_book_wherever_it_is_explained():
    assert "ước lượng" in v.SLIPPAGE_LABEL.lower() and "3 mức" in v.SLIPPAGE_LABEL
    assert "ước lượng" in v.SLIPPAGE_NOTE and "3 mức giá" in v.SLIPPAGE_NOTE and "không phải giá khớp" in v.SLIPPAGE_LABEL


def test_the_ranking_page_explains_the_table_as_it_is_computed_now(tmp_path):
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    at.run()
    text = "\n".join(c.value for c in at.caption)
    assert "snapshot cuối cùng của khung giờ" not in text and "100 triệu tăng dần" not in text      # the old description of the column
    assert "1 tỷ" in text and "trung vị" in text and "ước lượng" in text


def test_thresholds_are_provisional_until_the_official_calibration():
    thr = pd.DataFrame([{"metric": "obi3", "watch": 2.0, "alert": 4.0, "n_obs": 10, "n_sessions": 1, "provisional": True, "calibration_dates": "2026-11-18"}])
    banner = v.threshold_banner(thr)
    assert banner.provisional and "tạm thời" in banner.text and "hiệu chỉnh chính thức" in banner.text
    assert "tạm thời" in v.METHODS_MARKDOWN and "hiệu chỉnh chính thức" in v.METHODS_MARKDOWN


def test_selected_segment_and_pill_text_is_ink_not_the_primary_teal():
    """Found by the DOM check (scratchpad dom_contrast.py): the selected label of st.segmented_control and st.pills was teal #0E8F7E on a pale tint, 3.0:1."""
    rule = _rule('button[data-variant][data-selected="true"] p')
    assert "color: var(--ink)" in rule and "font-weight" in rule


def test_replay_card_numbers_stay_on_one_line():
    """Found in the screenshot of the replay: the cumulative volume 1.027.100 broke into two lines in a 190 px card."""
    rule = _rule(".ll-value")
    assert "white-space: nowrap" in rule and "clamp(" in rule
