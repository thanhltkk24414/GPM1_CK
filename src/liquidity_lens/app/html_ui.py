"""HTML pieces of the light dashboard (look taken from an earlier interface prototype): top bar, KPI row, ranking table, right-rail cards.

Pure functions: they take plain values or DataFrames and return HTML strings for st.html. Every text is escaped. Sparklines are SVG images
embedded as data URIs (st.html removes inline <svg> tags but keeps <img src="data:image/svg+xml;base64,...">), so nothing is fetched from the network.
"""
from __future__ import annotations

import base64
import html
import math
from dataclasses import dataclass, field
from datetime import date

import pandas as pd

from liquidity_lens import config
from liquidity_lens.app import labels, tokens

MISSING = "—"
ACCENT, ALERT, WATCH, INK = tokens.TEAL, tokens.ALERT_FG, tokens.WATCH_FG, tokens.INK          # sparkline colours of the KPI cards and the table


# ------------------------------------------------------------------------------------------------ number formats (Vietnamese: dot = thousands, comma = decimals)
def _ok(x) -> bool:
    return x is not None and not (isinstance(x, float) and math.isnan(x)) and not pd.isna(x)


def vi(x, digits: int = 0) -> str:
    if not _ok(x):
        return MISSING
    return f"{float(x):,.{digits}f}".replace(",", "#").replace(".", ",").replace("#", ".")


def ty(vnd) -> str:
    """VND to billions (tỷ), one decimal."""
    return MISSING if not _ok(vnd) else vi(float(vnd) / 1e9, 1)


def price(x) -> str:
    return MISSING if not _ok(x) else vi(round(float(x)), 0)


def kshares(x) -> str:
    """Shares in thousands (nghìn cp), one decimal, one unit for the whole column: 15.300.000 -> '15.300,0'."""
    return MISSING if not _ok(x) else vi(float(x) / 1e3, 1)


def shares(x) -> str:
    """15.300.000 -> '15,3 tr', 482.100 -> '482,1 N' (nghìn), below a thousand as it is."""
    if not _ok(x):
        return MISSING
    x = float(x)
    if x >= 1e6:
        return vi(x / 1e6, 1) + " tr"
    if x >= 1e3:
        return vi(x / 1e3, 1) + " N"
    return vi(x, 0)


def _e(x) -> str:
    return html.escape(str(x))


# ------------------------------------------------------------------------------------------------ sparklines as data-URI SVG images
DRAW_IN_STYLE = ("<style>@media (prefers-reduced-motion: no-preference){.ln{stroke-dasharray:1;stroke-dashoffset:1;animation:dr 1.1s ease-out .2s forwards}"
                 ".ar,.dt{opacity:0;animation:fi .6s ease-out .8s forwards}@keyframes dr{to{stroke-dashoffset:0}}@keyframes fi{to{opacity:1}}}</style>")


def sparkline_uri(values, color: str, w: int = 120, h: int = 36, bars: bool = False, draw: bool = False) -> str:
    """Trend line (gradient area under it, dot on the last point) or mini bars as a data URI; "" when fewer than 2 numbers can be drawn.
    draw=True: the line draws itself once (CSS inside the SVG, only under prefers-reduced-motion: no-preference); not used for bars."""
    pts = [(i, float(v)) for i, v in enumerate(values) if _ok(v)]
    if len(pts) < 2:
        return ""
    n = len(values)
    lo, hi = min(p[1] for p in pts), max(p[1] for p in pts)
    if not bars and len(pts) >= 10:                      # a few outliers must not flatten the line: draw the 2%-98% band, clip the rest
        ordered = sorted(p[1] for p in pts)
        lo, hi = ordered[int(0.02 * (len(ordered) - 1))], ordered[int(round(0.98 * (len(ordered) - 1)))]
        pts = [(i, min(max(v, lo), hi)) for i, v in pts]
    span = (hi - lo) or 1.0
    pad = 3
    x = lambda i: i / max(n - 1, 1) * w
    y = lambda v: h - pad - (v - lo) / span * (h - 2 * pad)
    if bars:
        top = max(hi, 1e-9)
        bw = w / n
        rects = "".join(
            f'<rect x="{i * bw + bw * 0.15:.1f}" y="{h - max(v, 0) / top * (h - 4):.1f}" width="{bw * 0.7:.1f}" height="{max(v, 0) / top * (h - 4):.1f}" '
            f'rx="1.5" fill="{color}" opacity="{0.35 + 0.65 * max(v, 0) / top:.2f}"/>' for i, v in pts)
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" preserveAspectRatio="none">{rects}</svg>'
    else:
        line = "".join(f'{"L" if k else "M"}{x(i):.1f} {y(v):.1f}' for k, (i, v) in enumerate(pts))
        path_len = ' pathLength="1"' if draw else ""
        area = f"{line}L{x(pts[-1][0]):.1f} {h}L{x(pts[0][0]):.1f} {h}Z"
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" preserveAspectRatio="none"><defs>'
               f'<linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{color}" stop-opacity="0.32"/>'
               f'<stop offset="100%" stop-color="{color}" stop-opacity="0"/></linearGradient></defs>{DRAW_IN_STYLE if draw else ""}'
               f'<path class="ar" d="{area}" fill="url(#g)"/>'
               f'<path class="ln" d="{line}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"{path_len}/>'
               f'<circle class="dt" cx="{x(pts[-1][0]):.1f}" cy="{y(pts[-1][1]):.1f}" r="2.2" fill="{color}"/></svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def sparkline_img(values, color: str, cls: str = "", bars: bool = False, w: int = 120, h: int = 36, draw: bool = False) -> str:
    uri = sparkline_uri(values, color, w, h, bars, draw)
    c = f"ll-spark {cls}".strip()
    return f'<img class="{_e(c)}" src="{uri}" alt="" aria-hidden="true">' if uri else f'<span class="{_e(c)} ll-spark-empty"></span>'


# ------------------------------------------------------------------------------------------------ icons as data-URI SVG images (no font, no network)
# Simple outline icons drawn for this project on a 24 x 24 grid (stroke only), embedded as <img src="data:image/svg+xml;base64,...">, because st.html drops inline <svg>.
# The colour comes from the tokens at the call site. The menu, pills and buttons use Streamlit's own :material/name: icons instead (view_logic.nav_label ...).
ICONS = {
    "coins": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v10M9.4 9.6h4.1a1.8 1.8 0 0 1 0 3.6h-3a1.8 1.8 0 0 0 0 3.6h4.3"/>',
    "bell": '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.6 2H4.4z"/><path d="M10 21a2 2 0 0 0 4 0"/>',
    "bars": '<path d="M5 20v-8M12 20V4M19 20v-5"/>',
    "spread": '<path d="M3.5 12h17M7 8l-3.5 4L7 16M17 8l3.5 4-3.5 4"/>',
    "alert": '<path d="M12 4.2 21 19.8H3z"/><path d="M12 10v4.6M12 17.2v.3"/>',
    "building": '<path d="M5 20V5h9v15M14 10h5v10M3 20h18M8.5 9h2M8.5 13h2"/>',
    "bolt": '<path d="M13 3 5 13.2h6L10 21l8-10.2h-6z"/>',
    "store": '<path d="M4 9.5 5.5 4h13L20 9.5M4 9.5V20h16V9.5M4 9.5c0 2.2 3 2.2 4 0 1 2.2 3 2.2 4 0 1 2.2 3 2.2 4 0 1 2.2 4 2.2 4 0M10 20v-5h4v5"/>',
    "watch": '<path d="M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
}


def icon_uri(name: str, color: str) -> str:
    """The icon `name` of ICONS as an SVG data URI, drawn in `color` (a token colour)."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="{color}" stroke-width="2" '
           f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def icon_img(name: str, color: str, cls: str = "") -> str:
    c = f' class="{_e(cls)}"' if cls else ""
    return f'<img{c} src="{icon_uri(name, color)}" alt="" aria-hidden="true">'


def severity_chip(sev: str, text: str) -> str:
    """The WATCH / ALERT badge with its small icon (an eye, a triangle)."""
    sev = "alert" if sev == "alert" else "watch"
    color, name = (tokens.ALERT_FG, "alert") if sev == "alert" else (tokens.WATCH_FG, "watch")
    return f'<span class="ll-chip ll-chip-{sev}">{icon_img(name, color, "ll-chip-ic")}{_e(text)}</span>'


# ------------------------------------------------------------------------------------------------ brand, top bar, page title
def logo_html() -> str:
    return ('<div class="ll-logo"><img class="ll-logo-mark" src="/app/static/logo.png" alt=""><div><div class="ll-logo-title">Liquidity Lens</div>'
            '<div class="ll-logo-sub">Giám sát thanh khoản</div></div></div>')


def topbar_html(day: date | None, level: str, label: str, last, replay: bool = False) -> str:
    """The aqua band: the session chip with the connection status and the chip with the time of the latest frame.
    A collected (historical) day gets no live dot. Only while the replay plays does the chip carry the pulsing dot and say so."""
    shown = "chưa có" if not _ok(last) else f"{last:%Y-%m-%d %H:%M:%S}"
    session = "Chưa có phiên" if day is None else f"Phiên {day:%d/%m/%Y}"
    lead = '<span class="ll-pulse"></span>Đang phát lại · ' if replay else ""
    text = label.split(" (")[0]
    head = "" if day is not None and f"{day:%d/%m/%Y}" in text else f"{_e(session)} · "          # the label of a collected day already names the session
    return (f'<div class="ll-topbar"><span class="ll-pill ll-pill-{_e(level)}">{lead}{head}<span class="ll-st">{_e(text)}</span></span>'
            f'<span class="ll-pill ll-pill-time">Cập nhật gần nhất {_e(shown)}</span></div>')


def app_header_html(goal: str, audience: str) -> str:
    """Header of every page: the product name, one line of purpose and one line of audience."""
    return (f'<div class="ll-appheader"><div class="ll-appname">Liquidity Lens</div>'
            f'<p><b>Mục tiêu.</b> {_e(goal)}</p><p><b>Đối tượng.</b> {_e(audience)}</p></div>')


def page_title_html(title: str, sub: str = "") -> str:
    return f'<div class="ll-pagehead"><h1 class="ll-h1">{_e(title)}</h1><p class="ll-lead">{_e(sub)}</p></div>'


# ------------------------------------------------------------------------------------------------ KPI row
@dataclass
class KpiSpec:
    label: str
    value: str
    unit: str
    chips: list[str]
    color: str
    series: list = field(default_factory=list)
    bars: bool = False
    hero: bool = False
    progress: float | None = None
    icon: str = ""                      # a key of ICONS: the round chip in the corner of the card


def kpi_row_html(cards: list[KpiSpec], animate: bool = True) -> str:
    """animate: the sparklines draw themselves (CSS inside the SVG, only under prefers-reduced-motion: no-preference); the page passes True on the first view of a session only."""
    out = ['<div class="ll-kpi-row">']
    for c in cards:
        chips = "".join(f'<span class="ll-chip">{_e(x)}</span>' for x in c.chips)
        progress = (f'<div class="ll-progress"><span style="width:{max(0.0, min(c.progress, 1.0)) * 100:.0f}%"></span></div>' if c.progress is not None else "")
        icon_chip = f'<span class="ll-k-icon">{icon_img(c.icon, tokens.TEAL_TEXT)}</span>' if c.icon in ICONS else ""
        out.append(
            f'<div class="ll-kpi{" ll-kpi-hero" if c.hero else ""}">{icon_chip}<div class="ll-k-label">{_e(c.label)}</div>'
            f'<div class="ll-k-value"><span>{_e(c.value)}</span><small>{_e(c.unit)}</small></div>'
            f'<div class="ll-chips">{chips}</div>{progress}<div class="ll-k-spark">{sparkline_img(c.series, c.color, bars=c.bars, w=140, h=44, draw=animate and not c.bars)}</div></div>')
    out.append("</div>")
    return "".join(out)


def ranking_kpi_specs(ranking: pd.DataFrame, timeline: pd.DataFrame, n_alerts: int, n_alert_symbols: int, n_alert_level: int,
                      trade_value, n_traded: int, threshold_label: str = labels.THRESHOLD_PROVISIONAL) -> list[KpiSpec]:
    """The four cards of the ranking page, from the ranking, the minute timeline and the alert counts. Numbers are not changed, only formatted."""
    by_board = {b: ranking[ranking["board"] == b] for b in config.BOARDS}
    total_volume = float(ranking["volume_total"].sum()) if not ranking.empty else 0.0
    hose_share = (float(by_board["HOSE"]["volume_total"].sum()) / total_volume) if total_volume else 0.0
    vol_chips = [f"{b} {vi(100 * float(d['volume_total'].sum()) / total_volume, 0)}%" for b, d in by_board.items() if total_volume and not d.empty]
    spread_chips = [f"{b} {vi(d['spread_bps_median'].median(), 1)}" for b, d in by_board.items() if not d.empty and d["spread_bps_median"].notna().any()]
    spread = ranking["spread_bps_median"].median() if not ranking.empty else None
    cum_volume = timeline["volume"].cumsum().tolist() if not timeline.empty else []
    return [
        KpiSpec("GTGD khớp trong ngày (gồm ATO/ATC)", ty(trade_value), "tỷ", [f"{vi(n_traded)} mã có giao dịch"], ACCENT, cum_volume, icon="coins"),
        KpiSpec("Mã có cảnh báo thống kê", vi(n_alert_symbols), "mã", [threshold_label, f"{vi(n_alert_level)} cảnh báo mức ALERT"], ALERT,
                timeline["n_alerts"].tolist() if not timeline.empty else [], bars=True, icon="bell"),
        KpiSpec("Khối lượng khớp liên tục", vi(total_volume / 1e6, 1), "triệu cp", vol_chips, INK,
                timeline["volume"].tolist() if not timeline.empty else [], hero=True, progress=hose_share, icon="bars"),
        KpiSpec("Spread trung vị", vi(spread, 1), "bps", spread_chips, WATCH,
                [float(x) for x in timeline["spread_median"].dropna()] if not timeline.empty else [], icon="spread"),
    ]


# ------------------------------------------------------------------------------------------------ ranking table
def _slip_cell(median, depth_pct) -> str:
    """The median slippage (bps), or "không đủ độ sâu" when fewer than config.SLIPPAGE_MIN_DEPTH_SHARE_PCT percent of the minutes had enough depth."""
    if not _ok(median) or not _ok(depth_pct) or depth_pct < config.SLIPPAGE_MIN_DEPTH_SHARE_PCT:
        return "không đủ độ sâu"
    return vi(median, 1)


def rank_table_html(rows: pd.DataFrame) -> str:
    """The ranking as an HTML table: rank badge, symbol and board, last price, volume, traded value, spread, depth, buy slippage, spread trend."""
    if rows is None or rows.empty:
        return '<div class="ll-empty">Không có mã nào khớp bộ lọc.</div>'
    head = (f"<thead><tr><th>Mã · Sàn</th><th class=\"r\">Giá cuối</th><th class=\"r\">KL khớp (nghìn cp)</th><th class=\"r\">GTGD (tỷ)</th><th class=\"r\">Spread</th><th class=\"r\">Spread (số bước giá)</th>"
            f"<th class=\"r\">Độ sâu 3 mức (tỷ đồng)</th><th class=\"r\">Slippage mua 1 tỷ (trung vị, bps)</th><th class=\"r\">Slippage mua 100tr (trung vị, bps)</th><th class=\"r\">% phút đủ độ sâu 1 tỷ</th><th>Xu hướng spread (30 phút)</th></tr></thead>")
    body = []
    for r in rows.itertuples():
        depth = getattr(r, "depth_vnd3_median", None)
        ticks = getattr(r, "spread_ticks_median", None)
        board = _e(r.board)
        body.append(
            f'<tr><td><span class="ll-rank ll-rank-{board}">#{_e(r.rank)}</span><span class="ll-sym-cell"><b>{_e(r.symbol)}</b><small>{board}</small></span></td>'
            f'<td class="r">{price(r.last_price)}</td><td class="r">{kshares(r.volume_total)}</td><td class="r">{ty(r.trade_value)}</td>'
            f'<td class="r"><b>{vi(r.spread_bps_median, 1)}</b><small> bps</small></td><td class="r">{vi(ticks, 1) if _ok(ticks) else MISSING}</td><td class="r">{vi(float(depth) / 1e9, 2) if _ok(depth) else MISSING}</td>'
            f'<td class="r">{_slip_cell(getattr(r, "slip_buy_1b_median", None), getattr(r, "depth_ok_1b_pct", None))}</td>'
            f'<td class="r">{_slip_cell(getattr(r, "slip_buy_100m_median", None), getattr(r, "depth_ok_100m_pct", None))}</td>'
            f'<td class="r">{vi(getattr(r, "depth_ok_1b_pct", None), 1) + "%" if _ok(getattr(r, "depth_ok_1b_pct", None)) else MISSING}</td><td>{sparkline_img(r.spread_trend, ACCENT, w=110, h=30)}</td></tr>')
    return f'<div class="ll-table-wrap"><table class="ll-table">{head}<tbody>{"".join(body)}</tbody></table></div>'


# ------------------------------------------------------------------------------------------------ ranking page, second look
BOARD_ICON = {"HOSE": "building", "HNX": "bolt", "UPCOM": "store"}


def _enter(enter: bool) -> str:
    """`ll-enter` switches the one-time entrance effects on (the page passes True on the first view of a session only, so a filter change never replays them)."""
    return " ll-enter" if enter else ""


def hero_html(day: date, sub: str, enter: bool = False) -> str:
    """Large light title with the session date, one sentence under it."""
    return (f'<header class="ll-hero{_enter(enter)}"><span class="ll-eyebrow">Xếp hạng thanh khoản</span>'
            f'<h1>Thanh khoản phiên <b>{day:%d/%m/%Y}</b></h1><p>{_e(sub)}</p></header>')


def best_cards_html(table: pd.DataFrame, enter: bool = False, n: int = 4) -> str:
    """The first `n` rows of the displayed table as pastel cards: symbol, board, spread, buy slippage of 1 billion (an estimate) and the last price.
    The colour follows the BOARD only, never a judgement. The order is the order of the table (the chosen sort); nothing is recomputed."""
    if table is None or table.empty:
        return ""
    cards = []
    for i, r in enumerate(table.head(n).itertuples(), 1):
        board = _e(r.board)
        slip = _slip_cell(getattr(r, "slip_buy_1b_median", None), getattr(r, "depth_ok_1b_pct", None))
        slip_txt = f"{slip}<small> bps</small>" if _ok(getattr(r, "slip_buy_1b_median", None)) and slip != "không đủ độ sâu" else slip
        cards.append(
            f'<article class="ll-best ll-best-{board}" style="--i:{i}"><div class="ll-best-top"><span class="ll-best-board">{icon_img(BOARD_ICON.get(str(r.board), "building"), tokens.INK)}{board}</span>'
            f'<span class="ll-best-rank">#{i}</span></div><h3 class="ll-best-sym">{_e(r.symbol)}</h3>'
            f'<dl class="ll-best-dl"><div><dt>Spread</dt><dd>{vi(r.spread_bps_median, 1)}<small> bps</small></dd></div>'
            f'<div><dt>Slippage mua 1 tỷ <em>(ước lượng)</em></dt><dd>{slip_txt}</dd></div>'
            f'<div><dt>Giá cuối</dt><dd>{price(getattr(r, "last_price", None))}</dd></div></dl></article>')
    return f'<div class="ll-best-grid{_enter(enter)}">{"".join(cards)}</div>'


SESSION_BUCKETS = [f"{h:02d}:{m:02d}" for h in range(9, 15) for m in (0, 30)]


def alert_buckets(episodes: pd.DataFrame) -> pd.DataFrame:
    """Alert episodes per 30 minutes of the session (09:00 to 15:00, by the start minute), split by board: columns HOSE, HNX, UPCOM, total. Counts only."""
    out = pd.DataFrame(0, index=SESSION_BUCKETS, columns=list(config.BOARDS))
    if episodes is not None and not episodes.empty:
        for r in episodes.itertuples():
            label = f"{r.start.hour:02d}:{0 if r.start.minute < 30 else 30:02d}"
            if label in out.index and r.board in out.columns:
                out.loc[label, r.board] += 1
    out["total"] = out.sum(axis=1)
    return out


def alert_chart_card_html(episodes: pd.DataFrame, enter: bool = False, height_px: int = 150, threshold_label: str = labels.THRESHOLD_PROVISIONAL) -> str:
    """Stacked bars of alert episodes per 30 minutes (stack = board); the tallest column is outlined and labelled. A count of statistical alerts, not a signal."""
    head = (f'<div class="ll-rail-head"><h3>Đợt cảnh báo theo 30 phút</h3><span class="ll-chip ll-chip-warn">{_e(threshold_label)}</span></div>')
    b = alert_buckets(episodes)
    peak = int(b["total"].max())
    if not peak:
        return f'<div class="ll-rail-card">{head}<div class="ll-empty">Chưa có cảnh báo.</div></div>'
    top = b["total"].idxmax()
    cols = []
    for i, (label, r) in enumerate(b.iterrows()):
        is_top = label == top
        segs = "".join(f'<span class="ll-seg ll-seg-{bd}" style="height:{height_px * int(r[bd]) / peak:.1f}px"></span>' for bd in config.BOARDS if int(r[bd]))
        tag = f'<span class="ll-peak">{int(r["total"])}</span>' if is_top else ""
        tick = label if label.endswith(":00") and int(label[:2]) % 2 == 1 else ""
        cols.append(f'<div class="ll-col{" is-top" if is_top else ""}" style="--i:{i}"><div class="ll-stack" style="height:{height_px}px">{tag}'
                    f'<div class="ll-stack-in">{segs}</div></div><span class="ll-tick">{tick}</span></div>')
    end = f"{int(top[:2]):02d}:30" if top.endswith(":00") else f"{int(top[:2]) + 1:02d}:00"
    legend = "".join(f'<span class="ll-lg"><i class="ll-dot ll-seg-{bd}"></i>{bd}</span>' for bd in config.BOARDS)
    return (f'<div class="ll-rail-card ll-chart-card{_enter(enter)}">{head}<p class="ll-rail-sub"><b>{vi(int(b["total"].sum()))}</b> đợt trong phiên; cột cao nhất: {top}–{end} ({peak} đợt).</p>'
            f'<div class="ll-chart" role="img" aria-label="Số đợt cảnh báo theo 30 phút, chồng theo sàn">{"".join(cols)}</div><div class="ll-legend">{legend}</div></div>')


# ------------------------------------------------------------------------------------------------ replay table (HTML, with motion)
def replay_snapshot(table: pd.DataFrame) -> dict:
    """What the next replay draw compares with: {symbol: (cumulative volume, cumulative alerts)} of the minute just drawn."""
    return {"rows": {r.symbol: (int(r.volume_cum), int(r.alerts_cum)) for r in table.itertuples()}} if table is not None and not table.empty else {"rows": {}}


def _num(x, digits: int) -> str:
    return MISSING if not _ok(x) else f"{float(x):.{digits}f}"


def replay_table_html(table: pd.DataFrame, prev: dict | None, day_totals: pd.Series | None = None) -> str:
    """The symbols at the replayed minute as an HTML table. With `prev` (replay_snapshot of the previous minute) the changes are marked for CSS motion: the
    cumulative-volume cell flashes (ll-chg-up) when the volume rose, the alert cell flashes and the row gets an accent (ll-chg-alert / ll-row-alert) when the alert
    count rose, a symbol that was not there before fades in (ll-row-new), and the volume bar grows from its old length to the new one (--from, --to).
    `day_totals` (full-day volume per symbol, from the stored bars): the bar is then the share of the symbol's OWN day volume, with the percentage written next to
    the number, and it is full (ll-vbar-full) only when the day total is reached; without it the bar is scaled to the biggest row of the table. No previous minute
    (first draw, a jump, a seek): nothing is marked. The numbers are the ones of view_logic.replay_table, only formatted."""
    if table is None or table.empty:
        return '<div class="ll-empty">Chưa có mã nào có thanh phút đến thời điểm này.</div>'
    old = None if prev is None else prev.get("rows", {})
    top = float(table["volume_cum"].max()) or 1.0
    totals = None if day_totals is None else {k: float(x) for k, x in day_totals.items()}
    vol_note = "<small> (% khối lượng cả ngày)</small>" if totals is not None else ""
    head = (f"<thead><tr><th>Mã</th><th>Sàn</th><th class=\"r\">Spread (bps)</th><th class=\"r\">Mất cân bằng (OBI3)</th><th class=\"r\">KL phút</th>"
            f"<th>KL lũy kế{vol_note}</th><th class=\"r\">Cảnh báo lũy kế</th><th class=\"r\">Cảnh báo 5 phút gần nhất</th><th>Thanh cuối</th></tr></thead>")
    body = []
    for r in table.itertuples():
        before = None if old is None else old.get(r.symbol)
        new_row = old is not None and before is None
        vol_up = before is not None and int(r.volume_cum) > before[0]
        alert_up = before is not None and int(r.alerts_cum) > before[1]
        scale = totals.get(r.symbol) if totals is not None else None
        scale = scale if scale and scale > 0 else top                                        # no day total for this symbol: the old scale
        has_total = totals is not None and bool(totals.get(r.symbol))
        to = min(int(r.volume_cum) / scale, 1.0)
        frm = to if old is None else (0.0 if new_row else min(before[0] / scale, to))
        pct = f'<span class="ll-vpct">{vi(100 * to)}%</span>' if has_total else ""
        full = " ll-vbar-full" if has_total and int(r.volume_cum) >= scale else ""
        row_cls = " ".join(c for c, on in (("ll-row-new", new_row), ("ll-row-alert", alert_up)) if on)
        vol_chg = " ll-chg ll-chg-up" if vol_up else ""
        al_chg = " ll-chg ll-chg-alert" if alert_up else ""
        body.append(
            f'<tr class="{row_cls}"><td><b>{_e(r.symbol)}</b></td><td>{_e(r.board)}</td><td class="r">{_num(r.spread_bps, 1)}</td><td class="r">{_num(r.obi3, 2)}</td>'
            f'<td class="r">{vi(r.volume_minute)}</td>'
            f'<td class="ll-vol{vol_chg}"><span class="ll-vbar-wrap"><span class="ll-vbar{full}" style="--from:{frm:.3f};--to:{to:.3f}"></span></span><span class="ll-vnum">{vi(r.volume_cum)}</span>{pct}</td>'
            f'<td class="r{al_chg}">{vi(r.alerts_cum)}</td><td class="r">{vi(r.alerts_recent)}</td><td>{_e(r.last_bar)}</td></tr>')
    return f'<div class="ll-table-wrap ll-replay-wrap"><table class="ll-table ll-replay-table">{head}<tbody>{"".join(body)}</tbody></table></div>'


# ------------------------------------------------------------------------------------------------ right rail
_METRIC_SENTENCE = {
    "spread_bps": ("Spread nới rộng bất thường", "Spread thu hẹp bất thường"),
    "volume": ("Khối lượng tăng bất thường", "Khối lượng giảm bất thường"),
    "obi3": ("Mất cân bằng sổ lệnh lệch mạnh", "Mất cân bằng sổ lệnh lệch mạnh"),
}


def alert_card_html(episodes: pd.DataFrame, upto=None, limit: int = 8, threshold_label: str = labels.THRESHOLD_PROVISIONAL) -> str:
    """"Đợt cảnh báo nổi bật": the newest alert episodes, each with a level chip and a sentence."""
    from liquidity_lens.app import view_logic as v          # alert_feed_episodes lives with the other pure view logic

    rows = v.alert_feed_episodes(episodes, upto, limit)
    head = f'<div class="ll-rail-head"><h3>Đợt cảnh báo nổi bật</h3><span class="ll-chip ll-chip-warn">{_e(threshold_label)}</span></div>'
    if rows is None or rows.empty:
        return f'<div class="ll-rail-card ll-alerts">{head}<div class="ll-empty">Chưa có cảnh báo.</div></div>'
    items = []
    for r in rows.itertuples():
        pos, neg = _METRIC_SENTENCE.get(str(r.metric), (str(r.metric), str(r.metric)))
        z = f"{r.peak_z:+.1f}".replace(".", ",")
        start, end = f"{r.start:%H:%M}", f"{r.end:%H:%M}"
        when = f"lúc {start}" if start == end else f"{start} đến {end}"
        sev = "alert" if r.peak_severity == "ALERT" else "watch"
        items.append(
            f'<div class="ll-alert-item"><div class="ll-alert-top"><b>{_e(r.symbol)}</b><span class="ll-alert-board">{_e(r.board)}</span>'
            f'{severity_chip(sev, r.peak_severity)}</div>'
            f'<p>{_e(pos if r.peak_z >= 0 else neg)}: z = {z}, {when} ({_e(r.n_alerts)} cảnh báo)</p></div>')
    return f'<div class="ll-rail-card ll-alerts">{head}{"".join(items)}</div>'


def board_value_rows(summary: pd.DataFrame) -> list[tuple[str, int, float]]:
    """(board, symbols with trades, traded value in VND) in the order of config.BOARDS, from queries.trade_summary."""
    out = []
    for b in config.BOARDS:
        d = summary[summary["board"] == b] if summary is not None and not summary.empty else summary
        out.append((b, 0 if d is None or d.empty else int(len(d)), 0 if d is None or d.empty else float(d["trade_value"].sum())))
    return out


def board_value_card_html(summary: pd.DataFrame) -> str:
    rows = board_value_rows(summary)
    total = sum(r[2] for r in rows)
    head = ('<div class="ll-rail-head"><h3>GTGD theo sàn</h3></div><p class="ll-rail-sub">(tổng của các mã thu được, gồm ATO/ATC)</p>')
    if not total:
        return f'<div class="ll-rail-card">{head}<div class="ll-empty">Chưa có dữ liệu khớp lệnh.</div></div>'
    lines = []
    for b, n, value in rows:
        share = 100 * value / total
        lines.append(f'<div class="ll-bv"><div class="ll-bv-top"><span><b>{_e(b)}</b> · {vi(n)} mã</span><span>{ty(value)} tỷ · {vi(share, 1)}%</span></div>'
                     f'<div class="ll-bar"><span class="ll-bar-{_e(b)}" style="width:{share:.1f}%"></span></div></div>')
    return f'<div class="ll-rail-card">{head}{"".join(lines)}</div>'


def note_card_html(text: str) -> str:
    return f'<div class="ll-rail-card ll-note"><p>{_e(text)}</p></div>'
