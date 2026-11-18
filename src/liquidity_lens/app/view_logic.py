"""Pure logic and fixed texts for the dashboard (no Streamlit import, so it is unit-tested without a UI).

The dashboard only reads SQLite through app/queries.py: it never authenticates and never touches the network.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time

import pandas as pd

from liquidity_lens import config

STALE_SECONDS = 120   # [Giả định] no frame for 2 minutes = the feed is stale
TRADING_HOURS = (time(9, 0), time(15, 0))   # [Giả định] Mon-Fri, local time; holidays are not considered
DISCONNECT_EVENTS = frozenset({"DISCONNECT", "CONNECT_FAILED", "RECONNECT_WAIT"})
STATUS_CAPTION = ("Trạng thái suy ra từ dữ liệu trong cơ sở dữ liệu (thời điểm khung cuối và sự kiện collector cuối), "
                  "không kiểm tra collector trực tiếp.")


@dataclass(frozen=True)
class ConnectionStatus:
    level: str      # ok | warn | error | idle | none
    label: str
    detail: str
    caption: str = STATUS_CAPTION


def _in_trading_hours(now: datetime) -> bool:
    local = now.astimezone(config.TZ)
    return local.weekday() < 5 and TRADING_HOURS[0] <= local.time() < TRADING_HOURS[1]


def connection_status(status: pd.DataFrame, now: datetime) -> ConnectionStatus:
    """Connection status from queries.data_status (one row) and the current time."""
    row = status.iloc[0]
    if int(row["frames_total"]) == 0 or pd.isna(row["last_received_at"]):
        return ConnectionStatus("none", "Chưa có dữ liệu trong cơ sở dữ liệu", "raw_message trống.")
    age = float(row["age_seconds"])
    event = row["last_event"] if isinstance(row["last_event"], str) else None
    if age <= STALE_SECONDS:
        return ConnectionStatus(
            "ok", "Đang nhận dữ liệu",
            f"Khung cuối cách đây {age:.0f} giây; {int(row['frames_recent'])} khung trong {int(row['window_minutes'])} phút gần nhất.")
    since = f"Khung cuối cách đây {age / 60:.0f} phút."
    if event in DISCONNECT_EVENTS:
        return ConnectionStatus("error", "Mất kết nối (theo sự kiện collector cuối cùng)",
                                f"{since} Sự kiện cuối: {event}.")
    if _in_trading_hours(now):
        return ConnectionStatus("warn", "Dữ liệu dừng cập nhật trong giờ giao dịch",
                                f"{since} Sự kiện cuối: {event or 'không có'}.")
    return ConnectionStatus("idle", "Không có dữ liệu mới (ngoài giờ giao dịch hoặc collector đã dừng)",
                            f"{since} Sự kiện cuối: {event or 'không có'}.")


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
        return ThresholdBanner(True, f"**ngưỡng tạm thời, hiệu chỉnh trong mẫu.** {base} Chốt lại khi có từ "
                                     f"{config.THRESHOLD_FINAL_MIN_SESSIONS} phiên; tỷ lệ cảnh báo trong mẫu bằng mục tiêu "
                                     "theo cấu trúc, chưa phải kết quả kiểm định.")
    return ThresholdBanner(False, base)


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
    "Giám sát thanh khoản và mất cân bằng sổ lệnh của cổ phiếu trên HOSE, HNX và UPCOM theo từng phút, dựa trên dữ liệu "
    "sổ lệnh 3 mức và khớp lệnh thu từ SSI FastConnect Data (WebSocket)."
)
PRODUCT_AUDIENCE = (
    "Sinh viên, nhà nghiên cứu và nhà phân tích tài chính cần so sánh thanh khoản giữa các mã và sàn, và tìm các phút "
    "có hoạt động bất thường để xem xét thêm. Không dành cho ra quyết định giao dịch tự động."
)

METHODS_MARKDOWN = """
**Nguồn và phạm vi.** Dữ liệu do collector thu từ SSI FastConnect Data qua WebSocket và lưu vào SQLite; dashboard chỉ đọc
tệp này, không đăng nhập và không gọi mạng. Sổ lệnh chỉ có **3 mức giá tốt nhất** mỗi phía, nên mọi chỉ số phản ánh phần sổ
nhìn thấy, không phải toàn bộ sổ lệnh. Giá là VND (số nguyên), thời gian theo Asia/Ho_Chi_Minh.

**Chỉ số theo phút.** Mỗi mã và phút lấy snapshot sổ lệnh dùng được cuối cùng trong phiên khớp liên tục (cờ phiên hiệu lực
của chính sàn đó). Không lấy trung bình, không điền tiếp: phút mà sổ không đổi có thể không có thanh.
- `spread_bps = (ask1 − bid1) / mid × 10.000`, `mid = (ask1 + bid1) / 2`.
- `OBI3 = (ΣV_bid − ΣV_ask) / (ΣV_bid + ΣV_ask)` trên 3 mức tốt nhất; độ sâu 3 mức = tổng khối lượng 3 mức.
- `volume` = tổng khối lượng khớp trong phút từ các lần khớp (mỗi bản tin trade là một lần khớp, không phải một lệnh đặt:
  [Kiểm tra]); khớp mở cửa HOSE (ATO) bị loại, khớp định kỳ ATO/ATC chưa nằm trong chỉ số nào.

**Z-score và cảnh báo.** `z = (x − μ) / σ` với μ, σ của tối đa 30 thanh (phút có thanh) trước đó (tối thiểu 15 quan sát) của cùng mã, cùng
ngày, cùng buổi sáng hoặc chiều (bề rộng thực tế của 30 thanh: trung vị 31 phút, p90 67 phút, p99 119 phút). Riêng
spread_bps, σ được đặt sàn ở 10% của |μ| để cửa sổ phẳng không cho z cực lớn; với OBI3 và volume σ = 0 thì không tính. Cảnh báo WATCH khi |z| đạt p95 và ALERT khi đạt p99 của phân phối |z|
của từng chỉ số. Cảnh báo liên tiếp của cùng mã và chỉ số cách nhau tối đa 5 phút được gộp thành một đợt khi hiển thị.

**Giới hạn đã biết.**
- Ngưỡng hiện là tạm thời, hiệu chỉnh và đánh giá trên cùng dữ liệu (xem nhãn ở trang Cảnh báo); chưa có kiểm định ngoài mẫu.
- Mới có ít phiên dữ liệu; chưa đối chiếu khối lượng với `securitiesSummary`.
- Cờ phiên UPCOM đến trễ khoảng 1 giây ở một số mốc đổi phiên nên một ít snapshot đầu phiên bị loại.
- Tỷ lệ cảnh báo cuối phiên chiều (14:00-14:29) cao hơn giữa buổi, chưa rõ nguyên nhân: [Kiểm tra].
- Mã không có trong bảng `symbol_board` không có cờ phiên và không có thanh phút.
"""
