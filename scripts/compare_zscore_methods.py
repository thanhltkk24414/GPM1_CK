"""Compare the z-score variants on the stored sessions. WRITES to the database it is given: pass a COPY, never the live database.

    python scripts/compare_zscore_methods.py --db COPY.db --reference ORIGINAL_BEFORE.db --out docs/validation/zscore_methods_comparison.csv

Variants (all with the alert rules of config: ALERT in 2 consecutive minutes, 0.5 billion VND of cumulative traded value; thresholds p95/p99 calibrated on
the sessions of config.CALIBRATION_DATES with the z-scores of the variant):
  a  standard z, the floors that existed before (spread: 10% of |mean|; volume and OBI3: none)
  b  robust z (median / 1.4826 MAD), floors: spread 10%, volume 10% and 1,000 shares, OBI3 none
  c  standard z + the new floors: OBI3 and spread_bps absolute floors (p10 of the rolling sigma), volume 10% and 1,000 shares
and, as a reference, "0" = the stored state of --reference (before Task 3: standard z, every threshold crossing is an alert, no liquidity rule).
For every variant and session: alerts, episodes, ALERT, WATCH, symbols with an alert; per metric: z-scores, largest |z|, bars with |z| > 50; the top 10 |z| of the
alerts of one day; the rows of one symbol (ACV by default).
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from liquidity_lens import config  # noqa: E402
from liquidity_lens.analytics import calibration as cal  # noqa: E402
from liquidity_lens.analytics.alerts import AlertRules  # noqa: E402
from liquidity_lens.analytics.materialize import materialize_metrics  # noqa: E402

DAYS = ("2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23")
Z = {"obi3": "z_obi3", "spread_bps": "z_spread_bps", "volume": "z_volume"}
VARIANTS = {
    "a": dict(zscore_method="standard", volume_sigma_floor_rel=0.0, volume_sigma_floor_abs=0.0, obi3_sigma_floor_abs=0.0, spread_sigma_floor_abs=0.0),
    "b": dict(zscore_method="robust", volume_sigma_floor_rel=0.10, volume_sigma_floor_abs=1000.0, obi3_sigma_floor_abs=0.0, spread_sigma_floor_abs=0.0),
    "c": dict(zscore_method="standard", volume_sigma_floor_rel=0.10, volume_sigma_floor_abs=1000.0, obi3_sigma_floor_abs=config.OBI3_SIGMA_FLOOR_ABS,
              spread_sigma_floor_abs=config.SPREAD_SIGMA_FLOOR_ABS_BPS),
}


def measure(conn: sqlite3.Connection, variant: str, thresholds) -> list[dict]:
    rows = []
    alerts = pd.read_sql_query("SELECT symbol, minute, metric, severity, z FROM alerts", conn)
    z = pd.read_sql_query("SELECT minute, z_obi3, z_spread_bps, z_volume FROM metrics_1m", conn)
    for day in DAYS:
        g = alerts[alerts["minute"].str.startswith(day)]
        base = dict(variant=variant, day=day)
        for name, val in (("alerts", len(g)), ("episodes", cal.count_episodes(zip(g["symbol"], g["metric"], g["minute"]))), ("ALERT", int((g["severity"] == "ALERT").sum())),
                          ("WATCH", int((g["severity"] == "WATCH").sum())), ("symbols_with_alert", int(g["symbol"].nunique()))):
            rows.append({**base, "scope": "all", "measure": name, "value": val})
        zd = z[z["minute"].str.startswith(day)]
        for metric, col in Z.items():
            a = zd[col].dropna().abs()
            for name, val in (("n_z", len(a)), ("max_abs_z", round(float(a.max()), 2) if len(a) else None), ("bars_abs_z_gt_50", int((a > 50).sum()))):
                rows.append({**base, "scope": metric, "measure": name, "value": val})
    if thresholds is not None:
        for metric, t in thresholds.by_metric.items():
            rows += [dict(variant=variant, day="calibration " + ",".join(thresholds.dates), scope=metric, measure="watch_p95", value=round(t.watch, 3)),
                     dict(variant=variant, day="calibration " + ",".join(thresholds.dates), scope=metric, measure="alert_p99", value=round(t.alert, 3))]
    return rows


def top10(conn: sqlite3.Connection, variant: str, day: str) -> pd.DataFrame:
    a = pd.read_sql_query("SELECT symbol, minute, metric, value, z, severity FROM alerts WHERE minute LIKE ?", conn, params=(day + "%",))
    a["abs_z"] = a["z"].abs()
    return a.sort_values("abs_z", ascending=False).head(10).drop(columns="abs_z").assign(variant=variant)


def symbol_rows(conn: sqlite3.Connection, variant: str, day: str, symbol: str) -> pd.DataFrame:
    """The alert rows of the symbol, and the z-scores of the minutes the project owner asked about (09:16-09:20 OBI3, 14:59 volume and spread)."""
    z = pd.read_sql_query("SELECT minute, obi3, spread_bps, volume, z_obi3, z_spread_bps, z_volume FROM metrics_1m WHERE symbol = ? AND minute LIKE ?", conn, params=(symbol, day + "%"))
    a = pd.read_sql_query("SELECT minute, metric, severity FROM alerts WHERE symbol = ? AND minute LIKE ?", conn, params=(symbol, day + "%"))
    out = []
    for hhmm, metric in [(f"09:{m}", "obi3") for m in range(16, 21)] + [("14:59", "volume"), ("14:59", "spread_bps")]:
        r = z[z["minute"].str[11:16] == hhmm]
        sev = a[(a["minute"].str[11:16] == hhmm) & (a["metric"] == metric)]["severity"]
        out.append(dict(variant=variant, symbol=symbol, minute=hhmm, metric=metric, value=float(r[metric].iloc[0]) if len(r) else None,
                        z=float(r[Z[metric]].iloc[0]) if len(r) and pd.notna(r[Z[metric]].iloc[0]) else None, severity=sev.iloc[0] if len(sev) else "no alert"))
    return pd.DataFrame(out)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--db", required=True, help="a COPY of the database: it is rewritten for every variant")
    p.add_argument("--reference", required=True, help="the database as it was before Task 3 (read-only)")
    p.add_argument("--out", default=str(ROOT / "docs" / "validation" / "zscore_methods_comparison.csv"))
    p.add_argument("--day", default="2026-11-23")
    p.add_argument("--symbol", default="ACV")
    p.add_argument("--only", default="", help="comma list of variants to run (default all)")
    args = p.parse_args(argv)
    rules = AlertRules.from_config()
    all_rows, tops, syms = [], [], []
    ref = sqlite3.connect(f"file:{Path(args.reference).as_posix()}?mode=ro", uri=True)
    ref.row_factory = sqlite3.Row
    all_rows += measure(ref, "0", cal.calibrate_thresholds(ref, list(config.CALIBRATION_DATES)))
    tops.append(top10(ref, "0", args.day))
    syms.append(symbol_rows(ref, "0", args.day, args.symbol))
    ref.close()
    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    for name, kw in VARIANTS.items():
        if args.only and name not in args.only.split(","):
            continue
        for day in DAYS:                                                    # the calibration day first: the others read its z-scores
            materialize_metrics(conn, date.fromisoformat(day), calibration_dates=list(config.CALIBRATION_DATES), alert_rules=rules, **kw)
        all_rows += measure(conn, name, cal.calibrate_thresholds(conn, list(config.CALIBRATION_DATES)))
        tops.append(top10(conn, name, args.day))
        syms.append(symbol_rows(conn, name, args.day, args.symbol))
        print("variant", name, "done", flush=True)
    conn.close()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(all_rows).to_csv(out, index=False, encoding="utf-8-sig")
    pd.concat(tops).to_csv(out.with_name(out.stem + f"_top10_{args.day}.csv"), index=False, encoding="utf-8-sig")
    pd.concat(syms).to_csv(out.with_name(out.stem + f"_{args.symbol}.csv"), index=False, encoding="utf-8-sig")
    print("written", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
