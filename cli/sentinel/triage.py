"""task-triage — pick the Ralph tier a task should start at.

The input is the task text, its test command and the files that the task edits.
The output is JSON {category, verifiable, ctx_need, entry_tier, reason}.

Rules (conservative):
  * no test command        -> entry_tier = null: the ladder escalates on a failed
                              check, so we cannot route a task without one.
  * files and lines within the `triage.small` limits -> triage.small_tier
  * anything bigger        -> triage.large_tier
The output reports the tev1-router category, but the category does not move the tier.
Tier names, limits and the router URL come from the `triage` block of
ralph-tiers.json; this code names none of them.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROUTER_TIMEOUT_SEC = 10  # local LAN service; one forward pass takes well under 1 s


def find_tiers_file(explicit: str | None, project_root: Path) -> Path | None:
    """Explicit path, else the project's ralph-tiers.json, else the installed template."""
    candidates = (
        [Path(explicit)]
        if explicit
        else [project_root / "ralph-tiers.json", Path.home() / ".dev-kid" / "ralph-tiers.json"]
    )
    for p in candidates:
        if p.is_file():
            return p
    return None


def load_triage_config(tiers_path: Path) -> dict:
    data = json.loads(tiers_path.read_text())
    cfg = data.get("triage")
    if not isinstance(cfg, dict):
        raise ValueError(f"{tiers_path} has no 'triage' block")
    names = {t.get("name") for t in data.get("tiers", [])}
    for key in ("small_tier", "large_tier"):
        if cfg.get(key) not in names:
            raise ValueError(
                f"triage.{key}={cfg.get(key)!r} is not a tier in {tiers_path}"
            )
    small = cfg.get("small") or {}
    if not isinstance(small.get("max_files"), int) or not isinstance(small.get("max_lines"), int):
        raise ValueError("triage.small needs integer max_files and max_lines")
    return cfg


def measure_files(files: list[str], project_root: Path) -> dict:
    """Count files and their current lines. A file that does not exist yet counts 0 lines."""
    lines = 0
    missing = []
    for f in files:
        p = Path(f)
        p = p if p.is_absolute() else project_root / p
        try:
            with p.open("rb") as fh:
                lines += sum(1 for _ in fh)
        except FileNotFoundError:
            missing.append(f)
    return {"files": len(files), "lines": lines, "new_files": missing}


def ask_router(url: str, text: str) -> dict:
    """Category from tev1-router. Returns {label, confidence, act} or label 'unknown' with the error."""
    body = json.dumps({"prompt": text, "prev_assistant_tail": ""}).encode()
    req = urllib.request.Request(
        url.rstrip("/") + "/api/route",
        data=body,
        headers={"content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=ROUTER_TIMEOUT_SEC) as resp:
            cat = json.load(resp)["category"]
        return {
            "label": cat["label"],
            "confidence": cat["confidence"],
            "act": cat["act"],
        }
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError, OSError) as e:
        return {"label": "unknown", "confidence": None, "act": False, "error": str(e)}


def triage(
    text: str,
    test_cmd: str | None,
    files: list[str],
    cfg: dict,
    project_root: Path,
    use_router: bool = True,
) -> dict:
    category = (
        ask_router(cfg["router_url"], text)
        if use_router and cfg.get("router_url")
        else {"label": "unknown", "confidence": None, "act": False, "error": "router not used"}
    )
    size = measure_files(files, project_root)
    small = cfg["small"]
    is_small = size["files"] <= small["max_files"] and size["lines"] <= small["max_lines"]
    size["size"] = "small" if is_small else "large"
    verifiable = bool(test_cmd and test_cmd.strip())

    if not verifiable:
        entry, reason = None, "no test command: the ladder needs a check to escalate on"
    elif is_small:
        entry = cfg["small_tier"]
        reason = (
            f"{size['files']} file(s), {size['lines']} lines: within "
            f"{small['max_files']} files / {small['max_lines']} lines"
        )
    else:
        entry = cfg["large_tier"]
        reason = (
            f"{size['files']} file(s), {size['lines']} lines: over "
            f"{small['max_files']} files / {small['max_lines']} lines"
        )
    reason += f"; category {category['label']} (logged, does not move the tier)"

    return {
        "category": category,
        "verifiable": verifiable,
        "ctx_need": size,
        "entry_tier": entry,
        "reason": reason,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="task-triage", description="Pick the Ralph tier a task should start at."
    )
    ap.add_argument("text", help="task text (use - to read stdin)")
    ap.add_argument("-t", "--test", dest="test_cmd", help="test command that checks the task")
    ap.add_argument("-f", "--files", nargs="*", default=[], help="files the task will edit")
    ap.add_argument("--tiers", help="ralph-tiers.json (default: ./ralph-tiers.json, then ~/.dev-kid/)")
    ap.add_argument("--project-root", default=".", help="base for relative file paths")
    ap.add_argument("--no-router", action="store_true", help="skip the tev1-router call")
    args = ap.parse_args(argv)

    text = sys.stdin.read() if args.text == "-" else args.text
    root = Path(args.project_root).resolve()
    tiers = find_tiers_file(args.tiers, root)
    if tiers is None:
        print(json.dumps({"error": "no ralph-tiers.json found"}), file=sys.stderr)
        return 2
    try:
        cfg = load_triage_config(tiers)
    except ValueError as e:
        print(json.dumps({"error": str(e), "tiers_file": str(tiers)}), file=sys.stderr)
        return 2

    result = triage(text, args.test_cmd, args.files, cfg, root, use_router=not args.no_router)
    result["tiers_file"] = str(tiers)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
