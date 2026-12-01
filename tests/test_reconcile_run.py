"""Real-run wrapper of reconcile_volume, tested with a FAKE http function (no network, no token request to SSI).
Data: invented symbols and numbers (SAMPLE DATA), see tests/fixtures/summary_samples.py."""
import hashlib
import io
import json
import sqlite3
import urllib.parse
from datetime import date

import pytest

from liquidity_lens.analytics import reconcile as rc
from liquidity_lens.analytics import reconcile_run as rr
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board
from tests.fixtures import summary_samples as S

DAY = date(2026, 11, 18)
KEY, SECRET, TOKEN, REFRESH = "KEY-ABC-111", "SEC-XYZ-222", "TOK-SECRET-123", "REFRESH-999"
ENV = {"SSI_API_KEY": KEY, "SSI_API_SECRET": SECRET}

# board -> [(symbol, price, qty)]. Value order differs from quantity order on purpose (cheap symbols have large quantities).
UNIVERSE = {
    "HOSE": [("H01", 100_000, 1_000), ("H02", 50_000, 1_900), ("H03", 10_000, 9_000), ("H04", 5_000, 30_000),
             ("H05", 2_000, 60_000), ("H06", 1_000, 80_000), ("H07", 20_000, 500)],
    "HNX": [("X01", 20_000, 4_000), ("X02", 10_000, 3_000), ("X03", 5_000, 2_000)],
    "UPCOM": [("U01", 3_000, 1_000), ("U02", 2_000, 1_000), ("U03", 1_000, 1_000), ("U04", 500, 1_000),
              ("U05", 400, 1_000), ("U06", 300, 1_000)],
}


def _db(tmp_path, name="r.db"):
    conn = init_db(tmp_path / name)
    save_symbol_board(conn, {s: b for b, rows in UNIVERSE.items() for s, *_ in rows} | {"ZZZ": "HOSE"})
    rows = []
    for board, items in UNIVERSE.items():
        for sym, price, qty in items:
            rows.append((sym, "2026-11-18T10:00:00.100+07:00", price, qty, "B", qty, "2026-11-18T10:00:00.200+07:00"))
    rows.append(("H01", "2026-11-18T09:15:00.005+07:00", 100_000, 100, "B", 1, "x"))        # HOSE opening match (100 shares)
    rows.append(("H01", "2026-11-18T14:45:00.010+07:00", 100_000, 50, "S", 1, "x"))         # ATC print (50 shares)
    rows.append(("NOB", "2026-11-18T10:00:00.100+07:00", 1, 10**9, "B", 1, "x"))            # not in symbol_board: never chosen
    rows.append(("H02", "2026-11-17T10:00:00.100+07:00", 50_000, 10**9, "B", 1, "x"))       # another day: not counted
    conn.executemany("INSERT INTO trade_tick (symbol, ts, price, qty, side, total_vol, received_at) VALUES (?,?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()
    return tmp_path / name


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------------ plan
def test_plan_takes_the_five_highest_trade_values_per_board_and_three_indices(tmp_path):
    conn = sqlite3.connect(_db(tmp_path))
    plan = rr.plan_targets(conn, DAY)
    by_board = {}
    for s in plan.symbols:
        by_board.setdefault(s.board, []).append(s.symbol)
    # HOSE by VALUE (price x qty): H04 150 M, H05 120 M, H01 115 M, H02 95 M, H03 90 M; H06 80 M and H07 10 M are left out
    assert set(by_board["HOSE"]) == {"H01", "H02", "H03", "H04", "H05"}
    assert set(by_board["HNX"]) == {"X01", "X02", "X03"} and len(by_board["UPCOM"]) == 5 and "U06" not in by_board["UPCOM"]
    assert "NOB" not in {s.symbol for s in plan.symbols} and "ZZZ" not in {s.symbol for s in plan.symbols}
    assert [t for t in plan.targets()][:3] == [("index", "VNINDEX"), ("index", "HNXINDEX"), ("index", "UPCOMINDEX")]
    assert len(plan.targets()) == 3 + 13 and all(k == "symbol" for k, _ in plan.targets()[3:])
    values = [s.value for s in plan.symbols]
    assert values == sorted(values, reverse=True)                        # symbols are called from the highest value down


def test_plan_ignores_other_days_and_caps_the_number_of_calls(tmp_path):
    conn = sqlite3.connect(_db(tmp_path))
    plan = rr.plan_targets(conn, DAY)
    h02 = next(s for s in plan.symbols if s.symbol == "H02")
    assert h02.qty == 1_900                                              # the 10**9 tick belongs to 17/11
    assert len(plan.targets()) <= rc.MAX_INDICES + rc.MAX_SYMBOLS
    assert rr.plan_targets(conn, date(2026, 11, 19)).symbols == []


# ------------------------------------------------------------------------------------------ explanations
def test_explain_difference_only_states_numeric_coincidences_and_marks_the_rest_unverified():
    assert rr.explain_difference(0, opening=100, atc=50, deal=7) == "khớp"
    t = rr.explain_difference(-7, opening=100, atc=50, deal=7)
    assert "totalDeal" in t and "7" in t and "chưa được xác minh" in t
    assert "ATC" in rr.explain_difference(50, opening=100, atc=50, deal=7)
    assert "khớp mở cửa" in rr.explain_difference(-100, opening=100, atc=50, deal=7)
    assert "khớp mở cửa + ATC" in rr.explain_difference(-150, opening=100, atc=50, deal=7)
    unknown = rr.explain_difference(-12_345, opening=100, atc=50, deal=7)
    assert unknown.startswith("Nguyên nhân") and "chưa giải thích" in unknown
    assert rr.explain_difference(5, opening=0, atc=0, deal=0).startswith("Nguyên nhân")   # no candidate has a non-zero amount


# ------------------------------------------------------------------------------------------ fake SSI
class FakeSSI:
    """Answers the token endpoint and securitiesSummary like the real one, and remembers every request."""

    def __init__(self, rest, start_remaining=20, reject=(), token_status=200):
        self.rest, self.remaining, self.reject, self.token_status = dict(rest), start_remaining, set(reject), token_status
        self.calls = []

    def __call__(self, method, url, headers, body):
        parsed = urllib.parse.urlparse(url)
        self.calls.append((method, parsed.path, urllib.parse.parse_qs(parsed.query), dict(headers), body))
        if parsed.path == "/api/v3/auth/token":
            if self.token_status != 200:
                return self.token_status, {}, json.dumps({"code": "E401", "msg": f"bad credentials {KEY}"})
            return 200, {}, json.dumps({"tokenType": "Bearer", "accessToken": TOKEN, "refreshToken": REFRESH,
                                        "expiresAt": 1900000000, "refreshExpiresAt": 1900050000})
        assert parsed.path == "/api/v3/data/securitiesSummary", f"unexpected path {parsed.path}"
        q = urllib.parse.parse_qs(parsed.query)
        code = (q.get("symbol") or q.get("index"))[0]
        self.remaining -= 1
        if code in self.reject:
            return S.error_response("400999", "index not accepted", remaining=self.remaining)
        qty, value, deal = self.rest[code]
        return S.response([S.record(code, "2026/11/18", qty, value, deal=deal)], remaining=self.remaining)

    def summary_codes(self):
        return [(c[2].get("index") or c[2].get("symbol"))[0] for c in self.calls if c[1].endswith("securitiesSummary")]


def _rest_matching_the_stream(path):
    """REST totals equal to the stream totals, except where a test changes them."""
    conn = sqlite3.connect(path)
    ws = rc.ws_totals(conn, DAY)
    board = rc.ws_board_totals(conn, DAY)
    rest = {s: (t.qty, t.value, 0) for s, t in ws.items()}
    rest |= {"VNINDEX": (board["HOSE"].qty, board["HOSE"].value, 0), "HNXINDEX": (board["HNX"].qty, board["HNX"].value, 0),
             "UPCOMINDEX": (board["UPCOM"].qty, board["UPCOM"].value, 0)}
    return rest


def _run(path, http, env=ENV, *args):
    out = io.StringIO()
    code = rr.main(["--db", str(path), "--date", "2026-11-18", *args], env=env, http=http, out=out, sleep=lambda s: None)
    return code, out.getvalue()


def _fail_http(*_):
    raise AssertionError("the network function must not be called")


# ------------------------------------------------------------------------------------------ dry run
def test_dry_run_prints_the_plan_and_touches_nothing(tmp_path):
    path = _db(tmp_path)
    before = _sha(path)
    code, text = _run(path, _fail_http, {}, "--dry-run")                 # no keys in the environment, http would raise
    assert code == 0
    for needle in ("VNINDEX", "HNXINDEX", "UPCOMINDEX", "H01", "X01", "U01", "dry-run", "16 calls", "Remaining <= 2"):
        assert needle in text, needle
    assert "NOB" not in text and "ZZZ" not in text
    assert _sha(path) == before                                          # byte-identical: no table, no write
    conn = sqlite3.connect(path)
    assert "daily_summary" not in {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}


def test_dry_run_lists_value_and_quantity_per_symbol(tmp_path):
    _, text = _run(_db(tmp_path), _fail_http, {}, "--dry-run")
    assert "H03" in text and "90.000.000" in text                         # H03: 10,000 x 9,000 = 90 million VND


# ------------------------------------------------------------------------------------------ real run with the fake
def test_real_run_calls_only_token_and_securities_summary_in_the_planned_order(tmp_path):
    path = _db(tmp_path)
    ssi = FakeSSI(_rest_matching_the_stream(path))
    code, text = _run(path, ssi)
    assert code == 0, text
    methods_paths = [(c[0], c[1]) for c in ssi.calls]
    assert methods_paths[0] == ("POST", "/api/v3/auth/token")
    assert all(mp == ("GET", "/api/v3/data/securitiesSummary") for mp in methods_paths[1:])
    assert not any(w in c[1].lower() for c in ssi.calls for w in ("order", "fco", "trading"))
    assert sum(1 for c in ssi.calls if c[1].endswith("token")) == 1
    codes = ssi.summary_codes()
    assert codes[:3] == ["VNINDEX", "HNXINDEX", "UPCOMINDEX"] and len(codes) == 16 and len(set(codes)) == 16   # one call per code
    assert set(ssi.calls[0][4]) == {"apiKey", "apiSecret"}               # no otp, no transactionId
    assert ssi.calls[1][3]["Authorization"] == f"Bearer {TOKEN}"


def test_nothing_secret_is_ever_printed(tmp_path):
    path = _db(tmp_path)
    ssi = FakeSSI(_rest_matching_the_stream(path))
    _, text = _run(path, ssi)
    for secret in (KEY, SECRET, TOKEN, REFRESH):
        assert secret not in text


def test_first_call_is_vnindex_and_its_field_names_are_printed(tmp_path):
    path = _db(tmp_path)
    _, text = _run(path, FakeSSI(_rest_matching_the_stream(path)))
    head = text.split("Volume reconciliation")[0]
    assert "VNINDEX" in head and "totalMatch" in head and "totalMatchValue" in head and "tradingDate" in head
    assert head.index("VNINDEX") < head.index("H01")


def test_results_are_saved_and_a_rerun_does_not_duplicate_rows(tmp_path):
    path = _db(tmp_path)
    rest = _rest_matching_the_stream(path)
    _run(path, FakeSSI(rest))
    conn = sqlite3.connect(path)
    n1 = conn.execute("SELECT COUNT(*) FROM daily_summary").fetchone()[0]
    assert n1 == 16
    conn.close()
    _run(path, FakeSSI(rest))
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT COUNT(*), COUNT(DISTINCT kind || code || trading_date) FROM daily_summary").fetchone() == (16, 16)
    assert conn.execute("SELECT COUNT(*) FROM trade_tick").fetchone()[0] > 0       # existing tables untouched


def test_report_shows_quantity_and_value_differences_and_explains_only_what_it_can(tmp_path):
    path = _db(tmp_path)
    rest = _rest_matching_the_stream(path)
    q, v, _ = rest["H01"]
    rest["H01"] = (q + 150, v + 150 * 100_000, 0)                          # REST has 150 more = opening 100 + ATC 50 (in this sample)
    q, v, _ = rest["X01"]
    rest["X01"] = (q + 7, v + 7 * 20_000, 7)                                # REST has 7 more, equal to its totalDeal
    q, v, _ = rest["H03"]
    rest["H03"] = (q + 12_345, v + 12_345 * 10_000, 0)                      # nothing explains this
    _, text = _run(path, FakeSSI(rest))
    assert "-150" in text and "khớp mở cửa + ATC" in text                  # H01
    x01 = next(line for line in text.splitlines() if "X01" in line and "totalDeal" in line)
    assert "chưa được xác minh" in x01
    h03 = next(line for line in text.splitlines() if "H03" in line and "chưa giải thích" in line)
    assert h03.count("chưa giải thích") >= 1
    assert "Explanations of differences" in text
    h05 = [line for line in text.splitlines() if line.startswith("symbol") and "H05" in line][0]
    assert "+0,00%" in h05 or "0,00%" in h05                                # exact match: no explanation row for it
    assert not any("H05" in line and "chưa giải thích" in line for line in text.splitlines())


def test_a_rejected_index_is_reported_as_unverified_and_the_run_continues(tmp_path):
    path = _db(tmp_path)
    ssi = FakeSSI(_rest_matching_the_stream(path), reject={"HNXINDEX", "UPCOMINDEX"})
    code, text = _run(path, ssi)
    assert code == 0
    assert len(ssi.summary_codes()) == 16                                   # no retry, no other index code tried
    assert "HNXINDEX" in text and "UPCOMINDEX" in text and "index not accepted" in text
    rejected = [line for line in text.splitlines() if "HNXINDEX" in line and "Unverified" in line]
    assert rejected
    assert not any(c in ssi.summary_codes() for c in ("HNX30", "HNXINDEX2", "VN30"))


def test_stops_when_the_rate_limit_remaining_reaches_two(tmp_path):
    path = _db(tmp_path)
    ssi = FakeSSI(_rest_matching_the_stream(path), start_remaining=10)     # remaining after calls: 9, 8, ..., 2 at the 8th
    code, text = _run(path, ssi)
    assert code == 0 and len(ssi.summary_codes()) == 8
    assert "X-RateLimit-Remaining = 2" in text and "not called" in text.lower()
    for code in ssi.summary_codes()[:8]:
        assert code in text
    not_called = text.split("Not called:")[1]
    assert "X01" in not_called and "U05" in not_called and "H03" not in not_called      # everything after the 8th call was left out
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT COUNT(*) FROM daily_summary").fetchone()[0] == 8        # only what was fetched is saved


# ------------------------------------------------------------------------------------------ refusals
def test_missing_credentials_stop_before_any_request_and_name_only_the_variables(tmp_path):
    path = _db(tmp_path)
    code, text = _run(path, _fail_http, {})
    assert code == 2 and "SSI_API_KEY" in text and "SSI_API_SECRET" in text
    code, text = _run(path, _fail_http, {"SSI_API_KEY": KEY})
    assert code == 2 and KEY not in text


def test_token_failure_stops_cleanly_without_any_summary_call_and_masks_the_echo(tmp_path):
    path = _db(tmp_path)
    ssi = FakeSSI(_rest_matching_the_stream(path), token_status=401)
    code, text = _run(path, ssi)
    assert code == 1 and [c[1] for c in ssi.calls] == ["/api/v3/auth/token"]
    assert KEY not in text and SECRET not in text and "***" in text
    conn = sqlite3.connect(path)
    assert "daily_summary" not in {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}   # nothing created on failure


def test_missing_database_or_no_data_for_the_day_creates_nothing(tmp_path):
    code, text = _run(tmp_path / "nope.db", _fail_http, ENV)
    assert code == 2 and not (tmp_path / "nope.db").exists()
    path = _db(tmp_path)
    out = io.StringIO()
    assert rr.main(["--db", str(path), "--date", "2026-11-19"], env=ENV, http=_fail_http, out=out) == 2
    assert "no trade_tick" in out.getvalue().lower()


def test_bad_date_is_rejected(tmp_path):
    out = io.StringIO()
    assert rr.main(["--db", str(_db(tmp_path)), "--date", "18/11/2026"], env=ENV, http=_fail_http, out=out) == 2


def test_script_wrapper_dry_run_via_subprocess_needs_no_keys_and_no_network(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    path = _db(tmp_path)
    script = Path(__file__).resolve().parents[1] / "scripts" / "reconcile_run.py"
    env = {k: v for k, v in os.environ.items() if k not in ("SSI_API_KEY", "SSI_API_SECRET")}
    r = subprocess.run([sys.executable, str(script), "--db", str(path), "--date", "2026-11-18", "--dry-run"],
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    assert r.returncode == 0, r.stderr
    assert "dry-run" in r.stdout and "VNINDEX" in r.stdout


def test_network_failure_is_reported_cleanly_without_traceback_or_secrets(tmp_path):
    import urllib.error

    path = _db(tmp_path)

    def broken(method, url, headers, body):
        raise urllib.error.URLError(f"[SSL: UNEXPECTED_EOF_WHILE_READING] while sending {KEY} to {url}")

    before = _sha(path)
    code, text = _run(path, broken)
    assert code == 1 and "network" in text.lower() and "URLError" in text
    assert "Traceback" not in text and KEY not in text and SECRET not in text
    assert "retry" in text.lower()                                         # tells the user it can simply be run again
    assert _sha(path) == before                                            # nothing was written


def test_network_failure_in_the_middle_stops_the_run_and_keeps_what_was_already_fetched(tmp_path):
    import urllib.error

    path = _db(tmp_path)
    ssi = FakeSSI(_rest_matching_the_stream(path))
    calls = {"n": 0}

    def flaky(method, url, headers, body):
        calls["n"] += 1
        if calls["n"] == 6:                                                # token call + 4 summaries succeed, the 5th summary fails
            raise urllib.error.URLError("connection reset")
        return ssi(method, url, headers, body)

    code, text = _run(path, flaky)
    conn = sqlite3.connect(path)
    assert code == 0
    assert conn.execute("SELECT COUNT(*) FROM daily_summary").fetchone()[0] == 4      # what was fetched is kept
    assert calls["n"] == 6                                                            # no more calls after the failure
    assert "Stopped" in text and "network failure" in text.lower() and "retry" in text.lower()


# ------------------------------------------------------------------------------------------ resume
def _prefetched(path, codes):
    conn = sqlite3.connect(path)
    rest = _rest_matching_the_stream(path)
    for kind, code in codes:
        q, v, d = rest[code]
        rc.save_summary(conn, kind, code, [rc.parse_summary_record(S.record(code, "2026/11/18", q, v, deal=d))], rc.datetime.now(rc.config.TZ))
    conn.close()


def test_resume_calls_only_what_is_missing_and_reports_everything(tmp_path):
    path = _db(tmp_path)
    plan = rr.plan_targets(sqlite3.connect(path), DAY).targets()
    done, missing = plan[:10], plan[10:]
    _prefetched(path, done)
    ssi = FakeSSI(_rest_matching_the_stream(path))
    code, text = _run(path, ssi, ENV, "--resume")
    assert code == 0, text
    assert ssi.summary_codes() == [c for _, c in missing]                      # nothing already saved is requested again
    assert "already saved" in text.lower() and "6 call" in text
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT COUNT(*) FROM daily_summary").fetchone()[0] == 16
    assert text.count("symbol H04") >= 1 and "Volume reconciliation" in text      # the report covers old and new rows


def test_resume_with_everything_saved_makes_no_request_and_no_token_call(tmp_path):
    path = _db(tmp_path)
    plan = rr.plan_targets(sqlite3.connect(path), DAY).targets()
    _prefetched(path, plan)
    code, text = _run(path, _fail_http, ENV, "--resume")
    assert code == 0 and "nothing left to fetch" in text.lower() and "Volume reconciliation" in text


def test_resume_dry_run_lists_what_is_already_saved_and_touches_nothing(tmp_path):
    path = _db(tmp_path)
    plan = rr.plan_targets(sqlite3.connect(path), DAY).targets()
    _prefetched(path, plan[:4])
    before = _sha(path)
    code, text = _run(path, _fail_http, {}, "--resume", "--dry-run")
    assert code == 0 and "already saved (4)" in text and "12 call" in text
    assert _sha(path) == before


def test_without_resume_every_target_is_called_again(tmp_path):
    path = _db(tmp_path)
    plan = rr.plan_targets(sqlite3.connect(path), DAY).targets()
    _prefetched(path, plan[:4])
    ssi = FakeSSI(_rest_matching_the_stream(path))
    _run(path, ssi)
    assert len(ssi.summary_codes()) == 16


# ------------------------------------------------------------------------------------------ pacing and retry on HTTP 429 (fake HTTP, fake sleep)
class Throttling(FakeSSI):
    """Answers 429 once to the second securitiesSummary call, like the real API did on 2026-11-20 (cause unknown)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.n, self.throttled = 0, False

    def __call__(self, method, url, headers, body):
        if "securitiesSummary" in url:
            self.n += 1
            if self.n == 2 and not self.throttled:
                self.throttled = True
                return 429, {"X-RateLimit-Remaining": "0"}, json.dumps({"code": "429", "msg": "Too many requests"})
        return super().__call__(method, url, headers, body)


def _run_paced(path, http, pauses, *args):
    out = io.StringIO()
    code = rr.main(["--db", str(path), "--date", "2026-11-18", *args], env=ENV, http=http, out=out, sleep=pauses.append)
    return code, out.getvalue()


def test_run_paces_the_calls_by_default_and_retries_a_429(tmp_path):
    path = _db(tmp_path)
    ssi = Throttling(_rest_matching_the_stream(path))
    pauses = []
    code, text = _run_paced(path, ssi, pauses)
    n = len(ssi.summary_codes())
    assert code == 0 and "Stopped:" not in text and ssi.throttled
    assert ssi.n == n + 1                                                   # every code answered; the fake was asked once more (the 429)
    assert pauses.count(1.5) == n - 1 and pauses.count(2.0) == 1            # 1.5 s between the codes, one 2 s back-off for the 429
    assert "429" in text and "retry" in text.lower() and "Unverified" in text
    pacing = [ln for ln in text.splitlines() if ln.startswith("Pacing:")][0]
    assert "NEO API" in pacing and "X-RateLimit-Limit is 20" in pacing and "Unverified" in pacing      # where "5 per second" comes from, and what SSI states
    assert "recalls" not in pacing and "not in the copied docs" not in pacing                         # the old wording is gone


def test_min_interval_is_configurable_and_zero_disables_the_pause(tmp_path):
    path = _db(tmp_path)
    pauses = []
    code, _ = _run_paced(path, FakeSSI(_rest_matching_the_stream(path)), pauses, "--min-interval", "0")
    assert code == 0 and pauses == []
    pauses = []
    _run_paced(path, FakeSSI(_rest_matching_the_stream(path)), pauses, "--min-interval", "0.5", "--resume")
    assert set(pauses) <= {0.5}


def test_negative_min_interval_is_refused(tmp_path):
    out = io.StringIO()
    assert rr.main(["--db", str(_db(tmp_path)), "--date", "2026-11-18", "--min-interval", "-1"], env=ENV, http=_fail_http, out=out) == 2
