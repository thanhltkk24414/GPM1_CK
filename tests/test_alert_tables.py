"""Alert tables in plain words: friendly names instead of code names, no long text column that forces a horizontal scroll, and a visible scrollbar.
SAMPLE DATA (tests/fixtures/sample_db.py) and tiny hand-made frames."""
import re
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "src" / "liquidity_lens" / "app" / "static" / "style.css").read_text(encoding="utf-8")

TZ = "Asia/Ho_Chi_Minh"
ALERTS = pd.DataFrame({
    "minute": pd.to_datetime(["2026-11-18 09:15", "2026-11-18 09:16"]).tz_localize(TZ), "symbol": ["IDC", "ACV"], "board": ["HNX", "UPCOM"],
    "metric": ["volume", "obi3"], "value": [4200.0, -0.1566], "z": [5.3289, 25.8526], "severity": ["WATCH", "ALERT"],
    "message": ["IDC 09:15: volume = 4200 (z = +5.33), bất thường thống kê so với volume gần đây của chính mã này.", "long text"],
})
EPISODES = pd.DataFrame({
    "symbol": ["ACV"], "board": ["UPCOM"], "metric": ["spread_bps"],
    "start": pd.to_datetime(["2026-11-18 09:16"]).tz_localize(TZ), "end": pd.to_datetime(["2026-11-18 09:20"]).tz_localize(TZ),
    "n_alerts": [3], "duration_minutes": [5], "peak_z": [-9.9], "peak_severity": ["ALERT"],
})


def test_plain_names_for_metrics_and_levels():
    assert v.METRIC_LABELS == {"obi3": "Mất cân bằng sổ lệnh (OBI3)", "spread_bps": "Chênh lệch giá mua-bán (spread)", "volume": "Khối lượng khớp"}
    assert v.METRIC_LABELS_SHORT == {"obi3": "Mất cân bằng sổ", "spread_bps": "Spread", "volume": "Khối lượng"}
    assert v.SEVERITY_LABELS == {"WATCH": "Theo dõi", "ALERT": "Cảnh báo mạnh"}
    assert set(v.METRIC_LABELS) == set(v.METRIC_NOTES)


def test_alerts_table_has_no_long_text_column_and_no_code_names():
    t = v.alerts_table(ALERTS)
    assert list(t.columns) == ["Phút", "Mã", "Sàn", "Chỉ số", "Giá trị", "Độ lệch z", "Mức"]
    assert list(t["Phút"]) == ["09:15", "09:16"]
    assert list(t["Chỉ số"]) == ["Khối lượng khớp", "Mất cân bằng sổ lệnh (OBI3)"]
    assert list(t["Mức"]) == ["Theo dõi", "Cảnh báo mạnh"]
    assert list(t["Độ lệch z"]) == [5.3289, 25.8526] and list(t["Giá trị"]) == [4200.0, -0.1566]          # numbers are not changed
    assert "message" not in t.columns and "Mô tả" not in t.columns
    assert v.alerts_table(ALERTS.iloc[0:0]).empty


def test_episodes_table_columns_and_terms():
    t = v.episodes_table(EPISODES)
    assert list(t.columns) == ["Mã", "Sàn", "Chỉ số", "Bắt đầu", "Kết thúc", "Số cảnh báo", "Kéo dài (phút)", "Độ lệch z lớn nhất", "Mức cao nhất"]
    r = t.iloc[0]
    assert (r["Chỉ số"], r["Bắt đầu"], r["Kết thúc"], r["Mức cao nhất"], r["Độ lệch z lớn nhất"]) == ("Chênh lệch giá mua-bán (spread)", "09:16", "09:20", "Cảnh báo mạnh", -9.9)


def test_unknown_metric_or_level_is_shown_as_it_is():
    odd = ALERTS.assign(metric=["new_metric", "obi3"], severity=["X", "ALERT"])
    t = v.alerts_table(odd)
    assert t.iloc[0]["Chỉ số"] == "new_metric" and t.iloc[0]["Mức"] == "X"




_STRIPPED = re.sub(r"/[*].*?[*]/", "", CSS, flags=re.S)           # the stylesheet without its comments


def test_stylesheet_gives_the_tables_a_visible_scrollbar():
    assert "::-webkit-scrollbar-thumb" in CSS and "dvn-scroller" in CSS and "ll-table-wrap::-webkit-scrollbar" in CSS      # a classic bar that stays on screen (scrollbar-color would switch it off in Chromium)
    reset = [b for pre, b in re.findall(r"([^{}]+)\{([^{}]*)\}", _STRIPPED) if pre.strip().startswith('[data-testid="stDataFrame"] .dvn-scroller, .ll-table-wrap')]
    assert reset and "scrollbar-color: auto" in reset[0] and "scrollbar-width: auto" in reset[0]               # Streamlit's `* { scrollbar-color: transparent }` would hide the bar


# ------------------------------------------------------------------------------------------ the page
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

SCRIPT = str(ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py")


@pytest.fixture
def alerts_page(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "ui.db"))
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    at.sidebar.radio[0].set_value("Cảnh báo").run()
    assert not at.exception
    return at


def _grids(at):
    return [d.value for d in at.dataframe]


def test_alert_page_tables_use_plain_terms(alerts_page):
    at = alerts_page
    grids = _grids(at)
    thresholds, episodes = grids[0], grids[1]
    assert "Ngưỡng Theo dõi (p95 của |z|)" in thresholds.columns and "Ngưỡng Cảnh báo mạnh (p99 của |z|)" in thresholds.columns
    assert set(thresholds["Chỉ số"]) <= set(v.METRIC_LABELS.values())
    assert "Độ lệch z lớn nhất" in episodes.columns and set(episodes["Chỉ số"]) <= set(v.METRIC_LABELS.values())
    assert set(episodes["Mức cao nhất"]) <= set(v.SEVERITY_LABELS.values())
    at.radio[0].set_value("Từng cảnh báo").run()
    assert not at.exception
    each = _grids(at)[-1]
    assert list(each.columns) == ["Phút", "Mã", "Sàn", "Chỉ số", "Giá trị", "Độ lệch z", "Mức", v.SPACER_COLUMN]          # the last one is the blank spacer column
    assert set(each["Chỉ số"]) <= set(v.METRIC_LABELS.values()) and set(each["Mức"]) <= set(v.SEVERITY_LABELS.values())
    text = "\n".join([e.value for e in at.caption] + [e.value for e in at.markdown])
    assert "Shift" in text and "độ lệch chuẩn" in text                                    # how to read z, and how to scroll sideways


def test_metric_filter_shows_plain_names_but_still_filters(alerts_page):
    at = alerts_page
    box = [s for s in at.selectbox if s.label == "Chỉ số"][0]
    assert "Mất cân bằng sổ lệnh (OBI3)" in list(box.options) and "obi3" not in list(box.options)
    box.select("obi3").run()                                                              # the value is still the code name
    assert not at.exception
    eps = _grids(at)[1]
    assert len(eps) > 0 and set(eps["Chỉ số"]) == {"Mất cân bằng sổ lệnh (OBI3)"}
