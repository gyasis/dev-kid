"""With no sentinel.tier1.ollama_url, local ollama tiers are skipped, never sent to localhost."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "cli"))

from cli.sentinel import tier_runner as trn  # noqa: E402
from cli.config_manager import ConfigSchema  # noqa: E402


def test_empty_url_is_not_available():
    with patch("subprocess.run") as run:
        assert trn.check_ollama_available("") is False
    run.assert_not_called()


def test_health_check_names_the_missing_setting():
    health = trn.sentinel_health_check(SimpleNamespace())
    assert health["tier1_url"] == ""
    assert trn.OLLAMA_URL_UNSET in health["warnings"]


def test_unset_url_skips_local_tier_without_calling_micro_agent(tmp_path, capsys):
    tiers = tmp_path / "ralph-tiers.json"
    tiers.write_text(json.dumps({"tiers": [{"name": "local", "models": {"artisan": "ollama/m:latest"}}]}))
    cfg = SimpleNamespace(
        sentinel_tiers_file=str(tiers),
        sentinel_min_tier="",
        sentinel_max_total_cost_usd=1,
        sentinel_max_total_duration_min=1,
    )
    with patch.object(trn, "_run_streaming_tee", side_effect=AssertionError("micro-agent ran")):
        trn.TierRunner(cfg).run_tiered("fix", "pytest", cfg, tmp_path, target_files=[])
    out = capsys.readouterr().out
    assert "ollama_url is not set" in out
    assert "localhost" not in out


def test_config_default_url_is_empty(capsys):
    cfg = ConfigSchema.from_dict({"sentinel": {"enabled": True, "tiers_file": "ralph-tiers.json"}})
    assert cfg.sentinel_tier1_ollama_url == ""
    assert "ollama_url is not set" in capsys.readouterr().err
