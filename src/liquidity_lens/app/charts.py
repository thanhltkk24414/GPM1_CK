"""Shared look of the dashboard: one Plotly style for every chart, and the local stylesheet.

Charts are drawn with a transparent background and Streamlit's own theme (st.plotly_chart default), so they read on the light and the
dark theme. Bid and ask use blue and amber (not red and green) so they stay distinguishable for colour-blind readers.
"""
from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go

from liquidity_lens.app import tokens

COLORWAY = (tokens.TEAL, tokens.ALERT_FG, tokens.INK, tokens.TEAL_DEEP, tokens.WATCH_FG)   # all from the CSS tokens; aqua stays for areas (1.6:1 on white is too pale for a line)
BID_COLOR, ASK_COLOR = tokens.TEAL, tokens.ALERT_FG                  # bid: deep teal, solid; ask: alert colour, dashed (lines) or hatched (bars): not told apart by colour alone
BID_LINE = {"color": BID_COLOR, "dash": "solid"}
ASK_LINE = {"color": ASK_COLOR, "dash": "dash"}
FILLS = (tokens.AQUA, tokens.ALERT_BG, tokens.WATCH_BG)               # bars and areas: the pastel colours of the palette ...
EDGES = (tokens.TEAL, tokens.ALERT_FG, tokens.WATCH_FG)               # ... each with an edge in its strong colour, so they stay visible on white
# markers of the alert minutes on the symbol charts: one colour per level (WATCH pale yellow with a dark yellow edge, ALERT the alert colour)
WATCH_MARKER = {"symbol": "diamond", "size": 11, "color": tokens.WATCH_BG, "line": {"color": tokens.WATCH_FG, "width": 2}}
ALERT_MARKER = {"symbol": "circle", "size": 12, "color": tokens.ALERT_FG, "line": {"color": tokens.INK, "width": 1.5}}
MARGIN = {"l": 8, "r": 24, "t": 60, "b": 8}
FONT_FAMILY = "Plus Jakarta Sans, system-ui, -apple-system, Segoe UI, sans-serif"
FONT_SIZE, TITLE_SIZE = 14, 18
GRID = tokens.LINE
MUTED, INK = tokens.MUTED, tokens.INK
CSS_PATH = Path(__file__).parent / "static" / "style.css"


def style_fig(fig: go.Figure, title: str | None = None, height: int = 360) -> go.Figure:
    """Apply the shared style: same font, sizes, colours and margins as the HTML pieces; left-aligned title, unified hover, thin horizontal grid,
    transparent background (the cards behind provide the white)."""
    fig.update_layout(
        template="plotly_white",
        title={"text": title, "x": 0, "xanchor": "left", "font": {"size": TITLE_SIZE, "color": INK, "family": FONT_FAMILY}} if title else None,
        font={"size": FONT_SIZE, "color": MUTED, "family": FONT_FAMILY}, height=height, colorway=COLORWAY, margin=MARGIN, hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.0, "xanchor": "right", "x": 1.0},
    )
    fig.update_xaxes(showgrid=False, zeroline=False, showline=False)
    fig.update_yaxes(gridcolor=GRID, gridwidth=1, zeroline=False, showline=False)
    return fig


BOARD_ORDER = ("HOSE", "HNX", "UPCOM")
ROW_PX = 24                                # height of one bar row of the top chart, enough for its label


def top_figure(table, sort_label: str, n: int = 20, height: int = 420) -> go.Figure:
    """Horizontal bars of the first `n` symbols of an already sorted and filtered table, with the measure it was sorted by on the axis. Symbols with no
    number for that measure are left out. Bars use the board colours; the first symbol of the table is at the top.

    px.bar draws one trace per board, and a category axis lists the categories in the order the traces bring them: all the HOSE symbols first, then the UPCOM
    ones, so a UPCOM bar was drawn at the top whatever its rank, and Plotly dropped every other tick label to fit them (the bar then seemed to belong to the
    label next to it). The axis is therefore given the symbols in the table's order and every label explicitly, and the chart is tall enough for all rows."""
    import plotly.express as px

    from liquidity_lens.app import view_logic as v

    column, _, axis, pct = v.SORT_SPEC.get(sort_label, v.SORT_SPEC[v.SORT_OPTIONS[0]])
    keep = table[column].notna() & ~(v.thin_mask(table, pct) if pct else False)           # a symbol too thin in depth has no honest slippage number
    top = table[keep].head(n)
    bottom_to_top = top["symbol"].tolist()[::-1]
    fig = px.bar(top.iloc[::-1], x=column, y="symbol", color="board", orientation="h", color_discrete_sequence=COLORWAY,
                 category_orders={"symbol": bottom_to_top, "board": list(BOARD_ORDER)}, labels={column: axis, "symbol": "Mã", "board": "Sàn"})
    soft_bars(fig)
    for trace in fig.data:                                               # one colour per board, the same whatever boards are present
        i = BOARD_ORDER.index(trace.name) if trace.name in BOARD_ORDER else len(BOARD_ORDER)
        trace.marker.color, trace.marker.line = FILLS[i % len(FILLS)], {"color": EDGES[i % len(EDGES)], "width": 1.2}
    fig.update_yaxes(type="category", categoryorder="array", categoryarray=bottom_to_top, tickmode="array", tickvals=bottom_to_top, ticktext=bottom_to_top,
                     automargin=True)
    fig.update_layout(hovermode="closest", bargap=0.25)
    return style_fig(fig, f"{len(top)} mã đầu bảng theo {v.plain_label(sort_label)}", height=max(height, ROW_PX * len(top) + 90))


def log_ticks(values) -> tuple[list[float], list[str]]:
    """Tick positions and labels of a log axis that show only powers of ten (..., 0,1, 1, 10, 100, 1000, ...) from the one at or under the smallest
    value to the one at or over the largest. Labels are plain numbers (Vietnamese decimal comma under 1). Empty for no positive value."""
    import math

    positive = [float(x) for x in values if x is not None and float(x) > 0]
    if not positive:
        return [], []
    lo, hi = math.floor(math.log10(min(positive))), math.ceil(math.log10(max(positive)))
    if lo == hi:
        hi += 1
    vals = [10.0 ** k if k < 0 else 10 ** k for k in range(lo, hi + 1)]
    return vals, [f"{x:g}".replace(".", ",") if k < 0 else str(x) for k, x in zip(range(lo, hi + 1), vals)]


def bubble_figure(df, title: str = "Spread và độ sâu 3 mức giá (kích thước = khối lượng khớp liên tục)", height: int = 420) -> go.Figure:
    """Bubble chart of spread (x, bps) against the 3-level depth (y, billions of VND), both log axes with tick labels only at powers of ten (1, 10, 100, 1000).
    `df` has spread_bps_median, depth_total, volume_total, board and symbol."""
    import plotly.express as px

    fig = px.scatter(df, x="spread_bps_median", y="depth_total", size="volume_total", color="board", hover_name="symbol", log_x=True, log_y=True, size_max=30,
                     color_discrete_sequence=COLORWAY, category_orders={"board": list(BOARD_ORDER)},
                     labels={"spread_bps_median": "Spread trung vị (bps, log)", "depth_total": "Độ sâu 3 mức giá, bid + ask (tỷ đồng, log)", "board": "Sàn", "volume_total": "Khối lượng"})
    for axis_name, column in (("x", "spread_bps_median"), ("y", "depth_total")):
        vals, text = log_ticks(df[column])
        getattr(fig, f"update_{axis_name}axes")(type="log", tickmode="array", tickvals=vals, ticktext=text, minor={"showgrid": False, "ticks": ""})
    fig.update_layout(hovermode="closest")
    return style_fig(fig, title, height=height)


def soft_bars(fig: go.Figure) -> go.Figure:
    """Colour the traces of a bar or histogram figure in order with FILLS and EDGES."""
    for i, trace in enumerate(fig.data):
        trace.marker.color = FILLS[i % len(FILLS)]
        trace.marker.line = {"color": EDGES[i % len(EDGES)], "width": 1.2}
    return fig


def load_css() -> str:
    """Contents of app/static/style.css (local file; nothing is fetched)."""
    return CSS_PATH.read_text(encoding="utf-8")
