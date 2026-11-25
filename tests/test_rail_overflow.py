"""The right rail is narrow on a small window: its text must wrap inside the cards instead of running out of them (seen 26/11/2026: the traded value by board,
the long threshold label chip and the WATCH / ALERT chip). Stylesheet checks; the measurement in a real browser is in the notes of the commit."""
import re
from pathlib import Path

CSS = re.sub(r"/\*.*?\*/", "", (Path(__file__).resolve().parents[1] / "src" / "liquidity_lens" / "app" / "static" / "style.css").read_text(encoding="utf-8"), flags=re.S)


def rule(selector: str) -> str:
    return "\n".join(m.group(2) for m in re.finditer(r"(?m)^([^{}@\n][^{}]*)\{([^}]*)\}", CSS) if selector in [x.strip() for x in m.group(1).split(",")])


def test_board_value_rows_wrap_when_the_card_is_narrow():
    assert "flex-wrap: wrap" in rule(".ll-bv-top")
    assert "white-space: nowrap" in rule(".ll-bv-top span")                   # a figure itself stays on one line; the two figures wrap as a pair


def test_a_long_chip_in_the_rail_header_wraps_inside_the_card():
    r = rule(".ll-rail-head .ll-chip")
    assert "white-space: nowrap" not in r and "max-width: 100%" in r and "white-space: normal" in r


def test_the_alert_row_wraps_its_badge_instead_of_overflowing():
    assert "flex-wrap: wrap" in rule(".ll-alert-top")
    assert "min-width: 0" in rule(".ll-rail-card") and "overflow-wrap: anywhere" in rule(".ll-rail-card")


def test_the_alert_badges_never_wrap_inside_themselves():
    assert "flex: none" in rule(".ll-chip.ll-chip-alert") or "white-space: nowrap" in rule(".ll-chip.ll-chip-alert")


def test_the_alert_chart_columns_can_shrink_and_its_labels_stay_inside_the_card():
    assert "repeat(12, minmax(0, 1fr))" in rule(".ll-chart") and re.search(r"padding:\s*24px\s+10px\s+0", rule(".ll-chart"))
    assert "min-width: 0" in rule(".ll-col")
    tick = rule(".ll-tick")
    assert "justify-content: center" in tick and "margin-left: -6px" not in tick                    # a label is centred under its column, not pushed to the right


def test_the_board_name_and_the_legend_wrap_too():
    assert "flex: 1 1 auto" in rule(".ll-alert-board")
    assert "flex-wrap: wrap" in rule(".ll-legend")


def test_on_a_narrow_window_the_columns_of_the_ranking_page_stack_so_the_rail_keeps_a_readable_width():
    m = re.search(r"@media \(max-width: 1200px\)\s*\{(.*?)\}\s*\}", CSS + "}", flags=re.S)
    assert m, "no narrow-window media query"
    body = m.group(1)
    assert 'stHorizontalBlock"]:has(.st-key-rail)' in body and "flex-wrap: wrap" in body
    assert re.search(r"stColumn[^{]*\{[^}]*flex:\s*1 1 100%\s*!important", body) and "min-width: 100%" in body
