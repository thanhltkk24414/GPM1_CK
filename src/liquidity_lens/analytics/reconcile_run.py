"""Real run of the volume reconciliation: plan, token, one securitiesSummary call per index and symbol, save, report.

Only Market Data REST is used: POST /api/v3/auth/token (apiKey + apiSecret from SSI_API_KEY and SSI_API_SECRET, nothing
else) and GET /api/v3/data/securitiesSummary. No Trading API, no order.*, no fco.*, no TRADING channel. Neither the key, the
secret nor any token is ever printed: everything written to `out` goes through redact.mask.

Run it only after the collector has stopped (one apiKey = one session; asking for a token while the collector runs would cut
the collector off). `--dry-run` prints the plan and stops: no environment read, no token, no network, no table, and the database
is opened read-only.

`http` and `env` are parameters so tests can inject a fake HTTP function; scripts/reconcile_run.py is a thin wrapper.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Mapping, Sequence, TextIO

from liquidity_lens import config
from liquidity_lens.analytics import reconcile as rc
from liquidity_lens.analytics.reconcile import explain_difference  # noqa: F401  (re-exported)
from liquidity_lens.data.symbol_board import load_symbol_board
from liquidity_lens.envfile import load_env
from liquidity_lens.ssi.auth import AuthError, HttpFn, TokenManager, urllib_http
from liquidity_lens.ssi.redact import mask

INDEX_CODES = ("VNINDEX", "HNXINDEX", "UPCOMINDEX")
PER_BOARD = 5


@dataclass(frozen=True)
class PlanSymbol:
    symbol: str
    board: str
    value: int      # sum of price * qty of the day's trade_tick, VND
    qty: int


@dataclass(frozen=True)
class Plan:
    day: date
    indices: tuple[str, ...] = INDEX_CODES
    symbols: list[PlanSymbol] = field(default_factory=list)

    def targets(self) -> list[tuple[str, str]]:
        """Call order: the indices first (VNINDEX first of all), then the symbols from the highest traded value down."""
        return [("index", c) for c in self.indices] + [("symbol", s.symbol) for s in self.symbols]


def plan_targets(conn: sqlite3.Connection, day: date, per_board: int = PER_BOARD) -> Plan:
    """The `per_board` symbols with the highest traded VALUE on each board (from trade_tick of `day`), plus the 3 indices.
    Symbols that are not in symbol_board are not chosen (no board, no guess)."""
    mapping = load_symbol_board(conn)
    rows = []
    if mapping:
        try:
            rows = conn.execute(
                "SELECT symbol, SUM(price * qty), SUM(qty) FROM trade_tick WHERE ts LIKE ? GROUP BY symbol",
                (day.isoformat() + "%",)).fetchall()
        except sqlite3.OperationalError:
            rows = []
    by_board: dict[str, list[PlanSymbol]] = {}
    for sym, value, qty in rows:
        b = mapping.get(sym)
        if b:
            by_board.setdefault(b, []).append(PlanSymbol(sym, b, int(value), int(qty)))
    chosen: list[PlanSymbol] = []
    for b in config.BOARDS:
        chosen += sorted(by_board.get(b, []), key=lambda p: (-p.value, p.symbol))[:per_board]
    chosen.sort(key=lambda p: (-p.value, p.symbol))
    return Plan(day, INDEX_CODES, chosen)


def _dots(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def already_saved(conn: sqlite3.Connection, day: date) -> set[tuple[str, str]]:
    """(kind, code) pairs that daily_summary already holds for `day` (empty when the table does not exist)."""
    try:
        return {(r[0], r[1]) for r in conn.execute(
            "SELECT kind, code FROM daily_summary WHERE trading_date = ?", (day.isoformat(),))}
    except sqlite3.OperationalError:
        return set()


def format_plan(plan: Plan, saved: "set[tuple[str, str]] | None" = None) -> str:
    saved = saved or set()
    targets = [t for t in plan.targets() if t not in saved]
    lines = [f"Reconciliation plan for {plan.day.isoformat()}: securitiesSummary, one request per code for the day",
             f"  Indices ({len(plan.indices)}): " + ", ".join(plan.indices) + "  (VNINDEX is called first)",
             f"  Symbols ({len(plan.symbols)}): the {PER_BOARD} highest traded values per board, from trade_tick"]
    lines.append(f"    {'symbol':<8}{'board':<7}{'value (VND)':>20}{'quantity':>16}")
    for s in plan.symbols:
        lines.append(f"    {s.symbol:<8}{s.board:<7}{_dots(s.value):>20}{_dots(s.qty):>16}")
    if saved:
        done = [c for k, c in plan.targets() if (k, c) in saved]
        lines.append(f"  resume: already saved ({len(done)}), not requested again: " + ", ".join(done))
    lines.append(f"  Planned calls: {len(targets)} calls to securitiesSummary (limit {rc.MAX_INDICES} indices + {rc.MAX_SYMBOLS} symbols); "
                 f"the run stops when X-RateLimit-Remaining <= {rc.STOP_AT_REMAINING}")
    return "\n".join(lines)


def _rejections(outcomes: Sequence[rc.SummaryResponse]) -> str:
    bad = [o for o in outcomes if o.error]
    if not bad:
        return ""
    lines = ["Requests that returned an error"]
    for o in bad:
        why = ("Unverified: the API did not accept this index code; no other code was tried"
               if o.kind == "index" and o.status == 400 else "Unverified: reason not established")
        lines.append(f"  {o.kind} {o.code}: HTTP {o.status}: {o.error}. {why}")
    return "\n".join(lines)


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    http: HttpFn = urllib_http,
    out: TextIO | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    out = out or sys.stdout
    secrets: list[str] = []

    def emit(text: str = "") -> None:
        out.write(str(mask(text, secrets)) + "\n")

    ap = argparse.ArgumentParser(description="Reconcile trade_tick volume with securitiesSummary (Market Data REST only).")
    ap.add_argument("--db", default=str(config.DB_PATH), help="SQLite path (default: config.DB_PATH)")
    ap.add_argument("--date", help="trading date YYYY-MM-DD (default: today, Asia/Ho_Chi_Minh)")
    ap.add_argument("--dry-run", action="store_true", help="print the plan only: no token, no network, no table")
    ap.add_argument("--resume", action="store_true",
                    help="skip the codes daily_summary already holds for the date (after an interrupted run); report covers all rows")
    ap.add_argument("--min-interval", type=float, default=config.RECONCILE_MIN_INTERVAL_S,
                    help=f"seconds to wait between two calls (default {config.RECONCILE_MIN_INTERVAL_S:g}; 0 = no pause)")
    args = ap.parse_args(argv)
    if args.min_interval < 0:
        emit("ERROR: --min-interval must not be negative")
        return 2
    try:
        day = date.fromisoformat(args.date) if args.date else datetime.now(config.TZ).date()
    except ValueError:
        emit(f"ERROR: --date must be YYYY-MM-DD, got {args.date!r}")
        return 2
    path = Path(args.db)
    if not path.is_file():
        emit(f"ERROR: database not found: {path} (nothing was created)")
        return 2

    ro = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        plan = plan_targets(ro, day)
        saved = already_saved(ro, day) if args.resume else set()
    finally:
        ro.close()
    if not plan.symbols:
        emit(f"ERROR: no trade_tick (or no symbol_board) for {day.isoformat()} in {path}: nothing to reconcile")
        return 2
    targets = [t for t in plan.targets() if t not in saved]
    emit(format_plan(plan, saved))
    if args.dry_run:
        emit("")
        emit("dry-run: no token requested, no network call, no table created, database opened read-only.")
        return 0
    if not targets:
        emit("")
        emit("Nothing left to fetch: everything planned is already saved. Report from the saved rows:")
        ro = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        try:
            rows = rc.reconcile_day(ro, day)
        finally:
            ro.close()
        emit("")
        emit(rc.format_reconciliation(rows, day))
        emit("")
        emit(rc.format_explanations(rows))
        return 0

    if env is None:
        load_env()
        env = os.environ
    missing = [n for n in ("SSI_API_KEY", "SSI_API_SECRET") if not env.get(n)]
    if missing:
        emit(f"ERROR: environment variable(s) not set: {', '.join(missing)} (names only; values are never printed)")
        return 2

    mgr = TokenManager(env["SSI_API_KEY"], env["SSI_API_SECRET"], http=http)
    secrets.extend(mgr.secrets())
    emit("")
    emit("Requesting a read-only token (apiKey and apiSecret only), then calling securitiesSummary.")

    def fetch(kind: str, code: str) -> rc.SummaryResponse:
        resp = rc.fetch_summary(kind, code, day, day, mgr.authorization, http=http)
        secrets[:] = mgr.secrets()           # a token obtained meanwhile must be masked too
        return resp

    first = {"done": False}

    def on_result(o: rc.SummaryResponse) -> None:
        emit(f"  {o.kind} {o.code}: HTTP {o.status}, X-RateLimit-Remaining {o.remaining}, records {len(o.records)}"
             + (f", ERROR {o.error}" if o.error else ""))
        if not first["done"]:
            first["done"] = True
            if o.records:
                emit(f"  Field names received for {o.code} (names only): " + ", ".join(o.records[0].raw))
            if o.body_keys:
                emit(f"  Response envelope members: " + ", ".join(o.body_keys))
        if o.truncated:
            emit(f"  NOTE {o.code}: the response says there are more pages; only one request per code is made")

    def on_retry(o: rc.SummaryResponse, k: int, wait: float) -> None:
        emit(f"  {o.kind} {o.code}: HTTP 429, waiting {wait:g}s before retry {k}/{len(config.RECONCILE_429_WAITS_S)}")

    emit(f"Pacing: {args.min_interval:g}s between calls; an HTTP 429 is retried after {', '.join(f'{w:g}' for w in config.RECONCILE_429_WAITS_S)}s. "
         "The limit of 5 requests per second is the NEO API's, as stated by the exam brief; for SSI the docs only give X-RateLimit-Limit is 20. "
         "Unverified hypothesis: the 429 seen on 2026-11-20 with Remaining still 19 comes from a per-second limit.")
    try:
        result = rc.collect_summaries(targets, fetch, on_result=on_result, min_interval_s=args.min_interval,
                                      retry_429_waits_s=config.RECONCILE_429_WAITS_S, sleep=sleep, on_retry=on_retry)
    except AuthError as exc:
        emit(f"ERROR: token request failed: {exc}")
        return 1
    except OSError as exc:       # URLError, timeouts, connection resets: only the type is printed (the message can hold URLs)
        emit(f"ERROR: network failure ({type(exc).__name__}) before any data was fetched; nothing was saved. "
             "This is usually transient: retry later.")
        return 1

    ok = [o for o in result.outcomes if o.status == 200 and not o.error and o.records]
    if not ok:
        emit("ERROR: no usable response: nothing was saved")
        return 1
    stamp = datetime.now(config.TZ)
    conn = sqlite3.connect(path)
    try:
        saved = sum(rc.save_summary(conn, o.kind, o.code, o.records, stamp) for o in ok)
        rows = rc.reconcile_day(conn, day)
    finally:
        conn.close()
    emit("")
    emit(f"Saved {saved} row(s) to daily_summary (rerunning replaces rows with the same kind, code and date).")
    emit("")
    emit(rc.format_reconciliation(rows, day))
    emit("")
    emit(rc.format_explanations(rows))
    rej = _rejections(result.outcomes)
    if rej:
        emit("")
        emit(rej)
    emit("")
    emit(f"Calls made: {len(result.outcomes)} of {len(targets)} planned.")
    if result.stopped_reason:
        emit(f"Stopped: {result.stopped_reason}. Not called: "
             + ", ".join(f"{k} {c}" for k, c in result.skipped))
    return 0
