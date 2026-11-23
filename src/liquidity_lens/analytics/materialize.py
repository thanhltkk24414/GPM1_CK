from __future__ import annotations

import sqlite3
from collections import defaultdict, deque
from datetime import date, datetime
from typing import Callable, Sequence

from liquidity_lens import config
from liquidity_lens.analytics import calibration as cal
from liquidity_lens.analytics.alerts import METRICS, AlertRules, CumValue, detect_alerts, finalize_alerts, score_bars
from liquidity_lens.analytics.bars import MinuteBar, to_minute_bars
from liquidity_lens.analytics.sessions import BoardFlagTimeline, fallback_phase, stale_break_phase
from liquidity_lens.data.normalize import MarketRef, TradeTick
from liquidity_lens.data.symbol_board import load_symbol_board  # noqa: F401  (also exported from here)
from liquidity_lens.finance.metrics import tick_size, ticks_between
from liquidity_lens.finance.orderbook import BookSnapshot, Level


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s).astimezone(config.TZ)


def effective_flag(flag: str | None, ts: datetime, board: str | None = "HOSE", flag_ts: str | None = None) -> str | None:
    """Session flag as stored; when unknown (None), the phase of `board` at that time from the fallback schedule
    (config.CONTINUOUS_WINDOWS_BY_BOARD, config.AUCTION_WINDOWS_BY_BOARD). board=None means the board is unknown:
    no fallback, no guess. The default board is HOSE, which keeps the behaviour of databases without a mapping.
    With `flag_ts` (stored time of the flag), a stale BREAK is replaced by the schedule's continuous flag (sessions.stale_break_phase)."""
    if flag == "BREAK" and flag_ts is not None:
        return stale_break_phase(board, ts, flag_ts) or flag
    if flag is not None:
        return flag
    return fallback_phase(board, ts.time())


def effective_flag_at(timeline: BoardFlagTimeline, board: str | None, ts_iso: str, ts: datetime) -> str | None:
    """Effective flag of `board` at a snapshot: the board's own flag (a stale BREAK replaced by the schedule), else the fallback schedule."""
    flag, flag_ts = timeline.flag_and_ts_at(board, ts_iso)
    return effective_flag(flag, ts, board, flag_ts)


def _book_from_row(r: sqlite3.Row) -> BookSnapshot:
    def levels(side: str, n: int) -> tuple[Level, ...]:
        return tuple(Level(r[f"{side}_p{i}"], r[f"{side}_q{i}"]) for i in range(1, min(n, 3) + 1))

    return BookSnapshot(
        symbol=r["symbol"], ts=_ts(r["ts"]),
        bids=levels("bid", r["n_bids"]), asks=levels("ask", r["n_asks"]),
        received_at=_ts(r["received_at"]),
    )


def _iso(ts: datetime) -> str:
    return ts.isoformat(timespec="seconds")


SLIP_COLUMNS = ("slip_buy_100m", "slip_sell_100m", "slip_buy_1b", "slip_sell_1b")


def ensure_metrics_columns(conn: sqlite3.Connection) -> None:
    """Add the four slippage columns to an existing metrics_1m (a derived table: recomputable from the raw tables). Idempotent; existing rows get NULL
    until their day is materialized again. The raw tables and the collector's DDL are not touched."""
    have = {r[1] for r in conn.execute("PRAGMA table_info(metrics_1m)")}
    for col in SLIP_COLUMNS:
        if col not in have:
            conn.execute(f"ALTER TABLE metrics_1m ADD COLUMN {col} REAL")
    conn.commit()


def materialize_metrics(
    conn: sqlite3.Connection,
    trading_date: date,
    symbols: Sequence[str] | None = None,
    tick_for: Callable[[str, int], int] | None = None,
    window: int = 30,
    min_periods: int = 15,
    watch: float = 2.0,
    alert: float = 3.0,
    spread_sigma_floor_rel: float = config.SPREAD_SIGMA_FLOOR_REL,
    calibration_dates: Sequence[str] | None = None,
    volume_min_nonzero: int = config.VOLUME_MIN_NONZERO_BARS,
    zscore_method: str | None = None,
    volume_sigma_floor_rel: float | None = None,
    volume_sigma_floor_abs: float | None = None,
    obi3_sigma_floor_abs: float | None = None,
    spread_sigma_floor_abs: float | None = None,
    spread_floor_ticks: float | None = None,
    alert_rules: AlertRules | None = None,
) -> tuple[int, int]:
    """Rebuild metrics_1m and alerts for one trading day from the raw tables.

    Idempotent: rows of that day (and of `symbols`, if given) are deleted and rewritten in one
    transaction. They are derived data, recomputable from book_snapshot/trade_tick.
    Returns (number of bars, number of alerts).

    With `calibration_dates` the alerts use per-metric percentile thresholds calibrated on those days (analytics/calibration.py), computed
    BEFORE anything is written from the z-scores about to be written (for a calibration day) and the stored z-scores of the other
    calibration days. metrics_1m and the final alerts are then written together in ONE transaction, and the alerts are checked against the
    stored z-scores inside that transaction (`cal.AlertMismatch` rolls the whole day back). Without `calibration_dates`, or when no
    calibration day has z-scores, the fixed `watch` / `alert` thresholds are used, as before.

    The z-score is `zscore_method` (None = config.ZSCORE_METHOD, "robust"; "standard" is the earlier rule; the config values are read at call time) with a floor on the divisor for spread_bps (relative, 10% of the
    centre) and for volume (relative and absolute). `alert_rules` (default: AlertRules.from_config()) applies the persistence rule (an ALERT needs the
    ALERT threshold in consecutive minutes) and the liquidity rule (no alert while the session's cumulative traded value of the symbol is too small).
    """
    rules = alert_rules if alert_rules is not None else AlertRules.from_config()
    zscore_method = zscore_method or config.ZSCORE_METHOD
    volume_sigma_floor_rel = config.VOLUME_SIGMA_FLOOR_REL if volume_sigma_floor_rel is None else volume_sigma_floor_rel
    volume_sigma_floor_abs = config.VOLUME_SIGMA_FLOOR_ABS if volume_sigma_floor_abs is None else volume_sigma_floor_abs
    obi3_sigma_floor_abs = config.OBI3_SIGMA_FLOOR_ABS if obi3_sigma_floor_abs is None else obi3_sigma_floor_abs
    spread_sigma_floor_abs = config.SPREAD_SIGMA_FLOOR_ABS_BPS if spread_sigma_floor_abs is None else spread_sigma_floor_abs
    spread_floor_ticks = config.SPREAD_SIGMA_FLOOR_TICKS if spread_floor_ticks is None else spread_floor_ticks
    ensure_metrics_columns(conn)
    day = trading_date.isoformat()
    sym_clause, sym_args = "", ()
    if symbols:
        sym_clause = f" AND symbol IN ({','.join('?' * len(symbols))})"
        sym_args = tuple(symbols)

    mapping = load_symbol_board(conn)  # empty: legacy database, every symbol is treated as HOSE
    if tick_for is None and mapping:   # spread_ticks from the price-step table of the symbol's board (finance.metrics.tick_size); unknown board: None
        tick_for = lambda symbol, price: tick_size(price, mapping.get(symbol), symbol)  # noqa: E731
    ticks_for = (lambda symbol, bid, ask: ticks_between(bid, ask, mapping.get(symbol), symbol)) if mapping else None  # steps counted on the price grid
    timeline = BoardFlagTimeline.load(conn, trading_date)  # flags of each board; book_snapshot.session_flag is NOT used
    books = [
        (b, effective_flag_at(timeline, board, r["ts"], b.ts))
        for r in conn.execute(
            f"SELECT * FROM book_snapshot WHERE ts LIKE ?{sym_clause} ORDER BY ts, rowid", (day + "%", *sym_args)
        )
        for b in (_book_from_row(r),)
        for board in (mapping.get(b.symbol) if mapping else "HOSE",)  # unknown symbol: no board, no flag, no guess
    ]
    trades = [
        TradeTick(r["symbol"], _ts(r["ts"]), r["price"], r["qty"], r["side"], r["total_vol"], _ts(r["received_at"]))
        for r in conn.execute(
            f"SELECT * FROM trade_tick WHERE ts LIKE ?{sym_clause} ORDER BY ts", (day + "%", *sym_args)
        )
    ]
    refs = {
        r["symbol"]: MarketRef(r["symbol"], r["board"], trading_date, r["ceiling"], r["floor"], r["ref"])
        for r in conn.execute(f"SELECT * FROM market_ref WHERE trading_date = ?{sym_clause}", (day, *sym_args))
    }

    bars: list[MinuteBar] = to_minute_bars(
        books, trades, refs=refs, tick_for=tick_for, symbol_board=mapping or None, ticks_for=ticks_for
    )
    scores = score_bars(bars, window=window, min_periods=min_periods, sigma_floor_rel={"spread_bps": spread_sigma_floor_rel, "volume": volume_sigma_floor_rel},
                        volume_min_nonzero=volume_min_nonzero, method=zscore_method, sigma_floor_abs={"volume": volume_sigma_floor_abs, "obi3": obi3_sigma_floor_abs,
                                                                              "spread_bps": spread_sigma_floor_abs},
                        sigma_floor_abs_seq={"spread_bps": [spread_floor_ticks * b.tick_bps if b.tick_bps else None for b in bars]})   # volume z only when the window has enough traded bars; obi3/spread unchanged

    thresholds = None
    if calibration_dates is not None:
        day_z = {m: [abs(z[m]) for z in scores if z[m] is not None] for m in METRICS}
        if symbols:  # a subset: the rest of the day keeps its stored z-scores, and they belong in the calibration
            for m in METRICS:
                col = cal._Z_COLUMN[m]
                day_z[m] += [abs(r[0]) for r in conn.execute(
                    f"SELECT {col} FROM metrics_1m WHERE minute LIKE ? AND {col} IS NOT NULL AND symbol NOT IN ({','.join('?' * len(symbols))})",
                    (day + "%", *symbols))]
        found = cal.calibrate_thresholds(conn, list(calibration_dates), override={day: day_z} if day in calibration_dates else None)
        thresholds = found if found.by_metric else None

    seen: dict[tuple, deque] = defaultdict(lambda: deque(maxlen=window))
    metric_rows, candidates = [], []
    for bar, z in zip(bars, scores):
        group = (bar.symbol, bar.minute.date(), "AM" if bar.minute.hour < 12 else "PM")
        hist = seen[group]
        n_obs = len(hist)  # prior non-None obi3 observations available to this bar's window
        if bar.obi3 is not None:
            hist.append(bar.obi3)
        metric_rows.append({
            "symbol": bar.symbol, "minute": _iso(bar.minute),
            "spread_abs": bar.spread_abs, "spread_bps": bar.spread_bps, "spread_ticks": bar.spread_ticks,
            "obi1": bar.obi1, "obi3": bar.obi3,
            "depth_bid3": bar.depth_bid3, "depth_ask3": bar.depth_ask3,
            "depth_val_bid3": bar.depth_val_bid3, "depth_val_ask3": bar.depth_val_ask3,
            "volume": bar.volume,
            "slip_buy_100m": bar.slip_buy_100m, "slip_sell_100m": bar.slip_sell_100m, "slip_buy_1b": bar.slip_buy_1b, "slip_sell_1b": bar.slip_sell_1b,
            "z_obi3": z["obi3"], "z_spread_bps": z["spread_bps"], "z_volume": z["volume"],
            "n_obs": n_obs,
        })
        values = {m: getattr(bar, m) for m in METRICS}
        if thresholds is not None:   # only metrics that have a calibrated threshold can raise an alert
            candidates += detect_alerts(bar.symbol, bar.minute, values, {m: z[m] for m in METRICS if m in thresholds.by_metric},
                                        thresholds.watch, thresholds.alert)
        else:
            candidates += detect_alerts(bar.symbol, bar.minute, values, z, watch, alert)

    cum = CumValue()
    for t in trades:
        cum.add(t.symbol, t.ts.strftime("%Y-%m-%dT%H:%M"), float(t.price * t.qty))
    alert_rows = [{"symbol": a.symbol, "minute": _iso(a.minute), "metric": a.metric, "value": a.value, "z": a.z, "severity": a.severity, "message": a.message}
                  for a in finalize_alerts(candidates, rules, cum)]

    def insert(table: str, rows: list[dict]) -> None:
        if rows:
            cols = list(rows[0])
            conn.executemany(
                f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})", rows
            )

    with conn:  # one transaction: delete + rewrite, so a failure leaves the old rows intact
        conn.execute(f"DELETE FROM metrics_1m WHERE minute LIKE ?{sym_clause}", (day + "%", *sym_args))
        conn.execute(f"DELETE FROM alerts WHERE minute LIKE ?{sym_clause}", (day + "%", *sym_args))
        insert("metrics_1m", metric_rows)
        insert("alerts", alert_rows)
        if thresholds is not None:   # still inside the transaction: a mismatch rolls back metrics_1m and alerts together
            check = cal.verify_alerts(conn, trading_date, thresholds, symbols, rules)
            if not check.ok:
                raise cal.AlertMismatch(check)
    return len(metric_rows), len(alert_rows)
