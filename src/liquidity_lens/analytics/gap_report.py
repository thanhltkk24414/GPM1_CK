"""Data-gap report of one trading day, from the database only (read-only).

What counts as lost data: a stretch without a WebSocket connection (rebuilt from collector_events) INSIDE trading time, 09:00-11:30 and
13:00-15:00. A stop in the lunch break, before 09:00 or after 15:00 is not lost data. On top of the events, the number of raw quote and trade
frames per minute is compared with the median of the same segment of the day, to catch minutes that are short of data although no event says
so. Minute bars (metrics_1m) missing in those minutes are counted and the symbols affected are named by number; nothing is filled in or
interpolated.

The ratio threshold (default 0.25: a minute with fewer than a quarter of the segment median is flagged) is a design choice.
Segment medians are taken per kind (quote, trade) over all minutes of the segment; the opening auction (09:00-09:15), the closing auction
(14:30-14:45) and the stretch after 14:45 (only UPCOM trades) each have their own baseline. A minute with zero frames is flagged whenever its segment median is above zero.
"""
from __future__ import annotations

import sqlite3
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from liquidity_lens import config
from liquidity_lens.analytics.report_tables import DatabaseMissing, connect_ro  # noqa: F401  (re-exported)
from liquidity_lens.data.report import connection_gaps

SESSIONS = ((time(9, 0), time(11, 30)), (time(13, 0), time(15, 0)))
# Phases of the day, each with its own baseline: HOSE is in ATO until 09:15 and HOSE/HNX are in ATC 14:30-14:45 (few trades, no continuous
# matching), and only UPCOM trades after 14:45 (docs/design.md 1.1).
SEGMENTS = (("mở cửa", time(9, 0), time(9, 15)), ("sáng", time(9, 15), time(11, 30)), ("chiều", time(13, 0), time(14, 30)),
            ("ATC", time(14, 30), time(14, 45)), ("cuối phiên (chỉ UPCOM)", time(14, 45), time(15, 0)))
DEFAULT_RATIO = 0.25
EVENT_KINDS = ("COLLECTOR_START", "DISCONNECT", "CONNECT_FAILED", "RECONNECT_WAIT", "SILENCE_WARNING")
STOP_KINDS = ("SESSION_SUMMARY", "STOPPED")
NEIGHBOUR_MINUTES = 10


def _in_trading(t: time) -> bool:
    return any(a <= t < b for a, b in SESSIONS)


def _hms(ts: str) -> str:
    return ts[11:19]


def _dt(day: date, hms: str) -> datetime:
    return datetime.fromisoformat(f"{day.isoformat()}T{hms}").replace(tzinfo=config.TZ)


def _short(text: str | None, n: int = 80) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 3] + "..."


# ------------------------------------------------------------------------------------------------ events and gaps
@dataclass(frozen=True)
class Event:
    time: str
    event: str
    detail: str
    in_trading: bool


def list_events(conn: sqlite3.Connection, day: date, kinds=EVENT_KINDS) -> list[Event]:
    rows = conn.execute(
        f"SELECT ts, event, detail FROM collector_events WHERE ts LIKE ? AND event IN ({','.join('?' * len(kinds))}) ORDER BY id",
        (day.isoformat() + "%", *kinds)).fetchall()
    return [Event(_hms(r[0]), r[1], _short(r[2]), _in_trading(time.fromisoformat(_hms(r[0])))) for r in rows]


@dataclass(frozen=True)
class Gap:
    start: str
    end: str | None
    seconds: int | None
    cause: str
    lost_seconds: int           # seconds of the gap that fall inside trading time (0 for a lunch-break or out-of-hours stop)
    start_is_estimate: bool = False


def trading_gaps(conn: sqlite3.Connection, day: date) -> list[Gap]:
    sessions = [(_dt(day, a.isoformat()), _dt(day, b.isoformat())) for a, b in SESSIONS]
    out = []
    for g in connection_gaps(conn, day):
        start = datetime.fromisoformat(g["start"]).astimezone(config.TZ)
        end = datetime.fromisoformat(g["end"]).astimezone(config.TZ) if g["end"] else sessions[-1][1]
        lost = sum(max(0.0, (min(end, c) - max(start, o)).total_seconds()) for o, c in sessions)
        out.append(Gap(_hms(g["start"]), _hms(g["end"]) if g["end"] else None, g["seconds"], g["cause"], round(lost),
                       bool(g.get("start_is_estimate"))))
    return out


def _lost_minutes(day: date, gaps: list[Gap]) -> set[str]:
    """HH:MM of every trading minute that overlaps a stretch of lost data."""
    minutes: set[str] = set()
    for g in gaps:
        if g.lost_seconds <= 0:
            continue
        t = _dt(day, g.start).replace(second=0)
        end = _dt(day, g.end) if g.end else _dt(day, "15:00:00")
        while t < end:
            if _in_trading(t.time()):
                minutes.add(t.strftime("%H:%M"))
            t += timedelta(minutes=1)
    return minutes


def missing_snapshot_runs(conn: sqlite3.Connection, day: date) -> list[list[str]]:
    """Runs of trading minutes (HH:MM) strictly between the day's first and last book_snapshot minute in which NO symbol has a snapshot.
    The lunch break is not trading time; the edges of the day are not judged (only a hole inside the data is certain). Read only."""
    try:
        have = {r[0] for r in conn.execute("SELECT DISTINCT substr(ts, 12, 5) FROM book_snapshot WHERE ts LIKE ?", (day.isoformat() + "%",))}
    except sqlite3.DatabaseError:
        return []
    if not have:
        return []
    first, last = min(have), max(have)
    missing = [m for a, b in SESSIONS for m in _segment_minutes(a, b) if first < m < last and m not in have]
    return _group(missing)


# ------------------------------------------------------------------------------------------------ frames per minute
@dataclass(frozen=True)
class Segment:
    name: str
    start: str
    end: str
    n_minutes: int
    median_quote: float
    median_trade: float


@dataclass(frozen=True)
class MinuteCount:
    minute: str
    quote: int
    trade: int
    segment: str


@dataclass(frozen=True)
class Window:
    first: str
    last: str
    n_minutes: int
    explained_by_gap: bool
    flagged_by_frames: bool
    silence_warnings: tuple[str, ...] = ()      # HH:MM:SS of SILENCE_WARNING events inside the window


@dataclass
class MinuteReport:
    segments: list[Segment]
    flagged: list[MinuteCount]
    windows: list[Window]
    gap_minutes: list[str] = field(default_factory=list)
    note: str = ""
    ratio: float = DEFAULT_RATIO


def _segment_minutes(start: time, end: time) -> list[str]:
    t, stop = datetime.combine(date(2000, 1, 1), start), datetime.combine(date(2000, 1, 1), end)
    out = []
    while t < stop:
        out.append(t.strftime("%H:%M"))
        t += timedelta(minutes=1)
    return out


def _minute_frames(conn: sqlite3.Connection, day: date) -> dict[str, tuple[int, int]]:
    acc: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for hm, kind, n in conn.execute(
        "SELECT substr(received_at, 12, 5), kind, COUNT(*) FROM raw_message WHERE received_at LIKE ? AND kind IN ('quote', 'trade') "
        "GROUP BY 1, 2", (day.isoformat() + "%",)):
        acc[hm][0 if kind == "quote" else 1] = n
    return {k: (v[0], v[1]) for k, v in acc.items()}


def _split_by(run: list[str], marked: set[str]) -> list[list[str]]:
    parts: list[list[str]] = []
    for m in run:
        if parts and (parts[-1][-1] in marked) == (m in marked):
            parts[-1].append(m)
        else:
            parts.append([m])
    return parts


def _group(minutes: list[str]) -> list[list[str]]:
    runs: list[list[str]] = []
    for m in sorted(minutes):
        if runs and (datetime.strptime(m, "%H:%M") - datetime.strptime(runs[-1][-1], "%H:%M")) == timedelta(minutes=1):
            runs[-1].append(m)
        else:
            runs.append([m])
    return runs


def minute_report(conn: sqlite3.Connection, day: date, ratio: float = DEFAULT_RATIO) -> MinuteReport:
    frames = _minute_frames(conn, day)
    gaps = trading_gaps(conn, day)
    gap_minutes = _lost_minutes(day, gaps)
    if not frames:
        return MinuteReport([], [], [], sorted(gap_minutes), "Không có frame quote hoặc trade nào của ngày này trong raw_message: "
                            "không so sánh được số frame theo phút.", ratio)
    segments, flagged = [], []
    notes = []
    for name, a, b in SEGMENTS:
        minutes = _segment_minutes(a, b)
        counts = [(m, *frames.get(m, (0, 0))) for m in minutes]
        mq = statistics.median(c[1] for c in counts)
        mt = statistics.median(c[2] for c in counts)
        segments.append(Segment(name, a.strftime("%H:%M"), b.strftime("%H:%M"), len(minutes), mq, mt))
        if mq == 0 and mt == 0:
            # the median is useless as a baseline, but a trading minute with no frame at all is still a hole in the data
            empty = [(m, q, t) for m, q, t in counts if q == 0 and t == 0]
            notes.append(f"Đoạn '{name}' có trung vị 0 frame/phút: không so sánh được theo tỷ lệ; {len(empty)}/{len(minutes)} phút không có frame nào "
                         "vẫn bị gắn cờ.")
            flagged.extend(MinuteCount(m, q, t, name) for m, q, t in empty)
            continue
        for m, q, t in counts:
            if (mq > 0 and q < ratio * mq) or (mt > 0 and t < ratio * mt):
                flagged.append(MinuteCount(m, q, t, name))
    flagged.sort(key=lambda c: c.minute)
    flagged_set = {c.minute for c in flagged}
    warnings = [(e.time[:5], e.time) for e in list_events(conn, day, ("SILENCE_WARNING",))]
    windows = []
    for run in _group(sorted(flagged_set | gap_minutes)):
        for part in _split_by(run, gap_minutes):        # a stretch inside the connection gap and one outside it are reported apart
            windows.append(Window(part[0], part[-1], len(part), part[0] in gap_minutes, any(m in flagged_set for m in part),
                                  tuple(t for hm, t in warnings if part[0] <= hm <= part[-1])))
    return MinuteReport(segments, flagged, windows, sorted(gap_minutes), " ".join(notes), ratio)


# ------------------------------------------------------------------------------------------------ minute bars
@dataclass(frozen=True)
class BarWindow:
    first: str
    last: str
    explained_by_gap: bool
    bars_missing_estimate: int
    symbols_affected: int


@dataclass
class BarReport:
    windows: list[BarWindow]
    total_bars_missing: int
    total_symbols_affected: int
    n_bars_day: int
    note: str


def _bars_per_minute(conn: sqlite3.Connection, day: date) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for sym, hm in conn.execute("SELECT symbol, substr(minute, 12, 5) FROM metrics_1m WHERE minute LIKE ?", (day.isoformat() + "%",)):
        out[hm].add(sym)
    return out


def _trading_minutes() -> list[str]:
    return [m for _, a, b in SEGMENTS for m in _segment_minutes(a, b)]


def _bar_report_vs_reference(conn, mr, per_minute, ref_day, ratio) -> BarReport:
    """Missing bars counted against a complete day: per trading minute, symbols with a bar on the reference day minus symbols on this day."""
    ref = _bars_per_minute(conn, ref_day)
    n_day = sum(len(v) for v in per_minute.values())
    gap_minutes = set(mr.gap_minutes)
    frame_minutes = {m for w in mr.windows for m in _expand(w)}
    short = {m for m in _trading_minutes() if ref.get(m) and len(per_minute.get(m, ())) < ratio * len(ref[m])}
    windows, union = [], set()
    for run in _group(sorted(short | frame_minutes)):
        for part in _split_by(run, gap_minutes):
            missing = sum(max(0, len(ref.get(m, ())) - len(per_minute.get(m, ()))) for m in part)
            affected = set().union(*(ref.get(m, set()) for m in part)) - set().union(*(per_minute.get(m, set()) for m in part))
            union |= affected
            windows.append(BarWindow(part[0], part[-1], part[0] in gap_minutes, missing, len(affected)))
    note = (f"Ước lượng theo ngày tham chiếu {ref_day.isoformat()}: thanh thiếu = số mã có thanh của ngày tham chiếu trừ số mã có thanh của ngày này "
            f"trong cùng phút, chỉ tính các phút giao dịch mà ngày này có dưới {ratio:.0%} số thanh của ngày tham chiếu hoặc nằm trong cửa sổ thiếu frame; "
            "không điền và không nội suy. Hai ngày có thể có số mã hoạt động khác nhau nên đây chỉ là cỡ độ lớn, không phải số chính xác. "
            "Phút có frame trở lại mà vẫn không có thanh (ví dụ thiếu cờ phiên) cũng được tính là thiếu. Mã bị ảnh hưởng = mã có thanh ở ngày tham chiếu "
            "trong cửa sổ nhưng không có thanh nào của ngày này trong cửa sổ.")
    return BarReport(windows, sum(w.bars_missing_estimate for w in windows), len(union), n_day, note)


def bar_report(conn: sqlite3.Connection, day: date, ratio: float = DEFAULT_RATIO, reference_day: date | None = None) -> BarReport:
    mr = minute_report(conn, day, ratio)
    per_minute = _bars_per_minute(conn, day)
    if reference_day is not None and per_minute:
        return _bar_report_vs_reference(conn, mr, per_minute, reference_day, ratio)
    n_day = sum(len(v) for v in per_minute.values())
    note = ("Thanh thiếu = số thanh của phút trừ trung vị số thanh mỗi phút của cùng đoạn (các phút không bị gắn cờ), chỉ là ước lượng, "
            "không điền và không nội suy; thanh cũng thiếu một cách tự nhiên khi sổ không đổi (snapshot trùng không được lưu). "
            "Mã bị ảnh hưởng = mã có thanh trong 10 phút trước hoặc sau cửa sổ nhưng không có thanh nào trong cửa sổ.")
    if not per_minute:
        return BarReport([], 0, 0, 0, "Chưa có thanh metrics_1m của ngày này (chạy scripts/materialize.py). " + note)
    affected_minutes = {m for w in mr.windows for m in _expand(w)}
    baselines = {}
    for name, a, b in SEGMENTS:
        normal = [len(per_minute.get(m, ())) for m in _segment_minutes(a, b) if m not in affected_minutes]
        baselines[name] = statistics.median(normal) if normal else 0
    seg_of = {m: name for name, a, b in SEGMENTS for m in _segment_minutes(a, b)}
    windows, union, no_baseline = [], set(), []
    for w in mr.windows:
        minutes = _expand(w)
        missing = sum(max(0, baselines.get(seg_of.get(m, ""), 0) - len(per_minute.get(m, ()))) for m in minutes)
        inside = set().union(*(per_minute.get(m, set()) for m in minutes))
        first_t = datetime.strptime(w.first, "%H:%M")
        last_t = datetime.strptime(w.last, "%H:%M")
        around: set[str] = set()
        for k in range(1, NEIGHBOUR_MINUTES + 1):
            around |= per_minute.get((first_t - timedelta(minutes=k)).strftime("%H:%M"), set())
            around |= per_minute.get((last_t + timedelta(minutes=k)).strftime("%H:%M"), set())
        affected = around - inside
        union |= affected
        windows.append(BarWindow(w.first, w.last, w.explained_by_gap, int(missing), len(affected)))
        if baselines.get(seg_of.get(w.first, ""), 0) == 0:
            no_baseline.append(w)
    if no_baseline:
        note += (" Cửa sổ " + ", ".join(f"{w.first}-{w.last}" for w in no_baseline) +
                 ": không ước lượng được số thanh thiếu vì đoạn đó không có thanh nào ngoài cửa sổ để làm đường cơ sở. Dùng --reference-date NGÀY (một ngày đầy đủ) để so với ngày đó.")
    return BarReport(windows, sum(w.bars_missing_estimate for w in windows), len(union), n_day, note)


def _expand(w: Window) -> list[str]:
    t, stop = datetime.strptime(w.first, "%H:%M"), datetime.strptime(w.last, "%H:%M")
    out = []
    while t <= stop:
        out.append(t.strftime("%H:%M"))
        t += timedelta(minutes=1)
    return out


# ------------------------------------------------------------------------------------------------ rendering
def _dur(seconds: int | None) -> str:
    return "?" if seconds is None else f"{seconds} giây ({seconds // 60} phút {seconds % 60} giây)"


def render(conn: sqlite3.Connection, day: date, ratio: float = DEFAULT_RATIO, reference_day: date | None = None) -> str:
    events = list_events(conn, day)
    stops = list_events(conn, day, STOP_KINDS)
    gaps = trading_gaps(conn, day)
    mr = minute_report(conn, day, ratio)
    br = bar_report(conn, day, ratio, reference_day)
    L = [f"# Báo cáo gián đoạn dữ liệu ngày {day.isoformat()}", "",
         "Nguồn: collector_events, raw_message, metrics_1m của cơ sở dữ liệu (mở chỉ đọc). Giờ Asia/Ho_Chi_Minh. Giờ giao dịch tính là mất dữ liệu: "
         "09:00-11:30 và 13:00-15:00; khoảng đứt trong nghỉ trưa, trước 09:00 hoặc sau 15:00 không tính. Không điền hay nội suy bất kỳ số nào.", "",
         "## Sự kiện của collector", ""]
    if events:
        L += ["| Giờ | Sự kiện | Trong giờ giao dịch | Chi tiết |", "| --- | --- | --- | --- |"]
        L += [f"| {e.time} | {e.event} | {'có' if e.in_trading else 'không'} | {e.detail.replace('|', '/')} |" for e in events]
    else:
        L.append("Không có sự kiện COLLECTOR_START, DISCONNECT, CONNECT_FAILED hoặc RECONNECT_WAIT của ngày này.")
    if stops:
        L += ["", "Dừng collector (SESSION_SUMMARY hoặc STOPPED): " + ", ".join(f"{s.time}{' (nghỉ trưa)' if '11:30' <= s.time < '13:00' else ''}" for s in stops)]
    L += ["", "## Gián đoạn trong giờ giao dịch", ""]
    lost = [g for g in gaps if g.lost_seconds > 0]
    if lost:
        L += ["| Bắt đầu | Kết thúc | Độ dài | Trong giờ giao dịch | Nguyên nhân |", "| --- | --- | --- | --- | --- |"]
        L += [f"| {g.start}{' (ước lượng)' if g.start_is_estimate else ''} | {g.end or 'chưa kết nối lại'} | {_dur(g.seconds)} | {g.lost_seconds} giây | {g.cause} |" for g in lost]
        L += ["", f"Tổng: {len(lost)} khoảng, {sum(g.lost_seconds for g in lost)} giây trong giờ giao dịch."]
    else:
        L.append("Không có khoảng mất kết nối nào trong giờ giao dịch.")
    outside = [g for g in gaps if g.lost_seconds == 0]
    if outside:
        L += ["", "Khoảng đứt ngoài giờ giao dịch (không tính là mất dữ liệu): " + "; ".join(
            f"{g.start} đến {g.end or '?'} ({g.cause}{', nghỉ trưa' if '11:30' <= g.start < '13:00' else ''})" for g in outside)]
    L += ["", "## Phút thiếu theo số frame", ""]
    if mr.segments:
        L += [f"Ngưỡng: phút có số frame quote hoặc trade dưới {ratio:.0%} trung vị cùng đoạn bị gắn cờ (ngưỡng chọn khi thiết kế). Mỗi pha có đường cơ sở riêng: mở cửa 09:00-09:15 (HOSE ATO), ATC 14:30-14:45 và sau 14:45 (chỉ UPCOM còn khớp) có ít lệnh khớp hơn khớp liên tục.", "",
              "| Đoạn | Từ | Đến | Số phút | Trung vị quote/phút | Trung vị trade/phút |", "| --- | --- | --- | --- | --- | --- |"]
        L += [f"| {s.name} | {s.start} | {s.end} | {s.n_minutes} | {s.median_quote:g} | {s.median_trade:g} |" for s in mr.segments]
    if mr.note:
        L += ["", mr.note]
    if mr.windows:
        L += ["", "| Từ | Đến | Số phút | Nguyên nhân | SILENCE_WARNING trong cửa sổ |", "| --- | --- | --- | --- | --- |"]
        for w in mr.windows:
            cause = "trùng khoảng mất kết nối" if w.explained_by_gap else "không có sự kiện mất kết nối nào giải thích (không có frame hoặc số frame thấp bất thường)"
            L.append(f"| {w.first} | {w.last} | {w.n_minutes} | {cause} | {', '.join(w.silence_warnings) or '-'} |")
        if mr.flagged:
            L += ["", "Phút thiếu theo số frame (quote / trade): " + ", ".join(f"{m.minute} ({m.quote}/{m.trade})" for m in mr.flagged)]
    elif mr.segments:
        L += ["", "Không có phút nào thiếu so với trung vị cùng đoạn."]
    L += ["", "## Thanh metrics_1m thiếu", ""]
    if br.windows:
        L += ["| Từ | Đến | Giải thích bằng gián đoạn | Thanh thiếu (ước lượng) | Số mã bị ảnh hưởng |", "| --- | --- | --- | --- | --- |"]
        L += [f"| {w.first} | {w.last} | {'có' if w.explained_by_gap else 'không'} | {w.bars_missing_estimate} | {w.symbols_affected} |" for w in br.windows]
        L += ["", f"Tổng thanh thiếu ước lượng: {br.total_bars_missing}; số mã bị ảnh hưởng (hợp các cửa sổ): {br.total_symbols_affected}; thanh có trong ngày: {br.n_bars_day}."]
    else:
        L.append(f"Không có cửa sổ thiếu nên không có thanh thiếu nào để đếm (thanh có trong ngày: {br.n_bars_day}).")
    L += ["", br.note]
    return "\n".join(L).rstrip("\n") + "\n"
