"""Relative sigma floor for the spread_bps z-score (design.md 2.1). All numbers are SYNTHETIC, not market data."""
import math
from datetime import date, datetime

import pytest

from liquidity_lens import config
from liquidity_lens.analytics import calibration as cal
from liquidity_lens.analytics.alerts import score_bars
from liquidity_lens.analytics.bars import MinuteBar
from liquidity_lens.analytics.materialize import materialize_metrics
from liquidity_lens.config import TZ
from liquidity_lens.data.store import init_db
from liquidity_lens.finance.zscore import rolling_zscore
from tests.fixtures import sample_db as S

FLAT = [10.0] * 20
D1 = "2026-11-18"


# ------------------------------------------------------------------------------------------ rolling_zscore
def test_config_floor_constant():
    assert config.SPREAD_SIGMA_FLOOR_REL == 0.10


def test_floor_default_is_off_and_keeps_the_old_behaviour():
    values = [1, 2, 3, 4, 5, 3, 1, 2]
    assert rolling_zscore(values, 4, 3) == rolling_zscore(values, 4, 3, sigma_floor_rel=0.0)
    assert rolling_zscore(FLAT + [12.0], 20, 15)[-1] is None            # flat window: sigma = 0, no z, as before


def test_flat_window_gets_a_z_from_the_relative_floor():
    out = rolling_zscore(FLAT + [12.0], 20, 15, sigma_floor_rel=0.10)
    assert out[-1] == pytest.approx((12.0 - 10.0) / (0.10 * 10.0))      # sigma_eff = 10% of the mean = 1.0 -> z = 2.0
    assert out[:15] == [None] * 15                                      # min_periods still applies
    assert out[15] == pytest.approx(0.0)                                # equal to the mean: z = 0, defined (was None)


def test_near_flat_window_is_bounded_by_the_floor():
    # like a real case with z = 2062: sigma about 0.05% of the mean; with a 10% floor z is about 10
    window = [26.42 + (0.01 if i % 2 else -0.01) for i in range(30)]
    plain = rolling_zscore(window + [52.77], 30, 15)[-1]
    floored = rolling_zscore(window + [52.77], 30, 15, sigma_floor_rel=0.10)[-1]
    assert plain > 1000
    assert floored == pytest.approx((52.77 - 26.42) / (0.10 * 26.42), rel=1e-3) and 9 < floored < 11


def test_normal_window_is_not_affected_by_the_floor():
    window = [8.0, 12.0, 9.0, 11.0, 10.0, 13.0, 7.0, 10.0, 9.5, 10.5, 11.5, 8.5, 12.5, 7.5, 10.0, 9.0]  # sd >> 10% of mean
    plain = rolling_zscore(window + [20.0], 16, 15)[-1]
    assert rolling_zscore(window + [20.0], 16, 15, sigma_floor_rel=0.10)[-1] == pytest.approx(plain)


def test_zero_mean_with_zero_sigma_has_no_z_and_tiny_mean_stays_finite():
    assert rolling_zscore([0.0] * 20 + [1.0], 20, 15, sigma_floor_rel=0.10)[-1] is None   # 10% of 0 = 0: still undefined
    tiny = rolling_zscore([1e-9] * 20 + [2e-9], 20, 15, sigma_floor_rel=0.10)[-1]
    assert tiny is not None and math.isfinite(tiny) and tiny == pytest.approx(10.0)


def test_floor_uses_the_absolute_value_of_the_mean():
    out = rolling_zscore([-10.0] * 20 + [-8.0], 20, 15, sigma_floor_rel=0.10)[-1]
    assert out == pytest.approx(2.0)                                    # (-8 - -10) / (0.10 * |-10|)


def test_floor_respects_groups():
    values = FLAT + [12.0] + [5.0] * 20 + [6.0]
    groups = ["A"] * 21 + ["B"] * 21
    out = rolling_zscore(values, 20, 15, groups=groups, sigma_floor_rel=0.10)
    assert out[20] == pytest.approx(2.0) and out[41] == pytest.approx(2.0)   # B uses its own mean 5.0: (6-5)/0.5


def test_negative_floor_is_rejected():
    with pytest.raises(ValueError):
        rolling_zscore(FLAT, 20, 15, sigma_floor_rel=-0.1)


# ------------------------------------------------------------------------------------------ score_bars: only named metrics
def _bar(i, spread, obi3=0.3, volume=100):
    return MinuteBar("SSI", datetime(2026, 7, 29, 10, i, tzinfo=TZ), 50, spread, 1.0, 0.1, obi3, 100, 100, 1, 1, volume)


def test_score_bars_floor_applies_only_to_the_metrics_named_in_the_mapping():
    bars = [_bar(i, 10.0) for i in range(20)] + [_bar(20, 12.0, obi3=0.6, volume=500)]
    assert score_bars(bars, window=20, min_periods=15)[-1] == {"obi3": None, "spread_bps": None, "volume": None}
    floored = score_bars(bars, window=20, min_periods=15, sigma_floor_rel={"spread_bps": 0.10})[-1]
    assert floored["spread_bps"] == pytest.approx(2.0)
    assert floored["obi3"] is None and floored["volume"] is None       # OBI3 and volume keep the old behaviour


def test_score_bars_without_floor_mapping_is_unchanged():
    bars = [_bar(i, 10.0 + (i % 3), obi3=0.1 * (i % 4), volume=100 + 10 * i) for i in range(25)]
    assert score_bars(bars, window=20, min_periods=15) == score_bars(bars, window=20, min_periods=15, sigma_floor_rel=None)


# ------------------------------------------------------------------------------------------ sensitivity table
def _metrics_row(symbol, minute, spread):
    return {"symbol": symbol, "minute": minute, "spread_bps": spread, "obi3": 0.1, "volume": 100,
            "z_obi3": None, "z_spread_bps": None, "z_volume": None, "n_obs": 20}


def _spread_rows(day, symbol="AAA", flat=30, jump=12.0):
    vals = [10.0] * flat + [jump, 10.0, 10.0]
    return [_metrics_row(symbol, f"{day}T{9 + i // 60:02d}:{i % 60:02d}:00+07:00", v) for i, v in enumerate(vals)]


def _db(tmp_path, rows):
    conn = init_db(tmp_path / "f.db")
    cols = list(rows[0])
    with conn:
        conn.executemany(f"INSERT INTO metrics_1m ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})", rows)
    return conn


def test_spread_z_series_applies_the_floor(tmp_path):
    conn = _db(tmp_path, _spread_rows(D1))
    plain = {m[11:16]: z for _, m, z in cal.spread_z_series(conn, [D1], floor=0.0, window=30, min_periods=15)}
    assert plain["09:20"] is None and plain["09:30"] is None            # flat windows (sigma = 0): no z without the floor
    by_minute = {m[11:16]: z for _, m, z in cal.spread_z_series(conn, [D1], floor=0.10, window=30, min_periods=15)}
    assert by_minute["09:30"] == pytest.approx(2.0)                     # jump 12 vs flat 10: (12 - 10) / (0.10 * 10)
    assert by_minute["09:20"] == pytest.approx(0.0)                     # flat bar: z = 0, defined (blind spot closed)


def test_spread_sensitivity_rows(tmp_path):
    conn = _db(tmp_path, _spread_rows(D1) + _spread_rows(D1, "BBB", jump=15.0))
    rows = cal.spread_sensitivity(conn, [D1], [D1], floors=(0.0, 0.05, 0.10), window=30, min_periods=15)
    assert [r.floor for r in rows] == [0.0, 0.05, 0.10]
    r0, r5, r10 = rows
    assert r0.n_obs < r5.n_obs == r10.n_obs                             # a floor makes flat windows measurable
    assert r5.watch > 0 and r5.alert >= r5.watch and r10.alert >= r10.watch
    assert r10.n_bars_flagged <= r10.n_alerts and r10.n_episodes <= r10.n_alerts and r10.n_alert_level <= r10.n_alerts
    assert r10.max_abs_z < r5.max_abs_z                                 # a bigger floor bounds z more tightly


def test_spread_sensitivity_text_lists_both_floors():
    rows = [cal.SensitivityRow(f, 2.0, 5.0, 100, 5, 1, 4, 5, 9.9) for f in (0.05, 0.10)]
    text = cal.format_sensitivity(rows, D1)
    assert "5%" in text and "10%" in text and "spread_bps" in text and D1 in text


# ------------------------------------------------------------------------------------------ materialize
def test_materialize_applies_the_floor_only_to_spread(tmp_path):
    path = S.build_sample_db(tmp_path / "s.db")        # SAMPLE DATA: constant prices, so spread_bps is flat in every window
    c = init_db(path)
    n_default = c.execute("SELECT COUNT(z_spread_bps) FROM metrics_1m").fetchone()[0]
    materialize_metrics(c, S.DAY, window=10, min_periods=5, spread_sigma_floor_rel=0.0)
    n_off = c.execute("SELECT COUNT(z_spread_bps) FROM metrics_1m").fetchone()[0]
    n_obi = c.execute("SELECT COUNT(z_obi3) FROM metrics_1m").fetchone()[0]
    materialize_metrics(c, S.DAY, window=10, min_periods=5, spread_sigma_floor_rel=0.10)
    n_on = c.execute("SELECT COUNT(z_spread_bps) FROM metrics_1m").fetchone()[0]
    assert n_off == 0 and n_on > 0                      # flat spread: no z before, z after
    assert n_default == n_on                            # the default is config.SPREAD_SIGMA_FLOOR_REL
    assert c.execute("SELECT COUNT(z_obi3) FROM metrics_1m").fetchone()[0] == n_obi      # OBI3 not touched by the floor
    total, distinct = c.execute("SELECT COUNT(*), COUNT(DISTINCT symbol || minute) FROM metrics_1m").fetchone()
    assert total == distinct                            # re-running the same day does not duplicate rows
    c.close()


# ------------------------------------------------------------------------------------------ degenerate calibration
def test_all_zero_z_gives_no_threshold_instead_of_a_zero_threshold(tmp_path):
    rows = [_metrics_row("AAA", f"{D1}T09:{i:02d}:00+07:00", 10.0) for i in range(40)]
    for r in rows:
        r["z_spread_bps"] = 0.0                     # a flat spread with the floor gives z = 0 everywhere
        r["z_obi3"] = float(rows.index(r) % 7 - 3)  # a healthy metric next to it
    conn = _db(tmp_path, rows)
    t = cal.calibrate_thresholds(conn, [D1])
    assert "spread_bps" not in t.by_metric           # p95 = p99 = 0 would flag every bar; no threshold means no alerts
    assert "obi3" in t.by_metric and t.by_metric["obi3"].watch > 0


def test_sensitivity_heading_is_vietnamese_but_numbers_and_columns_are_unchanged():
    from liquidity_lens.analytics import calibration as cal2
    rows = [cal2.SensitivityRow(f, 2.17, 5.29, 46034, 2302, 461, 1139, 6133, 78.6) for f in (0.0, 0.10)]
    text = cal2.format_sensitivity(rows, "2026-11-18")
    first, header, *body = text.splitlines()
    assert first.startswith("Độ nhạy sàn σ của spread_bps") and "đang áp dụng: 10%" in first and "2026-11-18" in first
    assert "sensitivity" not in first.lower() and "evaluated" not in first
    for col in ("floor", "WATCH", "ALERT", "n z-scores", "spread alerts", "ALERT-level", "episodes", "bars flagged (any metric)", "max |z|"):
        assert col in header                                                    # column names are kept as they were
    assert "10% *" in text and "46034" in text and "2302" in text and "78.6" in text      # numbers and the applied mark are kept
