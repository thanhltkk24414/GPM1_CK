"""Extra report tables: exceedance of the official thresholds per board (in and out of sample), raw delay of the data, collector events per day.

All databases below are SAMPLE data built for the tests, not market data.
"""
import importlib.util
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from liquidity_lens import config
from liquidity_lens.analytics import report_tables_extra as rx
from liquidity_lens.data.store import init_db
from liquidity_lens.data.symbol_board import save_symbol_board

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "export_extra_tables.py"
CAL, OUT, HOLIDAY = "2026-11-18", "2026-11-26", "2026-11-24"


def _stamp(day, hms):
    return f"{day}T{hms}+07:00"


def _later(stamp, seconds):
    return (datetime.fromisoformat(stamp) + timedelta(seconds=seconds)).isoformat(timespec="milliseconds")


def _bar(conn, symbol, day, i, z):
    minute = _stamp(day, f"{9 + i // 60:02d}:{i % 60:02d}:00")
    conn.execute("INSERT INTO metrics_1m (symbol, minute, z_obi3) VALUES (?, ?, ?)", (symbol, minute, z))


def _trade(conn, day, hms, lag, symbol="AAA"):
    ts = _stamp(day, hms)
    conn.execute("INSERT INTO trade_tick (symbol, ts, price, qty, side, total_vol, received_at) VALUES (?, ?, 1, 1, 'B', 1, ?)", (symbol, ts, _later(ts, lag)))


def _event(conn, day, hms, name, detail=None):
    conn.execute("INSERT INTO collector_events (ts, event, detail) VALUES (?, ?, ?)", (_stamp(day, hms), name, detail))


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "sample.db"
    conn = init_db(p)
    save_symbol_board(conn, {"AAA": "HOSE", "BBB": "HNX"})
    for i in range(100):                                      # |z| = 0.01 .. 1.00 on the calibration day: p95 = 0.9505, p99 = 0.9901
        _bar(conn, "AAA", CAL, i, (i + 1) / 100)
    for i, z in enumerate([-2.0, 0.5, 0.97, 0.995]):
        _bar(conn, "AAA", OUT, i, z)
    _bar(conn, "BBB", OUT, 10, 0.1)
    _bar(conn, "CCC", OUT, 11, 5.0)                           # not in symbol_board: only in the total
    _bar(conn, "AAA", OUT, 12, None)                          # no z-score: not counted
    for hms, lag in (("09:00:00", 1), ("09:30:00", 2), ("10:00:00", 3), ("10:30:00", 4), ("11:29:59", 100)):
        _trade(conn, OUT, hms, lag)
    for hms, lag in (("13:00:00", -2), ("14:00:00", 6), ("14:59:59", 40)):
        _trade(conn, OUT, hms, lag)
    _trade(conn, OUT, "12:00:00", 999)                        # lunch break: in neither session
    ts = _stamp(OUT, "09:15:00")
    conn.execute("INSERT INTO book_snapshot (symbol, ts, received_at, n_bids, n_asks, flags) VALUES ('AAA', ?, ?, 0, 0, '')", (ts, _later(ts, 0.5)))
    for hms, name, detail in (("08:00:00", "COLLECTOR_START", "{}"), ("08:00:01", "CONNECT", "wss"), ("09:01:30", "SILENCE_RECONNECT", None),
                              ("09:01:35", "CONNECT", "wss"), ("09:03:05", "SILENCE_RECONNECT", None), ("09:03:10", "CONNECT", "wss"),
                              ("09:03:11", "SUBSCRIBE_ACK", '{"status": "ok"}'), ("09:03:11", "SUBSCRIBE_ACK", '{"status": "ok"}'),
                              ("09:03:12", "SUBSCRIBE_ACK", '{"status": "error"}'), ("09:04:00", "HEARTBEAT", None), ("15:00:00", "SESSION_SUMMARY", "{}")):
        _event(conn, HOLIDAY, hms, name, detail)
    _event(conn, OUT, "08:55:00", "COLLECTOR_START", "{}")
    for kind in ("quote", "quote", "trade", "market_flag"):
        conn.execute("INSERT INTO raw_message (received_at, kind, payload) VALUES (?, ?, '{}')", (_stamp(OUT, "09:00:00"), kind))
    _event(conn, "2026-11-17", "09:00:00", "COLLECTOR_START", "{}")      # rehearsal day: left out by default
    conn.commit()
    conn.close()
    return p


def _rows(table, **match):
    return [r for r in table.as_dicts() if all(r[k] == v for k, v in match.items())]


def test_exceedance_uses_the_calibrated_thresholds_per_board_and_marks_the_sample(path):
    conn = rx.connect_ro(path)
    t = rx.exceedance(conn, [CAL, OUT], calibration_dates=[CAL])
    conn.close()
    assert t.key == "13_vuot_nguong_theo_san" and len(t.columns) == len(t.keys)
    hose_cal = _rows(t, day=CAL, board="HOSE", metric="obi3")[0]
    assert (hose_cal["n_z"], hose_cal["share_watch"], hose_cal["share_alert"], hose_cal["sample"]) == (100, 0.05, 0.01, "trong mẫu")
    assert hose_cal["watch"] == pytest.approx(0.9505) and hose_cal["alert"] == pytest.approx(0.9901)
    hose = _rows(t, day=OUT, board="HOSE", metric="obi3")[0]
    assert (hose["n_z"], hose["share_watch"], hose["share_alert"], hose["sample"]) == (4, 0.75, 0.5, "ngoài mẫu")     # |z|, >= threshold
    every = _rows(t, day=OUT, board="tất cả", metric="obi3")[0]
    assert every["n_z"] == 6 and every["share_watch"] == pytest.approx(4 / 6) and every["share_alert"] == pytest.approx(3 / 6)
    assert _rows(t, day=OUT, board="HNX", metric="obi3")[0]["share_watch"] == 0
    empty = _rows(t, day=OUT, board="tất cả", metric="volume")[0]
    assert empty["n_z"] == 0 and empty["share_watch"] is None and empty["watch"] is None                              # blank, never 0
    mean = _rows(t, day=rx.CALIBRATION_MEAN, board="HOSE", metric="obi3")[0]
    assert (mean["share_watch"], mean["share_alert"], mean["n_z"]) == (0.05, 0.01, None)


def test_latency_is_the_raw_difference_per_session_and_leaves_the_lunch_break_out(path):
    conn = rx.connect_ro(path)
    t = rx.latency(conn, [CAL, OUT])
    conn.close()
    am = _rows(t, day=OUT, kind="khớp lệnh", session="sáng")[0]
    assert (am["n"], am["median_s"], am["min_s"], am["max_s"], am["n_over_5"], am["n_over_30"]) == (5, 3.0, 1.0, 100.0, 1, 1)
    assert am["p95_s"] == pytest.approx(80.8)                                                                         # linear interpolation
    pm = _rows(t, day=OUT, kind="khớp lệnh", session="chiều")[0]
    assert (pm["n"], pm["median_s"], pm["min_s"], pm["n_over_5"], pm["n_over_30"]) == (3, 6.0, -2.0, 2, 1)            # negative values are kept: receiver clock
    book = _rows(t, day=OUT, kind="sổ lệnh", session="sáng")[0]
    assert (book["n"], book["median_s"]) == (1, 0.5)
    assert not _rows(t, day=CAL)                                                                                      # no tick that day: no invented row
    assert any(CAL in n for n in t.notes) and any("[KẾT QUẢ]" in n for n in t.notes)


def test_collector_events_counts_every_day_that_has_events_even_without_data(path):
    conn = rx.connect_ro(path)
    days = rx.event_days(conn, exclude=config.REHEARSAL_DATES)
    t = rx.collector_events(conn, days)
    conn.close()
    assert days == [HOLIDAY, OUT]
    h = _rows(t, day=HOLIDAY)[0]
    assert (h["frames_quote"], h["frames_trade"], h["frames_market_flag"]) == (0, 0, 0)
    assert (h["COLLECTOR_START"], h["CONNECT"], h["SILENCE_RECONNECT"], h["DISCONNECT"], h["SESSION_SUMMARY"]) == (1, 3, 2, 0, 1)
    assert (h["ack_ok"], h["ack_error"], h["other_events"], h["first_event"], h["last_event"]) == (2, 1, 1, "08:00:00", "15:00:00")
    o = _rows(t, day=OUT)[0]
    assert (o["frames_quote"], o["frames_trade"], o["frames_market_flag"], o["COLLECTOR_START"]) == (2, 1, 1, 1)


def test_the_command_writes_the_three_tables_and_does_not_touch_the_database(path, tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("export_extra_tables", SCRIPT)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    before = path.read_bytes()
    out = tmp_path / "out"
    assert tool.main(["--db", str(path), "--out", str(out)]) == 0
    assert path.read_bytes() == before
    names = sorted(p.name for p in out.iterdir())
    assert names == ["13_vuot_nguong_theo_san.csv", "14_do_tre.csv", "15_su_kien_collector.csv", "report_tables_extra.md"]
    text = (out / "report_tables_extra.md").read_text(encoding="utf-8")
    assert HOLIDAY in text and OUT in text and "2026-11-17" not in text.split("\n## ", 1)[1]
    assert tool.main(["--db", str(tmp_path / "none.db"), "--out", str(out)]) == 2
    assert not (tmp_path / "none.db").exists()
    with pytest.raises(SystemExit):
        tool.main(["--out", str(out)])                       # --db is required: the main database is never picked silently
