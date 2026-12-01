"""Replay controls: pause / play, jump back and forward, and a slider to seek to any minute. SAMPLE data (tests/fixtures/sample_db.py); the timer fragment does not
run by itself in AppTest, so the tests drive the callbacks of the buttons and the slider. Every run still compares the wall clock with the last tick, so the page
helper holds that clock."""
import re
import time
from pathlib import Path

import pytest

from liquidity_lens import config
from liquidity_lens.app import view_logic as v

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "liquidity_lens" / "app"


# ------------------------------------------------------------------------------------------ pure logic
def test_seek_moves_by_a_delta_and_stays_inside_the_session():
    assert v.replay_seek(10, 5, 100) == 15 and v.replay_seek(10, -5, 100) == 5
    assert v.replay_seek(2, -5, 100) == 0 and v.replay_seek(97, 5, 100) == 99
    assert v.replay_seek(0, 5, 0) == 0                                                      # empty timeline


def test_tick_advances_only_when_playing():
    assert v.replay_tick(10, 3, 100, paused=False, started=True) == 13
    assert v.replay_tick(10, 3, 100, paused=True, started=True) == 10                       # paused: the position stays
    assert v.replay_tick(10, 3, 100, paused=False, started=False) == 10                     # the first draw only shows the position
    assert v.replay_tick(99, 3, 100, paused=False, started=True) == 99                      # finished: stays on the last minute


def test_the_jump_is_five_minutes():
    assert v.REPLAY_JUMP_MINUTES == 5


# ------------------------------------------------------------------------------------------ the page
def _page(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    from tests.fixtures import sample_db as S
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    assert not at.exception
    at.toggle(key="replay_on").set_value(True).run()
    assert not at.exception
    at.session_state["replay_last_tick"] = float("inf")        # hold the clock: a run more than one tick after the last one would move the replay on a slow machine
    return at


def test_no_replay_controls_while_the_replay_is_off(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    from tests.fixtures import sample_db as S
    config.DB_PATH = Path(S.build_sample_db(tmp_path / "s.db"))
    at = AppTest.from_file(str(APP / "dashboard.py"), default_timeout=90)
    at.run()
    assert not [b for b in at.button if b.key == "replay_pause"] and not [s for s in at.select_slider if s.key == "replay_seek"]


def test_pause_button_toggles_and_its_icon_follows(tmp_path):
    at = _page(tmp_path)
    btn = [b for b in at.button if b.key == "replay_pause"][0]
    assert "pause" in btn.proto.icon
    btn.click().run()
    assert not at.exception and at.session_state["replay_paused"] is True
    assert "play_arrow" in [b for b in at.button if b.key == "replay_pause"][0].proto.icon
    [b for b in at.button if b.key == "replay_pause"][0].click().run()
    assert at.session_state["replay_paused"] is False


def test_forward_and_back_buttons_jump_five_minutes(tmp_path):
    at = _page(tmp_path)
    n = len(at.select_slider(key="replay_seek").options)
    start = at.session_state["replay_idx"]
    [b for b in at.button if b.key == "replay_fwd"][0].click().run()
    assert at.session_state["replay_idx"] == min(start + 5, n - 1)
    assert at.select_slider(key="replay_seek").value == at.select_slider(key="replay_seek").options[at.session_state["replay_idx"]]     # the slider follows the jump
    [b for b in at.button if b.key == "replay_back"][0].click().run()
    assert at.session_state["replay_idx"] == max(min(start + 5, n - 1) - 5, 0)


def test_the_slider_seeks_to_a_minute_and_the_minute_label_shows_the_clock(tmp_path):
    at = _page(tmp_path)
    s = at.select_slider(key="replay_seek")
    assert len(s.options) >= 2 and re.fullmatch(r"\d\d:\d\d", s.options[0])
    s.set_value(s.options[-1]).run()
    assert not at.exception and at.session_state["replay_idx"] == len(s.options) - 1
    at.select_slider(key="replay_seek").set_value(at.select_slider(key="replay_seek").options[0]).run()
    assert at.session_state["replay_idx"] == 0


def test_a_slow_machine_does_not_move_the_replay_during_a_test(tmp_path):
    at = _page(tmp_path)
    s = at.select_slider(key="replay_seek")
    s.set_value(s.options[-1]).run()
    time.sleep(1.2)                                                                        # longer than the replay tick, as between two runs on a slow machine
    at.select_slider(key="replay_seek").set_value(at.select_slider(key="replay_seek").options[0]).run()
    assert at.session_state["replay_idx"] == 0


def test_a_manual_seek_pauses_nothing_by_itself_but_play_at_the_end_restarts(tmp_path):
    at = _page(tmp_path)
    s = at.select_slider(key="replay_seek")
    s.set_value(s.options[-1]).run()
    assert at.session_state.get("replay_paused") in (False, None)
    [b for b in at.button if b.key == "replay_pause"][0].click().run()                                       # pause at the end
    [b for b in at.button if b.key == "replay_pause"][0].click().run()                                       # play again: starts from the beginning
    assert at.session_state["replay_idx"] == 0 and at.session_state["replay_paused"] is False


def test_the_page_no_longer_forces_a_full_rerun_when_the_replay_ends():
    src = (APP / "dashboard.py").read_text(encoding="utf-8")
    assert "full rerun so the timer stops" not in src
