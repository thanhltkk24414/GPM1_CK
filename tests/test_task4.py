"""Task 4: connection status in four states from the newest frame in raw_message and the newest collector event (no heartbeat table, no change to the
collector or the schema). Simulated clocks only."""
from datetime import datetime, time, timedelta

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import view_logic as v

TZ = config.TZ
LABELS = {"live": "Đang nhận dữ liệu", "lost": "Mất kết nối / collector dừng", "closed": "Ngoài giờ giao dịch / phiên đã đóng", "lunch": "Nghỉ trưa"}


def _status(now: datetime, age_s: float | None, event=None, total=1000, frames=500):
    """The one-row frame of queries.data_status for a newest frame `age_s` seconds before `now`."""
    last = None if age_s is None else (now - timedelta(seconds=age_s)).replace(tzinfo=TZ)
    return pd.DataFrame([{"last_received_at": pd.Timestamp(last) if last else pd.NaT, "age_seconds": float("nan") if age_s is None else float(age_s),
                          "frames_recent": frames, "window_minutes": 5, "frames_total": total, "last_event": event, "last_event_at": pd.NaT}])


def _at(y, mo, d, h, mi, s=0):
    return datetime(y, mo, d, h, mi, s, tzinfo=TZ)


WED_10 = _at(2026, 11, 18, 10, 0)            # Wednesday
WED_1145 = _at(2026, 11, 18, 11, 45)
WED_1510 = _at(2026, 11, 18, 15, 10)
SUN_10 = _at(2026, 11, 22, 10, 0)            # Sunday


def test_at_10_with_a_fresh_frame_it_is_receiving():
    s = v.connection_status(_status(WED_10, 12), WED_10)
    assert (s.level, s.label) == ("ok", LABELS["live"]) and "12" in s.detail


def test_at_10_with_a_frame_five_minutes_old_it_is_lost():
    s = v.connection_status(_status(WED_10, 300), WED_10)
    assert (s.level, s.label) == ("error", LABELS["lost"]) and "5 phút" in s.detail


def test_the_limit_is_60_seconds():
    assert v.connection_status(_status(WED_10, 59), WED_10).label == LABELS["live"]
    assert v.connection_status(_status(WED_10, 61), WED_10).label == LABELS["lost"]
    assert config.STATUS_STALE_SECONDS == 60


def test_the_detail_of_a_lost_connection_uses_the_last_collector_event():
    down = v.connection_status(_status(WED_10, 300, event="RECONNECT_WAIT"), WED_10)
    assert "RECONNECT_WAIT" in down.detail and "thử kết nối lại" in down.detail
    silent = v.connection_status(_status(WED_10, 300, event="SESSION_SUMMARY"), WED_10)
    assert "SESSION_SUMMARY" in silent.detail and "dừng" in silent.detail and "thử kết nối lại" not in silent.detail
    none = v.connection_status(_status(WED_10, 300, event=None), WED_10)
    assert none.label == LABELS["lost"] and "không có" in none.detail


def test_lunch_break_whatever_the_age_of_the_frame():
    for age in (5, 600, 7200):
        s = v.connection_status(_status(WED_1145, age), WED_1145)
        assert (s.level, s.label) == ("idle", LABELS["lunch"])


def test_after_the_close_and_on_sunday_it_is_outside_trading_hours():
    assert v.connection_status(_status(WED_1510, 600), WED_1510).label == LABELS["closed"]
    assert v.connection_status(_status(WED_1510, 5), WED_1510).label == LABELS["closed"]                 # a fresh frame after 15:00 does not make it live
    s = v.connection_status(_status(SUN_10, 90_000), SUN_10)
    assert (s.level, s.label) == ("idle", LABELS["closed"])
    assert v.connection_status(_status(_at(2026, 11, 18, 8, 30), 3600), _at(2026, 11, 18, 8, 30)).label == LABELS["closed"]


@pytest.mark.parametrize("hh, mm, expected", [(8, 59, "closed"), (9, 0, "trading"), (11, 29, "trading"), (11, 30, "lunch"), (12, 59, "lunch"),
                                              (13, 0, "trading"), (14, 59, "trading"), (15, 0, "closed")])
def test_the_edges_of_the_sessions(hh, mm, expected):
    assert v.market_phase(_at(2026, 11, 18, hh, mm)) == expected
    assert v.market_phase(_at(2026, 11, 21, hh, mm)) == "closed"                                         # Saturday


def test_the_hours_come_from_the_config():
    assert config.STATUS_SESSIONS == ((time(9, 0), time(11, 30)), (time(13, 0), time(15, 0)))
    source = open(v.__file__, encoding="utf-8").read()
    assert "time(9, 0)" not in source and "time(13, 0)" not in source                                    # no hours written into the view logic


def test_no_data_and_sample_database_are_unchanged():
    s = v.connection_status(_status(WED_10, None, total=0), WED_10)
    assert s.level == "none" and "Chưa có dữ liệu" in s.label
    s = v.connection_status(_status(WED_10, None, total=0), WED_10, sample=True)
    assert s.level == "idle" and "mẫu" in s.label


def test_the_caption_says_the_status_is_inferred_from_the_database():
    s = v.connection_status(_status(WED_10, 12), WED_10)
    assert "suy ra" in s.caption.lower() and "không kiểm tra collector trực tiếp" in s.caption
    for now, age in ((WED_10, 300), (WED_1145, 5), (WED_1510, 5)):
        assert "suy ra" in v.connection_status(_status(now, age), now).caption.lower()


def test_the_detail_says_when_the_last_frame_arrived():
    s = v.connection_status(_status(WED_1510, 600), WED_1510)
    assert "15:00:00" in s.detail                                                                          # 15:10 minus 10 minutes


def test_the_dashboard_banner_shows_the_new_label_and_the_last_update(tmp_path):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    from tests.fixtures import sample_db as S

    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "src" / "liquidity_lens" / "app" / "dashboard.py"), default_timeout=90)
    at.run()
    assert not at.exception
    html = "\n".join(getattr(e, "value", None) or e.proto.body for e in at.get("html"))
    assert "Không có dữ liệu mới" not in html and "Cập nhật gần nhất" in html
    assert any(label in html for label in (LABELS["lost"], LABELS["closed"], LABELS["lunch"], LABELS["live"], "Ngày nghỉ lễ, thị trường không giao dịch", "Dữ liệu lịch sử · phiên 18/11/2026"))      # the sample day 18/11 is a collected day: historical unless it is today
