"""Read-only query layer for the dashboard (docs/design.md section 5: the dashboard only reads SQLite).

Rules every function follows:
- It only reads. The database is opened with SQLite URI ``mode=ro`` (and ``PRAGMA query_only``); nothing here can write,
  call the network or touch credentials.
- The session flag of a snapshot is the EFFECTIVE flag of the symbol's own board (``session_flag`` table by board, then
  the per-board fallback schedule), never the ``book_snapshot.session_flag`` column, which holds the HOSE flag for every
  symbol (design.md 1.1).
- No data, a missing table or an unknown symbol gives an EMPTY DataFrame with the documented columns and dtypes, not an
  exception. Only an unusable database file raises ``DatabaseUnavailable`` so the caller can show a clear message.
- Timestamps are returned as tz-aware pandas Timestamps in Asia/Ho_Chi_Minh; prices are integer VND.
- ``metrics_1m`` and ``alerts`` are derived tables written by ``scripts/materialize.py``; before materialize they are
  empty, and so are the results built from them.
"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Callable, Sequence

import pandas as pd

from liquidity_lens import config
from liquidity_lens.analytics import gap_report
from liquidity_lens.analytics.calibration import calibrate_thresholds
from liquidity_lens.analytics.materialize import effective_flag_at
from liquidity_lens.analytics import slippage as sl
from liquidity_lens.analytics import validation as val
from liquidity_lens.analytics.sessions import BoardFlagTimeline
from liquidity_lens.finance.orderbook import Level
from liquidity_lens.data.symbol_board import load_symbol_board

TZ_NAME = "Asia/Ho_Chi_Minh"
RECENT_FRAME_SCAN_LIMIT = 300_000   # newest raw_message rows examined when counting recent frames

# column -> kind. Kinds: str, float, int, Int (nullable int), ts, date, bool.
_SPEC_DAYS = {"day": "date"}
_SPEC_SYMBOLS = {"symbol": "str", "board": "str"}
_SPEC_RANKING = {
    "rank": "int", "symbol": "str", "board": "str", "spread_bps_median": "float", "spread_ticks_median": "float",
    "depth_bid3_median": "float", "depth_ask3_median": "float", "depth_vnd3_median": "float", "volume_total": "int", "n_bars": "int",
    "slip_buy_100m_median": "float", "slip_sell_100m_median": "float", "slip_buy_1b_median": "float", "slip_sell_1b_median": "float",
    "depth_ok_100m_pct": "float", "depth_ok_1b_pct": "float",
}
_SPEC_SERIES = {
    "minute": "ts", "spread_bps": "float", "obi1": "float", "obi3": "float", "depth_bid3": "Int", "depth_ask3": "Int",
    "volume": "Int", "z_obi3": "float", "z_spread_bps": "float", "z_volume": "float", "session_flag": "str",
}
_SPEC_BOOK = {
    "level": "int", "bid_price": "Int", "bid_qty": "Int", "ask_price": "Int", "ask_qty": "Int",
    "snapshot_ts": "ts", "session_flag": "str", "quality_flags": "str",
}
_SPEC_ALERTS = {
    "minute": "ts", "symbol": "str", "board": "str", "metric": "str", "value": "float", "z": "float",
    "severity": "str", "message": "str",
}
_SPEC_EPISODES = {
    "symbol": "str", "board": "str", "metric": "str", "start": "ts", "end": "ts", "n_alerts": "int",
    "duration_minutes": "int", "peak_z": "float", "peak_severity": "str",
}
_SPEC_THRESHOLDS = {
    "metric": "str", "watch": "float", "alert": "float", "n_obs": "int", "n_sessions": "int", "provisional": "bool",
    "calibration_dates": "str",
}
_SPEC_TRENDS = {"symbol": "str", "spread_trend": "obj", "volume_trend": "obj"}
_SPEC_TIMELINE = {"minute": "ts", "n_bars": "int", "volume": "int", "spread_median": "float", "n_alerts": "int"}
TREND_BLOCKS = 12            # 09:00 to 15:00 in 30-minute blocks
_SPEC_STATUS = {
    "last_received_at": "ts", "age_seconds": "float", "frames_recent": "int", "window_minutes": "int",
    "frames_total": "int", "last_event": "str", "last_event_at": "ts", "has_data": "bool",
}
_SPEC_SLIPPAGE = {"side": "str", "q": "int", "vwap": "float", "slippage_bps": "float", "filled_qty": "int", "levels_used": "int",
                  "reason": "str", "snapshot_ts": "ts"}
_SPEC_SLIPPAGE_RANKING = {"symbol": "str", "slippage_buy_bps": "float", "snapshot_ts": "ts", "reason": "str"}
_SPEC_WINDOW_STATS = {"symbol": "str", "obi3_median": "float", "n_bars": "int"}
_SPEC_TRADE_SUMMARY = {"symbol": "str", "board": "str", "last_price": "Int", "trade_value": "Int", "trade_qty": "Int", "n_trades": "int"}
_SPEC_DAY_BARS = {"symbol": "str", "board": "str", "minute": "ts", "spread_bps": "float", "obi3": "float", "volume": "int"}
_SPEC_GAPS = {"kind": "str", "start": "str", "end": "str", "seconds": "Int", "count": "int"}
DAY_COLUMNS = list(_SPEC_DAYS)
SYMBOL_COLUMNS = list(_SPEC_SYMBOLS)
RANKING_COLUMNS = list(_SPEC_RANKING)
SERIES_COLUMNS = list(_SPEC_SERIES)
BOOK_COLUMNS = list(_SPEC_BOOK)
ALERT_COLUMNS = list(_SPEC_ALERTS)
EPISODE_COLUMNS = list(_SPEC_EPISODES)
THRESHOLD_COLUMNS = list(_SPEC_THRESHOLDS)
TREND_COLUMNS = list(_SPEC_TRENDS)
TIMELINE_COLUMNS = list(_SPEC_TIMELINE)
STATUS_COLUMNS = list(_SPEC_STATUS)
GAP_COLUMNS = list(_SPEC_GAPS)
DAY_BARS_COLUMNS = list(_SPEC_DAY_BARS)
TRADE_SUMMARY_COLUMNS = list(_SPEC_TRADE_SUMMARY)
WINDOW_STATS_COLUMNS = list(_SPEC_WINDOW_STATS)
SLIPPAGE_COLUMNS = list(_SPEC_SLIPPAGE)
SLIPPAGE_RANKING_COLUMNS = list(_SPEC_SLIPPAGE_RANKING)


class DatabaseUnavailable(Exception):
    """The database file is missing or is not a readable SQLite database."""


# ------------------------------------------------------------------------------------------ plumbing
def connect_ro(path: str | Path) -> sqlite3.Connection:
    """Open `path` read-only. Never creates the file. Raises DatabaseUnavailable if it is missing or not SQLite."""
    p = Path(path)
    if not p.is_file():
        raise DatabaseUnavailable(f"database file not found: {p}")
    try:
        conn = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
    except sqlite3.DatabaseError as exc:
        raise DatabaseUnavailable(f"cannot open {p} as a SQLite database: {exc}") from exc
    return conn


def _rows(conn: sqlite3.Connection, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
    """Run a SELECT. A missing table or column (database from before a feature) gives no rows; a damaged file raises
    DatabaseUnavailable."""
    try:
        return conn.execute(sql, tuple(params)).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc) or "no such column" in str(exc):
            return []
        raise DatabaseUnavailable(f"query failed: {exc}") from exc
    except sqlite3.DatabaseError as exc:
        raise DatabaseUnavailable(f"query failed: {exc}") from exc


def _ts_series(values: Sequence[Any]) -> pd.Series:
    if len(values) == 0:
        return pd.Series([], dtype=f"datetime64[ns, {TZ_NAME}]")
    return pd.to_datetime(pd.Series(values), utc=True, format="ISO8601").dt.tz_convert(TZ_NAME)


def _frame(data: dict[str, Sequence[Any]], spec: dict[str, str]) -> pd.DataFrame:
    """DataFrame with exactly the columns and dtypes of `spec`, whether or not `data` has rows."""
    cols: dict[str, pd.Series] = {}
    for name, kind in spec.items():
        vals = list(data.get(name, ()))
        if kind == "ts":
            s = _ts_series(vals)
        elif kind == "float":
            s = pd.Series(vals, dtype="float64")
        elif kind == "int":
            s = pd.Series(vals, dtype="int64")
        elif kind == "obj":
            s = pd.Series(vals, dtype="object")
        elif kind == "bool":
            s = pd.Series(vals, dtype="bool")
        elif kind == "Int":
            s = pd.Series(vals, dtype="Int64")
        else:  # str, date
            s = pd.Series(vals, dtype="object")
        cols[name] = s.reset_index(drop=True)
    return pd.DataFrame(cols, columns=list(spec))


def _empty(spec: dict[str, str]) -> pd.DataFrame:
    return _frame({}, spec)


def _from_df(df: pd.DataFrame, spec: dict[str, str]) -> pd.DataFrame:
    return _frame({c: df[c].tolist() if c in df else [] for c in spec}, spec) if len(df) else _empty(spec)


def _board_map(conn: sqlite3.Connection) -> dict[str, str] | None:
    """{symbol: board}; None when the mapping is absent or empty (legacy database: every symbol is HOSE, as in
    materialize)."""
    return load_symbol_board(conn) or None


def _board_of(mapping: dict[str, str] | None, symbol: str) -> str | None:
    return config.DEFAULT_BOARD if mapping is None else mapping.get(symbol)


def _iso_ms(ts: datetime) -> str:
    return ts.astimezone(config.TZ).isoformat(timespec="milliseconds")


def _day_prefix(day: date) -> str:
    return day.isoformat() + "%"


# ------------------------------------------------------------------------------------------ filters
def available_days(conn: sqlite3.Connection) -> pd.DataFrame:
    """Trading days that have minute bars. Columns: day (datetime.date), ascending."""
    rows = _rows(conn, "SELECT DISTINCT substr(minute, 1, 10) AS d FROM metrics_1m ORDER BY d")
    return _frame({"day": [date.fromisoformat(r["d"]) for r in rows]}, _SPEC_DAYS)


def list_symbols(conn: sqlite3.Connection, day: date, board: str | None = None) -> pd.DataFrame:
    """Symbols that have minute bars on `day`, with their board (None if not in symbol_board)."""
    mapping = _board_map(conn)
    rows = _rows(conn, "SELECT DISTINCT symbol FROM metrics_1m WHERE minute LIKE ? ORDER BY symbol", (_day_prefix(day),))
    pairs = [(r["symbol"], _board_of(mapping, r["symbol"])) for r in rows]
    if board is not None:
        pairs = [p for p in pairs if p[1] == board]
    return _frame({"symbol": [p[0] for p in pairs], "board": [p[1] for p in pairs]}, _SPEC_SYMBOLS)


# ------------------------------------------------------------------------------------------ (a) ranking
_SLIP_COLUMNS = ("slip_buy_100m", "slip_sell_100m", "slip_buy_1b", "slip_sell_1b")


def liquidity_ranking(conn: sqlite3.Connection, day: date, board: str | None = None, window: tuple[str, str] | None = None) -> pd.DataFrame:
    """Liquidity ranking of one day, optionally one board. One row per symbol with minute bars.

    Columns: rank (1 = best), symbol, board, spread_bps_median (median of the minute bars' spread_bps),
    spread_ticks_median (median spread in price steps; NaN when the minute bars have none), depth_bid3_median / depth_ask3_median (median shares on the
    best 3 levels per side), depth_vnd3_median (median of bid + ask value of the best 3 levels, VND), volume_total (shares matched in
    continuous trading, from the bars: opening auction match excluded, see design.md), n_bars.
    Order: spread_bps_median ascending (tighter = more liquid), then total 3-level depth descending, then symbol.
    The ranking describes quoted liquidity of the visible book; it is not a price forecast or a recommendation.
    `window` = ("HH:MM", "HH:MM") (inclusive) keeps only the bars of that part of the day; None (default) is the whole day, as before.
    """
    have = {r[1] for r in conn.execute("PRAGMA table_info(metrics_1m)")}
    slip_sql = ", ".join(c if c in have else f"NULL AS {c}" for c in _SLIP_COLUMNS)       # an older database has no slippage columns yet: empty, not an error
    rows = _rows(
        conn,
        "SELECT symbol, spread_bps, spread_ticks, depth_bid3, depth_ask3, depth_val_bid3 + depth_val_ask3, volume, " + slip_sql
        + " FROM metrics_1m WHERE minute LIKE ?" + (" AND substr(minute, 12, 5) BETWEEN ? AND ?" if window else ""),
        (_day_prefix(day), *(window or ())),
    )
    if not rows:
        return _empty(_SPEC_RANKING)
    mapping = _board_map(conn)
    df = pd.DataFrame([tuple(r) for r in rows], columns=["symbol", "spread_bps", "spread_ticks", "depth_bid3", "depth_ask3", "depth_vnd3", "volume", *_SLIP_COLUMNS])
    df[list(_SLIP_COLUMNS)] = df[list(_SLIP_COLUMNS)].astype("float64")
    df["board"] = [_board_of(mapping, s) for s in df["symbol"]]
    if board is not None:
        df = df[df["board"] == board]
    if df.empty:
        return _empty(_SPEC_RANKING)
    g = df.groupby("symbol", sort=True)
    out = pd.DataFrame({
        "board": g["board"].first(),
        "spread_bps_median": g["spread_bps"].median(),
        "spread_ticks_median": g["spread_ticks"].median(),
        "depth_bid3_median": g["depth_bid3"].median(),
        "depth_ask3_median": g["depth_ask3"].median(),
        "depth_vnd3_median": g["depth_vnd3"].median(),
        "volume_total": g["volume"].sum(),
        "n_bars": g["volume"].size(),
        "slip_buy_100m_median": g["slip_buy_100m"].median(), "slip_sell_100m_median": g["slip_sell_100m"].median(),
        "slip_buy_1b_median": g["slip_buy_1b"].median(), "slip_sell_1b_median": g["slip_sell_1b"].median(),
        "depth_ok_100m_pct": 100.0 * g["slip_buy_100m"].count() / g["volume"].size(),
        "depth_ok_1b_pct": 100.0 * g["slip_buy_1b"].count() / g["volume"].size(),
    }).reset_index()
    for col, pct in (("slip_buy_100m", "depth_ok_100m_pct"), ("slip_buy_1b", "depth_ok_1b_pct")):
        if col not in have:                                  # no such column in this database: unknown, not 0%
            out[pct] = float("nan")
    out["_depth"] = out["depth_bid3_median"].fillna(0) + out["depth_ask3_median"].fillna(0)
    out = out.sort_values(["spread_bps_median", "_depth", "symbol"], ascending=[True, False, True], na_position="last")
    out["rank"] = range(1, len(out) + 1)
    return _from_df(out, _SPEC_RANKING)


# ------------------------------------------------------------------------------------------ (b) series
def symbol_series(conn: sqlite3.Connection, symbol: str, day: date) -> pd.DataFrame:
    """Minute bars of one symbol on `day`, ascending by minute.

    Columns: minute, spread_bps, obi1, obi3, depth_bid3, depth_ask3, volume, z_obi3, z_spread_bps, z_volume and
    session_flag = effective flag of the symbol's board at the first second of that minute (None for a symbol outside
    symbol_board). Bars exist only in continuous matching, so the flag is normally LO; at a flag change inside the
    minute (e.g. UPCOM 13:00:01) it can still show the previous phase. z columns are descriptive statistics.
    """
    rows = _rows(
        conn,
        "SELECT minute, spread_bps, obi1, obi3, depth_bid3, depth_ask3, volume, z_obi3, z_spread_bps, z_volume "
        "FROM metrics_1m WHERE symbol = ? AND minute LIKE ? ORDER BY minute",
        (symbol, _day_prefix(day)),
    )
    if not rows:
        return _empty(_SPEC_SERIES)
    board = _board_of(_board_map(conn), symbol)
    timeline = BoardFlagTimeline.load(conn, day)
    data: dict[str, list] = {c: [] for c in _SPEC_SERIES if c != "session_flag"}
    flags: list[str | None] = []
    for r in rows:
        for c in data:
            data[c].append(r[c])
        start = datetime.fromisoformat(r["minute"]).astimezone(config.TZ)
        flags.append(effective_flag_at(timeline, board, _iso_ms(start), start))
    data["session_flag"] = flags
    return _frame(data, _SPEC_SERIES)


# ------------------------------------------------------------------------------------------ (c) book
def book_at(conn: sqlite3.Connection, symbol: str, at: datetime) -> pd.DataFrame:
    """Three-level order book of `symbol`: the latest stored snapshot at or before `at` on the same day.

    One row per level (1..3). Columns: level, bid_price, bid_qty, ask_price, ask_qty (nullable: a side can have fewer
    than 3 levels), snapshot_ts (the snapshot's own time, which can be earlier than `at`), session_flag (effective flag
    of the symbol's board at snapshot_ts), quality_flags (collector's flags, e.g. EMPTY_BID). Empty if there is no
    snapshot that day up to `at`. Duplicate frames are not stored (design.md 3), so the book is the last CHANGE.
    """
    at = at.astimezone(config.TZ) if at.tzinfo else at.replace(tzinfo=config.TZ)
    day = at.date()
    rows = _rows(
        conn,
        "SELECT * FROM book_snapshot WHERE symbol = ? AND ts >= ? AND ts <= ? ORDER BY ts DESC, rowid DESC LIMIT 1",
        (symbol, day.isoformat(), _iso_ms(at)),
    )
    if not rows:
        return _empty(_SPEC_BOOK)
    r = rows[0]
    ts = datetime.fromisoformat(r["ts"]).astimezone(config.TZ)
    board = _board_of(_board_map(conn), symbol)
    flag = effective_flag_at(BoardFlagTimeline.load(conn, day), board, _iso_ms(ts), ts)
    return _frame({
        "level": [1, 2, 3],
        "bid_price": [r[f"bid_p{i}"] for i in (1, 2, 3)], "bid_qty": [r[f"bid_q{i}"] for i in (1, 2, 3)],
        "ask_price": [r[f"ask_p{i}"] for i in (1, 2, 3)], "ask_qty": [r[f"ask_q{i}"] for i in (1, 2, 3)],
        "snapshot_ts": [r["ts"]] * 3, "session_flag": [flag] * 3, "quality_flags": [r["flags"] or ""] * 3,
    }, _SPEC_BOOK)


# ------------------------------------------------------------------------------------------ (d) alerts
def alerts_list(
    conn: sqlite3.Connection,
    day: date | None = None,
    board: str | None = None,
    symbol: str | None = None,
    metric: str | None = None,
) -> pd.DataFrame:
    """Statistical-anomaly alerts, ascending by minute, symbol, metric. Filters are optional.

    Columns: minute, symbol, board, metric (obi3 / spread_bps / volume), value, z, severity (WATCH / ALERT), message.
    An alert only says a value is unusual relative to the symbol's own recent minutes; it is not a forecast.
    """
    where, params = [], []
    if day is not None:
        where.append("minute LIKE ?")
        params.append(_day_prefix(day))
    if symbol is not None:
        where.append("symbol = ?")
        params.append(symbol)
    if metric is not None:
        where.append("metric = ?")
        params.append(metric)
    sql = "SELECT minute, symbol, metric, value, z, severity, message FROM alerts"
    if where:
        sql += " WHERE " + " AND ".join(where)
    rows = _rows(conn, sql + " ORDER BY minute, symbol, metric", params)
    if not rows:
        return _empty(_SPEC_ALERTS)
    mapping = _board_map(conn)
    df = pd.DataFrame([tuple(r) for r in rows],
                      columns=["minute", "symbol", "metric", "value", "z", "severity", "message"])
    df["board"] = [_board_of(mapping, s) for s in df["symbol"]]
    if board is not None:
        df = df[df["board"] == board]
    return _from_df(df, _SPEC_ALERTS)


def alert_episodes(
    conn: sqlite3.Connection,
    day: date | None = None,
    board: str | None = None,
    symbol: str | None = None,
    metric: str | None = None,
    gap_minutes: int = 5,
) -> pd.DataFrame:
    """Alerts merged into episodes, grouped IN SQL with window functions: alerts of the same symbol and metric at most `gap_minutes` apart are one episode
    (same rule as analytics.calibration.count_episodes). The alerts table is not changed. `alert_episodes_pandas` is the reference that the tests compare with.

    Columns: symbol, board, metric, start, end, n_alerts, duration_minutes (end - start + 1: a one-minute episode lasts 1 minute), peak_z (signed z of the
    alert with the largest |z|; the earliest one on a tie), peak_severity (ALERT if any alert of the episode is ALERT, else WATCH).
    Order: start, symbol, metric. A volume episode means volume rose unusually (volume z-scores are never very negative).
    """
    where, params = [], []
    if day is not None:
        where.append("minute LIKE ?")
        params.append(_day_prefix(day))
    if symbol is not None:
        where.append("symbol = ?")
        params.append(symbol)
    if metric is not None:
        where.append("metric = ?")
        params.append(metric)
    sql = f"""
    WITH a AS (SELECT symbol, metric, minute, z, severity, CAST(strftime('%s', substr(minute, 1, 19)) AS INTEGER) AS t
               FROM alerts{(' WHERE ' + ' AND '.join(where)) if where else ''}),
    f AS (SELECT *, CASE WHEN LAG(t) OVER w IS NULL OR t - LAG(t) OVER w > ? THEN 1 ELSE 0 END AS new_ep
          FROM a WINDOW w AS (PARTITION BY symbol, metric ORDER BY t)),
    e AS (SELECT *, SUM(new_ep) OVER (PARTITION BY symbol, metric ORDER BY t ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS ep FROM f),
    r AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY symbol, metric, ep ORDER BY ABS(z) DESC, t) AS rn FROM e)
    SELECT symbol, metric, MIN(minute) AS start, MAX(minute) AS stop, COUNT(*) AS n_alerts, MAX(CASE WHEN severity = 'ALERT' THEN 1 ELSE 0 END) AS has_alert,
           MAX(CASE WHEN rn = 1 THEN z END) AS peak_z
    FROM r GROUP BY symbol, metric, ep"""
    rows = _rows(conn, sql, (*params, gap_minutes * 60))
    if not rows:
        return _empty(_SPEC_EPISODES)
    mapping = _board_map(conn)
    df = pd.DataFrame([tuple(r) for r in rows], columns=["symbol", "metric", "start", "end", "n_alerts", "has_alert", "peak_z"])
    df["start"], df["end"] = _ts_series(df["start"].tolist()), _ts_series(df["end"].tolist())
    df["board"] = [_board_of(mapping, s) for s in df["symbol"]]
    if board is not None:
        df = df[df["board"] == board]
        if df.empty:
            return _empty(_SPEC_EPISODES)
    df["duration_minutes"] = ((df["end"] - df["start"]).dt.total_seconds() // 60).astype(int) + 1
    df["peak_severity"] = ["ALERT" if x else "WATCH" for x in df["has_alert"]]
    df["peak_z"] = df["peak_z"].astype(float)
    out = df.sort_values(["start", "symbol", "metric"]).reset_index(drop=True)
    return _from_df(out, _SPEC_EPISODES)


EPISODE_COLUMNS = list(_SPEC_EPISODES)


def alert_episodes_pandas(
    conn: sqlite3.Connection,
    day: date | None = None,
    board: str | None = None,
    symbol: str | None = None,
    metric: str | None = None,
    gap_minutes: int = 5,
) -> pd.DataFrame:
    """REFERENCE implementation (pandas) of `alert_episodes`, kept so that a test proves the SQL version gives the same frame. Alerts merged into episodes: alerts of the same symbol and metric at most `gap_minutes` apart are one episode
    (same rule as analytics.calibration.count_episodes). The alerts table is not changed.

    Columns: symbol, board, metric, start, end, n_alerts, duration_minutes (end - start + 1: a one-minute episode lasts 1 minute), peak_z (signed z of the
    alert with the largest |z|), peak_severity (ALERT if any alert of the episode is ALERT, else WATCH).
    Order: start, symbol, metric. A volume episode means volume rose unusually (volume z-scores are never very negative).
    """
    a = alerts_list(conn, day=day, board=board, symbol=symbol, metric=metric)
    if a.empty:
        return _empty(_SPEC_EPISODES)
    a = a.sort_values(["symbol", "metric", "minute"]).reset_index(drop=True)
    gap = a.groupby(["symbol", "metric"])["minute"].diff()
    a["episode"] = ((gap.isna()) | (gap > pd.Timedelta(minutes=gap_minutes))).cumsum()
    rows = []
    for _, g in a.groupby("episode", sort=False):
        peak = g.loc[g["z"].abs().idxmax()]
        start, end = g["minute"].min(), g["minute"].max()
        rows.append({
            "symbol": g["symbol"].iloc[0], "board": g["board"].iloc[0], "metric": g["metric"].iloc[0],
            "start": start, "end": end, "n_alerts": len(g), "duration_minutes": int((end - start).total_seconds() // 60) + 1,
            "peak_z": float(peak["z"]), "peak_severity": "ALERT" if (g["severity"] == "ALERT").any() else "WATCH",
        })
    out = pd.DataFrame(rows).sort_values(["start", "symbol", "metric"]).reset_index(drop=True)
    return _from_df(out, _SPEC_EPISODES)


def alert_thresholds(conn: sqlite3.Connection, dates: Sequence[str] | None = None) -> pd.DataFrame:
    """Per-metric alert thresholds (percentiles of |z|) computed from the calibration sessions, read-only.

    Columns: metric, watch, alert, n_obs, n_sessions (calibration sessions that had z-scores), provisional (fewer than
    config.THRESHOLD_FINAL_MIN_SESSIONS sessions: in-sample, not final), calibration_dates. Uses `dates` or
    config.CALIBRATION_DATES; if that list changed after the last materialize, the alerts table may have been written
    with other thresholds. Empty when no calibration session has z-scores.
    """
    cal_dates = list(dates) if dates is not None else list(config.CALIBRATION_DATES)
    try:
        t = calibrate_thresholds(conn, cal_dates)
    except sqlite3.OperationalError:
        return _empty(_SPEC_THRESHOLDS)
    if not t.by_metric:
        return _empty(_SPEC_THRESHOLDS)
    return _frame({
        "metric": list(t.by_metric), "watch": [m.watch for m in t.by_metric.values()],
        "alert": [m.alert for m in t.by_metric.values()], "n_obs": [m.n_obs for m in t.by_metric.values()],
        "n_sessions": [len(t.dates)] * len(t.by_metric), "provisional": [t.provisional] * len(t.by_metric),
        "calibration_dates": [",".join(t.dates)] * len(t.by_metric),
    }, _SPEC_THRESHOLDS)


def _block_of(minute_iso: str) -> int:
    t = datetime.fromisoformat(minute_iso).astimezone(config.TZ)
    return (t.hour * 60 + t.minute - 9 * 60) // 30


def liquidity_trends(conn: sqlite3.Connection, day: date, board: str | None = None) -> pd.DataFrame:
    """Per symbol with bars on `day`, two small series for the ranking table (30-minute blocks, 09:00 to 15:00).

    spread_trend: median spread_bps of each block that has bars (blocks without bars are left out, not filled);
    volume_trend: TREND_BLOCKS values, the continuous-trading volume of each block (0.0 where there is none).
    Both are lists, for line-chart and bar-chart columns. Empty (typed) when there is no data."""
    rows = _rows(conn, "SELECT symbol, minute, spread_bps, volume FROM metrics_1m WHERE minute LIKE ?", (_day_prefix(day),))
    if not rows:
        return _empty(_SPEC_TRENDS)
    mapping = _board_map(conn)
    df = pd.DataFrame([tuple(r) for r in rows], columns=["symbol", "minute", "spread_bps", "volume"])
    if board is not None:
        df = df[[_board_of(mapping, sym) == board for sym in df["symbol"]]]
    if df.empty:
        return _empty(_SPEC_TRENDS)
    df["block"] = [_block_of(m) for m in df["minute"]]
    out = []
    for sym, g in df.groupby("symbol", sort=True):
        spread = g.groupby("block")["spread_bps"].median().dropna().sort_index()
        vol = [0.0] * TREND_BLOCKS
        for b, v in g.groupby("block")["volume"].sum().items():
            if 0 <= b < TREND_BLOCKS:
                vol[int(b)] = float(v)
        out.append((sym, [float(x) for x in spread.tolist()], vol))
    return _frame({"symbol": [o[0] for o in out], "spread_trend": [o[1] for o in out], "volume_trend": [o[2] for o in out]},
                  _SPEC_TRENDS)


def market_timeline(conn: sqlite3.Connection, day: date, board: str | None = None) -> pd.DataFrame:
    """One row per minute of `day` with bars (or alerts), for the session replay and the KPI cards.

    Columns: minute, n_bars (symbols with a bar), volume (continuous-trading volume of that minute, all symbols),
    spread_median (median spread_bps of that minute's bars), n_alerts (alerts of that minute, all metrics).
    Cumulative figures are the caller's job (cumsum). Empty (typed) when there is no data."""
    mapping = _board_map(conn)
    bars = _rows(conn, "SELECT symbol, minute, spread_bps, volume FROM metrics_1m WHERE minute LIKE ?", (_day_prefix(day),))
    alerts = _rows(conn, "SELECT symbol, minute FROM alerts WHERE minute LIKE ?", (_day_prefix(day),))
    if not bars and not alerts:
        return _empty(_SPEC_TIMELINE)

    def keep(sym: str) -> bool:
        return board is None or _board_of(mapping, sym) == board

    b = pd.DataFrame([tuple(r) for r in bars if keep(r["symbol"])], columns=["symbol", "minute", "spread_bps", "volume"])
    a = pd.DataFrame([tuple(r) for r in alerts if keep(r["symbol"])], columns=["symbol", "minute"])
    if b.empty and a.empty:
        return _empty(_SPEC_TIMELINE)
    g = b.groupby("minute").agg(n_bars=("symbol", "size"), volume=("volume", "sum"), spread_median=("spread_bps", "median"))
    n_alerts = a.groupby("minute").size().rename("n_alerts")
    out = g.join(n_alerts, how="outer").fillna({"n_bars": 0, "volume": 0, "n_alerts": 0}).sort_index().reset_index()
    return _frame({
        "minute": out["minute"].tolist(), "n_bars": out["n_bars"].astype(int).tolist(),
        "volume": out["volume"].astype(int).tolist(), "spread_median": out["spread_median"].astype(float).tolist(),
        "n_alerts": out["n_alerts"].astype(int).tolist(),
    }, _SPEC_TIMELINE)


# ------------------------------------------------------------------------------------------ (k) last price and traded value from trade_tick
def trade_summary(conn: sqlite3.Connection, day: date, board: str | None = None) -> pd.DataFrame:
    """Per symbol with trades on `day` (optionally one board): last matched price (the last tick of the day, which includes the closing auction),
    traded value in VND (sum of price x qty over EVERY tick of the day, auctions included), traded quantity in shares (sum of qty over the same ticks)
    and the number of ticks. Summing the rows of one board gives
    "GTGD theo sàn" for the symbols that were collected (not the whole exchange). Read only. No change against a reference price is computed:
    the database holds no reference price."""
    day_from, day_to = day.isoformat(), day.isoformat() + "~"
    rows = _rows(conn, "SELECT symbol, SUM(price * qty), SUM(qty), COUNT(*) FROM trade_tick WHERE ts >= ? AND ts < ? GROUP BY symbol", (day_from, day_to))
    if not rows:
        return _empty(_SPEC_TRADE_SUMMARY)
    mapping = _board_map(conn)
    data: dict[str, list] = {c: [] for c in _SPEC_TRADE_SUMMARY}
    for r in rows:
        b = _board_of(mapping, r[0])
        if board is not None and b != board:
            continue
        last = _rows(conn, "SELECT price FROM trade_tick WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts DESC, rowid DESC LIMIT 1", (r[0], day_from, day_to))
        data["symbol"].append(r[0]); data["board"].append(b); data["last_price"].append(last[0][0] if last else None)
        data["trade_value"].append(int(r[1] or 0)); data["trade_qty"].append(int(r[2] or 0)); data["n_trades"].append(int(r[3]))
    return _frame(data, _SPEC_TRADE_SUMMARY)


# ------------------------------------------------------------------------------------------ (j) per-symbol OBI3 for the filters
def symbol_window_stats(conn: sqlite3.Connection, day: date, board: str | None = None, window: tuple[str, str] | None = None) -> pd.DataFrame:
    """Per symbol: median OBI3 (descriptive: positive = more bid depth than ask depth on the 3 levels, no price forecast) over the bars of `day`
    (optionally one board and one part of the day) and the number of bars. For the OBI3 filter of the ranking page. Read only."""
    rows = _rows(conn, "SELECT symbol, obi3 FROM metrics_1m WHERE minute LIKE ?" + (" AND substr(minute, 12, 5) BETWEEN ? AND ?" if window else ""),
                 (_day_prefix(day), *(window or ())))
    if not rows:
        return _empty(_SPEC_WINDOW_STATS)
    mapping = _board_map(conn)
    df = pd.DataFrame([tuple(r) for r in rows], columns=["symbol", "obi3"])
    if board is not None:
        df = df[[_board_of(mapping, s) == board for s in df["symbol"]]]
    if df.empty:
        return _empty(_SPEC_WINDOW_STATS)
    g = df.groupby("symbol", sort=True)
    out = pd.DataFrame({"obi3_median": g["obi3"].median(), "n_bars": g["obi3"].size()}).reset_index()
    return _from_df(out, _SPEC_WINDOW_STATS)


# ------------------------------------------------------------------------------------------ (i) bars of a day (session replay table)
def day_bars(conn: sqlite3.Connection, day: date, board: str | None = None) -> pd.DataFrame:
    """Every minute bar of `day` (optionally one board): symbol, board, minute, spread_bps, obi3, volume (0 when empty). Read only; the replay
    table of the dashboard filters it by the replayed minute, so the database is read once per day, not once per second."""
    rows = _rows(conn, "SELECT symbol, minute, spread_bps, obi3, volume FROM metrics_1m WHERE minute LIKE ? ORDER BY minute, symbol", (_day_prefix(day),))
    if not rows:
        return _empty(_SPEC_DAY_BARS)
    mapping = _board_map(conn)
    data = {"symbol": [], "board": [], "minute": [], "spread_bps": [], "obi3": [], "volume": []}
    for r in rows:
        b = _board_of(mapping, r["symbol"])
        if board is not None and b != board:
            continue
        data["symbol"].append(r["symbol"]); data["board"].append(b); data["minute"].append(r["minute"])
        data["spread_bps"].append(r["spread_bps"]); data["obi3"].append(r["obi3"]); data["volume"].append(r["volume"] or 0)
    return _frame(data, _SPEC_DAY_BARS)


# ------------------------------------------------------------------------------------------ (h) slippage
def _levels(prices: Sequence[Any], qtys: Sequence[Any]) -> tuple[Level, ...]:
    return tuple(Level(int(p), int(n)) for p, n in zip(prices, qtys) if pd.notna(p) and pd.notna(n))


def slippage_at(conn: sqlite3.Connection, symbol: str, at: datetime, notionals: Sequence[int] | None = None) -> pd.DataFrame:
    """Slippage (analytics/slippage.py) of buying and selling each amount of `notionals` (default config.SLIPPAGE_NOTIONALS_VND) through the
    3-level book of the latest snapshot at or before `at` (same snapshot as book_at). One row per (amount, side): side, q, vwap,
    slippage_bps, filled_qty, levels_used, reason (empty when there is a number), snapshot_ts. Empty (typed) without a snapshot.
    An estimate from the visible book: not an executed price and not a forecast."""
    book = book_at(conn, symbol, at)
    if book.empty:
        return _empty(_SPEC_SLIPPAGE)
    bids, asks = _levels(book["bid_price"], book["bid_qty"]), _levels(book["ask_price"], book["ask_qty"])
    flags = str(book["quality_flags"].iloc[0] or "")
    data: dict[str, list] = {c: [] for c in _SPEC_SLIPPAGE}
    for amount in (notionals if notionals is not None else config.SLIPPAGE_NOTIONALS_VND):
        for side in (sl.BUY, sl.SELL):
            r = sl.slippage(side, int(amount), bids, asks, flags)
            for key, val in (("side", side), ("q", int(amount)), ("vwap", r.vwap if r.ok else float("nan")),
                             ("slippage_bps", r.slippage_bps if r.ok else float("nan")), ("filled_qty", r.filled_qty),
                             ("levels_used", r.levels_used), ("reason", r.reason or ""), ("snapshot_ts", book["snapshot_ts"].iloc[0])):
                data[key].append(val)
    return _frame(data, _SPEC_SLIPPAGE)


def slippage_ranking(conn: sqlite3.Connection, day: date, board: str | None = None, q: int | None = None,
                     window: tuple[str, str] | None = None) -> pd.DataFrame:
    """Slippage of BUYING `q` VND (default the first config.SLIPPAGE_NOTIONALS_VND) at the LAST snapshot of each symbol inside the scheduled
    continuous-trading window of its board (config.CONTINUOUS_WINDOWS_BY_BOARD). Columns: symbol, slippage_buy_bps (NaN when there is no
    number), snapshot_ts, reason (empty when there is a number; analytics.slippage.INSUFFICIENT_DEPTH for a thin book, else why the snapshot is unusable). One row per symbol that has bars on `day`. An estimate, not an executed price."""
    q = int(q if q is not None else config.SLIPPAGE_NOTIONALS_VND[0])
    mapping = _board_map(conn)
    symbols = [r["symbol"] for r in _rows(conn, "SELECT DISTINCT symbol FROM metrics_1m WHERE minute LIKE ? ORDER BY symbol", (_day_prefix(day),))]
    data: dict[str, list] = {c: [] for c in _SPEC_SLIPPAGE_RANKING}
    for sym in symbols:
        b = _board_of(mapping, sym)
        if board is not None and b != board:
            continue
        if window:                                   # the last snapshot inside the chosen part of the day
            start = datetime.combine(day, time.fromisoformat(window[0]), tzinfo=config.TZ)
            end = datetime.combine(day, time.fromisoformat(window[1]), tzinfo=config.TZ) + pd.Timedelta(minutes=1)
        else:
            windows = config.CONTINUOUS_WINDOWS_BY_BOARD.get(b or "HOSE", config.CONTINUOUS_WINDOWS)
            start, end = datetime.combine(day, time(0, 0), tzinfo=config.TZ), datetime.combine(day, windows[-1][1], tzinfo=config.TZ)
        rows = _rows(conn, "SELECT * FROM book_snapshot WHERE symbol = ? AND ts >= ? AND ts < ? ORDER BY ts DESC, rowid DESC LIMIT 1",
                     (sym, _iso_ms(start) if window else day.isoformat(), _iso_ms(end)))
        if not rows:
            continue
        r = rows[0]
        res = sl.slippage(sl.BUY, q, _levels([r[f"bid_p{i}"] for i in (1, 2, 3)], [r[f"bid_q{i}"] for i in (1, 2, 3)]),
                          _levels([r[f"ask_p{i}"] for i in (1, 2, 3)], [r[f"ask_q{i}"] for i in (1, 2, 3)]), r["flags"] or "")
        data["symbol"].append(sym)
        data["slippage_buy_bps"].append(res.slippage_bps if res.ok else float("nan"))
        data["snapshot_ts"].append(r["ts"])
        data["reason"].append(res.reason or "")
    return _frame(data, _SPEC_SLIPPAGE_RANKING)


# ------------------------------------------------------------------------------------------ evidence for the methods page
def volume_reconcile(conn: sqlite3.Connection) -> pd.DataFrame:
    """analytics.validation.volume_reconcile_table as a frame (day, n_match, n_total, note); empty without a daily_summary table."""
    return pd.DataFrame(val.volume_reconcile_table(conn), columns=["day", "n_match", "n_total", "note"])


def volume_mismatches(conn: sqlite3.Connection) -> pd.DataFrame:
    """analytics.validation.volume_mismatches as a frame (day, symbol, diff)."""
    return pd.DataFrame(val.volume_mismatches(conn), columns=["day", "symbol", "diff"])


def alert_rates_halfhour(conn: sqlite3.Connection) -> pd.DataFrame:
    """analytics.validation.alert_rate_by_halfhour as a frame (day, bin, n_bars, n_alert_bars, rate)."""
    return pd.DataFrame(val.alert_rate_by_halfhour(conn), columns=["day", "bin", "n_bars", "n_alert_bars", "rate"])


# ------------------------------------------------------------------------------------------ (g) sample marker
def sample_info(conn: sqlite3.Connection) -> dict | None:
    """{"n_symbols": int, "days": [ISO dates]} when the database is the submission's data_sample (it carries the data_sample_info table written by
    analytics/data_sample.py), else None. A full database has no such table. Read only."""
    rows = _rows(conn, "SELECT key, value FROM data_sample_info")
    info = {r["key"]: r["value"] for r in rows}
    if info.get("kind") != "data_sample":
        return None
    return {"n_symbols": int(info.get("n_symbols", 0)), "days": [d for d in info.get("days", "").split(",") if d]}


# ------------------------------------------------------------------------------------------ (f) data gaps
def data_gaps(conn: sqlite3.Connection, day: date) -> pd.DataFrame:
    """What the database says about missing data on `day` (trading hours 09:00-11:30 and 13:00-15:00 only). Nothing is filled in.

    Columns: kind, start, end, seconds, count. Kinds:
    - connection: a stretch without a WebSocket connection (collector_events DISCONNECT/CONNECT_FAILED ... CONNECT; start/end HH:MM:SS,
      end empty when still open, seconds = length, count = failed connect attempts inside it);
    - silence_reconnect / silence_warning: the watchdog closed the connection / warned after silence (start = end = HH:MM:SS, count 1);
    - no_snapshot: a run of trading minutes strictly between the day's first and last snapshot in which NO symbol has a snapshot
      (start/end HH:MM, count = minutes). The edges of the day are not judged: only a hole inside the data is certain.
    Empty (typed) when there is nothing to report. Read only."""
    rows: list[dict] = []
    in_trading = gap_report._in_trading
    events = _rows(conn, "SELECT ts, event FROM collector_events WHERE ts LIKE ? AND event IN (?, ?, ?) ORDER BY id",
                   (_day_prefix(day), "CONNECT_FAILED", "SILENCE_RECONNECT", "SILENCE_WARNING"))
    failed = [r["ts"][11:19] for r in events if r["event"] == "CONNECT_FAILED"]
    try:
        gaps = gap_report.trading_gaps(conn, day)
    except sqlite3.DatabaseError:
        gaps = []
    for g in gaps:
        if g.lost_seconds > 0:
            n = sum(1 for t in failed if g.start <= t and (g.end is None or t <= g.end))
            rows.append({"kind": "connection", "start": g.start, "end": g.end or "", "seconds": g.seconds, "count": n})
    for r in events:
        if r["event"] in ("SILENCE_RECONNECT", "SILENCE_WARNING") and in_trading(time.fromisoformat(r["ts"][11:19])):
            rows.append({"kind": r["event"].lower(), "start": r["ts"][11:19], "end": r["ts"][11:19], "seconds": None, "count": 1})
    for run in gap_report.missing_snapshot_runs(conn, day):
        rows.append({"kind": "no_snapshot", "start": run[0], "end": run[-1], "seconds": len(run) * 60, "count": len(run)})
    rows.sort(key=lambda r: (r["start"][:5], r["kind"]))
    return _frame({c: [r[c] for r in rows] for c in _SPEC_GAPS}, _SPEC_GAPS)


# ------------------------------------------------------------------------------------------ (e) status
def newest_stored_at(conn: sqlite3.Connection) -> str | None:
    """The newest receive time of trade_tick and book_snapshot, None without rows. It reads both tables whole (no index on received_at; about a second on
    the full database), so the dashboard asks for it through its cache."""
    newest = [_rows(conn, f"SELECT MAX(received_at) AS newest FROM {t}") for t in ("trade_tick", "book_snapshot")]
    return max((r[0]["newest"] for r in newest if r and r[0]["newest"]), default=None)


def data_status(conn: sqlite3.Connection, now: datetime | None = None, window_minutes: int = 5,
                newest_stored: Callable[[], str | None] | None = None) -> pd.DataFrame:
    """One row describing how fresh the collected data is, for the dashboard's connection status.

    Columns: last_received_at (newest raw_message; without raw frames the newest receive time of trade_tick and book_snapshot), age_seconds
    (now - last_received_at; NaN without data), has_data (trade_tick, book_snapshot or metrics_1m has a row: an export without raw frames is not empty),
    frames_recent (frames received in the last `window_minutes` before `now`; counts within the newest
    RECENT_FRAME_SCAN_LIMIT rows), window_minutes, frames_total, last_event / last_event_at (newest collector_events
    row, e.g. CONNECT, DISCONNECT). It only reports what is in the file; whether the collector is alive now is for the
    caller to judge from age_seconds and last_event. Never raises for an empty database.
    """
    now = (now or datetime.now(config.TZ)).astimezone(config.TZ)
    last = _rows(conn, "SELECT received_at FROM raw_message ORDER BY id DESC LIMIT 1")
    total = _rows(conn, "SELECT COALESCE(MAX(id), 0) AS n FROM raw_message")  # append-only: max id = rows stored; COUNT(*) is slow
    cutoff = _iso_ms(now - pd.Timedelta(minutes=window_minutes).to_pytimedelta())
    recent = _rows(
        conn,
        f"SELECT COUNT(*) AS n FROM (SELECT received_at FROM raw_message ORDER BY id DESC LIMIT {RECENT_FRAME_SCAN_LIMIT})"
        " WHERE received_at >= ?",
        (cutoff,),
    )
    event = _rows(conn, "SELECT event, ts FROM collector_events ORDER BY id DESC LIMIT 1")
    last_ts = last[0]["received_at"] if last else None
    if last_ts is None:                                                    # an export without raw frames: the newest stored row says how recent the data is
        last_ts = newest_stored() if newest_stored else newest_stored_at(conn)
    has_data = any(_rows(conn, f"SELECT 1 FROM {t} LIMIT 1") for t in ("trade_tick", "book_snapshot", "metrics_1m"))
    age = (now - datetime.fromisoformat(last_ts).astimezone(config.TZ)).total_seconds() if last_ts else float("nan")
    return _frame({
        "last_received_at": [last_ts] if last_ts else [None],
        "age_seconds": [age],
        "frames_recent": [recent[0]["n"] if recent else 0],
        "window_minutes": [window_minutes],
        "frames_total": [total[0]["n"] if total else 0],
        "last_event": [event[0]["event"] if event else None],
        "last_event_at": [event[0]["ts"] if event else None],
        "has_data": [has_data],
    }, _SPEC_STATUS)
