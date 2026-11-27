"""Write three more report tables (threshold exceedance per board, delay of the data, collector events per day) as CSV and markdown.

    python scripts/export_extra_tables.py --db PATH [--dates 2026-11-18,2026-11-19] [--out reports/tables]

Read-only: the database is opened with mode=ro. --db has no default, so the main database is never picked by accident. By default
every day with data except the rehearsal day (config.REHEARSAL_DATES) is used; the event table also lists days on which the
collector ran without receiving data. The logic is in liquidity_lens.analytics.report_tables_extra.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from liquidity_lens import config  # noqa: E402
from liquidity_lens.analytics import report_tables as rt  # noqa: E402
from liquidity_lens.analytics import report_tables_extra as rx  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", required=True, help="SQLite path (opened read-only)")
    ap.add_argument("--dates", help="comma-separated YYYY-MM-DD (default: every day except the rehearsal day)")
    ap.add_argument("--out", default="reports/tables", help="output directory (default: reports/tables)")
    args = ap.parse_args(argv)
    try:
        requested = [date.fromisoformat(d.strip()).isoformat() for d in args.dates.split(",") if d.strip()] if args.dates else None
    except ValueError:
        print("ERROR: --dates must be comma-separated YYYY-MM-DD", file=sys.stderr)
        return 2
    try:
        conn = rx.connect_ro(args.db)
    except rt.DatabaseMissing as exc:
        print(f"ERROR: {exc} (nothing was created)", file=sys.stderr)
        return 2
    excluded = list(config.REHEARSAL_DATES)
    try:
        days = rt.select_days(conn, requested, excluded)
        ran = sorted(requested) if requested else rx.event_days(conn, excluded)
        if not days and not ran:
            print("ERROR: no day to report", file=sys.stderr)
            return 2
        tables = [rx.exceedance(conn, days), rx.latency(conn, days), rx.collector_events(conn, ran)]
    finally:
        conn.close()
    out = Path(args.out)
    written = [rt.write_csv(t, out) for t in tables]
    md = out / "report_tables_extra.md"
    md.write_text(rt.render_markdown(tables, Path(args.db).name, days, [] if requested else excluded,
                                     datetime.now(config.TZ).strftime("%Y-%m-%d %H:%M")), encoding="utf-8")
    print(f"Days with data: {', '.join(days)}; days with collector activity: {', '.join(ran)}")
    for t in tables:
        print(f"  {t.key}: {len(t.rows)} row(s)")
    print("Files:")
    for p in [*written, md]:
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
