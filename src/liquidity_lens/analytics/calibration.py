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
from liquidity_lens.analytics.alerts import METRICS, AlertRules, CumValue, calibrate_threshold, detect_alerts, finalize_alerts
from liquidity_lens.finance.zscore import rolling_zscore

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
    override: "dict[str, dict[str, Sequence[float]]] | None" = None,
) -> Thresholds:
    """Per-metric WATCH/ALERT thresholds = percentiles of |z| pooled over `dates` (ISO strings, read from metrics_1m).

    A metric with no z-score on those dates, or whose WATCH percentile is 0 (nearly every z is exactly 0, which would flag
    every bar), gets no threshold. `dates` in the result are the ones that had at least one
    z-score; `provisional` is True while fewer than config.THRESHOLD_FINAL_MIN_SESSIONS of them exist.

    `override` ({day: {metric: [|z|, ...]}}) replaces what is stored in metrics_1m for that day: materialize uses it to calibrate with the
    z-scores it is ABOUT to write, so the day can be written once, with its final thresholds."""
    if not 0 < watch_percentile < alert_percentile < 1:
        raise ValueError("percentiles must satisfy 0 < watch < alert < 1")
    used: list[str] = []
    pooled: dict[str, list[float]] = {m: [] for m in METRICS}
    for day in dates:
        had = False
        for m in METRICS:
            vals = list(override[day].get(m, ())) if override and day in override else _z_values(conn, day, m)
            pooled[m] += vals
            had = had or bool(vals)
        if had:
            used.append(day)
    by_metric = {
        m: MetricThreshold(m, calibrate_threshold(v, watch_percentile), calibrate_threshold(v, alert_percentile), len(v))
        for m, v in pooled.items() if v and calibrate_threshold(v, watch_percentile) > 0  # all-zero z: no usable threshold
    }
    return Thresholds(by_metric, tuple(used), watch_percentile, alert_percentile,
                      provisional=len(used) < config.THRESHOLD_FINAL_MIN_SESSIONS)


def _cum_values(conn: sqlite3.Connection, day: str, symbols: Sequence[str] | None) -> CumValue:
    """Cumulative traded value by minute of the day from trade_tick (every tick, ATO and ATC included)."""
    cum = CumValue()
    sym_clause, sym_args = "", ()
    if symbols:
        sym_clause = f" AND symbol IN ({','.join('?' * len(symbols))})"
        sym_args = tuple(symbols)
    for symbol, minute, value in conn.execute(
            f"SELECT symbol, substr(ts, 1, 16), SUM(price * qty) FROM trade_tick WHERE ts >= ? AND ts < ?{sym_clause} GROUP BY symbol, substr(ts, 1, 16)",
            (day, day + "T99", *sym_args)):
        cum.add(symbol, minute, float(value))
    return cum


def _expected_alerts(conn: sqlite3.Connection, trading_date: date, thresholds: Thresholds, symbols: Sequence[str] | None,
                     rules: AlertRules) -> list:
    """The alerts of a day implied by the z-scores stored in metrics_1m, the thresholds and the rules (persistence, liquidity)."""
    day = trading_date.isoformat()
    sym_clause, sym_args = "", ()
    if symbols:
        sym_clause = f" AND symbol IN ({','.join('?' * len(symbols))})"
        sym_args = tuple(symbols)
    rows = conn.execute(
        "SELECT symbol, minute, obi3, spread_bps, volume, z_obi3, z_spread_bps, z_volume FROM metrics_1m "
        f"WHERE minute LIKE ?{sym_clause} ORDER BY minute, symbol", (day + "%", *sym_args),
    ).fetchall()
    found = []
    for r in rows:
        values = {"obi3": r["obi3"], "spread_bps": r["spread_bps"], "volume": r["volume"]}
        z = {m: r[_Z_COLUMN[m]] for m in METRICS if m in thresholds.by_metric}
        minute = datetime.fromisoformat(r["minute"])
        found += detect_alerts(r["symbol"], minute, values, z, thresholds.watch, thresholds.alert)
    return finalize_alerts(found, rules, _cum_values(conn, day, symbols) if rules.min_cum_value_vnd > 0 else None)


def sigma_floors(conn: sqlite3.Connection, day: str, percentile: float = 0.10, window: int = 30, min_periods: int = 15) -> dict[str, float]:
    """Absolute floor of the z-score divisor for obi3 and spread_bps: the `percentile` of the rolling sigma (finance.zscore.rolling_sigma, the groups of the
    z-score: symbol, day, morning or afternoon) over all the minute bars of `day` in metrics_1m. Read-only. Windows with sigma = 0 count (they are the low end)."""
    from liquidity_lens.finance.zscore import rolling_sigma

    rows = conn.execute("SELECT symbol, minute, obi3, spread_bps FROM metrics_1m WHERE minute LIKE ? ORDER BY symbol, minute", (day + "%",)).fetchall()
    groups = [(r["symbol"], r["minute"][:10], "AM" if int(r["minute"][11:13]) < 12 else "PM") for r in rows]
    out = {}
    for metric in ("obi3", "spread_bps"):
        sig = [s for s in rolling_sigma([r[metric] for r in rows], window, min_periods, groups) if s is not None]
        out[metric] = calibrate_threshold(sig, percentile) if sig else 0.0
    return out


def rebuild_alerts(
    conn: sqlite3.Connection, trading_date: date, thresholds: Thresholds, symbols: Sequence[str] | None = None,
    rules: AlertRules | None = None,
) -> int:
    """Rewrite the alerts of one day (and of `symbols`, if given) from the z-scores stored in metrics_1m, with the per-metric thresholds and the alert
    `rules` (default: none, every threshold crossing is an alert). One transaction; idempotent; other days are untouched. Returns the number of alerts.
    Raises ValueError, leaving the existing alerts as they are, when there are no thresholds at all."""
    if not thresholds.by_metric:
        raise ValueError("no thresholds: no calibration session has z-scores, existing alerts are left unchanged")
    day = trading_date.isoformat()
    sym_clause, sym_args = "", ()
    if symbols:
        sym_clause = f" AND symbol IN ({','.join('?' * len(symbols))})"
        sym_args = tuple(symbols)
    out = [{"symbol": a.symbol, "minute": a.minute.isoformat(), "metric": a.metric, "value": a.value, "z": a.z, "severity": a.severity, "message": a.message}
           for a in _expected_alerts(conn, trading_date, thresholds, symbols, rules or AlertRules())]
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


# ------------------------------------------------------------------------------------------------ spread sigma-floor sensitivity
@dataclass(frozen=True)
class SensitivityRow:
    floor: float            # relative sigma floor of the spread_bps z-score (0 = no floor)
    watch: float            # spread_bps WATCH threshold: p95 of |z| of the calibration sessions with this floor
    alert: float            # spread_bps ALERT threshold: p99
    n_obs: int              # spread_bps bars with a z in the calibration sessions
    n_alerts: int           # spread_bps alerts (WATCH + ALERT) on the evaluated days
    n_alert_level: int      # of which ALERT
    n_bars_flagged: int     # bars with at least one alert of ANY metric (OBI3 and volume as stored, spread with this floor)
    n_episodes: int         # spread_bps alerts merged into episodes (<= 5 minutes apart)
    max_abs_z: float


def spread_z_series(
    conn: sqlite3.Connection, days: Sequence[str], floor: float, window: int = 30, min_periods: int = 15
) -> list[tuple[str, str, float | None]]:
    """(symbol, minute, z) for every stored spread_bps bar of `days`, recomputed with the given relative sigma floor.
    Same grouping as materialize (symbol, date, AM/PM) and the same window; independent of the stored z_spread_bps."""
    out: list[tuple[str, str, float | None]] = []
    for day in days:
        rows = conn.execute(
            "SELECT symbol, minute, spread_bps FROM metrics_1m WHERE minute LIKE ? ORDER BY symbol, minute", (day + "%",)
        ).fetchall()
        groups = [(r["symbol"], r["minute"][:10], "AM" if int(r["minute"][11:13]) < 12 else "PM") for r in rows]
        zs = rolling_zscore([r["spread_bps"] for r in rows], window, min_periods, groups, floor)
        out += [(r["symbol"], r["minute"], z) for r, z in zip(rows, zs)]
    return out


def spread_sensitivity(
    conn: sqlite3.Connection,
    calibration_dates: Sequence[str],
    eval_days: Sequence[str],
    floors: Sequence[float] = (0.0, 0.05, 0.10),
    window: int = 30,
    min_periods: int = 15,
    watch_percentile: float = config.ALERT_WATCH_PERCENTILE,
    alert_percentile: float = config.ALERT_ALERT_PERCENTILE,
) -> list[SensitivityRow]:
    """For each floor: spread_bps thresholds re-calibrated on `calibration_dates`, then the alerts they give on `eval_days`.
    Calibrating and evaluating on the same day gives about 5% and 1% by construction (see the module docstring)."""
    other = calibrate_thresholds(conn, calibration_dates, watch_percentile, alert_percentile).by_metric
    other_flagged: set[tuple[str, str]] = set()
    for m in ("obi3", "volume"):
        if m not in other:
            continue
        col = _Z_COLUMN[m]
        for day in eval_days:
            other_flagged |= {
                (r[0], r[1]) for r in conn.execute(
                    f"SELECT symbol, minute FROM metrics_1m WHERE minute LIKE ? AND ABS({col}) >= ?", (day + "%", other[m].watch))
            }
    rows: list[SensitivityRow] = []
    for floor in floors:
        calib = [abs(z) for _, _, z in spread_z_series(conn, calibration_dates, floor, window, min_periods) if z is not None]
        if not calib:
            rows.append(SensitivityRow(floor, float("nan"), float("nan"), 0, 0, 0, len(other_flagged), 0, float("nan")))
            continue
        watch, alert = calibrate_threshold(calib, watch_percentile), calibrate_threshold(calib, alert_percentile)
        ev = [(s, m, z) for s, m, z in spread_z_series(conn, eval_days, floor, window, min_periods) if z is not None]
        hits = [(s, m, z) for s, m, z in ev if abs(z) >= watch]
        flagged = {(s, m) for s, m, _ in hits} | other_flagged
        rows.append(SensitivityRow(
            floor, watch, alert, len(calib), len(hits), sum(1 for _, _, z in hits if abs(z) >= alert), len(flagged),
            count_episodes([(s, "spread_bps", m) for s, m, _ in hits], 5), max((abs(z) for _, _, z in ev), default=float("nan")),
        ))
    return rows


# ------------------------------------------------------------------------------------------------ volume z: minimum number of traded bars
@dataclass(frozen=True)
class VolumeSensitivityRow:
    n: int                  # VOLUME_MIN_NONZERO_BARS tried (0 = the rule in force today: no condition)
    day: str
    sample: str             # "in-sample" for a calibration day, else "out-of-sample"
    watch: float            # p95 of |z| of the calibration days with this n
    alert: float            # p99
    bars_with_z: int        # volume bars with a z on `day`
    n_watch: int            # alerts (|z| >= watch, WATCH and ALERT together)
    n_alert: int            # of which ALERT (|z| >= alert)
    episodes: int           # alerts merged into episodes (<= 5 minutes apart, same symbol)
    max_abs_z: float
    rate: float             # n_watch / bars_with_z


def volume_z_series(
    conn: sqlite3.Connection, days: Sequence[str], min_nonzero: int, window: int = 30, min_periods: int = 15
) -> list[tuple[str, str, float | None]]:
    """(symbol, minute, z) of the stored volume bars of `days`, recomputed with the rule `min_nonzero`. Same grouping and window as
    materialize (symbol, date, AM/PM); independent of the stored z_volume. Read only."""
    out: list[tuple[str, str, float | None]] = []
    for day in days:
        rows = conn.execute(
            "SELECT symbol, minute, volume FROM metrics_1m WHERE minute LIKE ? ORDER BY symbol, minute", (day + "%",)
        ).fetchall()
        groups = [(r["symbol"], r["minute"][:10], "AM" if int(r["minute"][11:13]) < 12 else "PM") for r in rows]
        zs = rolling_zscore([r["volume"] for r in rows], window, min_periods, groups, 0.0, min_nonzero)
        out += [(r["symbol"], r["minute"], z) for r, z in zip(rows, zs)]
    return out


def volume_sensitivity(
    conn: sqlite3.Connection,
    calibration_dates: Sequence[str],
    eval_days: Sequence[str],
    ns: Sequence[int] = (0, 3, 5, 8),
    window: int = 30,
    min_periods: int = 15,
    watch_percentile: float = config.ALERT_WATCH_PERCENTILE,
    alert_percentile: float = config.ALERT_ALERT_PERCENTILE,
) -> list[VolumeSensitivityRow]:
    """For each n: volume thresholds re-calibrated (p95 / p99 of |z|) on `calibration_dates` with that n, then the alerts they give on each
    eval day. A calibration day evaluated on itself gives about 5% and 1% by construction (in-sample). Measurement only: nothing is written."""
    rows: list[VolumeSensitivityRow] = []
    nan = float("nan")
    for n in ns:
        calib = [abs(z) for _, _, z in volume_z_series(conn, calibration_dates, n, window, min_periods) if z is not None]
        watch = calibrate_threshold(calib, watch_percentile) if calib else nan
        alert = calibrate_threshold(calib, alert_percentile) if calib else nan
        for day in eval_days:
            ev = [(s, m, z) for s, m, z in volume_z_series(conn, [day], n, window, min_periods) if z is not None]
            hits = [(s, m, z) for s, m, z in ev if calib and abs(z) >= watch]
            rows.append(VolumeSensitivityRow(
                n, day, "in-sample" if day in calibration_dates else "out-of-sample", watch, alert, len(ev), len(hits),
                sum(1 for _, _, z in hits if abs(z) >= alert), count_episodes([(s, "volume", m) for s, m, _ in hits], 5),
                max((abs(z) for _, _, z in ev), default=nan), len(hits) / len(ev) if ev else nan))
    return rows


def format_volume_sensitivity(rows: Sequence[VolumeSensitivityRow], calibration_dates: Sequence[str]) -> str:
    L = [f"Độ nhạy của z volume theo N = số thanh có volume > 0 tối thiểu trong cửa sổ 30 thanh trước (ngưỡng p95/p99 hiệu chỉnh lại cho từng N trên {', '.join(calibration_dates)}; "
         "N = 0 là quy tắc không điều kiện). Đo trên bản sao, chưa áp dụng cho materialize; N đang dùng đặt ở config.VOLUME_MIN_NONZERO_BARS.", "",
         "| N | ngày | mẫu | WATCH | ALERT | thanh có z | cảnh báo (WATCH+ALERT) | trong đó ALERT | đợt | max abs z | cảnh báo / thanh có z |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        L.append(f"| {r.n} | {r.day} | {r.sample} | {r.watch:.3f} | {r.alert:.3f} | {r.bars_with_z} | {r.n_watch} | {r.n_alert} | {r.episodes} | "
                 f"{r.max_abs_z:.1f} | {r.rate:.2%} |")
    return "\n".join(L) + "\n"


def format_sensitivity(rows: Sequence[SensitivityRow], day: str, applied_floor: float = config.SPREAD_SIGMA_FLOOR_REL) -> str:
    """Plain-text sensitivity table for the materialize report."""
    lines = [
        f"Độ nhạy sàn σ của spread_bps, đánh giá trên {day} (floor = tỉ lệ của trung bình cửa sổ dùng làm σ tối thiểu; "
        f"đang áp dụng: {applied_floor:.0%}; ngưỡng được hiệu chỉnh lại theo từng dòng nên số cảnh báo xấp xỉ 5% số quan sát theo cấu trúc)",
        f"  {'floor':<12}{'WATCH':>8}{'ALERT':>8}{'n z-scores':>12}{'spread alerts':>15}{'ALERT-level':>13}{'episodes':>10}"
        f"{'bars flagged (any metric)':>27}{'max |z|':>10}",
    ]
    for r in rows:
        label = "no floor" if r.floor == 0 else f"{r.floor:.0%}" + (" *" if abs(r.floor - applied_floor) < 1e-12 else "")
        lines.append(f"  {label:<12}{r.watch:>8.2f}{r.alert:>8.2f}{r.n_obs:>12}{r.n_alerts:>15}{r.n_alert_level:>13}"
                     f"{r.n_episodes:>10}{r.n_bars_flagged:>27}{r.max_abs_z:>10.1f}")
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------ check after writing
@dataclass(frozen=True)
class AlertCheck:
    ok: bool
    mismatches: list            # [{metric, severity, expected, actual}]
    message: str


class AlertMismatch(Exception):
    """The alerts table of a day does not match the count implied by the stored z-scores and the current thresholds."""

    def __init__(self, check: AlertCheck) -> None:
        super().__init__(check.message)
        self.check = check


def verify_alerts(conn: sqlite3.Connection, trading_date: date, thresholds: Thresholds, symbols: Sequence[str] | None = None,
                  rules: AlertRules | None = None) -> AlertCheck:
    """Compare the alerts of a day with the count implied by the z-scores stored in metrics_1m, `thresholds` and the alert `rules` (default: none):
    for every metric, the number of WATCH and of ALERT; a metric without a threshold must have no alerts. Read-only."""
    day = trading_date.isoformat()
    sym_clause, sym_args = "", ()
    if symbols:
        sym_clause = f" AND symbol IN ({','.join('?' * len(symbols))})"
        sym_args = tuple(symbols)
    actual = {(r[0], r[1]): r[2] for r in conn.execute(
        f"SELECT metric, severity, COUNT(*) FROM alerts WHERE minute LIKE ?{sym_clause} GROUP BY metric, severity", (day + "%", *sym_args))}
    implied: dict[tuple[str, str], int] = {}
    for a in _expected_alerts(conn, trading_date, thresholds, symbols, rules or AlertRules()):
        implied[(a.metric, a.severity)] = implied.get((a.metric, a.severity), 0) + 1
    mismatches = []
    for m in METRICS:
        for sev in ("WATCH", "ALERT"):
            if implied.get((m, sev), 0) != actual.get((m, sev), 0):
                mismatches.append({"metric": m, "severity": sev, "expected": implied.get((m, sev), 0), "actual": actual.get((m, sev), 0)})
    if not mismatches:
        return AlertCheck(True, [], f"khớp: bảng alerts ngày {day} đúng số đếm theo ngưỡng hiện hành")
    detail = "; ".join(f"{x['metric']} {x['severity']}: mong đợi {x['expected']}, thực tế {x['actual']}" for x in mismatches)
    return AlertCheck(False, mismatches, f"KHÔNG KHỚP: bảng alerts ngày {day} không khớp số đếm theo ngưỡng hiện hành ({detail})")
