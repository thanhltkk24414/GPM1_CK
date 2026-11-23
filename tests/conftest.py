"""Shared test setup.

The ranking page hides symbols whose traded value is under view_logic.DEFAULT_MIN_TRADE_VALUE_TY (1 billion VND). The sample database holds a few
hundred million VND at most, so tests run with the filter off unless a test asks for the real default (tests/test_task2_ui.py).
"""
import pytest

from liquidity_lens.app import view_logic


@pytest.fixture(autouse=True)
def _trade_value_filter_off(monkeypatch):
    monkeypatch.setattr(view_logic, "DEFAULT_MIN_TRADE_VALUE_TY", 0.0)
