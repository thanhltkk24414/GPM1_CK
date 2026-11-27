"""Liquidity Lens dashboard (Streamlit). Run: streamlit run src/liquidity_lens/app/dashboard.py

Read-only: it opens the SQLite file through app/queries.py (mode=ro) and never authenticates or touches the network.
The collector is a separate process; scripts/materialize.py writes the minute bars and alerts this page shows.
Set the database with the LL_DB_PATH environment variable or the sidebar field.

Look: app/static/style.css (local, no CDN) and .streamlit/config.toml; charts share app/charts.py. Deep link: ?ma=FPT opens the symbol
dialog. st.dataframe draws on a canvas, so single cells do not flash; flash exists only on KPI cards (session replay) and alert counts.
"""
from __future__ import annotations

from datetime import date, datetime

import time
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from liquidity_lens import config
from liquidity_lens.analytics import validation_report as vr
from liquidity_lens.app import charts, html_ui
from liquidity_lens.app import data_access as da
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v

PAGES = ("Xếp hạng thanh khoản", "Chi tiết mã", "Cảnh báo", "Kiểm chứng dữ liệu", "Phương pháp & giới hạn")
ALL_SYMBOLS = "(tất cả)"
TOP_N = 20
REPLAY_TICK_SECONDS = 0.9      # the timer fires every second; a run sooner than this after the last tick came from a click, not from the timer
REPLAY_STEPS = {"1 phút / giây": 1, "3 phút / giây": 3, "10 phút / giây": 10}


# ------------------------------------------------------------------------------------------ data access
def _call(path: str, name: str, args: tuple = (), kwargs: tuple = ()):
    """A read-only query of app/queries.py through the process-level cache (app/data_access.py): the stamp of the database file and of its WAL is part of the key."""
    return da.call(path, name, args, kwargs)


def _ranking_all(path: str, day: date, window: tuple[str, str] | None = None) -> pd.DataFrame:
    """Ranking of all boards for a day and window (cached); one board is a pandas filter of it (view_logic.filter_board)."""
    return _call(path, "liquidity_ranking", (day,), (("board", None), ("window", window)))


def _alerts(path: str, day: date, board: str | None, symbol: str | None = None) -> pd.DataFrame:
    """Alerts of the day for a board and symbol, filtered in pandas from the cached all-board result."""
    out = v.filter_board(_call(path, "alerts_list", (), (("day", day),)), board)
    return out if symbol is None else out[out["symbol"] == symbol].reset_index(drop=True)


def _episodes(path: str, day: date, board: str | None, symbol: str | None = None) -> pd.DataFrame:
    out = v.filter_board(_call(path, "alert_episodes", (), (("day", day),)), board)
    return out if symbol is None else out[out["symbol"] == symbol].reset_index(drop=True)


def _status(path: str) -> pd.DataFrame:
    conn = q.connect_ro(path)
    try:
        return q.data_status(conn, now=datetime.now(config.TZ), newest_stored=lambda: _call(path, "newest_stored_at"))
    finally:
        conn.close()


def _table(df: pd.DataFrame, **kwargs):
    """The one place that draws a table: st.dataframe with a height that leaves room for the horizontal scrollbar (see view_logic.table_height) unless one is given."""
    kwargs.setdefault("height", v.table_height(len(df)))
    df, order, cfg = v.with_right_spacer(df, kwargs.pop("column_order", None), kwargs.pop("column_config", None))
    if order is not None:
        kwargs["column_order"] = order
    return st.dataframe(df, column_config=cfg, **kwargs)


def _times(df: pd.DataFrame, cols: tuple[str, ...], fmt: str = "%H:%M") -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        out[c] = out[c].dt.strftime(fmt)
    return out


def _topbar(status_row: pd.DataFrame, sample: dict | None, day: date | None, replay: bool = False) -> str:
    """Top bar (session and connection status, last update) and the sample banner. Returns the status caption for the methods expander."""
    cs = v.connection_status(status_row, datetime.now(config.TZ), sample=bool(sample), day=day)
    last = status_row.iloc[0]["last_received_at"]
    st.html(html_ui.topbar_html(day, cs.level, cs.label, None if pd.isna(last) else last, replay=replay))
    st.html(html_ui.app_header_html(v.PRODUCT_GOAL, v.PRODUCT_AUDIENCE))
    banner = v.sample_banner(sample)
    if banner:
        st.warning(banner)
    return cs.caption


def _goto_methods() -> None:
    st.session_state["page"] = PAGES[4]


def _footer() -> None:
    """One short line on every page; the full text is on the methods page."""
    c1, c2 = st.columns([1, 4], vertical_alignment="center")
    c1.button("Phương pháp & giới hạn →", on_click=_goto_methods, key=f"goto_methods_{st.session_state.get('page')}")
    c2.caption("Công thức, giới hạn dữ liệu và cách đọc cảnh báo nằm ở trang này. Chỉ báo mô tả, không dự báo giá, không khuyến nghị mua hoặc bán.")


def page_validation() -> None:
    """Evidence tables of the data (coverage, quality, reconciliation, spread_ticks, z-score variants, tests). They are READ from docs/validation/, written by
    scripts/run_validation.py: opening the page does no heavy work."""
    st.html(html_ui.page_title_html("Kiểm chứng dữ liệu", "Bằng chứng kiểm thử của dữ liệu thu được: độ phủ, chất lượng, đối chiếu khối lượng, tính nguyên của spread_ticks, so sánh z-score, kiểm thử."))
    frames, meta = vr.load_report(vr.REPORT_DIR)
    if not frames:
        st.info("Chưa có báo cáo kiểm chứng. Chạy `python scripts/run_validation.py` (sau 15:00, ngoài giờ thu; mất vài phút) để tạo các bảng trong docs/validation/.")
        return
    st.caption(f"Báo cáo {v.md_escape(vr.source_text(meta))}; các ngày: {v.md_escape(', '.join(meta.get('days', [])))}. "
               "Đọc từ docs/validation/, tạo bằng scripts/run_validation.py; trang này không tính lại.")

    def show(key: str, frame: pd.DataFrame | None = None) -> None:
        df = frames.get(key) if frame is None else frame
        if df is None or df.empty:
            st.caption("(không có dữ liệu)")
        else:
            _table(df, hide_index=True, width="stretch")

    st.subheader("1. Độ phủ theo phút theo phiên và sàn")
    st.caption("Độ phủ = số thanh phút có snapshot dùng được / số phút khớp liên tục của sàn (HOSE 225, HNX 240, UPCOM 270 phút), chỉ tính mã có ít nhất một thanh. "
               "Độ phủ thấp ở phần lớn mã không phải mất dữ liệu: thanh phút chỉ có khi sổ lệnh đổi trong phút (không điền tiếp), nên mã ít giao dịch có ít thanh. "
               "Dữ liệu bị mất được ghi ở cột Ghi chú và ở bảng khoảng đứt kết nối.")
    show("coverage_board")
    st.markdown("**Khoảng đứt kết nối**")
    show("gaps")
    symbols = frames.get("coverage_symbol")
    if symbols is not None and not symbols.empty:
        c1, c2 = st.columns(2)
        day = c1.selectbox("Ngày (độ phủ theo mã)", sorted(symbols["Ngày"].unique(), reverse=True), key="validation_day")
        under = c2.number_input("Chỉ hiện mã có độ phủ dưới (%)", min_value=1.0, max_value=100.0, value=50.0, step=5.0, key="validation_cov")
        low = symbols[(symbols["Ngày"] == day) & (symbols["Độ phủ (%)"] < under)].sort_values("Độ phủ (%)")
        st.caption(f"{len(low)} mã có độ phủ dưới {under:g}% ngày {day}.")
        show("coverage_symbol", low.head(300))
    st.subheader("2. Chất lượng dữ liệu")
    st.caption("Số snapshot theo cờ chất lượng của book_snapshot (thiếu một phía, sổ chéo, sai thứ tự giá...), snapshot dư trùng hệt mọi mức giá, bản ghi trade trùng hệt hoặc có giá hoặc KL <= 0. "
               "Nhiều snapshot cùng mã và cùng thời điểm là bình thường (timestamp của sàn theo giây, nội dung sổ khác nhau); chỉ snapshot trùng hệt mọi mức giá là bản ghi dư, và không đổi con số nào vì thanh phút lấy snapshot cuối của phút. "
               "Snapshot có CROSSED, BID_ORDER, ASK_ORDER, OUT_OF_BAND hoặc BAD_QTY bị loại khỏi thanh phút.")
    show("quality")
    st.subheader("3. Đối chiếu khối lượng với securitiesSummary")
    reconciled, mismatches = vr.load_reconcile(vr.REPORT_DIR)
    st.caption("Giới hạn: chỉ 15 mã mỗi ngày (5 mã có giá trị khớp cao nhất mỗi sàn) được đối chiếu. "
               + v.volume_sentence(reconciled.assign(note=reconciled["note"].map(v.md_escape)), mismatches, vr.load_volume_gaps(vr.REPORT_DIR)))
    show("reconcile_days")
    show("reconcile_symbol")
    if frames.get("volgaps_board") is not None:
        st.markdown("**Khoảng hụt total_vol (khối lượng lũy kế do sàn gửi) theo ngày và sàn**")
        st.caption("total_vol là khối lượng khớp lũy kế trong ngày của mã, sàn gửi kèm mỗi tick. Khoảng hụt = total_vol của tick sau trừ total_vol của tick trước trừ qty của tick sau: khối lượng sàn đã đếm "
                   "mà collector không nhận được tick nào. Không điền, không nội suy. 0 là không có khoảng hụt. Giá trị là ước tính (khối lượng hụt nhân giá của tick lộ ra). "
                   "Được tính bằng scripts/total_vol_gaps.py, chỉ đọc.")
        show("volgaps_board")
    if frames.get("volgaps_reconcile") is not None:
        st.markdown("**15 mã đối chiếu: chênh websocket - REST so với khoảng hụt total_vol (phần dư 0 nghĩa là khoảng hụt giải thích hết chênh lệch)**")
        show("volgaps_reconcile")
    st.subheader("4. Tính nguyên của spread_ticks")
    st.caption("spread_ticks đếm trên lưới bước giá phải là số nguyên; tỷ lệ không nguyên được tính lại từ bid1 và ask1 gốc của book_snapshot, không suy ngược từ spread.")
    show("ticks")
    show("ticks_raw")
    st.subheader("5. So sánh 3 phương án z-score")
    st.caption("Số cảnh báo, số đợt, số ALERT, số mã, ngưỡng, |z| lớn nhất và số thanh phút có |z| > 50 theo chỉ số, của 3 phương án (a, b, c) và trạng thái cũ (0):")
    st.markdown("\n".join(f"- {line}" for line in vr.ZSCORE_LEGEND))
    days_note = v.zscore_days_note(frames.get("zscore"))
    if days_note:
        st.caption(days_note)
    show("zscore")
    st.subheader("6. Kiểm thử")
    st.caption(f"Số test thu thập được: {v.md_escape(meta.get('tests_collected', 0))}; kết quả lần chạy gần nhất: {v.md_escape(meta.get('tests_result') or '(chưa chạy trong lần xuất này)')}.")
    show("tests")
    st.markdown("**Hàm tính toán công khai và test nhắc tới chúng**")
    show("functions")


def page_methods(path: str, status_caption: str | None = None) -> None:
    st.html(html_ui.page_title_html("Phương pháp & giới hạn", "Cách tính các chỉ số, cách đọc cảnh báo và những giới hạn đã biết của dữ liệu."))
    st.markdown(f"**Mục tiêu.** {v.PRODUCT_GOAL}")
    st.markdown(f"**Đối tượng.** {v.PRODUCT_AUDIENCE}")
    if status_caption:
        st.caption(v.md_escape(status_caption) + " Múi giờ Asia/Ho_Chi_Minh.")
    volume = v.volume_sentence(_call(path, "volume_reconcile"), _call(path, "volume_mismatches"), vr.load_volume_gaps())
    st.markdown(v.methods_markdown(volume, v.late_alert_sentence(_call(path, "alert_rates_halfhour")),
                                   v.out_of_sample_sentence(*vr.load_out_of_sample())))
    st.caption(v.DISCLAIMER)


# ------------------------------------------------------------------------------------------ symbol detail (page 2 and the dialog)
def _series_figure(series: pd.DataFrame, symbol: str, alerts: pd.DataFrame | None = None) -> go.Figure:
    series = v.fill_gaps(series)                  # minutes without a bar break the lines instead of being bridged
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.07,
                        subplot_titles=("Chênh lệch giá mua-bán (spread, bps)", "Mất cân bằng sổ lệnh (OBI3, từ -1 đến 1)", "Khối lượng khớp trong phút"))
    fig.add_trace(go.Scatter(x=series["minute"], y=series["spread_bps"], mode="lines+markers", name="Chênh lệch giá mua-bán",
                             line={"color": charts.COLORWAY[0], "width": 2.2}, marker={"size": 5, "color": charts.COLORWAY[0]}), row=1, col=1)
    fig.add_trace(go.Scatter(x=series["minute"], y=series["obi3"], mode="lines+markers", name="Mất cân bằng sổ lệnh (OBI3)",
                             line={"color": charts.COLORWAY[1], "width": 2.2}, marker={"size": 5, "color": charts.COLORWAY[1]}), row=2, col=1)
    fig.add_hline(y=0, line_dash="dot", line_color=charts.MUTED, row=2, col=1)
    fig.add_trace(go.Bar(x=series["minute"], y=series["volume"], name="Khối lượng khớp", width=48000,
                         marker={"color": charts.FILLS[0], "line": {"color": charts.EDGES[0], "width": 1}}), row=3, col=1)
    fig.update_yaxes(range=[-1, 1], row=2, col=1)
    fig.update_xaxes(rangebreaks=[{"bounds": [11.5, 13], "pattern": "hour"}])          # no empty space for the lunch break
    marked = _add_alert_markers(fig, series, alerts)
    fig.update_layout(showlegend=marked)
    charts.style_fig(fig, f"{symbol}: diễn biến theo phút", height=600)
    # three lines above the plot, none on top of another: the title (top left), then the legend (left), then the subplot titles that sit on the plot; the modebar
    # (top right, appears on hover) has nothing under it
    fig.update_layout(margin={**charts.MARGIN, "t": 120}, title={"yref": "container", "y": 1, "yanchor": "top", "pad": {"t": 10}},
                      legend={"orientation": "h", "x": 0, "xanchor": "left", "y": 1.09, "yanchor": "bottom"})
    return fig


def _add_alert_markers(fig: go.Figure, series: pd.DataFrame, alerts: pd.DataFrame | None) -> bool:
    """Mark the WATCH (diamond, pale yellow) and ALERT (dot, alert colour) minutes of the symbol on the chart of the metric that raised them: spread in
    the first row, OBI3 in the second, volume in the third. The mark sits on the value of the series at that minute. Returns whether any mark was added."""
    if alerts is None or alerts.empty:
        return False
    added = False
    levels = (("WATCH", "Theo dõi", charts.WATCH_MARKER), ("ALERT", "Cảnh báo mạnh", charts.ALERT_MARKER))
    for row, metric in enumerate(("spread_bps", "obi3", "volume"), start=1):
        for severity, name, marker in levels:
            hit = alerts.loc[(alerts["metric"] == metric) & (alerts["severity"] == severity), ["minute"]]
            at = series.merge(hit, on="minute")[["minute", metric]].dropna()
            if at.empty:
                continue
            fig.add_trace(go.Scatter(x=at["minute"], y=at[metric], mode="markers", name=name, marker=marker, legendgroup=severity,
                                     showlegend=not any(t.legendgroup == severity for t in fig.data)), row=row, col=1)
            added = True
    return added


def _book_figure(book: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Bar(y=book["bid_price"].astype("float"), x=book["bid_qty"].astype("float"), orientation="h", name="Bid",
                         marker_color=charts.BID_COLOR))
    fig.add_trace(go.Bar(y=book["ask_price"].astype("float"), x=book["ask_qty"].astype("float"), orientation="h", name="Ask",
                         marker={"color": charts.ASK_COLOR, "pattern": {"shape": "/", "fgcolor": charts.ASK_COLOR, "bgcolor": charts.tokens.CARD, "size": 6}}))   # bars cannot be dashed: hatched
    fig.update_yaxes(type="category", title="Giá (VND)")
    fig.update_xaxes(title="Khối lượng")
    fig.update_layout(barmode="group", hovermode="closest")
    return charts.style_fig(fig, "Sổ lệnh 3 mức giá", height=320)


def _symbol_detail(path: str, day: date, symbol: str, key: str) -> None:
    series = _call(path, "symbol_series", (symbol, day))
    if series.empty:
        st.info(f"{symbol} không có thanh phút ngày {day:%d/%m/%Y} (không có snapshot trong phiên khớp liên tục, "
                "hoặc mã chưa có trong bảng symbol_board).")
        return
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Số phút có dữ liệu", f"{len(series):,}".replace(",", "."))
    c2.metric("Spread trung vị (bps)", f"{series['spread_bps'].median():.1f}" if series["spread_bps"].notna().any() else "n/a")
    c3.metric("Mất cân bằng sổ lệnh (TB)", f"{series['obi3'].mean():+.2f}" if series["obi3"].notna().any() else "n/a")
    c4.metric("Tổng khối lượng", f"{int(series['volume'].fillna(0).sum()):,}".replace(",", "."))
    st.plotly_chart(_series_figure(series, symbol, _alerts(path, day, None, symbol)), width="stretch", key=f"series_{key}")
    st.caption("OBI3 và z-score là chỉ báo mô tả, không dự báo giá. Khoảng trống trên biểu đồ là phút không có snapshot "
               "mới (sổ không đổi) hoặc ngoài phiên khớp liên tục. Hình thoi vàng là phút \"Theo dõi\", chấm đỏ là phút \"Cảnh báo mạnh\", đặt trên biểu đồ của chỉ số đã phát cảnh báo.")

    st.subheader("Sổ lệnh 3 mức giá tại một thời điểm")
    first, last = series["minute"].iloc[0], series["minute"].iloc[-1]
    chosen = st.time_input("Thời điểm (giờ Việt Nam)", value=last.time().replace(second=0), key=f"book_time_{key}_{symbol}_{day}")
    at = datetime.combine(day, chosen.replace(second=59), tzinfo=config.TZ)
    book = _call(path, "book_at", (symbol, at))
    if book.empty:
        st.info("Chưa có snapshot sổ lệnh của mã này đến thời điểm đã chọn.")
        return
    snap = book.iloc[0]
    st.write(f"Snapshot lúc **{snap['snapshot_ts']:%H:%M:%S}**, cờ phiên hiệu lực của sàn: **{v.md_escape(snap['session_flag'] or 'không xác định')}**"
             + (f", cờ chất lượng: {v.md_escape(snap['quality_flags'])}" if snap["quality_flags"] else ""))
    left, right = st.columns([3, 2])
    with left:
        st.plotly_chart(_book_figure(book), width="stretch", key=f"book_{key}")
    with right:
        _table(book[["level", "bid_price", "bid_qty", "ask_price", "ask_qty"]].rename(columns={
            "level": "Mức", "bid_price": "Giá bid", "bid_qty": "KL bid", "ask_price": "Giá ask", "ask_qty": "KL ask"}),
            width="stretch", hide_index=True)
    st.caption(f"Snapshot cuối cùng được lưu trước thời điểm chọn (khung trùng không được lưu). Chuỗi có dữ liệu từ "
               f"{first:%H:%M} đến {last:%H:%M}.")

    st.subheader("Slippage khi mua hoặc bán một lượng tiền cố định")
    slip = _call(path, "slippage_at", (symbol, at))
    if not slip.empty:
        table = pd.DataFrame({
            "Lượng tiền": [v.money_label(int(x)) for x in slip["q"]],
            "Phía": ["Mua" if x == "buy" else "Bán" for x in slip["side"]],
            "Giá khớp ước tính (VWAP, đồng)": [v.dash_if_missing(x, 1) for x in slip["vwap"]],
            "Slippage (bps)": [v.dash_if_missing(x, 1) for x in slip["slippage_bps"]],
            "Ghi chú": slip["reason"],
        })
        _table(table, hide_index=True, width="stretch")           # text cells: a missing number shows "—" with its reason, never None
    st.caption(v.SLIPPAGE_LABEL + " Slippage mua = (VWAP - mid) / mid x 10.000; bán = (mid - VWAP) / mid x 10.000; để trống khi ba mức không đủ độ sâu.")


def _clear_ma() -> None:
    """Dialog dismissed: drop ?ma= so a reload does not open it again."""
    st.query_params.pop("ma", None)


@st.dialog("Chi tiết mã", width="large", on_dismiss=_clear_ma)
def symbol_dialog(path: str, day: date, symbol: str) -> None:
    st.subheader(symbol)
    _symbol_detail(path, day, symbol, key="dialog")


# ------------------------------------------------------------------------------------------ charts of the ranking page
@st.fragment(run_every="1s")
def _charts_timer() -> None:
    """The first call (inside the page run) only arms the timer; the tick one second later runs the whole page again, now with the charts (the cache is warm,
    so the second run is short)."""
    if st.session_state.get("charts_timer_armed"):
        st.rerun()
    st.session_state["charts_timer_armed"] = True


def _draw_charts(ordered: pd.DataFrame, shown: pd.DataFrame, sort_label: str) -> None:
    st.plotly_chart(charts.top_figure(ordered, sort_label, TOP_N), width="stretch")        # the first 20 rows of the same table: same filters, same order

    scatter = shown.assign(depth_total=shown["depth_vnd3_median"] / 1e9)
    scatter = scatter[(scatter["depth_total"] > 0) & scatter["spread_bps_median"].notna()]
    if not scatter.empty:
        st.plotly_chart(charts.bubble_figure(scatter), width="stretch")


# ------------------------------------------------------------------------------------------ page 1
def _replay_controls(timeline: pd.DataFrame) -> tuple[bool, int]:
    """Toggle and speed of the session replay. Returns (replay on, step in minutes per second)."""
    n = len(timeline)

    def _restart() -> None:
        if st.session_state.get("replay_on") and v.replay_finished(st.session_state.get("replay_idx", 0), n):
            st.session_state["replay_idx"] = 0
        st.session_state.pop("replay_prev", None)
        st.session_state.pop("replay_prev_rows", None)

    c1, c2 = st.columns([2, 3])
    with c1:
        st.toggle("Phát lại phiên", key="replay_on", on_change=_restart,
                  help="Chạy lại các phút đã ghi của ngày đã chọn. Không phải dữ liệu trực tiếp.", disabled=n == 0)
    with c2:
        step = REPLAY_STEPS[st.selectbox("Tốc độ", list(REPLAY_STEPS), key="replay_speed", label_visibility="collapsed")]
    return bool(st.session_state.get("replay_on")) and n > 0, step


def _replay_table(slot, bars: pd.DataFrame, alerts: pd.DataFrame, minute: pd.Timestamp, day_totals: pd.Series | None = None) -> None:
    """Fill `slot` with the symbols as they stand at the replayed minute (updated every second while the replay runs). An HTML table, so that what changed since
    the previous minute can move (html_ui.replay_table_html); a jump or a seek clears the memory of the previous minute, so it does not flash everything."""
    table = v.replay_table(bars, alerts, minute)
    with slot.container():
        st.subheader(f"Các mã đang chạy lúc {minute:%H:%M}")
        st.html(html_ui.replay_table_html(table, st.session_state.get("replay_prev_rows"), day_totals))
        st.caption("Mỗi dòng là một mã tại phút đang phát lại: thanh gần nhất đến phút đó (cột Thanh cuối), khối lượng cộng dồn từ đầu phiên và số cảnh báo "
                   "thống kê đã xảy ra. Ô nhấp nháy là số vừa đổi so với phút trước; mã mới vào bảng hiện dần; thanh là phần trăm khối lượng cả ngày của chính mã đó (đầy khi hết ngày). "
                   "Chỉ là phát lại dữ liệu đã lưu, không phải dữ liệu trực tiếp.")
    st.session_state["replay_prev_rows"] = html_ui.replay_snapshot(table)


def _goto_alerts() -> None:
    st.session_state["page"] = PAGES[2]


def _slice_window(timeline: pd.DataFrame, window: tuple[str, str] | None) -> pd.DataFrame:
    if window is None or timeline.empty:
        return timeline
    hhmm = timeline["minute"].dt.strftime("%H:%M")
    return timeline[(hhmm >= window[0]) & (hhmm <= window[1])].reset_index(drop=True)


def page_ranking(path: str, day: date) -> None:
    """Ranking page: left the title, KPI row, filter card, ranking table and charts; right the alert card, traded value by board and a note."""
    trades = _call(path, "trade_summary", (day,))                   # one scan of trade_tick: last price and traded value per symbol
    tlabel = v.threshold_label_from(_call(path, "alert_thresholds"))   # the label of the thresholds from the number of calibration sessions (app/labels.py)
    main_col, rail = st.columns([2.7, 1], gap="medium")
    # The entrance effects play on the first view of the session only. The page runs twice at the start (the charts follow a second later), both with the same markup so
    # that the effect is not cut; "v2_entered" is set once the charts are drawn (second run), so a later filter change never replays it.
    enter = not st.session_state.get("v2_entered")
    with rail, st.container(key="rail"):
        chart_slot = st.empty()
        feed_slot = st.empty()
        st.button("Xem tất cả cảnh báo →", on_click=_goto_alerts, key="goto_alerts", icon=":material/notifications:")
        st.html(html_ui.board_value_card_html(trades))
        st.html(html_ui.note_card_html("Công cụ phân tích học thuật, không phải khuyến nghị đầu tư. OBI và z-score là chỉ báo mô tả, không dự báo giá; "
                                       "cảnh báo chỉ là bất thường thống kê so với chính mã đó."))
    with main_col:
        st.html(html_ui.hero_html(day, "Chỉ báo mô tả từ sổ lệnh 3 mức giá và khớp lệnh thu từ SSI FastConnect, xếp theo slippage mua 1 tỷ (ước lượng). "
                                       "Không dự báo giá, không khuyến nghị.", enter=enter))
        with st.container(key="filters"):
            st.markdown("**Bộ lọc thanh khoản đa tầng**")
            board_label = st.segmented_control("Sàn", v.BOARD_FILTERS, default="Tất cả", key="board_filter", format_func=v.board_pill_label)
            preset = st.pills("Bộ lọc nhanh", list(v.PRESET_LABELS), format_func=v.preset_pill_label, default="all", key="preset_filter") or "all"
            f1, f2, f3 = st.columns(3)
            obi_label = f1.selectbox("Hướng OBI3", v.OBI_FILTERS, key="obi_filter")
            slip_label = f2.selectbox(f"Slippage mua {v.money_label(config.SLIPPAGE_NOTIONALS_VND[0])}", v.SLIPPAGE_FILTERS, key="slip_filter", help=v.SLIPPAGE_LABEL)
            window_label = f3.selectbox("Khung giờ", tuple(v.WINDOWS), key="window_filter")
            g1, g2, g3 = st.columns(3)
            sort_label = g1.selectbox("Sắp xếp bảng", v.SORT_OPTIONS, key="sort_table")
            rows_label = g2.selectbox("Số dòng hiển thị", v.ROW_OPTIONS, key="row_count")
            min_ty = g3.number_input("GTGD tối thiểu (tỷ đồng)", min_value=0.0, value=float(v.DEFAULT_MIN_TRADE_VALUE_TY), step=0.5, key="min_gtgd",
                                     help="Chỉ giữ các mã có giá trị khớp cả ngày (gồm ATO/ATC) từ mức này trở lên, để thanh khoản mỏng không chi phối bảng.")
        ctl_slot = st.container()
        best_slot = st.empty()
        kpi_slot = st.empty()
        control_slot = st.container()                # pause / back / forward / slider: right above the replay table
        table_slot = st.empty()                      # the table of the symbols as they stand at the replayed minute
        board = v.board_arg(board_label)
        window = v.window_bounds(window_label)
        ranking = v.filter_board(_ranking_all(path, day, window), board, rerank=True)
        if ranking.empty:
            st.info(f"Không có thanh phút cho {day:%d/%m/%Y}, sàn: {board or 'Tất cả'}, khung giờ: {window_label}. "
                    "Kiểm tra ngày, sàn, khung giờ hoặc chạy scripts/materialize.py.")
            feed_slot.html(html_ui.alert_card_html(_episodes(path, day, board), threshold_label=tlabel))
            return
        alerts = _alerts(path, day, board)
        timeline = _call(path, "market_timeline", (day,), (("board", board),))
        episodes = _episodes(path, day, board)
        chart_slot.html(html_ui.alert_chart_card_html(episodes, enter=enter, threshold_label=tlabel))
        with ctl_slot:
            on, step = _replay_controls(timeline)
        n = len(timeline)
        bars = v.filter_board(_call(path, "day_bars", (day,)), board) if on else None
        shown_timeline = _slice_window(timeline, window)
        scoped = trades if board is None else trades[trades["board"] == board]
        draw_once = not st.session_state.get("kpi_drawn")          # the sparklines draw themselves on the first view of the session only
        st.session_state["kpi_drawn"] = True
        kpis = html_ui.ranking_kpi_specs(ranking, shown_timeline, len(alerts), int(alerts["symbol"].nunique()) if not alerts.empty else 0,
                                         int((alerts["severity"] == "ALERT").sum()) if not alerts.empty else 0,
                                         float(scoped["trade_value"].sum()) if not scoped.empty else None, len(scoped), threshold_label=tlabel)

        minutes = [f"{m:%H:%M}" for m in timeline["minute"]]
        day_totals = bars.groupby("symbol")["volume"].sum() if bars is not None and not bars.empty else None      # full-day volume per symbol (the bar of the replay table)

        def _sync_seek() -> None:                                    # the slider moved: go to that minute
            label = st.session_state.get("replay_seek")
            if label in minutes:
                st.session_state["replay_idx"] = minutes.index(label)
                st.session_state.pop("replay_prev", None)
                st.session_state.pop("replay_prev_rows", None)

        def _jump(delta: int) -> None:
            st.session_state["replay_idx"] = v.replay_seek(st.session_state.get("replay_idx", 0), delta, n)
            st.session_state.pop("replay_prev", None)
            st.session_state.pop("replay_prev_rows", None)

        def _play_pause() -> None:
            if st.session_state.get("replay_paused") and v.replay_finished(st.session_state.get("replay_idx", 0), n):
                st.session_state["replay_idx"] = 0                    # play at the end starts again from the first minute
                st.session_state.pop("replay_prev", None)
                st.session_state.pop("replay_prev_rows", None)
            st.session_state["replay_paused"] = not st.session_state.get("replay_paused", False)
            if v.replay_finished(st.session_state.get("replay_idx", 0), n) and not st.session_state["replay_paused"]:
                st.session_state["replay_idx"] = 0

        @st.fragment(run_every="1s" if on else None)
        def kpi_panel() -> None:
            if not on:
                kpi_slot.html(html_ui.kpi_row_html(kpis, animate=draw_once))
                feed_slot.html(html_ui.alert_card_html(episodes, threshold_label=tlabel))
                table_slot.empty()
                return
            idx = st.session_state.get("replay_idx", 0)
            paused = bool(st.session_state.get("replay_paused", False))
            now = time.monotonic()
            if now - st.session_state.get("replay_last_tick", 0.0) >= REPLAY_TICK_SECONDS:      # a click on a control also runs this body: it must not count as a tick
                idx = v.replay_tick(idx, step, n, paused, bool(st.session_state.get("replay_started")))
                st.session_state["replay_last_tick"] = now
            st.session_state["replay_started"] = True
            st.session_state["replay_idx"] = idx
            st.session_state["replay_seek"] = minutes[min(idx, n - 1)]          # the slider shows the position the timer moved to
            b1, b2, b3, b4 = st.columns([1, 1, 1, 9], vertical_alignment="center")
            b1.button("", key="replay_pause", on_click=_play_pause, icon=":material/play_arrow:" if paused else ":material/pause:",
                      help="Tiếp tục phát lại" if paused else "Tạm dừng phát lại")
            b2.button("", key="replay_back", on_click=_jump, args=(-v.REPLAY_JUMP_MINUTES,), icon=":material/fast_rewind:", help=f"Lùi {v.REPLAY_JUMP_MINUTES} phút")
            b3.button("", key="replay_fwd", on_click=_jump, args=(v.REPLAY_JUMP_MINUTES,), icon=":material/fast_forward:", help=f"Tiến {v.REPLAY_JUMP_MINUTES} phút")
            with b4:
                st.select_slider("Phút đang xem", options=minutes, key="replay_seek", on_change=_sync_seek, label_visibility="collapsed")
            # every run draws the slots again: Streamlit removes what a fragment run did not write in the containers outside the fragment (measured: skipping the draw while paused emptied them)
            cards = v.replay_cards(timeline, idx, threshold_label=tlabel)
            tick = st.session_state.get("replay_tick", 0) + 1
            st.session_state["replay_tick"] = tick
            kpi_slot.markdown(v.kpi_cards_html(cards, st.session_state.get("replay_prev", {}), tick), unsafe_allow_html=True)
            st.session_state["replay_prev"] = {c.key: c.value for c in cards}
            minute = timeline["minute"].iloc[min(idx, n - 1)]
            _replay_table(table_slot, bars, alerts, minute, day_totals)
            feed_slot.html(html_ui.alert_card_html(episodes, minute, threshold_label=tlabel))
            if v.replay_finished(idx, n):
                st.caption("Đã phát lại hết ngày. Bấm nút phát để xem lại từ đầu, hoặc kéo thanh để chọn phút.")
            elif paused:
                st.caption(f"Đang tạm dừng ở {minutes[min(idx, n - 1)]}. Bấm nút phát để chạy tiếp.")

        with control_slot:
            kpi_panel()
        if not on:
            st.session_state["replay_started"] = False

        trends = _call(path, "liquidity_trends", (day,))                  # all symbols; the merge keeps the ranking's symbols
        stats = _call(path, "symbol_window_stats", (day,), (("window", window),))
        table = (ranking.merge(trends, on="symbol", how="left")
                 .merge(stats[["symbol", "obi3_median"]], on="symbol", how="left").merge(trades[["symbol", "last_price", "trade_value"]], on="symbol", how="left"))
        vol_alert_symbols = set(alerts.loc[alerts["metric"] == "volume", "symbol"]) if not alerts.empty else set()
        shown = v.apply_slippage_filter(v.apply_obi_filter(v.apply_preset(table, preset, vol_alert_symbols), obi_label), slip_label).reset_index(drop=True)
        shown = v.filter_min_trade_value(shown, min_ty)
        if shown.empty:
            st.info("Không có mã nào khớp bộ lọc nhanh hoặc bộ lọc đã chọn. Chọn 'Tất cả', hạ GTGD tối thiểu hoặc đổi sàn, khung giờ.")
            return

        n_rows, capped = v.row_limit(rows_label, len(shown))
        ordered = v.with_display_rank(v.sort_table(shown, sort_label))
        listed = ordered.head(n_rows)
        best_slot.html(html_ui.best_cards_html(ordered, enter=enter))
        st.html(f'<div class="ll-rail-head" style="margin:6px 4px 8px"><h3>Xếp hạng thanh khoản</h3></div>' + html_ui.rank_table_html(listed))
        st.caption(v.rows_caption(len(listed), len(shown), capped))
        st.caption(v.slippage_note())
        st.caption("Cột \\# là thứ tự trong bảng theo cách sắp xếp đang chọn (mặc định: trung vị slippage mua 1 tỷ tăng dần; mã có dưới "
                   f"{config.SLIPPAGE_MIN_DEPTH_SHARE_PCT:.0f}% số phút đủ độ sâu xếp cuối), sau các bộ lọc kể cả GTGD tối thiểu. Giá cuối và GTGD lấy từ trade_tick "
                   "(giá cuối là lần khớp cuối cùng trong ngày, gồm khớp định kỳ ATO/ATC; GTGD là tổng giá x khối lượng của mọi lần khớp, gồm ATO/ATC). "
                   f"Cột slippage mua: {v.SLIPPAGE_LABEL} Mỗi phút lấy từ snapshot dùng cho phút đó, rồi lấy trung vị theo mã trong khung giờ đang chọn.")

        if st.session_state.get("charts_deferred_once"):
            st.session_state["v2_entered"] = True
            _draw_charts(ordered, shown, sort_label)
        else:                                    # first view of the session: the table and the cards are on the screen first, the charts follow a second later
            st.session_state["charts_deferred_once"] = True
            st.caption("Đang vẽ biểu đồ…")
            _charts_timer()

        with st.expander("Bảng đầy đủ: chọn một dòng để mở chi tiết mã"):
            depth_max = v.scale_max(pd.concat([shown["depth_bid3_median"], shown["depth_ask3_median"]]))
            full = v.with_depth_billion(shown)
            event = _table(
                full, hide_index=True, width="stretch", key="rank_table", on_select="rerun", selection_mode="single-row",
                column_order=["rank", "symbol", "board", "spread_bps_median", "spread_ticks_median", "spread_trend", "depth_vnd3_ty", "depth_bid3_median", "depth_ask3_median",
                              "slip_buy_1b_median", "slip_buy_100m_median", "depth_ok_1b_pct", "volume_total", "volume_trend", "n_bars"],
                column_config={
                    "rank": st.column_config.NumberColumn("Hạng", format="%d", width="small"),
                    "symbol": st.column_config.TextColumn("Mã", width="small"),
                    "board": st.column_config.TextColumn("Sàn", width="small"),
                    "spread_bps_median": st.column_config.ProgressColumn(
                        "Spread trung vị (bps)", format="%.1f", min_value=0, max_value=v.scale_max(shown["spread_bps_median"], q=0.5),
                        help="Thanh dài = spread rộng hơn (kém thanh khoản hơn). Thang cắt ở trung vị của các mã đang hiển thị."),
                    "spread_ticks_median": st.column_config.NumberColumn("Spread (số bước giá)", format="%.1f"),
                    "spread_trend": st.column_config.LineChartColumn("Xu hướng spread (30 phút)"),
                    "depth_vnd3_ty": st.column_config.NumberColumn("Độ sâu 3 mức (tỷ đồng)", format=v.DEPTH_BILLION_FORMAT, help="Trung vị của độ sâu 3 mức mua và bán, tính bằng tỷ đồng."),
                    "depth_bid3_median": st.column_config.ProgressColumn("Độ sâu bid 3 mức (cp)", format="%d", min_value=0, max_value=depth_max),
                    "depth_ask3_median": st.column_config.ProgressColumn("Độ sâu ask 3 mức (cp)", format="%d", min_value=0, max_value=depth_max),
                    "slip_buy_1b_median": st.column_config.NumberColumn("Slippage mua 1 tỷ (trung vị, bps)", format="%.1f", help=v.SLIPPAGE_LABEL),
                    "slip_buy_100m_median": st.column_config.NumberColumn("Slippage mua 100tr (trung vị, bps)", format="%.1f", help=v.SLIPPAGE_LABEL),
                    "depth_ok_1b_pct": st.column_config.NumberColumn("% phút đủ độ sâu 1 tỷ", format="%.1f"),
                    "volume_total": st.column_config.NumberColumn("KL khớp (cp)", format="%d"),
                    "volume_trend": st.column_config.BarChartColumn("KL theo khung 30 phút"),
                    "n_bars": st.column_config.NumberColumn("Số bar", format="%d", width="small"),
                })
            rows = event.selection.rows if event is not None else []
            picked = str(shown.iloc[rows[0]]["symbol"]) if rows and rows[0] < len(shown) else None
            if picked != st.session_state.get("_last_picked"):
                st.session_state["_last_picked"] = picked
                if picked:
                    st.query_params["ma"] = picked
                    symbol_dialog(path, day, picked)


# ------------------------------------------------------------------------------------------ page 2
def page_symbol(path: str, day: date, symbols: list[str]) -> None:
    st.header("Chi tiết mã")
    if not symbols:
        st.info("Không có mã nào có dữ liệu cho ngày/sàn đã chọn.")
        return
    symbol = st.selectbox("Chọn mã (gõ để tìm)", symbols, key="symbol_Chi tiết mã")      # a selectbox filters its list as you type
    _symbol_detail(path, day, symbol, key="page")


# ------------------------------------------------------------------------------------------ page 3
def page_alerts(path: str, day: date, board: str | None, symbol: str | None) -> None:
    st.header("Cảnh báo")
    thresholds = _call(path, "alert_thresholds")
    banner = v.threshold_banner(thresholds)
    (st.warning if banner.provisional else st.info)(banner.text)
    if not thresholds.empty:
        shown_thresholds = thresholds[["metric", "watch", "alert", "n_obs"]].rename(columns={
            "metric": "Chỉ số", "watch": "Ngưỡng Theo dõi (p95 của |z|)", "alert": "Ngưỡng Cảnh báo mạnh (p99 của |z|)", "n_obs": "Số quan sát"})
        shown_thresholds["Chỉ số"] = shown_thresholds["Chỉ số"].map(lambda m: v.METRIC_LABELS.get(m, m))
        _table(shown_thresholds, width="stretch", hide_index=True)

    alerts = _alerts(path, day, board, symbol)
    episodes = _episodes(path, day, board, symbol)
    if alerts.empty:
        st.info(f"Không có cảnh báo cho {day:%d/%m/%Y}, sàn: {board or 'Tất cả'}, mã: {symbol or 'tất cả'}.")
        return
    cards = v.alert_kpis(v.alert_summary(alerts, episodes), threshold_label=v.threshold_label_from(thresholds))
    st.markdown(v.kpi_cards_html(cards, st.session_state.get("alert_prev", {}), tick=len(st.session_state.get("alert_prev", {}))),
                unsafe_allow_html=True)
    st.session_state["alert_prev"] = {c.key: c.value for c in cards}

    metric = st.selectbox("Chỉ số", ("Tất cả",) + tuple(v.METRIC_NOTES), key="alert_metric",
                          format_func=lambda m: m if m == "Tất cả" else v.METRIC_LABELS.get(m, m))
    if metric != "Tất cả":
        st.caption(v.METRIC_NOTES[metric])
        episodes = episodes[episodes["metric"] == metric]
        alerts = alerts[alerts["metric"] == metric]
    else:
        st.caption(v.METRIC_NOTES["volume"])
    if episodes.empty:
        st.info("Không có cảnh báo cho chỉ số đã chọn.")
        return

    hist = _times(episodes, ("start",), "%Y-%m-%d %H:%M")
    hist["start"] = pd.to_datetime(hist["start"])
    hist["metric"] = hist["metric"].map(lambda m: v.METRIC_LABELS.get(m, m))
    nbins = max(1, int((hist["start"].max() - hist["start"].min()).total_seconds() // 1800) + 1)
    fig = px.histogram(hist, x="start", color="metric", nbins=nbins, color_discrete_sequence=charts.COLORWAY,
                       labels={"start": "Thời điểm bắt đầu đợt", "metric": "Chỉ số", "count": "Số đợt"})
    charts.soft_bars(fig)
    fig.update_layout(bargap=0.05)
    fig.update_yaxes(title_text="Số đợt")
    st.plotly_chart(charts.style_fig(fig, "Số đợt cảnh báo theo khung 30 phút", height=340), width="stretch")

    view = st.radio("Hiển thị", ("Theo đợt", "Từng cảnh báo"), horizontal=True)
    shown = v.episodes_table(episodes) if view == "Theo đợt" else v.alerts_table(alerts)
    _table(shown, width="stretch", hide_index=True, column_config={
        "Độ lệch z": st.column_config.NumberColumn(format="%+.2f", help=v.Z_HELP),
        "Độ lệch z lớn nhất": st.column_config.NumberColumn(format="%+.2f", help=v.Z_HELP),
        "Giá trị": st.column_config.NumberColumn(format="%.4g")})
    st.caption("Độ lệch z = số độ lệch chuẩn so với trung bình 30 thanh gần nhất của chính mã đó; dấu + là cao hơn bình thường, dấu - là thấp hơn. "
               "Mức \"Theo dõi\" khi |z| đạt p95 và \"Cảnh báo mạnh\" khi đạt p99 của phân phối |z| của chỉ số đó. "
               "Nếu bảng rộng hơn khung, kéo thanh cuộn dưới bảng hoặc giữ Shift rồi cuộn chuột để xem các cột bên phải.")
    st.caption("Cảnh báo là bất thường thống kê so với 30 thanh gần nhất của chính mã đó; bảng alerts gốc không đổi, "
               "chế độ 'Theo đợt' chỉ gộp khi hiển thị.")


# ------------------------------------------------------------------------------------------ main
def main() -> None:
    st.set_page_config(page_title="Liquidity Lens", layout="wide")
    st.html(f"<style>{charts.load_css()}</style>")
    st.sidebar.html(html_ui.logo_html())
    nav_slot, select_slot = st.sidebar.container(), st.sidebar.container()
    with st.sidebar.expander("Nguồn dữ liệu"):
        path = st.text_input("Cơ sở dữ liệu SQLite (chỉ đọc)", value=str(config.DB_PATH))
    with nav_slot:
        page = st.radio("Trang", PAGES, key="page", label_visibility="collapsed", format_func=v.nav_label)
        if st.button("Làm mới dữ liệu", icon=":material/refresh:"):
            da.clear()
            st.rerun()

    try:
        status_row = _status(path)
    except q.DatabaseUnavailable as exc:
        st.title(v.PRODUCT_NAME)
        st.error(f"Không mở được cơ sở dữ liệu: {v.md_escape(exc)}. Kiểm tra đường dẫn ở thanh bên (hoặc biến môi trường LL_DB_PATH). "
                 "Không có số liệu nào được hiển thị.")
        return

    try:
        sample = _call(path, "sample_info")
    except q.DatabaseUnavailable:
        sample = None
    try:
        days = _call(path, "available_days")
        if days.empty:
            status_caption = _topbar(status_row, sample, None)
            if int(status_row.iloc[0]["frames_total"]) > 0 or bool(status_row.iloc[0]["has_data"]):
                st.info("Cơ sở dữ liệu có dữ liệu thu nhưng chưa có chỉ số theo phút. Chạy "
                        "`python scripts/materialize.py --date YYYY-MM-DD` rồi bấm 'Làm mới dữ liệu'.")
            else:
                st.info("Cơ sở dữ liệu chưa có dữ liệu. Chạy collector để thu dữ liệu, rồi chạy scripts/materialize.py.")
            _footer()
            return

        day_options = sorted(days["day"], reverse=True)
        with select_slot:
            day = st.selectbox("Ngày", day_options, format_func=lambda d: d.strftime("%d/%m/%Y"))
        status_caption = _topbar(status_row, sample, day, replay=page == PAGES[0] and bool(st.session_state.get("replay_on")))
        board = None
        if page in (PAGES[1], PAGES[2]):                       # the ranking page has its own board filter inside the filter card; the last two pages need none
            board = v.board_arg(st.segmented_control("Sàn", v.BOARD_FILTERS, default="Tất cả", key="board_filter", format_func=v.board_pill_label))
        notice = v.gap_notice(_call(path, "data_gaps", (day,)), day)
        if notice:
            st.warning(notice)
        all_ranking = _ranking_all(path, day)
        symbols = v.filter_board(all_ranking, board, rerank=True)["symbol"].tolist()        # liquidity-rank order: the default symbol is a liquid one
        options = ([ALL_SYMBOLS] if page == PAGES[2] else []) + symbols
        with select_slot:
            chosen = st.selectbox("Mã", options, key=f"symbol_{page}") if options and page == PAGES[2] else None

        # deep link ?ma=FPT opens the symbol dialog once when the page is loaded
        every_symbol = all_ranking["symbol"].tolist()
        ma = v.parse_symbol_param(st.query_params.get("ma"), every_symbol)
        if ma and st.session_state.get("_deep_link_opened") != (str(day), ma):
            st.session_state["_deep_link_opened"] = (str(day), ma)
            symbol_dialog(path, day, ma)

        if page == PAGES[0]:
            page_ranking(path, day)
        elif page == PAGES[1]:
            page_symbol(path, day, symbols)
        elif page == PAGES[2]:
            page_alerts(path, day, board, None if chosen in (None, ALL_SYMBOLS) else chosen)
        elif page == PAGES[3]:
            page_validation()
    except q.DatabaseUnavailable as exc:
        st.error(f"Lỗi khi đọc cơ sở dữ liệu: {v.md_escape(exc)}. Không có số liệu nào được hiển thị.")
        return
    if page == PAGES[4]:
        page_methods(path, status_caption)
    else:
        _footer()


main()
