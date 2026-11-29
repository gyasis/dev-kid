"""Per-role `think` in ralph-tiers.json reaches the per-tier ralph.config.yaml."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "cli"))
from sentinel.tier_runner import _write_tier_config  # noqa: E402

REPO = Path(__file__).resolve().parents[3]


def _yaml(tmp_path, tier):
    path = _write_tier_config(tier, "http://gov.test/llm/ollama", tmp_path)
    return Path(path).read_text()


def test_think_written_per_role(tmp_path):
    tier = {
        "models": {"artisan": "ollama/a:latest", "critic": "ollama/a:latest"},
        "think": {"artisan": True, "critic": False},
    }
    out = _yaml(tmp_path, tier)
    artisan, critic = out.split("  critic:")
    assert "think: true" in artisan
    assert "think: false" in critic


def test_no_think_key_when_unset(tmp_path):
    out = _yaml(tmp_path, {"models": {"artisan": "ollama/a:latest"}})
    assert "think" not in out


def test_shipped_ladder_think_values_are_booleans():
    tiers = json.loads((REPO / "ralph-tiers.json").read_text())["tiers"]
    for tier in tiers:
        for role, value in (tier.get("think") or {}).items():
            assert role in tier["models"], (tier["name"], role)
            assert isinstance(value, bool), (tier["name"], role)
