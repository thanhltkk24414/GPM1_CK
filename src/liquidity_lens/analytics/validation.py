"""Evidence tables for the report, computed from the collected database only (read-only, no network).

Used by the dashboard (methods page sentences) and by the export scripts (docs/validation/). Nothing here changes a stored number.
"""
from __future__ import annotations

import csv
import sqlite3
from pathlib import Path
from typing import Sequence

from liquidity_lens import config


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def _reconciled(conn: sqlite3.Connection):
    """(day, code, total_match, websocket quantity) of every symbol row of `daily_summary`; the quantity is the sum of trade_tick.qty over the whole day."""
    if not _has_table(conn, "daily_summary"):
        return
    days = [r[0] for r in conn.execute("SELECT DISTINCT trading_date FROM daily_summary WHERE kind = 'symbol' ORDER BY trading_date")]
    for day in days:
        for code, total_match in conn.execute("SELECT code, total_match FROM daily_summary WHERE kind = 'symbol' AND trading_date = ? ORDER BY code", (day,)).fetchall():
            ws = conn.execute("SELECT COALESCE(SUM(qty), 0) FROM trade_tick WHERE symbol = ? AND ts >= ? AND ts < ?", (code, day, day + "T99")).fetchone()[0]
            yield day, code, total_match, int(ws)


def volume_reconcile_table(conn: sqlite3.Connection) -> list[dict]:
    """Per trading day: how many of the symbols stored in `daily_summary` (securitiesSummary, kind 'symbol') have a sum of trade_tick.qty over the
    whole day (ATO and ATC included) EQUAL to `total_match`. Columns: day, n_match, n_total, note (config.KNOWN_DATA_LOSS for a day with lost data).
    Empty list when the database has no daily_summary table."""
    out: dict[str, dict] = {}
    for day, _, total_match, ws in _reconciled(conn):
        row = out.setdefault(day, {"day": day, "n_match": 0, "n_total": 0, "note": config.KNOWN_DATA_LOSS.get(day, "")})
        row["n_total"] += 1
        row["n_match"] += int(total_match is not None and ws == int(total_match))
    return list(out.values())


def volume_mismatches(conn: sqlite3.Connection) -> list[dict]:
    """The symbols behind the days of volume_reconcile_table that do not match: day, symbol, diff = websocket quantity - totalMatch (None without a totalMatch)."""
    return [{"day": day, "symbol": code, "diff": None if total_match is None else ws - int(total_match)}
            for day, code, total_match, ws in _reconciled(conn) if total_match is None or ws != int(total_match)]


VOLUME_RECONCILE_HEADER = ["Ngày", "Số mã khớp", "Số mã đối chiếu", "Ghi chú"]


def write_volume_reconcile_csv(rows: Sequence[dict], path: str | Path) -> Path:
    """CSV for the report (UTF-8 with BOM so that Excel reads the Vietnamese header)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(VOLUME_RECONCILE_HEADER)
        for r in rows:
            w.writerow([r["day"], r["n_match"], r["n_total"], r["note"]])
    return path


def alert_rate_by_halfhour(conn: sqlite3.Connection) -> list[dict]:
    """Per day and half hour ('09:00', '09:30', ...): number of minute bars (metrics_1m), number of those with at least one alert and the share in %.
    Columns: day, bin, n_bars, n_alert_bars, rate."""
    key = ("substr(minute, 1, 10), substr(minute, 12, 2) || CASE WHEN substr(minute, 15, 2) < '30' THEN ':00' ELSE ':30' END")
    bars = {(d, b): n for d, b, n in conn.execute(f"SELECT {key}, COUNT(*) FROM metrics_1m GROUP BY 1, 2")}
    alerted = {(d, b): n for d, b, n in conn.execute(f"SELECT {key}, COUNT(*) FROM (SELECT DISTINCT symbol, minute FROM alerts) GROUP BY 1, 2")}
    return [{"day": d, "bin": b, "n_bars": n, "n_alert_bars": alerted.get((d, b), 0), "rate": 100.0 * alerted.get((d, b), 0) / n}
            for (d, b), n in sorted(bars.items())]
