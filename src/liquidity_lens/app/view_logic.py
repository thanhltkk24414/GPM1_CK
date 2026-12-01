"""Pure logic and fixed texts for the dashboard (no Streamlit import, so it is unit-tested without a UI).

The dashboard only reads SQLite through app/queries.py: it never authenticates and never touches the network.
"""
from __future__ import annotations

import html
import math
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Mapping, Sequence

import pandas as pd

from liquidity_lens import config
from liquidity_lens.app import labels

DISCONNECT_EVENTS = frozenset({"DISCONNECT", "CONNECT_FAILED", "RECONNECT_WAIT"})
STATUS_CAPTION = ("Trạng thái suy ra từ dữ liệu trong cơ sở dữ liệu (thời điểm khung cuối và sự kiện collector cuối), "
                  "không kiểm tra collector trực tiếp.")


@dataclass(frozen=True)
class ConnectionStatus:
    level: str      # ok | warn | error | idle | none
    label: str
    detail: str
    caption: str = STATUS_CAPTION


def market_phase(now: datetime) -> str:
    """"holiday" on a date of config.MARKET_HOLIDAYS (all day), "trading" inside a session of config.STATUS_SESSIONS (Monday to Friday), "lunch" between the morning and the afternoon session, else "closed"
    (before the open, after the close, weekend). Public holidays are not known."""
    local = now.astimezone(config.TZ)
    if local.date().isoformat() in config.MARKET_HOLIDAYS:
        return "holiday"
    if local.weekday() >= 5:
        return "closed"
    t = local.time()
    (open_am, close_am), (open_pm, close_pm) = config.STATUS_SESSIONS
    if open_am <= t < close_am or open_pm <= t < close_pm:
        return "trading"
    return "lunch" if close_am <= t < open_pm else "closed"


def sample_banner(info: dict | None) -> str | None:
    """One line shown at the top of the page when the database is the submission's data_sample (queries.sample_info), else None."""
    if not info:
        return None
    days = sorted(datetime.fromisoformat(d) for d in info["days"])
    if not days:
        when = ""
    elif len(days) == 1:
        when = f", {days[0]:%d/%m/%Y}"
    elif len({(d.month, d.year) for d in days}) == 1:
        when = f", {days[0]:%d}-{days[-1]:%d/%m/%Y}"
    else:
        when = f", {days[0]:%d/%m/%Y}-{days[-1]:%d/%m/%Y}"
    return f"Đang xem dữ liệu mẫu trích ({info['n_symbols']} mã{when}), không phải toàn thị trường."


def connection_status(status: pd.DataFrame, now: datetime, sample: bool = False, day: date | None = None) -> ConnectionStatus:
    """Connection status from queries.data_status (one row) and the current time. `sample`: the database is the submission's data_sample,
    whose raw_message is empty by design, so there is no live stream to report.

    `day` is the day the dashboard is VIEWING (None: judge by the current clock only, as before). A viewed day that is in config.MARKET_HOLIDAYS is a holiday;
    any other viewed day before today is a collected, finished session ("Dữ liệu lịch sử"), whatever today is (a holiday today does not make 23/11 a holiday);
    only the viewed day = today gets the live states (receiving, lost, lunch, closed)."""
    row = status.iloc[0]
    has_data = bool(row.get("has_data", False))                          # rows in trade_tick, book_snapshot or metrics_1m (queries.data_status)
    if sample and (int(row["frames_total"]) == 0 or pd.isna(row["last_received_at"])):
        return ConnectionStatus("idle", "DB mẫu: không có luồng trực tiếp", "raw_message của DB mẫu để trống; các trang bên dưới đọc dữ liệu đã trích.")
    holiday = day is not None and day.isoformat() in config.MARKET_HOLIDAYS
    if has_data and int(row["frames_total"]) == 0 and not holiday:        # an export without raw frames: stored data, no live stream to judge
        past = day is not None and day < now.astimezone(config.TZ).date()
        label = f"Dữ liệu lịch sử · phiên {day:%d/%m/%Y}" if past else "Dữ liệu đã thu · không có luồng trực tiếp"
        return ConnectionStatus("idle", label, "raw_message trống (cơ sở dữ liệu không kèm khung thô) nên không kiểm tra luồng trực tiếp; các trang đọc dữ liệu đã lưu.")
    if not has_data and (int(row["frames_total"]) == 0 or pd.isna(row["last_received_at"])):
        return ConnectionStatus("none", "Chưa có dữ liệu trong cơ sở dữ liệu", "Chưa có khung thô, tick, snapshot sổ lệnh hay thanh phút.")
    age = float(row["age_seconds"])
    event = row["last_event"] if isinstance(row["last_event"], str) else None
    last = pd.Timestamp(row["last_received_at"]).tz_convert(config.TZ) if pd.notna(row["last_received_at"]) else None
    when = f"Khung cuối lúc {last:%Y-%m-%d %H:%M:%S}" if last is not None else "Chưa có khung nào"
    ago = f"{age:.0f} giây" if age < 120 else f"{age / 60:.0f} phút" if age < 7200 else f"{age / 3600:.0f} giờ"
    today = now.astimezone(config.TZ).date()
    if day is not None and day.isoformat() in config.MARKET_HOLIDAYS:
        return ConnectionStatus("idle", "Ngày nghỉ lễ, thị trường không giao dịch",
                                f"{config.MARKET_HOLIDAYS[day.isoformat()]}: không có dữ liệu giao dịch ngày {day:%d/%m/%Y} là bình thường, không phải sự cố. "
                                f"{when} (cách đây {ago}); collector có thể vẫn ghi sự kiện kết nối nhưng không có khung dữ liệu.")
    if day is not None and day < today:
        return ConnectionStatus("idle", f"Dữ liệu lịch sử · phiên {day:%d/%m/%Y}",
                                f"Phiên {day:%d/%m/%Y} đã thu xong; các trang đọc dữ liệu đã lưu, không kiểm tra luồng trực tiếp. {when} (cách đây {ago}).")
    phase = market_phase(now)
    if phase == "holiday":
        return ConnectionStatus("idle", "Ngày nghỉ lễ, thị trường không giao dịch",
                                f"{config.MARKET_HOLIDAYS[today.isoformat()]}: không có dữ liệu giao dịch hôm nay là bình thường, không phải sự cố. "
                                f"{when} (cách đây {ago}); collector có thể vẫn ghi sự kiện kết nối nhưng không có khung dữ liệu.")
    if phase == "closed":
        return ConnectionStatus("idle", "Ngoài giờ giao dịch / phiên đã đóng", f"{when} (cách đây {ago}). Không kiểm tra luồng dữ liệu ngoài giờ giao dịch.")
    if phase == "lunch":
        return ConnectionStatus("idle", "Nghỉ trưa", f"{when} (cách đây {ago}). Phiên chiều bắt đầu lúc {config.STATUS_SESSIONS[1][0]:%H:%M}.")
    if age <= config.STATUS_STALE_SECONDS:
        return ConnectionStatus("ok", "Đang nhận dữ liệu",
                                f"{when} (cách đây {age:.0f} giây); {int(row['frames_recent'])} khung trong {int(row['window_minutes'])} phút gần nhất.")
    if event in DISCONNECT_EVENTS:
        cause = f"Sự kiện collector cuối: {event}: collector đang mất kết nối hoặc thử kết nối lại."
    else:
        cause = f"Sự kiện collector cuối: {event or 'không có'}: không thấy dấu hiệu mất kết nối, collector có thể đã dừng."
    return ConnectionStatus("error", "Mất kết nối / collector dừng", f"{when} (cách đây {ago}), quá {config.STATUS_STALE_SECONDS} giây trong giờ giao dịch. {cause}")


def ranking_summary(ranking: pd.DataFrame) -> dict:
    """Aggregate indicators of a ranking table; None (not 0) when there is no data."""
    if ranking.empty:
        return {"n_symbols": 0, "median_spread_bps": None, "total_volume": None, "n_bars": None, "tightest_symbol": None}
    spread = ranking["spread_bps_median"].dropna()
    return {
        "n_symbols": int(len(ranking)),
        "median_spread_bps": float(spread.median()) if len(spread) else None,
        "total_volume": int(ranking["volume_total"].sum()),
        "n_bars": int(ranking["n_bars"].sum()),
        "tightest_symbol": str(ranking.iloc[0]["symbol"]),
    }


def alert_summary(alerts: pd.DataFrame, episodes: pd.DataFrame) -> dict:
    return {
        "n_alerts": int(len(alerts)),
        "n_episodes": int(len(episodes)),
        "n_alert_severity": int((alerts["severity"] == "ALERT").sum()) if len(alerts) else 0,
        "n_symbols": int(alerts["symbol"].nunique()) if len(alerts) else 0,
    }


@dataclass(frozen=True)
class ThresholdBanner:
    provisional: bool
    text: str


def threshold_label_from(thresholds: pd.DataFrame) -> str:
    """Label of the thresholds (labels.threshold_label) from the table of queries.alert_thresholds; the provisional label when there is none."""
    return labels.threshold_label(int(thresholds.iloc[0]["n_sessions"]) if thresholds is not None and not thresholds.empty else 0)


def threshold_banner(thresholds: pd.DataFrame) -> ThresholdBanner:
    """Text shown above alerts. Provisional until the thresholds are final (config.THRESHOLD_FINAL_MIN_SESSIONS)."""
    if thresholds.empty:
        return ThresholdBanner(True, "Chưa có ngưỡng hiệu chỉnh (chưa có z-score trong các ngày hiệu chỉnh): "
                                     "chạy scripts/materialize.py trước.")
    row = thresholds.iloc[0]
    base = (f"Ngưỡng theo phân vị của |z| từng chỉ số (WATCH = p{round(config.ALERT_WATCH_PERCENTILE * 100)}, "
            f"ALERT = p{round(config.ALERT_ALERT_PERCENTILE * 100)}), hiệu chỉnh trên {int(row['n_sessions'])} phiên "
            f"({row['calibration_dates']}).")
    if bool(thresholds["provisional"].all()):
        return ThresholdBanner(True, f"**ngưỡng tạm thời, hiệu chỉnh trong mẫu, cho đến khi hiệu chỉnh chính thức.** {base} Chốt lại khi có từ "
                                     f"{config.THRESHOLD_FINAL_MIN_SESSIONS} phiên; tỷ lệ cảnh báo trong mẫu bằng mục tiêu "
                                     f"theo cấu trúc. {labels.OUT_OF_SAMPLE_NOTE}")
    return ThresholdBanner(False, f"{base} Tỷ lệ cảnh báo trong mẫu bằng mục tiêu theo cấu trúc. {labels.OUT_OF_SAMPLE_NOTE}")


METRIC_NOTES = {
    "obi3": "OBI3: mất cân bằng khối lượng 3 mức giá tốt nhất mỗi phía, trong [-1, 1]. Cảnh báo cho cả hai chiều (|z| lớn).",
    "spread_bps": "spread_bps: chênh lệch giá mua tốt nhất và bán tốt nhất, tính theo điểm cơ bản của giá giữa. "
                  "Cảnh báo cho cả hai chiều; trên dữ liệu 18/11 chủ yếu là spread nới rộng.",
    "volume": "volume: khối lượng khớp liên tục trong phút. Cảnh báo volume là volume tăng bất thường so với 30 thanh "
              "gần nhất của chính mã đó (volume thấp bất thường không xảy ra với ngưỡng hiện tại).",
}

DISCLAIMER = (
    "Liquidity Lens là công cụ phân tích học thuật, không phải khuyến nghị đầu tư. OBI và z-score là chỉ báo mô tả "
    "trạng thái sổ lệnh và hoạt động khớp lệnh; không dự báo giá, không phải khuyến nghị mua hoặc bán, và cảnh báo chỉ là "
    "bất thường thống kê so với chính mã đó, không kết luận về nguyên nhân."
)

PRODUCT_NAME = "Liquidity Lens"
PRODUCT_GOAL = (
    "Giám sát thanh khoản và mất cân bằng sổ lệnh của cổ phiếu HOSE, HNX và UPCOM theo từng phút, từ sổ lệnh 3 mức giá và khớp lệnh "
    "thu từ SSI FastConnect Data."
)
PRODUCT_AUDIENCE = (
    "Nhà đầu tư cá nhân, chuyên viên phân tích, sinh viên và nhà nghiên cứu cần so sánh thanh khoản giữa các mã và sàn, hoặc tìm các phút "
    "có hoạt động bất thường để xem xét thêm. Công cụ mô tả, không đưa ra khuyến nghị giao dịch."
)

_METHODS_TEMPLATE = """
**Nguồn và phạm vi.** Dữ liệu do collector thu từ SSI FastConnect Data qua WebSocket và lưu vào SQLite; dashboard chỉ đọc
tệp này, không đăng nhập và không gọi mạng. Sổ lệnh chỉ có **3 mức giá tốt nhất** mỗi phía, nên mọi chỉ số phản ánh phần sổ
nhìn thấy, không phải toàn bộ sổ lệnh. Giá là VND (số nguyên), thời gian theo Asia/Ho_Chi_Minh.

**Chỉ số theo phút.** Mỗi mã và phút lấy snapshot sổ lệnh dùng được cuối cùng trong phiên khớp liên tục (cờ phiên hiệu lực
của chính sàn đó). Không lấy trung bình, không điền tiếp: phút mà sổ không đổi có thể không có thanh.
- `spread_bps = (ask1 − bid1) / mid × 10.000`, `mid = (ask1 + bid1) / 2`.
- `OBI3 = (ΣV_bid − ΣV_ask) / (ΣV_bid + ΣV_ask)` trên 3 mức tốt nhất; độ sâu 3 mức = tổng khối lượng 3 mức.
- `volume` = tổng khối lượng khớp trong phút, cộng từ các bản tin trade (mỗi bản tin là một lần khớp, không phải một lệnh đặt). Khớp mở cửa
  HOSE (ATO) không nằm trong chỉ số theo phút, và khớp định kỳ ATO/ATC chưa nằm trong chỉ số nào. {VOLUME_CHECK}

**Z-score và cảnh báo.** `z = (x − trung bình) / σ`, với trung bình và σ (mẫu) của tối đa 30 thanh (phút có thanh) trước đó, tối thiểu 15 quan sát, của cùng mã, cùng ngày,
cùng buổi sáng hoặc chiều (bề rộng thực tế của 30 thanh: trung vị 31 phút, p90 67 phút, p99 119 phút). Mẫu số có sàn để cửa sổ phẳng không cho z cực lớn: spread_bps không nhỏ
hơn 10% của |trung bình| và không nhỏ hơn {SPREAD_FLOOR} bước giá của chính phút đó (quy ra bps theo giá giữa; z gần bằng số bước giá spread nới rộng); OBI3 không nhỏ hơn {OBI3_FLOOR} (p10 của σ trượt trên phiên 18/11); volume không nhỏ hơn 10% của |trung bình| và không
nhỏ hơn {VOLUME_FLOOR} cổ phiếu (10 lô chẵn). Z vững (trung vị và MAD) là một tùy chọn trong cấu hình, không dùng mặc định vì MAD gần 0 trên chuỗi thưa làm z nổ. Cảnh báo WATCH khi
|z| đạt p95 và ALERT khi đạt p99 của phân phối |z| của từng chỉ số; ALERT cần |z| ở mức p99 trong ít nhất 2 phút liên tiếp của cùng mã và chỉ số, một phút đơn lẻ chỉ là WATCH; mã
chưa khớp tổng cộng 0,5 tỷ đồng trong ngày (tính đến hết phút đó) thì không có cảnh báo nào. Cảnh báo liên tiếp của cùng mã và chỉ số cách nhau tối đa 5 phút được gộp
thành một đợt khi hiển thị.

**Giới hạn đã biết.**
- Ngưỡng được hiệu chỉnh chính thức trên 4 phiên 18, 19, 23 và 25/11 (24/11 là ngày nghỉ lễ), nên các ngày này là trong mẫu: tỷ lệ cảnh báo trong mẫu bằng mục tiêu theo cấu trúc. Phiên 25/11 vào hiệu chỉnh dù đối chiếu cấp mã với `securitiesSummary` có 0/15 mã khớp: đây là một nới lỏng điều kiện "đối chiếu khớp", vì chênh lệch được giải thích hoàn toàn bằng khoảng đứt 13:00:00-13:01:42 của collector (kết nối nhàn rỗi qua giờ nghỉ trưa), không phải vì 25/11 khớp.
- {OUT_OF_SAMPLE}
- Ngày nghỉ lễ không có phiên giao dịch: các ngày trong `config.MARKET_HOLIDAYS` (hiện có 24/11/2026, Ngày Văn hóa Việt Nam, theo chủ dự án) được báo là ngày nghỉ lễ chứ không phải mất kết nối; ngày lễ khác chưa có trong danh sách sẽ bị coi là ngày giao dịch.
- Mới có ít phiên dữ liệu; khối lượng chỉ được đối chiếu với `securitiesSummary` cho một số mã mỗi ngày (xem dòng `volume` ở trên).
- Cờ phiên UPCOM đến trễ khoảng 1 giây ở một số mốc đổi phiên nên một ít snapshot đầu phiên bị loại.
- {LATE_ALERTS}
- Mã không có trong bảng `symbol_board` không có cờ phiên và không có thanh phút.
- Vì ALERT cần ít nhất 2 phút liên tiếp, một đột biến chỉ ở phút cuối của buổi (11:29, 14:59) luôn là WATCH, không thể là ALERT; phút cuối chỉ có thể là ALERT khi phút liền trước cũng vượt p99.
"""


NO_RECONCILE_DATA = "Cơ sở dữ liệu này chưa có dữ liệu đối chiếu securitiesSummary."
NO_ALERT_RATE_DATA = "Chưa đủ dữ liệu để so sánh tỷ lệ cảnh báo cuối phiên chiều với giữa buổi."


def _vi_floor(x: float, digits: int) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def methods_markdown(volume_check: str = NO_RECONCILE_DATA, late_alerts: str = NO_ALERT_RATE_DATA, out_of_sample: str = labels.OUT_OF_SAMPLE_NOTE) -> str:
    """The methods text with the evidence sentences filled in: two computed from the database (volume_sentence, late_alert_sentence) and the out-of-sample
    one from the exported tables (out_of_sample_sentence)."""
    text = _METHODS_TEMPLATE.replace("{VOLUME_CHECK}", volume_check).replace("{LATE_ALERTS}", late_alerts).replace("{OUT_OF_SAMPLE}", out_of_sample)
    for token, value in (("{SPREAD_FLOOR}", _vi_floor(config.SPREAD_SIGMA_FLOOR_TICKS, 0)), ("{OBI3_FLOOR}", _vi_floor(config.OBI3_SIGMA_FLOOR_ABS, 3)),
                         ("{VOLUME_FLOOR}", f"{config.VOLUME_SIGMA_FLOOR_ABS:,.0f}".replace(",", "."))):
        text = text.replace(token, value)
    return text


METHODS_MARKDOWN = methods_markdown()


def _dm(day: str) -> str:
    return f"{day[8:10]}/{day[5:7]}"


def _join_vi(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " và " + items[-1]


def _gap_explained(day: str, mismatches: pd.DataFrame | None, gaps: pd.DataFrame | None) -> int:
    """How many mismatched symbols of `day` have a measured total_vol gap equal to their difference: the gap table has the same day, symbol and
    difference (so it is about the same data) and a residual of 0."""
    if mismatches is None or gaps is None or mismatches.empty or gaps.empty:
        return 0
    closed = gaps[(gaps["day"] == day) & (gaps["residual"] == 0)]
    measured = {(s, int(d)) for s, d in zip(closed["symbol"], closed["diff"])}
    mine = mismatches[(mismatches["day"] == day) & mismatches["diff"].notna()]
    return sum((s, int(d)) in measured for s, d in zip(mine["symbol"], mine["diff"]))


def volume_sentence(table: pd.DataFrame, mismatches: pd.DataFrame | None = None, gaps: pd.DataFrame | None = None) -> str:
    """Reconciliation of the whole-day tick quantity with totalMatch of securitiesSummary, from validation.volume_reconcile_table. A day that does not
    match says how many of its differences equal the measured total_vol gap of the symbol (`mismatches`: validation.volume_mismatches; `gaps`:
    validation_report.load_volume_gaps); without such a measurement the difference stays unexplained."""
    if table is None or table.empty:
        return NO_RECONCILE_DATA
    full = table[(table["n_total"] > 0) & (table["n_match"] == table["n_total"])]
    rest = table[~table["day"].isin(full["day"])]
    n = int(table["n_total"].max())
    out = "Đối chiếu tổng cả ngày (gồm ATO/ATC) với totalMatch của securitiesSummary: "
    out += f"{n}/{n} mã khớp đúng ở các phiên {_join_vi([_dm(d) for d in full['day']])}." if len(full) else "không phiên nào khớp hết."
    measured = False
    for r in rest.itertuples():
        n_match, n_bad = int(r.n_match), int(r.n_total) - int(r.n_match)
        k = _gap_explained(r.day, mismatches, gaps)
        measured = measured or k > 0
        who = f"cả {k} mã" if k == n_bad and (k > 1 or n_match == 0) else f"{k} mã"
        found = f"{who} lệch bằng khoảng hụt total_vol đo được" + (f", {n_bad - k} mã chưa giải thích được" if k < n_bad else "")
        if r.note:
            out += f" Phiên {_dm(r.day)} không khớp do {r.note}." + (f" {found[0].upper()}{found[1:]}." if k else "")
        elif k:
            out += f" Phiên {_dm(r.day)}: {n_match}/{int(r.n_total)} mã khớp đúng; {found}."
        else:
            out += f" Phiên {_dm(r.day)} lệch ({n_match}/{int(r.n_total)} mã khớp, chưa giải thích được)."
    if measured:
        out += " Khoảng hụt total_vol là khối lượng sàn đã đếm mà dữ liệu thu không có tick nào."
    return out + f" Kết quả đối chiếu chỉ áp dụng cho {n} mã được chọn mỗi ngày."


def _pct(x: float) -> str:
    return f"{x:.1f}".replace(".", ",") + "%"


def late_alert_sentence(rates: pd.DataFrame, exclude_days=None) -> str:
    """14:00-14:29 against 10:00-11:29: the share of minute bars with an alert, per day (validation.alert_rate_by_halfhour). A day whose 14:00 bin has
    under half of the usual number of bars, and every day of config.KNOWN_DATA_LOSS (lost data), is left out."""
    skip = set(config.KNOWN_DATA_LOSS if exclude_days is None else exclude_days)
    mid_bins, late_bin = ("10:00", "10:30", "11:00"), "14:00"
    days = []
    for day, g in (rates.groupby("day") if rates is not None and not rates.empty else []):
        g = g.set_index("bin")
        if day in skip or late_bin not in g.index or not all(b in g.index for b in mid_bins):
            continue
        mid = g.loc[list(mid_bins)]
        if g.loc[late_bin, "n_bars"] < 0.5 * mid["n_bars"].mean():
            continue
        days.append((day, float(g.loc[late_bin, "rate"]), float(mid["rate"].min()), float(mid["rate"].max())))
    if not days:
        return NO_ALERT_RATE_DATA

    def desc(d):
        return f"{_dm(d[0])} ({_pct(d[1])} so với {_pct(d[2])[:-1]}–{_pct(d[3])})"

    higher = [d for d in days if d[1] > d[3]]
    other = [d for d in days if d[1] <= d[3]]
    out = []
    if higher:
        out.append(f"Tỷ lệ phút có cảnh báo ở 14:00–14:29 cao hơn giữa buổi (10:00–11:29) ở {_join_vi([desc(d) for d in higher])}.")
    if other and higher:
        detail = desc(other[0])[len(_dm(other[0][0])) + 1:] if len(other) == 1 else "; ".join(desc(d) for d in other)
        out.append(f"Ở {_join_vi([_dm(d[0]) for d in other])} thì không cao hơn {detail if len(other) == 1 else '(' + detail + ')'}.")
    elif other:
        out.append(f"Tỷ lệ phút có cảnh báo ở 14:00–14:29 không cao hơn giữa buổi (10:00–11:29) ở {_join_vi([desc(d) for d in other])}.")
    out.append(f"Chênh lệch nhỏ, mới có {len(days)} phiên, đề tài không xác định nguyên nhân.")
    return " ".join(out)


_OOS_METRICS = (("obi3", "OBI3"), ("spread_bps", "spread"), ("volume", "volume"))


def _share(x: float) -> str:
    return f"{100 * x:.2f}".replace(".", ",") + "%"


def out_of_sample_sentence(exceed: pd.DataFrame | None, alerts: pd.DataFrame | None, source: str = "") -> str:
    """The out-of-sample evaluation from the exported tables 13 (`exceed`) and 05 (`alerts`): the sessions labelled "ngoài mẫu" after the last calibration
    session, their share of bars at or over WATCH and ALERT per metric (all boards) next to the mean of the calibration sessions, and their share of bars
    with an alert next to the range over the calibration sessions. A session before the last calibration one (a partial day) is not an evaluation day.
    Without the tables or such a session: the short note."""
    if exceed is None or alerts is None or exceed.empty or alerts.empty:
        return labels.OUT_OF_SAMPLE_NOTE
    calibration = [d.strip() for d in str(exceed["Ngày hiệu chỉnh ngưỡng"].iloc[0]).split(",")]
    whole = exceed[exceed["Sàn"] == "tất cả"].set_index(["Ngày", "Chỉ số"])
    mean_day = "TB hiệu chỉnh"
    label = exceed.drop_duplicates("Ngày").set_index("Ngày")["Trong mẫu / ngoài mẫu"]
    days = sorted(d for d, s in label.items() if s == "ngoài mẫu" and d > max(calibration))
    if not days:
        return labels.OUT_OF_SAMPLE_NOTE
    per_day = alerts[alerts["Chỉ số"] == "tất cả"].set_index("Ngày")["Tỉ lệ thanh có ít nhất một cảnh báo"]
    in_sample = per_day[per_day.index.isin(calibration)]
    count = f"hiện chỉ có 1 phiên ({_dm(days[0])})" if len(days) == 1 else f"hiện có {len(days)} phiên ({_join_vi([_dm(d) for d in days])})"
    out = [f"Đánh giá ngoài mẫu {count}. Dưới đây là tỷ lệ thanh có |z| đạt ngưỡng WATCH / ALERT, trong ngoặc là trung bình các phiên hiệu chỉnh."]
    for day in days:
        parts = [f"{name} {_share(whole.loc[(day, m), 'Tỷ lệ |z| >= WATCH'])} / {_share(whole.loc[(day, m), 'Tỷ lệ |z| >= ALERT'])} "
                 f"({_share(whole.loc[(mean_day, m), 'Tỷ lệ |z| >= WATCH'])} / {_share(whole.loc[(mean_day, m), 'Tỷ lệ |z| >= ALERT'])})" for m, name in _OOS_METRICS]
        out.append(f"Phiên {_dm(day)}: {'; '.join(parts)}. Tỷ lệ thanh có ít nhất một cảnh báo: {_share(per_day[day])} "
                   f"(các phiên hiệu chỉnh: {_share(in_sample.min())}–{_share(in_sample.max())}).")
    out.append("Số phiên này chưa đủ để kết luận ngưỡng ổn định.")
    out.append(f"Nguồn: bảng 13 và 05 trong {source}/, xuất từ dữ liệu đầy đủ.")
    return " ".join(out)


def zscore_days_note(table: pd.DataFrame | None) -> str:
    """Which sessions the stored z-score comparison table is about, read from its "Ngày" column (session dates, and "calibration <date>" on the threshold
    rows). "" without a table."""
    if table is None or table.empty or "Ngày" not in table:
        return ""
    values = [str(x) for x in table["Ngày"].dropna()]
    days = sorted({x for x in values if len(x) == 10 and x[:4].isdigit()})
    calibration = sorted({x.split()[-1] for x in values if x.startswith("calibration ")})
    if not days:
        return ""
    out = f"Bảng này tính trên các phiên {_join_vi([_dm(d) for d in days])}"
    if calibration:
        out += f" (ngưỡng của bảng hiệu chỉnh trên {_join_vi([_dm(d) for d in calibration])}"
        out += ", khác ngưỡng chính thức hiện nay)" if set(calibration) != set(config.CALIBRATION_DATES) else ")"
    return out + "; đây là số liệu lưu từ lần so sánh đó, chưa tính lại cho phiên khác."


# ------------------------------------------------------------------------------------------------ quick filters
BOARD_FILTERS = ("Tất cả",) + config.BOARDS
PRESET_LABELS = {
    "all": "Tất cả",
    "tight": "Spread chặt (< 15 bps)",
    "deep": "Độ sâu 3 mức lớn (25% trên)",
    "volup": "Có volume tăng bất thường",
    "bars": "Nhiều thanh phút (>= 100)",
}

# Streamlit's own icons (:material/name:, Material Symbols served by Streamlit itself, no network) in front of the labels of the menu, the pills and the buttons.
# Only the label shown changes (through format_func); the value the page reads stays the plain text.
NAV_ICONS = {
    "Xếp hạng thanh khoản": "leaderboard", "Chi tiết mã": "query_stats", "Cảnh báo": "notifications",
    "Kiểm chứng dữ liệu": "fact_check", "Phương pháp & giới hạn": "menu_book",
}
BOARD_ICONS = {"Tất cả": "apps", "HOSE": "apartment", "HNX": "domain", "UPCOM": "storefront"}
PRESET_ICONS = {"all": "select_all", "tight": "compress", "deep": "layers", "volup": "trending_up", "bars": "bar_chart"}


def _with_icon(icon: str | None, text: str) -> str:
    return f":material/{icon}: {text}" if icon else text


def nav_label(page: str) -> str:
    return _with_icon(NAV_ICONS.get(page), page)


def board_pill_label(board: str) -> str:
    return _with_icon(BOARD_ICONS.get(board), board)


def preset_pill_label(key: str) -> str:
    return _with_icon(PRESET_ICONS.get(key), PRESET_LABELS.get(key, key))
TIGHT_SPREAD_BPS = 15.0
DEEP_QUANTILE = 0.75
MIN_BARS = 100


def board_arg(label: str | None) -> str | None:
    """Board filter label -> query argument (None = all boards)."""
    return None if label in (None, "Tất cả") else label


def apply_preset(ranking: pd.DataFrame, preset: str, volume_alert_symbols: "set[str]") -> pd.DataFrame:
    """Quick filter of the ranking table. An unknown preset or an empty table is returned unchanged."""
    if ranking.empty or preset == "all" or preset not in PRESET_LABELS:
        return ranking
    if preset == "tight":
        return ranking[ranking["spread_bps_median"] < TIGHT_SPREAD_BPS]
    if preset == "deep":     # value in VND when the table has it (shares of different prices do not compare), else shares
        depth = (ranking["depth_vnd3_median"].fillna(0) if "depth_vnd3_median" in ranking
                 else ranking["depth_bid3_median"].fillna(0) + ranking["depth_ask3_median"].fillna(0))
        return ranking[depth >= depth.quantile(DEEP_QUANTILE)]
    if preset == "volup":
        return ranking[ranking["symbol"].isin(volume_alert_symbols)]
    return ranking[ranking["n_bars"] >= MIN_BARS]


def scale_max(values: pd.Series, q: float = 0.95) -> float:
    """Upper end of a progress-bar column: the q-quantile, so one extreme value does not flatten every other bar."""
    v = values.dropna()
    if v.empty or float(v.max()) <= 0:
        return 1.0
    top = float(v.quantile(q))
    return top if top > 0 else float(v.max())


_SYMBOL_PARAM = re.compile(r"^[A-Z0-9]{2,10}$")


def parse_symbol_param(value: object, known: Sequence[str]) -> str | None:
    """`?ma=FPT` from the address bar: an upper-cased symbol that exists in the data, else None (nothing is guessed)."""
    if not isinstance(value, str):
        return None
    sym = value.strip().upper()
    return sym if _SYMBOL_PARAM.match(sym) and sym in set(known) else None


# ------------------------------------------------------------------------------------------------ KPI cards and flash
@dataclass(frozen=True)
class KpiCard:
    key: str
    label: str
    value: float | None      # numeric value used to decide the flash (None: not a number)
    text: str                # what is shown
    sub: str = ""


def _vi_int(n: float) -> str:
    return f"{int(round(n)):,}".replace(",", ".")


def _vi_1(x: float) -> str:
    return f"{x:,.1f}".replace(",", "#").replace(".", ",").replace("#", ".")


def flash_class(previous: float | None, current: float | None) -> str:
    """CSS class when a value changed since the previous step; nothing on the first render or for non-numbers."""
    for x in (previous, current):
        if x is None or (isinstance(x, float) and math.isnan(x)):
            return ""
    if current > previous:
        return "ll-flash-up"
    if current < previous:
        return "ll-flash-down"
    return ""


def kpi_cards_html(cards: Sequence[KpiCard], previous: Mapping[str, float | None], tick: int = 0) -> str:
    """KPI cards as HTML for st.markdown(unsafe_allow_html=True). Every text is escaped. A card gets a flash class only when its
    value differs from `previous[key]`; `tick` alternates a second class so the animation restarts on consecutive changes."""
    parts = ['<div class="ll-grid">']
    for c in cards:
        flash = flash_class(previous.get(c.key), c.value)
        cls = "ll-kpi" + (f" {flash}" + (" ll-alt" if tick % 2 else "") if flash else "")
        parts.append(
            f'<div class="{cls}"><div class="ll-label">{html.escape(c.label)}</div>'
            f'<div class="ll-value">{html.escape(c.text)}</div><div class="ll-sub">{html.escape(c.sub)}</div></div>'
        )
    parts.append("</div>")
    return "".join(parts)


def ranking_kpis(summary: dict, n_alerts: int, threshold_label: str = labels.THRESHOLD_PROVISIONAL) -> list[KpiCard]:
    """Aggregate KPI cards of the ranking page (>= 3 indicators)."""
    spread, volume = summary["median_spread_bps"], summary["total_volume"]
    return [
        KpiCard("symbols", "Số mã có dữ liệu", float(summary["n_symbols"]), _vi_int(summary["n_symbols"]), "mã có thanh phút"),
        KpiCard("spread", "Spread trung vị", spread, "n/a" if spread is None else _vi_1(spread), "bps, trung vị các mã"),
        KpiCard("volume", "Khối lượng khớp liên tục", None if volume is None else float(volume),
                "n/a" if volume is None else _vi_int(volume), "cổ phiếu"),
        KpiCard("alerts", "Cảnh báo thống kê", float(n_alerts), _vi_int(n_alerts), threshold_label),
        KpiCard("tightest", "Spread chặt nhất", None, summary["tightest_symbol"] or "n/a", "mã xếp hạng 1"),
    ]


# ------------------------------------------------------------------------------------------------ session replay
def replay_kpis(timeline: pd.DataFrame, index: int) -> dict | None:
    """Figures of the replay at minute row `index` (clamped): cumulative volume and alerts up to it, bars and median spread of
    that minute. None when the timeline is empty."""
    if timeline.empty:
        return None
    i = max(0, min(index, len(timeline) - 1))
    upto = timeline.iloc[: i + 1]
    row = timeline.iloc[i]
    spread = row["spread_median"]
    return {
        "minute": row["minute"], "symbols": int(row["n_bars"]), "volume": int(upto["volume"].sum()),
        "alerts": int(upto["n_alerts"].sum()), "spread": None if pd.isna(spread) else float(spread),
    }


def replay_cards(timeline: pd.DataFrame, index: int, threshold_label: str = labels.THRESHOLD_PROVISIONAL) -> list[KpiCard]:
    k = replay_kpis(timeline, index)
    if k is None:
        return []
    return [
        KpiCard("clock", "Giờ phát lại", float(index), k["minute"].strftime("%H:%M"), "giờ Việt Nam"),
        KpiCard("symbols", "Mã có thanh phút", float(k["symbols"]), _vi_int(k["symbols"]), "trong phút này"),
        KpiCard("spread", "Spread trung vị", k["spread"], "n/a" if k["spread"] is None else _vi_1(k["spread"]), "bps, phút này"),
        KpiCard("volume", "Khối lượng tích lũy", float(k["volume"]), _vi_int(k["volume"]), "cổ phiếu, từ đầu phiên"),
        KpiCard("alerts", "Cảnh báo tích lũy", float(k["alerts"]), _vi_int(k["alerts"]), threshold_label),
    ]


REPLAY_TABLE_COLUMNS = ["symbol", "board", "spread_bps", "obi3", "volume_minute", "volume_cum", "alerts_cum", "alerts_recent", "last_bar"]


def replay_table(bars: pd.DataFrame, alerts: pd.DataFrame, upto: pd.Timestamp, top: int = 40, recent_minutes: int = 5) -> pd.DataFrame:
    """The symbols as they stand at the replayed minute `upto`: one row per symbol that has a bar at or before it.

    spread_bps / obi3 / last_bar come from the symbol's latest bar so far; volume_minute is the volume of exactly that minute (0 when the symbol
    has no bar then); volume_cum the volume since the open; alerts_cum the alerts so far; alerts_recent those in the last `recent_minutes`
    minutes. Biggest cumulative volume first, `top` rows. Pure function of the day's bars and alerts: nothing is read from the database."""
    empty = pd.DataFrame({c: pd.Series(dtype="object") for c in REPLAY_TABLE_COLUMNS})
    if bars is None or bars.empty:
        return empty
    b = bars[bars["minute"] <= upto]
    if b.empty:
        return empty
    last = b.sort_values("minute").groupby("symbol", sort=True).tail(1).set_index("symbol")
    out = pd.DataFrame(index=last.index)
    out["board"] = last["board"]
    out["spread_bps"] = last["spread_bps"].astype(float)
    out["obi3"] = last["obi3"].astype(float)
    out["last_bar"] = last["minute"].dt.strftime("%H:%M")
    out["volume_cum"] = b.groupby("symbol")["volume"].sum().reindex(out.index).fillna(0).astype(int)
    out["volume_minute"] = b[b["minute"] == upto].groupby("symbol")["volume"].sum().reindex(out.index).fillna(0).astype(int)
    if alerts is not None and not alerts.empty:
        a = alerts[alerts["minute"] <= upto]
        out["alerts_cum"] = a.groupby("symbol").size().reindex(out.index).fillna(0).astype(int)
        recent = a[a["minute"] > upto - pd.Timedelta(minutes=recent_minutes)]
        out["alerts_recent"] = recent.groupby("symbol").size().reindex(out.index).fillna(0).astype(int)
    else:
        out["alerts_cum"] = 0
        out["alerts_recent"] = 0
    out = out.reset_index().sort_values(["volume_cum", "symbol"], ascending=[False, True]).head(top).reset_index(drop=True)
    return out[REPLAY_TABLE_COLUMNS]


def replay_next(index: int, step: int, n: int) -> int:
    """Next replay position, clamped to the last row (0 for an empty timeline)."""
    return 0 if n <= 0 else min(index + step, n - 1)


REPLAY_JUMP_MINUTES = 5      # the back / forward buttons of the replay


def replay_seek(index: int, delta: int, n: int) -> int:
    """Position after jumping `delta` minutes (negative = back), kept inside the session (0 for an empty timeline)."""
    return 0 if n <= 0 else max(0, min(index + delta, n - 1))


def replay_tick(index: int, step: int, n: int, paused: bool, started: bool) -> int:
    """Position after one timer tick: it moves by `step` only while playing (not paused, not the first draw, not finished)."""
    if paused or not started or replay_finished(index, n):
        return index
    return replay_next(index, step, n)


def replay_finished(index: int, n: int) -> bool:
    return n > 0 and index >= n - 1


def alert_kpis(summary: dict, threshold_label: str = labels.THRESHOLD_PROVISIONAL) -> list[KpiCard]:
    """KPI cards of the alerts page (they flash when a filter changes the count)."""
    return [
        KpiCard("alerts", "Số cảnh báo", float(summary["n_alerts"]), _vi_int(summary["n_alerts"]), threshold_label),
        KpiCard("episodes", "Số đợt (gộp <= 5 phút)", float(summary["n_episodes"]), _vi_int(summary["n_episodes"]), "cùng mã, cùng chỉ số"),
        KpiCard("severe", "Cảnh báo mức ALERT", float(summary["n_alert_severity"]), _vi_int(summary["n_alert_severity"]), "|z| đạt p99"),
        KpiCard("symbols", "Số mã có cảnh báo", float(summary["n_symbols"]), _vi_int(summary["n_symbols"]), "mã"),
    ]


SLIPPAGE_NOTE = ("Slippage mua = chi phí ước lượng khi mua 100 triệu hoặc 1 tỷ đồng qua 3 mức giá tốt nhất của sổ lệnh, so với giá giữa (bps); mỗi phút tính từ snapshot "
                 "dùng cho phút đó, rồi lấy trung vị theo mã trên các phút có số (đủ độ sâu 3 mức). \"% phút đủ độ sâu 1 tỷ\" là tỷ lệ phút có số. Mã có dưới "
                 "{pct:.0f}% số phút đủ độ sâu xếp cuối và ghi \"không đủ độ sâu\": trung vị của vài phút may mắn đủ sâu sẽ làm sổ mỏng trông tốt.")


def slippage_note() -> str:
    return SLIPPAGE_NOTE.format(pct=config.SLIPPAGE_MIN_DEPTH_SHARE_PCT)


SLIPPAGE_LABEL = "Ước lượng từ sổ 3 mức tại thời điểm snapshot, không phải giá khớp thực tế, không phải dự báo."


_MD_SPECIAL = re.compile(r"([\\`*_\[\]#~$<>|])")
_MD_LINE_START = re.compile(r"(?m)^(\s*)([-+])(?=\s)")


def md_escape(text) -> str:
    """Text safe to pass to st.markdown, st.caption, st.info, st.warning, st.error or st.write: Markdown characters are escaped with a backslash, so a leading '#' is
    not a heading, '_' and '*' do not italicise and '[a](b)' is not a link; a '-' or '+' that starts a line is not a list item. None gives ''. Use it for every
    string that comes from the database, a file or an exception (the fixed texts of the page are written as Markdown on purpose)."""
    if text is None:
        return ""
    escaped = _MD_SPECIAL.sub(lambda m: "\\" + m.group(1), str(text))
    return _MD_LINE_START.sub(lambda m: m.group(1) + "\\" + m.group(2), escaped)


DEPTH_BILLION_FORMAT = "%.2f"

TABLE_ROW_PX, SCROLLBAR_PX, TABLE_MAX_PX = 37, 16, 425      # row of st.dataframe (measured); 14 px of scrollbar + 2 px of border; the height Streamlit stops at (the card around the grid grows with it: style.css)


SPACER_COLUMN, SPACER_WIDTH_PX = " ", 28
TEXT_CHAR_PX, TEXT_COLUMN_MAX_PX = 8.5, 420


def with_right_spacer(df: pd.DataFrame, column_order=None, column_config=None):
    """(frame, column_order, column_config) with an empty narrow column at the right end. The scrollbar of a table covers the last 14 px or more of the grid (and the
    grid is sized as if it were not there), so the last real column lost the edge of its values; the blank column is what sits under the bar. The caller's frame is not changed."""
    out = df.copy()
    cfg = dict(column_config or {})
    for col in df.columns:                                              # a text column is as wide as its longest value (the grid cuts text at the cell edge)
        if col in cfg or pd.api.types.is_numeric_dtype(df[col]) or pd.api.types.is_bool_dtype(df[col]):
            continue
        chars = max([len(str(col))] + [len(x) for x in df[col].astype(str)])
        cfg[col] = {"width": min(max(int(chars * TEXT_CHAR_PX) + 28, 80), TEXT_COLUMN_MAX_PX)}
    out[SPACER_COLUMN] = ""
    order = None if column_order is None else [*column_order, SPACER_COLUMN]
    cfg[SPACER_COLUMN] = {"label": SPACER_COLUMN, "width": SPACER_WIDTH_PX}
    return out, order, cfg


def table_height(n_rows: int) -> int:
    """Height in pixels of an st.dataframe with `n_rows` rows: header + rows + room for a horizontal scrollbar that stays on screen (Streamlit sizes the grid to the rows
    exactly, so a classic scrollbar would otherwise take a strip of the last row and add a vertical bar), at most TABLE_MAX_PX."""
    return min(TABLE_ROW_PX * (int(n_rows) + 1) + SCROLLBAR_PX, TABLE_MAX_PX)


def with_depth_billion(table: pd.DataFrame) -> pd.DataFrame:
    """Copy of the ranking table with `depth_vnd3_ty`: the median 3-level depth (bid + ask) in billions of VND (column depth_vnd3_median is in VND). Shown with two decimals."""
    out = table.copy()
    out["depth_vnd3_ty"] = out["depth_vnd3_median"] / 1e9
    return out


def dash_if_missing(x: float | None, digits: int = 1) -> str:
    """A number with `digits` decimals, or '—' when it is missing (None or NaN)."""
    if x is None or (isinstance(x, float) and math.isnan(x)) or pd.isna(x):
        return "—"
    return f"{x:.{digits}f}"


def money_label(q: int) -> str:
    """100_000_000 -> '100 triệu', 1_000_000_000 -> '1 tỷ'."""
    if q % 1_000_000_000 == 0:
        return f"{q // 1_000_000_000} tỷ"
    if q % 1_000_000 == 0:
        return f"{q // 1_000_000} triệu"
    return f"{q:,}".replace(",", ".")


SORT_OPTIONS = ("Slippage mua 1 tỷ (trung vị, mặc định)", "Slippage mua 100tr (trung vị)", "Spread (bps)", "Spread (số bước giá)", "GTGD")
# label -> (column, ascending, name of the measure on the chart axis, column with the share of minutes with enough depth or None)
SORT_SPEC = {
    SORT_OPTIONS[0]: ("slip_buy_1b_median", True, "Slippage mua 1 tỷ (trung vị, bps)", "depth_ok_1b_pct"),
    SORT_OPTIONS[1]: ("slip_buy_100m_median", True, "Slippage mua 100tr (trung vị, bps)", "depth_ok_100m_pct"),
    SORT_OPTIONS[2]: ("spread_bps_median", True, "Spread trung vị (bps)", None),
    SORT_OPTIONS[3]: ("spread_ticks_median", True, "Spread trung vị (số bước giá)", None),
    SORT_OPTIONS[4]: ("trade_value", False, "GTGD (đồng)", None),
}


def plain_label(label: str) -> str:
    """The sort label without the "(mặc định)" mark, for titles."""
    return label.replace(", mặc định", "").replace(" (mặc định)", "")


def thin_mask(table: pd.DataFrame, pct_column: str) -> pd.Series:
    """True for the symbols whose share of minutes with enough depth is under config.SLIPPAGE_MIN_DEPTH_SHARE_PCT (or unknown)."""
    if pct_column not in table:
        return pd.Series(True, index=table.index)
    return table[pct_column].isna() | (table[pct_column] < config.SLIPPAGE_MIN_DEPTH_SHARE_PCT)


DEFAULT_MIN_TRADE_VALUE_TY = 1.0     # minimum traded value (billion VND) of the whole day; the sample database of the tests turns it off (tests/conftest.py)
ROW_OPTIONS = ("20", "50", "100", "Tất cả")
ALL_ROWS_CAP = 200          # "Tất cả" shows at most this many rows of the HTML table (see docs/ui_font_and_html.md for the measurement)


def sort_table(table: pd.DataFrame, label: str) -> pd.DataFrame:
    """Display order of the main table by the chosen measure (SORT_SPEC): median buy slippage of 1 billion or 100 million (smallest first), spread in bps or in
    price steps (smallest first), traded value (biggest first). For a slippage sort, the symbols whose share of minutes with enough depth is under
    config.SLIPPAGE_MIN_DEPTH_SHARE_PCT go after all the others. Missing numbers go last; equal values keep the earlier order (stable). An unknown label gives the default."""
    column, ascending, _, pct = SORT_SPEC.get(label, SORT_SPEC[SORT_OPTIONS[0]])
    t = table.copy()
    t["_thin"] = thin_mask(t, pct).astype(int) if pct else 0
    return t.sort_values(["_thin", column], ascending=[True, ascending], na_position="last", kind="stable").drop(columns="_thin").reset_index(drop=True)


def with_display_rank(table: pd.DataFrame) -> pd.DataFrame:
    """Copy whose `rank` column is the position in the displayed order, 1..n (the table is shown in the order of the chosen sort)."""
    out = table.copy()
    out["rank"] = range(1, len(out) + 1)
    return out


def filter_min_trade_value(table: pd.DataFrame, min_ty: float) -> pd.DataFrame:
    """Keep symbols whose traded value of the day is at least `min_ty` billion VND (equal stays; no traded value = out). 0 or less: no filter."""
    if table is None or table.empty or min_ty is None or min_ty <= 0:
        return table
    return table[table["trade_value"] >= min_ty * 1e9].reset_index(drop=True)


def row_limit(label: str, total: int, cap: int = ALL_ROWS_CAP) -> tuple[int, bool]:
    """(rows to show, whether "Tất cả" was cut at `cap`)."""
    if label == ROW_OPTIONS[-1]:
        return min(total, cap), total > cap
    return min(int(label), total), False


def rows_caption(shown: int, total: int, capped: bool) -> str:
    text = f"Hiển thị {_vi_int(shown)} / tổng {_vi_int(total)} mã sau lọc"
    return text + f" (giới hạn {_vi_int(shown)} dòng để trang không chậm; thu hẹp bằng bộ lọc để xem các mã còn lại)" if capped else text


def filter_board(table: pd.DataFrame, board: str | None, rerank: bool = False) -> pd.DataFrame:
    """Rows of one board from a result computed for all boards (what the board-specific query returns). With `rerank`, the `rank` column is
    renumbered 1..n inside the board: the ranking order (spread, depth, symbol) is kept, so this equals queries.liquidity_ranking(board=...)."""
    if board is None or table is None or table.empty:
        return table
    out = table[table["board"] == board].reset_index(drop=True)
    if rerank and "rank" in out:
        out["rank"] = range(1, len(out) + 1)
    return out


def dash_columns(table: pd.DataFrame, digits: dict[str, int]) -> pd.DataFrame:
    """Copy of `table` where the listed numeric columns become text with the given decimals and a missing number becomes "—" (the canvas tables
    show a missing number as None). These columns lose numeric sorting; use it only for display."""
    out = table.copy()
    for col, d in digits.items():
        out[col] = [("—" if pd.isna(x) else f"{float(x):.{d}f}") for x in out[col]]
    return out


# ---- plain-word names for the alert tables (the data keeps the code names)
METRIC_LABELS = {"obi3": "Mất cân bằng sổ lệnh (OBI3)", "spread_bps": "Chênh lệch giá mua-bán (spread)", "volume": "Khối lượng khớp"}
METRIC_LABELS_SHORT = {"obi3": "Mất cân bằng sổ", "spread_bps": "Spread", "volume": "Khối lượng"}
Z_HELP = "Số độ lệch chuẩn so với trung bình 30 thanh gần nhất của chính mã; + là cao hơn bình thường, - là thấp hơn."
SEVERITY_LABELS = {"WATCH": "Theo dõi", "ALERT": "Cảnh báo mạnh"}


def alerts_table(alerts: pd.DataFrame) -> pd.DataFrame:
    """One row per alert, in plain words: minute, symbol, board, metric name, value, z (how many standard deviations from the symbol's own
    recent average) and level. The long message column is left out (it repeats the other columns and forced a horizontal scroll)."""
    cols = ["Phút", "Mã", "Sàn", "Chỉ số", "Giá trị", "Độ lệch z", "Mức"]
    if alerts is None or alerts.empty:
        return pd.DataFrame({c: pd.Series(dtype="object") for c in cols})
    return pd.DataFrame({
        "Phút": alerts["minute"].dt.strftime("%H:%M"), "Mã": alerts["symbol"], "Sàn": alerts["board"],
        "Chỉ số": alerts["metric"].map(lambda m: METRIC_LABELS.get(m, m)), "Giá trị": alerts["value"], "Độ lệch z": alerts["z"],
        "Mức": alerts["severity"].map(lambda x: SEVERITY_LABELS.get(x, x))}).reset_index(drop=True)


def episodes_table(episodes: pd.DataFrame) -> pd.DataFrame:
    """One row per alert episode, in plain words."""
    cols = ["Mã", "Sàn", "Chỉ số", "Bắt đầu", "Kết thúc", "Số cảnh báo", "Kéo dài (phút)", "Độ lệch z lớn nhất", "Mức cao nhất"]
    if episodes is None or episodes.empty:
        return pd.DataFrame({c: pd.Series(dtype="object") for c in cols})
    return pd.DataFrame({
        "Mã": episodes["symbol"], "Sàn": episodes["board"], "Chỉ số": episodes["metric"].map(lambda m: METRIC_LABELS.get(m, m)),
        "Bắt đầu": episodes["start"].dt.strftime("%H:%M"), "Kết thúc": episodes["end"].dt.strftime("%H:%M"),
        "Số cảnh báo": episodes["n_alerts"], "Kéo dài (phút)": episodes["duration_minutes"], "Độ lệch z lớn nhất": episodes["peak_z"],
        "Mức cao nhất": episodes["peak_severity"].map(lambda x: SEVERITY_LABELS.get(x, x))}).reset_index(drop=True)


# ---- dark terminal: header bar, sparkline cards, alert feed, extra filters
def alert_feed_episodes(episodes: pd.DataFrame, upto: "pd.Timestamp | None" = None, limit: int = 8) -> pd.DataFrame:
    """The newest alert episodes (latest end first), at most `limit`; with `upto` only those that have started by that minute (session replay)."""
    if episodes is None or episodes.empty:
        return episodes
    e = episodes if upto is None else episodes[episodes["start"] <= upto]
    return e.sort_values(["end", "start"], ascending=False).head(limit).reset_index(drop=True)


OBI_FILTERS = ("Tất cả", "Sổ nghiêng về bên mua (OBI3 > +0,3)", "Sổ nghiêng về bên bán (OBI3 < -0,3)")      # descriptive: more depth on one side, no forecast
SLIPPAGE_FILTERS = ("Tất cả", "< 10 bps", "< 25 bps")
WINDOWS = {"Cả phiên": None, "Phiên sáng": ("09:00", "11:29"), "Phiên chiều": ("13:00", "14:59"), "Cuối phiên 14:00-14:29": ("14:00", "14:29")}
OBI_THRESHOLD = 0.3
_SLIPPAGE_LIMITS = {"< 10 bps": 10.0, "< 25 bps": 25.0}


def apply_obi_filter(table: pd.DataFrame, label: str, col: str = "obi3_median") -> pd.DataFrame:
    """Symbols whose median OBI3 shows more depth on the bid side (> +0.3) or on the ask side (< -0.3); a symbol without OBI3 never passes a directional filter."""
    if label == OBI_FILTERS[1]:
        return table[table[col] > OBI_THRESHOLD]
    if label == OBI_FILTERS[2]:
        return table[table[col] < -OBI_THRESHOLD]
    return table


def apply_slippage_filter(table: pd.DataFrame, label: str, col: str = "slip_buy_100m_median") -> pd.DataFrame:
    """Symbols whose buy slippage is below the limit; a symbol without a number (not deep enough) never passes."""
    limit = _SLIPPAGE_LIMITS.get(label)
    return table if limit is None else table[table[col] < limit]


def window_bounds(label: str) -> "tuple[str, str] | None":
    """("HH:MM", "HH:MM") of a time-window filter label, None for the whole session."""
    return WINDOWS.get(label)


GAP_NOT_FILLED = "Dữ liệu trong khoảng này không có, không được điền bù."


def gap_notice(gaps: pd.DataFrame, day: date) -> str | None:
    """Text of the data-gap note for a day (from queries.data_gaps), or None when there is no loss to report.

    A connection loss, a watchdog reconnect or minutes without any snapshot are reported; a lone SILENCE_WARNING (the connection was kept)
    is not a loss. Times are Asia/Ho_Chi_Minh."""
    if gaps is None or gaps.empty:
        return None
    parts: list[str] = []
    for r in gaps[gaps["kind"] == "no_snapshot"].itertuples():
        parts.append(f"không có snapshot nào của cả thị trường từ {r.start} đến {r.end} ({r.count} phút)")
    for r in gaps[gaps["kind"] == "connection"].itertuples():
        end = r.end[:5] if r.end else "hết phiên"
        length = f" ({r.seconds // 60} phút {r.seconds % 60} giây)" if pd.notna(r.seconds) else ""
        tries = f", {r.count} lần nối lại thất bại" if r.count else ""
        parts.append(f"collector mất kết nối từ {r.start[:5]} đến {end}{length}{tries}")
    for r in gaps[gaps["kind"] == "silence_reconnect"].itertuples():
        parts.append(f"collector nối lại vì im lặng lúc {r.start[:5]}")
    if not parts:
        return None
    return (f"**Ngày {day:%d/%m/%Y} có khoảng mất dữ liệu:** " + "; ".join(parts) + ". "
            + GAP_NOT_FILLED + " Biểu đồ để trống và các chỉ số theo phút không có thanh ở đó.")


def fill_gaps(series: pd.DataFrame) -> pd.DataFrame:
    """Add an empty row for every missing minute between the first and the last bar, so a line chart breaks there instead of
    drawing a straight line across minutes (or the lunch break) that have no bar. Values of added rows are NaN, not 0."""
    if series.empty or "minute" not in series:
        return series
    full = series.set_index("minute").sort_index().asfreq("1min")
    return full.reset_index()
