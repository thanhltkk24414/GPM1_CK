"""Volume reconciliation against securitiesSummary. SAMPLE DATA only (tests/fixtures/summary_samples.py); no network call."""
import json
import math
import sqlite3
from datetime import date, datetime

import pytest

from liquidity_lens.analytics import reconcile as rc
from liquidity_lens.config import TZ
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board
from tests.fixtures import summary_samples as S

DAY = date(2026, 11, 18)
NOW = datetime(2026, 11, 18, 15, 30, tzinfo=TZ)


# ------------------------------------------------------------------------------------------ reconcile_volume
def test_reconcile_volume_exact_and_tolerance():
    r = rc.reconcile_volume(1_000, 1_000)
    assert r.match and r.diff == 0 and r.rel_diff == 0.0
    r = rc.reconcile_volume(980, 1_000)
    assert not r.match and r.diff == -20 and r.rel_diff == pytest.approx(-0.02)    # websocket minus REST, relative to REST
    assert rc.reconcile_volume(980, 1_000, tolerance=0.02).match
    assert not rc.reconcile_volume(979, 1_000, tolerance=0.02).match


def test_reconcile_volume_zero_rest_total():
    assert rc.reconcile_volume(0, 0).match
    r = rc.reconcile_volume(5, 0)
    assert not r.match and r.diff == 5 and math.isnan(r.rel_diff)


def test_reconcile_volume_rejects_bad_input():
    with pytest.raises(ValueError):
        rc.reconcile_volume(-1, 10)
    with pytest.raises(ValueError):
        rc.reconcile_volume(1, 10, tolerance=-0.1)


# ------------------------------------------------------------------------------------------ parsing
def test_parse_record_uses_only_documented_fields_and_converts_numbers():
    p = rc.parse_summary_record(S.record("AAA", "2026/11/18", 1234, 25_000_000, deal=50, close=20_000))
    assert p.symbol == "AAA" and p.trading_date == date(2026, 11, 18)
    assert (p.total_match, p.total_match_value, p.total_deal, p.close) == (1234, 25_000_000, 50, 20_000)
    assert set(rc.DOC_FIELDS) == set(S.FIELDS)                                   # exactly the 25 documented names


def test_parse_record_null_and_bad_values():
    rec = S.record("AAA", "2026/11/18", 1, 1)
    rec["totalDeal"] = None
    assert rc.parse_summary_record(rec).total_deal is None                       # null stays None, not 0
    rec["totalMatch"] = "12.5"
    with pytest.raises(ValueError):                                              # no silent truncation of a non-integer
        rc.parse_summary_record(rec)
    rec = S.record("AAA", "18/11/2026", 1, 1)
    with pytest.raises(ValueError):
        rc.parse_summary_record(rec)                                             # only YYYY/MM/DD is accepted
    rec = S.record("AAA", "2026/11/18", 1, 1)
    del rec["totalMatch"]
    with pytest.raises(ValueError):
        rc.parse_summary_record(rec)                                             # a documented field is missing: report it


# ------------------------------------------------------------------------------------------ request
def test_build_url_is_symbol_or_index_never_both_and_one_page():
    u = rc.build_summary_url("symbol", "AAA", date(2026, 11, 16), date(2026, 11, 18))
    assert "symbol=AAA" in u and "index=" not in u and "from=2026%2F11%2F16" in u and "to=2026%2F11%2F18" in u
    assert "pageIndex=1" in u
    size = int(u.split("pageSize=")[1].split("&")[0])
    assert size >= 3                                                              # whole period in one page
    ui = rc.build_summary_url("index", "VNINDEX", date(2026, 11, 18), date(2026, 11, 18))
    assert "index=VNINDEX" in ui and "symbol=" not in ui


def test_build_url_validates_inputs():
    for bad in ("", "aa bb", "A&B", "A/B", "../x"):
        with pytest.raises(ValueError):
            rc.build_summary_url("symbol", bad, date(2026, 11, 18), date(2026, 11, 18))
    with pytest.raises(ValueError):
        rc.build_summary_url("board", "AAA", date(2026, 11, 18), date(2026, 11, 18))
    with pytest.raises(ValueError):
        rc.build_summary_url("symbol", "AAA", date(2026, 11, 18), date(2026, 11, 17))   # to < from


class FakeHttp:
    """Records calls; answers with a scripted list of (status, headers, body)."""

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, dict(headers), body))
        return self.answers.pop(0)


def test_fetch_summary_sorts_records_by_date_parses_rate_limit_and_hides_the_token():
    recs = [S.record("AAA", "2026/11/18", 3, 3), S.record("AAA", "2026/11/16", 1, 1), S.record("AAA", "2026/11/17", 2, 2)]
    http = FakeHttp([S.response(recs, remaining=17)])
    out = rc.fetch_summary("symbol", "AAA", date(2026, 11, 16), date(2026, 11, 18), lambda: "Bearer SECRET-TOKEN", http=http)
    assert [r.total_match for r in out.records] == [1, 2, 3]                     # the API does not sort: we do
    assert out.status == 200 and out.remaining == 17 and out.limit == 20 and out.error is None and not out.truncated
    assert len(http.calls) == 1 and http.calls[0][0] == "GET"
    assert "SECRET-TOKEN" not in repr(out) and http.calls[0][2]["Authorization"] == "Bearer SECRET-TOKEN"


def test_fetch_summary_rate_limit_header_is_case_insensitive():
    status, headers, body = S.response([S.record("AAA", "2026/11/18", 1, 1)], remaining=9)
    headers = {k.upper(): v for k, v in headers.items()}                         # docs spell it X-RATELIMIT-REMAINING
    out = rc.fetch_summary("symbol", "AAA", DAY, DAY, lambda: "Bearer x", http=FakeHttp([(status, headers, body)]))
    assert out.remaining == 9


def test_fetch_summary_400_gives_error_not_exception():
    out = rc.fetch_summary("index", "HNXINDEX", DAY, DAY, lambda: "Bearer x", http=FakeHttp([S.error_response("E1", "bad index")]))
    assert out.status == 400 and out.records == [] and "E1" in out.error and "bad index" in out.error
    assert out.remaining == 18                                                    # still counts toward the rate limit


def test_fetch_summary_more_pages_than_one_call_is_flagged_not_fetched():
    http = FakeHttp([S.response([S.record("AAA", "2026/11/18", 1, 1)], pages=3, items=25)])
    out = rc.fetch_summary("symbol", "AAA", DAY, DAY, lambda: "Bearer x", http=http)
    assert out.truncated and len(http.calls) == 1                                 # exactly one request per symbol


def test_fetch_summary_unreadable_body():
    out = rc.fetch_summary("symbol", "AAA", DAY, DAY, lambda: "Bearer x", http=FakeHttp([(200, {}, "<html>not json</html>")]))
    assert out.error and out.records == [] and out.remaining is None


# ------------------------------------------------------------------------------------------ collecting under the rate limit
def _ok(symbol, remaining):
    return S.response([S.record(symbol, "2026/11/18", 10, 100)], remaining=remaining)


def _fetcher(answers):
    http = FakeHttp(answers)

    def fetch(kind, code):
        return rc.fetch_summary(kind, code, DAY, DAY, lambda: "Bearer x", http=http)

    return fetch, http


def test_collect_stops_when_remaining_reaches_two():
    targets = [("symbol", f"S{i:02d}") for i in range(10)]
    fetch, http = _fetcher([_ok("S", 20 - i - 1) for i in range(10)])           # remaining 19, 18, ... 10
    res = rc.collect_summaries(targets, fetch, stop_at_remaining=10)
    assert len(http.calls) == 10 and res.stopped_reason is None
    fetch, http = _fetcher([_ok("S", 7), _ok("S", 6), _ok("S", 5), _ok("S", 4), _ok("S", 3), _ok("S", 2), _ok("S", 1), _ok("S", 0)])
    res = rc.collect_summaries([("symbol", f"S{i:02d}") for i in range(8)], fetch, stop_at_remaining=2)
    assert len(http.calls) == 6 and "X-RateLimit-Remaining" in res.stopped_reason       # 6th call returned remaining = 2: stop
    assert [o.code for o in res.outcomes] == [f"S{i:02d}" for i in range(6)]
    assert [c for c in res.skipped] == [("symbol", "S06"), ("symbol", "S07")]


def test_collect_default_stop_is_two():
    fetch, http = _fetcher([_ok("S", 3), _ok("S", 2), _ok("S", 1)])
    res = rc.collect_summaries([("symbol", "A11"), ("symbol", "B22"), ("symbol", "C33")], fetch)
    assert len(http.calls) == 2 and res.skipped == [("symbol", "C33")]


def test_collect_stops_without_the_header_instead_of_guessing():
    fetch, http = _fetcher([(200, {}, json.dumps({"code": 200, "msg": "", "data": [], "pagesCount": 1, "itemsCount": 0})), _ok("S", 15)])
    res = rc.collect_summaries([("symbol", "A11"), ("symbol", "B22")], fetch)
    assert len(http.calls) == 1 and "header" in res.stopped_reason.lower()


def test_collect_continues_after_a_400_but_stops_on_auth_or_throttle_errors():
    fetch, http = _fetcher([S.error_response(remaining=15), _ok("B22", 14)])
    res = rc.collect_summaries([("index", "HNXINDEX"), ("symbol", "B22")], fetch)
    assert len(http.calls) == 2 and res.outcomes[0].error and not res.outcomes[1].error
    for status in (401, 403, 429, 500):
        fetch, http = _fetcher([(status, {"X-RateLimit-Remaining": "15"}, json.dumps({"code": "x", "msg": "no"})), _ok("B22", 14)])
        res = rc.collect_summaries([("symbol", "A11"), ("symbol", "B22")], fetch)
        assert len(http.calls) == 1 and str(status) in res.stopped_reason


def test_collect_enforces_at_most_3_indices_and_15_symbols_and_never_calls_over_the_cap():
    idx = [("index", c) for c in ("VNINDEX", "HNXINDEX", "UPCOMINDEX")]
    sym = [("symbol", f"S{i:02d}") for i in range(15)]
    fetch, http = _fetcher([_ok("S", 19 - i) for i in range(18)])
    res = rc.collect_summaries(idx + sym, fetch, stop_at_remaining=0)
    assert len(http.calls) == 18
    for extra in (idx + [("index", "VN30")] + sym, idx + sym + [("symbol", "ZZZ")]):
        fetch, http = _fetcher([])
        with pytest.raises(ValueError):
            rc.collect_summaries(extra, fetch)
        assert http.calls == []                                                   # refused before any request


def test_collect_requires_an_explicit_fetch_function_so_nothing_calls_the_network_by_default():
    with pytest.raises(TypeError):
        rc.collect_summaries([("symbol", "AAA")])                                  # type: ignore[call-arg]


# ------------------------------------------------------------------------------------------ choosing symbols
def test_select_symbols_gives_every_board_a_representative_then_the_largest():
    qty = {"A1": 900, "A2": 800, "A3": 700, "A4": 600, "H1": 50, "H2": 40, "U1": 10, "U2": 5}
    board = {"A1": "HOSE", "A2": "HOSE", "A3": "HOSE", "A4": "HOSE", "H1": "HNX", "H2": "HNX", "U1": "UPCOM", "U2": "UPCOM"}
    got = rc.select_symbols(qty, board, n=5)
    assert set(got) == {"A1", "H1", "U1", "A2", "A3"}                              # biggest of each board, then biggest overall
    assert got[0] == "A1" and len(got) == 5
    assert rc.select_symbols(qty, board, n=2) == ["A1", "H1"] or len(rc.select_symbols(qty, board, n=2)) == 2


def test_select_symbols_edge_cases():
    assert rc.select_symbols({}, {}, n=15) == []
    assert rc.select_symbols({"A1": 5}, {"A1": "HOSE"}, n=15) == ["A1"]
    assert rc.select_symbols({"A1": 5, "ZZ": 99}, {"A1": "HOSE"}, n=15) == ["A1"]  # a symbol with no board is not chosen
    with pytest.raises(ValueError):
        rc.select_symbols({"A1": 5}, {"A1": "HOSE"}, n=16)                         # the cap is 15


# ------------------------------------------------------------------------------------------ daily_summary table
def _tables(conn):
    return {r[0]: r[1] for r in conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")}


def test_daily_summary_is_additive_and_leaves_existing_tables_untouched(tmp_path):
    conn = init_db(tmp_path / "t.db")
    before = _tables(conn)
    assert "daily_summary" not in before
    rc.ensure_daily_summary(conn)
    after = _tables(conn)
    assert "daily_summary" in after
    assert {k: v for k, v in after.items() if k != "daily_summary"} == before     # no existing table changed
    rc.ensure_daily_summary(conn)                                                 # idempotent


def test_save_summary_stores_documented_fields_and_the_raw_record_and_is_rerunnable(tmp_path):
    conn = init_db(tmp_path / "t.db")
    recs = [rc.parse_summary_record(S.record("AAA", "2026/11/18", 1000, 20_000_000, deal=7, close=20_000))]
    assert rc.save_summary(conn, "symbol", "AAA", recs, NOW) == 1
    assert rc.save_summary(conn, "symbol", "AAA", recs, NOW) == 1                 # same key: replaced, not duplicated
    row = conn.execute("SELECT * FROM daily_summary").fetchall()
    assert len(row) == 1
    r = row[0]
    assert (r["kind"], r["code"], r["trading_date"]) == ("symbol", "AAA", "2026-11-18")
    assert (r["total_match"], r["total_match_value"], r["total_deal"], r["close"]) == (1000, 20_000_000, 7, 20_000)
    assert r["fetched_at"].endswith("+07:00") and json.loads(r["raw"])["totalMatch"] == "1000"


# ------------------------------------------------------------------------------------------ websocket totals and the comparison
def _db(tmp_path):
    """trade_tick rows for the sample symbols (SAMPLE DATA). HOSE symbols also get opening-match ticks at 09:15:00.005."""
    conn = init_db(tmp_path / "r.db")
    save_symbol_board(conn, {s: b for s, b, *_ in S.SYMBOLS})
    rows = []
    for sym, board, qty, price, _rest in S.SYMBOLS:
        opening = 100 if board == "HOSE" else 0
        if opening:
            rows.append((sym, "2026-11-18T09:15:00.005+07:00", price, opening, "B", opening, "2026-11-18T09:15:00.300+07:00"))
        rows.append((sym, "2026-11-18T10:00:00.100+07:00", price, qty - opening, "S", qty, "2026-11-18T10:00:00.200+07:00"))
    rows.append(("AAA", "2026-11-17T10:00:00.100+07:00", 1, 999, "B", 999, "2026-11-17T10:00:00.200+07:00"))   # another day
    conn.executemany("INSERT INTO trade_tick (symbol, ts, price, qty, side, total_vol, received_at) VALUES (?,?,?,?,?,?,?)", rows)
    conn.commit()
    return conn


def test_ws_totals_sum_every_tick_of_the_day_and_report_the_opening_match(tmp_path):
    conn = _db(tmp_path)
    t = rc.ws_totals(conn, DAY)
    assert t["AAA"].qty == 1_000_000 and t["AAA"].value == 1_000_000 * 20_000     # the 17/11 tick is not counted
    assert t["AAA"].opening_qty == 100                                            # HOSE opening match: in trade_tick, not in the bars
    assert t["CCC"].qty == 200_000 and t["CCC"].opening_qty == 0                  # HNX has no opening auction window
    assert "ZZZ" not in t


def test_ws_board_totals(tmp_path):
    conn = _db(tmp_path)
    b = rc.ws_board_totals(conn, DAY)
    assert b["HOSE"].qty == 1_000_000 + 500_000 + 50_000 and b["HNX"].qty == 200_000 and b["UPCOM"].qty == 90_000


def _loaded(conn):
    for sym, board, qty, price, rest in S.SYMBOLS:
        rc.save_summary(conn, "symbol", sym, [rc.parse_summary_record(S.record(sym, "2026/11/18", rest, rest * price))], NOW)


def test_reconcile_day_by_symbol(tmp_path):
    conn = _db(tmp_path)
    _loaded(conn)
    rows = {r.code: r for r in rc.reconcile_day(conn, DAY)}
    assert rows["AAA"].match and rows["AAA"].diff == 0 and rows["AAA"].board == "HOSE"
    bbb = rows["BBB"]
    assert not bbb.match and bbb.diff == -20_000 and bbb.rel_diff == pytest.approx(-20_000 / 520_000)
    assert bbb.ws_qty == 500_000 and bbb.rest_qty == 520_000 and bbb.opening_qty == 100
    assert rows["DDD"].board == "UPCOM" and rows["DDD"].diff == -9_000
    assert rows["BBB"].value_rel_diff == pytest.approx((500_000 * 10_000 - 520_000 * 10_000) / (520_000 * 10_000))
    assert rows["AAA"].note == ""


def test_reconcile_day_index_rows_compare_with_the_board_total_and_carry_the_scope_note(tmp_path):
    conn = _db(tmp_path)
    rc.save_summary(conn, "index", "VNINDEX", [rc.parse_summary_record(S.record("VNINDEX", "2026/11/18", 1_700_000, 1))], NOW)
    rc.save_summary(conn, "index", "HNXINDEX", [rc.parse_summary_record(S.record("HNXINDEX", "2026/11/18", 200_000, 1))], NOW)
    rows = {r.code: r for r in rc.reconcile_day(conn, DAY)}
    assert rows["VNINDEX"].board == "HOSE" and rows["VNINDEX"].ws_qty == 1_550_000 and rows["VNINDEX"].diff == -150_000
    assert rows["HNXINDEX"].match and rows["HNXINDEX"].board == "HNX"
    assert rows["VNINDEX"].note.startswith("Index total may include")                                    # index total may include securities the collector does not follow


def test_reconcile_day_ignores_other_days_and_unknown_symbols(tmp_path):
    conn = _db(tmp_path)
    rc.save_summary(conn, "symbol", "AAA", [rc.parse_summary_record(S.record("AAA", "2026/11/17", 5, 5))], NOW)
    rc.save_summary(conn, "symbol", "NEW", [rc.parse_summary_record(S.record("NEW", "2026/11/18", 5, 5))], NOW)
    rows = rc.reconcile_day(conn, DAY)
    assert [r.code for r in rows] == ["NEW"]                                       # 17/11 row is another day
    assert rows[0].ws_qty == 0 and rows[0].board is None and "no websocket" in rows[0].note.lower()


def test_reconcile_day_on_empty_database_is_empty(tmp_path):
    assert rc.reconcile_day(init_db(tmp_path / "e.db"), DAY) == []
    bare = sqlite3.connect(tmp_path / "bare.db")
    assert rc.reconcile_day(bare, DAY) == []                                       # no tables at all


def test_summarize_by_board(tmp_path):
    conn = _db(tmp_path)
    _loaded(conn)
    s = rc.summarize_by_board(rc.reconcile_day(conn, DAY), tolerance=0.0)
    assert s["HOSE"].n == 3 and s["HOSE"].n_match == 2 and s["HOSE"].max_abs_rel_diff == pytest.approx(20_000 / 520_000)
    assert s["HNX"].n == 1 and s["HNX"].n_match == 1 and s["UPCOM"].n_match == 0
    assert s["UPCOM"].median_abs_rel_diff == pytest.approx(9_000 / 99_000)


def test_format_reconciliation_lists_each_symbol_and_board_and_labels_the_data(tmp_path):
    conn = _db(tmp_path)
    _loaded(conn)
    text = rc.format_reconciliation(rc.reconcile_day(conn, DAY), DAY)
    for needle in ("2026-11-18", "BBB", "-20.000", "HOSE", "UPCOM", "totalMatch", "trade_tick"):
        assert needle in text, needle
    assert "securitiesSummary" in text


# ------------------------------------------------------------------------------------------ index records (decimal index points)
def _index_record():
    rec = S.record("VNINDEX", "2026/11/18", 650_000_000, 15_000_000_000_000)
    rec.update({"open": "1722.17", "high": "1730.5", "low": "1718.0", "close": "1725.43"})   # SAMPLE index points
    return rec


def test_index_record_with_decimal_index_points_is_accepted_and_totals_stay_strict_integers():
    p = rc.parse_summary_record(_index_record())
    assert p.open == pytest.approx(1722.17) and p.close == pytest.approx(1725.43) and p.total_match == 650_000_000
    bad = _index_record()
    bad["totalMatch"] = "650000000.5"
    with pytest.raises(ValueError):
        rc.parse_summary_record(bad)                                           # quantity and value are still never truncated
    junk = _index_record()
    junk["close"] = "1,725.43"
    with pytest.raises(ValueError):
        rc.parse_summary_record(junk)


def test_decimal_index_points_are_stored_without_loss(tmp_path):
    conn = init_db(tmp_path / "i.db")
    rc.save_summary(conn, "index", "VNINDEX", [rc.parse_summary_record(_index_record())], NOW)
    r = conn.execute("SELECT open, close, total_match FROM daily_summary").fetchone()
    assert r["open"] == pytest.approx(1722.17) and r["close"] == pytest.approx(1725.43) and r["total_match"] == 650_000_000


# ------------------------------------------------------------------------------------------ pacing and retry on HTTP 429
def _429():
    return 429, {"X-RateLimit-Remaining": "0"}, json.dumps({"code": "429", "msg": "Too many requests"})


def test_collect_waits_the_minimum_interval_between_two_calls_but_not_before_the_first():
    fetch, http = _fetcher([_ok("S", 19), _ok("S", 18), _ok("S", 17)])
    pauses = []
    res = rc.collect_summaries([("symbol", "A11"), ("symbol", "B22"), ("symbol", "C33")], fetch, min_interval_s=1.5, sleep=pauses.append)
    assert len(http.calls) == 3 and res.stopped_reason is None
    assert pauses == [1.5, 1.5]


def test_collect_retries_a_429_with_growing_waits_and_goes_on_when_it_clears():
    fetch, http = _fetcher([_ok("A", 19), _429(), _429(), _ok("B", 18), _ok("C", 17)])
    pauses, retries = [], []
    res = rc.collect_summaries([("symbol", "A11"), ("symbol", "B22"), ("symbol", "C33")], fetch, min_interval_s=1.5,
                               retry_429_waits_s=(2.0, 4.0, 8.0), sleep=pauses.append, on_retry=lambda o, k, w: retries.append((o.code, k, w)))
    assert len(http.calls) == 5 and res.stopped_reason is None and [o.code for o in res.outcomes] == ["A11", "B22", "C33"]
    assert all(o.status == 200 for o in res.outcomes)                       # only the final answer of a code is kept
    assert pauses == [1.5, 2.0, 4.0, 1.5] and retries == [("B22", 1, 2.0), ("B22", 2, 4.0)]


def test_collect_gives_up_after_the_last_retry_and_stops_as_before():
    fetch, http = _fetcher([_ok("A", 19), _429(), _429(), _429(), _429(), _ok("C", 15)])
    res = rc.collect_summaries([("symbol", "A11"), ("symbol", "B22"), ("symbol", "C33")], fetch,
                               retry_429_waits_s=(2.0, 4.0, 8.0), sleep=lambda s: None)
    assert len(http.calls) == 5                                             # B22 asked 1 + 3 times, C33 never asked
    assert "429" in res.stopped_reason and res.skipped == [("symbol", "C33")]
    assert res.outcomes[-1].status == 429


def test_collect_without_retry_settings_behaves_as_before_and_never_sleeps():
    fetch, http = _fetcher([_ok("A", 19), _429(), _ok("C", 17)])
    pauses = []
    res = rc.collect_summaries([("symbol", "A11"), ("symbol", "B22"), ("symbol", "C33")], fetch, sleep=pauses.append)
    assert len(http.calls) == 2 and "429" in res.stopped_reason and pauses == []
