"""Shared look of the dashboard: one Plotly style for every chart, and the local stylesheet.

Charts are drawn with a transparent background and Streamlit's own theme (st.plotly_chart default), so they read on the light and the
dark theme. Bid and ask use blue and amber (not red and green) so they stay distinguishable for colour-blind readers.
"""
from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go

COLORWAY = ("#0E8F7E", "#7C6BD8", "#D9912B", "#3B82C4", "#C2548D")   # teal, violet, amber, blue, magenta
BID_COLOR, ASK_COLOR = "#3B82C4", "#D9912B"
MARGIN = {"l": 8, "r": 8, "t": 60, "b": 8}
FONT_SIZE, TITLE_SIZE = 14, 18                                          # larger text for the charts (was the Plotly default 12 and a 15 title)
_GRID = "rgba(128,128,128,0.18)"                                       # neutral: visible on a white and on a dark background
CSS_PATH = Path(__file__).parent / "static" / "style.css"


def style_fig(fig: go.Figure, title: str | None = None, height: int = 360) -> go.Figure:
    """Apply the shared style: left-aligned title, unified hover, thin neutral grid, transparent background, same palette."""
    fig.update_layout(
        title={"text": title, "x": 0, "xanchor": "left", "font": {"size": TITLE_SIZE}} if title else None,
        font={"size": FONT_SIZE}, height=height, colorway=COLORWAY, margin=MARGIN, hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.0, "xanchor": "right", "x": 1.0},
    )
    fig.update_xaxes(gridcolor=_GRID, zeroline=False, showline=False)
    fig.update_yaxes(gridcolor=_GRID, zeroline=False, showline=False)
    return fig


def load_css() -> str:
    """Contents of app/static/style.css (local file; nothing is fetched)."""
    return CSS_PATH.read_text(encoding="utf-8")
