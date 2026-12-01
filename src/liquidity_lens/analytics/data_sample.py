"""data_sample/: a small SQLite database cut from a collected database, for the submission (scripts/build_data_sample.py).

It keeps the project schema untouched and holds REAL collected rows (not fixtures) of a few dozen symbols and a few days, enough for the
dashboard and the queries to run. raw_message is left empty (it is by far the largest table and the dashboard does not need it), so the
connection status of the dashboard shows "no data yet". The source database is opened read-only and is never modified.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

from liquidity_lens.analytics.materialize import ensure_metrics_columns
from liquidity_lens.analytics import reconcile as rc
from liquidity_lens.data import symbol_board as sb
from liquidity_lens.data.store import init_db

SAMPLE_DB_NAME = "liquidity_lens_sample.db"
MAX_BYTES = 200 * 1024 * 1024       # size limit chosen for the sample; the exam states no limit on the submission size
PER_BOARD = {"HOSE": 14, "HNX": 13, "UPCOM": 13}     # 40 symbols
SYMBOL_TABLES = (("book_snapshot", "ts"), ("trade_tick", "ts"), ("metrics_1m", "minute"), ("alerts", "minute"))
DAY_TABLES = (("session_flag", "ts"), ("collector_events", "ts"))
INFO_TABLE = "data_sample_info"       # additive table of the SAMPLE database only (project schema untouched): marks it as a sample
COUNTED = ("book_snapshot", "trade_tick", "session_flag", "metrics_1m", "alerts", "collector_events", "daily_summary", "symbol_board")


class SampleTooLarge(Exception):
    pass


@dataclass
class SampleResult:
    symbols: list[str]
    counts: dict[str, int]
    size_bytes: int
    by_board: dict[str, int] = field(default_factory=dict)
    days: tuple[str, ...] = ()


def _day_clause(col: str, days: Sequence[str]) -> tuple[str, list[str]]:
    return "(" + " OR ".join(f"{col} LIKE ?" for _ in days) + ")", [d + "%" for d in days]


def choose_symbols(conn: sqlite3.Connection, days: Sequence[str], per_board: Mapping[str, int] = PER_BOARD) -> list[str]:
    """Per board: first the symbols reconciled with securitiesSummary (daily_summary, kind symbol), then the largest traded value
    (sum of price * qty in trade_tick) over `days`. Only symbols with a board in symbol_board are chosen. Sorted."""
    board = {r[0]: r[1] for r in conn.execute("SELECT symbol, board FROM symbol_board")}
    clause, args = _day_clause("ts", days)
    value = {r[0]: r[1] or 0 for r in conn.execute(f"SELECT symbol, SUM(price * qty) FROM trade_tick WHERE {clause} GROUP BY symbol", args)}
    reconciled: set[str] = set()
    try:
        c2, a2 = _day_clause("trading_date", days)
        reconciled = {r[0] for r in conn.execute(f"SELECT DISTINCT code FROM daily_summary WHERE kind = 'symbol' AND {c2}", a2)}
    except sqlite3.OperationalError:
        pass
    mc, ma = _day_clause("minute", days)
    active = {r[0] for r in conn.execute(f"SELECT DISTINCT symbol FROM metrics_1m WHERE {mc}", ma)}    # with minute bars but no trade
    chosen: list[str] = []
    for b, n in per_board.items():
        pool = [s for s in value | dict.fromkeys(active | reconciled, 0) if board.get(s) == b]
        pool.sort(key=lambda s: (s not in reconciled, -value.get(s, 0), s))
        chosen += pool[:n]
    return sorted(chosen)


def _readme(result: SampleResult) -> str:
    boards = ", ".join(f"{b} {n}" for b, n in result.by_board.items())
    counts = "\n".join(f"- `{t}`: {n:,} dòng".replace(",", ".") for t, n in result.counts.items())
    days = ", ".join(result.days)
    return f"""# data_sample: dữ liệu mẫu rút gọn từ dữ liệu thu thật

**trích từ dữ liệu thu ngày 18-19/11/2026, {len(result.symbols)} mã, không phải toàn bộ.**

Đây là dữ liệu thật do collector thu từ SSI FastConnect Data (WebSocket) và bảng `securitiesSummary` (REST), không phải fixture của test và
không phải dữ liệu bịa. Chỉ là một phần nhỏ để người chấm chạy được dashboard và các truy vấn mà không cần thu lại. Số liệu thị trường này
chỉ dùng cho học tập và kiểm chứng đồ án.

- Ngày: {days}. Giờ lưu theo Asia/Ho_Chi_Minh.
- Mã: {len(result.symbols)} mã ({boards}); danh sách ở `symbols.txt`. Chọn theo từng sàn: ưu tiên các mã dùng để đối chiếu với `securitiesSummary`,
  rồi các mã có giá trị khớp cao nhất trong hai ngày. Mã còn lại của thị trường không có trong gói này.
- File: `{SAMPLE_DB_NAME}` (SQLite, schema giữ nguyên như dự án, thêm một bảng nhỏ `{INFO_TABLE}` để dashboard nhận biết đây là DB mẫu;
  kích thước {result.size_bytes / 1024 / 1024:.1f} MB). Giới hạn kích thước mặc định của script là {MAX_BYTES // 1024 // 1024} MB (chọn khi thiết kế): đề thi không nêu
  giới hạn dung lượng nộp bài; đổi bằng `--max-mb`.

Số dòng mỗi bảng:
{counts}

Giới hạn cần biết:
- Bảng `raw_message` (khung thô) để trống nên thanh trạng thái của dashboard ghi "DB mẫu: không có luồng trực tiếp"; không ảnh hưởng đến các trang còn lại.
- `metrics_1m`, `alerts` của các mã được chọn giữ nguyên giá trị đã tính trên toàn bộ thị trường. Ngưỡng cảnh báo hiển thị trên dashboard được tính lại
  từ z-score còn trong mẫu này, nên có thể khác ngưỡng của toàn bộ dữ liệu (`docs/design.md` mục 2.1); ngưỡng vẫn là tạm thời.
- `collector_events` và `session_flag` giữ đủ các ngày trên, gồm cả các sự kiện kết nối.
- `daily_summary` chỉ có các mã trong mẫu và ba chỉ số (VNINDEX, HNXINDEX, UPCOMINDEX); chênh lệch của chỉ số chỉ được ghi lại, không dùng làm bằng chứng.
- Không có số liệu của ngày 20/11 (phiên có gián đoạn 13:00-14:18) trong mẫu này.

Chạy dashboard với mẫu: đặt biến môi trường `LL_DB_PATH` trỏ tới `data_sample/{SAMPLE_DB_NAME}` rồi `streamlit run src/liquidity_lens/app/dashboard.py --server.address localhost`
(hoặc nhập đường dẫn ở ô "Cơ sở dữ liệu SQLite" trên thanh bên).
"""


def _common_columns(conn: sqlite3.Connection, table: str) -> str:
    """Columns that exist in both the sample table and the attached source table (the source may be older or newer than the sample schema)."""
    mine = [r[1] for r in conn.execute(f"PRAGMA main.table_info({table})")]
    theirs = {r[1] for r in conn.execute(f"PRAGMA src.table_info({table})")}
    return ", ".join(c for c in mine if c in theirs)


def build_data_sample(source: str | Path, out_dir: str | Path, days: Sequence[str] = ("2026-11-18", "2026-11-19"),
                      per_board: Mapping[str, int] = PER_BOARD, max_bytes: int = MAX_BYTES) -> SampleResult:
    """Cut `source` (opened read-only) into out_dir/SAMPLE_DB_NAME plus symbols.txt and README.md. Raises SampleTooLarge (nothing left) when
    the database is bigger than `max_bytes`."""
    source, out = Path(source), Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    target = out / SAMPLE_DB_NAME
    partial = out / (SAMPLE_DB_NAME + ".partial")
    for p in (target, partial):
        p.unlink(missing_ok=True)
    src_uri = f"{source.resolve().as_uri()}?mode=ro"
    ro = sqlite3.connect(src_uri, uri=True)
    try:
        symbols = choose_symbols(ro, days, per_board)
        board = {r[0]: r[1] for r in ro.execute("SELECT symbol, board FROM symbol_board")}
    finally:
        ro.close()
    prep = init_db(partial)                                     # the project schema, exactly as init_db creates it
    ensure_metrics_columns(prep)                                # plus the slippage columns of metrics_1m that the dashboard reads
    prep.execute(sb.DDL)
    rc.ensure_daily_summary(prep)
    prep.close()
    conn = sqlite3.connect(f"{partial.resolve().as_uri()}", uri=True)
    try:
        conn.execute("ATTACH DATABASE ? AS src", (src_uri,))
        marks = ",".join("?" * len(symbols)) or "NULL"
        with conn:
            conn.execute(f"INSERT INTO symbol_board SELECT * FROM src.symbol_board WHERE symbol IN ({marks})", symbols)
            for table, col in SYMBOL_TABLES:
                clause, args = _day_clause(col, days)
                cols = _common_columns(conn, table)
                conn.execute(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM src.{table} WHERE symbol IN ({marks}) AND {clause}", [*symbols, *args])
            for table, col in DAY_TABLES:
                clause, args = _day_clause(col, days)
                cols = _common_columns(conn, table)
                conn.execute(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM src.{table} WHERE {clause}", args)
            try:
                clause, args = _day_clause("trading_date", days)
                conn.execute(f"INSERT INTO daily_summary SELECT * FROM src.daily_summary WHERE {clause} AND "
                             f"(kind = 'index' OR code IN ({marks}))", [*args, *symbols])
            except sqlite3.OperationalError:
                pass                                            # the source has no daily_summary yet
            conn.execute(f"CREATE TABLE {INFO_TABLE} (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            conn.executemany(f"INSERT INTO {INFO_TABLE} VALUES (?, ?)", [("kind", "data_sample"), ("n_symbols", str(len(symbols))),
                                                                          ("days", ",".join(days))])
        conn.execute("DETACH DATABASE src")
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("VACUUM")
        counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in COUNTED}
    finally:
        conn.close()
    for suffix in ("-wal", "-shm"):
        Path(str(partial) + suffix).unlink(missing_ok=True)
    size = partial.stat().st_size
    if size > max_bytes:
        partial.unlink()
        raise SampleTooLarge(f"the sample is {size / 1024 / 1024:.1f} MB, over the limit of {max_bytes / 1024 / 1024:.1f} MB")
    partial.replace(target)
    by_board: dict[str, int] = {}
    for s in symbols:
        by_board[board.get(s, "?")] = by_board.get(board.get(s, "?"), 0) + 1
    result = SampleResult(symbols, counts, size, by_board, tuple(days))
    (out / "symbols.txt").write_text("\n".join(symbols) + "\n", encoding="utf-8")
    (out / "README.md").write_text(_readme(result), encoding="utf-8")
    return result
