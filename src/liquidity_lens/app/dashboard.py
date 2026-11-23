"""Liquidity Lens dashboard (Streamlit). Run: streamlit run src/liquidity_lens/app/dashboard.py

Read-only: it opens the SQLite file through app/queries.py (mode=ro) and never authenticates or touches the network.
The collector is a separate process; scripts/materialize.py writes the minute bars and alerts this page shows.
Set the database with the LL_DB_PATH environment variable or the sidebar field.

Look: app/static/style.css (local, no CDN) and .streamlit/config.toml; charts share app/charts.py. Deep link: ?ma=FPT opens the symbol
dialog. st.dataframe draws on a canvas, so single cells do not flash; flash exists only on KPI cards (session replay) and alert counts.
"""
from __future__ import annotations

from datetime import date, datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from liquidity_lens import config
from liquidity_lens.app import charts
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v

PAGES = ("Xếp hạng thanh khoản", "Chi tiết mã", "Cảnh báo")
ALL_SYMBOLS = "(tất cả)"
TOP_N = 20
REPLAY_STEPS = {"1 phút / giây": 1, "3 phút / giây": 3, "10 phút / giây": 10}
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


def _times(df: pd.DataFrame, cols: tuple[str, ...], fmt: str = "%H:%M") -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        out[c] = out[c].dt.strftime(fmt)
    return out


def _header(status_row: pd.DataFrame, sample: dict | None = None) -> str | None:
    """One-line top bar (name, subtitle, status pill, last update). Returns the status caption, which lives in the expander at the bottom."""
    cs = v.connection_status(status_row, datetime.now(config.TZ), sample=bool(sample))
    last = status_row.iloc[0]["last_received_at"]
    st.markdown(v.header_html(cs, None if pd.isna(last) else last), unsafe_allow_html=True)
    banner = v.sample_banner(sample)
    if banner:
        st.warning(banner)
    return cs.caption


def _footer(status_caption: str | None = None) -> None:
    with st.expander("Phương pháp tính và giới hạn"):
        st.markdown(f"**Mục tiêu.** {v.PRODUCT_GOAL}")
        st.markdown(f"**Đối tượng.** {v.PRODUCT_AUDIENCE}")
        if status_caption:
            st.caption(status_caption + " Múi giờ Asia/Ho_Chi_Minh.")
        st.markdown(v.METHODS_MARKDOWN)
    st.caption(v.DISCLAIMER)


# ------------------------------------------------------------------------------------------ symbol detail (page 2 and the dialog)
def _series_figure(series: pd.DataFrame, symbol: str) -> go.Figure:
    series = v.fill_gaps(series)                  # minutes without a bar break the lines instead of being bridged
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.06,
                        subplot_titles=("spread_bps", "OBI3 (mô tả, trong [-1, 1])", "Khối lượng khớp trong phút"))
    fig.add_trace(go.Scatter(x=series["minute"], y=series["spread_bps"], mode="lines", name="spread_bps",
                             line={"color": charts.COLORWAY[0]}), row=1, col=1)
    fig.add_trace(go.Scatter(x=series["minute"], y=series["obi3"], mode="lines", name="OBI3",
                             line={"color": charts.COLORWAY[1]}), row=2, col=1)
    fig.add_hline(y=0, line_dash="dot", line_color="gray", row=2, col=1)
    fig.add_trace(go.Bar(x=series["minute"], y=series["volume"], name="volume", marker_color=charts.COLORWAY[2]), row=3, col=1)
    fig.update_yaxes(range=[-1, 1], row=2, col=1)
    fig.update_layout(showlegend=False)
    return charts.style_fig(fig, f"{symbol}: chỉ số theo phút", height=600)


def _book_figure(book: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Bar(y=book["bid_price"].astype("float"), x=book["bid_qty"].astype("float"), orientation="h", name="Bid",
                         marker_color=charts.BID_COLOR))
    fig.add_trace(go.Bar(y=book["ask_price"].astype("float"), x=book["ask_qty"].astype("float"), orientation="h", name="Ask",
                         marker_color=charts.ASK_COLOR))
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
    c1.metric("Số bar", f"{len(series):,}".replace(",", "."))
    c2.metric("spread_bps trung vị", f"{series['spread_bps'].median():.1f}" if series["spread_bps"].notna().any() else "n/a")
    c3.metric("OBI3 trung bình", f"{series['obi3'].mean():+.2f}" if series["obi3"].notna().any() else "n/a")
    c4.metric("Tổng khối lượng", f"{int(series['volume'].fillna(0).sum()):,}".replace(",", "."))
    st.plotly_chart(_series_figure(series, symbol), width="stretch", key=f"series_{key}")
    st.caption("OBI3 và z-score là chỉ báo mô tả, không dự báo giá. Khoảng trống trên biểu đồ là phút không có snapshot "
               "mới (sổ không đổi) hoặc ngoài phiên khớp liên tục.")

    st.subheader("Sổ lệnh 3 mức giá tại một thời điểm")
    first, last = series["minute"].iloc[0], series["minute"].iloc[-1]
    chosen = st.time_input("Thời điểm (giờ Việt Nam)", value=last.time().replace(second=0), key=f"book_time_{key}_{symbol}_{day}")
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
        st.plotly_chart(_book_figure(book), width="stretch", key=f"book_{key}")
    with right:
        st.dataframe(book[["level", "bid_price", "bid_qty", "ask_price", "ask_qty"]].rename(columns={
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
        st.dataframe(table, hide_index=True, width="stretch")           # text cells: a missing number shows "—" with its reason, never None
    st.caption(v.SLIPPAGE_LABEL + " Slippage mua = (VWAP - mid) / mid x 10.000; bán = (mid - VWAP) / mid x 10.000; để trống khi ba mức không đủ độ sâu.")


def _clear_ma() -> None:
    """Dialog dismissed: drop ?ma= so a reload does not open it again."""
    st.query_params.pop("ma", None)


@st.dialog("Chi tiết mã", width="large", on_dismiss=_clear_ma)
def symbol_dialog(path: str, day: date, symbol: str) -> None:
    st.subheader(symbol)
    _symbol_detail(path, day, symbol, key="dialog")


# ------------------------------------------------------------------------------------------ page 1
def _replay_controls(timeline: pd.DataFrame) -> tuple[bool, int]:
    """Toggle and speed of the session replay. Returns (replay on, step in minutes per second)."""
    n = len(timeline)

    def _restart() -> None:
        if st.session_state.get("replay_on") and v.replay_finished(st.session_state.get("replay_idx", 0), n):
            st.session_state["replay_idx"] = 0
        st.session_state.pop("replay_prev", None)

    c1, c2 = st.columns([2, 3])
    with c1:
        st.toggle("Phát lại phiên", key="replay_on", on_change=_restart,
                  help="Chạy lại các phút đã ghi của ngày đã chọn. Không phải dữ liệu trực tiếp.", disabled=n == 0)
    with c2:
        step = REPLAY_STEPS[st.selectbox("Tốc độ", list(REPLAY_STEPS), key="replay_speed", label_visibility="collapsed")]
    return bool(st.session_state.get("replay_on")) and n > 0, step


def _replay_table(slot, bars: pd.DataFrame, alerts: pd.DataFrame, minute: pd.Timestamp) -> None:
    """Fill `slot` with the symbols as they stand at the replayed minute (updated every second while the replay runs)."""
    table = v.replay_table(bars, alerts, minute)
    with slot.container():
        st.subheader(f"Các mã đang chạy lúc {minute:%H:%M}")
        if table.empty:
            st.info("Chưa có mã nào có thanh phút đến thời điểm này.")
            return
        show = table.rename(columns={
            "symbol": "Mã", "board": "Sàn", "spread_bps": "Spread (bps)", "obi3": "Mất cân bằng (OBI3)", "volume_minute": "KL phút",
            "volume_cum": "KL lũy kế", "alerts_cum": "Cảnh báo lũy kế", "alerts_recent": "Cảnh báo 5 phút gần nhất", "last_bar": "Thanh cuối"})
        st.dataframe(show, hide_index=True, width="stretch", height=420, column_config={
            "Spread (bps)": st.column_config.NumberColumn(format="%.1f", help="Chênh lệch giá mua-bán tốt nhất, tính theo điểm cơ bản của giá giữa."),
            "Mất cân bằng (OBI3)": st.column_config.ProgressColumn(format="%+.2f", min_value=-1.0, max_value=1.0,
                                                    help="Mất cân bằng 3 mức, trong [-1, 1]: chỉ báo mô tả, không dự báo giá."),
            "KL phút": st.column_config.NumberColumn(format="%d"),
            "KL lũy kế": st.column_config.ProgressColumn(format="%d", min_value=0, max_value=int(max(show["KL lũy kế"].max(), 1))),
        })
        st.caption("Mỗi dòng là một mã tại phút đang phát lại: thanh gần nhất đến phút đó (cột Thanh cuối), khối lượng cộng dồn từ đầu phiên và số cảnh báo "
                   "thống kê đã xảy ra. Chỉ là phát lại dữ liệu đã lưu, không phải dữ liệu trực tiếp.")


def _goto_alerts() -> None:
    st.session_state["page"] = PAGES[2]


def _alert_feed(slot, episodes: pd.DataFrame, upto: pd.Timestamp | None = None) -> None:
    """Card "Cảnh báo nổi bật mới nhất": the newest alert episodes (up to the replayed minute while a replay runs)."""
    slot.markdown('<div class="ll-feed-card"><div class="ll-feed-title">Cảnh báo nổi bật mới nhất</div>' + v.alert_feed_html(episodes, upto) + "</div>",
                  unsafe_allow_html=True)


def _spark_cards(slot, ranking: pd.DataFrame, timeline: pd.DataFrame, n_alerts: int) -> None:
    """Four KPI cards with a glowing mini trend line each (symbols, median spread, volume, alerts)."""
    summary = v.ranking_summary(ranking)
    base = {c.key: c for c in v.ranking_kpis(summary, n_alerts)}
    alerts_card = v.KpiCard("alerts", "Cảnh báo thống kê", base["alerts"].value, base["alerts"].text,
                            f"ngưỡng tạm thời · mã hạng 1: {summary['tightest_symbol'] or 'n/a'}")
    cards = [base["symbols"], base["spread"], base["volume"], alerts_card]
    with slot.container():
        for col, card in zip(st.columns(4), cards):
            with col:
                with st.container(key=f"kpi_{card.key}"):
                    st.markdown(v.kpi_spark_html(card, v.KPI_TONES[card.key]), unsafe_allow_html=True)
                    st.plotly_chart(charts.sparkline(v.sparkline_series(timeline, card.key), v.KPI_TONES[card.key]), width="stretch",
                                    config={"displayModeBar": False, "staticPlot": True}, key=f"spark_{card.key}")


def _slice_window(timeline: pd.DataFrame, window: tuple[str, str] | None) -> pd.DataFrame:
    if window is None or timeline.empty:
        return timeline
    hhmm = timeline["minute"].dt.strftime("%H:%M")
    return timeline[(hhmm >= window[0]) & (hhmm <= window[1])].reset_index(drop=True)


def page_ranking(path: str, day: date, board: str | None, preset: str, window_label: str = "Cả phiên", obi_label: str = "Tất cả",
                 slip_label: str = "Tất cả") -> None:
    st.header("Xếp hạng thanh khoản")
    window = v.window_bounds(window_label)
    ranking = _call(path, "liquidity_ranking", (day,), (("board", board), ("window", window)))
    if ranking.empty:
        st.info(f"Không có thanh phút cho {day:%d/%m/%Y}, sàn: {board or 'Tất cả'}, khung giờ: {window_label}. "
                "Kiểm tra ngày, sàn, khung giờ hoặc chạy scripts/materialize.py.")
        return
    alerts = _call(path, "alerts_list", (), (("day", day), ("board", board)))
    timeline = _call(path, "market_timeline", (day,), (("board", board),))
    episodes = _call(path, "alert_episodes", (), (("day", day), ("board", board)))
    on, step = _replay_controls(timeline)
    n = len(timeline)
    kpi_slot = st.empty()
    left, right = st.columns([2.3, 1])
    with left:
        table_slot = st.empty()                      # the table of the symbols as they stand at the replayed minute
    with right:
        feed_slot = st.empty()
        st.button("Xem tất cả cảnh báo →", on_click=_goto_alerts, key="goto_alerts")
    bars = _call(path, "day_bars", (day,), (("board", board),)) if on else None
    shown_timeline = _slice_window(timeline, window)

    @st.fragment(run_every="1s" if on and not v.replay_finished(st.session_state.get("replay_idx", 0), n) else None)
    def kpi_panel() -> None:
        if not on:
            _spark_cards(kpi_slot, ranking, shown_timeline, len(alerts))
            _alert_feed(feed_slot, episodes)
            table_slot.empty()
            return
        idx = st.session_state.get("replay_idx", 0)
        if not v.replay_finished(idx, n) and st.session_state.get("replay_started"):
            idx = v.replay_next(idx, step, n)
        st.session_state["replay_started"] = True
        st.session_state["replay_idx"] = idx
        cards = v.replay_cards(timeline, idx)
        tick = st.session_state.get("replay_tick", 0) + 1
        st.session_state["replay_tick"] = tick
        kpi_slot.markdown(v.kpi_cards_html(cards, st.session_state.get("replay_prev", {}), tick, fade=False), unsafe_allow_html=True)
        st.session_state["replay_prev"] = {c.key: c.value for c in cards}
        minute = timeline["minute"].iloc[min(idx, n - 1)]
        _replay_table(table_slot, bars, alerts, minute)
        _alert_feed(feed_slot, episodes, minute)
        st.progress(idx / max(n - 1, 1), text=f"Phát lại {cards[0].text if cards else ''} / {timeline['minute'].iloc[-1]:%H:%M}")
        if v.replay_finished(idx, n):
            st.caption("Đã phát lại hết ngày. Tắt rồi bật lại để xem lại từ đầu.")
            st.rerun()          # full rerun so the timer stops

    kpi_panel()
    if not on:
        st.session_state["replay_started"] = False

    trends = _call(path, "liquidity_trends", (day,), (("board", board),))
    slip = _call(path, "slippage_ranking", (day,), (("board", board), ("window", window)))
    stats = _call(path, "symbol_window_stats", (day,), (("board", board), ("window", window)))
    table = (ranking.merge(trends, on="symbol", how="left").merge(slip[["symbol", "slippage_buy_bps"]], on="symbol", how="left")
             .merge(stats[["symbol", "obi3_median"]], on="symbol", how="left"))
    vol_alert_symbols = set(alerts.loc[alerts["metric"] == "volume", "symbol"]) if not alerts.empty else set()
    shown = v.apply_slippage_filter(v.apply_obi_filter(v.apply_preset(table, preset, vol_alert_symbols), obi_label), slip_label).reset_index(drop=True)

    with left:
        top = shown.head(TOP_N)
        if shown.empty:
            st.info("Không có mã nào khớp bộ lọc nhanh hoặc bộ lọc đã chọn. Chọn 'Tất cả' hoặc đổi sàn, khung giờ.")
            return
        fig = px.bar(top.iloc[::-1], x="spread_bps_median", y="symbol", color="board", orientation="h",
                     color_discrete_sequence=charts.COLORWAY,
                     labels={"spread_bps_median": "spread_bps trung vị", "symbol": "Mã", "board": "Sàn"})
        fig.update_layout(hovermode="closest")
        st.plotly_chart(charts.style_fig(fig, f"{len(top)} mã có spread trung vị thấp nhất", height=420), width="stretch")

        scatter = shown.assign(depth_total=shown["depth_bid3_median"].fillna(0) + shown["depth_ask3_median"].fillna(0))
        scatter = scatter[(scatter["depth_total"] > 0) & scatter["spread_bps_median"].notna()]
        if not scatter.empty:
            fig2 = px.scatter(scatter, x="spread_bps_median", y="depth_total", size="volume_total", color="board", hover_name="symbol",
                              log_x=True, log_y=True, size_max=30, color_discrete_sequence=charts.COLORWAY,
                              labels={"spread_bps_median": "spread_bps trung vị (log)", "depth_total": "Độ sâu 3 mức giá, bid + ask (log)",
                                      "board": "Sàn", "volume_total": "Khối lượng"})
            fig2.update_layout(hovermode="closest")
            st.plotly_chart(charts.style_fig(fig2, "Spread và độ sâu 3 mức giá (kích thước = khối lượng khớp liên tục)", height=420),
                            width="stretch")

        depth_max = v.scale_max(pd.concat([shown["depth_bid3_median"], shown["depth_ask3_median"]]))
        event = st.dataframe(
            shown, hide_index=True, width="stretch", key="rank_table", on_select="rerun", selection_mode="single-row",
            column_order=["rank", "symbol", "board", "spread_bps_median", "spread_trend", "depth_bid3_median", "depth_ask3_median",
                          "slippage_buy_bps", "volume_total", "volume_trend", "n_bars"],
            column_config={
                "rank": st.column_config.NumberColumn("Hạng", format="%d", width="small"),
                "symbol": st.column_config.TextColumn("Mã", width="small"),
                "board": st.column_config.TextColumn("Sàn", width="small"),
                "spread_bps_median": st.column_config.ProgressColumn(
                    "Spread trung vị (bps)", format="%.1f", min_value=0, max_value=v.scale_max(shown["spread_bps_median"], q=0.5),
                    help="Thanh dài = spread rộng hơn (kém thanh khoản hơn). Thang cắt ở trung vị của các mã đang hiển thị."),
                "spread_trend": st.column_config.LineChartColumn("Xu hướng spread (khung 30 phút)"),
                "depth_bid3_median": st.column_config.ProgressColumn("Độ sâu bid 3 mức", format="%d", min_value=0, max_value=depth_max),
                "depth_ask3_median": st.column_config.ProgressColumn("Độ sâu ask 3 mức", format="%d", min_value=0, max_value=depth_max),
                "slippage_buy_bps": st.column_config.NumberColumn(
                    f"Slippage mua {v.money_label(config.SLIPPAGE_NOTIONALS_VND[0])} (bps)", format="%.1f",
                    help=v.SLIPPAGE_LABEL + " Tính trên snapshot cuối cùng của khung giờ đang chọn; để trống khi ba mức không đủ độ sâu."),
                "volume_total": st.column_config.NumberColumn("Khối lượng", format="%d"),
                "volume_trend": st.column_config.BarChartColumn("KL theo khung 30 phút"),
                "n_bars": st.column_config.NumberColumn("Số bar", format="%d", width="small"),
            })
        st.caption(f"Cột slippage mua: {v.SLIPPAGE_LABEL} Lấy ở snapshot cuối cùng của khung giờ đang chọn.")
        st.caption("Xếp hạng theo spread trung vị tăng dần, rồi độ sâu giảm dần; bấm một dòng để mở chi tiết mã. Mã có ít bar có số liệu "
                   "kém ổn định (xem cột Số bar). st.dataframe vẽ bằng canvas nên không nháy màu từng ô; hiệu ứng nháy chỉ có ở thẻ KPI "
                   "(phát lại phiên) và cảnh báo. Đây là mô tả thanh khoản chào mua/chào bán nhìn thấy, không phải khuyến nghị.")
        rows = event.selection.rows if event is not None else []
        picked = str(shown.iloc[rows[0]]["symbol"]) if rows and rows[0] < len(shown) else None
        if picked != st.session_state.get("_last_picked"):
            st.session_state["_last_picked"] = picked
            if picked:
                st.query_params["ma"] = picked
                symbol_dialog(path, day, picked)


# ------------------------------------------------------------------------------------------ page 2
def page_symbol(path: str, day: date, symbol: str | None) -> None:
    st.header("Chi tiết mã")
    if symbol is None:
        st.info("Không có mã nào có dữ liệu cho ngày/sàn đã chọn.")
        return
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
        st.dataframe(shown_thresholds, width="stretch", hide_index=True)

    kw = (("day", day), ("board", board), ("symbol", symbol))
    alerts = _call(path, "alerts_list", (), kw)
    episodes = _call(path, "alert_episodes", (), kw)
    if alerts.empty:
        st.info(f"Không có cảnh báo cho {day:%d/%m/%Y}, sàn: {board or 'Tất cả'}, mã: {symbol or 'tất cả'}.")
        return
    cards = v.alert_kpis(v.alert_summary(alerts, episodes))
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
    fig.update_layout(bargap=0.05)
    fig.update_yaxes(title_text="Số đợt")
    st.plotly_chart(charts.style_fig(fig, "Số đợt cảnh báo theo khung 30 phút", height=340), width="stretch")

    view = st.radio("Hiển thị", ("Theo đợt", "Từng cảnh báo"), horizontal=True)
    shown = v.episodes_table(episodes) if view == "Theo đợt" else v.alerts_table(alerts)
    st.dataframe(shown, width="stretch", hide_index=True, column_config={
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
    st.markdown(f"<style>{charts.load_css()}</style>", unsafe_allow_html=True)
    path = st.sidebar.text_input("Cơ sở dữ liệu SQLite (chỉ đọc)", value=str(config.DB_PATH))
    page = st.sidebar.radio("Trang", PAGES, key="page")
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

    try:
        sample = _call(path, "sample_info")
    except q.DatabaseUnavailable:
        sample = None
    status_caption = _header(status_row, sample)
    try:
        days = _call(path, "available_days")
        if days.empty:
            if int(status_row.iloc[0]["frames_total"]) > 0:
                st.info("Cơ sở dữ liệu có khung dữ liệu thô nhưng chưa có chỉ số theo phút. Chạy "
                        "`python scripts/materialize.py --date YYYY-MM-DD` rồi bấm 'Làm mới dữ liệu'.")
            else:
                st.info("Cơ sở dữ liệu chưa có dữ liệu. Chạy collector để thu dữ liệu, rồi chạy scripts/materialize.py.")
            _footer(status_caption)
            return

        day_options = sorted(days["day"], reverse=True)
        day = st.sidebar.selectbox("Ngày", day_options, format_func=lambda d: d.strftime("%d/%m/%Y"))
        board_label = st.segmented_control("Sàn", v.BOARD_FILTERS, default="Tất cả", key="board_filter")
        board = v.board_arg(board_label)
        preset = "all"
        obi_label, slip_label, window_label = v.OBI_FILTERS[0], v.SLIPPAGE_FILTERS[0], "Cả phiên"
        if page == PAGES[0]:
            preset = st.pills("Bộ lọc nhanh", list(v.PRESET_LABELS), format_func=v.PRESET_LABELS.get, default="all",
                              key="preset_filter") or "all"
            f1, f2, f3 = st.columns(3)
            obi_label = f1.selectbox("Hướng OBI3", v.OBI_FILTERS, key="obi_filter")
            slip_label = f2.selectbox(f"Slippage mua {v.money_label(config.SLIPPAGE_NOTIONALS_VND[0])}", v.SLIPPAGE_FILTERS, key="slip_filter")
            window_label = f3.selectbox("Khung giờ", tuple(v.WINDOWS), key="window_filter")
        notice = v.gap_notice(_call(path, "data_gaps", (day,)), day)
        if notice:
            st.warning(notice)
        ranking_for_symbols = _call(path, "liquidity_ranking", (day,), (("board", board),))
        symbols = ranking_for_symbols["symbol"].tolist()        # liquidity-rank order: the default symbol is a liquid one
        options = ([ALL_SYMBOLS] if page == PAGES[2] else []) + symbols
        chosen = st.sidebar.selectbox("Mã", options, key=f"symbol_{page}") if options else None

        # deep link ?ma=FPT opens the symbol dialog once when the page is loaded
        every_symbol = _call(path, "liquidity_ranking", (day,))["symbol"].tolist()
        ma = v.parse_symbol_param(st.query_params.get("ma"), every_symbol)
        if ma and st.session_state.get("_deep_link_opened") != (str(day), ma):
            st.session_state["_deep_link_opened"] = (str(day), ma)
            symbol_dialog(path, day, ma)

        if page == PAGES[0]:
            page_ranking(path, day, board, preset, window_label, obi_label, slip_label)
        elif page == PAGES[1]:
            page_symbol(path, day, chosen)
        else:
            page_alerts(path, day, board, None if chosen in (None, ALL_SYMBOLS) else chosen)
    except q.DatabaseUnavailable as exc:
        st.error(f"Lỗi khi đọc cơ sở dữ liệu: {exc}. Không có số liệu nào được hiển thị.")
        return
    _footer(status_caption)


main()
