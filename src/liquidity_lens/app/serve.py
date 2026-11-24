"""Start the dashboard with a warm cache: the heavy queries of the first page run in a background thread while Streamlit starts, so the first visitor does
not wait for them.

    python -m liquidity_lens.app.serve [--db PATH] [--port 8501]

It is `streamlit run src/liquidity_lens/app/dashboard.py` plus the warm-up; the dashboard itself is unchanged and also works when started with `streamlit run`.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from liquidity_lens import config
from liquidity_lens.app.warmup import start_in_background

DASHBOARD = Path(__file__).with_name("dashboard.py")


def _run_streamlit(argv: list[str]) -> int:
    from streamlit.web import cli as stcli

    sys.argv = argv
    return stcli.main()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=str(config.DB_PATH))
    ap.add_argument("--port", type=int, default=8501)
    args = ap.parse_args(argv)
    os.environ["LL_DB_PATH"] = args.db                      # the dashboard reads the same path as its default ...
    config.DB_PATH = Path(args.db)                          # ... config was imported before the variable was set, so set the loaded value too
    start_in_background(args.db)
    return _run_streamlit(["streamlit", "run", str(DASHBOARD), "--server.headless", "true", "--server.port", str(args.port), "--browser.gatherUsageStats", "false"])


if __name__ == "__main__":
    raise SystemExit(main())
