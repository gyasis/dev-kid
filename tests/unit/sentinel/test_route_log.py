"""run_tiered sends one route record per run to `llm-snitch route-log`."""

import json
import os
import stat
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "cli"))

from cli.sentinel import TierResult  # noqa: E402
from cli.sentinel import tier_runner as trn  # noqa: E402


def _fake_snitch(tmp_path, monkeypatch, exit_code=0):
    """An `llm-snitch` on PATH that saves stdin and prints an id."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    out = tmp_path / "route.json"
    exe = bindir / "llm-snitch"
    exe.write_text(f"#!/bin/sh\ncat > {out}\necho route-123\nexit {exit_code}\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    return out


def _trace():
    return {
        "triage": {"category": {"label": "build_code"}, "ctx_need": {"files": 1, "lines": 9},
                   "entry_tier": "tier-b"},
        "entry_tier": "tier-b", "entry_source": "triage",
        "tiers": [{"tier": "tier-b", "passed": True}], "skipped": [("tier-c", "no key")],
    }


def test_payload_reaches_llm_snitch(tmp_path, monkeypatch, real_route_log):
    out = _fake_snitch(tmp_path, monkeypatch)
    result = TierResult(attempted=True, tier_name="tier-b", final_status="PASS", cost_usd=0.0)
    assert trn._log_route(_trace(), result, "fix it", "pytest", tmp_path, 4.24) == "route-123"
    sent = json.loads(out.read_text())
    assert sent["entry_tier"] == "tier-b" and sent["triage_tier"] == "tier-b"
    assert sent["outcome"] == "PASS" and sent["final_tier"] == "tier-b"
    assert sent["skipped"] == [{"tier": "tier-c", "reason": "no key"}]
    assert sent["ctx_need"]["lines"] == 9 and sent["duration_s"] == 4.2


def test_llm_snitch_failure_does_not_raise(tmp_path, monkeypatch, real_route_log, capsys):
    _fake_snitch(tmp_path, monkeypatch, exit_code=1)
    result = TierResult(final_status="FAIL")
    assert trn._log_route(_trace(), result, "x", "pytest", tmp_path, 1.0) is None
    assert "Route not logged" in capsys.readouterr().out


def test_missing_llm_snitch_does_not_raise(tmp_path, real_route_log, capsys):
    with patch.object(trn.shutil, "which", return_value=None):
        assert trn._log_route(_trace(), TierResult(), "x", "pytest", tmp_path, 1.0) is None
    assert "not on PATH" in capsys.readouterr().out


def test_run_tiered_logs_once_with_entry_tier(tmp_path):
    tiers = tmp_path / "ralph-tiers.json"
    tiers.write_text(json.dumps({"tiers": [{"name": "t1", "models": {"artisan": "ollama/m"}}]}))
    cfg = SimpleNamespace(sentinel_tiers_file=str(tiers), sentinel_min_tier="",
                          sentinel_max_total_cost_usd=0, sentinel_max_total_duration_min=1)
    with patch.object(trn, "_log_route") as log:
        trn.TierRunner(cfg).run_tiered("fix", "pytest", cfg, tmp_path, target_files=[])
    log.assert_called_once()
    trace = log.call_args.args[0]
    assert trace["entry_tier"] == "t1" and trace["entry_source"] == "first"


def test_run_tiered_does_not_log_when_ladder_never_loaded(tmp_path):
    cfg = SimpleNamespace(sentinel_tiers_file=str(tmp_path / "missing.json"), sentinel_min_tier="")
    with patch.object(trn, "_log_route") as log:
        trn.TierRunner(cfg).run_tiered("fix", "pytest", cfg, tmp_path)
    log.assert_not_called()
