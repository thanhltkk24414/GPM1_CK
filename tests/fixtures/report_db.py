"""SAMPLE DATA, NOT MARKET DATA.

A tiny database with INVENTED symbols (H1, H2 on HOSE, X1 on HNX, U1 and U2 on UPCOM) and invented numbers, inserted row by row so that
every expected figure of the report tables can be worked out by hand in tests/test_report_tables.py. Three days:
2026-11-17 (a rehearsal day, only two raw frames), 2026-11-18 (the detailed day) and 2026-11-19 (a small second day).
Nothing here is an observation of any real market.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from liquidity_lens.analytics.calibration import calibrate_thresholds, rebuild_alerts
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board

D17, D18, D19 = "2026-11-17", "2026-11-18", "2026-11-19"
SYMBOLS = {"H1": "HOSE", "H2": "HOSE", "X1": "HNX", "U1": "UPCOM", "U2": "UPCOM"}


def ts(day: str, hms: str) -> str:
    return f"{day}T{hms}+07:00"


def minute(day: str, base_minute: int) -> str:
    """ISO minute stamp for 09:00 + base_minute minutes (as metrics_1m stores it, seconds precision)."""
    h, m = divmod(9 * 60 + base_minute, 60)
    return f"{day}T{h:02d}:{m:02d}:00+07:00"


def _snap(symbol: str, day: str, hms: str, flags: str = "") -> tuple:
    return (symbol, ts(day, hms + ".000"), ts(day, hms + ".100"), 100, 99, 98, 10, 10, 10, 101, 102, 103, 10, 10, 10, 3, 3,
            None, flags)


def build_report_db(path: Path) -> Path:
    conn = init_db(path)
    save_symbol_board(conn, SYMBOLS)
    with conn:
        # raw frames: 18/11 has 10 quote, 6 trade, 4 market_flag; 19/11 has 5, 3, 1; 17/11 (rehearsal) only 2 quotes
        raw = []
        for day, nq, nt, nf in ((D18, 10, 6, 4), (D19, 5, 3, 1), (D17, 2, 0, 0)):
            for kind, n in (("quote", nq), ("trade", nt), ("market_flag", nf)):
                raw += [(ts(day, f"09:{20 + i:02d}:00.000"), kind, json.dumps({"sample": True})) for i in range(n)]
        conn.executemany("INSERT INTO raw_message (received_at, kind, payload) VALUES (?, ?, ?)", raw)

        # book snapshots: 18/11 has 8 (flags below), 19/11 has 3
        snaps = [_snap("H1", D18, "09:20:00"), _snap("H1", D18, "09:21:00", "EMPTY_BID"), _snap("H1", D18, "09:22:00"),
                 _snap("H2", D18, "09:20:00", "EMPTY_ASK"), _snap("H2", D18, "09:21:00"),
                 _snap("X1", D18, "09:20:00", "CROSSED"), _snap("X1", D18, "09:21:00", "EMPTY_BID,EMPTY_ASK"),
                 _snap("U1", D18, "09:20:00"),
                 _snap("H1", D19, "09:20:00"), _snap("H1", D19, "09:21:00"), _snap("U1", D19, "09:20:00")]
        conn.executemany(
            "INSERT INTO book_snapshot (symbol, ts, received_at, bid_p1, bid_p2, bid_p3, bid_q1, bid_q2, bid_q3, ask_p1, ask_p2, "
            "ask_p3, ask_q1, ask_q2, ask_q3, n_bids, n_asks, session_flag, flags) VALUES "
            "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", snaps)

        # session flags (HOSE, HNX, UPCOM, and a DER row that must be ignored; duplicates as the real feed has)
        flags = [
            ("HOSE", D18, "09:00:02", "ATO"), ("HOSE", D18, "09:15:00", "LO"), ("HOSE", D18, "11:30:00", "BREAK"),
            ("HOSE", D18, "11:30:00", "BREAK"), ("HOSE", D18, "13:00:00", "LO"), ("HOSE", D18, "14:30:00", "ATC"),
            ("HOSE", D18, "14:45:03", "C"),
            ("HNX", D18, "09:00:00", "LO"), ("HNX", D18, "09:00:00", "LO"), ("HNX", D18, "11:30:00", "BREAK"),
            ("HNX", D18, "13:00:00", "LO"), ("HNX", D18, "14:30:00", "ATC"), ("HNX", D18, "14:45:00", "C"),
            ("UPCOM", D18, "09:00:05", "LO"), ("UPCOM", D18, "11:30:01", "BREAK"), ("UPCOM", D18, "13:00:01", "LO"),
            ("UPCOM", D18, "15:00:06", "C"), ("DER", D18, "09:00:05", "LO"),
            ("HOSE", D19, "09:15:00", "LO"),
        ]
        conn.executemany("INSERT INTO session_flag (board, ts, flag) VALUES (?, ?, ?)", [(b, ts(d, t + ".000"), f) for b, d, t, f in flags])

        # trades: see the module docstring of the test for the hand-worked totals
        trades = []

        def tick(symbol, day, hms, price, qty):
            trades.append((symbol, ts(day, hms), price, qty, "B", qty, ts(day, hms)))

        for i in range(5):
            tick("H1", D18, f"10:00:00.{i}00", 10_000, 100)               # H1 continuous: 5 x 100
        for _ in range(2):
            tick("H1", D18, "09:15:00.005", 10_000, 400)                  # H1 opening match: 2 x 400
        tick("H1", D18, "14:45:00.010", 10_000, 1_000)                    # H1 ATC print
        for i in range(3):
            tick("H2", D18, f"10:00:00.{i}00", 20_000, 50)                # H2 continuous: 3 x 50
        tick("H2", D18, "09:15:00.005", 20_000, 100)                      # H2 opening match
        tick("H2", D18, "14:45:00.010", 20_000, 500)                      # H2 ATC print
        for i in range(4):
            tick("X1", D18, f"10:00:00.{i}00", 5_000, 100)                # HNX continuous: 4 x 100
        for _ in range(2):
            tick("X1", D18, "14:45:00.020", 5_000, 300)                   # HNX ATC: 2 x 300
        for i in range(2):
            tick("U1", D18, f"10:00:00.{i}00", 2_000, 200)                # UPCOM: 2 x 200, no auctions
        for i in range(2):
            tick("H1", D19, f"10:00:00.{i}00", 10_000, 100)               # 19/11: 2 x 100
        conn.executemany("INSERT INTO trade_tick (symbol, ts, price, qty, side, total_vol, received_at) VALUES (?,?,?,?,?,?,?)", trades)

        # minute bars. 18/11: H1 101 consecutive bars with |z_obi3| = 0..100; H2 40 bars two minutes apart with z_spread; X1 3, U1 2
        bars = []

        def bar(symbol, mn, day, spread, obi3, volume, z_obi3=None, z_spread=None):
            bars.append((symbol, minute(day, mn), spread, obi3, volume, z_obi3, z_spread, None, 20))

        for i in range(101):
            bar("H1", i, D18, 10.0 + (i % 3), 0.1, 10, z_obi3=float(i if i % 2 == 0 else -i))
        for j in range(40):
            bar("H2", 2 * j, D18, 20.0, 0.2, 5, z_spread=8.0 if j == 10 else 9.0 if j == 30 else 0.5)
        for k in range(3):
            bar("X1", 10 + k, D18, 40.0 + k, 0.3, 0)
        for k in range(2):
            bar("U1", 30 + k, D18, 80.0, 0.4, 0)
        for i, z in enumerate((98.0, 100.0, 3.0, 2.0, 1.0)):
            bar("H1", i, D19, 11.0, 0.1, 10, z_obi3=z)
        bar("U1", 30, D19, 80.0, 0.4, 0)
        conn.executemany(
            "INSERT INTO metrics_1m (symbol, minute, spread_bps, obi3, volume, z_obi3, z_spread_bps, z_volume, n_obs) "
            "VALUES (?,?,?,?,?,?,?,?,?)", bars)

        # collector events of 18/11: a gap before 09:00 (08:40 to 08:50), a 70 s gap at 10:20, a stop 11:41 to 12:27 (lunch break, not
        # trading time), a normal stop at 15:00
        events = [("08:30:00", "COLLECTOR_START"), ("08:31:00", "CONNECT"), ("08:40:00", "DISCONNECT"), ("08:50:00", "CONNECT"),
                  ("10:20:00", "DISCONNECT"), ("10:20:30", "CONNECT_FAILED"), ("10:21:10", "CONNECT"),
                  ("11:41:00", "SESSION_SUMMARY"), ("12:27:00", "COLLECTOR_START"), ("12:27:05", "CONNECT"),   # stopped during the lunch break
                  ("15:00:30", "SESSION_SUMMARY")]
        conn.executemany("INSERT INTO collector_events (ts, event, detail) VALUES (?, ?, ?)",
                         [(ts(D18, t + ".000"), e, "SSLError: sample" if e == "CONNECT_FAILED" else None) for t, e in events])

    # alerts exactly as scripts/materialize.py writes them: thresholds calibrated on config.CALIBRATION_DATES, then rebuild_alerts
    thresholds = calibrate_thresholds(conn, ["2026-11-18"])
    for day in (D18, D19):
        rebuild_alerts(conn, date.fromisoformat(day), thresholds)
    conn.close()
    return path
