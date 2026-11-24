"""Static prototype of the redesigned ranking page: docs/ui-prototype/ranking_v2.html (STEP 1, the app is not changed).

The numbers are REAL: they are read from the main database opened read-only (queries.connect_ro, mode=ro) for one day (default 2026-11-23) with the same
queries and the same default filters as the Streamlit page (sort: median buy slippage of 1 billion, minimum traded value 1 billion; symbols whose share of
minutes with enough depth is under config.SLIPPAGE_MIN_DEPTH_SHARE_PCT go last). Nothing is written to the database.

Run:  PYTHONPATH=src python docs/ui-prototype/build_ranking_v2.py [--db PATH] [--day YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import base64
import html as _html
import re
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from liquidity_lens import config                                    # noqa: E402
from liquidity_lens.app import html_ui, queries as q, tokens          # noqa: E402
from liquidity_lens.app import view_logic as v                        # noqa: E402

APP = ROOT / "src" / "liquidity_lens" / "app"
OUT = Path(__file__).with_name("ranking_v2.html")
e = _html.escape

# ---------------------------------------------------------------------------------- icons (stroke only, 24 x 24, drawn for this project; data URIs, no font, no network)
ICON = {
    "grid": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.6"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.6"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.6"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.6"/>',
    "building": '<path d="M5 20V5h9v15M14 10h5v10M3 20h18M8.5 9h2M8.5 13h2"/>',
    "bolt": '<path d="M13 3 5 13.2h6L10 21l8-10.2h-6z"/>',
    "store": '<path d="M4 9.5 5.5 4h13L20 9.5M4 9.5V20h16V9.5M4 9.5c0 2.2 3 2.2 4 0 1 2.2 3 2.2 4 0 1 2.2 3 2.2 4 0 1 2.2 4 2.2 4 0M10 20v-5h4v5"/>',
    "compress": '<path d="M12 3.5v5.5m0 0-2.4-2.4M12 9l2.4-2.4M12 20.5V15m0 0-2.4 2.4M12 15l2.4 2.4M3.5 12h17"/>',
    "layers": '<path d="M12 3.5 3.5 8.2 12 13l8.5-4.8z"/><path d="M3.5 12.6 12 17.4l8.5-4.8"/>',
    "trend": '<path d="M3.5 17 9 11.5l4 4L20.5 8M15.5 8h5v5"/>',
    "bars": '<path d="M5 20v-8M12 20V4M19 20v-5"/>',
    "coins": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v10M9.4 9.6h4.1a1.8 1.8 0 0 1 0 3.6h-3a1.8 1.8 0 0 0 0 3.6h4.3"/>',
    "bell": '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.6 2H4.4z"/><path d="M10 21a2 2 0 0 0 4 0"/>',
    "spread": '<path d="M3.5 12h17M7 8l-3.5 4L7 16M17 8l3.5 4-3.5 4"/>',
    "eye": '<path d="M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
    "tri": '<path d="M12 4.2 21 19.8H3z"/><path d="M12 10v4.6M12 17.2v.3"/>',
    "rank": '<path d="M5 20V9M12 20V4M19 20v-7"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
    "check": '<path d="M4 12.5 9.5 18 20 6.5"/>',
    "doc": '<path d="M6 3.5h8l4 4V20.5H6z"/><path d="M14 3.5v4h4M9 12h6M9 16h6"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14-4.5L4 9M4 4v5h5M4 13a8 8 0 0 0 14 4.5L20 15M20 20v-5h-5"/>',
}


_COLOR = {"var(--ink)": tokens.INK, "var(--teal-text)": tokens.TEAL_TEXT, "alert": tokens.ALERT_FG, "watch": tokens.WATCH_FG}      # a standalone SVG image cannot read CSS variables


def icon(name: str, color: str, cls: str = "") -> str:
    color = _COLOR.get(color, color)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="{color}" stroke-width="1.9" '
           f'stroke-linecap="round" stroke-linejoin="round">{ICON[name]}</svg>')
    uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    return f'<img class="ic {cls}" src="{uri}" alt="" aria-hidden="true">'


BOARD_ICON = {"Tất cả": "grid", "HOSE": "building", "HNX": "bolt", "UPCOM": "store"}
PRESET_ICON = {"all": "grid", "tight": "compress", "deep": "layers", "volup": "trend", "bars": "bars"}
NAV = [("Xếp hạng thanh khoản", "rank"), ("Chi tiết mã", "search"), ("Cảnh báo", "bell"), ("Kiểm chứng dữ liệu", "check"), ("Phương pháp & giới hạn", "doc")]


# ---------------------------------------------------------------------------------- data (read only)
def load(db: str, day: date) -> dict:
    conn = q.connect_ro(db)
    try:
        status = q.data_status(conn, now=datetime.now(config.TZ))
        ranking = q.liquidity_ranking(conn, day)
        trends = q.liquidity_trends(conn, day)
        trades = q.trade_summary(conn, day)
        timeline = q.market_timeline(conn, day)
        alerts = q.alerts_list(conn, day)
        episodes = q.alert_episodes(conn, day)
    finally:
        conn.close()
    return dict(status=status, ranking=ranking, trends=trends, trades=trades, timeline=timeline, alerts=alerts, episodes=episodes)


def page_table(d: dict) -> pd.DataFrame:
    """The table of the page with its default filters and default order."""
    t = d["ranking"].merge(d["trends"], on="symbol", how="left").merge(d["trades"][["symbol", "last_price", "trade_value"]], on="symbol", how="left")
    t = v.filter_min_trade_value(t, v.DEFAULT_MIN_TRADE_VALUE_TY)
    return v.with_display_rank(v.sort_table(t, v.SORT_OPTIONS[0]))


def buckets(episodes: pd.DataFrame) -> pd.DataFrame:
    """Alert episodes per 30 minutes of the continuous session (by the start minute), split by board. Columns: bucket label, HOSE, HNX, UPCOM, total."""
    labels = [f"{h:02d}:{m:02d}" for h in range(9, 15) for m in (0, 30)]
    out = pd.DataFrame(0, index=labels, columns=list(config.BOARDS))
    if episodes is not None and not episodes.empty:
        for r in episodes.itertuples():
            hh, mm = r.start.hour, r.start.minute
            label = f"{hh:02d}:{0 if mm < 30 else 30:02d}"
            if label in out.index and r.board in out.columns:
                out.loc[label, r.board] += 1
    out["total"] = out.sum(axis=1)
    return out


# ---------------------------------------------------------------------------------- html pieces
def best_cards(table: pd.DataFrame, n: int = 4) -> str:
    cards = []
    for i, r in enumerate(table.head(n).itertuples(), 1):
        slip = html_ui._slip_cell(getattr(r, "slip_buy_1b_median", None), getattr(r, "depth_ok_1b_pct", None))
        slip_txt = f'{slip}<small> bps</small>' if slip != "không đủ độ sâu" else "không đủ độ sâu"
        cards.append(
            f'<article class="best b-{e(r.board)}" style="--i:{i}"><div class="best-top"><span class="best-board">{icon(BOARD_ICON[r.board], "var(--ink)")}{e(r.board)}</span>'
            f'<span class="best-rank">#{i}</span></div>'
            f'<h3 class="best-sym">{e(r.symbol)}</h3>'
            f'<dl class="best-dl"><div><dt>Spread</dt><dd>{html_ui.vi(r.spread_bps_median, 1)}<small> bps</small></dd></div>'
            f'<div><dt>Slippage mua 1 tỷ <em>(ước lượng)</em></dt><dd>{slip_txt}</dd></div>'
            f'<div><dt>Giá cuối</dt><dd>{html_ui.price(r.last_price)}</dd></div></dl></article>')
    return "".join(cards)


def stacked_chart(b: pd.DataFrame) -> str:
    peak = int(b["total"].max()) or 1
    top = b["total"].idxmax()
    H = 150
    cols = []
    for i, (label, r) in enumerate(b.iterrows()):
        is_top = label == top and r["total"] > 0
        segs = "".join(f'<span class="seg s-{bd}" style="height:{H * int(r[bd]) / peak:.1f}px"></span>' for bd in config.BOARDS if int(r[bd]))
        tag = f'<span class="peak-tag">{int(r["total"])}</span>' if is_top else ""
        show = label if label.endswith(":00") and int(label[:2]) % 2 == 1 else ""
        cols.append(f'<div class="col{" is-top" if is_top else ""}" style="--i:{i}"><div class="stack" style="height:{H}px">{tag}<div class="stack-in">{segs}</div></div><span class="tick">{show}</span></div>')
    return f'<div class="chart" role="img" aria-label="Số đợt cảnh báo theo 30 phút">{"".join(cols)}</div>'


def latest_alerts(ep: pd.DataFrame, n: int = 4) -> str:
    if ep is None or ep.empty:
        return '<div class="ll-empty">Chưa có cảnh báo.</div>'
    rows = ep.sort_values(["end", "symbol"], ascending=[False, True]).head(n)
    out = []
    for r in rows.itertuples():
        pos, neg = html_ui._METRIC_SENTENCE.get(str(r.metric), (str(r.metric),) * 2)
        sev = "alert" if r.peak_severity == "ALERT" else "watch"
        z = f"{r.peak_z:+.1f}".replace(".", ",")
        when = f"{r.start:%H:%M}" if r.start == r.end else f"{r.start:%H:%M}–{r.end:%H:%M}"
        out.append(f'<div class="al"><span class="al-ic al-{sev}">{icon("tri" if sev == "alert" else "eye", sev)}</span>'
                   f'<div class="al-body"><div class="al-top"><b>{e(r.symbol)}</b><span class="al-board">{e(r.board)}</span><span class="chip chip-{sev}">{e(r.peak_severity)}</span></div>'
                   f'<p>{e(pos if r.peak_z >= 0 else neg)} · z = {z} · {when}</p></div></div>')
    return "".join(out)


def pills(items: list[tuple[str, str, str]], selected: int) -> str:
    return "".join(f'<span class="pill{" on" if i == selected else ""}">{icon(ic, "#FFFFFF" if i == selected else "var(--ink)")}{e(lab)}</span>' for i, (lab, ic, _) in enumerate(items))


def build(db: str, day: date) -> str:
    d = load(db, day)
    table = page_table(d)
    cs = v.connection_status(d["status"], datetime.now(config.TZ), day=day)
    last = d["status"].iloc[0]["last_received_at"]
    topbar = html_ui.topbar_html(day, cs.level, cs.label, None if pd.isna(last) else last)
    ranking, timeline, alerts, trades, ep = d["ranking"], d["timeline"], d["alerts"], d["trades"], d["episodes"]
    kpis = html_ui.ranking_kpi_specs(ranking, timeline, len(alerts), int(alerts["symbol"].nunique()) if not alerts.empty else 0,
                                     int((alerts["severity"] == "ALERT").sum()) if not alerts.empty else 0,
                                     float(trades["trade_value"].sum()), len(trades))
    ICONS_KPI = ["coins", "bell", "bars", "spread"]
    # prototype only: one icon chip per card, in order (the app step adds it to html_ui.KpiSpec)
    parts = html_ui.kpi_row_html(kpis, animate=False).split('<div class="ll-k-label">')
    kpi_html = parts[0] + "".join(f'<span class="ll-k-icon">{icon(ICONS_KPI[i], "var(--teal-text)")}</span><div class="ll-k-label">{p}' for i, p in enumerate(parts[1:]))
    b = buckets(ep)
    peak_label = b["total"].idxmax()
    end_label = f"{int(peak_label[:2]):02d}:{int(peak_label[3:]) + 30:02d}" if peak_label.endswith(":00") else f"{int(peak_label[:2]) + 1:02d}:00"
    summary_trades = trades
    css = (APP / "static" / "style.css").read_text(encoding="utf-8").replace("/app/static/fonts/", "../../src/liquidity_lens/app/static/fonts/")
    boards_pills = pills([(x, BOARD_ICON[x], x) for x in v.BOARD_FILTERS], 0)
    preset_pills = pills([(v.PRESET_LABELS[k], PRESET_ICON[k], k) for k in v.PRESET_LABELS], 0)
    nav = "".join(f'<div class="nav{" on" if i == 0 else ""}">{icon(ic, "var(--ink)")}<span>{e(name)}</span></div>' for i, (name, ic) in enumerate(NAV))
    rank_html = html_ui.rank_table_html(table.head(10))
    legend = "".join(f'<span class="lg"><i class="dot s-{bd}"></i>{bd}</span>' for bd in config.BOARDS)
    total_alerts = int(b["total"].sum())
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Liquidity Lens, trang Xếp hạng: prototype v2</title><style>{css}</style><style>{V2_CSS}</style></head><body>
<div class="proto-note">PROTOTYPE TĨNH (bước 1). Số liệu thật đọc từ DB chính (chỉ đọc) cho phiên {day:%d/%m/%Y}; chưa cài vào Streamlit.</div>
<div class="shell"><aside class="side">
 <div class="ll-logo"><img class="ll-logo-mark" src="../../src/liquidity_lens/app/static/logo.png" alt=""><div><div class="ll-logo-title">Liquidity Lens</div><div class="ll-logo-sub">Giám sát thanh khoản</div></div></div>
 {nav}
 <div class="side-btn">{icon("refresh", "var(--ink)")}Làm mới dữ liệu</div>
</aside>
<main class="main">
 {topbar}
 <header class="hero"><h1>Thanh khoản phiên <b>{day:%d/%m/%Y}</b></h1>
 <p>Chỉ báo mô tả từ sổ lệnh 3 mức giá và khớp lệnh thu từ SSI FastConnect, xếp theo slippage mua 1 tỷ (ước lượng). Không dự báo giá, không khuyến nghị.</p></header>
 <section class="filters"><div class="frow"><span class="flabel">Sàn</span><div class="pills">{boards_pills}</div></div>
 <div class="frow"><span class="flabel">Bộ lọc nhanh</span><div class="pills">{preset_pills}</div></div></section>
 <section><div class="sec-head"><h2>Thanh khoản tốt nhất</h2><span class="sec-sub">4 mã đầu bảng theo slippage mua 1 tỷ (ước lượng), GTGD từ {v.DEFAULT_MIN_TRADE_VALUE_TY:g} tỷ. Màu thẻ chỉ theo sàn, không đánh giá tốt hay xấu.</span></div>
 <div class="best-grid">{best_cards(table)}</div></section>
 <section>{kpi_html}</section>
 <section><div class="sec-head"><h2>Xếp hạng thanh khoản</h2><span class="sec-sub">10 dòng đầu của {len(table):,} mã sau bộ lọc (bảng hiện có, không đổi nội dung).</span></div>{rank_html}</section>
</main>
<aside class="rail">
 <div class="rail-card"><div class="rail-head"><h3>Đợt cảnh báo theo 30 phút</h3><span class="ll-chip ll-chip-warn">ngưỡng tạm thời</span></div>
  <p class="rail-sub"><b>{total_alerts}</b> đợt trong phiên; cột cao nhất: {peak_label}–{end_label} ({int(b["total"].max())} đợt).</p>
  {stacked_chart(b)}<div class="legend">{legend}</div></div>
 <div class="rail-card"><div class="rail-head"><h3>Cảnh báo mới nhất</h3><span class="chip chip-watch2">thống kê, không dự báo</span></div>{latest_alerts(ep)}</div>
 {html_ui.board_value_card_html(summary_trades)}
 {html_ui.note_card_html("Công cụ phân tích học thuật, không phải khuyến nghị đầu tư. OBI và z-score là chỉ báo mô tả, không dự báo giá; cảnh báo chỉ là bất thường thống kê so với chính mã đó.")}
</aside></div></body></html>"""


V2_CSS = r"""
/* ===== v2 prototype: beige frame, large light title, pills with icons, pastel cards by board, rounded rail ===== */
:root { --r-xl: 30px; --r-lg: 24px; --bar-hose: color-mix(in srgb, var(--aqua) 78%, #fff); --bar-hnx: color-mix(in srgb, var(--alert-fg) 34%, var(--alert-bg)); --bar-upcom: color-mix(in srgb, var(--watch-fg) 34%, var(--watch-bg)); }
body { margin: 0; background: var(--sand); font-family: "Plus Jakarta Sans", system-ui, "Segoe UI", sans-serif; color: var(--ink); }
.proto-note { background: var(--ink); color: #fff; font-size: 12px; padding: 6px 16px; text-align: center; letter-spacing: .2px; }
.shell { display: grid; grid-template-columns: 256px minmax(0, 1fr) 372px; gap: 22px; padding: 22px; max-width: 1640px; margin: 0 auto; align-items: start; }
.ic { width: 20px; height: 20px; flex: none; display: block; }
.side { position: sticky; top: 14px; background: var(--side-bg); border-radius: var(--r-xl); padding: 18px 14px 20px; border: 1px solid var(--side-line); }
.nav { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: 16px; font-size: .95rem; font-weight: 600; margin-bottom: 6px; }
.nav.on { background: var(--ink); color: #fff; box-shadow: var(--shadow); } .nav.on .ic { filter: invert(1); }
.side-btn { display: flex; gap: 10px; align-items: center; margin-top: 16px; padding: 11px 14px; border: 1px solid var(--teal); border-radius: 14px; background: var(--card); font-size: .9rem; font-weight: 600; }
.main { min-width: 0; }
.main .ll-topbar { margin-bottom: 26px; border-radius: 999px; }
.hero { margin: 0 0 26px; }
.hero h1 { font-size: clamp(2.4rem, 4.2vw, 3.6rem); line-height: 1.08; font-weight: 300; letter-spacing: -1.6px; margin: 0; }
.hero h1 b { font-weight: 800; letter-spacing: -2px; }
.hero p { max-width: 62ch; margin: 14px 0 0; color: var(--muted); font-size: 1.02rem; line-height: 1.6; }
.filters { margin: 0 0 30px; display: grid; gap: 14px; }
.frow { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
.flabel { min-width: 104px; font-size: .86rem; font-weight: 700; color: var(--muted); letter-spacing: .3px; }
.pills { display: flex; flex-wrap: wrap; gap: 10px; }
.pill { display: inline-flex; align-items: center; gap: 9px; padding: 10px 18px 10px 12px; border-radius: 999px; background: var(--card); border: 1px solid var(--line); font-size: .93rem; font-weight: 600; color: var(--ink); }
.pill .ic { width: 22px; height: 22px; padding: 6px; border-radius: 50%; background: color-mix(in srgb, var(--aqua) 24%, var(--card)); box-sizing: content-box; width: 14px; height: 14px; }
.pill.on { background: var(--ink); color: #fff; border-color: var(--ink); box-shadow: var(--shadow); font-weight: 700; }
.pill.on .ic { background: color-mix(in srgb, #fff 16%, transparent); }
.sec-head { display: flex; align-items: baseline; gap: 14px; flex-wrap: wrap; margin: 0 0 16px; }
.sec-head h2 { margin: 0; font-size: 1.45rem; font-weight: 800; letter-spacing: -.4px; }
.sec-sub { color: var(--muted); font-size: .88rem; line-height: 1.5; max-width: 70ch; }
section { margin-bottom: 34px; }
.best-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }
.best { border-radius: var(--r-lg); padding: 22px 24px 20px; position: relative; color: var(--ink); min-height: 168px; box-shadow: var(--shadow); }
.b-HOSE { background: var(--aqua-soft); } .b-HNX { background: var(--alert-bg); } .b-UPCOM { background: var(--watch-bg); }
.best-top { display: flex; justify-content: space-between; align-items: center; }
.best-board { display: inline-flex; gap: 8px; align-items: center; font-size: .82rem; font-weight: 700; letter-spacing: .6px; padding: 5px 12px 5px 8px; border-radius: 999px; background: color-mix(in srgb, #fff 62%, transparent); }
.best-board .ic { width: 16px; height: 16px; }
.best-rank { font-size: .82rem; font-weight: 800; padding: 5px 12px; border-radius: 999px; background: color-mix(in srgb, var(--ink) 10%, transparent); }
.best-sym { margin: 14px 0 12px; font-size: 2.5rem; font-weight: 800; letter-spacing: -1.2px; line-height: 1; }
.best-dl { margin: 0; display: grid; grid-template-columns: repeat(3, auto); gap: 6px 26px; justify-content: start; }
.best-dl dt { font-size: .76rem; font-weight: 600; color: color-mix(in srgb, var(--ink) 78%, transparent); margin-bottom: 3px; line-height: 1.3; }
.best-dl dt em { font-style: normal; font-weight: 500; }
.best-dl dd { margin: 0; font-size: 1.18rem; font-weight: 800; font-variant-numeric: tabular-nums; }
.best-dl small { font-size: .74rem; font-weight: 700; }
.main .ll-kpi-row { margin: 0; gap: 18px; }
.main .ll-kpi { border-radius: var(--r-lg); }
.ll-k-icon { align-self: flex-start; width: 34px; height: 34px; border-radius: 50%; display: grid; place-items: center; margin: 0 0 10px; background: color-mix(in srgb, var(--aqua) 32%, var(--card)); }
.ll-k-icon .ic { width: 18px; height: 18px; }
.ll-table-wrap { border-radius: var(--r-lg); }
/* rail */
.rail { background: color-mix(in srgb, var(--sand) 82%, #8a7a5a); border-radius: var(--r-xl); padding: 16px; display: grid; gap: 16px; align-content: start; }
.rail-card, .rail .ll-rail-card { background: var(--card); border-radius: var(--r-lg); padding: 20px 20px 18px; margin: 0; border: 0; box-shadow: none; }
.rail-head { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin-bottom: 6px; }
.rail-head h3 { margin: 0; font-size: 1.08rem; font-weight: 800; }
.rail-sub { margin: 0 0 14px; font-size: .84rem; color: var(--muted); line-height: 1.5; }
.chart { display: grid; grid-template-columns: repeat(12, 1fr); gap: 6px; align-items: end; padding-top: 22px; }
.col { display: flex; flex-direction: column; align-items: center; gap: 6px; }
.stack { width: 100%; display: flex; flex-direction: column; justify-content: flex-end; position: relative; border-radius: 12px; }
.stack-in { display: flex; flex-direction: column; justify-content: flex-end; border-radius: 10px; overflow: hidden; gap: 1px; transform-origin: bottom; }
.seg { display: block; width: 100%; }
.s-HOSE { background: var(--bar-hose); } .s-HNX { background: var(--bar-hnx); } .s-UPCOM { background: var(--bar-upcom); }
.col.is-top .stack { outline: 2px solid var(--ink); outline-offset: 3px; border-radius: 12px; }
.peak-tag { position: absolute; top: -26px; left: 50%; transform: translateX(-50%); background: var(--ink); color: #fff; font-size: .72rem; font-weight: 800; padding: 3px 8px; border-radius: 999px; white-space: nowrap; }
.tick { font-size: .66rem; color: var(--muted); height: 12px; white-space: nowrap; margin-left: -6px; }
.legend { display: flex; gap: 16px; margin-top: 10px; font-size: .8rem; color: var(--muted); font-weight: 600; }
.lg { display: inline-flex; align-items: center; gap: 6px; } .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
.al { display: flex; gap: 12px; padding: 12px 0; border-top: 1px solid var(--line); }
.al:first-of-type { border-top: 0; }
.al-ic { width: 34px; height: 34px; border-radius: 50%; display: grid; place-items: center; flex: none; }
.al-alert { background: var(--alert-bg); color: var(--alert-fg); } .al-watch { background: var(--watch-bg); color: var(--watch-fg); }
.al-ic .ic { width: 17px; height: 17px; }
.al-body { min-width: 0; } .al-top { display: flex; align-items: center; gap: 8px; } .al-top b { font-size: 1rem; }
.al-board { font-size: .74rem; color: var(--muted); flex: 1; }
.al p { margin: 4px 0 0; font-size: .82rem; line-height: 1.45; color: var(--ink); }
.chip { display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: .74rem; font-weight: 800; }
.chip-alert { background: var(--alert-bg); color: var(--alert-fg); } .chip-watch { background: var(--watch-bg); color: var(--watch-fg); border: 1px solid color-mix(in srgb, var(--watch-fg) 25%, transparent); }
.chip-watch2 { background: var(--tint); color: var(--muted); font-size: .72rem; font-weight: 600; padding: 3px 10px; border-radius: 999px; }
.rail .ll-rail-card::after { display: none; }
/* motion: only when the system allows it; opacity and transform only; it plays once (the Streamlit step restricts it to the first view of the session) */
@media (prefers-reduced-motion: no-preference) {
  .best, .ll-kpi, .pill { transition: transform 180ms ease-out; }
  .best:hover, .ll-kpi:hover { transform: translateY(-3px); }
  .pill:hover .ic { transform: translateY(-2px); } .pill .ic { transition: transform 150ms ease-out; }
  .best { animation: v2-rise 520ms cubic-bezier(.2,.7,.2,1) both; animation-delay: calc(var(--i) * 70ms); }
  .col .stack-in { animation: v2-grow 640ms cubic-bezier(.2,.7,.2,1) both; animation-delay: calc(var(--i) * 45ms + 200ms); }
  .col.is-top .peak-tag { animation: v2-pop 360ms ease-out both; animation-delay: 900ms; }
  .hero h1, .hero p { animation: v2-rise 560ms ease-out both; } .hero p { animation-delay: 80ms; }
  @keyframes v2-rise { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: none; } }
  @keyframes v2-grow { from { transform: scaleY(0); } to { transform: scaleY(1); } }
  @keyframes v2-pop { from { opacity: 0; transform: translateX(-50%) translateY(6px) scale(.9); } to { opacity: 1; transform: translateX(-50%); } }
}
"""

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(config.DB_PATH))
    ap.add_argument("--day", default="2026-11-23")
    a = ap.parse_args()
    OUT.write_text(build(a.db, date.fromisoformat(a.day)), encoding="utf-8")
    print("wrote", OUT)
