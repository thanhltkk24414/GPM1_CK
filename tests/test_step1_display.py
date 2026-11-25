"""Step 1 of 24/11/2026 (display layer only): status label of the VIEWED day, Markdown escaping, the top chart, the symbol chart, log ticks, the validation page,
the full table in billions, the calibration plan in the methods text and in docs/design.md. Written before the code (all FAIL first).
Uses SAMPLE data (tests/fixtures/sample_db.py, invented symbols) and invented tables; nothing here is market data."""
import ast
import re
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.analytics import validation_report as vr
from liquidity_lens.app import charts, html_ui
from liquidity_lens.app import view_logic as v

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"
TZ = config.TZ


def _status(now, age_s, event="SILENCE_RECONNECT"):
    last = pd.Timestamp(now - pd.Timedelta(seconds=age_s))
    return pd.DataFrame([{"last_received_at": last, "age_seconds": float(age_s), "frames_recent": 0, "window_minutes": 5,
                          "frames_total": 4_000_000, "last_event": event, "last_event_at": pd.NaT}])


# ------------------------------------------------------------------------------------------ 1. the status label follows the viewed day
def test_viewing_a_collected_day_on_a_holiday_is_historical_not_a_holiday():
    now = datetime(2026, 11, 24, 10, 0, tzinfo=TZ)                                       # today is the holiday, inside the usual session
    s = v.connection_status(_status(now, 68_000), now, day=datetime(2026, 11, 23).date())
    assert s.level == "idle" and s.label == "Dữ liệu lịch sử · phiên 23/11/2026"
    assert "nghỉ lễ" not in (s.label + s.detail).lower() and "Mất kết nối" not in s.label + s.detail


def test_viewing_the_holiday_itself_says_holiday():
    now = datetime(2026, 11, 24, 10, 0, tzinfo=TZ)
    s = v.connection_status(_status(now, 68_000), now, day=datetime(2026, 11, 24).date())
    assert s.label == "Ngày nghỉ lễ, thị trường không giao dịch" and "Ngày Văn hóa Việt Nam" in s.detail


def test_viewing_an_old_day_on_a_normal_day_is_historical_whatever_the_hour():
    for hour in (7, 10, 12, 16):
        now = datetime(2026, 11, 25, hour, 0, tzinfo=TZ)
        s = v.connection_status(_status(now, 5), now, day=datetime(2026, 11, 23).date())
        assert s.label == "Dữ liệu lịch sử · phiên 23/11/2026", hour


def test_viewing_today_keeps_the_live_states():
    now = datetime(2026, 11, 25, 10, 0, tzinfo=TZ)
    assert v.connection_status(_status(now, 12), now, day=now.date()).label == "Đang nhận dữ liệu"
    assert v.connection_status(_status(now, 300), now, day=now.date()).label == "Mất kết nối / collector dừng"


def test_the_topbar_of_a_historical_day_shows_the_label_once():
    html = html_ui.topbar_html(datetime(2026, 11, 23).date(), "idle", "Dữ liệu lịch sử · phiên 23/11/2026", pd.Timestamp("2026-11-23 15:00:02"))
    assert html.count("23/11/2026") == 1 and "Dữ liệu lịch sử" in html and "Phiên 23/11/2026" not in html


def test_the_dashboard_passes_the_viewed_day_to_the_status():
    src = (APP / "dashboard.py").read_text(encoding="utf-8")
    assert re.search(r"connection_status\(.*day=day", src)


# ------------------------------------------------------------------------------------------ 2. Markdown escaping
def test_md_escape_neutralises_heading_emphasis_and_links():
    assert v.md_escape("# là thứ tự") == r"\# là thứ tự"
    assert v.md_escape("SILENCE_RECONNECT và *x*") == r"SILENCE\_RECONNECT và \*x\*"
    assert v.md_escape("[a](b) `c` ~d~ $e$") == r"\[a\](b) \`c\` \~d\~ \$e\$"
    assert v.md_escape("D:\\GPM1_CK\\data") == "D:\\\\GPM1\\_CK\\\\data"
    assert v.md_escape("dòng 1\n# dòng 2\n- dòng 3") == "dòng 1\n\\# dòng 2\n\\- dòng 3"
    assert v.md_escape("") == "" and v.md_escape(None) == ""


def test_no_caption_of_the_ranking_page_starts_a_heading(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    from tests.fixtures import sample_db as S
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    assert not at.exception
    heading = re.compile(r"(^|\n)\s{0,3}#{1,6}(\s|$)")
    assert at.caption and not [c.value[:60] for c in at.caption if heading.search(c.value)]


def _risky_names(node: ast.AST, skip_call: str = "md_escape"):
    """Names of a call argument outside any md_escape(...) call."""
    if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == skip_call:
        return
    if isinstance(node, ast.IfExp):                                     # the condition is not printed, only the two branches
        yield from _risky_names(node.body, skip_call)
        yield from _risky_names(node.orelse, skip_call)
        return
    if isinstance(node, ast.FormattedValue) and node.format_spec is not None:
        return                                                          # a number or a date with a format: no Markdown characters in it
    if isinstance(node, ast.Name):
        yield node.id
    for child in ast.iter_child_nodes(node):
        yield from _risky_names(child, skip_call)


def test_every_markdown_call_with_text_from_the_database_or_a_file_escapes_it():
    tree = ast.parse((APP / "dashboard.py").read_text(encoding="utf-8"))
    markdown_calls = {"caption", "markdown", "info", "warning", "error", "write", "success"}
    dynamic = {"exc", "meta", "status_caption", "snap"}                 # text that comes from an exception, a file or the database
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in markdown_calls and node.args:
            names = set(_risky_names(node.args[0]))
            if names & dynamic:
                bad.append((node.lineno, sorted(names & dynamic)))
    assert not bad, bad


# ------------------------------------------------------------------------------------------ 3. top chart
def _table(n=24):
    boards = ["HOSE"] * n
    boards[3], boards[7], boards[12] = "UPCOM", "HNX", "UPCOM"                           # boards are mixed: one trace per board must not reorder the axis
    return v.with_display_rank(pd.DataFrame({
        "symbol": [f"S{i:02d}" for i in range(n)], "board": boards, "slip_buy_1b_median": [5.0 + i for i in range(n)], "depth_ok_1b_pct": [100.0] * n}))


def test_top_chart_has_one_label_per_bar_in_the_order_of_the_table():
    t = _table()
    fig = charts.top_figure(t, v.SORT_OPTIONS[0], 20)
    top = t["symbol"].head(20).tolist()
    ax = fig.layout.yaxis
    assert list(ax.categoryarray) == top[::-1] and ax.categoryorder == "array"           # first row of the table at the top
    assert ax.tickmode == "array" and list(ax.tickvals) == top[::-1] and ax.automargin                       # every label, none skipped
    assert sum(len(tr.y) for tr in fig.data) == 20
    assert fig.layout.height >= 22 * 20 + 80                                                # a row is tall enough for its label


def test_top_chart_bars_stay_on_their_own_symbol():
    t = _table()
    fig = charts.top_figure(t, v.SORT_OPTIONS[0], 20)
    value = dict(zip(t["symbol"], t["slip_buy_1b_median"]))
    board = dict(zip(t["symbol"], t["board"]))
    for tr in fig.data:
        for s, x in zip(tr.y, tr.x):
            assert value[s] == x and board[s] == tr.name


# ------------------------------------------------------------------------------------------ 4. symbol chart: subtitle, legend, modebar
def _series():
    minute = pd.date_range("2026-11-23 09:00", periods=6, freq="min", tz="Asia/Ho_Chi_Minh")
    return pd.DataFrame({"minute": minute, "spread_bps": [10.0, 11, 12, 11, 10, 9], "obi3": [0.1, 0.2, -0.1, 0.0, 0.3, 0.2], "volume": [100, 0, 300, 200, 0, 50]})


def test_legend_sits_above_the_subplot_titles_on_the_left_and_the_right_corner_is_free():
    from liquidity_lens.app import dashboard
    alerts = pd.DataFrame({"minute": [_series()["minute"].iloc[2]], "metric": ["spread_bps"], "severity": ["ALERT"]})
    fig = dashboard._series_figure(_series(), "ABC", alerts)
    lg = fig.layout.legend
    assert fig.layout.showlegend and lg.orientation == "h" and lg.x == 0 and lg.xanchor == "left"                  # not under the modebar (top right)
    title_tops = [a.y for a in fig.layout.annotations]
    assert lg.yanchor == "bottom" and lg.y >= max(title_tops) + 0.04                                              # above the subplot titles, which are annotations above the plot
    assert fig.layout.margin.t >= 110 and fig.layout.title.yref == "container"                                      # room for the title and the legend line


def test_the_chart_titles_do_not_use_the_right_edge():
    from liquidity_lens.app import dashboard
    fig = dashboard._series_figure(_series(), "ABC")
    assert fig.layout.title.x == 0 and fig.layout.title.xanchor == "left"


# ------------------------------------------------------------------------------------------ 5. log axes of the bubble chart
def test_log_ticks_are_powers_of_ten_only():
    vals, text = charts.log_ticks([0.03, 12, 800])
    assert vals == [0.01, 0.1, 1, 10, 100, 1000] and text == ["0,01", "0,1", "1", "10", "100", "1000"]
    vals, text = charts.log_ticks([2, 9])
    assert vals == [1, 10] and text == ["1", "10"]
    assert charts.log_ticks([]) == ([], [])


def test_bubble_chart_shows_only_the_power_of_ten_labels_on_both_axes():
    df = pd.DataFrame({"spread_bps_median": [3.0, 40.0, 700.0], "depth_total": [0.4, 12.0, 300.0], "volume_total": [1e5, 2e6, 3e7], "board": ["HOSE", "HNX", "UPCOM"], "symbol": ["A", "B", "C"]})
    fig = charts.bubble_figure(df)
    for ax, lo, hi in ((fig.layout.xaxis, 3.0, 700.0), (fig.layout.yaxis, 0.4, 300.0)):
        assert ax.type == "log" and ax.tickmode == "array"
        vals = list(ax.tickvals)
        assert vals[0] <= lo and vals[-1] >= hi and all(abs(pd.Series(vals).map(lambda x: __import__("math").log10(x) % 1)).lt(1e-9))
        assert not ax.minor.showgrid and list(ax.ticktext)[vals.index(1)] == "1"


# ------------------------------------------------------------------------------------------ 6. validation page
def test_display_turns_every_missing_value_into_a_dash():
    df = pd.DataFrame({"Ghi chú": ["", None, "x"], "Số": [1.0, float("nan"), 3.456], "Nguyên": [1, 2, 3], "Hoàn toàn trống": [None, None, None]})
    out = vr._display(df)
    flat = out.astype(str).to_numpy().ravel().tolist()
    assert "None" not in flat and "nan" not in flat and "NaN" not in flat
    assert out["Ghi chú"].tolist() == ["—", "—", "x"] and out["Số"].tolist() == ["1", "—", "3.46"] and out["Nguyên"].tolist() == [1, 2, 3]
    assert out["Hoàn toàn trống"].tolist() == ["—", "—", "—"]


def test_zscore_table_has_vietnamese_names_and_a_legend():
    wide = pd.DataFrame({"scope": ["all", "obi3"], "measure": ["ALERT", "alert_p99"], "Ngày": ["2026-11-23"] * 2, "0": [1.0, 4.27], "a": [2.0, 4.0], "b": [3.0, 9.0], "c": [4.0, 3.9]})
    out = vr.zscore_vietnamese(wide)
    cols = " | ".join(map(str, out.columns))
    assert not {"scope", "measure", "0", "a", "b", "c"} & set(out.columns)
    assert all(k in cols for k in ("Phạm vi", "Chỉ tiêu", "Ngày", "(0)", "(a)", "(b)", "(c)"))
    assert out["Phạm vi"].tolist() == ["Tất cả", "OBI3"] and out["Chỉ tiêu"].tolist() == ["Số cảnh báo mức ALERT", "Ngưỡng ALERT (p99 của |z|)"]
    assert [x[:3] for x in vr.ZSCORE_LEGEND] == ["(0)", "(a)", "(b)", "(c)"]
    assert "sàn spread p10" in vr.ZSCORE_LEGEND[3] and "bước giá" in vr.ZSCORE_LEGEND[3]                             # (c) of the table is the p10 floor: the official one is the tick floor


def test_load_report_translates_the_zscore_table(tmp_path):
    (tmp_path / "zscore_methods_summary.csv").write_text("scope,measure,Ngày,0,a,b,c\nall,ALERT,2026-11-18,1311.0,200.0,593.0,216.0\n", encoding="utf-8-sig")
    frames, _ = vr.load_report(tmp_path)
    assert "Phạm vi" in frames["zscore"].columns and frames["zscore"]["Phạm vi"].iloc[0] == "Tất cả"


# ------------------------------------------------------------------------------------------ 7. full table: 3-level depth in billions with 2 decimals
def test_full_table_depth_is_in_billions_with_two_decimals():
    t = pd.DataFrame({"symbol": ["A", "B", "C"], "depth_vnd3_median": [2_345_678_901.0, 1_000_000_000.0, float("nan")]})
    out = v.with_depth_billion(t)
    assert out["depth_vnd3_ty"].iloc[0] == pytest.approx(2.345678901) and out["depth_vnd3_ty"].iloc[1] == 1.0 and pd.isna(out["depth_vnd3_ty"].iloc[2])
    assert v.DEPTH_BILLION_FORMAT == "%.2f" and "depth_vnd3_median" in out                                         # the source column is kept
    src = (APP / "dashboard.py").read_text(encoding="utf-8")
    assert '"depth_vnd3_ty"' in src and "v.DEPTH_BILLION_FORMAT" in src and "Độ sâu 3 mức (tỷ đồng)" in src and "Độ sâu 3 mức (đồng)" not in src


# ------------------------------------------------------------------------------------------ 8. calibration plan in the text and in design.md
def test_methods_text_has_the_new_calibration_plan():
    text = v.methods_markdown()
    assert "18, 19, 23 và 25/11" in text and "24/11 là ngày nghỉ lễ" in text and "chưa đánh giá ngoài mẫu; đánh giá từ 26/11" in text.lower()
    assert "sau phiên 24/11" not in text and "đánh giá ngoài mẫu từ 25/11" not in text


def test_design_md_has_the_new_plan_and_the_current_numbers():
    d = (ROOT / "docs" / "design.md").read_text(encoding="utf-8")
    assert "18, 19, 23, 24/11" not in d and "18, 19, 23, 24 November" not in d and "tối 24/11" not in d
    assert "18, 19, 23 và 25/11" in d and "ngoài mẫu từ 26/11" in d
    sec = d.split("### 2.3")[1].split("\n## 3.")[0]
    assert "4.760" in sec and "2.547" in sec                                                                        # with the official thresholds (25/11/2026)
    assert "4.848" in sec and "2.558" in sec and "variant c với sàn spread p10" in sec and "4.952" in sec         # current numbers, the old ones kept as a history line
    assert "phương pháp chính thức" in sec.lower() and "sàn bước giá" in sec


def test_config_comment_has_the_new_plan():
    src = (ROOT / "src" / "liquidity_lens" / "config.py").read_text(encoding="utf-8")
    assert "18, 19, 23 and 25/11" in src and "days after 24/11" not in src and "OFFICIAL calibration" in src


# ------------------------------------------------------------------------------------------ tables keep a visible horizontal scrollbar
def test_table_height_leaves_room_for_the_horizontal_scrollbar():
    assert v.TABLE_ROW_PX == 37 and v.table_height(4) == 37 * 5 + v.SCROLLBAR_PX                  # header + rows + the bar, so a small table gets no vertical bar
    assert v.table_height(0) == 37 + v.SCROLLBAR_PX and v.table_height(10_000) == v.TABLE_MAX_PX


def test_every_dataframe_of_the_dashboard_goes_through_the_height_helper():
    src = (APP / "dashboard.py").read_text(encoding="utf-8")
    assert src.count("st.dataframe(") == 1 and "def _table(" in src                                # one place calls st.dataframe, with the height
    assert "v.table_height" in src


def test_tables_have_a_classic_always_visible_scrollbar_in_the_stylesheet():
    css = (APP / "static" / "style.css").read_text(encoding="utf-8")
    for sel in ('[data-testid="stDataFrame"] .dvn-scroller::-webkit-scrollbar', ".ll-table-wrap::-webkit-scrollbar"):
        assert sel in css, sel
    assert "::-webkit-scrollbar-thumb" in css and "::-webkit-scrollbar-track" in css


def test_ranking_table_scrolls_inside_its_card_with_a_sticky_header():
    css = re.sub(r"/[*].*?[*]/", "", (APP / "static" / "style.css").read_text(encoding="utf-8"), flags=re.S)
    wrap = re.search(r"(?m)^[.]ll-table-wrap [{]([^}]*)[}]", css).group(1)
    assert "max-height: 70vh" in wrap and "overflow: auto" in wrap                                  # the horizontal bar is at the bottom of what is on screen
    th = re.search(r"(?m)^[.]ll-table th [{]([^}]*)[}]", css).group(1)
    assert "position: sticky" in th and "top: 0" in th and "background: var(--card)" in th


def test_the_table_card_grows_with_its_grid_so_the_scrollbar_is_not_clipped():
    css = re.sub(r"/[*].*?[*]/", "", (APP / "static" / "style.css").read_text(encoding="utf-8"), flags=re.S)
    assert re.search(r'(?m)^\[data-testid="stDataFrame"\] [{][^}]*height: auto !important', css)


# ------------------------------------------------------------------------------------------ the last column is never under the scrollbar
def test_every_table_ends_with_a_blank_spacer_column_so_the_last_value_is_not_hidden_by_the_scrollbar(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    from tests.fixtures import sample_db as S
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    at.sidebar.radio[0].set_value("Cảnh báo").run()
    assert not at.exception and len(at.dataframe) >= 2
    for el in at.dataframe:
        cols = list(el.value.columns)
        assert cols[-1] == v.SPACER_COLUMN and (el.value[v.SPACER_COLUMN] == "").all() and cols.count(v.SPACER_COLUMN) == 1


def test_spacer_helper_adds_the_column_to_the_data_the_order_and_the_config():
    df = pd.DataFrame({"a": [1, 2], "b": [3, 4]})
    out, order, cfg = v.with_right_spacer(df, column_order=["a", "b"], column_config={"a": "x"})
    assert list(out.columns) == ["a", "b", v.SPACER_COLUMN] and order == ["a", "b", v.SPACER_COLUMN] and cfg["a"] == "x"
    assert v.SPACER_COLUMN in cfg and v.SPACER_WIDTH_PX >= 20
    assert list(df.columns) == ["a", "b"]                                                       # the caller's frame is not changed


def test_text_columns_get_a_width_that_shows_their_longest_value():
    df = pd.DataFrame({"Ghi chú": ["—", "mất dữ liệu 13:00–14:18"], "Số": [1, 2], "Có": [True, False], "Ngày": ["2026-11-18", "2026-11-19"]})
    _, _, cfg = v.with_right_spacer(df, column_config={"Ngày": {"label": "Ngày"}})
    w = cfg["Ghi chú"]["width"]
    assert isinstance(w, int) and w >= len("mất dữ liệu 13:00–14:18") * 8                          # about 8 px a character at the page font size
    assert "Số" not in cfg and "Có" not in cfg                                                  # numbers and ticks keep the stretching width
    assert cfg["Ngày"] == {"label": "Ngày"}                                                     # what the caller configured is left alone
    huge = pd.DataFrame({"t": ["x" * 2000]})
    assert v.with_right_spacer(huge)[2]["t"]["width"] <= v.TEXT_COLUMN_MAX_PX
