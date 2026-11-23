"""Colour tokens of the dashboard, read from the single :root block of app/static/style.css (the only place with colour codes).

Python code that needs a colour (SVG sparklines, Plotly) takes it from here, so a final palette changes in one file.
.streamlit/config.toml cannot read the stylesheet; tests/test_style_round.py checks that its theme colours equal these tokens.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

CSS_PATH = Path(__file__).parent / "static" / "style.css"


@lru_cache(maxsize=1)
def load() -> dict[str, str]:
    """{token name without the leading dashes: value} for every plain #RRGGBB token of the :root block."""
    text = re.sub(r"/\*.*?\*/", "", CSS_PATH.read_text(encoding="utf-8"), flags=re.S)
    root = re.search(r":root\s*\{(.*?)\}", text, flags=re.S)
    if not root:
        raise ValueError("style.css has no :root block")
    return {m.group(1): m.group(2).upper() for m in re.finditer(r"--([a-z0-9-]+)\s*:\s*(#[0-9A-Fa-f]{6})\s*;", root.group(1))}


_T = load()
AQUA, SAND, CARD, LINE = _T["aqua"], _T["sand"], _T["card"], _T["line"]
INK, MUTED, TEAL, TEAL_TEXT, TEAL_DEEP = _T["ink"], _T["muted"], _T["teal"], _T["teal-text"], _T["teal-deep"]
ALERT_BG, ALERT_FG, WATCH_BG, WATCH_FG, POS = _T["alert-bg"], _T["alert-fg"], _T["watch-bg"], _T["watch-fg"], _T["pos"]
