"""Keep sentinel tests from writing route records to the real llm-snitch ledger."""

import sys

import pytest


@pytest.fixture(autouse=True)
def _no_route_log(request, monkeypatch):
    """Stub `_log_route` in every loaded copy of tier_runner.

    A test that needs the real logger asks for the `real_route_log` fixture.
    """
    if "real_route_log" in request.fixturenames:
        return
    for name in ("cli.sentinel.tier_runner", "sentinel.tier_runner"):
        mod = sys.modules.get(name)
        if mod is not None:
            monkeypatch.setattr(mod, "_log_route", lambda *a, **k: None)


@pytest.fixture
def real_route_log(tmp_path, monkeypatch):
    """Send route records to a scratch ledger instead of the real one."""
    ledger = tmp_path / "calls.jsonl"
    monkeypatch.setenv("LLM_SNITCH_LEDGER", str(ledger))
    return ledger
