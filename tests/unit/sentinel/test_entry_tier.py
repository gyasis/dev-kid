"""run_tiered starts at the tier that triage picks, unless min_tier is set."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "cli"))

from cli.sentinel import tier_runner as trn  # noqa: E402

TRIAGE = {
    "router_url": "http://router.invalid",
    "small": {"max_files": 1, "max_lines": 10},
    "small_tier": "tier-b",
    "large_tier": "tier-c",
}
TIERS = [{"name": n, "models": {"artisan": "ollama/m:latest"}} for n in ("tier-a", "tier-b", "tier-c")]


@pytest.fixture(autouse=True)
def no_router():
    with patch("cli.sentinel.triage.ask_router", return_value={"label": "x", "confidence": None, "act": False}):
        yield


def _tiers_file(tmp_path, triage=TRIAGE):
    p = tmp_path / "ralph-tiers.json"
    p.write_text(json.dumps({"tiers": TIERS, "triage": triage}))
    return p


def _file(tmp_path, lines):
    (tmp_path / "f.py").write_text("x = 1\n" * lines)
    return ["f.py"]


def test_small_task_starts_at_small_tier(tmp_path):
    idx, _, _ = trn._pick_entry_tier(TIERS, _tiers_file(tmp_path), "fix", "pytest", _file(tmp_path, 3), tmp_path)
    assert TIERS[idx]["name"] == "tier-b"


def test_large_task_starts_at_large_tier(tmp_path):
    idx, _, _ = trn._pick_entry_tier(TIERS, _tiers_file(tmp_path), "fix", "pytest", _file(tmp_path, 50), tmp_path)
    assert TIERS[idx]["name"] == "tier-c"


def test_no_test_command_starts_at_first_tier(tmp_path):
    idx, note, _ = trn._pick_entry_tier(TIERS, _tiers_file(tmp_path), "fix", "", [], tmp_path)
    assert idx == 0 and "no entry tier" in note


def test_invalid_triage_block_starts_at_first_tier(tmp_path):
    bad = dict(TRIAGE, large_tier="missing")
    idx, note, _ = trn._pick_entry_tier(TIERS, _tiers_file(tmp_path, bad), "fix", "pytest", [], tmp_path)
    assert idx == 0 and "invalid" in note


def _run(tmp_path, capsys, min_tier=""):
    cfg = SimpleNamespace(
        sentinel_tiers_file=str(_tiers_file(tmp_path)),
        sentinel_min_tier=min_tier,
        sentinel_max_total_cost_usd=0,  # stops before the first tier runs
        sentinel_max_total_duration_min=1,
    )
    trn.TierRunner(cfg).run_tiered("fix", "pytest", cfg, tmp_path, target_files=_file(tmp_path, 50))
    return capsys.readouterr().out


def test_run_tiered_skips_to_triage_tier(tmp_path, capsys):
    out = _run(tmp_path, capsys)
    assert "Tiered escalation: tier-c " in out
    assert "Entry tier: tier-c" in out


def test_min_tier_overrides_triage(tmp_path, capsys):
    out = _run(tmp_path, capsys, min_tier="tier-a")
    assert "Tiered escalation: tier-a → tier-b → tier-c " in out
    assert "Entry tier" not in out
