"""Shared look of the dashboard: one Plotly style for every chart, and the local stylesheet.

Charts are drawn with a transparent background and Streamlit's own theme (st.plotly_chart default), so they read on the light and the
dark theme. Bid and ask use blue and amber (not red and green) so they stay distinguishable for colour-blind readers.
"""
from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go

COLORWAY = ("#0E8F7E", "#6C5BD6", "#B7791F", "#D6264F", "#0A6B72")   # teal, violet, amber, red, deep teal (the palette of the HTML pieces)
BID_COLOR, ASK_COLOR = "#0E8F7E", "#6C5BD6"                          # teal and violet: distinguishable without red-green
MARGIN = {"l": 8, "r": 24, "t": 60, "b": 8}
FONT_FAMILY = "Plus Jakarta Sans, system-ui, -apple-system, Segoe UI, sans-serif"
FONT_SIZE, TITLE_SIZE = 14, 18
GRID = "rgba(16,34,46,0.08)"
MUTED, INK = "#5A6C79", "#10222E"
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


def load_css() -> str:
    """Contents of app/static/style.css (local file; nothing is fetched)."""
    return CSS_PATH.read_text(encoding="utf-8")
