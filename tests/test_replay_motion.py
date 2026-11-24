"""Replay table as HTML with motion: the cells that changed since the previous minute flash, a symbol that enters the table fades in, a symbol whose alert count
rose is tinted, and the cumulative-volume bar grows from its old length to the new one. SAMPLE data only; the motion itself is CSS (opacity and transform)."""
import re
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


def _table(rows):
    cols = ["symbol", "board", "spread_bps", "obi3", "volume_minute", "volume_cum", "alerts_cum", "alerts_recent", "last_bar"]
    return pd.DataFrame(rows, columns=cols)


NOW = _table([["AAA", "HOSE", 10.0, 0.25, 500, 3000, 2, 1, "09:48"], ["BBB", "HNX", float("nan"), -0.4, 0, 1500, 0, 0, "09:47"],
              ["CCC", "UPCOM", 30.5, 0.0, 200, 600, 1, 0, "09:48"]])
BEFORE = _table([["AAA", "HOSE", 10.2, 0.2, 400, 2500, 1, 0, "09:47"], ["BBB", "HNX", 12.0, -0.3, 100, 1500, 0, 0, "09:47"]])        # CCC is new; AAA grew and has one more alert


def test_headers_and_values_are_the_ones_of_the_old_replay_table():
    out = html_ui.replay_table_html(NOW, None)
    for head in ("Mã", "Sàn", "Spread (bps)", "Mất cân bằng (OBI3)", "KL phút", "KL lũy kế", "Cảnh báo lũy kế", "Cảnh báo 5 phút gần nhất", "Thanh cuối"):
        assert f">{head}<" in out, head
    assert "10.0" in out and "0.25" in out and "3.000" in out and "-0.40" in out
    assert re.search(r"BBB.*?—", out, flags=re.S)                                                    # a missing spread is a dash, not None / nan
    assert "nan" not in out.lower() and "None" not in out


def test_the_first_draw_flashes_nothing():
    out = html_ui.replay_table_html(NOW, None)
    assert "ll-chg" not in out and "ll-row-new" not in out and "ll-row-alert" not in out


def test_changes_since_the_previous_minute_are_marked():
    out = html_ui.replay_table_html(NOW, html_ui.replay_snapshot(BEFORE))
    rows = {m.group(1): m.group(0) for m in re.finditer(r'<tr class="[^"]*">\s*<td[^>]*><b>(\w+)</b>.*?</tr>', out, flags=re.S)}
    assert set(rows) == {"AAA", "BBB", "CCC"}
    assert "ll-chg-up" in rows["AAA"] and "ll-chg-alert" in rows["AAA"] and "ll-row-alert" in rows["AAA"]      # more volume, one more alert
    assert "ll-chg" not in rows["BBB"] and "ll-row-new" not in rows["BBB"]                                    # same cumulative volume and alerts: still
    assert "ll-row-new" in rows["CCC"]                                                                         # not in the previous minute: fades in


def test_the_volume_bar_grows_from_the_old_length_to_the_new_one_with_a_transform():
    out = html_ui.replay_table_html(NOW, html_ui.replay_snapshot(BEFORE))
    aaa = re.search(r'<b>AAA</b>.*?</tr>', out, flags=re.S).group(0)
    frm, to = (float(x) for x in re.search(r"--from:\s*([\d.]+);\s*--to:\s*([\d.]+)", aaa).groups())
    assert to == pytest.approx(1.0) and 0 < frm < to                                                           # AAA is the biggest now; before it was the biggest of a smaller table
    first = html_ui.replay_table_html(NOW, None)
    f0, t0 = (float(x) for x in re.search(r"--from:\s*([\d.]+);\s*--to:\s*([\d.]+)", first).groups())
    assert f0 == t0                                                                                            # first draw: no growth
    assert re.search(r"\.ll-vbar\s*\{[^}]*transform-origin:\s*left", CSS) and re.search(r"\.ll-vbar\s*\{[^}]*width:\s*100%", CSS)


def test_empty_table_says_so():
    assert "Chưa có mã nào" in html_ui.replay_table_html(_table([]), None)


# ------------------------------------------------------------------------------------------ css
def _motion() -> str:
    return "\n".join(b for p, b in _blocks(CSS) if MOTION in p)


def test_the_replay_effects_are_only_in_the_motion_block_and_only_opacity_and_transform():
    inside = _motion()
    for name in ("ll-cell-flash", "ll-row-in", "ll-vbar-grow"):
        assert re.search(rf"animation:\s*{name}", inside), name
        body = re.search(rf"@keyframes {name}\s*\{{(.*?)\}}\s*\}}", inside + "}", flags=re.S).group(1)
        assert set(re.findall(r"([a-z-]+)\s*:", body)) <= {"opacity", "transform"}, name
    outside = "\n".join(f"{p}{{{b}}}" for p, b in _blocks(CSS) if MOTION not in p)
    assert not re.search(r"ll-cell-flash|ll-row-in|ll-vbar-grow", outside)
    assert "ll-chg" in CSS and "ll-row-new" in CSS and "ll-row-alert" in CSS


def test_flash_tints_are_not_good_or_bad_colours_for_volume():
    assert re.search(r"\.ll-chg-up::before\s*\{[^}]*background:\s*color-mix\(in srgb, var\(--aqua\)", CSS)           # activity, in the brand aqua
    assert re.search(r"\.ll-chg-alert::before[^{]*\{[^}]*var\(--alert-fg\)", CSS)


# ------------------------------------------------------------------------------------------ the page
def _page(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    from tests.fixtures import sample_db as S
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    at.toggle(key="replay_on").set_value(True).run()
    assert not at.exception
    return at


def _html(at) -> str:
    text = "\n".join(getattr(e, "value", None) or e.proto.body for e in at.get("html"))
    return re.sub(r"<style>.*?</style>", "", text, flags=re.S)


def test_the_replay_table_is_html_with_the_animated_classes(tmp_path):
    at = _page(tmp_path)
    page = _html(at)
    assert "ll-replay-table" in page and "ll-vbar" in page
    assert any("đang chạy lúc" in s.value for s in at.subheader)


def test_a_jump_or_a_seek_does_not_flash_the_whole_table(tmp_path):
    at = _page(tmp_path)
    [b for b in at.button if b.key == "replay_fwd"][0].click().run()
    page = _html(at)
    assert "ll-replay-table" in page and "ll-chg" not in page and "ll-row-new" not in page                # a jump has no "previous minute" to compare with


# ------------------------------------------------------------------------------------------ the bar means "share of the symbol's full-day volume"
def test_the_bar_is_the_share_of_the_symbols_own_full_day_volume_and_the_text_says_so():
    totals = pd.Series({"AAA": 6000, "BBB": 1500, "CCC": 2400})
    out = html_ui.replay_table_html(NOW, None, totals)
    rows = {m.group(1): m.group(0) for m in re.finditer(r'<tr class="[^"]*">\s*<td[^>]*><b>(\w+)</b>.*?</tr>', out, flags=re.S)}
    to = {k: float(re.search(r"--to:\s*([\d.]+)", r).group(1)) for k, r in rows.items()}
    assert to == {"AAA": pytest.approx(0.5), "BBB": pytest.approx(1.0), "CCC": pytest.approx(0.25)}          # 3000/6000, 1500/1500, 600/2400
    assert "50%" in rows["AAA"] and "100%" in rows["BBB"] and "25%" in rows["CCC"]
    assert "ll-vbar-full" in rows["BBB"] and "ll-vbar-full" not in rows["AAA"]                              # full only when the day total is reached


def test_the_bar_grows_from_the_old_share_in_the_same_scale():
    totals = pd.Series({"AAA": 6000, "BBB": 1500, "CCC": 2400})
    out = html_ui.replay_table_html(NOW, html_ui.replay_snapshot(BEFORE), totals)
    aaa = re.search(r"<b>AAA</b>.*?</tr>", out, flags=re.S).group(0)
    frm, to = (float(x) for x in re.search(r"--from:\s*([\d.]+);\s*--to:\s*([\d.]+)", aaa).groups())
    assert frm == pytest.approx(2500 / 6000, abs=1e-3) and to == pytest.approx(0.5, abs=1e-3)


def test_without_day_totals_the_old_scale_is_kept():
    out = html_ui.replay_table_html(NOW, None)
    assert "%" not in re.sub(r"<style>.*?</style>", "", out, flags=re.S)


def test_the_page_header_names_the_bar_scale(tmp_path):
    at = _page(tmp_path)
    assert "% khối lượng cả ngày" in _html(at) or "% KL cả ngày" in _html(at)


# ------------------------------------------------------------------------------------------ the controls sit right above the replay table
def _flat(node):
    for child in getattr(node, "children", {}).values():
        yield child
        yield from _flat(child)


def test_the_pause_and_seek_controls_are_directly_above_the_replay_table(tmp_path):
    at = _page(tmp_path)
    order = [(getattr(e, "key", None), getattr(e, "type", None), getattr(e, "value", None)) for e in _flat(at.main)]
    names = [k for k, _, _ in order]
    pause, seek = names.index("replay_pause"), names.index("replay_seek")
    heading = next(i for i, (_, t, val) in enumerate(order) if t == "subheader" and "đang chạy lúc" in str(val))
    toggle = names.index("replay_on")
    assert toggle < pause < seek < heading
    best = next(i for i, (_, t, val) in enumerate(order) if t == "html" and "ll-best-grid" in str(val))
    assert best < pause                                                                                     # below the KPI/cards, not under the toggle
    assert heading - seek < 8                                                                               # nothing big between the slider and the table heading
