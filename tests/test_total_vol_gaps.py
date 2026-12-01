"""total_vol gaps: volume the exchange counted (its running total `total_vol`) between two consecutive ticks of a symbol that the collector did not receive as ticks.
SAMPLE DATA ONLY (invented symbols and numbers, built below); nothing here is market data. Read-only on the database."""
import hashlib
import sqlite3
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens.analytics import total_vol_gaps as tg

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "total_vol_gaps.py"
DAY = "2026-11-25"


def ts(day, hms):
    return f"{day}T{hms}.000+07:00"


def build(path: Path) -> Path:
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE trade_tick (symbol TEXT NOT NULL, ts TEXT NOT NULL, price INTEGER NOT NULL, qty INTEGER NOT NULL, side TEXT, total_vol INTEGER, received_at TEXT NOT NULL);
        CREATE TABLE symbol_board (symbol TEXT PRIMARY KEY, board TEXT NOT NULL);
        CREATE TABLE daily_summary (kind TEXT NOT NULL, code TEXT NOT NULL, trading_date TEXT NOT NULL, total_match INTEGER, total_match_value INTEGER, total_deal INTEGER,
            total_deal_value INTEGER, open INTEGER, high INTEGER, low INTEGER, close INTEGER, fetched_at TEXT NOT NULL, raw TEXT NOT NULL, PRIMARY KEY (kind, code, trading_date));
        CREATE TABLE collector_events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, event TEXT NOT NULL, detail TEXT);
    """)
    conn.executemany("INSERT INTO symbol_board VALUES (?, ?)", [("AAA", "HOSE"), ("BBB", "HNX"), ("CCC", "UPCOM"), ("DDD", "HOSE")])
    rows = [
        # AAA: a gap of 700 shares before the tick at 13:01:45 (total_vol 300 -> 1050 with qty 50)
        ("AAA", "09:15:01", 10000, 100, 100), ("AAA", "09:15:30", 10000, 200, 300), ("AAA", "13:01:45", 10100, 50, 1050), ("AAA", "13:02:10", 10100, 10, 1060),
        # BBB: no gap (ticks are added below, every 45 s of trading time: the market is never silent for a minute except 13:00:00-13:01:45)
        # CCC: first tick of the day already has total_vol 500 for qty 100: 400 shares were counted before the first tick (no previous tick)
        ("CCC", "13:01:46", 5000, 100, 500), ("CCC", "13:30:00", 5000, 100, 600),
        # DDD: a total_vol behind the previous one plus qty (never expected): counted as an anomaly, not as a gap; and a tick with no total_vol at all
        ("DDD", "10:00:00", 30000, 100, 100), ("DDD", "10:05:00", 30000, 100, 90), ("DDD", "10:06:00", 30000, 100, None), ("DDD", "10:07:00", 30000, 100, 190),
    ]
    from datetime import datetime, timedelta
    t = datetime(2026, 11, 25, 9, 0, 20)
    total = 0
    while t < datetime(2026, 11, 25, 15, 0, 0):
        if not (datetime(2026, 11, 25, 11, 30) <= t < datetime(2026, 11, 25, 13, 1, 50)):
            total += 100
            rows.append(("BBB", t.strftime("%H:%M:%S"), 20000, 100, total))
        t += timedelta(seconds=45)
    conn.executemany("INSERT INTO trade_tick VALUES (?, ?, ?, ?, 'B', ?, ?)", [(s, ts(DAY, t), p, q, tv, ts(DAY, t)) for s, t, p, q, tv in rows])
    bbb_total = total
    # the REST side for AAA: its last total_vol (1060); the websocket sum of qty is 360, so the difference ws - REST is -700 = minus the gap
    conn.execute("INSERT INTO daily_summary VALUES ('symbol', 'AAA', ?, 1060, 10700000, 0, 0, 1, 1, 1, 1, 'x', '{}')", (DAY,))
    conn.execute("INSERT INTO daily_summary VALUES ('symbol', 'BBB', ?, ?, 10000000, 0, 0, 1, 1, 1, 1, 'x', '{}')", (DAY, bbb_total))
    # a HOSE index row: the websocket quantity of HOSE symbols is AAA 360 + DDD 400 = 760; REST 1460 -> difference -700, the HOSE gaps are 700
    conn.execute("INSERT INTO daily_summary VALUES ('index', 'VNINDEX', ?, 1460, 1, 0, 0, 1, 1, 1, 1, 'x', '{}')", (DAY,))
    conn.commit()
    conn.close()
    return path


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return build(tmp_path_factory.mktemp("tg") / "sample.db")


@pytest.fixture
def conn(db):
    c = tg.connect_ro(db)
    yield c
    c.close()


def test_gaps_are_the_jumps_of_total_vol_not_explained_by_the_tick(conn):
    g = tg.find_gaps(conn, DAY)
    assert list(g.columns) == ["day", "symbol", "board", "from_ts", "to_ts", "gap_shares", "price", "est_value"]
    by = g.set_index("symbol")
    assert set(by.index) == {"AAA", "CCC"}                                                            # BBB and DDD have none
    a = by.loc["AAA"]
    assert a["gap_shares"] == 700 and a["from_ts"].endswith("09:15:30.000+07:00") and a["to_ts"].endswith("13:01:45.000+07:00") and a["board"] == "HOSE"
    assert a["est_value"] == 700 * 10100                                                              # an estimate: gap shares x price of the tick after the gap
    c = by.loc["CCC"]
    assert c["gap_shares"] == 400 and c["from_ts"] in ("", None) and c["board"] == "UPCOM"            # before the first tick of the day


def test_a_total_vol_behind_the_previous_one_is_an_anomaly_not_a_gap(conn):
    an = tg.anomalies(conn, DAY)
    assert len(an) == 1 and an.iloc[0]["symbol"] == "DDD" and an.iloc[0]["shortfall"] == 110       # 100 + 100 expected, 90 reported
    assert "DDD" not in set(tg.find_gaps(conn, DAY)["symbol"])
    assert tg.null_total_vol_ticks(conn, DAY) == 1                                                    # ticks without total_vol are skipped, not guessed


def test_summary_by_board_has_a_row_for_every_board(conn):
    s = tg.summarize_by_board(tg.find_gaps(conn, DAY))
    assert list(s.columns) == ["day", "board", "n_gaps", "n_symbols", "gap_shares", "est_value"]
    rows = {r.board: r for r in s.itertuples()}
    assert set(rows) == {"HOSE", "HNX", "UPCOM"}
    assert (rows["HOSE"].n_gaps, rows["HOSE"].gap_shares, rows["HOSE"].n_symbols) == (1, 700, 1)
    assert (rows["UPCOM"].n_gaps, rows["UPCOM"].gap_shares) == (1, 400)
    assert (rows["HNX"].n_gaps, rows["HNX"].gap_shares) == (0, 0)


def test_market_silences_inside_trading_time(conn):
    s = tg.market_silences(conn, DAY, min_seconds=60)
    assert len(s) == 1
    r = s.iloc[0]
    assert r["start"].endswith("13:00:00") and r["end"].endswith("13:01:45") and round(r["seconds"]) == 105                  # clipped to the trading window, lunch break not counted
    assert tg.market_silences(conn, DAY, min_seconds=200).empty


def test_gap_closing_times_group_the_gaps_by_the_first_tick_after_them(conn):
    g = tg.find_gaps(conn, DAY)
    cl = tg.closing_window(g, "13:00", "13:15")
    assert cl["n_gaps"] == 2 and cl["gap_shares"] == 1100 and cl["first_to"] == "13:01:45" and cl["last_to"] == "13:01:46"


def test_reconcile_difference_is_explained_by_the_gap(conn):
    r = tg.reconcile_vs_gaps(conn, DAY)
    assert list(r.columns) == ["symbol", "board", "ws_qty", "rest_total_match", "diff", "gap_shares", "residual", "explained", "last_total_vol"]
    a = r.set_index("symbol").loc["AAA"]
    assert (a["ws_qty"], a["rest_total_match"], a["diff"], a["gap_shares"], a["residual"]) == (360, 1060, -700, 700, 0)
    assert bool(a["explained"]) is True and a["last_total_vol"] == 1060
    b = r.set_index("symbol").loc["BBB"]
    assert b["diff"] == 0 and b["gap_shares"] == 0 and bool(b["explained"]) is True
    assert "CCC" not in set(r["symbol"])                                                              # only symbols that were reconciled with the REST totals


def test_a_difference_the_gaps_do_not_explain_is_flagged(conn, tmp_path):
    other = tmp_path / "other.db"
    import shutil
    shutil.copyfile(conn.execute("PRAGMA database_list").fetchone()[2], other)
    w = sqlite3.connect(other)
    w.execute("UPDATE daily_summary SET total_match = 1100 WHERE code = 'AAA'")
    w.commit()
    w.close()
    c = tg.connect_ro(other)
    try:
        a = tg.reconcile_vs_gaps(c, DAY).set_index("symbol").loc["AAA"]
        assert a["diff"] == -740 and a["gap_shares"] == 700 and a["residual"] == -40 and bool(a["explained"]) is False
    finally:
        c.close()


def test_index_difference_and_the_gaps_of_the_board(conn):
    r = tg.index_vs_gaps(conn, DAY)
    assert list(r.columns) == ["board", "index", "ws_qty", "rest_total_match", "diff", "gap_shares", "residual"]
    assert len(r) == 1                                                                                # only the board that has an index row
    h = r.iloc[0]
    assert (h["board"], h["index"], h["ws_qty"], h["rest_total_match"], h["diff"], h["gap_shares"], h["residual"]) == ("HOSE", "VNINDEX", 760, 1460, -700, 700, 0)


def test_estimated_value_of_the_gaps_of_some_symbols(conn):
    g = tg.find_gaps(conn, DAY)
    assert tg.estimated_value(g, ["AAA"]) == 700 * 10100 and tg.estimated_value(g, ["AAA", "CCC"]) == 700 * 10100 + 400 * 5000 and tg.estimated_value(g, ["BBB"]) == 0
    assert tg.estimated_value(g.iloc[0:0], ["AAA"]) == 0


def test_the_database_is_opened_read_only(db):
    c = tg.connect_ro(db)
    with pytest.raises(sqlite3.OperationalError):
        c.execute("INSERT INTO symbol_board VALUES ('ZZZ', 'HOSE')")
    c.close()


def test_comparison_with_the_earlier_estimate_of_20_11():
    rec = pd.DataFrame({"symbol": ["A", "B"], "ws_qty": [700, 300], "rest_total_match": [1000, 400], "diff": [-300, -100], "gap_shares": [300, 90]})
    cmp = tg.compare_with_estimate(rec)
    assert cmp["gap_shares"] == 390 and cmp["diff"] == -400 and cmp["rest_total"] == 1400
    assert cmp["gap_share_of_rest"] == pytest.approx(390 / 1400) and cmp["diff_share_of_rest"] == pytest.approx(-400 / 1400)
    assert tg.OLD_ESTIMATE_20_11["missing_shares"] == 32_315_400 and tg.OLD_ESTIMATE_20_11["total_shares"] == 121_087_900
    assert tg.OLD_ESTIMATE_20_11["missing_value"] == 821_859_895_000 and tg.OLD_ESTIMATE_20_11["total_value"] == 2_946_945_305_000


# ------------------------------------------------------------------------------------------ the command line
def test_cli_reports_and_does_not_touch_the_database(db, tmp_path):
    before = hashlib.sha256(Path(db).read_bytes()).hexdigest()
    out = tmp_path / "out"
    r = subprocess.run([sys.executable, str(SCRIPT), "--db", str(db), "--dates", DAY, "--out", str(out)], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
    assert hashlib.sha256(Path(db).read_bytes()).hexdigest() == before
    assert "total_vol" in r.stdout and "HOSE" in r.stdout and "700" in r.stdout
    assert (out / "total_vol_gaps_by_board.csv").is_file() and (out / "total_vol_gaps_reconcile.csv").is_file()
    csv = pd.read_csv(out / "total_vol_gaps_by_board.csv", encoding="utf-8-sig")
    assert set(csv.columns) >= {"day", "board", "n_gaps", "gap_shares"} and int(csv.loc[csv["board"] == "HOSE", "gap_shares"].iloc[0]) == 700


def test_cli_without_out_writes_nothing(db, tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), "--db", str(db), "--dates", DAY], capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=tmp_path)
    assert r.returncode == 0 and list(tmp_path.iterdir()) == []


def test_documentation_says_what_total_vol_is():
    d = (ROOT / "docs" / "design.md").read_text(encoding="utf-8")
    assert "total_vol" in d and "lũy kế do sàn gửi" in d and "docs/ssi/05" in d and "Tổng khối lượng khớp trong ngày" in d
    assert "không nói rõ" in d and "2.568 cặp mã-ngày" in d          # what the documentation leaves open, and what the data show


# ------------------------------------------------------------------------------------------ the validation report reads the two CSV files when they exist
def test_validation_report_loads_the_total_vol_tables_with_vietnamese_headers(db, tmp_path):
    from liquidity_lens.analytics import validation_report as vr
    out = tmp_path / "val"
    r = subprocess.run([sys.executable, str(SCRIPT), "--db", str(db), "--dates", DAY, "--out", str(out)], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
    frames, _ = vr.load_report(out)
    b, c = frames["volgaps_board"], frames["volgaps_reconcile"]
    assert list(b.columns) == ["Ngày", "Sàn", "Số lần hụt", "Số mã", "Cổ phiếu hụt", "Giá trị ước tính (đồng)"]
    assert list(c.columns) == ["Mã", "Sàn", "KL websocket", "totalMatch (REST)", "Chênh", "Khoảng hụt total_vol", "Phần dư", "Giải thích hết", "total_vol cuối ngày", "Ngày"]
    assert set(c["Giải thích hết"]) <= {"có", "không"}
    assert vr.load_report(tmp_path / "none") == ({}, {})


def test_the_validation_page_shows_the_total_vol_section_when_the_files_exist():
    src = (ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py").read_text(encoding="utf-8")
    assert 'show("volgaps_board")' in src and 'show("volgaps_reconcile")' in src and "total_vol" in src
