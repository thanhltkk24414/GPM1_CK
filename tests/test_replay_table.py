"""Session replay with a table of the symbols as they stand at the replayed minute, and the larger, softer look of the page.
SAMPLE DATA (tests/fixtures/sample_db.py: invented symbols, plus tiny hand-made frames)."""
import re
from pathlib import Path

import pandas as pd
import pytest

from liquidity_lens import config
from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import sample_db as S

ROOT = Path(__file__).resolve().parents[1]


def _t(hhmm):
    return pd.Timestamp(f"2026-11-18T{hhmm}:00+07:00")


def _bars(rows):
    return pd.DataFrame(rows, columns=["symbol", "board", "minute", "spread_bps", "obi3", "volume"]).assign(
        minute=lambda d: pd.to_datetime(d["minute"], utc=True).dt.tz_convert("Asia/Ho_Chi_Minh"))


BARS = _bars([
    ("X", "HOSE", _t("09:15"), 10.0, 0.1, 100), ("X", "HOSE", _t("09:17"), 12.0, -0.2, 50),
    ("Y", "HNX", _t("09:16"), 30.0, 0.5, 500), ("Z", "UPCOM", _t("09:20"), 80.0, 0.0, 7),
])
ALERTS = pd.DataFrame({"minute": [_t("09:15"), _t("09:17"), _t("09:16")], "symbol": ["X", "X", "Y"]})


def test_replay_table_columns_and_order():
    t = v.replay_table(BARS, ALERTS, _t("09:16"))
    assert list(t.columns) == v.REPLAY_TABLE_COLUMNS
    assert list(t["symbol"]) == ["Y", "X"]                                     # Z has no bar yet; biggest cumulative volume first
    y, x = t.iloc[0], t.iloc[1]
    assert (y["volume_cum"], y["volume_minute"], y["spread_bps"], y["last_bar"]) == (500, 500, 30.0, "09:16")
    assert (x["volume_cum"], x["volume_minute"], x["spread_bps"], x["last_bar"]) == (100, 0, 10.0, "09:15")   # its latest bar is a minute old


def test_replay_table_moves_forward_with_the_minute():
    t = v.replay_table(BARS, ALERTS, _t("09:20")).set_index("symbol")
    assert t.loc["X", "volume_cum"] == 150 and t.loc["X", "spread_bps"] == 12.0 and t.loc["X", "last_bar"] == "09:17"
    assert t.loc["Z", "volume_cum"] == 7 and t.loc["Z", "volume_minute"] == 7
    assert t.loc["X", "alerts_cum"] == 2 and t.loc["Y", "alerts_cum"] == 1 and t.loc["Z", "alerts_cum"] == 0


def test_alerts_after_the_replayed_minute_are_not_counted_and_recent_means_five_minutes():
    t = v.replay_table(BARS, ALERTS, _t("09:16")).set_index("symbol")
    assert t.loc["X", "alerts_cum"] == 1                                       # the 09:17 alert has not happened yet
    late = v.replay_table(BARS, ALERTS, _t("09:20")).set_index("symbol")
    assert late.loc["X", "alerts_recent"] == 1 and late.loc["Y", "alerts_recent"] == 1      # 09:16 and 09:17 are within 5 minutes of 09:20
    later = v.replay_table(BARS, ALERTS, _t("09:30"), recent_minutes=5).set_index("symbol")
    assert (later["alerts_recent"] == 0).all() and later.loc["X", "alerts_cum"] == 2


def test_replay_table_limit_and_empty():
    assert len(v.replay_table(BARS, ALERTS, _t("09:30"), top=2)) == 2
    e = v.replay_table(BARS.iloc[0:0], ALERTS.iloc[0:0], _t("09:30"))
    assert e.empty and list(e.columns) == v.REPLAY_TABLE_COLUMNS
    assert v.replay_table(BARS, ALERTS, _t("09:00")).empty                     # nothing has traded yet


def test_no_alerts_frame_is_fine():
    t = v.replay_table(BARS, pd.DataFrame({"minute": pd.to_datetime([], utc=True), "symbol": []}), _t("09:20"))
    assert (t["alerts_cum"] == 0).all()


# ------------------------------------------------------------------------------------------ query
@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    c = q.connect_ro(S.build_sample_db(tmp_path_factory.mktemp("rp") / "s.db"))
    yield c
    c.close()


def test_day_bars_columns_and_board_filter(conn):
    b = q.day_bars(conn, S.DAY)
    assert list(b.columns) == q.DAY_BARS_COLUMNS and len(b) > 0
    assert {"AAA", "HHH", "UUU"} <= set(b["symbol"])
    assert set(q.day_bars(conn, S.DAY, board="HNX")["symbol"]) == {"HHH"}
    e = q.day_bars(conn, pd.Timestamp("2026-11-30").date())
    assert e.empty and list(e.columns) == q.DAY_BARS_COLUMNS


# ------------------------------------------------------------------------------------------ page
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

SCRIPT = str(ROOT / "src" / "liquidity_lens" / "app" / "dashboard.py")


def _titles(at):
    return [e.value for e in at.markdown] + [e.value for e in at.subheader]


def test_replay_shows_the_table_of_running_symbols(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", config.DB_PATH)
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "ui.db"))
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    before = len(at.dataframe)
    assert not any("Các mã đang chạy" in t for t in _titles(at))
    at.toggle[0].set_value(True).run()
    assert not at.exception
    assert len(at.dataframe) == before                                                  # since ui-style the replay table is an HTML table (it can move), not a canvas grid
    page = _page_html(at)
    assert "ll-replay-table" in page
    for head in ("Mã", "Sàn", "Spread (bps)", "Mất cân bằng (OBI3)", "KL phút", "KL lũy kế", "Cảnh báo lũy kế", "Cảnh báo 5 phút gần nhất", "Thanh cuối"):
        assert f">{head}<" in page
    assert any("Các mã đang chạy lúc" in t for t in _titles(at))
    at.toggle[0].set_value(False).run()
    assert "ll-replay-table" not in _page_html(at)


def _page_html(at) -> str:
    import re
    text = "\n".join(getattr(e, "value", None) or e.proto.body for e in at.get("html"))
    return re.sub(r"<style>.*?</style>", "", text, flags=re.S)          # the stylesheet is sent through st.html too


# ------------------------------------------------------------------------------------------ look
def test_bigger_text_and_soft_glass_look():
    import tomllib
    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert cfg["theme"]["baseFontSize"] >= 17                                  # was 16: text is larger
    css = (ROOT / "src" / "liquidity_lens" / "app" / "static" / "style.css").read_text(encoding="utf-8")
    assert "radial-gradient" in css                                            # the soft glow behind the white cards
    assert not re.search(r"https?://|@import", css)
    from liquidity_lens.app import charts
    assert charts.FONT_SIZE >= 14 and charts.TITLE_SIZE >= 18
