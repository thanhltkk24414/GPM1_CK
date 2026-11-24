from __future__ import annotations

import math
import bisect
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Callable, Iterable, Literal, Mapping, Sequence

from liquidity_lens import config

from liquidity_lens.analytics.bars import MinuteBar
from liquidity_lens.finance.zscore import rolling_zscore

METRICS = ("obi3", "spread_bps", "volume")


def score_bars(
    bars: Sequence[MinuteBar],
    window: int = 30,
    min_periods: int = 15,
    sigma_floor_rel: Mapping[str, float] | None = None,
    volume_min_nonzero: int = 0,
    method: str = "standard",
    sigma_floor_abs: Mapping[str, float] | None = None,
    sigma_floor_abs_seq: Mapping[str, Sequence[float | None]] | None = None,
) -> list[dict[str, float | None]]:
    """Rolling z-score per metric over the last `window` BARS (not minutes: a minute with no bar is skipped).
    Groups: (symbol, date, AM/PM), so history never crosses lunch or days. `sigma_floor_rel` maps a metric to its relative
    sigma floor (see finance.zscore.rolling_zscore); metrics not named keep the original rule. `volume_min_nonzero` (default 0 = off) gives the
    volume z only when the window holds that many bars with volume > 0; obi3 and spread_bps are never affected.
    `method` is "standard" or "robust" (finance.zscore.rolling_zscore); `sigma_floor_abs` maps a metric to an absolute floor of the divisor and
    `sigma_floor_abs_seq` maps a metric to a floor per bar (aligned with `bars`)."""
    floors = sigma_floor_rel or {}
    floors_abs = sigma_floor_abs or {}
    floors_seq = sigma_floor_abs_seq or {}
    groups = [(b.symbol, b.minute.date(), "AM" if b.minute.hour < 12 else "PM") for b in bars]
    per_metric = {
        m: rolling_zscore([getattr(b, m) for b in bars], window, min_periods, groups, floors.get(m, 0.0),
                          volume_min_nonzero if m == "volume" else 0, method, floors_abs.get(m, 0.0), floors_seq.get(m))
        for m in METRICS
    }
    return [{m: per_metric[m][i] for m in METRICS} for i in range(len(bars))]


@dataclass
class Alert:
    symbol: str
    minute: datetime
    metric: str
    value: float
    z: float
    severity: Literal["WATCH", "ALERT"]
    message: str


def detect_alerts(
    symbol: str,
    minute: datetime,
    values: Mapping[str, float | None],
    zscores: Mapping[str, float | None],
    watch: float | Mapping[str, float],
    alert: float | Mapping[str, float],
) -> list[Alert]:
    """`watch` and `alert` are one threshold for every metric, or a mapping metric -> threshold (calibrated per metric,
    see analytics/calibration.py). A mapping without an entry for a metric that has a z-score is an error: no silent
    default."""
    out: list[Alert] = []
    for metric, z in zscores.items():
        value = values.get(metric)
        if z is None or value is None:
            continue
        try:
            metric_watch = watch[metric] if isinstance(watch, Mapping) else watch
            metric_alert = alert[metric] if isinstance(alert, Mapping) else alert
        except KeyError:
            raise ValueError(f"no alert threshold for metric {metric!r}") from None
        if abs(z) >= metric_alert:
            severity = "ALERT"
        elif abs(z) >= metric_watch:
            severity = "WATCH"
        else:
            continue
        message = (
            f"{symbol} {minute:%H:%M}: {metric} = {value:.4g} (z = {z:+.2f}), "
            f"bất thường thống kê so với {metric} gần đây của chính mã này."
        )
        out.append(Alert(symbol, minute, metric, value, z, severity, message))
    return out


def calibrate_threshold(abs_z: Sequence[float], percentile: float) -> float:
    """Linear-interpolation percentile (percentile in [0, 1])."""
    if not abs_z:
        raise ValueError("abs_z is empty")
    if not 0 <= percentile <= 1:
        raise ValueError("percentile must be in [0, 1]")
    xs = sorted(abs_z)
    pos = percentile * (len(xs) - 1)
    lo = math.floor(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


# ---------------------------------------------------------------------------------------------------- alert rules: persistence and liquidity
@dataclass(frozen=True)
class AlertRules:
    """Rules applied to the alerts a threshold would raise. The defaults (1 minute, 0 VND) are the earlier behaviour: every threshold crossing is an alert."""
    min_consecutive: int = 1
    min_cum_value_vnd: float = 0.0

    @classmethod
    def from_config(cls) -> "AlertRules":
        return cls(config.ALERT_MIN_CONSECUTIVE_MINUTES, config.ALERT_MIN_CUM_TRADE_VALUE_VND)


class CumValue:
    """Cumulative traded value (price x quantity, VND) of each symbol over the session, by minute: `cum(symbol, minute)` is the value of all ticks up to
    the END of that minute. Ticks are added with their minute key "YYYY-MM-DDTHH:MM" (local time)."""

    def __init__(self) -> None:
        self._per_minute: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        self._index: dict[str, tuple[list[str], list[float]]] | None = None

    def add(self, symbol: str, minute_key: str, value: float) -> None:
        self._per_minute[symbol][minute_key] += value
        self._index = None

    def _build(self) -> dict[str, tuple[list[str], list[float]]]:
        index = {}
        for symbol, per in self._per_minute.items():
            keys = sorted(per)
            run, cum = 0.0, []
            for k in keys:
                run += per[k]
                cum.append(run)
            index[symbol] = (keys, cum)
        return index

    def __call__(self, symbol: str, minute: datetime) -> float:
        if self._index is None:
            self._index = self._build()
        keys, cum = self._index.get(symbol, ([], []))
        i = bisect.bisect_right(keys, minute.strftime("%Y-%m-%dT%H:%M"))
        return cum[i - 1] if i else 0.0


def finalize_alerts(alerts: Iterable[Alert], rules: AlertRules, cum_value: Callable[[str, datetime], float] | None = None) -> list[Alert]:
    """Apply the alert rules to the alerts a threshold raised, keeping their order.

    1. Liquidity: an alert is dropped (WATCH and ALERT alike) while `cum_value(symbol, minute)` is under rules.min_cum_value_vnd.
    2. Persistence: of the remaining ALERTs, only those inside a run of at least rules.min_consecutive consecutive minutes of the same symbol and metric
       stay ALERT; the others become WATCH (their |z| did reach the ALERT threshold, but in one minute only). Minutes without a bar break a run.
    The z-score, value and message of an alert are not changed."""
    alerts = list(alerts)
    if rules.min_cum_value_vnd > 0:
        if cum_value is None:
            raise ValueError("cum_value is needed when rules.min_cum_value_vnd > 0")
        alerts = [a for a in alerts if cum_value(a.symbol, a.minute) >= rules.min_cum_value_vnd]
    if rules.min_consecutive <= 1:
        return alerts
    groups: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, a in enumerate(alerts):
        if a.severity == "ALERT":
            groups[(a.symbol, a.metric)].append(i)
    demote: set[int] = set()
    for idx in groups.values():
        idx.sort(key=lambda i: alerts[i].minute)
        run = [idx[0]]
        for prev, cur in zip(idx, idx[1:]):
            if alerts[cur].minute - alerts[prev].minute == timedelta(minutes=1):
                run.append(cur)
            else:
                if len(run) < rules.min_consecutive:
                    demote.update(run)
                run = [cur]
        if len(run) < rules.min_consecutive:
            demote.update(run)
    return [replace(a, severity="WATCH") if i in demote else a for i, a in enumerate(alerts)]
