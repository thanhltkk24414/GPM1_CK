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
