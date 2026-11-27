"""Three more tables for the report, next to analytics/report_tables.py: exceedance of the alert thresholds per board (in and out of
sample), the raw delay of the data, and the collector events per day. Everything is computed from the collected SQLite database
(opened read-only); a cell that cannot be computed is left blank and the reason is in the notes, never filled with 0.

OBI and z-score are descriptive indicators here, not price forecasts; reaching a threshold is a statistical anomaly only.
"""
from __future__ import annotations

import json
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime
from typing import Sequence

import numpy as np

from liquidity_lens import config
from liquidity_lens.analytics import calibration as cal
from liquidity_lens.analytics import report_tables as rt
from liquidity_lens.analytics.alerts import METRICS
from liquidity_lens.analytics.report_tables import connect_ro  # noqa: F401  (the same read-only connection)
from liquidity_lens.data.symbol_board import load_symbol_board

CALIBRATION_MEAN = "TB hiệu chỉnh"
ALL_BOARDS = "tất cả"
LATENCY_SOURCES = (("khớp lệnh", "trade_tick"), ("sổ lệnh", "book_snapshot"))
SESSIONS = ("sáng", "chiều")                                  # the order of report_tables.TRADING_SESSIONS
NAMED_EVENTS = ("COLLECTOR_START", "CONNECT", "DISCONNECT", "CONNECT_FAILED", "RECONNECT_WAIT", "SILENCE_WARNING", "SILENCE_RECONNECT",
                "SESSION_SUMMARY", "SUBSCRIBE_SENT")
FRAME_KINDS = ("quote", "trade", "market_flag")


def _interruptions(conn: sqlite3.Connection, days: Sequence[str]) -> list[str]:
    return [n for n in (rt.interruption_note(conn, d) for d in days) if n]


# ------------------------------------------------------------------------------------------------ 13. exceedance of the thresholds
def exceedance(conn: sqlite3.Connection, days: Sequence[str], calibration_dates: Sequence[str] | None = None) -> rt.Table:
    """Per day, board and metric: bars with a z-score and the share of them with |z| >= WATCH and >= ALERT (the comparison of
    analytics.alerts.detect_alerts, before the persistence and liquidity rules). The thresholds are calibrated on `calibration_dates`
    (default config.CALIBRATION_DATES). A last block holds the plain mean of the shares of the calibration days that are in `days`."""
    thr = cal.calibrate_thresholds(conn, list(calibration_dates if calibration_dates is not None else config.CALIBRATION_DATES))
    mapping = load_symbol_board(conn)
    boards = [ALL_BOARDS, *config.BOARDS]
    status = rt.PROVISIONAL if thr.provisional else rt.FINAL
    used = ", ".join(thr.dates) or None
    rows: list[list] = []
    shares: dict[tuple[str, str], list[tuple[float, float]]] = defaultdict(list)
    for day in days:
        values: dict[tuple[str, str], list[float]] = defaultdict(list)
        for r in conn.execute("SELECT symbol, z_obi3, z_spread_bps, z_volume FROM metrics_1m WHERE minute >= ? AND minute < ?", (day, day + "~")):
            board = mapping.get(r[0])
            for i, metric in enumerate(METRICS, start=1):
                if r[i] is None:
                    continue
                values[(ALL_BOARDS, metric)].append(abs(r[i]))
                if board:
                    values[(board, metric)].append(abs(r[i]))
        sample = rt.SAMPLE_IN if day in thr.dates else rt.SAMPLE_OUT
        for board in boards:
            for metric in METRICS:
                z, t = values.get((board, metric), []), thr.by_metric.get(metric)
                watch = alert = None
                if z and t:
                    watch = sum(1 for x in z if x >= t.watch) / len(z)
                    alert = sum(1 for x in z if x >= t.alert) / len(z)
                    if day in thr.dates:
                        shares[(board, metric)].append((watch, alert))
                rows.append([day, board, metric, len(z), watch, alert, t.watch if t else None, t.alert if t else None, sample, status, used])
    for board in boards:
        for metric in METRICS:
            got, t = shares.get((board, metric)), thr.by_metric.get(metric)
            if got:
                rows.append([CALIBRATION_MEAN, board, metric, None, statistics.mean(w for w, _ in got), statistics.mean(a for _, a in got),
                             t.watch, t.alert, "trung bình các ngày hiệu chỉnh", status, used])
    notes = [
        "Tỷ lệ = số thanh có |z| >= ngưỡng chia số thanh có z của cùng ngày, sàn và chỉ số; chưa áp quy tắc 2 phút liên tiếp và giá trị khớp tối thiểu "
        "(số cảnh báo sau quy tắc ở bảng cảnh báo).",
        f"Ngưỡng = p{round(config.ALERT_WATCH_PERCENTILE * 100)} (WATCH) và p{round(config.ALERT_ALERT_PERCENTILE * 100)} (ALERT) của |z| trên cả ba sàn, "
        f"hiệu chỉnh trên {used or '(chưa có ngày nào)'}. Với ngày '{rt.SAMPLE_IN}', tỷ lệ của cả ba sàn gần "
        f"{round((1 - config.ALERT_WATCH_PERCENTILE) * 100)}% và {round((1 - config.ALERT_ALERT_PERCENTILE) * 100)}% theo cấu trúc, không phải kiểm định.",
        f"'{CALIBRATION_MEAN}' = trung bình đơn của tỷ lệ các ngày hiệu chỉnh có trong bảng. Một ngày ngoài mẫu chưa đủ để kết luận ngưỡng ổn định hay không; "
        "không nói gì về khả năng dự báo.",
        "Mã không có trong symbol_board chỉ được tính vào dòng 'tất cả'. Ô trống: không có z-score hoặc không có ngưỡng.",
        *_interruptions(conn, days),
    ]
    return rt.Table("13_vuot_nguong_theo_san", "Tỷ lệ thanh vượt ngưỡng cảnh báo theo ngày, sàn và chỉ số",
                    ["day", "board", "metric", "n_z", "share_watch", "share_alert", "watch", "alert", "sample", "provisional", "calibration_dates"],
                    ["Ngày", "Sàn", "Chỉ số", "Số thanh có z", "Tỷ lệ |z| >= WATCH", "Tỷ lệ |z| >= ALERT", "Ngưỡng WATCH", "Ngưỡng ALERT",
                     "Trong mẫu / ngoài mẫu", "Ngưỡng", "Ngày hiệu chỉnh ngưỡng"],
                    rows, rt._src("metrics_1m, symbol_board", days), "số thanh phút; tỷ lệ trong [0, 1]; z không có đơn vị", notes,
                    formats={"share_watch": "pct", "share_alert": "pct"})


# ------------------------------------------------------------------------------------------------ 14. delay of the data
def latency(conn: sqlite3.Connection, days: Sequence[str]) -> rt.Table:
    """Per day, kind of data and session: received_at (stamped by the collector) minus ts (stamped by the exchange), in seconds, as it
    is: NOT corrected for the offset of the receiver clock. A row belongs to the session of its exchange time; lunch is left out."""
    windows = [(name, a.strftime("%H:%M:%S"), b.strftime("%H:%M:%S")) for name, (a, b) in zip(SESSIONS, rt.TRADING_SESSIONS)]
    rows: list[list] = []
    empty: list[str] = []
    for day in days:
        for kind, table in LATENCY_SOURCES:
            delays: dict[str, list[float]] = defaultdict(list)
            for ts, received in conn.execute(f"SELECT ts, received_at FROM {table} WHERE ts >= ? AND ts < ?", (day, day + "~")):
                hms = ts[11:19]
                for name, low, high in windows:
                    if low <= hms < high:
                        delays[name].append((datetime.fromisoformat(received) - datetime.fromisoformat(ts)).total_seconds())
                        break
            for name, _, _ in windows:
                x = np.array(delays.get(name, []), dtype=float)
                if not x.size:
                    empty.append(f"{day} {kind} {name}")
                    continue
                median, p95, p99 = (round(float(v), 3) for v in np.percentile(x, [50, 95, 99]))
                rows.append([day, kind, name, int(x.size), round(float(x.min()), 3), median, p95, p99, round(float(x.max()), 3),
                             int((x > 5).sum()), int((x > 30).sum())])
    notes = [
        "Độ trễ = received_at (collector đóng dấu khi lấy frame ra) trừ ts (sàn đóng dấu). Con số GỒM CẢ độ lệch giữa đồng hồ máy thu và đồng hồ sàn, nên có thể âm; "
        "trung vị và nhỏ nhất cho thấy mức lệch đó.",
        "[KẾT QUẢ] Độ trễ đã trừ độ lệch đồng hồ: chưa tính tự động, vì độ lệch của đồng hồ máy thu thay đổi cả trong một ngày; không ước lượng ở đây. "
        "Phép đo thủ công theo đoạn của một ngày: reports/latency_path_2026-11-26.txt.",
        "ts của sổ lệnh chỉ chính xác đến giây, nên độ trễ sổ lệnh gồm thêm tối đa 1 giây. book_snapshot chỉ giữ sổ đã đổi (khung quote lặp không lưu). "
        "Số '> 5 giây' và '> 30 giây' tính trên số chưa trừ lệch đồng hồ.",
        *([f"Không có dữ liệu (không tạo dòng): {'; '.join(empty)}."] if empty else []),
        *_interruptions(conn, days),
    ]
    return rt.Table("14_do_tre", "Độ trễ của dữ liệu nhận được (chưa trừ lệch đồng hồ)",
                    ["day", "kind", "session", "n", "min_s", "median_s", "p95_s", "p99_s", "max_s", "n_over_5", "n_over_30"],
                    ["Ngày", "Loại", "Buổi", "Số bản ghi", "Nhỏ nhất (giây)", "Trung vị (giây)", "p95 (giây)", "p99 (giây)", "Lớn nhất (giây)",
                     "Số bản ghi > 5 giây", "Số bản ghi > 30 giây"],
                    rows, rt._src("trade_tick, book_snapshot (cột ts, received_at)", days), "giây; số bản ghi", notes)


# ------------------------------------------------------------------------------------------------ 15. collector events
def _frames_by_day(conn: sqlite3.Connection) -> dict[str, Counter]:
    out: dict[str, Counter] = defaultdict(Counter)
    for day, kind, n in conn.execute("SELECT substr(received_at, 1, 10), kind, COUNT(*) FROM raw_message GROUP BY 1, 2"):
        out[day][kind] = n
    return out


def event_days(conn: sqlite3.Connection, exclude: Sequence[str] = ()) -> list[str]:
    """Every day with a collector event or a raw frame (a day on which the collector ran but received nothing counts), except `exclude`."""
    days = {r[0] for r in conn.execute("SELECT DISTINCT substr(ts, 1, 10) FROM collector_events")}
    days |= set(_frames_by_day(conn))
    return sorted(days - set(exclude))


def collector_events(conn: sqlite3.Connection, days: Sequence[str]) -> rt.Table:
    frames = _frames_by_day(conn)
    rows: list[list] = []
    for day in days:
        date.fromisoformat(day)
        events = conn.execute("SELECT ts, event, detail FROM collector_events WHERE ts >= ? AND ts < ? ORDER BY ts, id", (day, day + "~")).fetchall()
        count: Counter = Counter(e[1] for e in events)
        ack: Counter = Counter()
        for e in events:
            if e[1] == "SUBSCRIBE_ACK":
                try:
                    ack[json.loads(e[2]).get("status")] += 1
                except (TypeError, ValueError, AttributeError):
                    ack[None] += 1
        other = len(events) - sum(count[n] for n in NAMED_EVENTS) - count["SUBSCRIBE_ACK"] - count["PARSE_ERROR"]
        rows.append([day, *(frames.get(day, Counter())[k] for k in FRAME_KINDS), *(count[n] for n in NAMED_EVENTS), ack["ok"], ack["error"],
                     count["PARSE_ERROR"], other, events[0][0][11:19] if events else None, events[-1][0][11:19] if events else None])
    notes = [
        "Số đếm từ raw_message (frame dữ liệu) và collector_events của từng ngày, kể cả ngày collector chạy mà không nhận frame nào. "
        "Lý do một ngày không có dữ liệu (ví dụ ngày nghỉ) không nằm trong cơ sở dữ liệu: xem docs/design.md.",
        "SILENCE_RECONNECT: watchdog đóng kết nối vì không có frame dữ liệu trong giờ giao dịch (docs/design.md); mỗi lần nối lại gửi lại toàn bộ lệnh đăng ký.",
    ]
    return rt.Table("15_su_kien_collector", "Sự kiện của collector theo ngày",
                    ["day", "frames_quote", "frames_trade", "frames_market_flag", *NAMED_EVENTS, "ack_ok", "ack_error", "parse_error", "other_events",
                     "first_event", "last_event"],
                    ["Ngày", "Frame quote", "Frame trade", "Frame market_flag", *NAMED_EVENTS, "SUBSCRIBE_ACK ok", "SUBSCRIBE_ACK error", "PARSE_ERROR",
                     "Sự kiện khác", "Sự kiện đầu tiên", "Sự kiện cuối cùng"],
                    rows, rt._src("raw_message, collector_events", days), "số frame, số sự kiện; giờ Asia/Ho_Chi_Minh", notes)
