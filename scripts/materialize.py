"""Compute 1-minute metrics and alerts for one trading day from the collector's SQLite DB, then print the data
quality report as tables.

    python scripts/materialize.py [--date YYYY-MM-DD] [--db data/liquidity_lens.db] [--symbols VIC,HPG,FPT]

Offline: reads and writes the local SQLite file only. It never reads credentials and never touches the network.
Safe to re-run: the day's metrics_1m and alerts rows are rebuilt each time.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from liquidity_lens import config
from liquidity_lens.analytics.calibration import (
    alert_rates, calibrate_thresholds, format_sensitivity, format_thresholds, rebuild_alerts, spread_sensitivity,
)
from liquidity_lens.analytics.materialize import materialize_metrics
from liquidity_lens.data.report import data_quality_report, format_report
from liquidity_lens.data.store import init_db


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # the report has Vietnamese text; a Windows pipe defaults to cp1252
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--date", help="trading date YYYY-MM-DD (default: today, Asia/Ho_Chi_Minh)")
    ap.add_argument("--db", default=str(config.DB_PATH), help="SQLite path (default: config.DB_PATH)")
    ap.add_argument("--symbols", help="comma-separated symbols to materialize (default: all)")
    ap.add_argument("--window", type=int, default=30, help="z-score window in minutes")
    ap.add_argument("--min-periods", type=int, default=15, help="minimum prior observations for a z-score")
    ap.add_argument("--spread-floor", type=float, default=config.SPREAD_SIGMA_FLOOR_REL,
                    help="relative sigma floor of the spread_bps z-score (default: config.SPREAD_SIGMA_FLOOR_REL; 0 = off)")
    ap.add_argument("--calibration-dates", help="comma-separated YYYY-MM-DD sessions the alert thresholds are calibrated "
                    "on (default: config.CALIBRATION_DATES)")
    args = ap.parse_args(argv)

    try:
        day = date.fromisoformat(args.date) if args.date else datetime.now(config.TZ).date()
    except ValueError:
        print(f"ERROR: --date must be YYYY-MM-DD, got {args.date!r}", file=sys.stderr)
        return 2
    if args.spread_floor < 0:
        print(f"ERROR: --spread-floor must be >= 0, got {args.spread_floor}", file=sys.stderr)
        return 2
    try:
        calib_dates = [date.fromisoformat(d.strip()).isoformat() for d in args.calibration_dates.split(",") if d.strip()]             if args.calibration_dates else list(config.CALIBRATION_DATES)
    except ValueError:
        print(f"ERROR: --calibration-dates must be comma-separated YYYY-MM-DD, got {args.calibration_dates!r}", file=sys.stderr)
        return 2
    if not Path(args.db).is_file():
        print(f"ERROR: database not found: {args.db}", file=sys.stderr)  # never create an empty DB by accident
        return 2
    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] if args.symbols else None

    conn = init_db(args.db)
    try:
        bars, alerts = materialize_metrics(conn, day, symbols=symbols, window=args.window, min_periods=args.min_periods,
                                       spread_sigma_floor_rel=args.spread_floor)
        report = data_quality_report(conn, day, window=args.window, min_periods=args.min_periods)
        # materialize_metrics wrote the alerts with the FIXED thresholds 2.0 / 3.0 (its defaults). Replace them with
        # per-metric percentile thresholds from the calibration sessions when those have z-scores.
        thresholds = calibrate_thresholds(conn, calib_dates)
        if thresholds.by_metric:
            alerts = rebuild_alerts(conn, day, thresholds, symbols=symbols)
            threshold_text = format_thresholds(
                thresholds, alert_rates(conn, sorted(set(calib_dates) | {day.isoformat()}), thresholds))
            floors = sorted({0.0, 0.05, 0.10, args.spread_floor})
            threshold_text += "\n\n" + format_sensitivity(
                spread_sensitivity(conn, calib_dates, [day.isoformat()], floors, args.window, args.min_periods),
                day.isoformat(), args.spread_floor)
        else:
            threshold_text = ("Alert thresholds: FIXED watch 2.0 / alert 3.0 (not calibrated: calibration sessions "
                              f"{', '.join(calib_dates) or '(none)'} have no z-scores in metrics_1m, chưa có z-score). "
                              "Run materialize on those dates first.")
    finally:
        conn.close()
    print(format_report(day, bars, alerts, report, symbols))
    print()
    print(threshold_text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
