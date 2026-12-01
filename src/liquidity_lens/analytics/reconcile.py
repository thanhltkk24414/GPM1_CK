"""Reconcile the volume the collector stored (trade_tick) with GET /api/v3/data/securitiesSummary (docs/ssi/06).

Only field names that appear in docs/ssi/06-data-securities-summary.md are used (`totalMatch`, `totalMatchValue`,
`totalDeal`, `totalDealValue`, `tradingDate`, `open`/`high`/`low`/`close`, `symbol`; the others are kept verbatim in the `raw` column).
`tradingDate` is YYYY/MM/DD (observed in a real response on 2026-11-16). `totalMatch` is shares and `totalMatchValue` is VND in
that response; negotiated trades are the separate `totalDeal` fields.

This module never reads credentials and never opens a connection by itself: every network call goes through an `http`
function and an `authorization` callable that the caller injects (tests inject fakes). The real run is for after 15:00 when
the collector has stopped (one apiKey = one session: asking for a token while collecting would cut the collector off).

Observed on the collected sessions: the `index` parameter accepts HNXINDEX and UPCOMINDEX (the docs list VNINDEX, VN30, VN100), and the
`totalMatch` of a stock includes the auction matches (ATO/ATC). The documentation does not say whether an index `totalMatch` covers only
stocks or also covered warrants, ETFs and funds (the collector follows `stockType == "Stock"` only).
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import statistics
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Callable, Iterable, Mapping, Sequence

from liquidity_lens import config
from liquidity_lens.data.symbol_board import load_symbol_board
from liquidity_lens.ssi.auth import BASE_URL, HttpFn, urllib_http

SUMMARY_PATH = "/api/v3/data/securitiesSummary"
DOC_FIELDS = (
    "symbol", "tradingDate", "priceChange", "priceChangePercentage", "open", "high", "low", "close", "average",
    "totalMatch", "totalMatchValue", "totalBuy", "totalTradeBuy", "totalSell", "totalTradeSell", "totalForeignBuy",
    "totalForeignBuyValue", "totalForeignSell", "totalForeignSellValue", "remainForeignRoom", "totalForeignRoom",
    "totalDeal", "totalDealValue", "openInterest", "settlementPrice",
)
INDEX_BOARD = {"VNINDEX": "HOSE", "HNXINDEX": "HNX", "UPCOMINDEX": "UPCOM"}
MAX_INDICES = 3
MAX_SYMBOLS = 15
STOP_AT_REMAINING = 2          # stop when X-RateLimit-Remaining is at most this (limit observed: 20, reset period unknown)
_CODE_RE = re.compile(r"^[A-Za-z0-9]{1,16}$")
_INT_RE = re.compile(r"^-?\d+$")
INDEX_NOTE = ("Index total may include securities the collector does not follow (covered warrants, ETFs, funds); "
              "the websocket side is the sum of the followed stocks of that board")


# ------------------------------------------------------------------------------------------------ comparison of two totals
@dataclass(frozen=True)
class ReconcileResult:
    match: bool
    diff: int            # websocket total minus REST total (negative: the stream has less)
    rel_diff: float      # diff / REST total; NaN when the REST total is 0


def reconcile_volume(ws_total: int, rest_total: int, tolerance: float = 0.0) -> ReconcileResult:
    """Compare a websocket total with the REST `totalMatch`. match = |relative difference| <= tolerance (exact when 0)."""
    if ws_total < 0 or rest_total < 0:
        raise ValueError("totals must be >= 0")
    if tolerance < 0:
        raise ValueError("tolerance must be >= 0")
    diff = ws_total - rest_total
    if rest_total == 0:
        return ReconcileResult(diff == 0, diff, float("nan"))
    rel = diff / rest_total
    return ReconcileResult(abs(rel) <= tolerance, diff, rel)


# ------------------------------------------------------------------------------------------------ parsing
@dataclass(frozen=True)
class SummaryRecord:
    symbol: str
    trading_date: date
    total_match: int | None
    total_match_value: int | None
    total_deal: int | None
    total_deal_value: int | None
    open: int | float | None
    high: int | float | None
    low: int | float | None
    close: int | float | None
    raw: dict = field(repr=False, compare=False, default_factory=dict)


def _to_int(value: object, name: str) -> int | None:
    if value is None:
        return None
    text = str(value).strip()
    if not _INT_RE.match(text):
        raise ValueError(f"{name}: expected an integer string, got {value!r}")
    return int(text)


_DEC_RE = re.compile(r"^-?\d+\.\d+$")


def _to_number(value: object, name: str) -> int | float | None:
    """Integer string -> int, plain decimal string -> float (index points such as '1722.17'), None -> None, else ValueError."""
    if value is None:
        return None
    text = str(value).strip()
    if _INT_RE.match(text):
        return int(text)
    if _DEC_RE.match(text):
        return float(text)
    raise ValueError(f"{name}: expected a number string, got {value!r}")


def parse_summary_record(rec: Mapping[str, object]) -> SummaryRecord:
    """One `data[]` item. Raises ValueError if a documented field is missing, `tradingDate` is not YYYY/MM/DD or a number
    field is not an integer string (nothing is truncated or guessed)."""
    missing = [f for f in DOC_FIELDS if f not in rec]
    if missing:
        raise ValueError(f"missing documented field(s): {', '.join(missing)}")
    try:
        day = datetime.strptime(str(rec["tradingDate"]), "%Y/%m/%d").date()
    except ValueError:
        raise ValueError(f"tradingDate: expected YYYY/MM/DD, got {rec['tradingDate']!r}") from None
    ints = {k: _to_int(rec[f], f) for k, f in (
        ("total_match", "totalMatch"), ("total_match_value", "totalMatchValue"), ("total_deal", "totalDeal"),
        ("total_deal_value", "totalDealValue"))}
    prices = {k: _to_number(rec[k], k) for k in ("open", "high", "low", "close")}   # decimals for an index, VND for a stock
    return SummaryRecord(symbol=str(rec["symbol"]), trading_date=day, raw=dict(rec), **ints, **prices)


# ------------------------------------------------------------------------------------------------ request
def build_summary_url(
    kind: str, code: str, date_from: date, date_to: date, page_size: int | None = None, base_url: str = BASE_URL
) -> str:
    """URL for ONE request that covers the whole period: `symbol` or `index` (never both), from/to as YYYY/MM/DD,
    pageIndex 1 and a pageSize large enough for every calendar day of the period."""
    if kind not in ("symbol", "index"):
        raise ValueError(f"kind must be 'symbol' or 'index', got {kind!r}")
    if not _CODE_RE.match(code):
        raise ValueError(f"unexpected code {code!r}")
    if date_to < date_from:
        raise ValueError("to must be >= from")
    size = page_size or max(10, (date_to - date_from).days + 1)
    query = {kind: code.upper(), "from": date_from.strftime("%Y/%m/%d"), "to": date_to.strftime("%Y/%m/%d"),
             "pageIndex": 1, "pageSize": size}
    return f"{base_url}{SUMMARY_PATH}?{urllib.parse.urlencode(query)}"


@dataclass(frozen=True)
class SummaryResponse:
    kind: str
    code: str
    status: int                              # 0 = the request itself failed
    records: list[SummaryRecord] = field(default_factory=list)
    remaining: int | None = None             # X-RateLimit-Remaining after this call (None: header absent)
    limit: int | None = None
    error: str | None = None
    truncated: bool = False                  # the response says there are more pages; they are NOT fetched
    items_count: int | None = None
    body_keys: tuple[str, ...] = ()          # names (never values) of the members of the response body, for the run report


def _header(headers: Mapping[str, str], name: str) -> str | None:
    wanted = name.lower()
    for k, v in headers.items():
        if k.lower() == wanted:
            return v
    return None


def _int_or_none(text: str | None) -> int | None:
    try:
        return int(text) if text is not None else None
    except ValueError:
        return None


def fetch_summary(
    kind: str,
    code: str,
    date_from: date,
    date_to: date,
    authorization: Callable[[], str],
    http: HttpFn = urllib_http,
    base_url: str = BASE_URL,
    page_size: int | None = None,
) -> SummaryResponse:
    """One GET of securitiesSummary for one symbol or index over the whole period. Never raises for an HTTP error or an
    unreadable body: the problem is in `error`. More than one page is flagged in `truncated`, not fetched. Records are sorted
    by trading date (the API does not sort). The token never appears in the result."""
    url = build_summary_url(kind, code, date_from, date_to, page_size, base_url)
    headers = {"Content-Type": "application/json", "User-Agent": "liquidity-lens-tools", "Authorization": authorization()}
    try:
        status, resp_headers, text = http("GET", url, headers, None)
    except Exception as exc:  # network failure: do not echo the message (it may contain the URL)
        return SummaryResponse(kind, code, 0, error=f"request failed: {type(exc).__name__}")
    remaining = _int_or_none(_header(resp_headers, "X-RateLimit-Remaining"))
    limit = _int_or_none(_header(resp_headers, "X-RateLimit-Limit"))
    base = dict(kind=kind, code=code, status=status, remaining=remaining, limit=limit)
    try:
        body = json.loads(text)
        if not isinstance(body, dict):
            raise ValueError("body is not an object")
    except ValueError:
        return SummaryResponse(**base, error=f"HTTP {status}: unreadable response body")
    keys = tuple(body)
    if status != 200:
        return SummaryResponse(**base, body_keys=keys,
                               error=f"{body.get('code', f'HTTP {status}')}: {body.get('msg', '')}".strip())
    try:
        records = sorted((parse_summary_record(r) for r in body.get("data") or []), key=lambda r: r.trading_date)
    except ValueError as exc:
        return SummaryResponse(**base, body_keys=keys, error=f"unexpected record: {exc}")
    pages = _int_or_none(str(body.get("pagesCount"))) or 1
    return SummaryResponse(**base, records=records, truncated=pages > 1, body_keys=keys,
                           items_count=_int_or_none(str(body.get("itemsCount"))))


# ------------------------------------------------------------------------------------------------ rate-limited collection
@dataclass
class CollectResult:
    outcomes: list[SummaryResponse]
    skipped: list[tuple[str, str]]
    stopped_reason: str | None


def collect_summaries(
    targets: Sequence[tuple[str, str]],
    fetch: Callable[[str, str], SummaryResponse],
    stop_at_remaining: int = STOP_AT_REMAINING,
    on_result: Callable[[SummaryResponse], None] | None = None,
    min_interval_s: float = 0.0,
    retry_429_waits_s: Sequence[float] = (),
    sleep: Callable[[float], None] = time.sleep,
    on_retry: Callable[[SummaryResponse, int, float], None] | None = None,
) -> CollectResult:
    """Call `fetch(kind, code)` once per target, in order, and stop as soon as the rate limit says to.

    At most MAX_INDICES indices and MAX_SYMBOLS symbols (ValueError before any call). Stops when X-RateLimit-Remaining is
    <= stop_at_remaining, when the header is missing (the limit cannot be respected blindly), or on an HTTP status other
    than 200 and 400 (auth, throttling, server error). A 400 (e.g. an index code the API does not accept) is recorded and the
    run continues. `fetch` is required: nothing here calls the network by default.

    Pacing: `min_interval_s` is slept between two codes (not before the first). An HTTP 429 is asked again after each wait of
    `retry_429_waits_s` (growing back-off); when the last retry still gets 429 the run stops as for any other throttle error.
    Only the final answer of a code is kept. Both are off by default."""
    n_index = sum(1 for k, _ in targets if k == "index")
    n_symbol = sum(1 for k, _ in targets if k == "symbol")
    if n_index > MAX_INDICES or n_symbol > MAX_SYMBOLS or n_index + n_symbol != len(targets):
        raise ValueError(f"at most {MAX_INDICES} indices and {MAX_SYMBOLS} symbols, got {n_index} and {n_symbol}")
    outcomes: list[SummaryResponse] = []
    reason: str | None = None
    for i, (kind, code) in enumerate(targets):
        if i > 0 and min_interval_s > 0:
            sleep(min_interval_s)
        out = fetch(kind, code)
        for k, wait in enumerate(retry_429_waits_s, 1):
            if out.status != 429:
                break
            if on_retry is not None:
                on_retry(out, k, wait)
            sleep(wait)
            out = fetch(kind, code)
        outcomes.append(out)
        if on_result is not None:
            on_result(out)          # lets the caller report each answer as it arrives (names and status only)
        if out.status == 0:
            reason = f"network failure at {kind} {code} ({out.error}); what was fetched is kept, retry later"
        elif out.status not in (200, 400):
            reason = f"HTTP status {out.status} for {kind} {code}: {out.error or 'no detail'}"
        elif out.remaining is None:
            reason = f"X-RateLimit-Remaining header missing after {kind} {code}: stopped instead of guessing"
        elif out.remaining <= stop_at_remaining:
            reason = f"X-RateLimit-Remaining = {out.remaining} <= {stop_at_remaining}"
        if reason:
            skipped = list(targets[i + 1:])
            return CollectResult(outcomes, skipped, reason if skipped else None)
    return CollectResult(outcomes, [], None)


# ------------------------------------------------------------------------------------------------ choosing symbols
def select_symbols(qty: Mapping[str, int], board: Mapping[str, str], n: int = MAX_SYMBOLS) -> list[str]:
    """At most `n` (<= 15) symbols with the largest traded quantity, every board that has a symbol represented first
    (its largest one), then the largest remaining. Symbols without a board are not chosen. Sorted by quantity, descending."""
    if not 1 <= n <= MAX_SYMBOLS:
        raise ValueError(f"n must be between 1 and {MAX_SYMBOLS}")
    ranked = sorted((s for s in qty if s in board), key=lambda s: (-qty[s], s))
    reps: list[str] = []
    for b in config.BOARDS:
        top = next((s for s in ranked if board[s] == b), None)
        if top:
            reps.append(top)
    reps.sort(key=lambda s: (-qty[s], s))
    chosen = reps[:n]
    chosen += [s for s in ranked if s not in chosen][: n - len(chosen)]
    return sorted(chosen, key=lambda s: (-qty[s], s))


# ------------------------------------------------------------------------------------------------ daily_summary table
DDL = """
CREATE TABLE IF NOT EXISTS daily_summary (
    kind TEXT NOT NULL,
    code TEXT NOT NULL,
    trading_date TEXT NOT NULL,
    total_match INTEGER,
    total_match_value INTEGER,
    total_deal INTEGER,
    total_deal_value INTEGER,
    open INTEGER, high INTEGER, low INTEGER, close INTEGER,
    fetched_at TEXT NOT NULL,
    raw TEXT NOT NULL,
    PRIMARY KEY (kind, code, trading_date)
)
"""


def ensure_daily_summary(conn: sqlite3.Connection) -> None:
    """Create `daily_summary` if it is missing (additive: CREATE TABLE IF NOT EXISTS, no existing table is touched).
    One row per (kind, code, trading_date): the REST fields used for reconciliation, the full record as received in `raw`
    and the time it was fetched (Asia/Ho_Chi_Minh). Rows are replaced on the same key, so a re-run does not duplicate."""
    conn.execute(DDL)
    conn.commit()


def save_summary(
    conn: sqlite3.Connection, kind: str, code: str, records: Iterable[SummaryRecord], fetched_at: datetime
) -> int:
    ensure_daily_summary(conn)
    stamp = fetched_at.astimezone(config.TZ).isoformat(timespec="seconds")
    rows = [
        (kind, code.upper(), r.trading_date.isoformat(), r.total_match, r.total_match_value, r.total_deal, r.total_deal_value,
         r.open, r.high, r.low, r.close, stamp, json.dumps(r.raw, ensure_ascii=False))
        for r in records
    ]
    with conn:
        conn.executemany(
            "INSERT OR REPLACE INTO daily_summary (kind, code, trading_date, total_match, total_match_value, total_deal, "
            "total_deal_value, open, high, low, close, fetched_at, raw) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


# ------------------------------------------------------------------------------------------------ websocket side
@dataclass(frozen=True)
class WsTotals:
    qty: int
    value: int            # sum of price * qty in VND
    opening_qty: int = 0  # HOSE opening-match ticks (config.OPENING_MATCH_WINDOW): in trade_tick, not in the minute bars
    atc_qty: int = 0      # ticks stamped from ATC_PRINT_FROM on HOSE and HNX (the closing-auction match)


ATC_PRINT_FROM = "14:45:00"   # closing-auction matches were stamped 14:45:00.0xx on 17-18/11 (HOSE and HNX); UPCOM has none


def _opening_bounds() -> tuple[str, str]:
    start, end = config.OPENING_MATCH_WINDOW
    return start.strftime("%H:%M:%S"), end.strftime("%H:%M:%S")


def ws_totals(conn: sqlite3.Connection, day: date) -> dict[str, WsTotals]:
    """Per symbol: total quantity and value of every trade_tick of `day`, plus the HOSE opening-match quantity (every symbol
    counts as HOSE when symbol_board is empty, as elsewhere in the analysis layer)."""
    prefix = day.isoformat() + "%"
    try:
        total = {r[0]: (r[1], r[2]) for r in conn.execute(
            "SELECT symbol, SUM(qty), SUM(price * qty) FROM trade_tick WHERE ts LIKE ? GROUP BY symbol", (prefix,))}
        lo, hi = _opening_bounds()
        opening = {r[0]: r[1] for r in conn.execute(
            "SELECT symbol, SUM(qty) FROM trade_tick WHERE ts LIKE ? AND substr(ts, 12, 8) >= ? AND substr(ts, 12, 8) < ? "
            "GROUP BY symbol", (prefix, lo, hi))}
        atc = {r[0]: r[1] for r in conn.execute(
            "SELECT symbol, SUM(qty) FROM trade_tick WHERE ts LIKE ? AND substr(ts, 12, 8) >= ? GROUP BY symbol",
            (prefix, ATC_PRINT_FROM))}
    except sqlite3.OperationalError:
        return {}
    mapping = load_symbol_board(conn)
    return {
        s: WsTotals(
            int(q), int(v),
            int(opening.get(s, 0)) if (not mapping or mapping.get(s) == "HOSE") else 0,
            int(atc.get(s, 0)) if (not mapping or mapping.get(s) in ("HOSE", "HNX")) else 0,
        )
        for s, (q, v) in total.items()
    }


def ws_board_totals(conn: sqlite3.Connection, day: date) -> dict[str, WsTotals]:
    """Sum of ws_totals per board of symbol_board (empty when there is no mapping)."""
    mapping = load_symbol_board(conn)
    out: dict[str, list[int]] = {}
    for s, t in ws_totals(conn, day).items():
        b = mapping.get(s)
        if b:
            acc = out.setdefault(b, [0, 0, 0, 0])
            acc[0] += t.qty
            acc[1] += t.value
            acc[2] += t.opening_qty
            acc[3] += t.atc_qty
    return {b: WsTotals(*v) for b, v in out.items()}


# ------------------------------------------------------------------------------------------------ the comparison
@dataclass(frozen=True)
class ReconcileRow:
    kind: str
    code: str
    board: str | None
    trading_date: str
    ws_qty: int
    rest_qty: int | None          # totalMatch
    diff: int | None
    rel_diff: float
    match: bool
    ws_value: int
    rest_value: int | None        # totalMatchValue
    value_rel_diff: float
    opening_qty: int
    note: str
    atc_qty: int = 0
    rest_deal: int | None = None  # totalDeal (negotiated trades): a separate REST field, not in trade_tick
    explanation: str = ""


def explain_difference(diff: int, opening: int, atc: int, deal: int) -> str:
    """Say which known amount a difference (websocket minus REST, in shares) equals, if any. Only an EXACT numeric
    coincidence with the HOSE opening match, the ATC match, the negotiated volume (totalDeal) or a sum of them is reported,
    and it is stated as a coincidence only: nothing else is guessed. Otherwise the difference is left as unexplained."""
    if diff == 0:
        return "khớp"
    parts = (("totalDeal (thỏa thuận)", deal), ("khớp mở cửa HOSE", opening), ("ATC", atc))
    candidates = [(name, amount) for name, amount in parts]
    candidates += [("khớp mở cửa + ATC", opening + atc), ("totalDeal + ATC", deal + atc),
                   ("totalDeal + khớp mở cửa", deal + opening), ("totalDeal + khớp mở cửa + ATC", deal + opening + atc)]
    for name, amount in candidates:
        if amount > 0 and abs(diff) == amount:
            side = ("REST (totalMatch) nhiều hơn trade_tick" if diff < 0 else "trade_tick nhiều hơn REST (totalMatch)")
            return (f"{side} đúng {amount:,} cp = {name} (trùng số học, không phải bằng chứng về nguyên nhân)"
                    .replace(",", "."))
    return "Nguyên nhân chưa giải thích được"


def _rel(ws: int, rest: int | None) -> float:
    return float("nan") if not rest else (ws - rest) / rest


def reconcile_day(conn: sqlite3.Connection, day: date, tolerance: float = 0.0) -> list[ReconcileRow]:
    """Compare every daily_summary row of `day` with the websocket totals: a symbol with its own trade_tick total, an index
    (VNINDEX, HNXINDEX, UPCOMINDEX) with the total of the followed stocks of its board. Indices first, then symbols by code.
    Empty when there is no daily_summary table or no row for the day."""
    try:
        summary = conn.execute(
            "SELECT kind, code, trading_date, total_match, total_match_value, total_deal FROM daily_summary WHERE trading_date = ? "
            "ORDER BY kind = 'symbol', code", (day.isoformat(),)).fetchall()
    except sqlite3.OperationalError:
        return []
    if not summary:
        return []
    mapping = load_symbol_board(conn)
    by_symbol, by_board = ws_totals(conn, day), ws_board_totals(conn, day)
    rows: list[ReconcileRow] = []
    for r in summary:
        kind, code, rest_qty, rest_value, rest_deal = r[0], r[1], r[3], r[4], r[5]
        note = ""
        if kind == "index":
            board = INDEX_BOARD.get(code)
            ws = by_board.get(board) if board else None
            note = INDEX_NOTE if board else f"index {code} is not mapped to a board"
        else:
            board = mapping.get(code) if mapping else config.DEFAULT_BOARD
            ws = by_symbol.get(code)
        if ws is None:
            ws = WsTotals(0, 0, 0, 0)
            if kind == "symbol":
                note = (note + "; " if note else "") + "no websocket trades for this symbol on that day"
        if rest_qty is None:
            rows.append(ReconcileRow(kind, code, board, r[2], ws.qty, None, None, float("nan"), False, ws.value, rest_value,
                                     float("nan"), ws.opening_qty, (note + "; " if note else "") + "totalMatch is null",
                                     ws.atc_qty, rest_deal, "REST totalMatch is null"))
            continue
        cmp = reconcile_volume(ws.qty, int(rest_qty), tolerance)
        rows.append(ReconcileRow(
            kind, code, board, r[2], ws.qty, int(rest_qty), cmp.diff, cmp.rel_diff, cmp.match, ws.value, rest_value,
            _rel(ws.value, rest_value), ws.opening_qty, note, ws.atc_qty, rest_deal,
            explain_difference(cmp.diff, ws.opening_qty, ws.atc_qty, rest_deal or 0)))
    return rows


@dataclass(frozen=True)
class BoardSummary:
    n: int
    n_match: int
    median_abs_rel_diff: float
    max_abs_rel_diff: float


def summarize_by_board(rows: Sequence[ReconcileRow], tolerance: float = 0.0) -> dict[str, BoardSummary]:
    """Per board, over the SYMBOL rows: how many were compared, how many match within `tolerance`, median and largest
    absolute relative difference of the quantity."""
    groups: dict[str, list[ReconcileRow]] = {}
    for r in rows:
        if r.kind == "symbol" and r.rest_qty is not None:
            groups.setdefault(r.board or "?", []).append(r)
    out = {}
    for b, rs in groups.items():
        rel = [abs(r.rel_diff) for r in rs if not math.isnan(r.rel_diff)]
        out[b] = BoardSummary(len(rs), sum(1 for r in rs if r.diff == 0 or (not math.isnan(r.rel_diff) and abs(r.rel_diff) <= tolerance)),
                              statistics.median(rel) if rel else float("nan"), max(rel) if rel else float("nan"))
    return out


def _dots(n: int | None) -> str:
    return "n/a" if n is None else f"{n:,}".replace(",", ".")


def _pct(x: float) -> str:
    return "n/a" if math.isnan(x) else f"{x * 100:+.2f}%".replace(".", ",")


def format_reconciliation(rows: Sequence[ReconcileRow], day: date, tolerance: float = 0.0) -> str:
    """Plain-text report: websocket totals (trade_tick, every tick of the day, auction included) against REST `totalMatch`
    from securitiesSummary, per symbol and index, then per board."""
    lines = [f"Volume reconciliation {day.isoformat()}: trade_tick total vs securitiesSummary totalMatch "
             f"(shares; difference = websocket - REST; tolerance {tolerance:.2%})", ""]
    header = f"{'kind':<7}{'code':<12}{'board':<7}{'trade_tick':>16}{'totalMatch':>16}{'diff':>14}{'rel diff':>10}{'value rel':>11}{'HOSE open match':>17}  note"
    lines.append(header)
    for r in rows:
        lines.append(f"{r.kind:<7}{r.code:<12}{(r.board or '?'):<7}{_dots(r.ws_qty):>16}{_dots(r.rest_qty):>16}{_dots(r.diff):>14}"
                     f"{_pct(r.rel_diff):>10}{_pct(r.value_rel_diff):>11}{_dots(r.opening_qty):>17}  {r.note}")
    summary = summarize_by_board(rows, tolerance)
    if summary:
        lines += ["", "By board (symbols only)", f"  {'board':<7}{'compared':>10}{'match':>8}{'median |rel|':>14}{'max |rel|':>11}"]
        for b in sorted(summary):
            s = summary[b]
            lines.append(f"  {b:<7}{s.n:>10}{s.n_match:>8}{_pct(s.median_abs_rel_diff).lstrip('+'):>14}{_pct(s.max_abs_rel_diff).lstrip('+'):>11}")
    lines += ["", "Data: securitiesSummary REST totals (daily_summary) and the collector's trade_tick. Not compared: negotiated "
              "trades (totalDeal) are not in trade_tick. totalMatch includes the ATO/ATC matches (equal totals on 18, 19 and 23/11)."]
    return "\n".join(lines)


def format_explanations(rows: Sequence[ReconcileRow]) -> str:
    """One line per row whose quantity differs: the difference, the known amounts and the explanation (or that it is unexplained)."""
    lines = ["Explanations of differences (difference = trade_tick - totalMatch, shares; only exact numeric coincidences are "
             "named; a coincidence does not prove a cause)"]
    shown = 0
    for r in rows:
        if r.diff == 0:
            continue
        shown += 1
        diff = "n/a" if r.diff is None else _dots(r.diff)
        lines.append(f"  {r.code} ({r.board or '?'}): diff {diff}; ATO HOSE {_dots(r.opening_qty)}, ATC {_dots(r.atc_qty)}, "
                     f"totalDeal {_dots(r.rest_deal)}: {r.explanation}")
    if not shown:
        lines.append("  no difference to explain")
    return "\n".join(lines)
