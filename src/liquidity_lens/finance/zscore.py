from __future__ import annotations

import math
import statistics
from collections import defaultdict, deque
from typing import Hashable, Sequence


def rolling_zscore(
    values: Sequence[float | None],
    window: int,
    min_periods: int,
    groups: Sequence[Hashable] | None = None,
    sigma_floor_rel: float = 0.0,
    min_nonzero: int = 0,
) -> list[float | None]:
    """Z-score of values[i] against up to `window` non-None values that precede i in the same group.

    Returns None when fewer than `min_periods` prior values exist, when the sample std (ddof=1)
    is zero or not finite, or when values[i] is None.

    `sigma_floor_rel` (default 0 = off, the original rule) raises the divisor to max(std, sigma_floor_rel * |mean|), so a
    window that is flat or nearly flat still gives a bounded z. With the floor on, a zero-std window has a z unless the
    mean is also zero.

    `min_nonzero` (default 0 = off, the original rule) makes z None unless at least that many of the values in the window are > 0
    (for a sparse series such as volume, where a window of almost only zeros has a tiny std). It only withholds a z; the z itself is
    computed exactly as before.
    """
    if sigma_floor_rel < 0:
        raise ValueError("sigma_floor_rel must be >= 0")
    if min_nonzero < 0:
        raise ValueError("min_nonzero must be >= 0")
    if groups is not None and len(groups) != len(values):
        raise ValueError("groups must have the same length as values")
    history: dict[Hashable, deque[float]] = defaultdict(lambda: deque(maxlen=window))
    out: list[float | None] = []
    for i, x in enumerate(values):
        hist = history[None if groups is None else groups[i]]
        z: float | None = None
        if x is not None and len(hist) >= max(min_periods, 2) and (not min_nonzero or sum(1 for v in hist if v > 0) >= min_nonzero):
            sd = statistics.stdev(hist)
            mu = statistics.fmean(hist)
            if sigma_floor_rel:
                sd = max(sd, sigma_floor_rel * abs(mu))
            if sd > 0 and math.isfinite(sd):
                z = (x - mu) / sd
        out.append(z)
        if x is not None:
            hist.append(x)
    return out
