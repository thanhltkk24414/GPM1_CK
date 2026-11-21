"""Sensitivity of the volume z-score to the minimum number of traded bars in the window (read-only measurement).

    python scripts/volume_sensitivity.py --db PATH [--calibration-dates 2026-11-18] [--days 2026-11-18,2026-11-19] [--n 0,3,5,8] [--out FILE]

Recomputes the volume z from the stored metrics_1m volumes with each N (analytics.calibration.volume_sensitivity); nothing is written.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from liquidity_lens import config
from liquidity_lens.analytics import calibration as cal
from liquidity_lens.analytics.report_tables import DatabaseMissing, connect_ro


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", required=True, help="SQLite path (opened read-only)")
    ap.add_argument("--calibration-dates", default=",".join(config.CALIBRATION_DATES))
    ap.add_argument("--days", default="2026-11-18,2026-11-19", help="days to evaluate")
    ap.add_argument("--n", default="0,3,5,8", help="values of N to try (0 = today's rule)")
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    try:
        ns = [int(x) for x in args.n.split(",")]
    except ValueError:
        print("ERROR: --n must be integers separated by commas", file=sys.stderr)
        return 2
    if any(n < 0 for n in ns):
        print("ERROR: --n must not be negative", file=sys.stderr)
        return 2
    try:
        conn = connect_ro(args.db)
    except DatabaseMissing as exc:
        print(f"ERROR: {exc} (nothing was created)", file=sys.stderr)
        return 2
    try:
        calib = [d for d in args.calibration_dates.split(",") if d]
        rows = cal.volume_sensitivity(conn, calib, [d for d in args.days.split(",") if d], ns)
    finally:
        conn.close()
    text = cal.format_volume_sensitivity(rows, calib)
    print(text, end="")
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
