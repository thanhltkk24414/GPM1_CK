"""Gaps in the running volume total of the exchange (`trade_tick.total_vol`), read-only.

Every trade tick carries `total_vol`, the matched volume of the symbol for the day as the exchange counts it (docs/ssi/05: "Tổng khối lượng khớp trong ngày"; the
exchange's running total, observed equal to securitiesSummary.totalMatch at the end of 23/11 and 25/11 [Kiểm tra]: whether it includes the auction matches is not
stated in the document). If the collector missed ticks, `total_vol` of the next tick jumps by more than that tick's own `qty`:

    gap = total_vol - previous total_vol - qty        (> 0: shares the exchange counted that no tick of ours carries)

The first tick of a symbol's day compares with 0, so shares counted before it show as a gap with no previous tick. A gap sits between the previous tick and the tick that
exposes it, so it dates a loss only to that interval (and a thin symbol's next tick may come much later). A negative gap (total_vol behind the previous total plus qty)
is an anomaly, reported apart. Ticks without `total_vol` are skipped, never guessed. Nothing is written to the database; nothing is filled in or interpolated.
`est_value` = gap shares x the price of the tick that exposes the gap: an ESTIMATE [Giả định], the price of the lost trades is not known.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, time
from pathlib import Path

import pandas as pd

from liquidity_lens import config

GAP_COLUMNS = ["day", "symbol", "board", "from_ts", "to_ts", "gap_shares", "price", "est_value"]
SESSIONS = ((time(9, 0), time(11, 30)), (time(13, 0), time(15, 0)))        # trading time (same as analytics.gap_report.SESSIONS): the lunch break is not a silence

# The earlier estimate of the loss on 20/11 (docs/design.md section 12; reports/reconcile_2026-11-20.txt, 15 symbols), to compare the new measurement with.
OLD_ESTIMATE_20_11 = {"missing_shares": 32_315_400, "total_shares": 121_087_900, "missing_value": 821_859_895_000, "total_value": 2_946_945_305_000,
                      "share_pct": -26.69, "value_pct": -27.89}


def connect_ro(path: str | Path) -> sqlite3.Connection:
    """Read-only connection (never creates the file)."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"database file not found: {p}")
    conn = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    return conn


def _ticks(conn: sqlite3.Connection, day: str) -> pd.DataFrame:
    rows = conn.execute("SELECT rowid AS rid, symbol, ts, price, qty, total_vol FROM trade_tick WHERE ts >= ? AND ts < ? ORDER BY symbol, ts, rowid", (day, day + "~")).fetchall()
    df = pd.DataFrame([tuple(r) for r in rows], columns=["rid", "symbol", "ts", "price", "qty", "total_vol"])
    return df


def _boards(conn: sqlite3.Connection) -> dict[str, str]:
    return {r[0]: r[1] for r in conn.execute("SELECT symbol, board FROM symbol_board")}


def _with_gaps(conn: sqlite3.Connection, day: str) -> pd.DataFrame:
    """Ticks that have a total_vol, with the previous total_vol and timestamp of the same symbol and the gap (may be negative)."""
    df = _ticks(conn, day)
    df = df[df["total_vol"].notna()].copy()
    if df.empty:
        return df.assign(prev_tv=pd.Series(dtype="float64"), prev_ts=pd.Series(dtype="object"), gap=pd.Series(dtype="float64"))
    g = df.groupby("symbol", sort=False)
    df["prev_tv"] = g["total_vol"].shift(1).fillna(0)
    df["prev_ts"] = g["ts"].shift(1)
    df["gap"] = df["total_vol"] - df["prev_tv"] - df["qty"]
    return df


def null_total_vol_ticks(conn: sqlite3.Connection, day: str) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM trade_tick WHERE ts >= ? AND ts < ? AND total_vol IS NULL", (day, day + "~")).fetchone()[0])


def find_gaps(conn: sqlite3.Connection, day: str) -> pd.DataFrame:
    """One row per gap: symbol, board, from_ts (previous tick of the symbol, "" for the first tick of the day), to_ts (the tick that exposes the gap),
    gap_shares, price (of that tick) and est_value (gap_shares x price, an estimate). Ordered by to_ts, symbol."""
    df = _with_gaps(conn, day)
    pos = df[df["gap"] > 0]
    boards = _boards(conn)
    out = pd.DataFrame({
        "day": day, "symbol": pos["symbol"].values, "board": [boards.get(s) for s in pos["symbol"]], "from_ts": pos["prev_ts"].fillna("").values,
        "to_ts": pos["ts"].values, "gap_shares": pos["gap"].astype("int64").values, "price": pos["price"].astype("int64").values,
    })
    out["est_value"] = out["gap_shares"] * out["price"]
    return out.sort_values(["to_ts", "symbol"]).reset_index(drop=True)[GAP_COLUMNS]


def anomalies(conn: sqlite3.Connection, day: str) -> pd.DataFrame:
    """Ticks whose total_vol is behind the previous total plus their own qty (never expected): symbol, ts, shortfall."""
    df = _with_gaps(conn, day)
    neg = df[df["gap"] < 0]
    return pd.DataFrame({"day": day, "symbol": neg["symbol"].values, "ts": neg["ts"].values, "shortfall": (-neg["gap"]).astype("int64").values}).reset_index(drop=True)


def summarize_by_board(gaps: pd.DataFrame, day: str | None = None) -> pd.DataFrame:
    """Per board (all of config.BOARDS, zeros included): number of gaps, symbols with a gap, shares and estimated value."""
    d = day if day is not None else (str(gaps["day"].iloc[0]) if not gaps.empty else "")
    rows = []
    for b in config.BOARDS:
        g = gaps[gaps["board"] == b] if not gaps.empty else gaps
        rows.append((d, b, int(len(g)), int(g["symbol"].nunique()) if len(g) else 0, int(g["gap_shares"].sum()) if len(g) else 0, int(g["est_value"].sum()) if len(g) else 0))
    return pd.DataFrame(rows, columns=["day", "board", "n_gaps", "n_symbols", "gap_shares", "est_value"])


def closing_window(gaps: pd.DataFrame, start_hhmm: str, end_hhmm: str) -> dict:
    """The gaps whose exposing tick falls in [start, end) (local HH:MM): how many, shares, and the first and last such tick time (HH:MM:SS)."""
    hhmm = gaps["to_ts"].str[11:16] if not gaps.empty else gaps.get("to_ts", pd.Series(dtype="object"))
    sel = gaps[(hhmm >= start_hhmm) & (hhmm < end_hhmm)] if not gaps.empty else gaps
    if sel.empty:
        return {"n_gaps": 0, "gap_shares": 0, "first_to": "", "last_to": ""}
    return {"n_gaps": int(len(sel)), "gap_shares": int(sel["gap_shares"].sum()), "first_to": str(sel["to_ts"].min())[11:19], "last_to": str(sel["to_ts"].max())[11:19]}


def market_silences(conn: sqlite3.Connection, day: str, min_seconds: float = 60.0) -> pd.DataFrame:
    """Stretches of trading time (09:00-11:30, 13:00-15:00) with no trade tick at all, any symbol, of at least `min_seconds`: start, end (HH:MM:SS), seconds.
    Includes the start of a session until its first tick and the last tick until its end. A quiet minute of the whole market is rare; a long one marks a collector outage."""
    ts = [r[0] for r in conn.execute("SELECT DISTINCT ts FROM trade_tick WHERE ts >= ? AND ts < ? ORDER BY ts", (day, day + "~"))]
    times = [datetime.fromisoformat(t) for t in ts]
    out = []
    for open_t, close_t in SESSIONS:
        tz = times[0].tzinfo if times else config.TZ
        lo = datetime.fromisoformat(day).replace(hour=open_t.hour, minute=open_t.minute, second=0, microsecond=0, tzinfo=tz)
        hi = datetime.fromisoformat(day).replace(hour=close_t.hour, minute=close_t.minute, second=0, microsecond=0, tzinfo=tz)
        inside = [t for t in times if lo <= t < hi]
        marks = [lo] + inside + [hi]
        for a, b in zip(marks, marks[1:]):
            secs = (b - a).total_seconds()
            if secs >= min_seconds:
                out.append((f"{day}T{a:%H:%M:%S}", f"{day}T{b:%H:%M:%S}", secs))
    return pd.DataFrame(out, columns=["start", "end", "seconds"])


def reconcile_vs_gaps(conn: sqlite3.Connection, day: str) -> pd.DataFrame:
    """Per symbol reconciled with securitiesSummary (daily_summary, kind 'symbol'): websocket quantity (sum of qty), REST totalMatch, diff = ws - REST, the shares of the
    gaps of that symbol, residual = diff + gap_shares (0: the gaps explain the whole difference), the last total_vol of the day, and `explained` = residual == 0."""
    rest = {r[0]: int(r[1]) for r in conn.execute("SELECT code, total_match FROM daily_summary WHERE kind = 'symbol' AND trading_date = ? AND total_match IS NOT NULL", (day,))}
    cols = ["symbol", "board", "ws_qty", "rest_total_match", "diff", "gap_shares", "residual", "explained", "last_total_vol"]
    if not rest:
        return pd.DataFrame(columns=cols)
    df = _ticks(conn, day)
    ws = df.groupby("symbol")["qty"].sum()
    last = df[df["total_vol"].notna()].groupby("symbol")["total_vol"].last()
    gaps = find_gaps(conn, day).groupby("symbol")["gap_shares"].sum()
    boards = _boards(conn)
    rows = []
    for sym in sorted(rest, key=lambda s: (boards.get(s) or "", s)):
        w = int(ws.get(sym, 0))
        diff = w - rest[sym]
        gap = int(gaps.get(sym, 0))
        resid = diff + gap
        rows.append((sym, boards.get(sym), w, rest[sym], diff, gap, resid, resid == 0, int(last.get(sym, 0)) if sym in last.index else 0))
    return pd.DataFrame(rows, columns=cols)


def compare_with_estimate(rec: pd.DataFrame) -> dict:
    """Totals of a reconcile_vs_gaps table: REST total, difference ws - REST, gap shares and both as a share of the REST total."""
    rest_total = int(rec["rest_total_match"].sum())
    diff = int(rec["diff"].sum())
    gap = int(rec["gap_shares"].sum())
    return {"rest_total": rest_total, "diff": diff, "gap_shares": gap, "diff_share_of_rest": diff / rest_total if rest_total else float("nan"),
            "gap_share_of_rest": gap / rest_total if rest_total else float("nan")}


INDEX_OF_BOARD = {"HOSE": "VNINDEX", "HNX": "HNXINDEX", "UPCOM": "UPCOMINDEX"}


def index_vs_gaps(conn: sqlite3.Connection, day: str) -> pd.DataFrame:
    """Per board that has an index row in daily_summary (kind 'index'): websocket quantity of the board's symbols, REST totalMatch of the index, diff = ws - REST, the shares
    of the board's gaps and residual = diff + gap_shares. A residual near 0 means the gaps explain the index difference; the rest is the difference of the sets of securities
    the index and the collector cover [Kiểm tra]. The index difference is only recorded, it is not evidence of lost data by itself."""
    cols = ["board", "index", "ws_qty", "rest_total_match", "diff", "gap_shares", "residual"]
    rest = {r[0]: int(r[1]) for r in conn.execute("SELECT code, total_match FROM daily_summary WHERE kind = 'index' AND trading_date = ? AND total_match IS NOT NULL", (day,))}
    if not rest:
        return pd.DataFrame(columns=cols)
    boards = _boards(conn)
    qty = _ticks(conn, day).groupby("symbol")["qty"].sum()
    ws: dict[str, int] = {}
    for sym, q in qty.items():
        ws[boards.get(sym)] = ws.get(boards.get(sym), 0) + int(q)
    gaps = summarize_by_board(find_gaps(conn, day), day).set_index("board")["gap_shares"]
    rows = []
    for b in config.BOARDS:
        code = INDEX_OF_BOARD[b]
        if code in rest:
            diff = ws.get(b, 0) - rest[code]
            rows.append((b, code, ws.get(b, 0), rest[code], diff, int(gaps.get(b, 0)), diff + int(gaps.get(b, 0))))
    return pd.DataFrame(rows, columns=cols)


def estimated_value(gaps: pd.DataFrame, symbols) -> int:
    """Estimated value (VND) of the gaps of `symbols` (gap shares x price of the tick that exposes each gap): an estimate, not a measured value."""
    sel = gaps[gaps["symbol"].isin(list(symbols))] if not gaps.empty else gaps
    return int(sel["est_value"].sum()) if len(sel) else 0
