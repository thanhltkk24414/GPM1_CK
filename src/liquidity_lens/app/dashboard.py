"""Liquidity Lens dashboard (Streamlit). Run: streamlit run src/liquidity_lens/app/dashboard.py

Read-only: it opens the SQLite file through app/queries.py (mode=ro) and never authenticates or touches the network.
The collector is a separate process; scripts/materialize.py writes the minute bars and alerts this page shows.
Set the database with the LL_DB_PATH environment variable or the sidebar field.
"""
from __future__ import annotations

from datetime import date, datetime, time

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from liquidity_lens import config
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v

PAGES = ("Xếp hạng thanh khoản", "Chi tiết mã", "Cảnh báo")
BOARD_OPTIONS = ("Tất cả",) + config.BOARDS
ALL_SYMBOLS = "(tất cả)"
TOP_N = 20
BID_COLOR, ASK_COLOR = "#1f77b4", "#ff7f0e"      # blue / orange: distinguishable without relying on red-green
STATUS_RENDERERS = {"ok": st.success, "warn": st.warning, "error": st.error, "idle": st.info, "none": st.info}


# ------------------------------------------------------------------------------------------ data access
@st.cache_data(ttl=30, show_spinner=False)
def _call(path: str, name: str, args: tuple = (), kwargs: tuple = ()):
    """Run one read-only query function on a fresh read-only connection (cached 30 s)."""
    conn = q.connect_ro(path)
    try:
        return getattr(q, name)(conn, *args, **dict(kwargs))
    finally:
        conn.close()


def _status(path: str) -> pd.DataFrame:
    conn = q.connect_ro(path)
    try:
        return q.data_status(conn, now=datetime.now(config.TZ))
    finally:
        conn.close()


def _board_arg(board: str) -> str | None:
    return None if board == "Tất cả" else board


# ------------------------------------------------------------------------------------------ small helpers
def _times(df: pd.DataFrame, cols: tuple[str, ...], fmt: str = "%H:%M") -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        out[c] = out[c].dt.strftime(fmt)
    return out


def _header(status_row: pd.DataFrame) -> None:
    st.title(v.PRODUCT_NAME)
    st.markdown(f"**Mục tiêu.** {v.PRODUCT_GOAL}")
    st.markdown(f"**Đối tượng.** {v.PRODUCT_AUDIENCE}")
    cs = v.connection_status(status_row, datetime.now(config.TZ))
    last = status_row.iloc[0]["last_received_at"]
    left, right = st.columns([3, 2])
    with left:
        STATUS_RENDERERS[cs.level](f"**Kết nối dữ liệu:** {cs.label}. {cs.detail}")
        st.caption(cs.caption)
    with right:
        shown = "chưa có" if pd.isna(last) else f"{last:%Y-%m-%d %H:%M:%S} (Asia/Ho_Chi_Minh)"
        st.metric("Dữ liệu cập nhật gần nhất", shown)


def _footer() -> None:
    with st.expander("Phương pháp tính và giới hạn"):
        st.markdown(v.METHODS_MARKDOWN)
    st.caption(v.DISCLAIMER)


# ------------------------------------------------------------------------------------------ page 1
def page_ranking(path: str, day: date, board: str) -> None:
    st.header("Xếp hạng thanh khoản")
    ranking = _call(path, "liquidity_ranking", (day,), (("board", _board_arg(board)),))
    if ranking.empty:
        st.info(f"Không có thanh phút cho {day:%d/%m/%Y}, sàn: {board}. Kiểm tra ngày/sàn hoặc chạy scripts/materialize.py.")
        return
    sm = v.ranking_summary(ranking)
    alerts = _call(path, "alerts_list", (), (("day", day), ("board", _board_arg(board))))
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Số mã có dữ liệu", f"{sm['n_symbols']:,}")
    c2.metric("Spread trung vị (bps)", f"{sm['median_spread_bps']:.1f}" if sm["median_spread_bps"] is not None else "n/a")
    c3.metric("Tổng khối lượng khớp liên tục", f"{sm['total_volume']:,}")
    c4.metric("Mã có spread chặt nhất", sm["tightest_symbol"])
    c5.metric("Số cảnh báo", f"{len(alerts):,}")

    top = ranking.head(TOP_N)
    fig = px.bar(top.iloc[::-1], x="spread_bps_median", y="symbol", color="board", orientation="h",
                 labels={"spread_bps_median": "spread_bps trung vị", "symbol": "Mã", "board": "Sàn"},
                 title=f"{len(top)} mã có spread trung vị thấp nhất")
    st.plotly_chart(fig, width="stretch")

    scatter = ranking.assign(depth_total=ranking["depth_bid3_median"].fillna(0) + ranking["depth_ask3_median"].fillna(0))
    scatter = scatter[(scatter["depth_total"] > 0) & scatter["spread_bps_median"].notna()]
    if not scatter.empty:
        fig2 = px.scatter(scatter, x="spread_bps_median", y="depth_total", size="volume_total", color="board",
                          hover_name="symbol", log_x=True, log_y=True, size_max=30,
                          labels={"spread_bps_median": "spread_bps trung vị (log)", "depth_total": "Độ sâu 3 mức, bid + ask (log)",
                                  "board": "Sàn", "volume_total": "Khối lượng"},
                          title="Spread và độ sâu 3 mức (kích thước = khối lượng khớp liên tục)")
        st.plotly_chart(fig2, width="stretch")

    st.dataframe(
        ranking.rename(columns={
            "rank": "Hạng", "symbol": "Mã", "board": "Sàn", "spread_bps_median": "spread_bps trung vị",
            "depth_bid3_median": "Độ sâu bid 3 mức (trung vị)", "depth_ask3_median": "Độ sâu ask 3 mức (trung vị)",
            "volume_total": "Khối lượng", "n_bars": "Số bar"}),
        width="stretch", hide_index=True)
    st.caption("Xếp hạng theo spread trung vị tăng dần, rồi độ sâu giảm dần. Mã có ít bar có số liệu kém ổn định "
               "(xem cột Số bar). Đây là mô tả thanh khoản chào mua/chào bán nhìn thấy, không phải khuyến nghị.")


# ------------------------------------------------------------------------------------------ page 2
def _series_figure(series: pd.DataFrame, symbol: str) -> go.Figure:
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.06,
                        subplot_titles=("spread_bps", "OBI3 (mô tả, trong [-1, 1])", "Khối lượng khớp trong phút"))
    fig.add_trace(go.Scatter(x=series["minute"], y=series["spread_bps"], mode="lines", name="spread_bps"), row=1, col=1)
    fig.add_trace(go.Scatter(x=series["minute"], y=series["obi3"], mode="lines", name="OBI3"), row=2, col=1)
    fig.add_hline(y=0, line_dash="dot", line_color="gray", row=2, col=1)
    fig.add_trace(go.Bar(x=series["minute"], y=series["volume"], name="volume"), row=3, col=1)
    fig.update_yaxes(range=[-1, 1], row=2, col=1)
    fig.update_layout(height=640, showlegend=False, title=f"{symbol}: chỉ số theo phút")
    return fig


def _book_figure(book: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Bar(y=book["bid_price"].astype("float"), x=book["bid_qty"].astype("float"), orientation="h",
                         name="Bid", marker_color=BID_COLOR))
    fig.add_trace(go.Bar(y=book["ask_price"].astype("float"), x=book["ask_qty"].astype("float"), orientation="h",
                         name="Ask", marker_color=ASK_COLOR))
    fig.update_yaxes(type="category", title="Giá (VND)")
    fig.update_xaxes(title="Khối lượng")
    fig.update_layout(height=340, title="Sổ lệnh 3 mức", barmode="group")
    return fig


def page_symbol(path: str, day: date, symbol: str | None) -> None:
    st.header("Chi tiết mã")
    if symbol is None:
        st.info("Không có mã nào có dữ liệu cho ngày/sàn đã chọn.")
        return
    series = _call(path, "symbol_series", (symbol, day))
    if series.empty:
        st.info(f"{symbol} không có thanh phút ngày {day:%d/%m/%Y} (không có snapshot trong phiên khớp liên tục, "
                "hoặc mã chưa có trong bảng symbol_board).")
        return
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Số bar", f"{len(series):,}")
    c2.metric("spread_bps trung vị", f"{series['spread_bps'].median():.1f}" if series["spread_bps"].notna().any() else "n/a")
    c3.metric("OBI3 trung bình", f"{series['obi3'].mean():+.2f}" if series["obi3"].notna().any() else "n/a")
    c4.metric("Tổng khối lượng", f"{int(series['volume'].fillna(0).sum()):,}")
    st.plotly_chart(_series_figure(series, symbol), width="stretch")
    st.caption("OBI3 và z-score là chỉ báo mô tả, không dự báo giá. Khoảng trống trên biểu đồ là phút không có snapshot "
               "mới (sổ không đổi) hoặc ngoài phiên khớp liên tục.")

    st.subheader("Sổ lệnh 3 mức tại một thời điểm")
    first, last = series["minute"].iloc[0], series["minute"].iloc[-1]
    chosen = st.time_input("Thời điểm (giờ Việt Nam)", value=last.time().replace(second=0),
                           key=f"book_time_{symbol}_{day}")
    at = datetime.combine(day, chosen.replace(second=59), tzinfo=config.TZ)
    book = _call(path, "book_at", (symbol, at))
    if book.empty:
        st.info("Chưa có snapshot sổ lệnh của mã này đến thời điểm đã chọn.")
        return
    snap = book.iloc[0]
    st.write(f"Snapshot lúc **{snap['snapshot_ts']:%H:%M:%S}**, cờ phiên hiệu lực của sàn: **{snap['session_flag'] or 'không xác định'}**"
             + (f", cờ chất lượng: {snap['quality_flags']}" if snap["quality_flags"] else ""))
    left, right = st.columns([3, 2])
    with left:
        st.plotly_chart(_book_figure(book), width="stretch")
    with right:
        st.dataframe(book[["level", "bid_price", "bid_qty", "ask_price", "ask_qty"]].rename(columns={
            "level": "Mức", "bid_price": "Giá bid", "bid_qty": "KL bid", "ask_price": "Giá ask", "ask_qty": "KL ask"}),
            width="stretch", hide_index=True)
    st.caption(f"Snapshot cuối cùng được lưu trước thời điểm chọn (khung trùng không được lưu). Chuỗi có dữ liệu từ "
               f"{first:%H:%M} đến {last:%H:%M}.")


# ------------------------------------------------------------------------------------------ page 3
def page_alerts(path: str, day: date, board: str, symbol: str | None) -> None:
    st.header("Cảnh báo")
    thresholds = _call(path, "alert_thresholds")
    banner = v.threshold_banner(thresholds)
    (st.warning if banner.provisional else st.info)(banner.text)
    if not thresholds.empty:
        st.dataframe(thresholds[["metric", "watch", "alert", "n_obs"]].rename(columns={
            "metric": "Chỉ số", "watch": "WATCH (p95 của |z|)", "alert": "ALERT (p99 của |z|)", "n_obs": "Số quan sát"}),
            width="stretch", hide_index=True)

    kw = (("day", day), ("board", _board_arg(board)), ("symbol", symbol))
    alerts = _call(path, "alerts_list", (), kw)
    episodes = _call(path, "alert_episodes", (), kw)
    if alerts.empty:
        st.info(f"Không có cảnh báo cho {day:%d/%m/%Y}, sàn: {board}, mã: {symbol or 'tất cả'}.")
        return
    sm = v.alert_summary(alerts, episodes)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Số cảnh báo", f"{sm['n_alerts']:,}")
    c2.metric("Số đợt (gộp <= 5 phút)", f"{sm['n_episodes']:,}")
    c3.metric("Cảnh báo mức ALERT", f"{sm['n_alert_severity']:,}")
    c4.metric("Số mã có cảnh báo", f"{sm['n_symbols']:,}")

    metric = st.selectbox("Chỉ số", ("Tất cả",) + tuple(v.METRIC_NOTES), key="alert_metric")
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
    fig = px.histogram(hist, x="start", color="metric", nbins=max(1, int((hist["start"].max() - hist["start"].min()).total_seconds() // 1800) + 1),
                       labels={"start": "Thời điểm bắt đầu đợt", "metric": "Chỉ số", "count": "Số đợt"},
                       title="Số đợt cảnh báo theo khung 30 phút")
    st.plotly_chart(fig, width="stretch")

    view = st.radio("Hiển thị", ("Theo đợt", "Từng cảnh báo"), horizontal=True)
    if view == "Theo đợt":
        shown = _times(episodes, ("start", "end")).rename(columns={
            "symbol": "Mã", "board": "Sàn", "metric": "Chỉ số", "start": "Bắt đầu", "end": "Kết thúc", "n_alerts": "Số cảnh báo",
            "duration_minutes": "Kéo dài (phút)", "peak_z": "z cực đại (có dấu)", "peak_severity": "Mức cao nhất"})
    else:
        shown = _times(alerts, ("minute",)).rename(columns={
            "minute": "Phút", "symbol": "Mã", "board": "Sàn", "metric": "Chỉ số", "value": "Giá trị", "z": "z",
            "severity": "Mức", "message": "Mô tả"})
    st.dataframe(shown, width="stretch", hide_index=True)
    st.caption("Cảnh báo là bất thường thống kê so với 30 thanh gần nhất của chính mã đó; bảng alerts gốc không đổi, "
               "chế độ 'Theo đợt' chỉ gộp khi hiển thị.")


# ------------------------------------------------------------------------------------------ main
def main() -> None:
    st.set_page_config(page_title="Liquidity Lens", layout="wide")
    path = st.sidebar.text_input("Cơ sở dữ liệu SQLite (chỉ đọc)", value=str(config.DB_PATH))
    page = st.sidebar.radio("Trang", PAGES)
    if st.sidebar.button("Làm mới dữ liệu"):
        st.cache_data.clear()
        st.rerun()

    try:
        status_row = _status(path)
    except q.DatabaseUnavailable as exc:
        st.title(v.PRODUCT_NAME)
        st.error(f"Không mở được cơ sở dữ liệu: {exc}. Kiểm tra đường dẫn ở thanh bên (hoặc biến môi trường LL_DB_PATH). "
                 "Không có số liệu nào được hiển thị.")
        return

    _header(status_row)
    try:
        days = _call(path, "available_days")
        if days.empty:
            if int(status_row.iloc[0]["frames_total"]) > 0:
                st.info("Cơ sở dữ liệu có khung dữ liệu thô nhưng chưa có chỉ số theo phút. Chạy "
                        "`python scripts/materialize.py --date YYYY-MM-DD` rồi bấm 'Làm mới dữ liệu'.")
            else:
                st.info("Cơ sở dữ liệu chưa có dữ liệu. Chạy collector để thu dữ liệu, rồi chạy scripts/materialize.py.")
            _footer()
            return

        day_options = sorted(days["day"], reverse=True)
        day = st.sidebar.selectbox("Ngày", day_options, format_func=lambda d: d.strftime("%d/%m/%Y"))
        board = st.sidebar.selectbox("Sàn", BOARD_OPTIONS)
        # symbols in liquidity-rank order, so the default symbol is a liquid one rather than the first alphabetically
        symbols = _call(path, "liquidity_ranking", (day,), (("board", _board_arg(board)),))["symbol"].tolist()
        options = ([ALL_SYMBOLS] if page == PAGES[2] else []) + symbols
        chosen = st.sidebar.selectbox("Mã", options, key=f"symbol_{page}") if options else None

        if page == PAGES[0]:
            page_ranking(path, day, board)
        elif page == PAGES[1]:
            page_symbol(path, day, chosen)
        else:
            page_alerts(path, day, board, None if chosen in (None, ALL_SYMBOLS) else chosen)
    except q.DatabaseUnavailable as exc:
        st.error(f"Lỗi khi đọc cơ sở dữ liệu: {exc}. Không có số liệu nào được hiển thị.")
        return
    _footer()


main()
