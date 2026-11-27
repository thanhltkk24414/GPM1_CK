"""Short text labels shared by the dashboard pages."""
from __future__ import annotations

from liquidity_lens import config

THRESHOLD_PROVISIONAL = "ngưỡng tạm thời"
OUT_OF_SAMPLE_NOTE = "Ngưỡng chính thức (dữ liệu đầy đủ): đánh giá ngoài mẫu mới có 1 phiên (26/11), chưa đủ để kết luận ngưỡng ổn định."


def threshold_label(n_sessions: int | None) -> str:
    """Label of the alert thresholds from the number of calibration sessions that have z-scores: from config.THRESHOLD_FINAL_MIN_SESSIONS on it names the percentiles
    and the sessions ("ngưỡng p95/p99 hiệu chỉnh trên N phiên"); below it the thresholds are still "ngưỡng tạm thời". It does not say the thresholds were verified: the
    out-of-sample evaluation is only one session (OUT_OF_SAMPLE_NOTE)."""
    n = int(n_sessions or 0)
    if n >= config.THRESHOLD_FINAL_MIN_SESSIONS:
        return f"ngưỡng p{round(config.ALERT_WATCH_PERCENTILE * 100)}/p{round(config.ALERT_ALERT_PERCENTILE * 100)} hiệu chỉnh trên {n} phiên"
    return THRESHOLD_PROVISIONAL
