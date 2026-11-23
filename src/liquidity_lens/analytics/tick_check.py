"""Integrity check of metrics_1m.spread_ticks (read-only): is the spread a whole number of price steps, per board and session?

spread_ticks = (ask1 - bid1) / tick_size(mid, board). With the right tick table nearly every row is a whole number >= 1; a high share of
fractions or of values below 1 means the table is wrong for those symbols (for example an ETF or a warrant with a 10 VND step mixed in).
The tolerance is 1e-6. The bid, ask and mid shown for an example are DERIVED from spread_abs, spread_bps and spread_ticks (the table does not store them).
"""
from __future__ import annotations

import sqlite3

import numpy as np
import pandas as pd

TOL = 1e-6
COLUMNS = ["day", "board", "n", "non_integer_pct", "below_1_pct", "eq1_pct", "eq2_pct", "eq3_pct", "ge4_pct"]


def _load(conn: sqlite3.Connection) -> pd.DataFrame:
    df = pd.read_sql_query(
        "SELECT m.symbol AS symbol, m.minute AS minute, m.spread_abs AS spread_abs, m.spread_bps AS spread_bps, m.spread_ticks AS spread_ticks, "
        "COALESCE(b.board, '?') AS board FROM metrics_1m m LEFT JOIN symbol_board b ON b.symbol = m.symbol WHERE m.spread_ticks IS NOT NULL", conn)
    df["day"] = df["minute"].str[:10]
    return df


def tick_quality(conn: sqlite3.Connection) -> pd.DataFrame:
    """One row per (day, board) with rows that have a spread_ticks: n, % not a whole number, % below 1, and the share (%) equal to 1, 2, 3 and >= 4 ticks."""
    df = _load(conn)
    if df.empty:
        return pd.DataFrame(columns=COLUMNS)
    x = df["spread_ticks"].astype(float)
    df = df.assign(non_integer=(x - x.round()).abs() > TOL, below_1=x < 1 - TOL, eq1=(x - 1).abs() <= TOL, eq2=(x - 2).abs() <= TOL,
                   eq3=(x - 3).abs() <= TOL, ge4=x >= 4 - TOL)
    g = df.groupby(["day", "board"])
    out = g.size().rename("n").to_frame()
    for flag, name in (("non_integer", "non_integer_pct"), ("below_1", "below_1_pct"), ("eq1", "eq1_pct"), ("eq2", "eq2_pct"), ("eq3", "eq3_pct"), ("ge4", "ge4_pct")):
        out[name] = 100.0 * g[flag].mean()
    return out.reset_index()[COLUMNS]


def boards_over_limit(table: pd.DataFrame, limit_pct: float = 0.1) -> list[str]:
    """Boards whose share of non-integer spread_ticks (all sessions together, weighted by rows) is above `limit_pct` percent."""
    if table is None or table.empty:
        return []
    w = table.assign(bad=table["n"] * table["non_integer_pct"] / 100.0).groupby("board")[["bad", "n"]].sum()
    return sorted(w.index[(100.0 * w["bad"] / w["n"]) > limit_pct].tolist())


def non_integer_examples(conn: sqlite3.Connection, limit: int = 20) -> pd.DataFrame:
    """Rows whose spread_ticks is not a whole number, the biggest deviations first: symbol, minute, board, bid1, ask1, mid, tick_used, spread_ticks."""
    cols = ["symbol", "minute", "board", "bid1", "ask1", "mid", "tick_used", "spread_ticks"]
    df = _load(conn)
    x = df["spread_ticks"].astype(float)
    df = df[(x - x.round()).abs() > TOL].copy()
    if df.empty:
        return pd.DataFrame(columns=cols)
    df["dev"] = (df["spread_ticks"] - df["spread_ticks"].round()).abs()
    df["mid"] = df["spread_abs"] / df["spread_bps"] * 10_000
    df["bid1"] = df["mid"] - df["spread_abs"] / 2
    df["ask1"] = df["mid"] + df["spread_abs"] / 2
    df["tick_used"] = df["spread_abs"] / df["spread_ticks"]
    df = df.sort_values(["dev", "board", "symbol", "minute"], ascending=[False, True, True, True]).head(limit)
    return df[cols].reset_index(drop=True)


# ---------------------------------------------------------------------------------------- check against the raw bid1 and ask1
def verify_from_snapshots(conn: sqlite3.Connection, days: list[str] | None = None) -> pd.DataFrame:
    """Recompute the spread in ticks of every stored minute bar from the ORIGINAL bid1 and ask1 of `book_snapshot` (not from the stored spread).

    The snapshot of a bar is the last one of the symbol in that minute whose ask1 - bid1 equals the bar's spread_abs. Columns: symbol, minute, board,
    bid1, ask1, ticks_raw (finance.metrics.ticks_between), stored (metrics_1m.spread_ticks), stored_ok (stored equals ticks_raw within 1e-6).
    Bars whose snapshot is not found are left out; their number is in `result.attrs["n_unmatched"]`."""
    from liquidity_lens.finance.metrics import ticks_between

    all_days = [r[0] for r in conn.execute("SELECT DISTINCT substr(minute, 1, 10) FROM metrics_1m ORDER BY 1")]
    boards = dict(conn.execute("SELECT symbol, board FROM symbol_board").fetchall())
    parts, unmatched = [], 0
    for day in (days or all_days):
        m = pd.read_sql_query("SELECT symbol, minute, spread_abs, spread_ticks AS stored FROM metrics_1m WHERE minute LIKE ? AND spread_ticks IS NOT NULL",
                              conn, params=(day + "%",))
        s = pd.read_sql_query("SELECT symbol, ts, bid_p1 AS bid1, ask_p1 AS ask1 FROM book_snapshot WHERE ts >= ? AND ts < ? AND bid_p1 IS NOT NULL AND ask_p1 IS NOT NULL",
                              conn, params=(day, day + "T99"))
        m["m16"], s["m16"] = m["minute"].str[:16], s["ts"].str[:16]
        j = m.merge(s, on=["symbol", "m16"], how="inner")
        j = j[(j["ask1"] - j["bid1"]) == j["spread_abs"]].sort_values("ts").drop_duplicates(["symbol", "minute"], keep="last")
        unmatched += len(m) - len(j)
        parts.append(j)
    out = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["symbol", "minute", "bid1", "ask1", "stored"])
    out["board"] = out["symbol"].map(boards)
    out["ticks_raw"] = [ticks_between(b, a, bd, sy) for b, a, bd, sy in zip(out["bid1"], out["ask1"], out["board"], out["symbol"])]
    out["stored_ok"] = ((out["stored"] - out["ticks_raw"]).abs() <= TOL)
    out = out[["symbol", "minute", "board", "bid1", "ask1", "ticks_raw", "stored", "stored_ok"]].reset_index(drop=True)
    out.attrs["n_unmatched"] = unmatched
    return out


def raw_summary(out: pd.DataFrame) -> dict:
    """Counts of a verify_from_snapshots result: n (bars with a snapshot found), n_unmatched, n_stored_differs, n_non_integer_raw and its share in %."""
    x = out["ticks_raw"].astype(float)
    non_int = int(((x - x.round()).abs() > TOL).sum())
    return {"n": len(out), "n_unmatched": int(out.attrs.get("n_unmatched", 0)), "n_stored_differs": int((~out["stored_ok"]).sum()),
            "n_non_integer_raw": non_int, "non_integer_raw_pct": 100.0 * non_int / len(out) if len(out) else 0.0}


def non_integer_raw_examples(out: pd.DataFrame, limit: int = 20) -> pd.DataFrame:
    """Bars whose ticks counted from the raw bid1 and ask1 are not a whole number (a price off the step grid), biggest deviation first."""
    x = out["ticks_raw"].astype(float)
    bad = out[(x - x.round()).abs() > TOL].copy()
    bad["dev"] = (bad["ticks_raw"] - bad["ticks_raw"].round()).abs()
    return bad.sort_values(["dev", "symbol", "minute"], ascending=[False, True, True]).head(limit).drop(columns="dev").reset_index(drop=True)
