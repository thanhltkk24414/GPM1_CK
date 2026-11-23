from __future__ import annotations

import math
import statistics
from collections import defaultdict, deque
from typing import Hashable, Sequence

MAD_TO_SIGMA = 1.4826        # for normal data, 1.4826 x MAD equals the standard deviation


def rolling_zscore(
    values: Sequence[float | None],
    window: int,
    min_periods: int,
    groups: Sequence[Hashable] | None = None,
    sigma_floor_rel: float = 0.0,
    min_nonzero: int = 0,
    method: str = "standard",
    sigma_floor_abs: float = 0.0,
    sigma_floor_abs_seq: Sequence[float | None] | None = None,
) -> list[float | None]:
    """Z-score of values[i] against up to `window` non-None values that precede i in the same group.

    method "standard" (the original rule): z = (x - mean) / std, sample std (ddof = 1).
    method "robust": z = (x - median) / (1.4826 x MAD), MAD = median(|v - median|) of the same window. A few outliers in the window move the median and the
    MAD far less than the mean and the std, so one earlier spike does not shrink the z of a later one; but a window in which most values are equal has
    MAD = 0, so the floors below matter more.

    Returns None when fewer than `min_periods` prior values exist, when the divisor is zero or not finite, or when values[i] is None.

    The divisor is floored: sigma_eff = max(sigma, sigma_floor_rel x |centre|, sigma_floor_abs), where the centre is the mean ("standard") or the median ("robust")
    and sigma is the std or 1.4826 x MAD. Both floors default to 0 (= off, the original rule); with the floors on, a flat or nearly flat window still gives a
    bounded z. `sigma_floor_abs` is in the unit of the series (shares for volume).
    `sigma_floor_abs_seq` is a floor PER BAR (aligned with `values`, None = no floor for that bar): the divisor of values[i] is also at least sigma_floor_abs_seq[i].
    It is used for spread_bps, whose natural step is the tick of the bar's own price expressed in bps (k x tick_bps).

    `min_nonzero` (default 0 = off) makes z None unless at least that many of the values in the window are > 0 (for a sparse series such as volume, where
    a window of almost only zeros has a tiny spread). It only withholds a z.
    """
    if method not in ("standard", "robust"):
        raise ValueError("method must be 'standard' or 'robust'")
    if sigma_floor_rel < 0 or sigma_floor_abs < 0:
        raise ValueError("sigma_floor_rel and sigma_floor_abs must be >= 0")
    if min_nonzero < 0:
        raise ValueError("min_nonzero must be >= 0")
    if groups is not None and len(groups) != len(values):
        raise ValueError("groups must have the same length as values")
    if sigma_floor_abs_seq is not None and len(sigma_floor_abs_seq) != len(values):
        raise ValueError("sigma_floor_abs_seq must have the same length as values")
    history: dict[Hashable, deque[float]] = defaultdict(lambda: deque(maxlen=window))
    out: list[float | None] = []
    for i, x in enumerate(values):
        hist = history[None if groups is None else groups[i]]
        floor_i = (sigma_floor_abs_seq[i] or 0.0) if sigma_floor_abs_seq is not None else 0.0
        z: float | None = None
        if x is not None and len(hist) >= max(min_periods, 2) and (not min_nonzero or sum(1 for v in hist if v > 0) >= min_nonzero):
            if method == "robust":
                centre = statistics.median(hist)
                sd = MAD_TO_SIGMA * statistics.median(abs(v - centre) for v in hist)
            else:
                centre = statistics.fmean(hist)
                sd = statistics.stdev(hist)
            if sigma_floor_rel or sigma_floor_abs or floor_i:
                sd = max(sd, sigma_floor_rel * abs(centre), sigma_floor_abs, floor_i)
            if sd > 0 and math.isfinite(sd):
                z = (x - centre) / sd
        out.append(z)
        if x is not None:
            hist.append(x)
    return out


def rolling_sigma(
    values: Sequence[float | None],
    window: int,
    min_periods: int,
    groups: Sequence[Hashable] | None = None,
) -> list[float | None]:
    """Sample standard deviation (ddof = 1) of the up to `window` non-None values that precede values[i] in the same group: the divisor of the "standard"
    z-score before any floor. None when fewer than `min_periods` prior values exist. Used to take a floor from the distribution of sigma."""
    if groups is not None and len(groups) != len(values):
        raise ValueError("groups must have the same length as values")
    history: dict[Hashable, deque[float]] = defaultdict(lambda: deque(maxlen=window))
    out: list[float | None] = []
    for i, x in enumerate(values):
        hist = history[None if groups is None else groups[i]]
        out.append(statistics.stdev(hist) if len(hist) >= max(min_periods, 2) else None)
        if x is not None:
            hist.append(x)
    return out
