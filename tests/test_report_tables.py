"""Report tables (scripts/export_report_tables.py). Database: tests/fixtures/report_db.py, SAMPLE DATA with invented symbols.

Hand-worked figures of the sample (18/11):
  trades  HOSE: H1 = 500 continuous + 800 opening match + 1,000 ATC; H2 = 150 + 100 + 500  -> day 3,050 shares, 38,000,000 VND
          HOSE ATO: 3 ticks, 900 shares, 10,000,000 VND; HOSE ATC: 2 ticks, 1,500 shares, 20,000,000 VND
          HNX: X1 = 400 continuous + 600 ATC (2 ticks)  -> day 1,000 shares, 5,000,000 VND; UPCOM: U1 = 400 shares, 800,000 VND
  bars    H1 101, H2 40, X1 3, U1 2 = 146 on 18/11; 6 on 19/11
  alerts  obi3 (H1, |z| 0..100, p95 = 95, p99 = 99): 4 WATCH + 2 ALERT in one episode; spread (H2, p95 = 0.875, p99 = 8.61): 1 WATCH + 1 ALERT in 2 episodes
"""
import csv
import hashlib
import io
import json
import sqlite3
import statistics
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from liquidity_lens import config
from liquidity_lens.analytics import calibration as cal
from liquidity_lens.analytics import reconcile as rc
from liquidity_lens.analytics import report_tables as rt
from liquidity_lens.app import queries as q
from tests.fixtures import report_db as R

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "export_report_tables.py"


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    return R.build_report_db(tmp_path_factory.mktemp("rt") / "report.db")


@pytest.fixture
def conn(db):
    c = rt.connect_ro(db)
    yield c
    c.close()


def rows(table):
    return table.as_dicts()


def one(table, **where):
    hit = [r for r in rows(table) if all(r[k] == v for k, v in where.items())]
    assert len(hit) == 1, f"{where}: {len(hit)} rows"
    return hit[0]


# ------------------------------------------------------------------------------------------ days and plumbing
def test_default_days_exclude_the_rehearsal_day(conn):
    assert rt.available_days(conn) == [R.D17, R.D18, R.D19]
    assert rt.select_days(conn, None, exclude=[R.D17]) == [R.D18, R.D19]
    assert rt.select_days(conn, [R.D17], exclude=[R.D17]) == [R.D17]            # an explicit choice is honoured
    assert config.REHEARSAL_DATES == (R.D17,)


def test_connection_is_read_only(conn):
    import sqlite3
    with pytest.raises(sqlite3.OperationalError):
        conn.execute("DELETE FROM alerts")


def test_every_table_documents_source_unit_and_columns(conn):
    tables = rt.build_tables(conn, [R.D18, R.D19])
    assert [t.key for t in tables] == [
        "01_tong_quan_thu_thap", "02_co_phien", "03_chat_luong_du_lieu", "04_khop_dinh_ky", "05_canh_bao",
        "06_do_nhay_san_sigma", "07_be_rong_cua_so", "08_doi_chieu_securities_summary", "09_top10", "10_do_nhay_z_volume", "11_slippage_theo_san", "12_slippage_theo_ma"]
    for t in tables:
        assert t.title and t.source and t.unit, t.key
        assert len(t.keys) == len(t.columns) and all(len(r) == len(t.keys) for r in t.rows), t.key
        assert R.D18 in t.source or not t.available                                  # the days are stated in the source line


# ------------------------------------------------------------------------------------------ 1. collection overview
def test_collection_overview(conn):
    t = rt.collection_overview(conn, [R.D18, R.D19])
    d18 = one(t, day=R.D18)
    assert (d18["frames_quote"], d18["frames_trade"], d18["frames_market_flag"]) == (10, 6, 4)
    assert d18["snapshots"] == 8 and d18["bars"] == 146
    assert (d18["symbols_hose"], d18["symbols_hnx"], d18["symbols_upcom"], d18["symbols_unmapped"]) == (2, 1, 1, 0)
    assert d18["dropped"] == 2                                                      # 10 quote frames - 8 snapshots
    # the 08:40-08:50 gap is before 09:00 and the 11:41-12:27 stop is in the lunch break: only the 10:20 gap is in trading time
    assert d18["gaps_trading_hours"] == 1 and d18["gap_seconds_trading_hours"] == 70
    d19 = one(t, day=R.D19)
    assert (d19["frames_quote"], d19["snapshots"], d19["bars"], d19["dropped"]) == (5, 3, 6, 2)


def test_collection_overview_leaves_what_it_cannot_compute_blank_with_a_note(conn):
    t = rt.collection_overview(conn, [R.D19])
    d19 = one(t, day=R.D19)
    assert d19["gaps_trading_hours"] is None and d19["gap_seconds_trading_hours"] is None   # no collector events that day: blank, not 0
    assert any("19" in n and "collector_events" in n for n in t.notes)
    t17 = rt.collection_overview(conn, [R.D17])
    assert one(t17, day=R.D17)["bars"] == 0 and one(t17, day=R.D17)["dropped"] is None or one(t17, day=R.D17)["dropped"] == 2


# ------------------------------------------------------------------------------------------ 2. session flags
def test_session_flags_first_time_of_each_change_per_board(conn):
    t = rt.session_flags(conn, [R.D18, R.D19])
    hose = [(r["seq"], r["flag"], r["first_time"]) for r in rows(t) if r["day"] == R.D18 and r["board"] == "HOSE"]
    assert hose == [(1, "ATO", "09:00:02"), (2, "LO", "09:15:00"), (3, "BREAK", "11:30:00"), (4, "LO", "13:00:00"),
                    (5, "ATC", "14:30:00"), (6, "C", "14:45:03")]                   # the duplicate BREAK row is one change
    hnx = [(r["flag"], r["first_time"]) for r in rows(t) if r["day"] == R.D18 and r["board"] == "HNX"]
    assert hnx == [("LO", "09:00:00"), ("BREAK", "11:30:00"), ("LO", "13:00:00"), ("ATC", "14:30:00"), ("C", "14:45:00")]
    upcom = [(r["flag"], r["first_time"]) for r in rows(t) if r["day"] == R.D18 and r["board"] == "UPCOM"]
    assert upcom[0] == ("LO", "09:00:05") and upcom[-1] == ("C", "15:00:06") and len(upcom) == 4
    assert {r["board"] for r in rows(t)} == {"HOSE", "HNX", "UPCOM"}                # DER is ignored
    assert [r["flag"] for r in rows(t) if r["day"] == R.D19] == ["LO"]


# ------------------------------------------------------------------------------------------ 3. data quality
def test_data_quality(conn):
    t = rt.data_quality(conn, [R.D18, R.D19])
    d18 = one(t, day=R.D18)
    assert (d18["empty_bid"], d18["empty_ask"], d18["crossed"]) == (2, 2, 1)
    assert (d18["bid_order"], d18["ask_order"], d18["out_of_band"], d18["off_tick"], d18["bad_qty"]) == (0, 0, 0, 0, 0)
    assert d18["no_market_ref_ratio"] == pytest.approx(1.0)                          # market_ref is empty: every snapshot lacks it
    assert d18["dropped"] == 2
    assert (d18["no_snapshot_hose"], d18["no_snapshot_hnx"], d18["no_snapshot_upcom"]) == (0, 0, 1)   # U2 never has a snapshot
    d19 = one(t, day=R.D19)
    assert (d19["no_snapshot_hose"], d19["no_snapshot_hnx"], d19["no_snapshot_upcom"]) == (1, 1, 1)
    assert d19["empty_bid"] == 0 and d19["crossed"] == 0


def test_data_quality_ratio_is_blank_when_there_is_no_snapshot(conn):
    t = rt.data_quality(conn, [R.D17])
    r = one(t, day=R.D17)
    assert r["no_market_ref_ratio"] is None and r["empty_bid"] is None            # nothing to count, so blank, not 0
    assert t.notes


# ------------------------------------------------------------------------------------------ 4. ATO / ATC
def test_auctions_by_board(conn):
    t = rt.auctions(conn, [R.D18])
    ato = one(t, day=R.D18, board="HOSE", phase="ATO")
    assert (ato["ticks"], ato["qty"], ato["value_vnd"]) == (3, 900, 10_000_000)
    assert ato["share_qty"] == pytest.approx(900 / 3050) and ato["share_value"] == pytest.approx(10_000_000 / 38_000_000)
    assert "không" in ato["in_bar_volume"] and "mở cửa" in ato["in_bar_volume"]       # excluded from the minute bar volume
    atc = one(t, day=R.D18, board="HOSE", phase="ATC")
    assert (atc["ticks"], atc["qty"], atc["value_vnd"]) == (2, 1_500, 20_000_000)
    assert atc["share_qty"] == pytest.approx(1500 / 3050)
    hnx = one(t, day=R.D18, board="HNX", phase="ATC")
    assert (hnx["ticks"], hnx["qty"], hnx["value_vnd"]) == (2, 600, 3_000_000)
    assert hnx["share_qty"] == pytest.approx(0.6) and hnx["share_value"] == pytest.approx(0.6)
    assert not any(r["board"] == "UPCOM" for r in rows(t))                           # UPCOM has no auction: no row, a note instead
    assert not any(r["board"] == "HNX" and r["phase"] == "ATO" for r in rows(t))
    assert any("UPCOM" in n for n in t.notes) and any("HNX" in n and "ATO" in n for n in t.notes)


def test_auctions_on_a_day_without_auction_ticks_are_zero_not_blank(conn):
    t = rt.auctions(conn, [R.D19])
    r = one(t, day=R.D19, board="HOSE", phase="ATO")
    assert r["ticks"] == 0 and r["qty"] == 0 and r["share_qty"] == pytest.approx(0.0)


# ------------------------------------------------------------------------------------------ 5. alerts
def test_alerts_by_day_and_metric(conn):
    t = rt.alerts_by_metric(conn, [R.D18, R.D19])
    obi = one(t, day=R.D18, metric="obi3")
    assert (obi["n_watch"], obi["n_alert"], obi["n_episodes"], obi["n_z"]) == (4, 2, 1, 101)
    assert obi["watch_threshold"] == pytest.approx(95.0) and obi["alert_threshold"] == pytest.approx(99.0)
    assert obi["calibration_dates"] == R.D18 and obi["sample"] == "trong mẫu" and obi["provisional"] == "tạm thời"
    assert obi["table_matches"] == "có"
    spread = one(t, day=R.D18, metric="spread_bps")
    assert (spread["n_watch"], spread["n_alert"], spread["n_episodes"], spread["n_z"]) == (1, 1, 2, 40)
    assert spread["watch_threshold"] == pytest.approx(0.875) and spread["alert_threshold"] == pytest.approx(8.61)
    vol = one(t, day=R.D18, metric="volume")
    assert vol["watch_threshold"] is None and vol["n_z"] == 0 and vol["n_watch"] == 0       # no z-scores: threshold blank
    total = one(t, day=R.D18, metric="tất cả")
    assert (total["n_watch"], total["n_alert"], total["n_episodes"]) == (5, 3, 3)
    assert total["n_bars_flagged"] == 8 and total["n_bars_total"] == 146 and total["share_bars_flagged"] == pytest.approx(8 / 146)


def test_alerts_out_of_sample_day_is_labelled(conn):
    t = rt.alerts_by_metric(conn, [R.D19])
    obi = one(t, day=R.D19, metric="obi3")
    assert obi["sample"] == "ngoài mẫu"                                              # calibrated on 18/11, evaluated on 19/11
    assert obi["watch_threshold"] == pytest.approx(95.0)                              # the thresholds in use, from the calibration days
    assert (obi["n_watch"], obi["n_alert"], obi["n_episodes"]) == (1, 1, 1)
    total = one(t, day=R.D19, metric="tất cả")
    assert total["n_bars_flagged"] == 2 and total["n_bars_total"] == 6
    assert any("ngoài mẫu" in n for n in t.notes) and any("tạm thời" in n for n in t.notes)


def test_alerts_table_that_does_not_match_the_current_thresholds_is_flagged(tmp_path):
    path = R.build_report_db(tmp_path / "stale.db")
    import sqlite3
    w = sqlite3.connect(path)
    w.execute("DELETE FROM alerts WHERE metric = 'obi3' AND severity = 'WATCH'")        # as if materialize was not re-run
    w.commit()
    w.close()
    c = rt.connect_ro(path)
    t = rt.alerts_by_metric(c, [R.D18])
    assert one(t, day=R.D18, metric="obi3")["table_matches"] == "không"
    assert one(t, day=R.D18, metric="spread_bps")["table_matches"] == "có"
    assert any("materialize" in n for n in t.notes)
    c.close()


# ------------------------------------------------------------------------------------------ 6. sigma-floor sensitivity
def test_spread_floor_sensitivity_matches_the_materialize_report(conn):
    t = rt.spread_floor_sensitivity(conn, [R.D18, R.D19])
    direct = cal.spread_sensitivity(conn, list(config.CALIBRATION_DATES), [R.D18], (0.0, 0.05, 0.10), 30, 15)
    got = [r for r in rows(t) if r["day"] == R.D18]
    assert [r["floor"] for r in got] == [0.0, 0.05, 0.10]
    for g, d in zip(got, direct):
        assert g["watch"] == pytest.approx(d.watch) and g["alert"] == pytest.approx(d.alert) and g["n_z"] == d.n_obs
        assert (g["n_alerts"], g["n_alert_level"], g["n_episodes"], g["n_bars_flagged"]) == (d.n_alerts, d.n_alert_level, d.n_episodes, d.n_bars_flagged)
    assert [r["applied"] for r in got] == ["", "", "*"] and all(r["sample"] == "trong mẫu" for r in got)
    assert one(t, day=R.D19, floor=0.10)["sample"] == "ngoài mẫu"
    assert any("Độ nhạy sàn σ của spread_bps" in b for b in t.text_blocks)      # the same text block the materialize report prints
    assert "10% *" in "\n".join(t.text_blocks)


def test_spread_floor_sensitivity_blank_when_there_are_no_z_scores(conn):
    t = rt.spread_floor_sensitivity(conn, [R.D19])
    r = one(t, day=R.D19, floor=0.0)
    assert r["n_z"] == 0 or r["n_alerts"] == 0
    assert any("19" in n for n in t.notes)


# ------------------------------------------------------------------------------------------ 7. window width
def _expected_spans():
    spans = []
    for j in range(15, 101):                       # H1: consecutive minutes, the 30 bars before bar j span min(j, 30) minutes
        spans.append(min(j, 30))
    for j in range(15, 40):                        # H2: bars two minutes apart
        spans.append(2 * (j - max(0, j - 30)))
    return sorted(spans)


def test_window_width_in_real_minutes(conn):
    spans = _expected_spans()
    t = rt.window_width(conn, [R.D18], window=30, min_periods=15)
    r = one(t, day=R.D18)
    assert r["n_windows"] == len(spans) == 111
    assert r["median_min"] == pytest.approx(statistics.median(spans))
    assert r["p90_min"] == pytest.approx(cal.calibrate_threshold(spans, 0.90))
    assert r["p99_min"] == pytest.approx(cal.calibrate_threshold(spans, 0.99))
    assert r["p99_min"] >= r["p90_min"] >= r["median_min"]


def test_window_width_blank_without_enough_bars(conn):
    t = rt.window_width(conn, [R.D19], window=30, min_periods=15)
    r = one(t, day=R.D19)
    assert r["n_windows"] == 0 and r["median_min"] is None and t.notes


# ------------------------------------------------------------------------------------------ 8. securities summary
def test_securities_summary_table_is_skipped_when_daily_summary_does_not_exist(conn):
    t = rt.securities_summary_reconcile(conn, [R.D18])
    assert not t.available and t.rows == [] and "chưa có" in t.missing_reason


def test_securities_summary_table_from_daily_summary(tmp_path):
    from tests.fixtures import summary_samples as S
    from datetime import datetime
    path = R.build_report_db(tmp_path / "ds.db")
    import sqlite3
    w = sqlite3.connect(path)
    w.row_factory = sqlite3.Row
    rec = S.record("H1", "2026/11/18", 2_300, 23_000_000)
    rc.save_summary(w, "symbol", "H1", [rc.parse_summary_record(rec)], datetime(2026, 11, 18, 22, 0, tzinfo=config.TZ))
    w.close()
    c = rt.connect_ro(path)
    t = rt.securities_summary_reconcile(c, [R.D18])
    assert t.available
    r = one(t, day=R.D18, code="H1")
    assert r["ws_qty"] == 2_300 and r["rest_qty"] == 2_300 and r["diff"] == 0 and r["board"] == "HOSE"
    assert r["value_rel_diff"] == pytest.approx(0.0)
    c.close()


# ------------------------------------------------------------------------------------------ 9. top 10
def test_top10_by_traded_value_and_by_median_spread(conn):
    t = rt.top10(conn, [R.D18], min_bars=1)
    by_value = [(r["board"], r["rank"], r["symbol"], r["traded_value"]) for r in rows(t) if r["ranking"] == "giá trị khớp"]
    assert ("HOSE", 1, "H1", 23_000_000) in by_value and ("HOSE", 2, "H2", 15_000_000) in by_value
    assert ("HNX", 1, "X1", 5_000_000) in by_value and ("UPCOM", 1, "U1", 800_000) in by_value
    spread = {(r["board"], r["rank"]): r for r in rows(t) if r["ranking"] == "spread trung vị (thấp = thanh khoản tốt)"}
    assert spread[("HOSE", 1)]["symbol"] == "H1" and spread[("HOSE", 1)]["spread_bps_median"] == pytest.approx(11.0)
    assert spread[("HOSE", 2)]["symbol"] == "H2" and spread[("HOSE", 2)]["spread_bps_median"] == pytest.approx(20.0)


def test_top10_minimum_bars_and_limit(conn):
    t = rt.top10(conn, [R.D18], min_bars=30)
    spread_syms = {(r["board"], r["symbol"]) for r in rows(t) if r["ranking"].startswith("spread")}
    assert spread_syms == {("HOSE", "H1"), ("HOSE", "H2")}                              # X1 has 3 bars, U1 has 2: below the minimum
    assert rt.TOP_MIN_BARS >= 1 and any(str(rt.TOP_MIN_BARS) in n for n in t.notes)
    assert max(r["rank"] for r in rows(t)) <= 10


# ------------------------------------------------------------------------------------------ files
def test_write_csv_is_utf8_with_bom_and_blank_cells(conn, tmp_path):
    t = rt.collection_overview(conn, [R.D19])
    path = rt.write_csv(t, tmp_path)
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and path.name == "01_tong_quan_thu_thap.csv"
    reader = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert reader[0] == t.columns and "Ngày" in reader[0][0]
    gap_col = t.keys.index("gaps_trading_hours")
    assert reader[1][gap_col] == ""                                                    # blank, never 0


def test_markdown_has_vietnamese_titles_sources_units_notes_and_disclaimer(conn):
    tables = rt.build_tables(conn, [R.D18, R.D19])
    md = rt.render_markdown(tables, db_name="report.db", days=[R.D18, R.D19], excluded=[R.D17], generated="2026-11-18 22:00")
    assert md.startswith("# ")
    for needle in ("Tổng quan thu thập theo ngày", "Cờ phiên", "Chất lượng dữ liệu", "Khớp định kỳ", "Cảnh báo", "Độ nhạy sàn σ",
                   "Bề rộng cửa sổ", "Đối chiếu", "Top 10", "Nguồn:", "Đơn vị:", "report.db", R.D17, "phiên dượt",
                   "không phải khuyến nghị", "không dự báo giá"):
        assert needle in md, needle
    assert "chưa có" in md                                                                 # the securities-summary section says so
    assert md.count("| ---") >= 8                                                          # markdown tables
    assert "tạm thời" in md and "trong mẫu" in md and "ngoài mẫu" in md


# ------------------------------------------------------------------------------------------ CLI
# The sample database was written (tests/fixtures/report_db.py) with thresholds calibrated on 18/11 only, and the hand-worked figures above rely on that. The real
# calibration (config.CALIBRATION_DATES) has been 18, 19, 23 and 25/11 since 25/11/2026, so these tests pin the sample's own calibration.
SAMPLE_CALIBRATION = ("2026-11-18",)


@pytest.fixture(autouse=True)
def _sample_calibration(monkeypatch):
    monkeypatch.setattr(config, "CALIBRATION_DATES", SAMPLE_CALIBRATION)
    monkeypatch.setattr(config, "ALERT_MIN_CONSECUTIVE_MINUTES", 1)          # the sample's alerts were written without alert rules (every threshold crossing)
    monkeypatch.setattr(config, "ALERT_MIN_CUM_TRADE_VALUE_VND", 0)


_CLI = ("import runpy, sys; from liquidity_lens import config; config.CALIBRATION_DATES = ('2026-11-18',); config.ALERT_MIN_CONSECUTIVE_MINUTES = 1; config.ALERT_MIN_CUM_TRADE_VALUE_VND = 0; "
        "script = sys.argv[1]; sys.argv = [script] + sys.argv[2:]; runpy.run_path(script, run_name='__main__')")


def _run(*args):
    return subprocess.run([sys.executable, "-c", _CLI, str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8", timeout=120)


def test_cli_writes_all_files_and_does_not_touch_the_database(db, tmp_path):
    before = hashlib.sha256(Path(db).read_bytes()).hexdigest()
    out = tmp_path / "tables"
    r = _run("--db", str(db), "--out", str(out))
    assert r.returncode == 0, r.stderr
    files = sorted(p.name for p in out.iterdir())
    assert "report_tables.md" in files
    csvs = [f for f in files if f.endswith(".csv")]
    assert len(csvs) == 11 and "08_doi_chieu_securities_summary.csv" not in csvs         # no daily_summary: that table is skipped
    for c in csvs:
        assert (out / c).read_bytes().startswith(b"\xef\xbb\xbf")
    md = (out / "report_tables.md").read_text(encoding="utf-8")
    assert R.D18 in md and R.D19 in md and "2026-11-17" in md                             # the rehearsal day is named as excluded
    assert not any(row[0] == R.D17 for row in csv.reader((out / "01_tong_quan_thu_thap.csv").read_text(encoding="utf-8-sig").splitlines()))
    for line in r.stdout.splitlines():
        assert "Traceback" not in line
    assert "report_tables.md" in r.stdout and "01_tong_quan_thu_thap.csv" in r.stdout
    assert hashlib.sha256(Path(db).read_bytes()).hexdigest() == before                   # read-only: byte-identical


def test_cli_dates_option_and_missing_database(db, tmp_path):
    out = tmp_path / "one"
    r = _run("--db", str(db), "--dates", R.D19, "--out", str(out))
    assert r.returncode == 0, r.stderr
    rowsd = list(csv.DictReader((out / "01_tong_quan_thu_thap.csv").read_text(encoding="utf-8-sig").splitlines()))
    assert len(rowsd) == 1 and list(rowsd[0].values())[0] == R.D19
    bad = _run("--db", str(tmp_path / "nope.db"), "--out", str(tmp_path / "x"))
    assert bad.returncode == 2 and not (tmp_path / "nope.db").exists() and not (tmp_path / "x").exists()
    assert _run("--db", str(db), "--dates", "18/11/2026", "--out", str(tmp_path / "y")).returncode == 2


def test_cli_with_daily_summary_adds_the_eighth_table(tmp_path):
    from datetime import datetime
    from tests.fixtures import summary_samples as S
    import sqlite3
    path = R.build_report_db(tmp_path / "ds.db")
    w = sqlite3.connect(path)
    rc.save_summary(w, "symbol", "H1", [rc.parse_summary_record(S.record("H1", "2026/11/18", 2_300, 23_000_000))],
                    datetime(2026, 11, 18, 22, 0, tzinfo=config.TZ))
    w.close()
    r = _run("--db", str(path), "--out", str(tmp_path / "o"))
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "o" / "08_doi_chieu_securities_summary.csv").exists()


def test_gap_overlapping_two_sessions_counts_only_trading_seconds(tmp_path):
    """A disconnect from 11:20 to 13:10 overlaps 10 minutes of the morning and 10 minutes of the afternoon session."""
    import sqlite3
    path = R.build_report_db(tmp_path / "g.db")
    w = sqlite3.connect(path)
    w.execute("DELETE FROM collector_events")
    w.executemany("INSERT INTO collector_events (ts, event, detail) VALUES (?, ?, NULL)",
                  [(R.ts(R.D18, t), e) for t, e in (("09:00:00.000", "COLLECTOR_START"), ("09:00:01.000", "CONNECT"),
                                                    ("11:20:00.000", "DISCONNECT"), ("13:10:00.000", "CONNECT"),
                                                    ("15:00:30.000", "SESSION_SUMMARY"))])
    w.commit()
    w.close()
    c = rt.connect_ro(path)
    r = one(rt.collection_overview(c, [R.D18]), day=R.D18)
    assert r["gaps_trading_hours"] == 1 and r["gap_seconds_trading_hours"] == 20 * 60       # 11:20-11:30 and 13:00-13:10
    c.close()


def test_floor_is_shown_as_a_percentage_in_markdown(conn):
    md = rt.render_markdown([rt.spread_floor_sensitivity(conn, [R.D18])], "r.db", [R.D18], [], "x")
    assert "| 10,00% |" in md or "10,00%" in md


def test_securities_summary_index_note_is_in_vietnamese(tmp_path):
    from datetime import datetime
    import sqlite3
    from tests.fixtures import summary_samples as S
    path = R.build_report_db(tmp_path / "idx.db")
    w = sqlite3.connect(path)
    rc.save_summary(w, "index", "VNINDEX", [rc.parse_summary_record(S.record("VNINDEX", "2026/11/18", 3_050, 38_000_000))],
                    datetime(2026, 11, 18, 22, 0, tzinfo=config.TZ))
    w.close()
    c = rt.connect_ro(path)
    r = one(rt.securities_summary_reconcile(c, [R.D18]), day=R.D18, code="VNINDEX")
    assert r["ws_qty"] == 3_050 and r["diff"] == 0
    assert "chứng quyền" in r["note"] and "index total" not in r["note"] and r["note"].startswith("Tổng của chỉ số có thể")
    c.close()


# ------------------------------------------------------------------------------------------ loud warning on a stale alerts table
def test_cli_stops_loudly_when_alerts_do_not_match_the_thresholds(tmp_path):
    path = R.build_report_db(tmp_path / "stale.db")
    w = sqlite3.connect(path)
    w.execute("DELETE FROM alerts WHERE metric = 'obi3' AND severity = 'WATCH'")          # an interrupted or outdated materialize
    w.commit()
    w.close()
    out = tmp_path / "o"
    r = _run("--db", str(path), "--dates", R.D18, "--out", str(out))
    assert r.returncode == 3, r.stdout + r.stderr
    assert "KHÔNG KHỚP" in r.stderr and R.D18 in r.stderr and "materialize" in r.stderr
    md = (out / "report_tables.md").read_text(encoding="utf-8")
    assert "CẢNH BÁO" in md.split("## 1.")[0] and "materialize" in md.split("## 1.")[0]     # the banner is at the top of the file
    assert (out / "05_canh_bao.csv").exists()                                              # the files are still written, for inspection


def test_cli_is_quiet_and_succeeds_when_alerts_match(db, tmp_path):
    r = _run("--db", str(db), "--out", str(tmp_path / "ok"))
    assert r.returncode == 0 and "KHÔNG KHỚP" not in r.stderr
    assert "CẢNH BÁO" not in (tmp_path / "ok" / "report_tables.md").read_text(encoding="utf-8").split("## 1.")[0]


# ------------------------------------------------------------------------------------------ table 10 and the interrupted-session footnote
def test_volume_z_sensitivity_table(conn):
    t = rt.volume_z_sensitivity(conn, [R.D18, R.D19])
    assert t.key == "10_do_nhay_z_volume" and t.available
    got = [(r["n"], r["day"]) for r in t.as_dicts()]
    assert got == [(n, d) for n in (0, 3, 5, 8) for d in (R.D18, R.D19)]
    applied = [r["n"] for r in t.as_dicts() if r["applied"] == "*"]
    assert set(applied) == {config.VOLUME_MIN_NONZERO_BARS}
    direct = cal.volume_sensitivity(conn, list(config.CALIBRATION_DATES), [R.D18, R.D19], (0, 3, 5, 8))
    for row, d in zip(t.as_dicts(), direct):
        assert (row["bars_with_z"] or 0) == d.bars_with_z and row["n_alerts"] == d.n_watch and row["sample"] in ("trong mẫu", "ngoài mẫu")
    assert any("được chọn từ bảng này" in n for n in t.notes) and any("đuôi dày" in n for n in t.notes)


def test_an_interrupted_day_gets_the_footnote_in_every_per_day_table_and_a_clean_day_does_not(conn):
    tables = rt.build_tables(conn, [R.D18, R.D19])
    for t in tables:
        if t.key == "02_co_phien" or not t.available:                                # table 8 needs daily_summary, which this sample lacks
            continue
        d18 = [n for n in t.notes if n.startswith(f"Phiên {R.D18} có gián đoạn")]
        d19 = [n for n in t.notes if R.D19 in n and "có gián đoạn" in n]
        assert len(d18) == 1, t.key
        assert "không được điền bù" in d18[0] and "không dùng để so sánh" in d18[0], t.key
        assert d19 == [], t.key


def test_interruption_note_names_the_connection_gap_and_the_missing_snapshot_minutes(tmp_path):
    from tests.fixtures import gap_db as G
    c = rt.connect_ro(G.build_gap_db(tmp_path / "g.db"))
    note = rt.interruption_note(c, G.GAP_DAY)
    for needle in ("13:35", "14:18", "13:00", "14:17", "không được điền bù"):
        assert needle in note, needle
    assert rt.interruption_note(c, G.CLEAN_DAY) is None
    c.close()


# ------------------------------------------------------------------------------------------ table 11: slippage by board
def test_slippage_by_board_table(conn):
    t = rt.slippage_by_board(conn, [R.D18, R.D19], notionals=(500, 1_000_000_000))
    assert t.key == "11_slippage_theo_san" and t.available
    rows = {(r["day"], r["board"], r["side"], r["q"]): r for r in t.as_dicts()}
    hose_small = rows[(R.D18, "HOSE", "buy", 500)]
    # H1 09:20, H1 09:22 and H2 09:21 have a usable book; H1 09:21 (EMPTY_BID) and H2 09:20 (EMPTY_ASK) are skipped
    assert (hose_small["n_snapshots"], hose_small["n_skipped"], hose_small["n_with_number"]) == (3, 2, 3)
    assert hose_small["median_bps"] == pytest.approx(0.5 / 100.5 * 10000) and hose_small["p90_bps"] == pytest.approx(0.5 / 100.5 * 10000)
    assert hose_small["share_insufficient"] == 0
    big = rows[(R.D18, "HOSE", "buy", 1_000_000_000)]
    assert big["share_insufficient"] == 1 and big["n_with_number"] == 0 and big["median_bps"] is None
    assert rows[(R.D18, "HNX", "buy", 500)]["n_snapshots"] == 0 and rows[(R.D18, "HNX", "buy", 500)]["n_skipped"] == 2
    assert rows[(R.D18, "UPCOM", "sell", 500)]["n_snapshots"] == 1
    sell = rows[(R.D18, "HOSE", "sell", 500)]
    assert sell["median_bps"] == pytest.approx(0.5 / 100.5 * 10000)                       # sell: (mid - 100) / mid, same half spread
    assert any("ước lượng từ sổ 3 mức" in n.lower() for n in t.notes)


def test_table_11_is_in_build_tables_and_carries_the_interruption_note(conn):
    tables = rt.build_tables(conn, [R.D18, R.D19])
    t = [x for x in tables if x.key == "11_slippage_theo_san"][0]
    assert tables[-2] is t and tables[-1].key == "12_slippage_theo_ma"
    assert len([n for n in t.notes if n.startswith(f"Phiên {R.D18} có gián đoạn")]) == 1
    assert {r["q"] for r in t.as_dicts()} == set(config.SLIPPAGE_NOTIONALS_VND)


def test_slippage_by_symbol_table_one_weight_per_symbol(conn):
    t = rt.slippage_by_symbol(conn, [R.D18, R.D19], notionals=(500, 1_000_000_000))
    assert t.key == "12_slippage_theo_ma" and t.available
    rows = {(r["day"], r["board"], r["side"], r["q"]): r for r in t.as_dicts()}
    h = rows[(R.D18, "HOSE", "buy", 500)]                                      # H1 and H2 both have a usable book
    assert (h["n_symbols"], h["n_with_number"], h["share_no_depth"]) == (2, 2, 0)
    assert h["median_of_medians_bps"] == pytest.approx(0.5 / 100.5 * 10000) and h["p90_of_medians_bps"] == pytest.approx(0.5 / 100.5 * 10000)
    big = rows[(R.D18, "HOSE", "buy", 1_000_000_000)]
    assert (big["n_symbols"], big["n_with_number"], big["share_no_depth"], big["median_of_medians_bps"]) == (2, 0, 1, None)
    assert rows[(R.D18, "HNX", "buy", 500)]["n_symbols"] == 0 and rows[(R.D18, "HNX", "buy", 500)]["share_no_depth"] is None   # X1 is flagged: not evaluated
    assert rows[(R.D18, "UPCOM", "sell", 500)]["n_symbols"] == 1


def test_a_symbol_counts_once_however_many_snapshots_it_has():
    import sqlite3 as _s
    from liquidity_lens.analytics import report_tables as _rt
    c = _s.connect(":memory:")
    from liquidity_lens.data.store import init_db
    from liquidity_lens.data.symbol_board import save_symbol_board
    import tempfile, os
    path = os.path.join(tempfile.mkdtemp(), "w.db")
    db = init_db(path)
    save_symbol_board(db, {"BUSY": "HOSE", "QUIET": "HOSE"})
    with db:
        db.execute("INSERT INTO session_flag (board, ts, flag) VALUES ('HOSE', ?, 'LO')", (R.ts(R.D18, "09:15:00.000"),))
        def snap(sym, sec, ask_qty):
            return (sym, R.ts(R.D18, f"09:20:{sec:02d}.000"), R.ts(R.D18, f"09:20:{sec:02d}.100"), 100, 99, 98, 10_000, 10, 10, 101, 102, 103, ask_qty, 10, 10, 3, 3, None, "")
        rows = [snap("BUSY", i, 10_000) for i in range(50)] + [snap("QUIET", 0, 1)]       # BUSY: 50 deep snapshots; QUIET: one thin one
        db.executemany("INSERT INTO book_snapshot (symbol, ts, received_at, bid_p1, bid_p2, bid_p3, bid_q1, bid_q2, bid_q3, ask_p1, ask_p2, ask_p3, "
                       "ask_q1, ask_q2, ask_q3, n_bids, n_asks, session_flag, flags) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    by_snap = {(r["board"], r["side"], r["q"]): r for r in _rt.slippage_by_board(db, [R.D18], notionals=(500_000,)).as_dicts()}["HOSE", "buy", 500_000]
    by_sym = {(r["board"], r["side"], r["q"]): r for r in _rt.slippage_by_symbol(db, [R.D18], notionals=(500_000,)).as_dicts()}["HOSE", "buy", 500_000]
    assert by_snap["n_snapshots"] == 51 and by_snap["share_insufficient"] == 1 / 51          # by snapshot the busy symbol dominates: 2% insufficient
    assert by_sym["n_symbols"] == 2 and by_sym["n_with_number"] == 1 and by_sym["share_no_depth"] == 0.5   # by symbol: half of the symbols
    db.close()


def test_both_slippage_tables_state_the_difference_and_carry_the_interruption_note(conn):
    tables = {t.key: t for t in rt.build_tables(conn, [R.D18, R.D19])}
    t11, t12 = tables["11_slippage_theo_san"], tables["12_slippage_theo_ma"]
    for t in (t11, t12):
        text = " ".join(t.notes)
        assert "bảng 11 tính theo snapshot" in text and "bảng 12 tính theo mã" in text and "mỗi mã một trọng số" in text and "nghiêng về mã sôi động" in text
        assert len([n for n in t.notes if n.startswith(f"Phiên {R.D18} có gián đoạn")]) == 1
    assert {r["q"] for r in t12.as_dicts()} == set(config.SLIPPAGE_NOTIONALS_VND)


# ------------------------------------------------------------------------------------------ table 5 checks the stored alerts against the alert RULES too
def test_alerts_table_match_check_uses_the_alert_rules(db, tmp_path):
    """Found 25/11/2026: after the rules (ALERT needs 2 consecutive minutes, a minimum cumulative traded value) became the default, the check compared the stored
    alerts with the plain threshold crossings and reported "KHÔNG KHỚP" for every day although scripts/materialize.py said "khớp". It must apply the same rules."""
    import shutil

    from liquidity_lens.analytics.alerts import AlertRules
    copy = tmp_path / "rules.db"
    shutil.copyfile(db, copy)
    w = sqlite3.connect(copy)
    w.row_factory = sqlite3.Row                                                          # calibration reads rows by name
    thr = cal.calibrate_thresholds(w, [R.D18])
    rules = AlertRules(min_consecutive=2, min_cum_value_vnd=0.0)
    cal.rebuild_alerts(w, date.fromisoformat(R.D18), thr, None, rules)                 # the alerts exactly as materialize writes them under these rules
    w.commit()
    w.close()
    c = rt.connect_ro(copy)
    try:
        with_rules = rt.alerts_by_metric(c, [R.D18], rules=rules)
        assert {r["table_matches"] for r in rows(with_rules) if r["day"] == R.D18} == {"có"}
        plain = rt.alerts_by_metric(c, [R.D18], rules=AlertRules(min_consecutive=1, min_cum_value_vnd=0.0))
        assert "không" in {r["table_matches"] for r in rows(plain) if r["day"] == R.D18}          # the rules change the counts, so the plain check cannot match
    finally:
        c.close()


def test_alerts_table_default_rules_come_from_the_config(conn, monkeypatch):
    monkeypatch.setattr(config, "ALERT_MIN_CONSECUTIVE_MINUTES", 2)
    monkeypatch.setattr(config, "ALERT_MIN_CUM_TRADE_VALUE_VND", 0)
    t = rt.alerts_by_metric(conn, [R.D18])                                               # the sample's stored alerts have no rules: with rules from the config they differ
    assert "không" in {r["table_matches"] for r in rows(t)}
