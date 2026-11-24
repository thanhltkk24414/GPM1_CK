"""Absolute floors of the z-score divisor for OBI3 and spread_bps: the p10 of the rolling sigma on a calibration session (read-only on the database).

    python scripts/compute_sigma_floors.py [--db PATH] [--date 2026-11-18] [--percentile 0.10]

The values go into config.py (OBI3_SIGMA_FLOOR_ABS, SPREAD_SIGMA_FLOOR_ABS_BPS) with the date and the session used (config.SIGMA_FLOOR_SOURCE).
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from liquidity_lens import config  # noqa: E402
from liquidity_lens.analytics.calibration import sigma_floors  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", default=str(config.DB_PATH))
    p.add_argument("--date", default=config.CALIBRATION_DATES[0])
    p.add_argument("--percentile", type=float, default=0.10)
    args = p.parse_args(argv)
    conn = sqlite3.connect(f"file:{Path(args.db).as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        floors = sigma_floors(conn, args.date, args.percentile)
    finally:
        conn.close()
    print(f"p{round(args.percentile * 100)} of the rolling sigma (30 bars, >= 15 observations) on {args.date}:")
    for metric, value in floors.items():
        print(f"  {metric:11s} {value:.5f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
