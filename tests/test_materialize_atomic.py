"""materialize writes metrics_1m and the CALIBRATED alerts of a day in ONE transaction, and verifies the alerts after writing.

Before this fix the day was written twice: materialize_metrics committed alerts with the fixed thresholds 2.0 / 3.0, then the script
replaced them with the percentile thresholds in a second transaction. An interruption in between left the fixed-threshold alerts
(on 2026-11-18 that was 10,902 rows instead of 6,916). Database: tests/fixtures/heavy_db.py, SAMPLE DATA with invented symbols.
"""
import importlib.util
import shutil
import sqlite3
from datetime import date
from pathlib import Path

import pytest

from liquidity_lens.analytics import calibration as cal
from liquidity_lens.analytics import materialize as mat
from liquidity_lens.data.store import init_db
from tests.fixtures import heavy_db as S

ROOT = Path(__file__).resolve().parents[1]
DAY = S.DAY
BUILD = S.build_heavy_db
CAL = [DAY.isoformat()]
ARGS = ["--date", DAY.isoformat(), "--window", "10", "--min-periods", "5", "--calibration-dates", DAY.isoformat()]


def _script():
    spec = importlib.util.spec_from_file_location("materialize_script", ROOT / "scripts" / "materialize.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _count(path, table="alerts"):
    c = sqlite3.connect(path)
    n = c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    c.close()
    return n


def _fingerprint(path):
    c = sqlite3.connect(path)
    out = (c.execute("SELECT COUNT(*), COALESCE(SUM(z), 0) FROM alerts").fetchone(),
           c.execute("SELECT COUNT(*), COALESCE(SUM(spread_bps), 0), COALESCE(SUM(z_obi3), 0) FROM metrics_1m").fetchone())
    c.close()
    return out


@pytest.fixture
def db(tmp_path):
    """A consistent day: metrics_1m and the alerts calibrated on that day (what a completed materialize leaves)."""
    return BUILD(tmp_path / "s.db")


def _fixed_count(tmp_path, db):
    """Alerts of the day under the fixed 2.0 / 3.0 thresholds: what the first phase used to leave behind."""
    copy = tmp_path / "fixed.db"
    shutil.copy(db, copy)
    conn = init_db(copy)
    mat.materialize_metrics(conn, DAY, window=10, min_periods=5, watch=2.0, alert=3.0)       # legacy call: fixed thresholds only
    conn.close()
    return _count(copy)


def test_precondition_the_two_phases_give_different_alert_counts(tmp_path, db):
    assert _fixed_count(tmp_path, db) != _count(db)                                       # otherwise the tests below prove nothing


# ------------------------------------------------------------------------------------------ one transaction, one write
def test_calibrated_alerts_are_written_in_a_single_pass(tmp_path, db):
    conn = init_db(db)
    statements = []
    conn.set_trace_callback(lambda s: statements.append(" ".join(s.split())))
    bars, alerts = mat.materialize_metrics(conn, DAY, window=10, min_periods=5, calibration_dates=CAL)
    deletes = [i for i, s in enumerate(statements) if s.startswith("DELETE FROM alerts")]
    inserts = [i for i, s in enumerate(statements) if s.startswith("INSERT INTO alerts")]
    commits = [i for i, s in enumerate(statements) if s.upper().startswith("COMMIT")]
    assert len(deletes) == 1 and inserts                                                    # the day's alerts are deleted and written once ...
    assert len(commits) == 1 and deletes[0] < min(inserts) and max(inserts) < commits[0]    # ... and everything is in ONE transaction
    assert alerts == _count(db) == conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
    assert cal.verify_alerts(conn, DAY, cal.calibrate_thresholds(conn, CAL)).ok
    conn.close()


def test_the_calibrated_run_gives_the_same_alerts_as_the_old_two_phase_run(tmp_path, db):
    expected = sqlite3.connect(db).execute("SELECT symbol, minute, metric, severity, ROUND(z, 6) FROM alerts ORDER BY 1, 2, 3").fetchall()
    conn = init_db(db)
    mat.materialize_metrics(conn, DAY, window=10, min_periods=5, calibration_dates=CAL)
    got = conn.execute("SELECT symbol, minute, metric, severity, ROUND(z, 6) FROM alerts ORDER BY 1, 2, 3").fetchall()
    conn.close()
    assert [tuple(r) for r in got] == [tuple(r) for r in expected]


def test_without_calibration_dates_the_fixed_thresholds_are_used_as_before(tmp_path, db):
    conn = init_db(db)
    _bars, alerts = mat.materialize_metrics(conn, DAY, window=10, min_periods=5, watch=2.0, alert=3.0)
    assert alerts == _fixed_count(tmp_path, db)
    mat.materialize_metrics(conn, DAY, window=10, min_periods=5, calibration_dates=["2020-01-01"])   # no z there: fixed fallback
    assert conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == alerts
    conn.close()


def test_a_symbols_subset_is_judged_by_thresholds_of_the_whole_day(tmp_path, db):
    full = {tuple(r) for r in sqlite3.connect(db).execute("SELECT symbol, minute, metric, severity FROM alerts WHERE symbol = 'AAA'")}
    conn = init_db(db)
    mat.materialize_metrics(conn, DAY, symbols=["AAA"], window=10, min_periods=5, calibration_dates=CAL)
    subset = {tuple(r) for r in conn.execute("SELECT symbol, minute, metric, severity FROM alerts WHERE symbol = 'AAA'")}
    others = conn.execute("SELECT COUNT(*) FROM alerts WHERE symbol != 'AAA'").fetchone()[0]
    conn.close()
    assert subset == full and others > 0                                                   # other symbols' alerts are untouched


# ------------------------------------------------------------------------------------------ interruption
@pytest.mark.parametrize("interrupt_at_call", [1, 2, 3])
def test_an_interruption_never_leaves_fixed_threshold_alerts(tmp_path, db, monkeypatch, interrupt_at_call):
    """The old second phase called calibrate_thresholds right after the first commit: interrupting there left the 2.0 / 3.0 alerts."""
    script = _script()
    before = _fingerprint(db)
    calls = {"n": 0}
    real = cal.calibrate_thresholds

    def interrupting(*a, **k):
        calls["n"] += 1
        if calls["n"] == interrupt_at_call:
            raise KeyboardInterrupt("simulated Ctrl+C")
        return real(*a, **k)

    for module in (cal, mat, script):
        monkeypatch.setattr(module, "calibrate_thresholds", interrupting, raising=False)
    with pytest.raises(KeyboardInterrupt):
        script.main(["--db", str(db), *ARGS])
    assert _fingerprint(db) == before                                                      # the same alerts as the completed state
    conn = init_db(db)
    assert cal.verify_alerts(conn, DAY, real(conn, CAL)).ok
    conn.close()


def test_an_interruption_while_building_alerts_leaves_the_old_rows(tmp_path, db, monkeypatch):
    before = _fingerprint(db)
    calls = {"n": 0}
    real = mat.detect_alerts

    def failing(*a, **k):
        calls["n"] += 1
        if calls["n"] == 5:
            raise KeyboardInterrupt("simulated Ctrl+C while building alerts")
        return real(*a, **k)

    monkeypatch.setattr(mat, "detect_alerts", failing)
    conn = init_db(db)
    with pytest.raises(KeyboardInterrupt):
        mat.materialize_metrics(conn, DAY, window=10, min_periods=5, calibration_dates=CAL)
    conn.close()
    assert _fingerprint(db) == before


# ------------------------------------------------------------------------------------------ the check after writing
def test_verify_alerts_matches_a_consistent_day_and_names_the_mismatch(db):
    conn = init_db(db)
    thr = cal.calibrate_thresholds(conn, CAL)
    assert cal.verify_alerts(conn, DAY, thr).ok
    conn.execute("DELETE FROM alerts WHERE rowid = (SELECT MIN(rowid) FROM alerts)")
    conn.commit()
    check = cal.verify_alerts(conn, DAY, thr)
    assert not check.ok and check.mismatches
    m = check.mismatches[0]
    assert m["metric"] in ("obi3", "spread_bps", "volume") and m["severity"] in ("WATCH", "ALERT") and m["expected"] == m["actual"] + 1
    assert "KHÔNG KHỚP" in check.message and m["metric"] in check.message
    conn.close()


def test_a_failed_check_after_writing_rolls_the_whole_day_back(tmp_path, db, monkeypatch):
    before = _fingerprint(db)
    bad = cal.AlertCheck(False, [{"metric": "obi3", "severity": "ALERT", "expected": 5, "actual": 4}], "KHÔNG KHỚP (test)")
    monkeypatch.setattr(cal, "verify_alerts", lambda *a, **k: bad)
    conn = init_db(db)
    with pytest.raises(cal.AlertMismatch):
        mat.materialize_metrics(conn, DAY, window=10, min_periods=5, calibration_dates=CAL)
    conn.close()
    assert _fingerprint(db) == before                                                      # metrics_1m and alerts both untouched


def test_the_script_reports_a_mismatch_loudly_and_exits_with_an_error(tmp_path, db, monkeypatch, capsys):
    bad = cal.AlertCheck(False, [{"metric": "obi3", "severity": "ALERT", "expected": 5, "actual": 4}], "KHÔNG KHỚP (test)")
    monkeypatch.setattr(cal, "verify_alerts", lambda *a, **k: bad)
    script = _script()
    code = script.main(["--db", str(db), *ARGS])
    err = capsys.readouterr().err
    assert code == 3 and "ERROR" in err and "KHÔNG KHỚP" in err and "alerts" in err


def test_override_lets_calibration_use_values_not_yet_stored(tmp_path, db):
    conn = init_db(db)
    stored = cal.calibrate_thresholds(conn, CAL)
    only_new = {DAY.isoformat(): {"obi3": [float(i) for i in range(101)]}}
    t = cal.calibrate_thresholds(conn, CAL, override=only_new)
    assert t.by_metric["obi3"].watch == pytest.approx(95.0) and t.by_metric["obi3"].alert == pytest.approx(99.0)
    assert "spread_bps" not in t.by_metric                                                 # the override replaces that day's stored values
    assert stored.by_metric["obi3"].watch != t.by_metric["obi3"].watch
    conn.close()
