"""Write the report tables (CSV, UTF-8 with BOM) and report_tables.md from the collected database.

    python scripts/export_report_tables.py --db data/liquidity_lens.db [--dates 2026-11-18,2026-11-19] [--out reports/tables]

Read-only: the database is opened with mode=ro and nothing is written to it. Every number comes from the database; re-run the command
whenever a session is added. By default every day with data is included except the rehearsal day (config.REHEARSAL_DATES).
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from liquidity_lens import config
from liquidity_lens.analytics import report_tables as rt


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8")  # the error messages are Vietnamese; the default console encoding cannot show them
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=str(config.DB_PATH), help="SQLite path (default: config.DB_PATH)")
    ap.add_argument("--dates", help="comma-separated YYYY-MM-DD (default: every day with data except the rehearsal day)")
    ap.add_argument("--exclude-dates", default=",".join(config.REHEARSAL_DATES),
                    help="days left out when --dates is not given (default: config.REHEARSAL_DATES)")
    ap.add_argument("--out", default="reports/tables", help="output directory (default: reports/tables)")
    args = ap.parse_args(argv)

    def parse(text: str | None) -> list[str] | None:
        if not text:
            return None
        return [date.fromisoformat(d.strip()).isoformat() for d in text.split(",") if d.strip()]

    try:
        requested, excluded = parse(args.dates), parse(args.exclude_dates) or []
    except ValueError:
        print("ERROR: --dates and --exclude-dates must be comma-separated YYYY-MM-DD", file=sys.stderr)
        return 2
    try:
        conn = rt.connect_ro(args.db)
    except rt.DatabaseMissing as exc:
        print(f"ERROR: {exc} (nothing was created)", file=sys.stderr)
        return 2
    try:
        days = rt.select_days(conn, requested, excluded)
        if not days:
            print("ERROR: no day with data to report", file=sys.stderr)
            return 2
        tables = rt.build_tables(conn, days)
    finally:
        conn.close()

    out = Path(args.out)
    written = [rt.write_csv(t, out) for t in tables if t.available]
    md_path = out / "report_tables.md"
    shown_excluded = [d for d in excluded if requested is None]
    stale = rt.alert_mismatch_days(tables)
    warnings = [rt.alert_mismatch_message(stale)] if stale else []
    md_path.write_text(rt.render_markdown(tables, Path(args.db).name, days, shown_excluded,
                                          datetime.now(config.TZ).strftime("%Y-%m-%d %H:%M"), warnings), encoding="utf-8")
    print(f"Days: {', '.join(days)}" + (f" (left out: {', '.join(shown_excluded)})" if shown_excluded else ""))
    for t in tables:
        print(f"  {t.key}: " + (f"{len(t.rows)} row(s)" if t.available else t.missing_reason))
    print("Files:")
    for p in [*written, md_path]:
        print(f"  {p}")
    if stale:   # the files are written for inspection, but the run does not pass silently
        bar = "=" * 100
        print(bar, file=sys.stderr)
        print("ERROR: " + rt.alert_mismatch_message(stale), file=sys.stderr)
        print(bar, file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
