"""Shared look of the dashboard: one Plotly style for every chart, and the local stylesheet.

Charts are drawn with a transparent background and Streamlit's own theme (st.plotly_chart default), so they read on the light and the
dark theme. Bid and ask use blue and amber (not red and green) so they stay distinguishable for colour-blind readers.
"""
from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go

COLORWAY = ("#A855F7", "#F59E0B", "#10B981", "#EC4899", "#38BDF8")   # neon violet, amber, emerald, pink, sky
BID_COLOR, ASK_COLOR = "#38BDF8", "#F59E0B"
MARGIN = {"l": 8, "r": 24, "t": 60, "b": 8}
FONT_SIZE, TITLE_SIZE = 14, 18                                          # larger text for the charts (was the Plotly default 12 and a 15 title)
GRID = "rgba(255,255,255,0.06)"                                       # thin horizontal grid on the dark background
MUTED = "#94A3B8"
CSS_PATH = Path(__file__).parent / "static" / "style.css"


def style_fig(fig: go.Figure, title: str | None = None, height: int = 360) -> go.Figure:
    """Apply the shared style: Plotly dark template, left-aligned title, unified hover, thin horizontal grid, transparent background, same palette."""
    fig.update_layout(
        template="plotly_dark",
        title={"text": title, "x": 0, "xanchor": "left", "font": {"size": TITLE_SIZE, "color": "#F8FAFC"}} if title else None,
        font={"size": FONT_SIZE, "color": MUTED}, height=height, colorway=COLORWAY, margin=MARGIN, hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.0, "xanchor": "right", "x": 1.0},
    )
    fig.update_xaxes(showgrid=False, zeroline=False, showline=False)
    fig.update_yaxes(gridcolor=GRID, gridwidth=1, zeroline=False, showline=False)
    return fig


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"


def sparkline(values, color: str, height: int = 64) -> go.Figure:
    """Mini trend line for a KPI card: no axes, no grid, no margin, a soft gradient area under the line, no hover."""
    y = [float(x) for x in values]
    fig = go.Figure(go.Scatter(
        y=y, mode="lines", line={"color": color, "width": 2.5, "shape": "spline"}, fill="tozeroy",
        fillgradient={"type": "vertical", "colorscale": [[0, _rgba(color, 0.0)], [1, _rgba(color, 0.32)]]}, hoverinfo="skip"))
    yaxis = {"visible": False, "fixedrange": True}
    if len(y) >= 3:                                      # a few outliers must not flatten the whole line: show the 2%-98% band
        ordered = sorted(y)
        lo, hi = ordered[int(0.02 * (len(y) - 1))], ordered[int(round(0.98 * (len(y) - 1)))]
        pad = (hi - lo) * 0.15 or abs(hi) * 0.1 or 1.0
        yaxis["range"] = [lo - pad, hi + pad]
    fig.update_layout(
        height=height, margin={"l": 0, "r": 0, "t": 0, "b": 0}, showlegend=False, hovermode=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", xaxis={"visible": False, "fixedrange": True}, yaxis=yaxis)
    return fig


def load_css() -> str:
    """Contents of app/static/style.css (local file; nothing is fetched)."""
    return CSS_PATH.read_text(encoding="utf-8")
