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


def top_figure(table, sort_label: str, n: int = 20, height: int = 420) -> go.Figure:
    """Horizontal bars of the first `n` symbols of an already sorted and filtered table, with the measure it was sorted by on the axis. Symbols with no
    number for that measure are left out. Bars use the board colours; the first symbol is at the top."""
    import plotly.express as px

    from liquidity_lens.app import view_logic as v

    column, _, axis, pct = v.SORT_SPEC.get(sort_label, v.SORT_SPEC[v.SORT_OPTIONS[0]])
    keep = table[column].notna() & ~(v.thin_mask(table, pct) if pct else False)           # a symbol too thin in depth has no honest slippage number
    top = table[keep].head(n)
    fig = px.bar(top.iloc[::-1], x=column, y="symbol", color="board", orientation="h", color_discrete_sequence=COLORWAY,
                 labels={column: axis, "symbol": "Mã", "board": "Sàn"})
    soft_bars(fig)
    fig.update_layout(hovermode="closest")
    return style_fig(fig, f"{len(top)} mã đầu bảng theo {v.plain_label(sort_label)}", height=height)


def soft_bars(fig: go.Figure) -> go.Figure:
    """Colour the traces of a bar or histogram figure in order with FILLS and EDGES."""
    for i, trace in enumerate(fig.data):
        trace.marker.color = FILLS[i % len(FILLS)]
        trace.marker.line = {"color": EDGES[i % len(EDGES)], "width": 1.2}
    return fig


def load_css() -> str:
    """Contents of app/static/style.css (local file; nothing is fetched)."""
    return CSS_PATH.read_text(encoding="utf-8")
