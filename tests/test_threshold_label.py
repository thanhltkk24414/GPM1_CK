"""The label of the alert thresholds on the dashboard follows the number of calibration sessions (decided 25/11/2026): enough sessions
(config.THRESHOLD_FINAL_MIN_SESSIONS) -> "ngưỡng p95/p99 hiệu chỉnh trên N phiên"; fewer -> "ngưỡng tạm thời". Never "đã kiểm định" or "xác nhận":
the thresholds are not evaluated out of sample before 26/11. SAMPLE data for the page tests."""
import re
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import html_ui
from liquidity_lens.app import labels
from liquidity_lens.app import view_logic as v

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"
NOTE = "đánh giá ngoài mẫu mới có 1 phiên (26/11), chưa đủ để kết luận ngưỡng ổn định"
MIN = config.THRESHOLD_FINAL_MIN_SESSIONS


# ------------------------------------------------------------------------------------------ the label
def test_label_is_provisional_below_the_minimum_and_names_the_sessions_from_it():
    assert labels.threshold_label(MIN - 1) == "ngưỡng tạm thời" and labels.threshold_label(0) == "ngưỡng tạm thời" and labels.threshold_label(None) == "ngưỡng tạm thời"
    assert labels.threshold_label(MIN) == f"ngưỡng p95/p99 hiệu chỉnh trên {MIN} phiên"
    assert labels.threshold_label(MIN + 1) == f"ngưỡng p95/p99 hiệu chỉnh trên {MIN + 1} phiên"
    assert "tạm thời" not in labels.threshold_label(MIN)


def test_label_follows_the_percentiles_and_the_minimum_of_the_config(monkeypatch):
    monkeypatch.setattr(config, "THRESHOLD_FINAL_MIN_SESSIONS", 2)
    monkeypatch.setattr(config, "ALERT_WATCH_PERCENTILE", 0.90)
    monkeypatch.setattr(config, "ALERT_ALERT_PERCENTILE", 0.98)
    assert labels.threshold_label(2) == "ngưỡng p90/p98 hiệu chỉnh trên 2 phiên"
    assert labels.threshold_label(1) == "ngưỡng tạm thời"


def _thr(n, provisional):
    return pd.DataFrame([{"metric": "obi3", "watch": 2.5, "alert": 4.0, "n_obs": 10, "n_sessions": n, "provisional": provisional, "calibration_dates": "2026-11-18"}])


def test_label_from_the_thresholds_table():
    assert v.threshold_label_from(_thr(MIN, False)) == f"ngưỡng p95/p99 hiệu chỉnh trên {MIN} phiên"
    assert v.threshold_label_from(_thr(1, True)) == "ngưỡng tạm thời"
    assert v.threshold_label_from(pd.DataFrame()) == "ngưỡng tạm thời"


# ------------------------------------------------------------------------------------------ the places that showed the fixed words
def _specs(label):
    ranking = pd.DataFrame({"board": ["HOSE", "HNX"], "volume_total": [1e6, 5e5], "spread_bps_median": [10.0, 20.0]})
    timeline = pd.DataFrame({"volume": [1.0, 2.0, 3.0], "n_alerts": [0, 1, 0], "spread_median": [9.0, 10.0, 11.0]})
    return html_ui.ranking_kpi_specs(ranking, timeline, 1, 1, 0, 2e9, 2, threshold_label=label)


def _episodes():
    t = pd.to_datetime
    return pd.DataFrame({"symbol": ["AAA"], "board": ["HOSE"], "metric": ["obi3"], "start": t(["2026-11-18 10:00"]), "end": t(["2026-11-18 10:05"]), "n_alerts": [2],
                         "duration_minutes": [6], "peak_z": [3.1], "peak_severity": ["ALERT"]})


@pytest.mark.parametrize("n, provisional", [(MIN, False), (MIN + 2, False), (MIN - 1, True)])
def test_every_card_and_chip_uses_the_label(n, provisional):
    label = labels.threshold_label(n)
    summary = {"n_alerts": 5, "n_episodes": 3, "n_alert_severity": 1, "n_symbols": 2}
    timeline = pd.DataFrame({"minute": pd.to_datetime(["2026-11-18 09:00", "2026-11-18 09:01"]), "n_bars": [3, 4], "spread_median": [5.0, 6.0], "volume": [10, 20], "n_alerts": [1, 0]})
    texts = ([chip for c in _specs(label) for chip in c.chips] + [html_ui.alert_card_html(_episodes(), threshold_label=label), html_ui.alert_chart_card_html(_episodes(), threshold_label=label)]
             + [c.sub for c in v.alert_kpis(summary, threshold_label=label)] + [c.sub for c in v.replay_cards(timeline, 1, threshold_label=label)]
             + [c.sub for c in v.ranking_kpis({"n_symbols": 1, "median_spread_bps": 1.0, "total_volume": 1, "tightest_symbol": "AAA"}, 5, threshold_label=label)])
    joined = " | ".join(texts)
    assert label in joined
    assert ("tạm thời" in joined) is provisional                                                      # no "tạm thời" once the sessions suffice, and it stays below the minimum
    assert joined.count(label) >= 6


def test_no_hardcoded_provisional_words_are_left_in_the_page_code():
    assert "ngưỡng tạm thời" not in (APP / "html_ui.py").read_text(encoding="utf-8")
    assert "ngưỡng tạm thời" not in (APP / "dashboard.py").read_text(encoding="utf-8")
    vl = [ln for ln in (APP / "view_logic.py").read_text(encoding="utf-8").splitlines() if "ngưỡng tạm thời" in ln]
    assert len(vl) == 1 and "ThresholdBanner" in vl[0]                                               # only the banner of the provisional case keeps the words


# ------------------------------------------------------------------------------------------ banner and methods
def test_banner_of_the_final_case_has_no_provisional_words_and_the_out_of_sample_note():
    b = v.threshold_banner(_thr(MIN, False))
    assert not b.provisional and "tạm thời" not in b.text and NOTE.lower() in b.text.lower()
    low = b.text.lower()
    assert "đã kiểm định" not in low and "xác nhận" not in low


def test_banner_of_the_provisional_case_keeps_the_words_and_has_the_note_too():
    b = v.threshold_banner(_thr(1, True))
    assert b.provisional and "tạm thời" in b.text and NOTE.lower() in b.text.lower()
    assert "đã kiểm định" not in b.text.lower() and "xác nhận" not in b.text.lower()


def test_methods_text_states_the_out_of_sample_evaluation_without_claiming_verification():
    text = v.methods_markdown()
    assert NOTE.lower() in text.lower() and "tạm thời" not in text
    for bad in ("đã kiểm định", "xác nhận"):
        assert bad not in text.lower()


# ------------------------------------------------------------------------------------------ the pages
def _page(tmp_path, monkeypatch, min_sessions):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    from tests.fixtures import sample_db as S
    monkeypatch.setattr(config, "THRESHOLD_FINAL_MIN_SESSIONS", min_sessions)
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    assert not at.exception
    return at


def _all_text(at) -> str:
    parts = [e.value for e in at.markdown] + [e.value for e in at.info] + [e.value for e in at.warning] + [e.value for e in at.caption]
    parts += [getattr(e, "value", None) or e.proto.body for e in at.get("html")]
    return re.sub(r"<style>.*?</style>", "", "\n".join(parts), flags=re.S)


def test_the_ranking_and_alert_pages_say_how_many_sessions_when_there_are_enough(tmp_path, monkeypatch):
    at = _page(tmp_path, monkeypatch, 1)                                                             # the sample database has one calibration session
    page = _all_text(at)
    assert "ngưỡng p95/p99 hiệu chỉnh trên 1 phiên" in page and "tạm thời" not in page
    at.sidebar.radio[0].set_value("Cảnh báo").run()
    assert not at.exception
    alerts = _all_text(at)
    assert "ngưỡng p95/p99 hiệu chỉnh trên 1 phiên" in alerts and "tạm thời" not in alerts
    assert NOTE.lower() in alerts.lower()


def test_the_pages_keep_the_provisional_words_below_the_minimum(tmp_path, monkeypatch):
    at = _page(tmp_path, monkeypatch, 4)                                                             # one session of four
    assert "ngưỡng tạm thời" in _all_text(at)
    at.sidebar.radio[0].set_value("Cảnh báo").run()
    assert "tạm thời" in _all_text(at)
