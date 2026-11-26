"""A BREAK flag left over from the lunch break is not trusted once the listing schedule has been in continuous matching for 60 s.

Evidence: on 2026-11-20 the afternoon LO flag of all three boards never arrived, so the effective flag stayed BREAK until ATC and every
snapshot of 14:18-14:29 was left out of metrics_1m. The rule only RE-CLASSIFIES snapshots that exist; it creates no data.
All databases below are SAMPLE data built for the tests, not market data.
"""
import copy
from datetime import date, datetime

import pytest

from liquidity_lens import config
from liquidity_lens.analytics.materialize import effective_flag, materialize_metrics
from liquidity_lens.analytics.sessions import BoardFlagTimeline
from liquidity_lens.collector.pipeline import Pipeline
from liquidity_lens.data.report import data_quality_report, format_report
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board
from tests.fixtures.ssi_doc_samples import MARKET_FLAG, MARKET_REF, QUOTE, TZ

D = (2026, 11, 20)
BREAK_AT = "2026-11-20T11:30:00.000+07:00"


def _t(h, m, s=0):
    return datetime(*D, h, m, s, tzinfo=TZ)


@pytest.mark.parametrize("board", ["HOSE", "HNX", "UPCOM"])
def test_stale_break_is_replaced_by_the_schedule_after_60_seconds(board):
    assert effective_flag("BREAK", _t(14, 20), board, flag_ts=BREAK_AT) == "LO"
    assert effective_flag("BREAK", _t(13, 1, 0), board, flag_ts=BREAK_AT) == "LO"          # exactly 60 s after the 13:00 mark
    assert effective_flag("BREAK", _t(13, 0, 59), board, flag_ts=BREAK_AT) == "BREAK"      # not yet 60 s
    assert effective_flag("BREAK", _t(13, 0, 0), board, flag_ts=BREAK_AT) == "BREAK"


def test_break_is_kept_in_the_lunch_break_and_when_it_is_newer_than_the_schedule_mark():
    assert effective_flag("BREAK", _t(12, 0), "HOSE", flag_ts=BREAK_AT) == "BREAK"         # schedule says no continuous matching
    assert effective_flag("BREAK", _t(13, 30), "HOSE", flag_ts="2026-11-20T13:20:00.000+07:00") == "BREAK"   # the exchange sent BREAK after 13:00
    assert effective_flag("BREAK", _t(14, 20), "HOSE") == "BREAK"                          # no flag time given: old behaviour
    assert effective_flag("BREAK", _t(14, 20), None, flag_ts=BREAK_AT) == "BREAK"          # unknown board: no guess


def test_the_rule_touches_only_break():
    for flag in ("ATC", "C", "LO", "ATO"):
        assert effective_flag(flag, _t(14, 20), "HOSE", flag_ts=BREAK_AT) == flag
    assert effective_flag(None, _t(14, 20), "HOSE", flag_ts=None) == "LO"                   # existing fallback is unchanged


def test_morning_break_is_not_touched_before_the_afternoon_window():
    # a BREAK flag stamped at the very mark of the window (not older than it) is the exchange's own word: kept
    assert effective_flag("BREAK", _t(9, 30), "HNX", flag_ts="2026-11-20T09:00:00.000+07:00") == "BREAK"


def test_timeline_returns_the_time_of_the_flag_in_force():
    tl = BoardFlagTimeline([("HOSE", "2026-11-20T09:15:00.000+07:00", "LO"), ("HOSE", BREAK_AT, "BREAK")])
    assert tl.flag_and_ts_at("HOSE", "2026-11-20T14:20:00.000+07:00") == ("BREAK", BREAK_AT)
    assert tl.flag_and_ts_at("HOSE", "2026-11-20T09:00:00.000+07:00") == (None, None)
    assert tl.flag_and_ts_at("XXX", "2026-11-20T14:20:00.000+07:00") == (None, None)


def _quote(h, m, s, bid_qty):
    q = copy.deepcopy(QUOTE)
    q["t"] = f"2026/11/20 {h:02d}:{m:02d}:{s:02d}"
    q["bids"][0][1] = str(bid_qty)
    return q


def _recv(h, m, s):
    return datetime(*D, h, m, s, 500000, tzinfo=TZ)


def _day(tmp_path, with_pm_lo):
    conn = init_db(tmp_path / "t.db")
    p = Pipeline(conn)
    p.handle("market_ref", MARKET_REF, _recv(9, 0, 0))
    for hh, mm, flag in ((9, 15, "LO"), (11, 30, "BREAK")) + (((13, 0, "LO"),) if with_pm_lo else ()):
        f = copy.deepcopy(MARKET_FLAG)
        f["t"], f["f"] = f"2026/11/20 {hh:02d}:{mm:02d}:00", flag
        p.handle("market_flag", f, _recv(hh, mm, 0))
    for i in range(3):
        p.handle("quote", _quote(9, 20 + i, 10, 3000 + 100 * i), _recv(9, 20 + i, 10))
    for i in range(12):                                          # frames come back at 14:18 after a silence, the LO flag never arrived
        p.handle("quote", _quote(14, 18 + i, 10, 3000 + 100 * i), _recv(14, 18 + i, 10))
    p.handle("quote", _quote(12, 0, 10, 3000), _recv(12, 0, 10))   # lunch break: must stay out of the bars
    return conn


def _minutes(conn):
    return [r[0][11:16] for r in conn.execute("SELECT minute FROM metrics_1m ORDER BY minute")]


@pytest.mark.parametrize("with_pm_lo", [True, False])
def test_report_by_board_applies_the_stale_break_rule_like_the_minute_bars(tmp_path, with_pm_lo):
    conn = _day(tmp_path, with_pm_lo=with_pm_lo)
    save_symbol_board(conn, {QUOTE["s"]: "HOSE"})
    rep = data_quality_report(conn, date(*D))
    board = rep["by_board"]["HOSE"]
    assert board["snapshots_by_effective_flag"] == {"LO": 15, "BREAK": 1}      # 3 morning + 12 afternoon; only the 12:00 one is BREAK
    assert board["snapshots"] == 16 and board["snapshots_from_fallback"] == 0   # a re-classified BREAK is not "no flag yet"
    assert "stale BREAK" in format_report(date(*D), 0, 0, rep)


def test_materialize_keeps_a_day_that_has_its_pm_lo_flag_unchanged(tmp_path):
    conn = _day(tmp_path, with_pm_lo=True)
    materialize_metrics(conn, date(*D), window=10, min_periods=5)
    assert _minutes(conn) == ["09:20", "09:21", "09:22"] + [f"14:{m}" for m in range(18, 30)]


def test_materialize_uses_the_schedule_when_the_pm_lo_flag_is_missing_but_never_adds_a_minute_without_a_snapshot(tmp_path):
    conn = _day(tmp_path, with_pm_lo=False)
    materialize_metrics(conn, date(*D), window=10, min_periods=5)
    got = _minutes(conn)
    assert got == ["09:20", "09:21", "09:22"] + [f"14:{m}" for m in range(18, 30)]         # same bars as with the flag
    assert "12:00" not in got                                                              # the lunch-break snapshot stays excluded
    assert len(got) == 15                                                                  # exactly one bar per snapshot minute, nothing filled
