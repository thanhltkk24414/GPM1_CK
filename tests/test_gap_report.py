"""Gap report (scripts/gap_report.py). SAMPLE DATA: an invented day with invented frame counts and symbols S01..S20.

Layout of the sample day 2026-11-19:
  collector: START 08:45:50, CONNECT 08:45:52, DISCONNECT 10:00:10, CONNECT_FAILED 10:00:40, RECONNECT_WAIT 10:00:41, CONNECT 10:02:40,
             SESSION_SUMMARY 11:41:00 (stop in the lunch break), START 12:27:00, CONNECT 12:27:05, SESSION_SUMMARY 15:00:30
  frames per minute: morning 100 quote + 50 trade; 10:00 has only 10 + 5, 10:01 and 10:02 have none; 10:30 has 10 + 5 with NO event;
                     afternoon 13:00-14:44 has 80 + 40; 14:45-14:59 (only UPCOM trades) has 8 + 4
  bars (metrics_1m): every minute of the morning and afternoon has 20 symbols, except 10:00-10:02 where only S01 and S02 have a bar
"""
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
import subprocess
import sys

import pytest

from liquidity_lens import config
from liquidity_lens.analytics import gap_report as gr
from liquidity_lens.data.store import init_db

DAY = "2026-11-19"
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "gap_report.py"


def _ts(hms: str) -> str:
    return f"{DAY}T{hms}+07:00"


def _minutes(start: str, end: str):
    t = datetime.fromisoformat(f"{DAY}T{start}:00")
    stop = datetime.fromisoformat(f"{DAY}T{end}:00")
    while t < stop:
        yield t
        t += timedelta(minutes=1)


def build(path: Path) -> Path:
    conn = init_db(path)
    events = [("08:45:50.000", "COLLECTOR_START", '{"symbols": []}'), ("08:45:52.000", "CONNECT", "wss://sample"),
              ("10:00:10.000", "DISCONNECT", "closed code=None reason=None"), ("10:00:40.000", "CONNECT_FAILED", "TimeoutError: sample"),
              ("10:00:41.000", "RECONNECT_WAIT", "1.1s"), ("10:02:40.000", "CONNECT", "wss://sample"),
              ("11:41:00.000", "SESSION_SUMMARY", "{}"), ("12:27:00.000", "COLLECTOR_START", '{"symbols": []}'),
              ("12:27:05.000", "CONNECT", "wss://sample"), ("15:00:30.000", "SESSION_SUMMARY", "{}")]
    raw, bars = [], []
    with conn:
        conn.executemany("INSERT INTO collector_events (ts, event, detail) VALUES (?, ?, ?)", [(_ts(t), e, d) for t, e, d in events])
        for t in list(_minutes("09:00", "11:30")) + list(_minutes("13:00", "15:00")):
            hm = t.strftime("%H:%M")
            if "09:00" <= hm < "11:30":
                q, tr = 100, 50
                if hm == "10:00":
                    q, tr = 10, 5
                elif hm in ("10:01", "10:02"):
                    q, tr = 0, 0
                elif hm == "10:30":
                    q, tr = 10, 5                                   # low with no event at all
            elif hm < "14:45":
                q, tr = 80, 40
            else:
                q, tr = 8, 4
            stamp = t.strftime(f"{DAY}T%H:%M:30.000+07:00")
            raw += [(stamp, "quote", "{}")] * q + [(stamp, "trade", "{}")] * tr
            n_sym = 2 if hm in ("10:00", "10:01", "10:02") else 20
            for k in range(1, n_sym + 1):
                bars.append((f"S{k:02d}", t.strftime(f"{DAY}T%H:%M:00+07:00"), 10.0, 0.1, 5))
        conn.executemany("INSERT INTO raw_message (received_at, kind, payload) VALUES (?, ?, ?)", raw)
        conn.executemany("INSERT INTO metrics_1m (symbol, minute, spread_bps, obi3, volume) VALUES (?, ?, ?, ?, ?)", bars)
    conn.close()
    return path


@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    c = gr.connect_ro(build(tmp_path_factory.mktemp("gap") / "g.db"))
    yield c
    c.close()


# ------------------------------------------------------------------------------------------ events and gaps
def test_events_listed_with_trading_flag(conn):
    ev = gr.list_events(conn, date.fromisoformat(DAY))
    assert [e.event for e in ev] == ["COLLECTOR_START", "DISCONNECT", "CONNECT_FAILED", "RECONNECT_WAIT", "COLLECTOR_START"]
    assert [e.time for e in ev][1] == "10:00:10" and ev[0].time == "08:45:50"
    assert [e.in_trading for e in ev] == [False, True, True, True, False]                # 08:45 and 12:27 are not trading time
    assert "TimeoutError" in ev[2].detail and len(ev[0].detail) <= 80                   # details are shortened, never the secrets


def test_gap_in_trading_time_is_lost_data_and_the_lunch_stop_is_not(conn):
    gaps = gr.trading_gaps(conn, date.fromisoformat(DAY))
    lost = [g for g in gaps if g.lost_seconds > 0]
    assert len(lost) == 1 and lost[0].start == "10:00:10" and lost[0].end == "10:02:40" and lost[0].lost_seconds == 150
    lunch = [g for g in gaps if g.lost_seconds == 0]
    assert len(lunch) == 1 and lunch[0].start == "11:41:00" and lunch[0].end == "12:27:05"


# ------------------------------------------------------------------------------------------ frames per minute
def test_minute_frame_counts_against_the_median_of_the_same_segment(conn):
    r = gr.minute_report(conn, date.fromisoformat(DAY), ratio=0.25)
    assert [s.name for s in r.segments] == ["mở cửa", "sáng", "chiều", "ATC", "cuối phiên (chỉ UPCOM)"]
    seg = {s.name: s for s in r.segments}
    assert (seg["mở cửa"].start, seg["mở cửa"].end) == ("09:00", "09:15")              # HOSE is in ATO: few trades, its own baseline
    assert (seg["sáng"].start, seg["sáng"].end) == ("09:15", "11:30")
    assert (seg["chiều"].start, seg["chiều"].end) == ("13:00", "14:30")
    assert (seg["ATC"].start, seg["ATC"].end) == ("14:30", "14:45")                     # HOSE and HNX are in ATC: no continuous matching
    assert seg["sáng"].median_quote == 100 and seg["sáng"].median_trade == 50
    assert seg["mở cửa"].median_quote == 100
    assert seg["chiều"].median_quote == 80 and seg["chiều"].median_trade == 40
    assert seg["ATC"].median_quote == 80
    assert seg["cuối phiên (chỉ UPCOM)"].median_quote == 8                              # after 14:45 the baseline is its own
    flagged = [(m.minute, m.quote, m.trade) for m in r.flagged]
    assert flagged == [("10:00", 10, 5), ("10:01", 0, 0), ("10:02", 0, 0), ("10:30", 10, 5)]      # 14:45-14:59 is NOT flagged


def test_flagged_minutes_are_grouped_and_classified_by_events(conn):
    r = gr.minute_report(conn, date.fromisoformat(DAY), ratio=0.25)
    runs = [(w.first, w.last, w.explained_by_gap) for w in r.windows]
    assert runs == [("10:00", "10:02", True), ("10:30", "10:30", False)]


def test_a_stricter_ratio_flags_less(conn):
    r = gr.minute_report(conn, date.fromisoformat(DAY), ratio=0.05)
    assert [m.minute for m in r.flagged] == ["10:01", "10:02"]                           # only the empty minutes remain


# ------------------------------------------------------------------------------------------ missing bars
def test_missing_bars_and_affected_symbols_are_counted_not_filled(conn):
    r = gr.bar_report(conn, date.fromisoformat(DAY), ratio=0.25)
    w1, w2 = r.windows
    assert (w1.first, w1.last) == ("10:00", "10:02")
    assert w1.bars_missing_estimate == 3 * 18 and w1.symbols_affected == 18               # S03..S20 vanished for three minutes
    assert w2.bars_missing_estimate == 0 and w2.symbols_affected == 0                     # frames were low at 10:30 but every symbol has a bar
    assert r.total_bars_missing == 54 and r.total_symbols_affected == 18
    assert "không điền" in r.note or "không nội suy" in r.note


def test_day_without_anything_unusual_reports_zero(tmp_path):
    p = tmp_path / "quiet.db"
    c = init_db(p)
    with c:
        for t in list(_minutes("09:00", "11:30")) + list(_minutes("13:00", "15:00")):
            stamp = t.strftime(f"{DAY}T%H:%M:30.000+07:00")
            c.executemany("INSERT INTO raw_message (received_at, kind, payload) VALUES (?, 'quote', '{}')", [(stamp,)] * 50)
            c.executemany("INSERT INTO metrics_1m (symbol, minute, spread_bps) VALUES (?, ?, 1.0)",
                          [(f"S{k:02d}", t.strftime(f"{DAY}T%H:%M:00+07:00")) for k in range(1, 6)])
    c.close()
    ro = gr.connect_ro(p)
    assert gr.minute_report(ro, date.fromisoformat(DAY)).flagged == []
    assert gr.bar_report(ro, date.fromisoformat(DAY)).total_bars_missing == 0
    assert gr.trading_gaps(ro, date.fromisoformat(DAY)) == []
    ro.close()


def test_day_with_no_frames_says_so_instead_of_inventing_numbers(tmp_path):
    p = tmp_path / "empty.db"
    init_db(p).close()
    ro = gr.connect_ro(p)
    r = gr.minute_report(ro, date.fromisoformat(DAY))
    assert r.flagged == [] and r.segments == [] and "không có" in r.note.lower()
    ro.close()


# ------------------------------------------------------------------------------------------ rendering and CLI
def test_render_has_the_requested_sections(conn):
    text = gr.render(conn, date.fromisoformat(DAY), ratio=0.25)
    for needle in ("2026-11-19", "COLLECTOR_START", "DISCONNECT", "CONNECT_FAILED", "RECONNECT_WAIT", "10:00:10", "150",
                   "Gián đoạn trong giờ giao dịch", "Phút thiếu", "10:30", "không có sự kiện", "Thanh metrics_1m thiếu", "không điền",
                   "nghỉ trưa"):
        assert needle in text, needle


def test_cli_is_read_only_and_reports(tmp_path):
    import hashlib
    path = build(tmp_path / "cli.db")
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    out = tmp_path / "gap.md"
    r = subprocess.run([sys.executable, str(SCRIPT), "--db", str(path), "--date", DAY, "--out", str(out)], capture_output=True,
                       text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
    assert "Phút thiếu" in r.stdout and out.read_text(encoding="utf-8") == r.stdout.rstrip("\n") + "\n" or out.exists()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == before
    bad = subprocess.run([sys.executable, str(SCRIPT), "--db", str(tmp_path / "nope.db"), "--date", DAY], capture_output=True, text=True,
                         encoding="utf-8", timeout=60)
    assert bad.returncode == 2 and not (tmp_path / "nope.db").exists()
    assert subprocess.run([sys.executable, str(SCRIPT), "--db", str(path), "--date", "19/11/2026"], capture_output=True, text=True,
                          timeout=60).returncode == 2


def test_a_quiet_opening_auction_and_closing_auction_are_not_flagged_against_the_continuous_median(tmp_path):
    """Real days: trades are far fewer in 09:00-09:15 (HOSE ATO) and 14:30-14:45 (ATC) than in continuous matching. SAMPLE counts."""
    p = tmp_path / "phases.db"
    c = init_db(p)
    with c:
        for t in list(_minutes("09:00", "11:30")) + list(_minutes("13:00", "15:00")):
            hm = t.strftime("%H:%M")
            if "09:00" <= hm < "09:15" or "14:30" <= hm < "14:45":
                q, tr = 100, 5                                   # quotes flow, almost no trades
            elif hm >= "14:45":
                q, tr = 8, 4
            else:
                q, tr = 100, 50
            stamp = t.strftime(f"{DAY}T%H:%M:30.000+07:00")
            c.executemany("INSERT INTO raw_message (received_at, kind, payload) VALUES (?, 'quote', '{}')", [(stamp,)] * q)
            c.executemany("INSERT INTO raw_message (received_at, kind, payload) VALUES (?, 'trade', '{}')", [(stamp,)] * tr)
    c.close()
    ro = gr.connect_ro(p)
    assert gr.minute_report(ro, date.fromisoformat(DAY)).flagged == []                   # nothing is missing in this sample day
    ro.close()


# ------------------------------------------------------------------------------------------ a day like 20/11: silent connection, then a gap
REF = "2026-11-19"


def build_silent_afternoon(path: Path) -> Path:
    """SAMPLE DATA. Day 2026-11-19 is complete (frames and 20 symbols of bars every trading minute). Day 2026-11-20: the morning is complete;
    the collector reconnects at 12:37 and then receives NOTHING from 13:00 to 14:17 although it looks connected until DISCONNECT at 13:35:32;
    CONNECT 14:18:01; frames and bars are normal again, but no bar exists for 13:00-14:29 (the afternoon LO flag was never received)."""
    conn = init_db(path)
    with conn:
        for day, full in ((REF, True), ("2026-11-20", False)):
            for t in list(_minutes("09:00", "11:30")) + list(_minutes("13:00", "15:00")):
                t = t.replace(year=int(day[:4]), month=int(day[5:7]), day=int(day[8:10]))
                hm = t.strftime("%H:%M")
                silent = (not full) and "13:00" <= hm < "14:18"
                q, tr = (0, 0) if silent else ((100, 50) if hm < "11:30" else (80, 40))
                if not silent and hm >= "14:45":
                    q, tr = 8, 4
                stamp = t.strftime("%Y-%m-%dT%H:%M:30.000+07:00")
                conn.executemany("INSERT INTO raw_message (received_at, kind, payload) VALUES (?, ?, '{}')", [(stamp, "quote")] * q + [(stamp, "trade")] * tr)
                has_bars = full or hm < "11:30" or hm >= "14:30"          # bars are back with the ATC flag at 14:30
                if has_bars:
                    conn.executemany("INSERT INTO metrics_1m (symbol, minute, spread_bps, obi3, volume) VALUES (?, ?, 10.0, 0.1, 5)",
                                     [(f"S{k:02d}", t.strftime("%Y-%m-%dT%H:%M:00+07:00")) for k in range(1, 21)])
        ev = [("08:54:34.000", "COLLECTOR_START"), ("08:54:35.000", "CONNECT"), ("11:44:30.000", "SESSION_SUMMARY"), ("12:36:57.000", "COLLECTOR_START"),
              ("12:37:03.000", "CONNECT"), ("13:00:29.000", "SILENCE_WARNING"), ("13:35:32.000", "DISCONNECT"), ("13:35:33.000", "CONNECT_FAILED"),
              ("14:18:01.000", "CONNECT"), ("15:18:45.000", "SESSION_SUMMARY")]
        conn.executemany("INSERT INTO collector_events (ts, event, detail) VALUES (?, ?, ?)",
                         [(f"2026-11-20T{t}+07:00", e, "URLError: getaddrinfo failed" if e == "CONNECT_FAILED" else None) for t, e in ev])
    conn.close()
    return path


@pytest.fixture(scope="module")
def silent(tmp_path_factory):
    c = gr.connect_ro(build_silent_afternoon(tmp_path_factory.mktemp("silent") / "s.db"))
    yield c
    c.close()


D20 = date(2026, 11, 20)


def test_silence_warning_is_listed_among_the_events(silent):
    ev = gr.list_events(silent, D20)
    assert [e.event for e in ev if e.event == "SILENCE_WARNING"] == ["SILENCE_WARNING"]
    assert next(e for e in ev if e.event == "SILENCE_WARNING").time == "13:00:29"


def test_minutes_without_any_frame_are_flagged_even_when_the_whole_segment_is_empty(silent):
    r = gr.minute_report(silent, D20)
    first, last = r.flagged[0], r.flagged[-1]
    assert (first.minute, first.quote, first.trade) == ("13:00", 0, 0) and last.minute == "14:17"
    assert len(r.flagged) == 78                                                              # 13:00 to 14:17, the afternoon was silent
    seg = {s.name: s for s in r.segments}
    assert seg["chiều"].median_quote == 0                                                    # the baseline is useless there ...
    assert "trung vị 0" in r.note                                                            # ... and the report says so


def test_the_silent_stretch_is_split_into_before_and_during_the_connection_gap(silent):
    r = gr.minute_report(silent, D20)
    runs = [(w.first, w.last, w.explained_by_gap) for w in r.windows]
    assert runs == [("13:00", "13:34", False), ("13:35", "14:18", True)]                     # 14:18 overlaps the gap by one second
    assert r.windows[0].silence_warnings == ("13:00:29",) and r.windows[1].silence_warnings == ()
    assert [m.minute for m in r.flagged if m.minute >= "14:18"] == []                        # 14:18 itself has frames


def test_frames_are_normal_again_after_the_reconnect(silent):
    r = gr.minute_report(silent, D20)
    flagged = {m.minute for m in r.flagged}
    assert not any(f"14:{m:02d}" in flagged for m in range(18, 60))


def test_bar_report_without_a_reference_says_it_cannot_estimate(silent):
    r = gr.bar_report(silent, D20)
    assert r.total_bars_missing == 0 and "không ước lượng được" in r.note and "--reference-date" in r.note


def test_bar_report_with_a_reference_day_counts_the_missing_bars_and_symbols(silent):
    r = gr.bar_report(silent, D20, reference_day=date.fromisoformat(REF))
    w1, w2, w3 = r.windows
    assert (w1.first, w1.last, w1.bars_missing_estimate, w1.symbols_affected) == ("13:00", "13:34", 35 * 20, 20)
    assert (w2.first, w2.last, w2.bars_missing_estimate, w2.symbols_affected) == ("13:35", "14:18", 44 * 20, 20)
    assert (w3.first, w3.last, w3.bars_missing_estimate) == ("14:19", "14:29", 11 * 20)     # frames are back but no bar exists (no LO flag)
    assert r.total_bars_missing == (35 + 44 + 11) * 20 and r.total_symbols_affected == 20
    assert "ngày tham chiếu" in r.note and "không điền" in r.note


def test_render_with_a_reference_names_silence_and_the_reference(silent):
    text = gr.render(silent, D20, reference_day=date.fromisoformat(REF))
    for needle in ("SILENCE_WARNING", "13:00:29", "13:00", "13:34", "14:18", "ngày tham chiếu 2026-11-19", "không có sự kiện", "trung vị 0"):
        assert needle in text, needle


def test_cli_accepts_a_reference_date(tmp_path):
    path = build_silent_afternoon(tmp_path / "cli2.db")
    r = subprocess.run([sys.executable, str(SCRIPT), "--db", str(path), "--date", "2026-11-20", "--reference-date", REF], capture_output=True,
                       text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
    assert "ngày tham chiếu 2026-11-19" in r.stdout
    bad = subprocess.run([sys.executable, str(SCRIPT), "--db", str(path), "--date", "2026-11-20", "--reference-date", "19/11"],
                         capture_output=True, text=True, timeout=60)
    assert bad.returncode == 2
