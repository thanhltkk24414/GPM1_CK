"""Spread_bps divisor floor in price steps: sigma_eff = max(sigma, 10% |mean|, k x tick_bps), tick_bps = tick_size(mid, board) / mid x 10^4 of the bar itself.
Hand-made series and the SAMPLE database only."""
from datetime import datetime, timedelta

import pytest

from liquidity_lens import config
from liquidity_lens.analytics import materialize as mat
from liquidity_lens.analytics.alerts import AlertRules, score_bars
from liquidity_lens.analytics.bars import MinuteBar, to_minute_bars
from liquidity_lens.finance import metrics
from liquidity_lens.finance.orderbook import BookSnapshot, Level
from liquidity_lens.finance.zscore import rolling_zscore
from tests.fixtures import sample_db as S

TZ = config.TZ
TICK_BPS = 30.0            # a step is 30 bps of the mid price in these hand-made series


def _z(values, k, **kw):
    return rolling_zscore(values, 30, 15, sigma_floor_rel=0.10, sigma_floor_abs_seq=[k * TICK_BPS] * len(values), **kw)[-1]


def test_a_spread_that_widens_by_one_tick_after_a_flat_stretch_has_z_of_at_most_one():
    flat = [30.0] * 20                                   # one tick wide, always the same: sigma = 0
    z = _z(flat + [60.0], 1.0)                           # now two ticks wide
    assert z == pytest.approx(1.0) and abs(z) <= 1.0
    assert rolling_zscore(flat + [60.0], 30, 15, sigma_floor_rel=0.10)[-1] == pytest.approx(10.0)       # with the relative floor only: (60 - 30) / 3 = 10


def test_a_widening_of_five_ticks_has_z_of_about_five():
    flat = [30.0] * 20
    assert _z(flat + [180.0], 1.0) == pytest.approx(5.0)                                                   # 1 tick -> 6 ticks wide: five more steps
    assert _z(flat + [180.0], 0.5) == pytest.approx(10.0) and _z(flat + [180.0], 2.0) == pytest.approx(2.5)  # k scales the divisor


def test_the_floor_is_per_bar_and_never_lowers_the_divisor():
    values = [30.0] * 20 + [60.0, 60.0]
    floors = [None] * 20 + [30.0, 6.0]                                                        # the bar's own tick: a bar without a tick (None) uses the other floors
    out = rolling_zscore(values, 30, 15, sigma_floor_rel=0.10, sigma_floor_abs_seq=floors)
    assert out[20] == pytest.approx(1.0)
    assert out[21] == pytest.approx((60 - statistics_mean(values[:21])) / max(statistics_pstdev(values[:21]), 0.10 * statistics_mean(values[:21]), 6.0))
    with pytest.raises(ValueError):
        rolling_zscore(values, 30, 15, sigma_floor_abs_seq=[1.0])


def statistics_mean(v):
    import statistics
    return statistics.fmean(v)


def statistics_pstdev(v):
    import statistics
    return statistics.stdev(v)


def _bars(spreads, tick_bps):
    t0 = datetime(2026, 11, 23, 9, 15, tzinfo=TZ)
    return [MinuteBar("AAA", t0 + timedelta(minutes=i), 100, s, 1.0, 0.1, 0.1, 10, 10, 1, 1, 100, tick_bps=tb) for i, (s, tb) in enumerate(zip(spreads, tick_bps))]


def test_score_bars_passes_the_per_bar_floor_to_the_named_metric_only():
    bars = _bars([30.0] * 20 + [60.0], [30.0] * 21)
    seq = {"spread_bps": [30.0] * 21}
    z = score_bars(bars, window=30, min_periods=15, sigma_floor_rel={"spread_bps": 0.10}, sigma_floor_abs_seq=seq)[-1]
    assert z["spread_bps"] == pytest.approx(1.0)
    assert score_bars(bars, window=30, min_periods=15, sigma_floor_rel={"spread_bps": 0.10})[-1]["spread_bps"] == pytest.approx(10.0)


def test_a_minute_bar_carries_the_tick_of_the_mid_in_bps():
    book = BookSnapshot("AAA", datetime(2026, 11, 23, 9, 30, 5, tzinfo=TZ), (Level(20_000, 1000),), (Level(20_050, 1000),))
    f = lambda symbol, price: metrics.tick_size(price, {"AAA": "HOSE"}.get(symbol), symbol)  # noqa: E731
    bar = to_minute_bars([(book, "LO")], [], tick_for=f)[0]
    assert bar.tick_bps == pytest.approx(50 / 20_025 * 10_000)                                     # tick 50 at the mid 20,025
    assert to_minute_bars([(book, "LO")], [])[0].tick_bps is None                                  # no tick table: no floor


def test_config_has_k_and_materialize_uses_the_floor_in_ticks(monkeypatch):
    import sqlite3
    import tempfile

    seen = {}
    real = mat.score_bars

    def spy(bars, **kw):
        seen["seq"] = kw.get("sigma_floor_abs_seq")
        seen["bars"] = bars
        return real(bars, **kw)

    monkeypatch.setattr(mat, "score_bars", spy)
    monkeypatch.setattr(config, "SPREAD_SIGMA_FLOOR_TICKS", 2.0)
    conn = sqlite3.connect(S.build_sample_db(tempfile.mkdtemp() + "/s.db"))
    conn.row_factory = sqlite3.Row
    mat.materialize_metrics(conn, S.DAY, window=10, min_periods=5, alert_rules=AlertRules(1, 0))
    seq, bars = seen["seq"]["spread_bps"], seen["bars"]
    assert len(seq) == len(bars) and all(s == pytest.approx(2.0 * b.tick_bps) for s, b in zip(seq, bars) if b.tick_bps)
    assert any(b.symbol == "AAA" and b.tick_bps for b in bars)
    conn.close()


def test_the_p10_floor_of_the_spread_is_replaced_by_the_floor_in_ticks():
    text = open(config.__file__, encoding="utf-8").read()
    assert "SPREAD_SIGMA_FLOOR_TICKS = 1.0" in text and "SPREAD_SIGMA_FLOOR_ABS_BPS = 0.0" in text and "OBI3_SIGMA_FLOOR_ABS = 0.05829" in text
