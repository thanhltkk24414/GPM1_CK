"""Data-gap note of the dashboard: queries.data_gaps (collector_events + minutes without any snapshot) and view_logic.gap_notice.
SAMPLE DATA (tests/fixtures/gap_db.py), invented symbols, events shaped like 2026-11-20. Nothing is filled in."""
from datetime import date
from pathlib import Path

import pytest

from liquidity_lens.app import queries as q
from liquidity_lens.app import view_logic as v
from tests.fixtures import gap_db as G

GAP, CLEAN = date(2026, 11, 20), date(2026, 11, 19)


@pytest.fixture(scope="module")
def conn(tmp_path_factory):
    c = q.connect_ro(G.build_gap_db(tmp_path_factory.mktemp("gaps") / "g.db"))
    yield c
    c.close()


def test_columns_and_a_clean_day_is_empty_and_typed(conn):
    e = q.data_gaps(conn, CLEAN)
    assert e.empty and list(e.columns) == q.GAP_COLUMNS
    assert q.data_gaps(conn, date(2026, 11, 25)).empty                               # a day with no data at all


def test_interrupted_day_lists_connection_silence_and_missing_minutes(conn):
    g = q.data_gaps(conn, GAP)
    rows = {r.kind: r for r in g.itertuples()}
    assert set(rows) == {"connection", "silence_reconnect", "silence_warning", "no_snapshot"}
    c = rows["connection"]
    assert (c.start, c.end, c.seconds, c.count) == ("13:35:32", "14:18:01", 2549, 3)       # 3 failed attempts inside the gap
    assert (rows["silence_reconnect"].start, rows["silence_warning"].start) == ("09:40:10", "13:00:29")
    n = rows["no_snapshot"]
    assert (n.start, n.end, n.count) == ("13:00", "14:17", 78)                          # the lunch break is not counted


def test_the_lunch_break_and_the_edges_of_the_day_are_not_missing_minutes(conn):
    assert "no_snapshot" not in set(q.data_gaps(conn, CLEAN)["kind"])                 # 11:30-13:00 has no snapshot and that is normal


def test_a_lone_silence_warning_is_not_a_data_gap(conn):
    g = q.data_gaps(conn, GAP)
    only_warning = g[g.kind == "silence_warning"]
    assert v.gap_notice(only_warning, GAP) is None


def test_notice_text_for_the_interrupted_day(conn):
    text = v.gap_notice(q.data_gaps(conn, GAP), GAP)
    for needle in ("20/11/2026", "13:35", "14:18", "13:00", "14:17", "78 phút", "09:40",
                   "Dữ liệu trong khoảng này không có, không được điền bù"):
        assert needle in text, needle


def test_notice_is_none_for_a_clean_day(conn):
    assert v.gap_notice(q.data_gaps(conn, CLEAN), CLEAN) is None


def test_data_gaps_never_writes_or_calls_the_network(conn):
    assert conn.execute("PRAGMA query_only").fetchone()[0] == 1


# ------------------------------------------------------------------------------------------ the page
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from liquidity_lens import config  # noqa: E402

SCRIPT = str(Path(__file__).resolve().parents[1] / "src" / "liquidity_lens" / "app" / "dashboard.py")


def _page(path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", Path(path))
    at = AppTest.from_file(SCRIPT, default_timeout=90)
    at.run()
    return at


def _warnings(at):
    return "\n".join(w.value for w in at.warning)


def test_page_shows_the_note_on_the_interrupted_day_only(tmp_path, monkeypatch):
    at = _page(G.build_gap_db(tmp_path / "both.db"), monkeypatch)                       # newest day first: 20/11
    assert not at.exception
    assert "không được điền bù" in _warnings(at) and "13:35" in _warnings(at)
    at.sidebar.selectbox[0].set_value(CLEAN).run()                                      # the clean day: no note
    assert "không được điền bù" not in _warnings(at)


def test_page_has_no_note_on_a_database_without_gaps(tmp_path, monkeypatch):
    at = _page(G.build_gap_db(tmp_path / "clean.db", days=(G.CLEAN_DAY,)), monkeypatch)
    assert not at.exception and "không được điền bù" not in _warnings(at)
