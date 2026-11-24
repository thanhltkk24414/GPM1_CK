"""SAMPLE DATA, NOT MARKET DATA.

Builds a small SQLite database from INVENTED symbols (AAA on HOSE, HHH on HNX, UUU on UPCOM, QQQ unmapped) and invented
quantities. It is written through the real collector Pipeline and the real materialize step, so it has the same shape
as a collected database, but no number in it is an observation of any real market. Tests only.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from liquidity_lens.analytics.alerts import AlertRules
from liquidity_lens.analytics.materialize import materialize_metrics
from liquidity_lens.collector.pipeline import Pipeline
from liquidity_lens.config import TZ
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board

DAY = date(2026, 11, 18)
MAPPING = {"AAA": "HOSE", "HHH": "HNX", "UUU": "UPCOM"}   # QQQ is deliberately absent
FIRST_MINUTE = (9, 5)
LAST_MINUTE = (9, 59)
OBI_SPIKE_MINUTE = "09:50"       # AAA bid quantity jumps
VOLUME_SPIKE_MINUTE = "09:55"    # AAA trades 5000 shares
VOLUME_SPIKE_QTY = 5000
ASK = [("20950", "100"), ("21000", "200"), ("21050", "300")]
BID_PRICES = ("20850", "20800", "20750")


def bid_qty(i: int, symbol: str, hhmm: str) -> str:
    if symbol == "AAA" and hhmm == OBI_SPIKE_MINUTE:
        return "100000"
    return str(100 + 10 * (i % 5))


def _stamp(hh: int, mm: int, ss: int = 0) -> str:
    return f"{DAY:%Y/%m/%d} {hh:02d}:{mm:02d}:{ss:02d}"


def _at(hh: int, mm: int, ss: int = 0, ms: int = 0) -> datetime:
    return datetime(DAY.year, DAY.month, DAY.day, hh, mm, ss, ms * 1000, tzinfo=TZ)


def build_sample_db(path: Path) -> Path:
    conn = init_db(path)
    save_symbol_board(conn, MAPPING)
    p = Pipeline(conn, today=DAY)
    flags = [("HNX", "LO", (9, 0, 0)), ("HOSE", "ATO", (9, 0, 2)), ("UPCOM", "LO", (9, 0, 5)),
             ("HOSE", "LO", (9, 15, 0))]                       # in time order: the pipeline keeps the LATEST flag

    def feed_flags_until(limit: datetime) -> None:
        while flags and _at(*flags[0][2]) <= limit:
            board, flag, (h, m, s) = flags.pop(0)
            p.handle("market_flag", {"b": board, "t": _stamp(h, m, s), "f": flag}, _at(h, m, s, 300))

    t = datetime(DAY.year, DAY.month, DAY.day, *FIRST_MINUTE, tzinfo=TZ)
    end = datetime(DAY.year, DAY.month, DAY.day, *LAST_MINUTE, tzinfo=TZ)
    i = 0
    while t <= end:
        feed_flags_until(t.replace(second=10))
        hhmm = f"{t:%H:%M}"
        for symbol in ("AAA", "HHH", "UUU", "QQQ"):
            payload = {
                "s": symbol, "t": _stamp(t.hour, t.minute, 10),
                "bids": [[pr, bid_qty(i, symbol, hhmm) if k == 0 else "200"] for k, pr in enumerate(BID_PRICES)]
                        + [["0", "0"]] * 7,
                "asks": [list(a) for a in ASK] + [["0", "0"]] * 7,
            }
            p.handle("quote", payload, _at(t.hour, t.minute, 10, 120))
        qty = VOLUME_SPIKE_QTY if hhmm == VOLUME_SPIKE_MINUTE else 100 * (1 + i % 3)
        p.handle("trade", {"s": "AAA", "t": _stamp(t.hour, t.minute, 20) + ".250", "p": "20900", "q": str(qty),
                           "a": "20900", "si": "B", "o": "20900", "h": "20900", "l": "20900", "v": str(qty)},
                 _at(t.hour, t.minute, 20, 300))
        t += timedelta(minutes=1)
        i += 1
    p.flush()
    materialize_metrics(conn, DAY, window=10, min_periods=5, watch=2.0, alert=3.0, zscore_method="standard", volume_sigma_floor_rel=0.0,
                        volume_sigma_floor_abs=0.0, alert_rules=AlertRules())    # the rules before Task 3: the sample data trades far less than 0.5 billion VND
    conn.close()
    return path
