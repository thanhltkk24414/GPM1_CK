"""Shared test setup.

The ranking page hides symbols whose traded value is under view_logic.DEFAULT_MIN_TRADE_VALUE_TY (1 billion VND). The sample database holds a few
hundred million VND at most, so tests run with the filter off unless a test asks for the real default (tests/test_task2_ui.py).
"""
import pytest

from liquidity_lens.app import view_logic


@pytest.fixture(autouse=True)
def _trade_value_filter_off(monkeypatch):
    monkeypatch.setattr(view_logic, "DEFAULT_MIN_TRADE_VALUE_TY", 0.0)


@pytest.fixture(autouse=True)
def _legacy_zscore_and_alert_rules(monkeypatch):
    """The older tests describe the rules before Task 3 (standard z-score, no volume floor, every threshold crossing is an alert, no liquidity condition).
    Their hand-made data trades far less than 0.5 billion VND, so the real defaults would remove every alert. Tests of the new rules switch the real
    values back on with the `real_rules` fixture (tests/test_task3.py)."""
    from liquidity_lens import config

    monkeypatch.setattr(config, "ZSCORE_METHOD", "standard")
    monkeypatch.setattr(config, "VOLUME_SIGMA_FLOOR_REL", 0.0)
    monkeypatch.setattr(config, "VOLUME_SIGMA_FLOOR_ABS", 0.0)
    monkeypatch.setattr(config, "OBI3_SIGMA_FLOOR_ABS", 0.0)
    monkeypatch.setattr(config, "SPREAD_SIGMA_FLOOR_ABS_BPS", 0.0)
    monkeypatch.setattr(config, "SPREAD_SIGMA_FLOOR_TICKS", 0.0)
    monkeypatch.setattr(config, "ALERT_MIN_CONSECUTIVE_MINUTES", 1)
    monkeypatch.setattr(config, "ALERT_MIN_CUM_TRADE_VALUE_VND", 0)
