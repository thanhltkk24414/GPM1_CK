"""Tables for the report, computed from the collected SQLite database and nothing else (no value is typed in by hand).

Read-only: the database is opened with SQLite URI ``mode=ro``. Each function returns a `Table`; `write_csv` and `render_markdown`
turn tables into files. Every table states its source (database tables and days) and its unit. A cell that cannot be computed
is left blank (None, an empty CSV field) and the reason is in the table notes; it is never filled with 0.

OBI and z-score are descriptive indicators here, not price forecasts; alerts are statistical anomalies.
"""
from __future__ import annotations

import csv
import math
import sqlite3
import statistics
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Callable, Iterable, Sequence

from liquidity_lens import config
from liquidity_lens.analytics import calibration as cal
from liquidity_lens.analytics import reconcile as rc
from liquidity_lens.analytics.alerts import METRICS, AlertRules, calibrate_threshold
from liquidity_lens.data.report import connection_gaps
from liquidity_lens.data.symbol_board import load_symbol_board

TOP_MIN_BARS = 30      # a symbol needs at least this many minute bars to enter the spread ranking
TOP_N = 10
SPREAD_FLOORS = (0.0, 0.05, 0.10)
VOLUME_NS = (0, 3, 5, 8)      # minimum traded bars in the window tried for the volume z (0 = no condition)
TRADING_SESSIONS = ((time(9, 0), time(11, 30)), (time(13, 0), time(15, 0)))   # morning and afternoon; the lunch break is not trading time
_RUN_EVENTS = ("COLLECTOR_START", "CONNECT", "CONNECT_FAILED", "DISCONNECT", "SESSION_SUMMARY", "STOPPED")
SAMPLE_IN, SAMPLE_OUT = "trong mẫu", "ngoài mẫu"
PROVISIONAL, FINAL = "tạm thời", "chính thức"


# ------------------------------------------------------------------------------------------------ plumbing
class DatabaseMissing(Exception):
    pass


def connect_ro(path: str | Path) -> sqlite3.Connection:
    """Open the database read-only. Never creates the file."""
    p = Path(path)
    if not p.is_file():
        raise DatabaseMissing(f"database file not found: {p}")
    conn = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    return conn


@dataclass
class Table:
    key: str
    title: str
    keys: list[str]
    columns: list[str]                      # Vietnamese headers, same order as keys
    rows: list[list]
    source: str
    unit: str
    notes: list[str] = field(default_factory=list)
    text_blocks: list[str] = field(default_factory=list)
    formats: dict[str, str] = field(default_factory=dict)      # key -> "pct" for ratios shown as percentages in markdown
    available: bool = True
    missing_reason: str = ""

    def as_dicts(self) -> list[dict]:
        return [dict(zip(self.keys, r)) for r in self.rows]


def _q(conn: sqlite3.Connection, sql: str, params: Sequence = ()) -> list:
    try:
        return conn.execute(sql, tuple(params)).fetchall()
    except sqlite3.OperationalError:
        return []                           # a table that does not exist (older database) counts as no rows


def available_days(conn: sqlite3.Connection) -> list[str]:
    days: set[str] = set()
    for table, col in (("raw_message", "received_at"), ("trade_tick", "ts"), ("metrics_1m", "minute")):
        days |= {r[0] for r in _q(conn, f"SELECT DISTINCT substr({col}, 1, 10) FROM {table}")}
    return sorted(days)


def select_days(conn: sqlite3.Connection, requested: Sequence[str] | None, exclude: Sequence[str] = ()) -> list[str]:
    """The days to report: the requested ones (an explicit choice is honoured, even a rehearsal day), else every day with data
    except `exclude`."""
    if requested:
        return sorted({date.fromisoformat(d).isoformat() for d in requested})
    return [d for d in available_days(conn) if d not in set(exclude)]


def _like(day: str) -> str:
    return day + "%"


def _board_map(conn: sqlite3.Connection) -> dict[str, str]:
    return load_symbol_board(conn)


def _src(tables: str, days: Sequence[str]) -> str:
    return f"Bảng DB: {tables}. Ngày: {', '.join(days)}."


def _scalar(conn: sqlite3.Connection, sql: str, params: Sequence = ()) -> int:
    rows = _q(conn, sql, params)
    return int(rows[0][0] or 0) if rows else 0


def _blank_nan(x):
    return None if isinstance(x, float) and math.isnan(x) else x


# ------------------------------------------------------------------------------------------------ 1. collection overview
def _has_run_events(conn: sqlite3.Connection, day: str) -> bool:
    return _scalar(conn, f"SELECT COUNT(*) FROM collector_events WHERE ts LIKE ? AND event IN ({','.join('?' * len(_RUN_EVENTS))})",
                   (_like(day), *_RUN_EVENTS)) > 0


def _gaps_in_trading_hours(conn: sqlite3.Connection, day: str) -> tuple[int, int, int]:
    """(gaps that overlap a trading session, seconds of them inside trading sessions, gaps in total) from collector_events.
    Trading sessions are 09:00-11:30 and 13:00-15:00 (TRADING_SESSIONS); a gap in the lunch break or outside them is not counted."""
    d = date.fromisoformat(day)
    sessions = [(datetime.combine(d, a, tzinfo=config.TZ), datetime.combine(d, b, tzinfo=config.TZ)) for a, b in TRADING_SESSIONS]
    count = seconds = 0
    gaps = connection_gaps(conn, d)
    for g in gaps:
        start = datetime.fromisoformat(g["start"]).astimezone(config.TZ)
        end = datetime.fromisoformat(g["end"]).astimezone(config.TZ) if g["end"] else sessions[-1][1]
        inside = sum(max(0.0, (min(end, close) - max(start, open_)).total_seconds()) for open_, close in sessions)
        if inside > 0:
            count += 1
            seconds += round(inside)
    return count, seconds, len(gaps)


def _symbols_by_board(conn: sqlite3.Connection, day: str) -> tuple[dict[str, int], int]:
    mapping = _board_map(conn)
    per = {b: 0 for b in config.BOARDS}
    unmapped = 0
    for (sym,) in _q(conn, "SELECT DISTINCT symbol FROM book_snapshot WHERE ts LIKE ?", (_like(day),)):
        b = mapping.get(sym) if mapping else config.DEFAULT_BOARD
        if b in per:
            per[b] += 1
        else:
            unmapped += 1
    return per, unmapped


def collection_overview(conn: sqlite3.Connection, days: Sequence[str]) -> Table:
    keys = ["day", "frames_quote", "frames_trade", "frames_market_flag", "snapshots", "symbols_hose", "symbols_hnx", "symbols_upcom",
            "symbols_unmapped", "bars", "dropped", "gaps_trading_hours", "gap_seconds_trading_hours"]
    cols = ["Ngày", "Frame quote", "Frame trade", "Frame market_flag", "Snapshot sổ lệnh", "Số mã có snapshot HOSE",
            "Số mã có snapshot HNX", "Số mã có snapshot UPCOM", "Số mã có snapshot ngoài symbol_board", "Thanh phút (metrics_1m)",
            "Frame quote không thành snapshot (trùng khung trước)", "Gián đoạn kết nối trong giờ giao dịch (số khoảng)",
            "Gián đoạn kết nối trong giờ giao dịch (giây)"]
    notes: list[str] = []
    rows = []
    for day in days:
        kinds = {r[0]: r[1] for r in _q(conn, "SELECT kind, COUNT(*) FROM raw_message WHERE received_at LIKE ? GROUP BY kind", (_like(day),))}
        snaps = _scalar(conn, "SELECT COUNT(*) FROM book_snapshot WHERE ts LIKE ?", (_like(day),))
        per, unmapped = _symbols_by_board(conn, day)
        bars = _scalar(conn, "SELECT COUNT(*) FROM metrics_1m WHERE minute LIKE ?", (_like(day),))
        fq = kinds.get("quote", 0)
        dropped = fq - snaps if snaps and fq >= snaps else None
        if dropped is None:
            notes.append(f"{day}: 'frame quote không thành snapshot' để trống vì không có snapshot (hoặc ít hơn frame quote) của ngày này.")
        if _has_run_events(conn, day):
            n, sec, _total = _gaps_in_trading_hours(conn, day)
        else:
            n = sec = None
            notes.append(f"{day}: số khoảng gián đoạn để trống vì collector_events không có sự kiện kết nối của ngày này.")
        rows.append([day, fq, kinds.get("trade", 0), kinds.get("market_flag", 0), snaps, per["HOSE"], per["HNX"], per["UPCOM"],
                     unmapped, bars, dropped, n, sec])
    notes.append("Frame quote không thành snapshot = frame quote nhận được trừ snapshot lưu; quote là snapshot đầy đủ nên khung trùng "
                 "khung trước không mang thông tin mới và bị bỏ (docs/design.md mục 3). Collector khởi động lại có thể làm lệch "
                 "một ít khung.")
    notes.append("Gián đoạn = khoảng không có kết nối WebSocket dựng lại từ collector_events; chỉ phần nằm trong giờ giao dịch (09:00-11:30 và "
                 "13:00-15:00, không tính nghỉ trưa) được đếm. Khoảng đang mở tính đến 15:00.")
    return Table("01_tong_quan_thu_thap", "Tổng quan thu thập theo ngày", keys, cols, rows,
                 _src("raw_message, book_snapshot, metrics_1m, collector_events, symbol_board", days),
                 "frame, snapshot, thanh phút và số mã là số đếm; gián đoạn tính bằng giây, giờ Asia/Ho_Chi_Minh", notes)


# ------------------------------------------------------------------------------------------------ 2. session flags
def session_flags(conn: sqlite3.Connection, days: Sequence[str]) -> Table:
    rows = []
    for day in days:
        seq: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for board, tstamp, flag in _q(
            conn, "SELECT board, ts, flag FROM session_flag WHERE ts LIKE ? AND board IN ('HOSE','HNX','UPCOM') ORDER BY ts, rowid",
            (_like(day),)):
            if not seq[board] or seq[board][-1][0] != flag:           # a repeated flag is not a change
                seq[board].append((flag, tstamp[11:19]))
        for board in config.BOARDS:
            for i, (flag, hms) in enumerate(seq.get(board, []), start=1):
                rows.append([day, board, i, flag, hms])
    notes = ["Giờ là thời điểm t của thông điệp cờ (giờ Việt Nam). Cờ chỉ được gửi khi đổi trạng thái; cờ lặp lại liên tiếp được tính một lần.",
             "Tên cờ quan sát: ATO, LO (khớp liên tục), BREAK (nghỉ trưa), ATC, C (đóng cửa); HNX không có ATO, UPCOM không có ATC "
             "(quan sát 17-18/11). Cờ DER không nằm trong phạm vi."]
    if not rows:
        notes.append("Không có thông điệp cờ phiên của HOSE, HNX hoặc UPCOM trong các ngày đã chọn.")
    return Table("02_co_phien", "Cờ phiên quan sát theo sàn", ["day", "board", "seq", "flag", "first_time"],
                 ["Ngày", "Sàn", "Thứ tự đổi cờ", "Cờ", "Giờ đổi cờ (giờ VN)"], rows, _src("session_flag", days),
                 "giờ:phút:giây, Asia/Ho_Chi_Minh", notes)


# ------------------------------------------------------------------------------------------------ 3. data quality
QUALITY_FLAGS = ("EMPTY_BID", "EMPTY_ASK", "CROSSED", "BID_ORDER", "ASK_ORDER", "OUT_OF_BAND", "OFF_TICK", "BAD_QTY")


def data_quality(conn: sqlite3.Connection, days: Sequence[str]) -> Table:
    keys = ["day", "snapshots", "empty_bid", "empty_ask", "crossed", "bid_order", "ask_order", "out_of_band", "off_tick", "bad_qty",
            "no_market_ref_ratio", "dropped", "no_snapshot_hose", "no_snapshot_hnx", "no_snapshot_upcom"]
    cols = ["Ngày", "Snapshot", "EMPTY_BID", "EMPTY_ASK", "CROSSED", "BID_ORDER", "ASK_ORDER", "OUT_OF_BAND", "OFF_TICK", "BAD_QTY",
            "Tỉ lệ snapshot không có market_ref", "Frame quote trùng bị bỏ", "Số mã không có snapshot HOSE",
            "Số mã không có snapshot HNX", "Số mã không có snapshot UPCOM"]
    mapping = _board_map(conn)
    expected = {b: {s for s, bb in mapping.items() if bb == b} for b in config.BOARDS}
    overview = {r["day"]: r for r in collection_overview(conn, days).as_dicts()}
    rows, notes = [], []
    for day in days:
        snaps = overview[day]["snapshots"]
        if not snaps:
            rows.append([day, 0] + [None] * 13)
            notes.append(f"{day}: không có snapshot nên mọi cột chất lượng để trống (không điền 0).")
            continue
        counts = dict.fromkeys(QUALITY_FLAGS, 0)
        for (flags,) in _q(conn, "SELECT flags FROM book_snapshot WHERE ts LIKE ? AND flags != ''", (_like(day),)):
            for f in flags.split(","):
                if f in counts:
                    counts[f] += 1
        no_ref = _scalar(conn, "SELECT COUNT(*) FROM book_snapshot b WHERE b.ts LIKE ? AND NOT EXISTS "
                               "(SELECT 1 FROM market_ref m WHERE m.trading_date = ? AND m.symbol = b.symbol)", (_like(day), day))
        with_snap = {sym for (sym,) in _q(conn, "SELECT DISTINCT symbol FROM book_snapshot WHERE ts LIKE ?", (_like(day),))}
        if mapping:
            missing = [len(expected[b] - with_snap) for b in config.BOARDS]
        else:
            missing = [None, None, None]
            notes.append(f"{day}: số mã không có snapshot để trống vì bảng symbol_board chưa được nạp.")
        rows.append([day, snaps, *(counts[f] for f in QUALITY_FLAGS), no_ref / snaps, overview[day]["dropped"], *missing])
    notes.append("Cờ chất lượng là cột flags của book_snapshot (EMPTY_BID, EMPTY_ASK: một phía sổ trống; CROSSED: bid1 >= ask1). "
                 "Snapshot có CROSSED, BID_ORDER, ASK_ORDER, OUT_OF_BAND hoặc BAD_QTY bị loại khỏi thanh phút.")
    notes.append("market_ref không được điền (server không gửi trần/sàn/tham chiếu qua WebSocket), nên tỉ lệ snapshot không có market_ref "
                 "gần 100% và kiểm tra OUT_OF_BAND không chạy (docs/design.md mục 1).")
    notes.append("Số mã không có snapshot = số mã trong symbol_board của sàn đó trừ số mã có ít nhất một snapshot trong ngày.")
    return Table("03_chat_luong_du_lieu", "Chất lượng dữ liệu", keys, cols, rows,
                 _src("book_snapshot (cột flags), market_ref, symbol_board, raw_message", days),
                 "số snapshot; tỉ lệ trong [0, 1] (markdown hiển thị phần trăm); số mã", notes, formats={"no_market_ref_ratio": "pct"})


# ------------------------------------------------------------------------------------------------ 4. ATO / ATC
_PHASES = (("HOSE", "ATO"), ("HOSE", "ATC"), ("HNX", "ATC"))
_IN_BAR = {
    "ATO": "không (loại khỏi volume thanh theo cửa sổ khớp mở cửa HOSE)",
    "ATC": "không (sau 14:30 không có thanh phút liên tục, nên khớp ATC không nằm trong chỉ số nào)",
}


def auctions(conn: sqlite3.Connection, days: Sequence[str]) -> Table:
    mapping = _board_map(conn)
    lo, hi = (t.strftime("%H:%M:%S") for t in config.OPENING_MATCH_WINDOW)
    rows, notes = [], []
    for day in days:
        like = _like(day)
        total = {r[0]: (r[1], r[2], r[3]) for r in _q(
            conn, "SELECT symbol, SUM(qty), SUM(price * qty), COUNT(*) FROM trade_tick WHERE ts LIKE ? GROUP BY symbol", (like,))}
        ato = {r[0]: (r[1], r[2], r[3]) for r in _q(
            conn, "SELECT symbol, SUM(qty), SUM(price * qty), COUNT(*) FROM trade_tick WHERE ts LIKE ? AND substr(ts, 12, 8) >= ? "
                  "AND substr(ts, 12, 8) < ? GROUP BY symbol", (like, lo, hi))}
        atc = {r[0]: (r[1], r[2], r[3]) for r in _q(
            conn, "SELECT symbol, SUM(qty), SUM(price * qty), COUNT(*) FROM trade_tick WHERE ts LIKE ? AND substr(ts, 12, 8) >= ? "
                  "GROUP BY symbol", (like, rc.ATC_PRINT_FROM))}
        if not mapping or not total:
            notes.append(f"{day}: không có trade_tick hoặc symbol_board trống nên không tính được khớp định kỳ theo sàn.")
            continue
        board_total: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for s, (q_, v_, _n) in total.items():
            b = mapping.get(s)
            if b:
                board_total[b][0] += q_
                board_total[b][1] += v_
        for board, phase in _PHASES:
            src = ato if phase == "ATO" else atc
            ticks = qty = val = 0
            for s, (q_, v_, n_) in src.items():
                if mapping.get(s) == board:
                    ticks, qty, val = ticks + n_, qty + q_, val + v_
            tq, tv = board_total[board]
            rows.append([day, board, phase, ticks, qty, val, qty / tq if tq else None, val / tv if tv else None, _IN_BAR[phase]])
    notes += [
        f"ATO của HOSE: tick đóng dấu trong cửa sổ {config.OPENING_MATCH_WINDOW[0]:%H:%M:%S}-{config.OPENING_MATCH_WINDOW[1]:%H:%M:%S} "
        "(config.OPENING_MATCH_WINDOW). ATC: tick đóng dấu từ 14:45:00 của HOSE và HNX (theo dấu giờ quan sát được; "
        "rc.ATC_PRINT_FROM).",
        "Tỉ lệ = khớp định kỳ chia tổng khối lượng (hoặc giá trị) cả ngày của cùng sàn, tính trên các mã trong symbol_board và trade_tick, "
        "gồm cả khớp định kỳ.",
        "UPCOM không có ATO và ATC, HNX không có ATO (quan sát 17-18/11): các dòng đó không được tạo ra.",
        "Khối lượng ATO và ATC vẫn nằm trong trade_tick (và trong totalMatch của securitiesSummary, xem bảng 8) nhưng không nằm trong volume thanh.",
    ]
    return Table("04_khop_dinh_ky", "Khớp định kỳ ATO/ATC theo sàn",
                 ["day", "board", "phase", "ticks", "qty", "value_vnd", "share_qty", "share_value", "in_bar_volume"],
                 ["Ngày", "Sàn", "Phiên", "Số tick", "Khối lượng (cp)", "Giá trị (VND)", "Tỉ lệ so với khối lượng cả ngày của sàn",
                  "Tỉ lệ so với giá trị cả ngày của sàn", "Có trong volume thanh phút?"],
                 rows, _src("trade_tick, symbol_board", days), "tick, cổ phiếu, VND (price × qty); tỉ lệ trong [0, 1]", notes,
                 formats={"share_qty": "pct", "share_value": "pct"})


# ------------------------------------------------------------------------------------------------ 5. alerts
_Z_COLUMN = {"obi3": "z_obi3", "spread_bps": "z_spread_bps", "volume": "z_volume"}


def alerts_by_metric(conn: sqlite3.Connection, days: Sequence[str],
                     calibration_dates: Sequence[str] | None = None, rules: AlertRules | None = None) -> Table:
    """`rules`: the alert rules the stored alerts were written with (default: those of the config, as scripts/materialize.py uses them); the "table matches" check
    compares the stored alerts with the count implied by the stored z-scores, the thresholds AND these rules (calibration.verify_alerts does the same)."""
    cal_dates = list(calibration_dates if calibration_dates is not None else config.CALIBRATION_DATES)
    thr = cal.calibrate_thresholds(conn, cal_dates)
    rules = rules if rules is not None else AlertRules.from_config()
    keys = ["day", "metric", "n_watch", "n_alert", "n_episodes", "n_z", "watch_threshold", "alert_threshold", "calibration_dates",
            "sample", "provisional", "table_matches", "n_bars_total", "n_bars_flagged", "share_bars_flagged"]
    cols = ["Ngày", "Chỉ số", "Số cảnh báo WATCH", "Số cảnh báo ALERT", "Số đợt (gộp <= 5 phút)", "Số thanh có z",
            "Ngưỡng WATCH (p95 của |z|)", "Ngưỡng ALERT (p99 của |z|)", "Ngày hiệu chỉnh ngưỡng", "Trong mẫu / ngoài mẫu", "Ngưỡng",
            "Bảng alerts khớp ngưỡng hiện hành", "Tổng số thanh phút", "Số thanh có ít nhất một cảnh báo",
            "Tỉ lệ thanh có ít nhất một cảnh báo"]
    rows, notes = [], []
    for day in days:
        sample = SAMPLE_IN if day in thr.dates else SAMPLE_OUT
        status = PROVISIONAL if thr.provisional else FINAL
        alert_rows = _q(conn, "SELECT symbol, minute, metric, severity FROM alerts WHERE minute LIKE ?", (_like(day),))
        bars_total = _scalar(conn, "SELECT COUNT(*) FROM metrics_1m WHERE minute LIKE ?", (_like(day),))
        all_match, tot_w, tot_a, tot_e = True, 0, 0, 0
        implied: dict[tuple[str, str], int] = {}
        if thr.by_metric:
            for a in cal._expected_alerts(conn, date.fromisoformat(day), thr, None, rules):          # thresholds and rules, as in materialize / verify_alerts
                implied[(a.metric, a.severity)] = implied.get((a.metric, a.severity), 0) + 1
        for m in METRICS:
            mine = [(r[0], r[2], r[1]) for r in alert_rows if r[2] == m]
            n_watch = sum(1 for r in alert_rows if r[2] == m and r[3] == "WATCH")
            n_alert = sum(1 for r in alert_rows if r[2] == m and r[3] == "ALERT")
            col = _Z_COLUMN[m]
            zs = [abs(r[0]) for r in _q(conn, f"SELECT {col} FROM metrics_1m WHERE minute LIKE ? AND {col} IS NOT NULL", (_like(day),))]
            t = thr.by_metric.get(m)
            exp_watch, exp_alert = implied.get((m, "WATCH"), 0), implied.get((m, "ALERT"), 0)
            match = (exp_watch, exp_alert) == (n_watch, n_alert)
            all_match &= match
            episodes = cal.count_episodes(mine, 5)
            tot_w, tot_a, tot_e = tot_w + n_watch, tot_a + n_alert, tot_e + episodes
            rows.append([day, m, n_watch, n_alert, episodes, len(zs), t.watch if t else None, t.alert if t else None,
                         ", ".join(thr.dates) or None, sample, status, "có" if match else "không", None, None, None])
            if not t:
                notes.append(f"{day}, {m}: ngưỡng để trống vì các ngày hiệu chỉnh không có z-score của chỉ số này.")
            if not match:
                notes.append(f"{day}, {m}: bảng alerts KHÔNG khớp ngưỡng hiện hành tính lại từ z đã lưu; chạy lại "
                             f"`python scripts/materialize.py --date {day}` để ghi lại cảnh báo.")
        flagged = len({(r[0], r[1]) for r in alert_rows})
        rows.append([day, "tất cả", tot_w, tot_a, tot_e, None, None, None, ", ".join(thr.dates) or None, sample, status,
                     "có" if all_match else "không", bars_total, flagged if bars_total else None,
                     flagged / bars_total if bars_total else None])
        if not bars_total:
            notes.append(f"{day}: không có thanh phút nên tỉ lệ thanh có cảnh báo để trống.")
    notes.append(f"Ngưỡng hiện hành: WATCH = p{round(config.ALERT_WATCH_PERCENTILE * 100)}, ALERT = p{round(config.ALERT_ALERT_PERCENTILE * 100)} "
                 f"của |z| từng chỉ số, hiệu chỉnh trên {', '.join(thr.dates) or '(chưa có ngày nào)'} "
                 f"({'ngưỡng tạm thời' if thr.provisional else 'ngưỡng chính thức'}: cần {config.THRESHOLD_FINAL_MIN_SESSIONS} phiên).")
    notes.append(f"'{SAMPLE_IN}': ngày nằm trong các ngày hiệu chỉnh, nên tỉ lệ vượt ngưỡng xấp xỉ 5% (WATCH trở lên) và 1% (ALERT) theo cấu trúc, "
                 f"chưa phải kiểm định; '{SAMPLE_OUT}': ngày không dùng để hiệu chỉnh, mới cho biết ngưỡng có ổn định không.")
    notes.append("Cảnh báo là bất thường thống kê của chỉ báo mô tả (OBI3, spread_bps, volume) so với 30 thanh gần nhất của chính mã đó; "
                 "không dự báo giá, không kết luận về hành vi nhà đầu tư. Đợt = cảnh báo cùng mã và chỉ số cách nhau tối đa 5 phút.")
    return Table("05_canh_bao", "Cảnh báo theo ngày và theo chỉ số", keys, cols, rows,
                 _src("alerts, metrics_1m (z-score đã lưu)", days), "số cảnh báo, số đợt, số thanh; z không có đơn vị; tỉ lệ trong [0, 1]",
                 notes, formats={"share_bars_flagged": "pct"})


# ------------------------------------------------------------------------------------------------ 6. sigma floor sensitivity
def spread_floor_sensitivity(conn: sqlite3.Connection, days: Sequence[str], calibration_dates: Sequence[str] | None = None,
                             window: int = 30, min_periods: int = 15,
                             applied_floor: float = config.SPREAD_SIGMA_FLOOR_REL) -> Table:
    cal_dates = list(calibration_dates if calibration_dates is not None else config.CALIBRATION_DATES)
    thr = cal.calibrate_thresholds(conn, cal_dates)
    floors = sorted({*SPREAD_FLOORS, applied_floor})
    keys = ["day", "floor", "applied", "watch", "alert", "n_z", "n_alerts", "n_alert_level", "n_episodes", "n_bars_flagged", "max_abs_z",
            "sample"]
    cols = ["Ngày", "Sàn σ (phần trăm của |μ|)", "Đang áp dụng", "Ngưỡng WATCH", "Ngưỡng ALERT", "Số z-score (ngày hiệu chỉnh)",
            "Cảnh báo spread (WATCH + ALERT)", "Trong đó ALERT", "Số đợt", "Thanh gắn cờ (mọi chỉ số)", "max |z|", "Trong mẫu / ngoài mẫu"]
    rows, notes, blocks = [], [], []
    for day in days:
        sens = cal.spread_sensitivity(conn, cal_dates, [day], floors, window, min_periods)
        sample = SAMPLE_IN if day in thr.dates else SAMPLE_OUT
        for s in sens:
            rows.append([day, s.floor, "*" if abs(s.floor - applied_floor) < 1e-12 else "", _blank_nan(s.watch), _blank_nan(s.alert),
                         s.n_obs or None, s.n_alerts, s.n_alert_level, s.n_episodes, s.n_bars_flagged, _blank_nan(s.max_abs_z), sample])
        blocks.append(cal.format_sensitivity(sens, day, applied_floor))
        evaluable = [z for _, _, z in cal.spread_z_series(conn, [day], applied_floor, window, min_periods) if z is not None]
        if not evaluable:
            notes.append(f"{day}: không có thanh spread nào đủ {min_periods} quan sát trước đó để tính z, nên cột max |z| và số cảnh báo "
                         "của ngày này là 0 hoặc để trống [không phải 'không có bất thường'].")
        if any(math.isnan(s.watch) for s in sens):
            notes.append(f"{day}: ngưỡng để trống vì các ngày hiệu chỉnh không có z-score spread với mức sàn tương ứng.")
    notes.append(f"Cùng nội dung với bảng 'Độ nhạy sàn σ của spread_bps' của scripts/materialize.py; z tính lại từ spread_bps đã lưu "
                 f"(cửa sổ {window} thanh, tối thiểu {min_periods}), ngưỡng hiệu chỉnh lại theo từng mức sàn trên {', '.join(thr.dates) or 'chưa có ngày'}.")
    notes.append("Sàn σ: σ_eff = max(σ, sàn × |μ|). Dòng có dấu * là mức đang áp dụng (config.SPREAD_SIGMA_FLOOR_REL). Số cảnh báo luôn xấp xỉ "
                 "5% và 1% số z theo cách hiệu chỉnh trong mẫu; điều thay đổi thật là bar nào bị gắn cờ và thang của z.")
    return Table("06_do_nhay_san_sigma", "Độ nhạy sàn σ của spread_bps (không sàn, 5%, 10%)", keys, cols, rows,
                 _src("metrics_1m (spread_bps, z_*)", days), "z không có đơn vị; sàn là tỉ lệ so với |μ| (markdown hiển thị phần trăm)", notes, blocks,
                 formats={"floor": "pct"})


# ------------------------------------------------------------------------------------------------ 7. window width
def window_width(conn: sqlite3.Connection, days: Sequence[str], window: int = 30, min_periods: int = 15) -> Table:
    rows, notes = [], []
    for day in days:
        bars = _q(conn, "SELECT symbol, minute FROM metrics_1m WHERE minute LIKE ? AND spread_bps IS NOT NULL ORDER BY symbol, minute",
                  (_like(day),))
        history: dict[tuple, deque] = defaultdict(lambda: deque(maxlen=window))
        spans: list[float] = []
        for sym, minute in bars:
            t = datetime.fromisoformat(minute)
            h = history[(sym, "AM" if t.hour < 12 else "PM")]
            if len(h) >= max(min_periods, 2):
                spans.append((t - h[0]).total_seconds() / 60)
            h.append(t)
        if spans:
            rows.append([day, len(spans), statistics.median(spans), calibrate_threshold(spans, 0.90), calibrate_threshold(spans, 0.99)])
        else:
            rows.append([day, 0, None, None, None])
            notes.append(f"{day}: không có thanh spread nào có đủ {min_periods} quan sát trước đó nên bề rộng cửa sổ để trống.")
    notes.append(f"Cửa sổ z-score là {window} thanh (không phải {window} phút): phút không có thanh (sổ không đổi) bị bỏ qua. Bề rộng = số phút "
                 "từ thanh cũ nhất trong cửa sổ đến thanh hiện tại, tính cho mỗi thanh spread có đủ lịch sử, theo nhóm (mã, buổi sáng hoặc chiều).")
    return Table("07_be_rong_cua_so", f"Bề rộng cửa sổ {window} thanh theo số phút thực", ["day", "n_windows", "median_min", "p90_min", "p99_min"],
                 ["Ngày", "Số cửa sổ", "Trung vị (phút)", "p90 (phút)", "p99 (phút)"], rows, _src("metrics_1m (spread_bps)", days),
                 "phút", notes)


# ------------------------------------------------------------------------------------------------ 8. securities summary
_NOTE_VI = {
    rc.INDEX_NOTE: "Tổng của chỉ số có thể gồm chứng khoán collector không theo dõi (chứng quyền, ETF, quỹ); phía trade_tick là "
                   "tổng các mã đang theo dõi của sàn",
    "no websocket trades for this symbol on that day": "không có tick nào trong trade_tick cho mã này vào ngày đó",
}


def _note_vi(note: str) -> str:
    for en, vi in _NOTE_VI.items():
        note = note.replace(en, vi)
    return note


def securities_summary_reconcile(conn: sqlite3.Connection, days: Sequence[str]) -> Table:
    keys = ["day", "kind", "code", "board", "ws_qty", "rest_qty", "diff", "rel_diff", "ws_value", "rest_value", "value_rel_diff",
            "explanation", "note"]
    cols = ["Ngày", "Loại", "Mã / chỉ số", "Sàn", "Tổng trade_tick (cp)", "totalMatch (cp)", "Chênh (cp)", "Chênh tương đối",
            "Giá trị trade_tick (VND)", "totalMatchValue (VND)", "Chênh giá trị tương đối", "Giải thích", "Ghi chú"]
    exists = bool(_q(conn, "SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily_summary'"))
    rows = []
    if exists:
        for day in days:
            for r in rc.reconcile_day(conn, date.fromisoformat(day)):
                rows.append([day, r.kind, r.code, r.board, r.ws_qty, r.rest_qty, r.diff, _blank_nan(r.rel_diff), r.ws_value, r.rest_value,
                             _blank_nan(r.value_rel_diff), r.explanation, _note_vi(r.note)])
    t = Table("08_doi_chieu_securities_summary", "Đối chiếu tổng khối lượng với securitiesSummary", keys, cols, rows,
              _src("daily_summary, trade_tick, symbol_board", days), "cổ phiếu, VND; chênh = trade_tick trừ totalMatch",
              formats={"rel_diff": "pct", "value_rel_diff": "pct"})
    if not rows:
        t.available = False
        t.missing_reason = ("chưa có: bảng daily_summary chưa tồn tại (chạy scripts/reconcile_run.py sau 15:00 khi collector đã dừng)"
                            if not exists else "chưa có: daily_summary không có dòng nào cho các ngày đã chọn")
    else:
        t.notes = ["Mã: tổng trade_tick (mọi tick của ngày, gồm khớp mở cửa và ATC, không gồm thỏa thuận) so với totalMatch. Chỉ số: tổng các mã "
                   "collector theo dõi của sàn đó so với totalMatch của chỉ số; tài liệu SSI không nêu phạm vi của totalMatch chỉ số.",
                   "Giải thích chỉ nêu khi chênh trùng đúng số học với khớp mở cửa, ATC, totalDeal hoặc tổng của chúng; trùng số học không phải bằng chứng về nguyên nhân."]
    return t


# ------------------------------------------------------------------------------------------------ 9. top 10
def top10(conn: sqlite3.Connection, days: Sequence[str], min_bars: int = TOP_MIN_BARS) -> Table:
    mapping = _board_map(conn)
    by_value_label, by_spread_label = "giá trị khớp", "spread trung vị (thấp = thanh khoản tốt)"
    rows, notes = [], []
    for day in days:
        value = {r[0]: int(r[1]) for r in _q(conn, "SELECT symbol, SUM(price * qty) FROM trade_tick WHERE ts LIKE ? GROUP BY symbol", (_like(day),))}
        spreads: dict[str, list[float]] = defaultdict(list)
        for sym, sp in _q(conn, "SELECT symbol, spread_bps FROM metrics_1m WHERE minute LIKE ? AND spread_bps IS NOT NULL", (_like(day),)):
            spreads[sym].append(sp)
        nbars = {r[0]: r[1] for r in _q(conn, "SELECT symbol, COUNT(*) FROM metrics_1m WHERE minute LIKE ? GROUP BY symbol", (_like(day),))}
        if not mapping or not (value or spreads):
            notes.append(f"{day}: không có dữ liệu khớp hoặc thanh phút (hoặc symbol_board trống) nên không xếp hạng.")
            continue
        median = {s: statistics.median(v) for s, v in spreads.items()}
        for board in config.BOARDS:
            members = [s for s, b in mapping.items() if b == board]
            ranked_value = sorted((s for s in members if s in value), key=lambda s: (-value[s], s))[:TOP_N]
            ranked_spread = sorted((s for s in members if s in median and nbars.get(s, 0) >= min_bars), key=lambda s: (median[s], s))[:TOP_N]
            for label, ranked in ((by_value_label, ranked_value), (by_spread_label, ranked_spread)):
                for i, s in enumerate(ranked, start=1):
                    rows.append([day, board, label, i, s, value.get(s), median.get(s), nbars.get(s, 0) or None])
    notes.append(f"Xếp hạng theo spread chỉ xét mã có ít nhất {min_bars} thanh phút trong ngày (TOP_MIN_BARS = {min_bars}); mã ít "
                 "thanh có số liệu kém ổn định.")
    notes.append("Giá trị khớp = tổng price × qty của mọi tick trong ngày (gồm khớp định kỳ). Spread trung vị là trung vị spread_bps của các thanh "
                 "phút; thấp hơn nghĩa là chênh lệch giá mua/bán nhìn thấy hẹp hơn. Đây là mô tả thanh khoản, không phải khuyến nghị.")
    return Table("09_top10", "Top 10 mã theo giá trị khớp và theo spread trung vị, mỗi sàn",
                 ["day", "board", "ranking", "rank", "symbol", "traded_value", "spread_bps_median", "n_bars"],
                 ["Ngày", "Sàn", "Xếp hạng theo", "Hạng", "Mã", "Giá trị khớp (VND)", "spread_bps trung vị", "Số thanh phút"], rows,
                 _src("trade_tick, metrics_1m, symbol_board", days), "VND; spread tính bằng điểm cơ bản (bps)", notes)


# ------------------------------------------------------------------------------------------------ 10. volume z sensitivity
def volume_z_sensitivity(conn: sqlite3.Connection, days: Sequence[str], calibration_dates: Sequence[str] | None = None,
                         window: int = 30, min_periods: int = 15, applied_n: int = config.VOLUME_MIN_NONZERO_BARS) -> Table:
    cal_dates = list(calibration_dates if calibration_dates is not None else config.CALIBRATION_DATES)
    thr = cal.calibrate_thresholds(conn, cal_dates)
    ns = sorted({*VOLUME_NS, applied_n})
    rows = []
    for r in cal.volume_sensitivity(conn, cal_dates, list(days), ns, window, min_periods):
        rows.append([r.n, r.day, "*" if r.n == applied_n else "", _blank_nan(r.watch), _blank_nan(r.alert), r.bars_with_z or None, r.n_watch,
                     r.n_alert, r.episodes, _blank_nan(r.max_abs_z), _blank_nan(r.rate),
                     SAMPLE_IN if r.day in thr.dates else SAMPLE_OUT])
    notes = [f"N = số thanh có volume > 0 tối thiểu trong {window} thanh trước một thanh để volume của thanh đó có z (N = 0: không điều kiện, quy tắc cũ). "
             f"N = {applied_n} đang áp dụng (dòng có dấu *) được chọn từ bảng này; ngưỡng WATCH/ALERT (p95/p99 của |z|) hiệu chỉnh lại cho từng N "
             f"trên {', '.join(thr.dates) or 'chưa có ngày'}, nên ngày hiệu chỉnh luôn xấp xỉ 5% (trong mẫu) và chỉ các ngày ngoài mẫu kiểm tra được ngưỡng.",
             "Cái giá: mã có ít hơn N thanh giao dịch trong 30 thanh gần nhất (chuỗi quá thưa) không có z và không có cảnh báo volume.",
             "Khối lượng có đuôi dày: |z| lớn không tự nó là lỗi, vì một lần khớp lớn trên chuỗi thưa cho z rất lớn; quy tắc N chỉ loại các cửa sổ quá thưa. "
             "z của log(1 + volume) là hướng phát triển, chưa làm."]
    return Table("10_do_nhay_z_volume", "Độ nhạy của z volume theo số thanh có giao dịch tối thiểu N",
                 ["n", "day", "applied", "watch", "alert", "bars_with_z", "n_alerts", "n_alert_level", "n_episodes", "max_abs_z", "rate", "sample"],
                 ["N", "Ngày", "Đang áp dụng", "Ngưỡng WATCH", "Ngưỡng ALERT", "Số thanh có z", "Cảnh báo volume (WATCH + ALERT)", "Trong đó ALERT",
                  "Số đợt", "max |z|", "Cảnh báo / thanh có z", "Trong mẫu / ngoài mẫu"],
                 rows, _src("metrics_1m (volume)", days), "z không có đơn vị; số cảnh báo, số đợt, số thanh; tỉ lệ trong [0, 1]", notes,
                 formats={"rate": "pct"})


# ------------------------------------------------------------------------------------------------ 11 and 12. slippage by board / by symbol
_SLIPPAGE_NOTE_FORMULA = (
    "Ước lượng từ sổ 3 mức tại thời điểm snapshot, không phải giá khớp thực tế, không phải dự báo. Slippage mua = (VWAP - mid) / mid x 10.000, "
    "bán = (mid - VWAP) / mid x 10.000, tính bằng điểm cơ bản; VWAP là giá bình quân khi đi qua tối đa 3 mức giá với lượng tiền cho trước "
    "(docs/design.md mục 14). Đơn vị khối lượng của sổ giá là cổ phiếu, tài liệu SSI không nêu đơn vị; xác định từ dữ liệu: mọi khối lượng là bội số của lô 100 và tổng khớp trùng securitiesSummary.")
_SLIPPAGE_NOTE_DIFFERENCE = (
    "Khác biệt giữa hai bảng: bảng 11 tính theo snapshot (mã sôi động có nhiều snapshot hơn nên số trung vị nghiêng về mã sôi động và tỷ lệ không đủ độ sâu "
    "trông nhẹ hơn), bảng 12 tính theo mã (mỗi mã một trọng số, là số chính theo lựa chọn ở docs/design.md mục 14).")


def _slippage_scan(conn: sqlite3.Connection, days: Sequence[str], notionals: Sequence[int] | None = None) -> dict:
    """One pass over the book snapshots inside continuous matching (effective flag LO of the symbol's own board) for tables 11 and 12.
    Returns {"amounts": [...], "days": {day: {"board": {(board, side, amount): {ok, insufficient, skipped}},
    "symbol": {(symbol, board, side, amount): {ok, insufficient}}}}}. Snapshots with an EMPTY_BID, EMPTY_ASK or CROSSED flag, an empty side or a
    crossed book are 'skipped' and are not evaluated."""
    from liquidity_lens.analytics import slippage as sl
    from liquidity_lens.analytics.materialize import effective_flag_at
    from liquidity_lens.analytics.sessions import BoardFlagTimeline
    from liquidity_lens.finance.orderbook import Level

    amounts = list(notionals if notionals is not None else config.SLIPPAGE_NOTIONALS_VND)
    mapping = _board_map(conn)
    out: dict = {"amounts": amounts, "days": {}}
    for day in days:
        timeline = BoardFlagTimeline.load(conn, date.fromisoformat(day))
        by_board: dict[tuple, dict] = {}
        by_symbol: dict[tuple, dict] = {}
        for r in _q(conn, "SELECT symbol, ts, flags, bid_p1, bid_p2, bid_p3, bid_q1, bid_q2, bid_q3, ask_p1, ask_p2, ask_p3, ask_q1, ask_q2, ask_q3 "
                    "FROM book_snapshot WHERE ts LIKE ?", (_like(day),)):
            board = mapping.get(r[0])
            if board is None:
                continue
            ts = datetime.fromisoformat(r[1]).astimezone(config.TZ)
            if effective_flag_at(timeline, board, r[1], ts) not in config.CONTINUOUS_FLAGS:
                continue
            bids = tuple(Level(int(r[3 + i]), int(r[6 + i])) for i in range(3) if r[3 + i] is not None and r[6 + i] is not None)
            asks = tuple(Level(int(r[9 + i]), int(r[12 + i])) for i in range(3) if r[9 + i] is not None and r[12 + i] is not None)
            for amount in amounts:
                for side in (sl.BUY, sl.SELL):
                    res = sl.slippage(side, int(amount), bids, asks, r[2] or "")
                    a = by_board.setdefault((board, side, amount), {"ok": [], "insufficient": 0, "skipped": 0})
                    if res.ok:
                        a["ok"].append(res.slippage_bps)
                        by_symbol.setdefault((r[0], board, side, amount), {"ok": [], "insufficient": 0})["ok"].append(res.slippage_bps)
                    elif res.reason in (sl.INSUFFICIENT_DEPTH, "Q nhỏ hơn giá của một cổ phiếu"):
                        a["insufficient"] += 1
                        by_symbol.setdefault((r[0], board, side, amount), {"ok": [], "insufficient": 0})["insufficient"] += 1
                    else:
                        a["skipped"] += 1
        out["days"][day] = {"board": by_board, "symbol": by_symbol}
    return out


def slippage_by_board(conn: sqlite3.Connection, days: Sequence[str], notionals: Sequence[int] | None = None, _scan: dict | None = None) -> Table:
    """Table 11: distribution of the slippage estimate (analytics/slippage.py) of buying and selling each amount, per day and board, BY SNAPSHOT
    (a busy symbol weighs more). Of the evaluated snapshots, the share without a number is the share whose three levels are worth less than
    the amount ('không đủ độ sâu 3 mức'); median and p90 are over the snapshots with a number."""
    from liquidity_lens.analytics import slippage as sl
    scan = _scan or _slippage_scan(conn, days, notionals)
    keys = ["day", "board", "side", "q", "n_snapshots", "n_skipped", "n_with_number", "median_bps", "p90_bps", "share_insufficient"]
    cols = ["Ngày", "Sàn", "Phía", "Lượng tiền (VND)", "Snapshot đã đánh giá (giờ khớp liên tục)", "Snapshot bị bỏ qua (cờ lỗi, thiếu một phía, bắt chéo)",
            "Số snapshot có số liệu", "Trung vị (bps)", "p90 (bps)", "Tỷ lệ không đủ độ sâu 3 mức"]
    rows = []
    for day in days:
        acc = scan["days"][day]["board"]
        for board in config.BOARDS:
            for amount in scan["amounts"]:
                for side in (sl.BUY, sl.SELL):
                    a = acc.get((board, side, amount), {"ok": [], "insufficient": 0, "skipped": 0})
                    n = len(a["ok"]) + a["insufficient"]
                    rows.append([day, board, side, int(amount), n, a["skipped"], len(a["ok"]),
                                 statistics.median(a["ok"]) if a["ok"] else None, calibrate_threshold(a["ok"], 0.90) if a["ok"] else None,
                                 a["insufficient"] / n if n else None])
    notes = [_SLIPPAGE_NOTE_FORMULA, _SLIPPAGE_NOTE_DIFFERENCE + " Bảng 11 là bảng phụ.",
             "Trung vị và p90 chỉ tính trên các snapshot có số liệu (đủ độ sâu); tỷ lệ không đủ độ sâu tính trên các snapshot đã đánh giá (đủ hai phía, không "
             "cờ lỗi). Mỗi snapshot là một lần thay đổi của sổ (khung trùng không được lưu)."]
    return Table("11_slippage_theo_san", "Phân phối slippage theo sàn, tính theo snapshot (bảng phụ)", keys, cols, rows,
                 _src("book_snapshot, session_flag, symbol_board", days), "bps (điểm cơ bản); lượng tiền bằng VND; tỉ lệ trong [0, 1]", notes,
                 formats={"share_insufficient": "pct"})


def slippage_by_symbol(conn: sqlite3.Connection, days: Sequence[str], notionals: Sequence[int] | None = None, _scan: dict | None = None) -> Table:
    """Table 12: the same slippage BY SYMBOL (one weight per symbol, the main figure). For each symbol the median slippage over its snapshots with a
    number (continuous matching); then per day, board, side and amount: symbols evaluated, symbols with a number, the share of symbols with
    no snapshot deep enough ('không đủ độ sâu 3 mức'), and the median and p90 of the per-symbol medians."""
    from liquidity_lens.analytics import slippage as sl
    scan = _scan or _slippage_scan(conn, days, notionals)
    keys = ["day", "board", "side", "q", "n_symbols", "n_with_number", "share_no_depth", "median_of_medians_bps", "p90_of_medians_bps"]
    cols = ["Ngày", "Sàn", "Phía", "Lượng tiền (VND)", "Số mã đã đánh giá", "Số mã có số liệu", "Tỷ lệ mã không đủ độ sâu 3 mức",
            "Trung vị của trung vị theo mã (bps)", "p90 của trung vị theo mã (bps)"]
    rows = []
    for day in days:
        per_symbol = scan["days"][day]["symbol"]
        for board in config.BOARDS:
            for amount in scan["amounts"]:
                for side in (sl.BUY, sl.SELL):
                    mine = [v for (sym, b, sd, am), v in per_symbol.items() if (b, sd, am) == (board, side, amount)]
                    medians = [statistics.median(v["ok"]) for v in mine if v["ok"]]
                    n = len(mine)
                    rows.append([day, board, side, int(amount), n, len(medians), (n - len(medians)) / n if n else None,
                                 statistics.median(medians) if medians else None, calibrate_threshold(medians, 0.90) if medians else None])
    notes = [_SLIPPAGE_NOTE_FORMULA, _SLIPPAGE_NOTE_DIFFERENCE,
             "Mã không đủ độ sâu = mã không có snapshot nào đủ độ sâu 3 mức cho lượng tiền đó trong giờ khớp liên tục (mã chỉ có snapshot bị cờ lỗi hoặc "
             "thiếu một phía thì không được đánh giá). Trung vị và p90 tính trên trung vị slippage của từng mã có số liệu."]
    return Table("12_slippage_theo_ma", "Phân phối slippage theo mã, mỗi mã một trọng số (số chính)", keys, cols, rows,
                 _src("book_snapshot, session_flag, symbol_board", days), "bps (điểm cơ bản); lượng tiền bằng VND; tỉ lệ trong [0, 1]", notes,
                 formats={"share_no_depth": "pct"})


# ------------------------------------------------------------------------------------------------ interrupted sessions
def interruption_note(conn: sqlite3.Connection, day: str) -> str | None:
    """Footnote for a day with a connection loss inside trading hours or minutes without any snapshot (None for a clean day)."""
    from liquidity_lens.analytics import gap_report      # imported here: gap_report imports this module (connect_ro)
    d = date.fromisoformat(day)
    parts = []
    try:
        for g in gap_report.trading_gaps(conn, d):
            if g.lost_seconds > 0:
                parts.append(f"mất kết nối {g.start[:5]}-{g.end[:5] if g.end else 'hết phiên'}")
    except sqlite3.DatabaseError:
        pass
    for run in gap_report.missing_snapshot_runs(conn, d):
        parts.append(f"không có snapshot nào của cả thị trường {run[0]}-{run[-1]} ({len(run)} phút)")
    if not parts:
        return None
    return (f"Phiên {day} có gián đoạn ({'; '.join(parts)}): dữ liệu trong khoảng này không có, không được điền bù; "
            "không dùng để so sánh giữa các ngày.")


# ------------------------------------------------------------------------------------------------ all tables, files
def build_tables(conn: sqlite3.Connection, days: Sequence[str], calibration_dates: Sequence[str] | None = None, window: int = 30,
                 min_periods: int = 15, top_min_bars: int = TOP_MIN_BARS,
                 applied_floor: float = config.SPREAD_SIGMA_FLOOR_REL) -> list[Table]:
    days = list(days)
    scan = _slippage_scan(conn, days)                      # one pass over the snapshots for tables 11 and 12
    tables = [
        collection_overview(conn, days), session_flags(conn, days), data_quality(conn, days), auctions(conn, days),
        alerts_by_metric(conn, days, calibration_dates), spread_floor_sensitivity(conn, days, calibration_dates, window, min_periods, applied_floor),
        window_width(conn, days, window, min_periods), securities_summary_reconcile(conn, days), top10(conn, days, top_min_bars),
        volume_z_sensitivity(conn, days, calibration_dates, window, min_periods), slippage_by_board(conn, days, _scan=scan),
        slippage_by_symbol(conn, days, _scan=scan),
    ]
    notes = [n for n in (interruption_note(conn, d) for d in days) if n]
    for t in tables:
        if t.available and t.key != "02_co_phien":          # the flag table has no figure to compare across days; its note is the missing flags themselves
            t.notes.extend(notes)
    return tables


def _csv_value(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ""
    if isinstance(x, float):
        return repr(round(x, 6))
    return x


def write_csv(table: Table, out_dir: str | Path) -> Path:
    """One CSV per table: UTF-8 with BOM (Excel reads the Vietnamese headers), header = Vietnamese column labels, blank cells for
    values that could not be computed."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{table.key}.csv"
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(table.columns)
        for r in table.rows:
            w.writerow([_csv_value(x) for x in r])
    return path


def _md_cell(x, fmt: str | None) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ""
    if isinstance(x, bool):
        return str(x)
    if fmt == "pct":
        return f"{x * 100:.2f}%".replace(".", ",")
    if isinstance(x, int):
        return f"{x:,}".replace(",", ".")
    if isinstance(x, float):
        s = f"{x:,.4f}".rstrip("0").rstrip(".")
        return s.replace(",", "#").replace(".", ",").replace("#", ".")
    return str(x).replace("|", "\\|").replace("\n", " ")


def alert_mismatch_days(tables: Sequence[Table]) -> list[str]:
    """Days for which the alerts table does not match the count implied by the stored z-scores and the current thresholds (table 5)."""
    for t in tables:
        if t.key == "05_canh_bao":
            return sorted({r["day"] for r in t.as_dicts() if r["table_matches"] == "không"})
    return []


def alert_mismatch_message(days: Sequence[str]) -> str:
    return ("KHÔNG KHỚP: bảng alerts của " + ", ".join(days) + " không khớp số đếm theo ngưỡng hiện hành; số cảnh báo trong các bảng "
            "dưới đây KHÔNG dùng được cho báo cáo cho tới khi chạy lại " + " và ".join(f"`python scripts/materialize.py --date {d}`" for d in days)
            + " (xem bảng 5).")


def render_markdown(tables: Sequence[Table], db_name: str, days: Sequence[str], excluded: Sequence[str], generated: str,
                    warnings: Sequence[str] = ()) -> str:
    lines = ["# Bảng số liệu cho báo cáo Liquidity Lens", "",
             f"- Cơ sở dữ liệu: `{db_name}` (mở chỉ đọc). Tạo lúc {generated} (giờ Asia/Ho_Chi_Minh).",
             f"- Ngày đưa vào bảng: {', '.join(days) or '(không có)'}.",
             f"- Ngày loại mặc định (phiên dượt, collector khởi động muộn): {', '.join(excluded) or '(không)'}.",
             "- Mọi số lấy từ cơ sở dữ liệu, không điền tay; ô không tính được để trống kèm ghi chú.",
             "- OBI và z-score là chỉ báo mô tả, không dự báo giá. Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.", ""]
    for w in warnings:
        lines += [f"> **CẢNH BÁO LỚN: {w}**", ""]
    for i, t in enumerate(tables, start=1):
        lines += [f"## {i}. {t.title}", "", f"Nguồn: {t.source}", "", f"Đơn vị: {t.unit}", ""]
        if not t.available:
            lines += [f"**Bảng này {t.missing_reason}.**", ""]
            continue
        if t.rows:
            lines.append("| " + " | ".join(c.replace("|", "\\|") for c in t.columns) + " |")
            lines.append("| " + " | ".join("---" for _ in t.columns) + " |")
            for r in t.rows:
                lines.append("| " + " | ".join(_md_cell(x, t.formats.get(k)) for k, x in zip(t.keys, r)) + " |")
        else:
            lines.append("(không có dòng nào cho các ngày đã chọn)")
        lines.append("")
        for n in dict.fromkeys(t.notes):
            lines.append(f"- {n}")
        if t.notes:
            lines.append("")
        for b in t.text_blocks:
            lines += ["```", b, "```", ""]
    return "\n".join(lines).rstrip("\n") + "\n"
