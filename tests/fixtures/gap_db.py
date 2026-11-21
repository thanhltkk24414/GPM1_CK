"""SAMPLE DATA, NOT MARKET DATA.

Two tiny databases for the data-gap note of the dashboard. Invented symbols (AAA, BBB), one snapshot per minute per symbol, events shaped like
the ones the collector wrote on 2026-11-20, but no number here is an observation of any market. Tests only.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from liquidity_lens.config import TZ
from liquidity_lens.data.store import init_db

GAP_DAY = "2026-11-20"      # interrupted: nothing from 13:00 to 14:17, connection lost 13:35:32-14:18:01
CLEAN_DAY = "2026-11-19"    # no interruption


def _minutes(day: str, start: str, end: str):
    t = datetime.fromisoformat(f"{day}T{start}:00").replace(tzinfo=TZ)
    stop = datetime.fromisoformat(f"{day}T{end}:00").replace(tzinfo=TZ)
    while t < stop:
        yield t
        t += timedelta(minutes=1)


def _stamp(t: datetime, second: int = 10) -> str:
    return t.replace(second=second).isoformat(timespec="milliseconds")


def build_gap_db(path: Path, days: tuple[str, ...] = (GAP_DAY, CLEAN_DAY)) -> Path:
    conn = init_db(path)
    with conn:
        for day in days:
            spans = [("09:00", "11:30"), ("13:00", "15:00")] if day == CLEAN_DAY else [("09:00", "11:30"), ("14:18", "15:00")]
            for a, b in spans:
                for t in _minutes(day, a, b):
                    for sym in ("AAA", "BBB"):
                        conn.execute(
                            "INSERT INTO book_snapshot (symbol, ts, received_at, bid_p1, bid_q1, ask_p1, ask_q1, n_bids, n_asks) "
                            "VALUES (?, ?, ?, 20850, 100, 20950, 100, 1, 1)", (sym, _stamp(t), _stamp(t, 11)))
                    for sym in ("AAA", "BBB"):
                        conn.execute(
                            "INSERT INTO metrics_1m (symbol, minute, spread_abs, spread_bps, obi3, depth_bid3, depth_ask3, volume) "
                            "VALUES (?, ?, 100, 47.8, 0.1, 100, 100, 10)", (sym, t.replace(second=0).isoformat(timespec="seconds")))
        events = {
            GAP_DAY: [("08:54:34", "COLLECTOR_START"), ("08:54:36", "CONNECT"), ("09:40:10", "SILENCE_RECONNECT"),
                      ("09:40:11", "RECONNECT_WAIT"), ("09:40:13", "CONNECT"), ("11:44:30", "SESSION_SUMMARY"),
                      ("12:36:57", "COLLECTOR_START"), ("12:37:03", "CONNECT"), ("13:00:29", "SILENCE_WARNING"),
                      ("13:35:32", "DISCONNECT"), ("13:35:33", "CONNECT_FAILED"), ("13:36:41", "CONNECT_FAILED"),
                      ("13:37:50", "CONNECT_FAILED"), ("14:18:01", "CONNECT"), ("15:18:45", "SESSION_SUMMARY")],
            CLEAN_DAY: [("08:45:50", "COLLECTOR_START"), ("08:45:52", "CONNECT"), ("11:46:11", "SESSION_SUMMARY"),
                        ("12:50:28", "COLLECTOR_START"), ("12:50:34", "CONNECT"), ("15:10:00", "SESSION_SUMMARY")],
        }
        for day in days:
            for hms, ev in events[day]:
                conn.execute("INSERT INTO collector_events (ts, event, detail) VALUES (?, ?, NULL)", (f"{day}T{hms}.000+07:00", ev))
    conn.close()
    return path
