"""Data validation report (Task 5): coverage, quality, volume reconciliation, spread_ticks integrity, z-score variants, tests. Read-only on the database.

`run_all` computes every table (heavy: a few minutes on the full database) and writes CSV files and `validation_summary.md` to docs/validation/; the dashboard page
"Kiểm chứng dữ liệu" only READS these files (`load_report`), so opening the page does no heavy work. scripts/run_validation.py is the command line.
Reuses analytics/report_tables.py (flag counts), reconcile.py (securitiesSummary), gap_report.py (connection gaps), tick_check.py (spread_ticks) and validation.py.
"""
from __future__ import annotations

import ast
import json
import re
import sqlite3
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from liquidity_lens import config
from liquidity_lens.analytics import gap_report, reconcile, report_tables, tick_check
from liquidity_lens.analytics import validation as val

ROOT = Path(__file__).resolve().parents[3]
REPORT_DIR = ROOT / "docs" / "validation"
FILES = {
    "coverage_board": "coverage_by_session_board.csv", "coverage_symbol": "coverage_by_symbol.csv", "gaps": "connection_gaps.csv", "quality": "data_quality.csv",
    "reconcile_days": "volume_reconcile.csv", "reconcile_symbol": "volume_reconcile_by_symbol.csv", "ticks": "spread_ticks_quality.csv", "ticks_raw": "spread_ticks_raw_check.csv",
    "zscore": "zscore_methods_summary.csv", "tests": "pytest_summary.csv", "functions": "tested_functions.csv",
    # written by scripts/total_vol_gaps.py (read-only on the database), not by run_all; shown when the files exist
    "volgaps_board": "total_vol_gaps_by_board.csv", "volgaps_reconcile": "total_vol_gaps_reconcile.csv",
}
VOLGAPS_COLUMNS = {
    "volgaps_board": {"day": "Ngày", "board": "Sàn", "n_gaps": "Số lần hụt", "n_symbols": "Số mã", "gap_shares": "Cổ phiếu hụt", "est_value": "Giá trị ước tính (đồng)"},
    "volgaps_reconcile": {"symbol": "Mã", "board": "Sàn", "ws_qty": "KL websocket", "rest_total_match": "totalMatch (REST)", "diff": "Chênh", "gap_shares": "Khoảng hụt total_vol",
                          "residual": "Phần dư", "explained": "Giải thích hết", "last_total_vol": "total_vol cuối ngày", "day": "Ngày"},
}


def volgaps_vietnamese(name: str, df: pd.DataFrame) -> pd.DataFrame:
    """The total_vol gap tables with Vietnamese column names; the boolean "explained" shows as có / không."""
    out = df.rename(columns=VOLGAPS_COLUMNS[name])
    if "Giải thích hết" in out:
        out["Giải thích hết"] = out["Giải thích hết"].map(lambda x: "có" if str(x).lower() in ("true", "1") else "không")
    return out


# ------------------------------------------------------------------------------------------------ coverage
def expected_minutes(board: str | None) -> int:
    """Number of minutes of continuous matching of a board (config.CONTINUOUS_WINDOWS_BY_BOARD; HOSE is the default for an unknown board)."""
    windows = config.CONTINUOUS_WINDOWS_BY_BOARD.get(board or "HOSE", config.CONTINUOUS_WINDOWS)
    return sum((e.hour * 60 + e.minute) - (b.hour * 60 + b.minute) for b, e in windows)


def coverage_by_symbol(conn: sqlite3.Connection) -> pd.DataFrame:
    """Per day and symbol: minute bars stored, minutes of continuous matching of its board, and the share of them that have a bar (capped at 100)."""
    boards = dict(conn.execute("SELECT symbol, board FROM symbol_board").fetchall())
    rows = conn.execute("SELECT substr(minute, 1, 10) AS day, symbol, COUNT(*) AS bars FROM metrics_1m GROUP BY 1, 2 ORDER BY 1, 2").fetchall()
    df = pd.DataFrame([tuple(r) for r in rows], columns=["day", "symbol", "bars"])
    df["board"] = df["symbol"].map(boards)
    df["expected"] = [expected_minutes(b) for b in df["board"]]
    df["coverage_pct"] = (100.0 * df["bars"] / df["expected"]).clip(upper=100.0)
    return df[["day", "board", "symbol", "bars", "expected", "coverage_pct"]]


def coverage_by_board(by_symbol: pd.DataFrame, conn: sqlite3.Connection) -> pd.DataFrame:
    """Per day and board: symbols with at least one bar, symbols of the board in symbol_board, mean and median coverage, symbols under 50% coverage, and a note for a
    day with known lost data (config.KNOWN_DATA_LOSS)."""
    listed = dict(conn.execute("SELECT board, COUNT(*) FROM symbol_board GROUP BY board").fetchall())
    out = []
    for (day, board), g in by_symbol.groupby(["day", "board"], dropna=False):
        out.append({"day": day, "board": board, "symbols_with_bars": len(g), "symbols_listed": listed.get(board), "mean_coverage_pct": g["coverage_pct"].mean(),
                    "median_coverage_pct": g["coverage_pct"].median(), "symbols_under_50pct": int((g["coverage_pct"] < 50).sum()), "note": config.KNOWN_DATA_LOSS.get(day, "")})
    return pd.DataFrame(out, columns=["day", "board", "symbols_with_bars", "symbols_listed", "mean_coverage_pct", "median_coverage_pct", "symbols_under_50pct", "note"])


def connection_gaps(conn: sqlite3.Connection) -> pd.DataFrame:
    """Gaps of the WebSocket connection of each stored day (analytics/gap_report.py), with the seconds that fall inside trading time."""
    rows = []
    for (day,) in conn.execute("SELECT DISTINCT substr(minute, 1, 10) FROM metrics_1m ORDER BY 1").fetchall():
        for g in gap_report.trading_gaps(conn, date.fromisoformat(day)):
            rows.append({"day": day, "start": g.start, "end": g.end, "seconds": g.seconds, "lost_seconds_in_trading_time": g.lost_seconds, "cause": g.cause})
    return pd.DataFrame(rows, columns=["day", "start", "end", "seconds", "lost_seconds_in_trading_time", "cause"])


# ------------------------------------------------------------------------------------------------ quality
def quality_table(conn: sqlite3.Connection) -> pd.DataFrame:
    """Per day: snapshots, snapshots with an empty side (EMPTY_BID, EMPTY_ASK) or a crossed book (CROSSED) and the other quality flags (report_tables.data_quality), plus
    - same_timestamp_groups: (symbol, timestamp) pairs that have more than one snapshot. NOT an error: the exchange timestamp has a one second resolution, so several
      updates of the book share it with different levels;
    - identical_snapshots: snapshots beyond the first that are identical in symbol, timestamp, every price and quantity and the number of levels (a real duplicate; the
      minute bars take the last snapshot of the minute, so a duplicate changes no number);
    - duplicate_trades: trade rows identical in every field; bad_trades: trade rows with a price or quantity of 0 or less."""
    days = [r[0] for r in conn.execute("SELECT DISTINCT substr(minute, 1, 10) FROM metrics_1m ORDER BY 1").fetchall()]
    t = report_tables.data_quality(conn, days)
    df = pd.DataFrame(t.as_dicts())[["day", "snapshots", "empty_bid", "empty_ask", "crossed", "bid_order", "ask_order", "out_of_band", "off_tick", "bad_qty", "dropped"]]
    same_ts, identical, dup_trade, bad_trade = [], [], [], []
    levels = "bid_p1, bid_p2, bid_p3, bid_q1, bid_q2, bid_q3, ask_p1, ask_p2, ask_p3, ask_q1, ask_q2, ask_q3, n_bids, n_asks"
    for day in df["day"]:
        lo, hi = day, day + "T99"
        same_ts.append(conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM book_snapshot WHERE ts >= ? AND ts < ? GROUP BY symbol, ts HAVING COUNT(*) > 1)", (lo, hi)).fetchone()[0])
        identical.append(conn.execute(f"SELECT COALESCE(SUM(n - 1), 0) FROM (SELECT COUNT(*) AS n FROM book_snapshot WHERE ts >= ? AND ts < ? "
                                      f"GROUP BY symbol, ts, {levels} HAVING COUNT(*) > 1)", (lo, hi)).fetchone()[0])
        dup_trade.append(conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM trade_tick WHERE ts >= ? AND ts < ? GROUP BY symbol, ts, price, qty, side, total_vol HAVING COUNT(*) > 1)",
                                      (lo, hi)).fetchone()[0])
        bad_trade.append(conn.execute("SELECT COUNT(*) FROM trade_tick WHERE ts >= ? AND ts < ? AND (price <= 0 OR qty <= 0)", (lo, hi)).fetchone()[0])
    df["same_timestamp_groups"], df["identical_snapshots"], df["duplicate_trades"], df["bad_trades"] = same_ts, identical, dup_trade, bad_trade
    return df.rename(columns={"dropped": "repeated_quote_frames_not_stored"})


# ------------------------------------------------------------------------------------------------ volume reconciliation
def reconcile_by_symbol(conn: sqlite3.Connection) -> pd.DataFrame:
    """Per day and symbol of daily_summary: the quantity of the websocket (sum of trade_tick.qty), totalMatch of securitiesSummary, the difference in shares and in %."""
    days = [r[0] for r in conn.execute("SELECT DISTINCT trading_date FROM daily_summary ORDER BY 1").fetchall()] if _has(conn, "daily_summary") else []
    rows = []
    for day in days:
        for r in reconcile.reconcile_day(conn, date.fromisoformat(day)):
            if r.kind == "symbol":
                rows.append({"day": day, "symbol": r.code, "board": r.board, "ws_qty": r.ws_qty, "total_match": r.rest_qty, "diff": r.diff, "rel_diff_pct": 100.0 * r.rel_diff,
                             "match": bool(r.match), "note": config.KNOWN_DATA_LOSS.get(day, "") if not r.match else ""})
    return pd.DataFrame(rows, columns=["day", "symbol", "board", "ws_qty", "total_match", "diff", "rel_diff_pct", "match", "note"])


def _has(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone() is not None


# ------------------------------------------------------------------------------------------------ spread_ticks
def ticks_raw_check(conn: sqlite3.Connection) -> pd.DataFrame:
    """spread_ticks recomputed from the original bid1 and ask1 of book_snapshot (tick_check.verify_from_snapshots), per board and in total (last row):
    bars checked, bars whose stored value differs from the recomputed one, bars whose recomputed value is not a whole number."""
    raw = tick_check.verify_from_snapshots(conn)
    raw = raw.assign(not_integer=(raw["ticks_raw"] - raw["ticks_raw"].round()).abs() > tick_check.TOL, differs=~raw["stored_ok"])
    g = raw.groupby("board", dropna=False)
    out = pd.DataFrame({"bars": g.size(), "stored_differs": g["differs"].sum().astype(int), "not_integer": g["not_integer"].sum().astype(int)}).reset_index()
    total = {"board": "(tất cả)", "bars": int(out["bars"].sum()), "stored_differs": int(out["stored_differs"].sum()), "not_integer": int(out["not_integer"].sum()),
             "bars_without_snapshot_found": int(raw.attrs.get("n_unmatched", 0))}
    return pd.concat([out, pd.DataFrame([total])], ignore_index=True)


# ------------------------------------------------------------------------------------------------ z-score variants
def zscore_summary(path: Path) -> pd.DataFrame:
    """The long comparison table of scripts/compare_zscore_methods.py as one wide table: one row per measure, day and scope, one column per variant."""
    if not path.is_file():
        return pd.DataFrame()
    d = pd.read_csv(path)
    wide = d.pivot_table(index=["scope", "measure", "day"], columns="variant", values="value", aggfunc="first").reset_index()
    wide.columns.name = None
    return wide


# ------------------------------------------------------------------------------------------------ tests
def tested_functions(src_dir: Path, tests_dir: Path, packages: tuple[str, ...] = ("finance", "analytics")) -> pd.DataFrame:
    """Public top-level functions of the calculation packages and how many test files mention them by name."""
    tests = [p.read_text(encoding="utf-8") for p in sorted(tests_dir.glob("test_*.py"))]
    rows = []
    for pkg in packages:
        for path in sorted((src_dir / pkg).glob("*.py")):
            if path.name == "__init__.py":
                continue
            for node in ast.parse(path.read_text(encoding="utf-8")).body:
                if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                    n = sum(1 for t in tests if re.search(rf"\b{re.escape(node.name)}\b", t))
                    rows.append({"module": f"{pkg}/{path.name}", "function": node.name, "test_files": n, "tested": n > 0})
    return pd.DataFrame(rows, columns=["module", "function", "test_files", "tested"])


def _pytest_output(root: Path, run: bool) -> str:
    args = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"] + ([] if run else ["--collect-only"])
    return subprocess.run(args, cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=1800).stdout


def pytest_summary(root: Path, run: bool = False) -> tuple[pd.DataFrame, dict]:
    """Tests per file from `pytest --collect-only` and, with run=True, the result line of a full run ("845 passed in 84s")."""
    collected = _pytest_output(root, False)
    counts: dict[str, int] = {}
    for line in collected.splitlines():
        m = re.match(r"^(tests/[^:\s]+\.py)::", line.strip())
        if m:
            counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    per_file = pd.DataFrame(sorted(counts.items()), columns=["file", "tests"])
    result = ""
    if run:
        tail = [x for x in _pytest_output(root, True).splitlines() if re.search(r"\d+ (passed|failed)", x)]
        result = tail[-1].strip() if tail else "no result line"
    return per_file, {"collected": int(per_file["tests"].sum()), "result": result}


# ------------------------------------------------------------------------------------------------ write and read
VI = {
    "day": "Ngày", "board": "Sàn", "symbol": "Mã", "bars": "Số thanh phút", "expected": "Số phút khớp liên tục", "coverage_pct": "Độ phủ (%)",
    "symbols_with_bars": "Số mã có thanh", "symbols_listed": "Số mã trong symbol_board", "mean_coverage_pct": "Độ phủ trung bình (%)", "median_coverage_pct": "Độ phủ trung vị (%)",
    "symbols_under_50pct": "Số mã độ phủ dưới 50%", "note": "Ghi chú", "start": "Bắt đầu", "end": "Kết thúc", "seconds": "Số giây", "lost_seconds_in_trading_time": "Giây mất trong giờ giao dịch",
    "cause": "Nguyên nhân", "snapshots": "Snapshot", "empty_bid": "EMPTY_BID (thiếu phía mua)", "empty_ask": "EMPTY_ASK (thiếu phía bán)", "crossed": "CROSSED (sổ chéo)",
    "bid_order": "BID_ORDER", "ask_order": "ASK_ORDER", "out_of_band": "OUT_OF_BAND", "off_tick": "OFF_TICK", "bad_qty": "BAD_QTY", "repeated_quote_frames_not_stored": "Khung quote lặp không lưu",
    "same_timestamp_groups": "Cặp (mã, thời điểm) có nhiều snapshot (bình thường: timestamp theo giây)", "identical_snapshots": "Snapshot dư, trùng hệt mọi mức giá", "duplicate_trades": "Bản ghi trade trùng hệt", "bad_trades": "Trade có giá hoặc KL <= 0",
    "ws_qty": "KL websocket (cp)", "total_match": "totalMatch (cp)", "diff": "Chênh lệch (cp)", "rel_diff_pct": "Chênh lệch (%)", "match": "Khớp đúng",
    "stored_differs": "Giá trị lưu khác tính lại", "not_integer": "Không nguyên", "bars_without_snapshot_found": "Thanh không tìm thấy snapshot",
    "n": "Số thanh", "non_integer_pct": "Không nguyên (%)", "below_1_pct": "Dưới 1 bước (%)", "eq1_pct": "1 bước (%)", "eq2_pct": "2 bước (%)", "eq3_pct": "3 bước (%)", "ge4_pct": "Từ 4 bước (%)",
    "module": "Module", "function": "Hàm", "test_files": "Số file test nhắc tới", "tested": "Có test", "file": "File test", "tests": "Số test",
}


def run_all(conn: sqlite3.Connection, out_dir: Path, root: Path = ROOT, run_tests: bool = False, db_path: str = "", now: datetime | None = None) -> dict[str, Path]:
    """Compute every table and write the CSV files and validation_summary.md into `out_dir`. Returns {name: path}."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now(config.TZ)
    by_symbol = coverage_by_symbol(conn)
    frames = {
        "coverage_board": coverage_by_board(by_symbol, conn), "coverage_symbol": by_symbol, "gaps": connection_gaps(conn), "quality": quality_table(conn),
        "reconcile_symbol": reconcile_by_symbol(conn), "ticks": tick_check.tick_quality(conn), "ticks_raw": ticks_raw_check(conn),
        "zscore": zscore_summary(out_dir / "zscore_methods_comparison.csv"), "functions": tested_functions(root / "src" / "liquidity_lens", root / "tests"),
    }
    tests, tests_meta = pytest_summary(root, run_tests)
    frames["tests"] = tests
    written: dict[str, Path] = {}
    for name, df in frames.items():
        if df is None or (df.empty and name != "gaps"):
            continue
        path = out_dir / FILES[name]
        df.rename(columns=VI).to_csv(path, index=False, encoding="utf-8-sig")
        written[name] = path
    rec = pd.DataFrame(val.volume_reconcile_table(conn))
    if not rec.empty:
        val.write_volume_reconcile_csv(rec.to_dict("records"), out_dir / FILES["reconcile_days"])
        written["reconcile_days"] = out_dir / FILES["reconcile_days"]
    meta = {"generated_at": now.isoformat(timespec="seconds"), "database": db_path, "days": sorted(by_symbol["day"].unique().tolist()), "tests_collected": tests_meta["collected"],
            "tests_result": tests_meta["result"]}
    (out_dir / "validation_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "validation_summary.md").write_text(summary_markdown(out_dir, meta), encoding="utf-8")
    written["summary"] = out_dir / "validation_summary.md"
    return written


MISSING = "—"

ZSCORE_SCOPE_VI = {"all": "Tất cả", "obi3": "OBI3", "spread_bps": "Spread (bps)", "volume": "Khối lượng"}
ZSCORE_MEASURE_VI = {
    "alerts": "Số cảnh báo", "ALERT": "Số cảnh báo mức ALERT", "WATCH": "Số cảnh báo mức WATCH", "episodes": "Số đợt cảnh báo", "symbols_with_alert": "Số mã có cảnh báo",
    "watch_p95": "Ngưỡng WATCH (p95 của |z|)", "alert_p99": "Ngưỡng ALERT (p99 của |z|)", "max_abs_z": "|z| lớn nhất", "bars_abs_z_gt_50": "Số thanh phút có |z| > 50",
    "n_z": "Số thanh phút có z",
}
ZSCORE_VARIANT_VI = {"0": "(0) Cũ, trước Task 3", "a": "(a) z chuẩn, chưa có sàn mới", "b": "(b) z vững (trung vị/MAD)", "c": "(c) z chuẩn, sàn mới"}
ZSCORE_LEGEND = (
    "(0) Cũ: trạng thái trước Task 3 (z chuẩn, mọi lần vượt ngưỡng đều là cảnh báo, chưa có điều kiện 2 phút liên tiếp và GTGD tối thiểu).",
    "(a) z chuẩn như cũ, chưa có sàn mẫu số mới (chỉ có sàn spread 10% từ trước).",
    "(b) z vững: trung vị và MAD thay cho trung bình và độ lệch chuẩn (không dùng mặc định vì MAD gần 0 trên chuỗi thưa làm z nổ).",
    "(c) z chuẩn kèm sàn mẫu số mới. Cột (c) của bảng này là c với sàn spread p10, số liệu lịch sử của ngày 23/11; phương pháp chính thức hiện nay là c với sàn bước giá "
    "(spread không nhỏ hơn 1 bước giá), nên số cảnh báo của trang Cảnh báo khác cột này.",
)


def zscore_vietnamese(df: pd.DataFrame) -> pd.DataFrame:
    """The z-score comparison table with Vietnamese column names and labels (scope, measure, variants 0/a/b/c); names already translated are left as they are."""
    out = df.copy()
    out.columns = [ZSCORE_VARIANT_VI.get(str(c), {"scope": "Phạm vi", "measure": "Chỉ tiêu", "day": "Ngày"}.get(str(c), c)) for c in out.columns]
    if "Phạm vi" in out:
        out["Phạm vi"] = out["Phạm vi"].map(lambda x: ZSCORE_SCOPE_VI.get(x, x))
    if "Chỉ tiêu" in out:
        out["Chỉ tiêu"] = out["Chỉ tiêu"].map(lambda x: ZSCORE_MEASURE_VI.get(x, x))
    return out


def _cell(x, ints: bool) -> str:
    if pd.isna(x):
        return MISSING
    if isinstance(x, str):
        return x if x != "" else MISSING
    return f"{int(x)}" if float(x) == int(x) else f"{x:.2f}"


def _display(df: pd.DataFrame) -> pd.DataFrame:
    """For the page: floats to two decimals; every missing value (None, NaN, empty text) shows as a dash "—", never as None or an empty cell. A numeric column
    that has a missing value becomes text (whole numbers without decimals, the others with two), because a number column cannot hold a dash; a complete one stays numeric."""
    df = df.round(2)
    for c in df.columns:
        col = df[c]
        if not pd.api.types.is_numeric_dtype(col) or col.isna().all():
            df[c] = col.astype(object).map(lambda x: _cell(x, False))
        elif col.isna().any():
            ints = bool(((col.dropna() % 1) == 0).all())
            df[c] = col.astype(object).map(lambda x, ints=ints: _cell(x, ints))
    return df


def load_report(out_dir: Path = REPORT_DIR) -> tuple[dict[str, pd.DataFrame], dict]:
    """The tables written by run_all (display-ready, Vietnamese headers) and validation_meta.json; ({}, {}) when the directory has no report."""
    out_dir = Path(out_dir)
    def read(name: str, fn: str) -> pd.DataFrame:
        df = pd.read_csv(out_dir / fn, encoding="utf-8-sig")
        if name == "zscore":
            return zscore_vietnamese(df)
        return volgaps_vietnamese(name, df) if name in VOLGAPS_COLUMNS else df

    frames = {name: _display(read(name, fn)) for name, fn in FILES.items() if (out_dir / fn).is_file()}
    meta_path = out_dir / "validation_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    return frames, meta


def _md(df: pd.DataFrame, limit: int = 30) -> str:
    if df is None or df.empty:
        return "_(không có dữ liệu)_\n"
    d = df.head(limit)
    cols = [str(c) for c in d.columns]
    fmt = lambda x: "" if pd.isna(x) else (f"{x:,.2f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x))  # noqa: E731
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(fmt(x) for x in row) + " |" for row in d.itertuples(index=False)]
    more = f"\n_(hiển thị {limit} trên {len(df)} dòng; đủ trong file CSV)_\n" if len(df) > limit else "\n"
    return "\n".join(lines) + more


def source_text(meta: dict, mark: str = "") -> str:
    """Where a report comes from: "tạo lúc <time> từ <database>", or only "từ <database>" when the report carries no generation time."""
    made = meta.get("generated_at")
    source = f"từ {mark}{meta.get('database') or '?'}{mark}"
    return f"tạo lúc {made} {source}" if made else source


OUT_OF_SAMPLE_FILES = ("13_vuot_nguong_theo_san.csv", "05_canh_bao.csv")


def load_out_of_sample(root: Path = ROOT) -> tuple[pd.DataFrame | None, pd.DataFrame | None, str]:
    """Exported tables 13 (share of bars over the thresholds) and 05 (alerts) from the newest reports/tables* folder that has both, and that folder
    relative to `root`; (None, None, "") when no folder has them."""
    for folder in sorted((Path(root) / "reports").glob("tables*"), reverse=True):
        if all((folder / f).is_file() for f in OUT_OF_SAMPLE_FILES):
            t13, t05 = (pd.read_csv(folder / f, encoding="utf-8-sig") for f in OUT_OF_SAMPLE_FILES)
            return t13, t05, folder.relative_to(root).as_posix()
    return None, None, ""


def load_volume_gaps(out_dir: Path | None = None) -> pd.DataFrame | None:
    """The measured total_vol gaps of the reconciled symbols (total_vol_gaps_reconcile.csv of scripts/total_vol_gaps.py: day, symbol, diff, gap_shares,
    residual, ...) from a report folder; None when the folder has no such file."""
    path = Path(out_dir or REPORT_DIR) / FILES["volgaps_reconcile"]
    return pd.read_csv(path, encoding="utf-8-sig") if path.is_file() else None


def load_reconcile(out_dir: Path | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The reconciliation tables of a report folder in the shape of view_logic.volume_sentence: per day (day, n_match, n_total, note) and the symbols that
    do not match (day, symbol, diff). A missing file gives an empty frame."""
    out_dir = Path(out_dir or REPORT_DIR)
    days = pd.DataFrame(columns=["day", "n_match", "n_total", "note"])
    bad = pd.DataFrame(columns=["day", "symbol", "diff"])
    path = out_dir / FILES["reconcile_days"]
    if path.is_file():
        days = pd.read_csv(path, encoding="utf-8-sig").rename(columns=dict(zip(val.VOLUME_RECONCILE_HEADER, days.columns)))
        days["note"] = days["note"].astype("object").fillna("")      # an all-empty column is read as numbers
    path = out_dir / FILES["reconcile_symbol"]
    if path.is_file():
        rows = pd.read_csv(path, encoding="utf-8-sig").rename(columns={VI[c]: c for c in ("day", "symbol", "diff", "match")})
        bad = rows.loc[~rows["match"].astype(str).str.lower().isin(("true", "1")), ["day", "symbol", "diff"]].reset_index(drop=True)
    return days, bad


def summary_markdown(out_dir: Path, meta: dict) -> str:
    frames, _ = load_report(out_dir)
    f = lambda k: frames.get(k, pd.DataFrame())  # noqa: E731
    tests = f("tests")
    funcs = f("functions")
    n_tested = int(funcs["Có test"].sum()) if not funcs.empty else 0
    source = source_text(meta, mark="`")
    return "\n".join([
        "# Kiểm chứng dữ liệu (Liquidity Lens)", "",
        f"{source[0].upper()}{source[1:]}; các ngày: {', '.join(meta.get('days', []))}. Mọi bảng chỉ đọc từ cơ sở dữ liệu thu được; "
        "dữ liệu mẫu trong `tests/fixtures/` không được dùng ở đây.", "",
        "## 1. Độ phủ theo phút", "Độ phủ = số thanh phút có snapshot dùng được / số phút khớp liên tục của sàn "
        "(HOSE 225, HNX 240, UPCOM 270 phút); chỉ tính mã có ít nhất một thanh. **Độ phủ thấp ở phần lớn mã không phải mất dữ liệu:** thanh phút chỉ có khi sổ lệnh đổi trong phút "
        "(không điền tiếp), nên mã ít giao dịch có ít thanh; độ phủ đo mức hoạt động của sổ lệnh. Dữ liệu bị mất được ghi ở cột Ghi chú và bảng khoảng đứt kết nối.", "", _md(f("coverage_board")),
        "### Khoảng đứt kết nối", "", _md(f("gaps")),
        "## 2. Chất lượng dữ liệu", "", _md(f("quality")),
        "## 3. Đối chiếu khối lượng với securitiesSummary", "**Giới hạn:** chỉ 15 mã mỗi ngày (5 mã có giá trị khớp cao nhất mỗi sàn) được đối chiếu, nên kết quả không nói gì về các mã còn lại.", "",
        _md(f("reconcile_days")), "### Chênh lệch theo mã", "", _md(f("reconcile_symbol")),
        "## 4. Tính nguyên của spread_ticks", "", _md(f("ticks")), "### Tính lại từ bid1 và ask1 gốc", "", _md(f("ticks_raw")),
        "## 5. So sánh 3 phương án z-score", "(0) trước Task 3; (a) chuẩn không sàn mới; (b) vững; (c) chuẩn có sàn mới. Số cảnh báo, số đợt, số ALERT, số mã, |z| lớn nhất, số bar |z| > 50.", "",
        _md(f("zscore"), 60),
        "## 6. Kiểm thử", f"Số test thu thập được: {meta.get('tests_collected', 0)}; kết quả lần chạy: {meta.get('tests_result') or '(chưa chạy trong lần xuất này)'}. "
        f"Hàm tính toán công khai có test nhắc tới: {n_tested}/{len(funcs)}.", "", _md(tests, 60), "",
    ])
