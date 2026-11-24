"""Fill the query cache with what the first page of the dashboard asks (newest day, all boards, whole session), in a background thread.

The calls must have exactly the arguments the dashboard uses (app/dashboard.py), otherwise the page asks again; tests/test_speed2.py checks that after `warm` the first
page runs no heavy query. A failure of one query is skipped: the page then asks it itself and shows the error.
"""
from __future__ import annotations

import threading

from liquidity_lens.app import data_access as da


def warm(path: str) -> int:
    """Ask the queries of the first page of the newest day; returns how many were asked (0 when the database cannot be read)."""
    try:
        days = da.call(path, "available_days")
    except Exception:
        return 0
    asked = 1
    for name in ("sample_info", "alert_thresholds"):
        try:
            da.call(path, name)
            asked += 1
        except Exception:
            pass
    if days.empty:
        return asked
    day = max(days["day"])
    specs = [("data_gaps", (day,), ()), ("liquidity_ranking", (day,), (("board", None), ("window", None))), ("trade_summary", (day,), ()),
             ("alerts_list", (), (("day", day),)), ("alert_episodes", (), (("day", day),)), ("market_timeline", (day,), (("board", None),)),
             ("liquidity_trends", (day,), ()), ("symbol_window_stats", (day,), (("window", None),))]
    for name, args, kwargs in specs:
        try:
            da.call(path, name, args, kwargs)
            asked += 1
        except Exception:
            pass
    return asked


def start_in_background(path: str) -> threading.Thread:
    """Run `warm` in a daemon thread (it never keeps the process alive) and return the started thread."""
    t = threading.Thread(target=warm, args=(path,), name="ll-warmup", daemon=True)
    t.start()
    return t
