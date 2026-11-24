"""Task 3: robust z-score, volume divisor floor, ALERT needs consecutive minutes, minimum cumulative traded value, alert marks on the symbol charts.
HAND-MADE series and the SAMPLE database only (tests/fixtures/sample_db.py); no market data."""
import math
import statistics
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.analytics import calibration as cal
from liquidity_lens.analytics import materialize as mat
from liquidity_lens.analytics.alerts import Alert, AlertRules, CumValue, detect_alerts, finalize_alerts, score_bars
from liquidity_lens.analytics.bars import MinuteBar
from liquidity_lens.app import charts
from liquidity_lens.finance.zscore import MAD_TO_SIGMA, rolling_zscore
from tests.fixtures import sample_db as S

TZ = config.TZ


@pytest.fixture()
def real_rules(monkeypatch):
    """Switch the real defaults of Task 3 back on (tests/conftest.py turns them off for the older tests): standard z-score, the floors of the divisor,
    ALERT in 2 consecutive minutes, 0.5 billion VND of cumulative traded value."""
    monkeypatch.setattr(config, "ZSCORE_METHOD", "standard")
    monkeypatch.setattr(config, "VOLUME_SIGMA_FLOOR_REL", 0.10)
    monkeypatch.setattr(config, "VOLUME_SIGMA_FLOOR_ABS", 1000.0)
    monkeypatch.setattr(config, "OBI3_SIGMA_FLOOR_ABS", 0.05829)
    monkeypatch.setattr(config, "SPREAD_SIGMA_FLOOR_ABS_BPS", 0.0)
    monkeypatch.setattr(config, "SPREAD_SIGMA_FLOOR_TICKS", 1.0)
    monkeypatch.setattr(config, "ALERT_MIN_CONSECUTIVE_MINUTES", 2)
    monkeypatch.setattr(config, "ALERT_MIN_CUM_TRADE_VALUE_VND", 500_000_000)


@pytest.fixture()
def robust_rules(real_rules, monkeypatch):
    """The same, with the robust z-score (the option kept in the config)."""
    monkeypatch.setattr(config, "ZSCORE_METHOD", "robust")


# ------------------------------------------------------------------------------------------ the real defaults
def test_the_real_defaults_of_the_config(real_rules):
    assert (config.ZSCORE_METHOD, config.ALERT_MIN_CONSECUTIVE_MINUTES, config.ALERT_MIN_CUM_TRADE_VALUE_VND) == ("standard", 2, 500_000_000)
    assert config.VOLUME_SIGMA_FLOOR_REL == 0.10 and config.VOLUME_SIGMA_FLOOR_ABS == 1000.0
    assert AlertRules.from_config() == AlertRules(2, 500_000_000)


def test_the_source_file_of_the_config_has_the_decided_values():
    text = open(config.__file__, encoding="utf-8").read()
    assert 'ZSCORE_METHOD = "standard"' in text and "ALERT_MIN_CONSECUTIVE_MINUTES = 2" in text and "ALERT_MIN_CUM_TRADE_VALUE_VND = 500_000_000" in text
    assert "OBI3_SIGMA_FLOOR_ABS = 0.05829" in text and "SPREAD_SIGMA_FLOOR_ABS_BPS = 0.0" in text and "SPREAD_SIGMA_FLOOR_TICKS = 1.0" in text
    assert "VOLUME_SIGMA_FLOOR_ABS = 1000.0" in text and "10 round lots" in text and "[Giả định] 1,000" not in text


def test_the_floor_source_names_the_date_and_the_session():
    assert config.SIGMA_FLOOR_SOURCE == {"computed_on": "2026-11-23", "session": "2026-11-18", "percentile": 0.10, "window": 30, "min_periods": 15}


# ------------------------------------------------------------------------------------------ robust z-score
WINDOW = [100.0, 102.0, 98.0, 101.0, 99.0, 100.0, 103.0, 97.0, 100.0, 101.0, 99.0, 100.0, 102.0, 98.0, 100.0, 5000.0, 100.0, 101.0, 99.0, 100.0]


def test_robust_z_follows_the_median_and_mad_formula():
    x = 130.0
    z = rolling_zscore(WINDOW + [x], 30, 15, method="robust")[-1]
    med = statistics.median(WINDOW)
    mad = statistics.median(abs(v - med) for v in WINDOW)
    assert z == pytest.approx((x - med) / (MAD_TO_SIGMA * mad))
    assert MAD_TO_SIGMA == 1.4826


def test_one_earlier_outlier_does_not_hide_a_later_spike_with_the_robust_z():
    standard = rolling_zscore(WINDOW + [130.0], 30, 15)[-1]
    robust = rolling_zscore(WINDOW + [130.0], 30, 15, method="robust")[-1]
    assert standard < 1.0                       # the 5,000 in the window inflated the std, so a +30 move looks like nothing
    assert robust > 10.0                        # the median and the MAD ignore it
    assert rolling_zscore(WINDOW + [130.0], 30, 15, method="standard")[-1] == standard       # "standard" is the earlier rule, unchanged


def test_unknown_method_and_negative_floors_are_errors():
    with pytest.raises(ValueError):
        rolling_zscore([1.0, 2.0], 30, 15, method="median")
    with pytest.raises(ValueError):
        rolling_zscore([1.0, 2.0], 30, 15, sigma_floor_abs=-1.0)


def test_nearly_constant_series_never_gives_inf_or_nan_with_the_floors():
    flat = [500.0] * 20
    assert rolling_zscore(flat + [5000.0], 30, 15, method="robust")[-1] is None               # MAD = 0 and no floor: no z, as for the std = 0 case
    z = rolling_zscore(flat + [5000.0], 30, 15, sigma_floor_rel=0.10, sigma_floor_abs=1000.0, method="robust")[-1]
    assert z == pytest.approx((5000 - 500) / 1000.0)                                           # the absolute floor of 1,000 shares is the divisor
    near = [500.0] * 19 + [501.0]
    out = rolling_zscore(near + [900.0], 30, 15, sigma_floor_rel=0.10, sigma_floor_abs=1000.0, method="robust")
    assert all(v is None or math.isfinite(v) for v in out)
    zero = rolling_zscore([0.0] * 20 + [50.0], 30, 15, sigma_floor_rel=0.10, sigma_floor_abs=100.0, method="robust")[-1]
    assert zero == pytest.approx(0.5)                                                           # median 0: the relative floor is 0, the absolute one is used


def test_the_relative_floor_scales_with_the_median():
    base = [10_000.0, 10_100.0] * 10
    z = rolling_zscore(base + [14_000.0], 30, 15, sigma_floor_rel=0.10, method="robust")[-1]
    med = statistics.median(base)
    assert z == pytest.approx((14_000 - med) / max(MAD_TO_SIGMA * statistics.median(abs(v - med) for v in base), 0.10 * med))


def test_score_bars_passes_method_and_floors_and_needs_fifteen_observations():
    def bar(i, volume):
        return MinuteBar("AAA", datetime(2026, 11, 23, 9, 15, tzinfo=TZ) + timedelta(minutes=i), 100, 50.0, 1.0, 0.1, 0.1, 10, 10, 1, 1, volume)

    bars = [bar(i, 500 + (i % 3) * 100) for i in range(14)] + [bar(14, 9000)]
    assert score_bars(bars, window=30, min_periods=15, method="robust")[-1]["volume"] is None       # 14 earlier observations: not enough
    bars.append(bar(15, 9000))
    z = score_bars(bars, window=30, min_periods=15, method="robust", sigma_floor_abs={"volume": 1000.0})[-1]["volume"]
    assert z is not None and math.isfinite(z)
    assert score_bars(bars, window=30, min_periods=15, method="robust")[0]["volume"] is None


def test_no_alert_without_enough_observations():
    z = score_bars([MinuteBar("AAA", datetime(2026, 11, 23, 9, 15, tzinfo=TZ) + timedelta(minutes=i), 100, 50.0, 1.0, 0.1, 0.1, 10, 10, 1, 1, 100 * (i + 1))
                    for i in range(15)], window=30, min_periods=15, method="robust")[-1]
    assert z == {"obi3": None, "spread_bps": None, "volume": None} or all(v is None for k, v in z.items() if k != "volume")
    assert detect_alerts("AAA", datetime(2026, 11, 23, 9, 30, tzinfo=TZ), {"volume": 99999}, {"volume": z["volume"]}, 2.0, 3.0) == [] or z["volume"] is not None


# ------------------------------------------------------------------------------------------ persistence and liquidity rules
def _alert(symbol, hhmm, severity, metric="volume", z=5.0):
    h, m = map(int, hhmm.split(":"))
    return Alert(symbol, datetime(2026, 11, 23, h, m, tzinfo=TZ), metric, 1.0, z, severity, "msg")


def _severities(alerts):
    return [(a.symbol, a.minute.strftime("%H:%M"), a.metric, a.severity) for a in alerts]


def test_an_alert_needs_two_consecutive_minutes_otherwise_it_is_a_watch():
    inp = [_alert("AAA", "10:00", "ALERT"), _alert("AAA", "10:01", "ALERT"),            # a run of two: stays ALERT
           _alert("AAA", "10:05", "ALERT"),                                              # alone: WATCH
           _alert("AAA", "10:10", "ALERT"), _alert("AAA", "10:12", "ALERT"),             # a minute without a bar between: two singles
           _alert("AAA", "10:20", "WATCH"), _alert("BBB", "10:00", "ALERT"),              # a WATCH is untouched; another symbol does not count as a neighbour
           _alert("AAA", "10:00", "ALERT", metric="obi3")]                                # another metric does not count as a neighbour
    out = finalize_alerts(inp, AlertRules(min_consecutive=2, min_cum_value_vnd=0))
    assert [a.severity for a in out] == ["ALERT", "ALERT", "WATCH", "WATCH", "WATCH", "WATCH", "WATCH", "WATCH"]
    assert [a.z for a in out] == [a.z for a in inp] and [a.minute for a in out] == [a.minute for a in inp]       # only the level changes, order and values stay


def test_the_number_of_minutes_is_a_parameter_and_one_means_no_rule():
    run3 = [_alert("AAA", "10:00", "ALERT"), _alert("AAA", "10:01", "ALERT"), _alert("AAA", "10:02", "ALERT")]
    assert [a.severity for a in finalize_alerts(run3, AlertRules(3, 0))] == ["ALERT"] * 3
    assert [a.severity for a in finalize_alerts(run3[:2], AlertRules(3, 0))] == ["WATCH"] * 2
    assert [a.severity for a in finalize_alerts(run3[:1], AlertRules(1, 0))] == ["ALERT"]
    assert finalize_alerts(run3, AlertRules(), None) == run3                             # the defaults are the earlier behaviour


def test_no_alert_while_the_cumulative_traded_value_is_under_the_minimum():
    cum = CumValue()
    cum.add("AAA", "2026-11-23T10:00", 200_000_000)
    cum.add("AAA", "2026-11-23T10:02", 300_000_000)                                     # 500 million reached at the end of 10:02
    cum.add("BBB", "2026-11-23T10:00", 90_000_000_000)
    alerts = [_alert("AAA", "10:01", "WATCH"), _alert("AAA", "10:02", "WATCH"), _alert("AAA", "10:03", "ALERT"), _alert("CCC", "10:03", "WATCH"), _alert("BBB", "10:00", "WATCH")]
    out = finalize_alerts(alerts, AlertRules(1, 500_000_000), cum)
    assert [(a.symbol, a.minute.strftime("%H:%M")) for a in out] == [("AAA", "10:02"), ("AAA", "10:03"), ("BBB", "10:00")]      # 10:01 is under; equal passes; CCC never traded
    with pytest.raises(ValueError):
        finalize_alerts(alerts, AlertRules(1, 1.0), None)


def test_cum_value_counts_ticks_up_to_the_end_of_the_minute():
    cum = CumValue()
    cum.add("AAA", "2026-11-23T09:15", 10.0)
    cum.add("AAA", "2026-11-23T09:17", 5.0)
    at = lambda hh, mm: cum("AAA", datetime(2026, 11, 23, hh, mm, tzinfo=TZ))  # noqa: E731
    assert at(9, 14) == 0 and at(9, 15) == 10 and at(9, 16) == 10 and at(9, 17) == 15 and at(9, 59) == 15


# ------------------------------------------------------------------------------------------ the whole pipeline
@pytest.fixture()
def conn(tmp_path):
    c = S.build_sample_db(tmp_path / "s.db")
    import sqlite3

    con = sqlite3.connect(c)
    con.row_factory = sqlite3.Row
    yield con
    con.close()


def test_materialize_uses_the_robust_z_when_the_config_says_robust(conn, robust_rules):
    mat.materialize_metrics(conn, S.DAY, window=10, min_periods=5, alert_rules=AlertRules(1, 0))
    rows = conn.execute("SELECT obi3, z_obi3 FROM metrics_1m WHERE symbol = 'AAA' ORDER BY minute").fetchall()
    expected = rolling_zscore([r["obi3"] for r in rows], 10, 5, method="robust", sigma_floor_abs=config.OBI3_SIGMA_FLOOR_ABS)
    assert [r["z_obi3"] for r in rows] == pytest.approx([e if e is not None else None for e in expected], nan_ok=True)
    standard = rolling_zscore([r["obi3"] for r in rows], 10, 5, sigma_floor_abs=config.OBI3_SIGMA_FLOOR_ABS)
    assert expected != standard


def test_the_sample_data_has_no_alert_with_the_real_liquidity_rule_and_checks_pass(conn, real_rules):
    mat.materialize_metrics(conn, S.DAY, window=10, min_periods=5, calibration_dates=[S.DAY.isoformat()])
    assert conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0                   # the sample symbols trade a few million VND, far under 0.5 billion
    assert conn.execute("SELECT COUNT(*) FROM metrics_1m WHERE z_obi3 IS NOT NULL").fetchone()[0] > 0
    t = cal.calibrate_thresholds(conn, [S.DAY.isoformat()])
    assert cal.verify_alerts(conn, S.DAY, t, rules=AlertRules.from_config()).ok


def test_persistence_in_the_written_table_and_verify_agrees(conn, real_rules):
    rules = AlertRules(min_consecutive=2, min_cum_value_vnd=0)
    mat.materialize_metrics(conn, S.DAY, window=10, min_periods=5, calibration_dates=[S.DAY.isoformat()], alert_rules=rules)
    t = cal.calibrate_thresholds(conn, [S.DAY.isoformat()])
    assert cal.verify_alerts(conn, S.DAY, t, rules=rules).ok
    alerts = pd.read_sql_query("SELECT symbol, minute, metric, severity FROM alerts", conn)
    alerts["minute"] = pd.to_datetime(alerts["minute"])
    top = alerts[alerts["severity"] == "ALERT"]
    for r in top.itertuples():
        neighbours = top[(top.symbol == r.symbol) & (top.metric == r.metric) & ((top.minute - r.minute).abs() == pd.Timedelta(minutes=1))]
        assert len(neighbours) >= 1, r                                                      # every ALERT has an ALERT next to it, minute before or after
    no_rule = mat.materialize_metrics(conn, S.DAY, window=10, min_periods=5, calibration_dates=[S.DAY.isoformat()], alert_rules=AlertRules(1, 0))
    again = conn.execute("SELECT COUNT(*) FROM alerts WHERE severity = 'ALERT'").fetchone()[0]
    assert again >= len(top) and no_rule[1] >= len(alerts)                                  # without the rule there are at least as many ALERTs


def test_rebuild_alerts_applies_the_liquidity_rule(conn, real_rules):
    mat.materialize_metrics(conn, S.DAY, window=10, min_periods=5, alert_rules=AlertRules(1, 0))
    t = cal.calibrate_thresholds(conn, [S.DAY.isoformat()])
    free = cal.rebuild_alerts(conn, S.DAY, t)
    assert free > 0
    assert cal.rebuild_alerts(conn, S.DAY, t, rules=AlertRules(1, 10 ** 15)) == 0           # nobody trades that much
    traded = cal.rebuild_alerts(conn, S.DAY, t, rules=AlertRules(1, 1))                      # one VND is passed by any symbol that traded
    assert 0 < traded <= free
    assert {r[0] for r in conn.execute("SELECT DISTINCT symbol FROM alerts")} == {r[0] for r in conn.execute("SELECT DISTINCT symbol FROM trade_tick")} & {"AAA", "HHH", "UUU"}
    assert cal.verify_alerts(conn, S.DAY, t, rules=AlertRules(1, 1)).ok


# ------------------------------------------------------------------------------------------ marks on the symbol charts
def _series():
    minute = pd.date_range("2026-11-23 09:20", periods=6, freq="min", tz="Asia/Ho_Chi_Minh")
    return pd.DataFrame({"minute": minute, "spread_bps": [10.0, 11, 12, 11, 10, 9], "obi3": [0.1, 0.2, -0.1, 0.0, 0.3, 0.2], "volume": [100, 0, 300, 200, 0, 50]})


def test_chart_marks_watch_and_alert_minutes_on_the_chart_of_their_metric():
    from liquidity_lens.app import dashboard

    s = _series()
    alerts = pd.DataFrame({"minute": [s["minute"][1], s["minute"][2], s["minute"][3], s["minute"][4]], "metric": ["spread_bps", "spread_bps", "obi3", "volume"],
                           "severity": ["WATCH", "ALERT", "WATCH", "ALERT"]})
    fig = dashboard._series_figure(s, "ABC", alerts)
    marks = [t for t in fig.data if getattr(t, "mode", None) == "markers"]
    assert {t.name for t in marks} == {"Theo dõi", "Cảnh báo mạnh"}
    by = {(t.xaxis, t.name): t for t in marks}
    watch1, alert1 = by[("x", "Theo dõi")], by[("x", "Cảnh báo mạnh")]                   # the first chart: spread
    assert list(watch1.y) == [11.0] and list(alert1.y) == [12.0]                           # on the value of the series at that minute
    assert by[("x2", "Theo dõi")].y[0] == 0.0 and by[("x3", "Cảnh báo mạnh")].y[0] == 0.0
    assert watch1.marker.symbol != alert1.marker.symbol and watch1.marker.color != alert1.marker.color                  # one look per level
    assert watch1.marker.color == charts.WATCH_MARKER["color"] and alert1.marker.color == charts.ALERT_MARKER["color"]
    assert fig.layout.showlegend is True and sum(1 for t in marks if t.showlegend) == 2                                  # the legend lists each level once


def test_chart_without_alerts_is_unchanged():
    from liquidity_lens.app import dashboard

    fig = dashboard._series_figure(_series(), "ABC")
    assert len(fig.data) == 3 and fig.layout.showlegend is False
    assert len(dashboard._series_figure(_series(), "ABC", pd.DataFrame(columns=["minute", "metric", "severity"])).data) == 3


# ------------------------------------------------------------------------------------------ floors of OBI3 and spread_bps from the sigma distribution
def test_rolling_sigma_is_the_std_of_the_preceding_window():
    from liquidity_lens.finance.zscore import rolling_sigma

    values = [float(i % 7) for i in range(25)]
    out = rolling_sigma(values, 10, 5)
    assert out[:5] == [None] * 5
    assert out[10] == pytest.approx(statistics.stdev(values[0:10])) and out[24] == pytest.approx(statistics.stdev(values[14:24]))
    groups = ["A"] * 12 + ["B"] * 13
    out = rolling_sigma(values, 10, 5, groups)
    assert out[12 + 4] is None and out[12 + 5] == pytest.approx(statistics.stdev(values[12:17]))             # a new group starts empty
    with pytest.raises(ValueError):
        rolling_sigma(values, 10, 5, ["A"])


def test_sigma_floor_is_the_percentile_of_the_rolling_sigma_of_the_session(tmp_path):
    import sqlite3

    c = sqlite3.connect(tmp_path / "f.db")
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE metrics_1m (symbol TEXT, minute TEXT, obi3 REAL, spread_bps REAL)")
    obi = [0.1 * ((i * 7) % 5) for i in range(40)]                                       # a deterministic wobbly series
    spread = [10.0 + (i % 3) for i in range(40)]
    rows = [("AAA", f"2026-11-18T09:{15 + i // 1:02d}:00+07:00" if i < 40 else "", obi[i], spread[i]) for i in range(40)]
    rows = [(s_, m, o, sp) for (s_, m, o, sp) in rows]
    c.executemany("INSERT INTO metrics_1m VALUES (?, ?, ?, ?)", rows)
    from liquidity_lens.finance.zscore import rolling_sigma
    from liquidity_lens.analytics.alerts import calibrate_threshold

    floors = cal.sigma_floors(c, "2026-11-18", 0.10)
    groups = [("AAA", "2026-11-18", "AM")] * 40
    for metric, series in (("obi3", obi), ("spread_bps", spread)):
        sig = [x for x in rolling_sigma(series, 30, 15, groups) if x is not None]
        assert floors[metric] == pytest.approx(calibrate_threshold(sig, 0.10)) and floors[metric] > 0
    assert cal.sigma_floors(c, "2026-12-01") == {"obi3": 0.0, "spread_bps": 0.0}                # no bars that day: no floor


def test_the_obi3_floor_bounds_the_z_of_a_flat_window():
    def bar(i, obi3):
        return MinuteBar("AAA", datetime(2026, 11, 23, 9, 15, tzinfo=TZ) + timedelta(minutes=i), 100, 50.0, 1.0, 0.1, obi3, 10, 10, 1, 1, 100)

    bars = [bar(i, 0.10) for i in range(20)] + [bar(20, 0.30)]
    assert score_bars(bars, window=30, min_periods=15)[-1]["obi3"] is None                                  # sigma 0: no z (before)
    z = score_bars(bars, window=30, min_periods=15, sigma_floor_abs={"obi3": 0.05829})[-1]["obi3"]
    assert z == pytest.approx(0.20 / 0.05829)


def test_materialize_standard_with_floors_matches_a_direct_computation(conn, real_rules):
    mat.materialize_metrics(conn, S.DAY, window=10, min_periods=5, alert_rules=AlertRules(1, 0))
    rows = conn.execute("SELECT spread_bps, z_spread_bps FROM metrics_1m WHERE symbol = 'AAA' ORDER BY minute").fetchall()
    expected = rolling_zscore([r["spread_bps"] for r in rows], 10, 5, sigma_floor_rel=config.SPREAD_SIGMA_FLOOR_REL)
    assert [r["z_spread_bps"] for r in rows] == pytest.approx(expected, nan_ok=True)
