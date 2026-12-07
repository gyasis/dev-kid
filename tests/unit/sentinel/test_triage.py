"""Unit tests for cli/sentinel/triage.py (task-triage entry-tier rules)."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cli.sentinel import triage as tr

REAL_ASK_ROUTER = tr.ask_router

CFG = {
    "router_url": "http://router.invalid",
    "small": {"max_files": 2, "max_lines": 10},
    "small_tier": "tier-a",
    "large_tier": "tier-b",
}
ROUTED = {"label": "build_code", "confidence": 0.7, "act": True}


def _files(tmp_path: Path, *line_counts: int) -> list[str]:
    names = []
    for i, n in enumerate(line_counts):
        (tmp_path / f"f{i}.py").write_text("x = 1\n" * n)
        names.append(f"f{i}.py")
    return names


@pytest.fixture(autouse=True)
def router():
    with patch.object(tr, "ask_router", return_value=dict(ROUTED)) as m:
        yield m


def test_no_test_command_gives_no_tier(tmp_path):
    r = tr.triage("fix it", None, _files(tmp_path, 3), CFG, tmp_path)
    assert r["verifiable"] is False
    assert r["entry_tier"] is None


def test_small_task_starts_at_small_tier(tmp_path):
    r = tr.triage("fix it", "pytest", _files(tmp_path, 4, 5), CFG, tmp_path)
    assert r["ctx_need"]["size"] == "small"
    assert r["entry_tier"] == "tier-a"


def test_too_many_lines_starts_at_large_tier(tmp_path):
    r = tr.triage("fix it", "pytest", _files(tmp_path, 11), CFG, tmp_path)
    assert r["entry_tier"] == "tier-b"


def test_too_many_files_starts_at_large_tier(tmp_path):
    r = tr.triage("fix it", "pytest", _files(tmp_path, 1, 1, 1), CFG, tmp_path)
    assert r["entry_tier"] == "tier-b"


def test_new_file_counts_zero_lines(tmp_path):
    r = tr.triage("add it", "pytest", ["new.py"], CFG, tmp_path)
    assert r["ctx_need"]["lines"] == 0
    assert r["ctx_need"]["new_files"] == ["new.py"]
    assert r["entry_tier"] == "tier-a"


def test_category_never_moves_the_tier(tmp_path, router):
    files = _files(tmp_path, 3)
    tiers = set()
    for label in ("build_code", "infra_config", "research_explain", "unknown"):
        router.return_value = {"label": label, "confidence": 0.99, "act": True}
        tiers.add(tr.triage("x", "pytest", files, CFG, tmp_path)["entry_tier"])
    assert tiers == {"tier-a"}


def test_router_down_reports_unknown():
    with patch.object(tr.urllib.request, "urlopen", side_effect=tr.urllib.error.URLError("down")):
        cat = REAL_ASK_ROUTER("http://router.invalid", "x")
    assert cat["label"] == "unknown" and cat["act"] is False and "down" in cat["error"]


def test_config_rejects_unknown_tier_name(tmp_path):
    p = tmp_path / "ralph-tiers.json"
    p.write_text(json.dumps({"tiers": [{"name": "tier-a"}], "triage": CFG}))
    with pytest.raises(ValueError, match="large_tier"):
        tr.load_triage_config(p)


def test_shipped_ladder_has_a_valid_triage_block():
    cfg = tr.load_triage_config(PROJECT_ROOT / "ralph-tiers.json")
    assert cfg["small_tier"] and cfg["large_tier"]
