"""Icon and motion round (ui-icons): icon chips on the KPI cards, :material/...: icons in the menu, pills and buttons, small icons beside the WATCH/ALERT badges,
and CSS-only motion (tab content, pill colour, icon nudge). Files and strings only, plus the SAMPLE database for the page labels."""
import base64
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import html_ui
from liquidity_lens.app import view_logic as v

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"
CSS = (APP / "static" / "style.css").read_text(encoding="utf-8")
MOTION = "prefers-reduced-motion: no-preference"
ICON_NAME = re.compile(r"^:material/[a-z0-9_]+: \S")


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


def _motion() -> str:
    return "\n".join(b for p, b in _blocks(CSS) if MOTION in p)


def _outside_motion() -> str:
    return "\n".join(f"{p}{{{b}}}" for p, b in _blocks(CSS) if MOTION not in p)


def _decl(css: str, selector: str) -> str:
    """Declarations of every rule whose selector list contains `selector` exactly (rules nested in the motion block are read from the text of that block)."""
    return "\n".join(b for p, b in _blocks(css) if selector in [x.strip() for x in p.split(",")])


# ------------------------------------------------------------------------------------------ motion rules
def test_every_animation_transition_and_keyframes_is_inside_the_reduced_motion_block():
    assert re.search(r"animation|transition|@keyframes", _motion())                                   # the block is not empty
    assert not re.search(r"animation|transition|@keyframes", _outside_motion())


def test_nothing_is_fetched_from_the_network_by_the_stylesheet_or_the_icons():
    assert "@import" not in CSS
    assert not re.search(r"https?://|//cdn|googleapis|gstatic", CSS)
    for name in html_ui.ICONS:
        uri = html_ui.icon_uri(name, "#0E8F7E")
        svg = base64.b64decode(uri.split(",", 1)[1]).decode("utf-8")
        assert uri.startswith("data:image/svg+xml;base64,") and "<script" not in svg and "<style" not in svg and "xlink:href" not in svg
        assert not re.search(r"https?://(?!www\.w3\.org/2000/svg)", svg)
    src = (APP / "html_ui.py").read_text(encoding="utf-8") + (APP / "dashboard.py").read_text(encoding="utf-8")
    assert not re.search(r"cdn\.|cdnjs|unpkg|jsdelivr|fonts\.googleapis", src)


def test_new_tab_content_fades_in_and_rises_6px_in_180ms_and_only_with_opacity_and_transform():
    motion = _motion()
    rule = re.search(r'\[data-testid="stTabPanel"\]\s*\{([^}]*)\}', motion)
    assert rule and re.search(r"animation:\s*ll-tab-in\s+180ms", rule.group(1))
    frames = re.search(r"@keyframes ll-tab-in\s*\{(.*?)\}\s*\}", motion + "}", flags=re.S)
    assert frames
    text = frames.group(1)
    assert "opacity: 0" in text and "translateY(6px)" in text
    props = set(re.findall(r"([a-z-]+)\s*:", text))
    assert props <= {"opacity", "transform"}, props


def test_the_tab_animation_does_not_touch_the_sidebar_pages_or_the_filter_widgets():
    motion = _motion()
    assert re.findall(r"animation(?:-name)?:\s*ll-tab-in", motion) == ["animation: ll-tab-in"]          # one rule only: the tab panel
    for sel in ("stSidebar", "stMain", "stAppViewContainer", "stMainBlockContainer", "stSelectbox", "stButtonGroup", "stVerticalBlock", "stRadio"):
        assert not re.search(rf'\[data-testid="{sel}"\][^{{}}]*\{{[^}}]*animation', motion), sel


def test_the_selected_pill_changes_colour_smoothly_in_150ms_and_the_icon_nudges_up_on_hover():
    motion = _motion()
    m = re.search(r'button\[data-variant\]\s*\{([^}]*)\}', motion)
    assert m and re.search(r"transition:[^;]*background-color\s+150ms", m.group(1))
    hover = re.findall(r"([^{}]*:hover[^{}]*span\[role=\"img\"\][^{}]*|[^{}]*:hover[^{}]*\.ll-k-icon[^{}]*)\{([^}]*)\}", motion)
    assert hover and all(re.search(r"translateY\(-[12]px\)", body) for _, body in hover)
    assert re.search(r"span\[role=\"img\"\][^{}]*\{[^}]*transition:[^;]*transform", motion)


def test_icons_only_move_with_transform_and_opacity():
    for p, b in _blocks(_motion()):
        if "@keyframes" in p and "tab" in p:
            assert set(re.findall(r"([a-z-]+)\s*:", b)) <= {"opacity", "transform"}


# ------------------------------------------------------------------------------------------ KPI icon chips
def _specs():
    ranking = pd.DataFrame({"board": ["HOSE", "HNX"], "volume_total": [1e6, 5e5], "spread_bps_median": [10.0, 20.0]})
    timeline = pd.DataFrame({"volume": [1.0, 2.0, 3.0], "n_alerts": [0, 1, 0], "spread_median": [9.0, 10.0, 11.0]})
    return html_ui.ranking_kpi_specs(ranking, timeline, 1, 1, 0, 2e9, 2)


def test_each_of_the_four_kpi_cards_has_a_round_icon_chip_with_its_own_icon():
    specs = _specs()
    assert len(specs) == 4 and all(s.icon in html_ui.ICONS for s in specs) and len({s.icon for s in specs}) == 4
    page = html_ui.kpi_row_html(specs)
    assert page.count('class="ll-k-icon"') == 4
    assert len(re.findall(r'<span class="ll-k-icon"><img [^>]*src="data:image/svg\+xml;base64,[A-Za-z0-9+/=]+"[^>]*aria-hidden="true"', page)) == 4


def test_the_icon_chip_sits_in_the_top_left_corner_of_the_card_above_the_label_and_is_round():
    css = _decl(CSS, ".ll-k-icon")
    assert "border-radius: 50%" in css and "align-self: flex-start" in css and "position: absolute" not in css       # in the flow: the label keeps the full width of the card
    page = html_ui.kpi_row_html(_specs())
    assert all(card.index("ll-k-icon") < card.index("ll-k-label") for card in page.split('<div class="ll-kpi')[1:] if "ll-k-label" in card)


def test_the_badge_rules_beat_the_generic_chip_rule():
    """`.ll-chip {display: inline-block}` comes later in the file than a plain `.ll-chip-alert` rule would, so the icon badge needs the compound selector."""
    assert re.search(r"\.ll-chip\.ll-chip-alert,\s*\.ll-chip\.ll-chip-watch\s*\{[^}]*display:\s*inline-flex", CSS)


def test_menu_icons_are_a_little_larger_than_the_text():
    assert re.search(r'label\[data-testid="stRadioOption"\] span\[role="img"\][^{]*\{[^}]*font-size:\s*1\.[2-5]\d*em', CSS)


def test_icon_colours_come_from_the_tokens():
    from liquidity_lens.app import tokens
    svg = base64.b64decode(html_ui.icon_uri("bell", tokens.TEAL_TEXT).split(",", 1)[1]).decode("utf-8")
    assert tokens.TEAL_TEXT in svg


# ------------------------------------------------------------------------------------------ menu, pills, buttons
def test_every_page_has_a_material_icon_in_the_menu_label_and_the_value_is_unchanged():
    from liquidity_lens.app import dashboard
    labels = [v.nav_label(p) for p in dashboard.PAGES]
    assert all(ICON_NAME.match(x) for x in labels) and len(set(x.split(":")[1] for x in labels)) == len(labels)
    assert [x.split(": ", 1)[1] for x in labels] == list(dashboard.PAGES)


def test_board_and_quick_filter_pills_have_icons():
    assert all(ICON_NAME.match(v.board_pill_label(b)) for b in v.BOARD_FILTERS)
    assert [v.board_pill_label(b).split(": ", 1)[1] for b in v.BOARD_FILTERS] == list(v.BOARD_FILTERS)
    assert set(v.PRESET_ICONS) == set(v.PRESET_LABELS)
    assert all(ICON_NAME.match(v.preset_pill_label(k)) for k in v.PRESET_LABELS)
    assert all(v.preset_pill_label(k).endswith(v.PRESET_LABELS[k]) for k in v.PRESET_LABELS)


def test_the_page_uses_the_icon_labels_without_changing_the_values(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    from tests.fixtures import sample_db as S
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    assert not at.exception
    nav = at.sidebar.radio[0]
    assert all(ICON_NAME.match(o) for o in nav.options)
    nav.set_value("Cảnh báo").run()                                                                         # the VALUE is still the plain page name
    assert not at.exception and at.sidebar.radio[0].value == "Cảnh báo"
    at.sidebar.radio[0].set_value("Xếp hạng thanh khoản").run()
    assert not at.exception
    assert [o for o in at.segmented_control[0].options] == list(v.BOARD_FILTERS)                              # AppTest lists the values, the browser shows the icon labels
    src = (APP / "dashboard.py").read_text(encoding="utf-8")
    assert src.count("format_func=v.board_pill_label") == 2 and "format_func=v.preset_pill_label" in src and "format_func=v.nav_label" in src


def test_buttons_carry_a_material_icon():
    src = (APP / "dashboard.py").read_text(encoding="utf-8")
    assert re.search(r'st\.button\("Làm mới dữ liệu"[^)]*icon=":material/refresh:"', src)
    assert re.search(r'st\.button\("Xem tất cả cảnh báo →"[^)]*icon=":material/[a-z_]+:"', src)


# ------------------------------------------------------------------------------------------ badges
def test_watch_and_alert_badges_in_the_alert_card_have_a_small_icon():
    ep = pd.DataFrame({"symbol": ["AAA", "BBB"], "board": ["HOSE", "HNX"], "metric": ["obi3", "spread_bps"], "peak_z": [3.0, 2.2],
                       "peak_severity": ["ALERT", "WATCH"], "start": pd.to_datetime(["2026-11-18 10:00"] * 2), "end": pd.to_datetime(["2026-11-18 10:05"] * 2),
                       "n_alerts": [2, 1]})
    out = html_ui.alert_card_html(ep)
    for sev in ("alert", "watch"):
        assert re.search(rf'<span class="ll-chip ll-chip-{sev}"><img class="ll-chip-ic" src="data:image/svg\+xml;base64,[A-Za-z0-9+/=]+" alt="" aria-hidden="true">', out), sev
    assert re.search(r"\.ll-chip-ic\s*\{[^}]*width", CSS)


# ------------------------------------------------------------------------------------------ no live dot for history
def test_a_historical_day_never_shows_a_live_dot_or_the_word_live():
    day = date(2026, 11, 18)
    now = datetime(2026, 11, 24, 10, 0, tzinfo=config.TZ)
    last = pd.Timestamp(now - pd.Timedelta(days=6))
    status = pd.DataFrame([{"last_received_at": last, "age_seconds": 6 * 86400.0, "frames_recent": 0, "window_minutes": 5,
                            "frames_total": 4_000_000, "last_event": "SILENCE_RECONNECT", "last_event_at": pd.NaT}])
    cs = v.connection_status(status, now, day=day)
    assert "lịch sử" in cs.label.lower()
    out = html_ui.topbar_html(day, cs.level, cs.label, last)
    assert "ll-pulse" not in out and "live" not in out.lower()
    for f in list(APP.glob("*.py")) + [APP / "static" / "style.css"]:
        assert "LIVE" not in f.read_text(encoding="utf-8"), f.name
    assert not re.search(r"\.ll-pulse[^{]*\{[^}]*animation", _outside_motion())
