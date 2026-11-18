"""Real run of the volume reconciliation against GET /api/v3/data/securitiesSummary (Market Data REST only).

    python scripts/reconcile_run.py --db PATH --date YYYY-MM-DD [--dry-run]

Run it only AFTER the collector has stopped: one apiKey = one session, and a token request while the collector is running would cut
the collector off. --dry-run prints the plan (indices, symbols, number of calls) with no token, no network and no table.
Keys come from SSI_API_KEY and SSI_API_SECRET (environment or the project .env) and are never printed. Never touches the Trading API.
The logic is in liquidity_lens.analytics.reconcile_run.
"""
from __future__ import annotations

import sys

from liquidity_lens.analytics.reconcile_run import main

if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")   # the report has Vietnamese text; a Windows pipe defaults to cp1252
    sys.exit(main())
