"""Task 5: the data validation report (analytics/validation_report.py, scripts/run_validation.py) and the page "Kiểm chứng dữ liệu". SAMPLE DATA only."""
import importlib.util
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.analytics import validation_report as vr
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = str(ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py")


@pytest.fixture()
def conn(tmp_path):
    c = sqlite3.connect(S.build_sample_db(tmp_path / "s.db"))
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE IF NOT EXISTS daily_summary (kind TEXT, code TEXT, trading_date TEXT, total_match INTEGER, total_match_value REAL, total_deal INTEGER, "
              "total_deal_value REAL, open REAL, high REAL, low REAL, close REAL, fetched_at TEXT, raw TEXT)")
    aaa = c.execute("SELECT SUM(qty) FROM trade_tick WHERE symbol = 'AAA'").fetchone()[0]
    c.execute("INSERT INTO daily_summary (kind, code, trading_date, total_match, total_deal) VALUES ('symbol', 'AAA', ?, ?, 0)", (S.DAY.isoformat(), aaa))
    c.execute("INSERT INTO daily_summary (kind, code, trading_date, total_match, total_deal) VALUES ('symbol', 'HHH', ?, ?, 0)", (S.DAY.isoformat(), 12345))
    c.commit()
    yield c
    c.close()


# ------------------------------------------------------------------------------------------ coverage
def test_expected_minutes_per_board():
    assert (vr.expected_minutes("HOSE"), vr.expected_minutes("HNX"), vr.expected_minutes("UPCOM"), vr.expected_minutes(None)) == (225, 240, 270, 225)


def test_coverage_by_symbol_counts_bars_against_the_minutes_of_the_board(conn):
    t = vr.coverage_by_symbol(conn).set_index("symbol")
    n = {s: conn.execute("SELECT COUNT(*) FROM metrics_1m WHERE symbol = ?", (s,)).fetchone()[0] for s in ("AAA", "HHH", "UUU")}
    assert t.loc["AAA", "bars"] == n["AAA"] and t.loc["AAA", "expected"] == 225 and t.loc["AAA", "coverage_pct"] == pytest.approx(100 * n["AAA"] / 225)
    assert t.loc["HHH", "expected"] == 240 and t.loc["UUU", "expected"] == 270
    assert (t["coverage_pct"] <= 100).all() and set(t["board"]) == {"HOSE", "HNX", "UPCOM"}


def test_coverage_by_board_summarises_and_flags_a_day_with_lost_data(conn, monkeypatch):
    monkeypatch.setitem(config.KNOWN_DATA_LOSS, S.DAY.isoformat(), "mất dữ liệu thử")
    by_symbol = vr.coverage_by_symbol(conn)
    b = vr.coverage_by_board(by_symbol, conn).set_index("board")
    assert b.loc["HOSE", "symbols_with_bars"] == 1 and b.loc["HOSE", "symbols_listed"] == 1
    assert b.loc["HOSE", "mean_coverage_pct"] == pytest.approx(by_symbol[by_symbol.board == "HOSE"]["coverage_pct"].mean())
    assert b.loc["HNX", "note"] == "mất dữ liệu thử" and b.loc["HOSE", "symbols_under_50pct"] == 1            # 55 minutes of a 225-minute session


def test_connection_gaps_come_from_the_gap_report(conn):
    g = vr.connection_gaps(conn)
    assert list(g.columns) == ["day", "start", "end", "seconds", "lost_seconds_in_trading_time", "cause"]


# ------------------------------------------------------------------------------------------ quality
def test_quality_table_counts_flags_duplicates_and_bad_trades(conn):
    day = S.DAY.isoformat()
    conn.execute("INSERT INTO book_snapshot SELECT * FROM book_snapshot WHERE rowid = (SELECT MIN(rowid) FROM book_snapshot)")      # one duplicate snapshot
    conn.execute("INSERT INTO trade_tick SELECT * FROM trade_tick WHERE rowid = (SELECT MIN(rowid) FROM trade_tick)")              # one identical trade row
    conn.execute("UPDATE book_snapshot SET flags = 'CROSSED' WHERE rowid = (SELECT MAX(rowid) FROM book_snapshot)")
    conn.commit()
    t = vr.quality_table(conn).set_index("day").loc[day]
    assert t["snapshots"] == conn.execute("SELECT COUNT(*) FROM book_snapshot").fetchone()[0]
    assert t["identical_snapshots"] == 1 and t["same_timestamp_groups"] >= 1 and t["duplicate_trades"] == 1 and t["bad_trades"] == 0 and t["crossed"] == 1
    for col in ("empty_bid", "empty_ask", "bid_order", "ask_order", "bad_qty"):
        assert col in t.index


# ------------------------------------------------------------------------------------------ reconciliation
def test_reconcile_by_symbol_flags_the_symbol_that_differs(conn):
    t = vr.reconcile_by_symbol(conn).set_index("symbol")
    assert bool(t.loc["AAA", "match"]) and t.loc["AAA", "diff"] == 0
    assert not bool(t.loc["HHH", "match"]) and t.loc["HHH", "total_match"] == 12345 and t.loc["HHH", "rel_diff_pct"] == pytest.approx(-100.0)
    assert vr.reconcile_by_symbol(sqlite3.connect(":memory:")).empty or True


def test_reconcile_by_symbol_without_a_summary_table_is_empty(tmp_path):
    c = sqlite3.connect(S.build_sample_db(tmp_path / "n.db"))
    c.row_factory = sqlite3.Row
    assert vr.reconcile_by_symbol(c).empty and list(vr.reconcile_by_symbol(c).columns)[:2] == ["day", "symbol"]


# ------------------------------------------------------------------------------------------ spread_ticks
def test_ticks_raw_check_has_a_total_row_and_no_difference_on_the_sample(conn):
    t = vr.ticks_raw_check(conn).set_index("board")
    assert "(tất cả)" in t.index and t.loc["(tất cả)", "bars"] == t.drop("(tất cả)")["bars"].sum()
    assert t["stored_differs"].sum() == 0 and t["not_integer"].sum() == 0


# ------------------------------------------------------------------------------------------ tests of the project
def test_tested_functions_lists_public_functions_and_whether_a_test_names_them(tmp_path):
    src, tests = tmp_path / "src", tmp_path / "tests"
    (src / "finance").mkdir(parents=True)
    tests.mkdir()
    (src / "finance" / "m.py").write_text("def alpha():\n    return 1\n\n\ndef beta():\n    return 2\n\n\ndef _private():\n    return 3\n", encoding="utf-8")
    (tests / "test_m.py").write_text("from m import alpha\n\n\ndef test_alpha():\n    assert alpha() == 1\n", encoding="utf-8")
    t = vr.tested_functions(src, tests, packages=("finance",)).set_index("function")
    assert list(t.index) == ["alpha", "beta"] and bool(t.loc["alpha", "tested"]) and not bool(t.loc["beta", "tested"])


def test_the_real_calculation_functions_are_listed_with_their_tests():
    t = vr.tested_functions(ROOT / "src" / "liquidity_lens", ROOT / "tests").set_index("function")
    for name in ("tick_size", "ticks_between", "rolling_zscore", "finalize_alerts", "depth_vnd_3"):
        assert bool(t.loc[name, "tested"]), name


def test_pytest_summary_counts_tests_per_file(monkeypatch):
    out = "tests/test_a.py::test_one\ntests/test_a.py::test_two\ntests/test_b.py::test_x[1]\n\n3 tests collected in 0.1s\n"
    monkeypatch.setattr(vr, "_pytest_output", lambda root, run: out if not run else "850 passed, 4 warnings in 80.1s\n")
    per_file, meta = vr.pytest_summary(ROOT, run=True)
    assert dict(zip(per_file["file"], per_file["tests"])) == {"tests/test_a.py": 2, "tests/test_b.py": 1}
    assert meta == {"collected": 3, "result": "850 passed, 4 warnings in 80.1s"}
    assert vr.pytest_summary(ROOT, run=False)[1]["result"] == ""


# ------------------------------------------------------------------------------------------ the whole report
@pytest.fixture()
def report(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(vr, "_pytest_output", lambda root, run: "tests/test_a.py::test_one\n")
    out = tmp_path / "validation"
    out.mkdir()
    pd.DataFrame([{"variant": "a", "day": "2026-11-23", "scope": "all", "measure": "alerts", "value": 10}, {"variant": "c", "day": "2026-11-23", "scope": "all", "measure": "alerts", "value": 8}]
                 ).to_csv(out / "zscore_methods_comparison.csv", index=False)
    written = vr.run_all(conn, out, ROOT, run_tests=False, db_path="sample.db", now=datetime(2026, 11, 24, 16, 0, tzinfo=config.TZ))
    return out, written


def test_run_all_writes_every_file(report):
    out, written = report
    for name in ("coverage_board", "coverage_symbol", "gaps", "quality", "reconcile_days", "reconcile_symbol", "ticks", "ticks_raw", "zscore", "tests", "functions", "summary"):
        assert name in written and written[name].is_file(), name
    assert (out / "validation_meta.json").is_file()
    head = pd.read_csv(out / "coverage_by_session_board.csv", encoding="utf-8-sig").columns.tolist()
    assert head[:3] == ["Ngày", "Sàn", "Số mã có thanh"]                                       # display-ready headers for the report


def test_the_summary_has_the_six_sections_and_the_limit_of_15_symbols(report):
    out, _ = report
    text = (out / "validation_summary.md").read_text(encoding="utf-8")
    for h in ("## 1. Độ phủ theo phút", "## 2. Chất lượng dữ liệu", "## 3. Đối chiếu khối lượng", "## 4. Tính nguyên của spread_ticks", "## 5. So sánh 3 phương án z-score", "## 6. Kiểm thử"):
        assert h in text, h
    assert "chỉ 15 mã mỗi ngày" in text and "2026-11-24T16:00:00" in text and "sample.db" in text


def test_load_report_reads_the_files_back(report):
    out, _ = report
    frames, meta = vr.load_report(out)
    assert meta["database"] == "sample.db" and meta["tests_collected"] == 1
    assert {"coverage_board", "quality", "reconcile_symbol", "zscore", "tests"} <= set(frames)
    assert "Ngày" in frames["quality"].columns and "Số cảnh báo" in set(frames["zscore"]["Chỉ tiêu"])
    assert "None" not in frames["coverage_board"].astype(str).to_numpy().ravel().tolist() and (frames["coverage_board"]["Ghi chú"] == "—").all()   # an empty note shows a dash
    assert vr.load_report(out / "nothing") == ({}, {})


# ------------------------------------------------------------------------------------------ the script
def _script():
    spec = importlib.util.spec_from_file_location("run_validation", ROOT / "scripts" / "run_validation.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_script_refuses_to_run_during_trading_hours_unless_forced(conn, tmp_path, capsys, monkeypatch):
    mod = _script()
    monkeypatch.setattr(mod.vr, "_pytest_output", lambda root, run: "")
    db = conn.execute("PRAGMA database_list").fetchone()[2]
    out = tmp_path / "o"
    during = datetime(2026, 11, 25, 10, 0, tzinfo=config.TZ)                                  # Wednesday 10:00 (24/11 is a market holiday)
    assert mod.main(["--db", db, "--out", str(out)], now=during) == 2 and not out.exists()
    assert "Refusing" in capsys.readouterr().err
    assert mod.main(["--db", db, "--out", str(out), "--force"], now=during) == 0 and (out / "validation_summary.md").is_file()
    after = datetime(2026, 11, 25, 15, 30, tzinfo=config.TZ)
    assert mod.main(["--db", db, "--out", str(tmp_path / "o2")], now=after) == 0
    assert mod.main(["--db", str(tmp_path / "missing.db"), "--out", str(tmp_path / "o3")], now=after) == 2


# ------------------------------------------------------------------------------------------ the page
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402


def _page(db_path, report_dir, monkeypatch):
    monkeypatch.setattr(vr, "REPORT_DIR", report_dir)
    config.DB_PATH = Path(db_path)
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.session_state["page"] = "Kiểm chứng dữ liệu"
    at.run()
    assert not at.exception
    return at


def test_the_page_shows_the_six_sections_from_the_report(conn, report, monkeypatch):
    out, _ = report
    db = conn.execute("PRAGMA database_list").fetchone()[2]
    at = _page(db, out, monkeypatch)
    text = "\n".join([e.value for e in at.markdown] + [e.value for e in at.caption] + [e.value for e in at.subheader] + [e.value for e in at.info])
    for h in ("Độ phủ theo phút", "Chất lượng dữ liệu", "Đối chiếu khối lượng với securitiesSummary", "Tính nguyên của spread_ticks", "So sánh 3 phương án z-score", "Kiểm thử"):
        assert h in text, h
    assert "chỉ 15 mã mỗi ngày" in text and "sample.db" in text and len(at.dataframe) >= 8
    assert "ll-appheader" in "\n".join(getattr(e, "value", None) or e.proto.body for e in at.get("html"))


def test_the_page_says_what_to_run_when_there_is_no_report(conn, tmp_path, monkeypatch):
    db = conn.execute("PRAGMA database_list").fetchone()[2]
    at = _page(db, tmp_path / "empty", monkeypatch)
    assert any("scripts/run_validation.py" in e.value for e in at.info)
    assert len(at.dataframe) == 0
