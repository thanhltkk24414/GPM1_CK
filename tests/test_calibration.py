"""Alert thresholds calibrated on percentiles of |z| per metric (design.md section 2).

Numbers in these tests are INVENTED (synthetic z-scores), not market data.
"""
from datetime import date, datetime

import pytest

from liquidity_lens import config
from liquidity_lens.analytics import calibration as cal
from liquidity_lens.analytics.alerts import detect_alerts
from liquidity_lens.config import TZ
from liquidity_lens.data.store import init_db

D1, D2, D3, D4, D5 = "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23", "2026-11-24"
MINUTE = datetime(2026, 11, 18, 9, 30, tzinfo=TZ)


# ------------------------------------------------------------------------------------------ config
def test_config_declares_calibration_not_hardcoded_in_code():
    assert config.CALIBRATION_DATES == (D1, D2, D4, "2026-11-25")      # official calibration (25/11/2026): 18, 19, 23 and 25/11; 20/11 (partial) and 24/11 (holiday) are not used
    assert config.ALERT_WATCH_PERCENTILE == 0.95 and config.ALERT_ALERT_PERCENTILE == 0.99
    assert config.THRESHOLD_FINAL_MIN_SESSIONS == 4
    assert all(date.fromisoformat(d) for d in config.CALIBRATION_DATES)


# ------------------------------------------------------------------------------------------ detect_alerts per metric
def test_detect_alerts_accepts_a_threshold_per_metric():
    watch = {"obi3": 2.62, "spread_bps": 2.75, "volume": 2.81}
    alert = {"obi3": 4.27, "spread_bps": 5.29, "volume": 10.0}
    out = detect_alerts(
        "AAA", MINUTE,
        {"obi3": 0.3, "spread_bps": 20.0, "volume": 900},
        {"obi3": 2.7, "spread_bps": 2.7, "volume": -4.0}, watch, alert,
    )
    # obi3 2.7 >= 2.62 -> WATCH; spread 2.7 < 2.75 -> nothing (a flat 2.62 would have fired); volume |-4.0| >= 2.81 -> WATCH
    assert [(a.metric, a.severity) for a in out] == [("obi3", "WATCH"), ("volume", "WATCH")]


def test_detect_alerts_per_metric_severity_and_sign():
    watch = {"obi3": 2.0, "volume": 3.0}
    alert = {"obi3": 4.0, "volume": 6.0}
    out = detect_alerts("AAA", MINUTE, {"obi3": 0.3, "volume": 900}, {"obi3": -4.5, "volume": 3.5}, watch, alert)
    assert {a.metric: a.severity for a in out} == {"obi3": "ALERT", "volume": "WATCH"}
    assert next(a for a in out if a.metric == "obi3").z == -4.5


def test_detect_alerts_missing_metric_threshold_is_an_error_not_a_silent_default():
    with pytest.raises(ValueError):
        detect_alerts("AAA", MINUTE, {"obi3": 0.3}, {"obi3": 3.0}, {"volume": 2.0}, {"volume": 3.0})


# ------------------------------------------------------------------------------------------ db helpers
def _metrics_row(symbol, minute, z_obi3=None, z_spread=None, z_vol=None, obi3=0.1, spread=10.0, vol=100):
    return {"symbol": symbol, "minute": minute, "spread_bps": spread, "obi3": obi3, "volume": vol,
            "z_obi3": z_obi3, "z_spread_bps": z_spread, "z_volume": z_vol, "n_obs": 20}


def _db(tmp_path, rows):
    conn = init_db(tmp_path / "c.db")
    cols = list(rows[0])
    with conn:
        conn.executemany(
            f"INSERT INTO metrics_1m ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})", rows
        )
    return conn


def _hundred(day, symbol="AAA", **kw):
    """101 bars whose |z| of every given metric is exactly 0, 1, ..., 100 (sign alternates)."""
    rows = []
    for i in range(101):
        sign = 1 if i % 2 == 0 else -1
        z = {k: sign * i for k in kw}
        rows.append(_metrics_row(symbol, f"{day}T{9 + i // 60:02d}:{i % 60:02d}:00+07:00", **z))
    return rows


# ------------------------------------------------------------------------------------------ calibrate_thresholds
def test_calibrate_thresholds_uses_percentiles_of_abs_z_per_metric(tmp_path):
    rows = _hundred(D1, z_obi3=1, z_spread=1) + [_metrics_row("AAA", f"{D1}T10:59:00+07:00", z_vol=3.0)]
    conn = _db(tmp_path, rows)
    t = cal.calibrate_thresholds(conn, [D1], 0.95, 0.99)
    assert t.by_metric["obi3"].watch == pytest.approx(95.0) and t.by_metric["obi3"].alert == pytest.approx(99.0)
    assert t.by_metric["spread_bps"].watch == pytest.approx(95.0)
    assert t.by_metric["obi3"].n_obs == 101
    assert t.by_metric["volume"].n_obs == 1
    assert t.dates == (D1,) and t.watch_percentile == 0.95 and t.alert_percentile == 0.99


def test_calibrate_thresholds_ignores_days_outside_the_calibration_list(tmp_path):
    conn = _db(tmp_path, _hundred(D1, z_obi3=1) + _hundred(D2, z_obi3=1000))   # D2 would change everything if used
    t = cal.calibrate_thresholds(conn, [D1], 0.95, 0.99)
    assert t.by_metric["obi3"].alert == pytest.approx(99.0)


def test_calibrate_thresholds_pools_several_days(tmp_path):
    conn = _db(tmp_path, _hundred(D1, z_obi3=1) + _hundred(D2, z_obi3=1))
    t = cal.calibrate_thresholds(conn, [D1, D2], 0.95, 0.99)
    assert t.by_metric["obi3"].n_obs == 202 and t.dates == (D1, D2)


def test_metric_without_any_z_has_no_threshold(tmp_path):
    conn = _db(tmp_path, _hundred(D1, z_obi3=1))
    t = cal.calibrate_thresholds(conn, [D1], 0.95, 0.99)
    assert "volume" not in t.by_metric and "spread_bps" not in t.by_metric


def test_no_calibration_data_gives_empty_thresholds_not_an_error(tmp_path):
    conn = _db(tmp_path, _hundred(D2, z_obi3=1))
    t = cal.calibrate_thresholds(conn, [D1], 0.95, 0.99)
    assert t.by_metric == {} and t.provisional is True


def test_provisional_until_enough_sessions(tmp_path):
    days = [D1, D2, D3, D4]
    conn = _db(tmp_path, [r for d in days for r in _hundred(d, z_obi3=1)])
    assert cal.calibrate_thresholds(conn, days[:3], 0.95, 0.99).provisional is True
    final = cal.calibrate_thresholds(conn, days, 0.95, 0.99)
    assert final.provisional is False and len(final.dates) == 4
    # a calibration day without any stored z does not count as a session
    assert cal.calibrate_thresholds(conn, days + [D5], 0.95, 0.99).provisional is False
    assert cal.calibrate_thresholds(conn, [D1, D2, D3, D5], 0.95, 0.99).provisional is True


def test_calibrate_rejects_bad_percentiles(tmp_path):
    conn = _db(tmp_path, _hundred(D1, z_obi3=1))
    with pytest.raises(ValueError):
        cal.calibrate_thresholds(conn, [D1], 0.99, 0.95)           # watch must be below alert
    with pytest.raises(ValueError):
        cal.calibrate_thresholds(conn, [D1], 0.95, 1.5)


# ------------------------------------------------------------------------------------------ rebuild_alerts
def _thresholds(tmp_path, rows, dates=(D1,)):
    conn = _db(tmp_path, rows)
    return conn, cal.calibrate_thresholds(conn, list(dates), 0.95, 0.99)


def test_rebuild_alerts_applies_per_metric_thresholds(tmp_path):
    conn, t = _thresholds(tmp_path, _hundred(D1, z_obi3=1, z_spread=1))
    n = cal.rebuild_alerts(conn, date.fromisoformat(D1), t)
    rows = conn.execute("SELECT metric, severity, ABS(z) AS az FROM alerts").fetchall()
    assert n == len(rows)
    assert all(r["az"] >= 95 for r in rows)
    assert {(r["metric"], r["severity"]) for r in rows} == {
        ("obi3", "WATCH"), ("obi3", "ALERT"), ("spread_bps", "WATCH"), ("spread_bps", "ALERT")}
    assert sum(1 for r in rows if r["metric"] == "obi3" and r["severity"] == "ALERT") == 2   # |z| = 99, 100
    assert all("bất thường thống kê" in m[0] and "thao túng" not in m[0]
               for m in conn.execute("SELECT message FROM alerts"))


def test_rebuild_alerts_is_idempotent_and_touches_only_that_day(tmp_path):
    conn, t = _thresholds(tmp_path, _hundred(D1, z_obi3=1) + _hundred(D2, z_obi3=1))
    conn.execute("INSERT INTO alerts (symbol, minute, metric, value, z, severity, message) "
                 f"VALUES ('AAA', '{D2}T09:00:00+07:00', 'obi3', 0.1, 9.9, 'ALERT', 'untouched')")
    conn.commit()
    first = cal.rebuild_alerts(conn, date.fromisoformat(D1), t)
    second = cal.rebuild_alerts(conn, date.fromisoformat(D1), t)
    assert first == second
    assert conn.execute("SELECT COUNT(*) FROM alerts WHERE minute LIKE ?", (D1 + "%",)).fetchone()[0] == first
    assert conn.execute("SELECT message FROM alerts WHERE minute LIKE ?", (D2 + "%",)).fetchall()[0][0] == "untouched"


def test_rebuild_alerts_with_symbols_filter(tmp_path):
    conn, t = _thresholds(tmp_path, _hundred(D1, "AAA", z_obi3=1) + _hundred(D1, "BBB", z_obi3=1))
    cal.rebuild_alerts(conn, date.fromisoformat(D1), t)
    all_n = conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
    n_bbb = cal.rebuild_alerts(conn, date.fromisoformat(D1), t, symbols=["BBB"])
    assert n_bbb == all_n // 2
    assert conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == all_n


def test_rebuild_alerts_with_empty_thresholds_removes_nothing_silently(tmp_path):
    conn = _db(tmp_path, _hundred(D1, z_obi3=1))
    conn.execute("INSERT INTO alerts (symbol, minute, metric, value, z, severity, message) "
                 f"VALUES ('AAA', '{D1}T09:00:00+07:00', 'obi3', 0.1, 9.9, 'ALERT', 'old')")
    conn.commit()
    empty = cal.calibrate_thresholds(conn, [D5], 0.95, 0.99)
    with pytest.raises(ValueError):                                # no thresholds: refuse, keep the old rows
        cal.rebuild_alerts(conn, date.fromisoformat(D1), empty)
    assert conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 1


# ------------------------------------------------------------------------------------------ alert_rates
def test_alert_rates_in_sample_vs_out_of_sample(tmp_path):
    rows = _hundred(D1, z_obi3=1) + _hundred(D2, z_obi3=1)
    conn, t = _thresholds(tmp_path, rows)
    rates = cal.alert_rates(conn, [D1, D2], t)
    r1 = next(r for r in rates if r.day == D1 and r.metric == "obi3")
    r2 = next(r for r in rates if r.day == D2 and r.metric == "obi3")
    assert r1.in_sample is True and r2.in_sample is False
    assert r1.n_obs == 101 and r1.n_watch_or_more == 6 and r1.n_alert == 2          # |z| >= 95 -> 95..100; >= 99 -> 99, 100
    assert r1.rate_watch == pytest.approx(6 / 101) and r1.rate_alert == pytest.approx(2 / 101)


def test_format_thresholds_labels_provisional_in_sample(tmp_path):
    conn, t = _thresholds(tmp_path, _hundred(D1, z_obi3=1))
    text = cal.format_thresholds(t, cal.alert_rates(conn, [D1], t))
    assert "ngưỡng tạm thời, hiệu chỉnh trong mẫu" in text
    assert "p95" in text and "p99" in text and D1 in text and "obi3" in text
    assert "không dự báo" in text or "bất thường thống kê" in text


def test_format_thresholds_final_has_no_provisional_label(tmp_path):
    days = [D1, D2, D3, D4]
    conn, t = _thresholds(tmp_path, [r for d in days for r in _hundred(d, z_obi3=1)] + _hundred(D5, z_obi3=1), days)
    text = cal.format_thresholds(t, cal.alert_rates(conn, [D5], t))
    assert "tạm thời" not in text and "out-of-sample" in text


# ------------------------------------------------------------------------------------------ episodes
def _a(symbol, metric, hh, mm):
    return (symbol, metric, f"{D1}T{hh:02d}:{mm:02d}:00+07:00")


def test_count_episodes_merges_alerts_at_most_five_minutes_apart():
    alerts = [_a("AAA", "obi3", 10, 0), _a("AAA", "obi3", 10, 3), _a("AAA", "obi3", 10, 8),    # gaps 3 and 5 -> one
              _a("AAA", "obi3", 10, 20),                                                      # gap 12 -> new
              _a("AAA", "volume", 10, 1),                                                     # other metric
              _a("BBB", "obi3", 10, 1)]                                                       # other symbol
    assert cal.count_episodes(alerts, gap_minutes=5) == 4
    assert cal.count_episodes(alerts, gap_minutes=2) == 6       # AAA obi3 10:00, 10:03, 10:08, 10:20 all separate + 2 others
    assert cal.count_episodes([], 5) == 0


def test_count_episodes_does_not_depend_on_input_order():
    alerts = [_a("AAA", "obi3", 10, 8), _a("AAA", "obi3", 10, 0), _a("AAA", "obi3", 10, 3)]
    assert cal.count_episodes(alerts, 5) == 1
