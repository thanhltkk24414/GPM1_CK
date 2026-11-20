"""Data-gap report of one trading day (read-only).

    python scripts/gap_report.py --db data/liquidity_lens.db --date 2026-11-19 [--ratio 0.25] [--reference-date 2026-11-18] [--out reports/gaps_2026-11-19.md]

Lists collector DISCONNECT, CONNECT_FAILED, RECONNECT_WAIT and COLLECTOR_START events, the stretches without a connection that fall inside
trading time (09:00-11:30 and 13:00-15:00), minutes whose quote/trade frame count is far below the median of the same part of the day
(even when no event explains it), and the minute bars (metrics_1m) missing there. Nothing is filled in or interpolated.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from liquidity_lens.analytics import gap_report as gr


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", required=True, help="SQLite path (opened read-only)")
    ap.add_argument("--date", required=True, help="trading date YYYY-MM-DD")
    ap.add_argument("--ratio", type=float, default=gr.DEFAULT_RATIO, help="flag minutes below this share of the segment median (default 0.25)")
    ap.add_argument("--reference-date", help="a complete trading day YYYY-MM-DD to estimate missing bars against (default: the day's own median)")
    ap.add_argument("--out", help="also write the report to this file (UTF-8)")
    args = ap.parse_args(argv)
    try:
        day = date.fromisoformat(args.date)
    except ValueError:
        print(f"ERROR: --date must be YYYY-MM-DD, got {args.date!r}", file=sys.stderr)
        return 2
    ref = None
    if args.reference_date:
        try:
            ref = date.fromisoformat(args.reference_date)
        except ValueError:
            print(f"ERROR: --reference-date must be YYYY-MM-DD, got {args.reference_date!r}", file=sys.stderr)
            return 2
    if not 0 < args.ratio < 1:
        print("ERROR: --ratio must be between 0 and 1", file=sys.stderr)
        return 2
    try:
        conn = gr.connect_ro(args.db)
    except gr.DatabaseMissing as exc:
        print(f"ERROR: {exc} (nothing was created)", file=sys.stderr)
        return 2
    try:
        text = gr.render(conn, day, args.ratio, ref)
    finally:
        conn.close()
    print(text, end="")
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
