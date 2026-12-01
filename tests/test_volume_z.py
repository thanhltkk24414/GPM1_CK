"""z of volume only when the window has enough bars with trades (config.VOLUME_MIN_NONZERO_BARS).

Why: the volume series is sparse (44% of bars have volume 0 on 2026-11-18), so the window std is small because the window is almost all
zeros, not because the mean is large, and a single small trade gives a huge z (max |z| 1,270, 22 bars above 100). A relative sigma floor does
not help (the mean is small too). All data below is SAMPLE data built for the tests, not market data.
"""
import pytest

from liquidity_lens import config
from liquidity_lens.analytics import calibration as cal
from liquidity_lens.analytics.alerts import score_bars
from liquidity_lens.data.store import init_db
from liquidity_lens.finance.zscore import rolling_zscore


def _window(k, n=15):
    """n prior values, k of them non-zero (2.0 / 3.0 alternating), the rest 0."""
    return [2.0 if i % 2 == 0 else 3.0 for i in range(k)] + [0.0] * (n - k)


def test_constant_default_is_8():
    assert config.VOLUME_MIN_NONZERO_BARS == 8


def test_default_rule_is_unchanged():
    values = _window(2) + [10.0]
    assert rolling_zscore(values, 30, 15)[-1] == rolling_zscore(values, 30, 15, min_nonzero=0)[-1]
    assert rolling_zscore(values, 30, 15)[-1] is not None                       # old rule: a z of a window with only 2 trades


def test_all_zero_window_has_no_z():
    assert rolling_zscore([0.0] * 15 + [4.0], 30, 15, min_nonzero=5)[-1] is None


def test_exactly_n_minus_1_and_n_bars_with_trades():
    n = 5
    assert rolling_zscore(_window(n - 1) + [10.0], 30, 15, min_nonzero=n)[-1] is None
    z = rolling_zscore(_window(n) + [10.0], 30, 15, min_nonzero=n)[-1]
    assert z is not None and z == rolling_zscore(_window(n) + [10.0], 30, 15)[-1]    # same value as the old rule, not a different formula


def test_a_normal_window_is_unchanged():
    values = [float(v) for v in (5, 7, 6, 8, 5, 9, 6, 7, 8, 5, 6, 7, 9, 8, 6, 30)]
    assert rolling_zscore(values, 30, 15, min_nonzero=5) == rolling_zscore(values, 30, 15)


def test_the_count_is_over_the_window_of_30_bars_not_over_the_whole_day():
    values = [2.0, 3.0, 2.0, 3.0, 2.0] + [0.0] * 26 + [10.0]                   # at the last bar the window holds bars 1..30: 4 non-zero
    assert rolling_zscore(values, 30, 15, min_nonzero=4)[-1] is not None
    assert rolling_zscore(values, 30, 15, min_nonzero=5)[-1] is None


def test_groups_are_counted_separately_and_none_values_are_skipped():
    values = _window(5) + [None] + [10.0] + _window(2) + [10.0]
    groups = ["A"] * 17 + ["B"] * 16
    out = rolling_zscore(values, 30, 15, groups, min_nonzero=5)
    assert out[16] is not None                                                  # group A: 5 trades in the window
    assert out[-1] is None                                                      # group B has 2 and fewer than 15 values besides


def test_negative_min_nonzero_is_refused():
    with pytest.raises(ValueError):
        rolling_zscore([1.0, 2.0], 30, 15, min_nonzero=-1)


def test_only_volume_can_be_given_the_rule_in_score_bars():
    from datetime import datetime
    from liquidity_lens.analytics.bars import MinuteBar
    import inspect
    params = inspect.signature(score_bars).parameters
    assert "volume_min_nonzero" in params and params["volume_min_nonzero"].default == 0      # off unless asked: stored data is unchanged
    fields = {f for f in MinuteBar.__dataclass_fields__}
    assert {"obi3", "spread_bps", "volume", "symbol", "minute"} <= fields


# ------------------------------------------------------------------------------------------ sensitivity on stored bars
D1, D2 = "2026-11-18", "2026-11-19"


def _db(tmp_path):
    conn = init_db(tmp_path / "v.db")
    with conn:
        for day, shift in ((D1, 0), (D2, 1)):
            for s in range(6):
                for i in range(60):                                              # 09:00-09:59, volume mostly 0 with sparse trades
                    traded = ((i + s + shift) % 5 == 0) if i < 30 else ((i + s + shift) % 5 != 0)     # sparse first half, dense second half
                    vol = (3 + (i * 3 + s + shift) % 4) if traded else 0
                    if i == 50 and s == 0:
                        vol = 500
                    conn.execute("INSERT INTO metrics_1m (symbol, minute, volume) VALUES (?, ?, ?)",
                                 (f"S{s}", f"{day}T09:{i:02d}:00+07:00", vol))
    return conn


def test_volume_z_series_with_a_larger_n_has_fewer_z_and_a_smaller_or_equal_max(tmp_path):
    conn = _db(tmp_path)
    base = [z for _, _, z in cal.volume_z_series(conn, [D1], 0) if z is not None]
    strict = [z for _, _, z in cal.volume_z_series(conn, [D1], 8) if z is not None]
    assert len(strict) < len(base) and max(abs(z) for z in strict) <= max(abs(z) for z in base)


def test_volume_sensitivity_rows(tmp_path):
    conn = _db(tmp_path)
    rows = cal.volume_sensitivity(conn, [D1], [D1, D2], ns=(0, 3, 5, 8))
    assert [(r.n, r.day) for r in rows] == [(n, d) for n in (0, 3, 5, 8) for d in (D1, D2)]
    for r in rows:
        assert r.bars_with_z > 0 and r.n_watch >= r.n_alert >= 0 and r.rate == pytest.approx(r.n_watch / r.bars_with_z)
        assert r.sample == ("in-sample" if r.day == D1 else "out-of-sample")
        assert r.episodes <= r.n_watch
    by = {(r.n, r.day): r for r in rows}
    assert by[(5, D1)].bars_with_z <= by[(3, D1)].bars_with_z <= by[(0, D1)].bars_with_z       # a stricter N never adds z
    z5 = sorted(abs(z) for _, _, z in cal.volume_z_series(conn, [D1], 5) if z is not None)
    assert by[(5, D1)].watch == pytest.approx(cal.calibrate_threshold(z5, config.ALERT_WATCH_PERCENTILE))   # thresholds recalibrated for each N
    assert by[(5, D1)].alert == pytest.approx(cal.calibrate_threshold(z5, config.ALERT_ALERT_PERCENTILE))
    assert by[(5, D1)].max_abs_z == pytest.approx(max(z5))


def test_format_volume_sensitivity_has_a_row_per_n_and_the_caveat(tmp_path):
    conn = _db(tmp_path)
    text = cal.format_volume_sensitivity(cal.volume_sensitivity(conn, [D1], [D1, D2], ns=(0, 3, 5)), [D1])
    for needle in ("N", "in-sample", "out-of-sample", "WATCH", "ALERT", "chưa áp dụng", "VOLUME_MIN_NONZERO_BARS"):
        assert needle in text, needle


# ------------------------------------------------------------------------------------------ wired into materialize (N = 8)
def _materialize_db(tmp_path, trade_minutes):
    """SAMPLE DATA: one symbol, a quote every minute 09:20-09:49 (LO), trades of varying size in `trade_minutes`."""
    import copy
    from datetime import date, datetime
    from liquidity_lens.collector.pipeline import Pipeline
    from tests.fixtures.ssi_doc_samples import MARKET_FLAG, MARKET_REF, QUOTE, TRADE, TZ
    conn = init_db(tmp_path / "m.db")
    p = Pipeline(conn)
    rec = lambda h, m, s: datetime(2026, 7, 29, h, m, s, 500000, tzinfo=TZ)
    p.handle("market_ref", MARKET_REF, rec(9, 0, 0))
    f = copy.deepcopy(MARKET_FLAG)
    f["t"], f["f"] = "2026/07/29 09:15:00", "LO"
    p.handle("market_flag", f, rec(9, 15, 0))
    for i in range(30):
        q = copy.deepcopy(QUOTE)
        q["t"] = f"2026/07/29 09:{20 + i:02d}:10"
        q["bids"][0][1] = str(3000 + 100 * (i % 4))
        p.handle("quote", q, rec(9, 20 + i, 10))
    total = 0
    for j, i in enumerate(trade_minutes):
        t = copy.deepcopy(TRADE)
        t["t"] = f"2026/07/29 09:{20 + i:02d}:20"
        t["q"] = str(100 * (1 + j % 3))
        total += int(t["q"])
        t["v"] = str(total)
        p.handle("trade", t, rec(9, 20 + i, 20))
    return conn, date(2026, 7, 29)


def _z_volume(conn):
    return [r[0] for r in conn.execute("SELECT z_volume FROM metrics_1m ORDER BY minute")]


def test_materialize_default_is_the_config_constant_and_it_is_8():
    import inspect
    from liquidity_lens.analytics.materialize import materialize_metrics
    assert config.VOLUME_MIN_NONZERO_BARS == 8
    assert inspect.signature(materialize_metrics).parameters["volume_min_nonzero"].default == config.VOLUME_MIN_NONZERO_BARS


def test_materialize_gives_no_volume_z_when_the_window_has_fewer_than_8_traded_bars(tmp_path):
    from liquidity_lens.analytics.materialize import materialize_metrics
    conn, day = _materialize_db(tmp_path, trade_minutes=[2, 5, 8, 11, 12, 13, 20, 29])        # 6 traded bars before minute 20: below 8
    materialize_metrics(conn, day, window=10, min_periods=5)
    sparse = _z_volume(conn)
    materialize_metrics(conn, day, window=10, min_periods=5, volume_min_nonzero=0)            # the old rule
    old = _z_volume(conn)
    assert sum(z is not None for z in old) > sum(z is not None for z in sparse)
    assert sparse[20] is None and old[20] is not None


def test_materialize_keeps_volume_z_when_the_window_is_dense_and_never_touches_the_other_metrics(tmp_path):
    from liquidity_lens.analytics.materialize import materialize_metrics
    conn, day = _materialize_db(tmp_path, trade_minutes=list(range(0, 26)))                       # 26 traded bars in a row
    materialize_metrics(conn, day, window=10, min_periods=5)
    new = conn.execute("SELECT z_obi3, z_spread_bps, z_volume FROM metrics_1m ORDER BY minute").fetchall()
    materialize_metrics(conn, day, window=10, min_periods=5, volume_min_nonzero=0)
    old = conn.execute("SELECT z_obi3, z_spread_bps, z_volume FROM metrics_1m ORDER BY minute").fetchall()
    assert [tuple(r)[:2] for r in new] == [tuple(r)[:2] for r in old]                         # OBI3 and spread_bps unchanged
    assert new[25][2] is not None and new[25][2] == old[25][2]                                 # a dense window gives the same z as before
