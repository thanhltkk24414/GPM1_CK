"""Alert thresholds from percentiles of the empirical |z| distribution (docs/design.md section 2).

Flow (scripts/materialize.py): materialize_metrics writes metrics_1m with the z-scores -> calibrate_thresholds reads |z|
of the calibration sessions -> rebuild_alerts rewrites the day's alerts with the per-metric thresholds. The z-score
formula (analytics/alerts.score_bars, finance/zscore.py) is not touched.

Calibrating and evaluating on the same data always gives the target rate by construction (the p99 of a sample exceeds
the p99 for 1% of that sample). So the rates are reported with an in_sample flag, and thresholds are PROVISIONAL until
config.THRESHOLD_FINAL_MIN_SESSIONS calibration sessions exist. An alert is a statistical anomaly of a descriptive
indicator, not a price forecast and not evidence of manipulation.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterable, Sequence

from liquidity_lens import config
from liquidity_lens.analytics.alerts import METRICS, calibrate_threshold, detect_alerts

_Z_COLUMN = {"obi3": "z_obi3", "spread_bps": "z_spread_bps", "volume": "z_volume"}
PROVISIONAL_LABEL = "ngưỡng tạm thời, hiệu chỉnh trong mẫu"


@dataclass(frozen=True)
class MetricThreshold:
    metric: str
    watch: float
    alert: float
    n_obs: int            # number of non-null z-scores the percentiles were computed from


@dataclass(frozen=True)
class Thresholds:
    by_metric: dict[str, MetricThreshold]
    dates: tuple[str, ...]            # calibration sessions that actually had z-scores
    watch_percentile: float
    alert_percentile: float
    provisional: bool

    @property
    def watch(self) -> dict[str, float]:
        return {m: t.watch for m, t in self.by_metric.items()}

    @property
    def alert(self) -> dict[str, float]:
        return {m: t.alert for m, t in self.by_metric.items()}


def _z_values(conn: sqlite3.Connection, day: str, metric: str) -> list[float]:
    col = _Z_COLUMN[metric]
    return [abs(r[0]) for r in conn.execute(f"SELECT {col} FROM metrics_1m WHERE minute LIKE ? AND {col} IS NOT NULL",
                                            (day + "%",))]


def calibrate_thresholds(
    conn: sqlite3.Connection,
    dates: Sequence[str],
    watch_percentile: float = config.ALERT_WATCH_PERCENTILE,
    alert_percentile: float = config.ALERT_ALERT_PERCENTILE,
) -> Thresholds:
    """Per-metric WATCH/ALERT thresholds = percentiles of |z| pooled over `dates` (ISO strings, read from metrics_1m).

    A metric with no z-score on those dates gets no threshold. `dates` in the result are the ones that had at least one
    z-score; `provisional` is True while fewer than config.THRESHOLD_FINAL_MIN_SESSIONS of them exist."""
    if not 0 < watch_percentile < alert_percentile < 1:
        raise ValueError("percentiles must satisfy 0 < watch < alert < 1")
    used: list[str] = []
    pooled: dict[str, list[float]] = {m: [] for m in METRICS}
    for day in dates:
        had = False
        for m in METRICS:
            vals = _z_values(conn, day, m)
            pooled[m] += vals
            had = had or bool(vals)
        if had:
            used.append(day)
    by_metric = {
        m: MetricThreshold(m, calibrate_threshold(v, watch_percentile), calibrate_threshold(v, alert_percentile), len(v))
        for m, v in pooled.items() if v
    }
    return Thresholds(by_metric, tuple(used), watch_percentile, alert_percentile,
                      provisional=len(used) < config.THRESHOLD_FINAL_MIN_SESSIONS)


def rebuild_alerts(
    conn: sqlite3.Connection, trading_date: date, thresholds: Thresholds, symbols: Sequence[str] | None = None
) -> int:
    """Rewrite the alerts of one day (and of `symbols`, if given) from the z-scores stored in metrics_1m, with the
    per-metric thresholds. One transaction; idempotent; other days are untouched. Returns the number of alerts.
    Raises ValueError, leaving the existing alerts as they are, when there are no thresholds at all."""
    if not thresholds.by_metric:
        raise ValueError("no thresholds: no calibration session has z-scores, existing alerts are left unchanged")
    day = trading_date.isoformat()
    sym_clause, sym_args = "", ()
    if symbols:
        sym_clause = f" AND symbol IN ({','.join('?' * len(symbols))})"
        sym_args = tuple(symbols)
    rows = conn.execute(
        "SELECT symbol, minute, obi3, spread_bps, volume, z_obi3, z_spread_bps, z_volume FROM metrics_1m "
        f"WHERE minute LIKE ?{sym_clause} ORDER BY minute, symbol", (day + "%", *sym_args),
    ).fetchall()
    out = []
    for r in rows:
        values = {"obi3": r["obi3"], "spread_bps": r["spread_bps"], "volume": r["volume"]}
        z = {m: r[_Z_COLUMN[m]] for m in METRICS if m in thresholds.by_metric}
        minute = datetime.fromisoformat(r["minute"])
        for a in detect_alerts(r["symbol"], minute, values, z, thresholds.watch, thresholds.alert):
            out.append({"symbol": a.symbol, "minute": r["minute"], "metric": a.metric, "value": a.value, "z": a.z,
                        "severity": a.severity, "message": a.message})
    with conn:
        conn.execute(f"DELETE FROM alerts WHERE minute LIKE ?{sym_clause}", (day + "%", *sym_args))
        if out:
            cols = list(out[0])
            conn.executemany(f"INSERT INTO alerts ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})", out)
    return len(out)


@dataclass(frozen=True)
class AlertRate:
    day: str
    metric: str
    in_sample: bool         # the day is one of the calibration sessions: the rate is then ~5% / ~1% by construction
    n_obs: int
    n_watch_or_more: int    # |z| >= watch (includes ALERT)
    n_alert: int            # |z| >= alert

    @property
    def rate_watch(self) -> float:
        return self.n_watch_or_more / self.n_obs if self.n_obs else float("nan")

    @property
    def rate_alert(self) -> float:
        return self.n_alert / self.n_obs if self.n_obs else float("nan")


def alert_rates(conn: sqlite3.Connection, days: Iterable[str], thresholds: Thresholds) -> list[AlertRate]:
    """Share of bars with a z-score that reach each threshold, per day and metric."""
    out = []
    for day in days:
        for m, t in thresholds.by_metric.items():
            v = _z_values(conn, day, m)
            out.append(AlertRate(day, m, day in thresholds.dates, len(v),
                                 sum(1 for x in v if x >= t.watch), sum(1 for x in v if x >= t.alert)))
    return out


def count_episodes(alerts: Iterable[tuple[str, str, str]], gap_minutes: int = 5) -> int:
    """Number of episodes: alerts of the same (symbol, metric) at most `gap_minutes` apart count as one.
    `alerts` are (symbol, metric, minute ISO string) tuples. Measurement only; the alerts table is not changed."""
    last: dict[tuple[str, str], datetime] = {}
    episodes = 0
    for symbol, metric, minute in sorted(alerts, key=lambda a: (a[0], a[1], datetime.fromisoformat(a[2]))):
        t = datetime.fromisoformat(minute)
        prev = last.get((symbol, metric))
        if prev is None or (t - prev).total_seconds() > gap_minutes * 60:
            episodes += 1
        last[(symbol, metric)] = t
    return episodes


def format_thresholds(thresholds: Thresholds, rates: Sequence[AlertRate]) -> str:
    """Plain-text block for the materialize report."""
    pw, pa = round(thresholds.watch_percentile * 100), round(thresholds.alert_percentile * 100)
    lines = [f"Alert thresholds: percentiles of |z| per metric, pooled over the three boards "
             f"(WATCH = p{pw}, ALERT = p{pa})"]
    if thresholds.provisional:
        lines.append(f"  [{PROVISIONAL_LABEL}] calibrated on {len(thresholds.dates)} session(s) "
                     f"({', '.join(thresholds.dates) or 'none'}); final from {config.THRESHOLD_FINAL_MIN_SESSIONS} sessions")
    else:
        lines.append(f"  calibrated on {len(thresholds.dates)} sessions ({', '.join(thresholds.dates)})")
    lines.append(f"  {'metric':<12}{'WATCH':>9}{'ALERT':>9}{'n z-scores':>12}")
    for m in METRICS:
        t = thresholds.by_metric.get(m)
        lines.append(f"  {m:<12}{t.watch:>9.3f}{t.alert:>9.3f}{t.n_obs:>12}" if t else f"  {m:<12}{'(no z-scores)':>30}")
    if rates:
        lines.append("  Share of bars reaching each threshold (in-sample rows equal the target by construction; only "
                     "out-of-sample rows test the threshold):")
        lines.append(f"  {'day':<12}{'metric':<12}{'sample':<14}{'n':>8}{'>= WATCH':>10}{'>= ALERT':>10}")
        for r in rates:
            lines.append(f"  {r.day:<12}{r.metric:<12}{'in-sample' if r.in_sample else 'out-of-sample':<14}{r.n_obs:>8}"
                         f"{r.rate_watch:>10.2%}{r.rate_alert:>10.2%}")
    lines.append("  Cảnh báo là bất thường thống kê của chỉ báo mô tả: không dự báo giá, không phải bằng chứng về hành vi "
                 "của nhà đầu tư, không phải khuyến nghị mua bán.")
    return "\n".join(lines)
