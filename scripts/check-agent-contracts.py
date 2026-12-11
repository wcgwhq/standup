#!/usr/bin/env python3
"""Mechanical contracts that used to live as agent-facing prose.

Run from the repository root. Exit 0 when every check passes.
Python 3.9+, stdlib only (same bar as the plugin engine).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
errors: list[str] = []


def fail(msg: str) -> None:
    errors.append(msg)


def load_json(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def check_versions() -> None:
    files = [
        "plugin/plugin.json",
        "plugin/.claude-plugin/plugin.json",
        "plugin/.cursor-plugin/plugin.json",
        "gemini-extension.json",
    ]
    versions = {f: load_json(f)["version"] for f in files}
    if len(set(versions.values())) != 1:
        fail(f"version mismatch: {versions}")


def check_voices() -> None:
    voices = sorted(p.stem for p in (ROOT / "plugin/skills/standup/voices").glob("*.md"))
    expected = ["corporate", "genz", "observational", "one-liner", "pirate"]
    if voices != expected:
        fail(f"built-in voices {voices} != {expected}")


def check_skill_defers_to_help() -> None:
    """Flags live in argparse. SKILL.md must not carry a Flags table cache."""
    skill = (ROOT / "plugin/skills/standup/SKILL.md").read_text(encoding="utf-8")
    if re.search(r"^## Flags\b", skill, re.M):
        fail("plugin/skills/standup/SKILL.md still has ## Flags; defer to standup.py --help")
    if re.search(r"^\| Flag \| Meaning \| Default \|", skill, re.M):
        fail("plugin/skills/standup/SKILL.md still has a Flag|Meaning|Default table")
    help_text = subprocess.check_output(
        [sys.executable, str(ROOT / "plugin/skills/standup/standup.py"), "--help"],
        text=True,
    )
    for flag in re.findall(r"^\s{2}(--[\w-]+)", help_text, re.M):
        if flag not in help_text:
            fail(f"argparse missing from --help: {flag}")


def check_day_report_schema() -> None:
    """Empty-window JSON keeps the keys the skill's writing rules name."""
    out = subprocess.check_output(
        [
            sys.executable,
            str(ROOT / "plugin/skills/standup/standup.py"),
            "--json",
            "--since",
            "2099-01-01",
            "--until",
            "2099-01-01",
        ],
        text=True,
        cwd=str(ROOT),
    )
    report = json.loads(out)
    # Keys the skill's writing rules name. (`asks` lands when Wrapped ships; not required yet.)
    required = {
        "unit",
        "window",
        "commits",
        "personal_commits",
        "tokens",
        "personal_tokens",
        "contributed",
        "sessions",
        "activity",
        "worked_on",
        "worked_on_trimmed",
    }
    missing = required - set(report)
    if missing:
        fail(f"day --json missing keys the skill names: {sorted(missing)}")
    token_keys = {"by_model", "totals", "cost_usd_estimate", "unpriced", "prices_as_of"}
    missing_tk = token_keys - set(report["tokens"])
    if missing_tk:
        fail(f"tokens missing keys: {sorted(missing_tk)}")


def check_agents_md_budget() -> None:
    """Always-loaded root instructions stay short; restates belong in checks."""
    size = (ROOT / "AGENTS.md").stat().st_size
    if size > 2500:
        fail(f"AGENTS.md is {size} bytes; keep it under 2500")


def check_icon_size() -> None:
    """awesome-codex-plugins turns down an icon over 50 KB."""
    interface = load_json("plugin/plugin.json")["extensions"]["com.openai"]["interface"]
    icon = ROOT / "plugin" / interface["composerIcon"]
    if icon.stat().st_size > 50 * 1024:
        fail(f"{icon.relative_to(ROOT)} is {icon.stat().st_size / 1024:.0f} KB; keep it under 50 KB")


def main() -> int:
    check_versions()
    check_voices()
    check_skill_defers_to_help()
    check_day_report_schema()
    check_agents_md_budget()
    check_icon_size()
    if errors:
        print("check-agent-contracts: FAIL")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("check-agent-contracts: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
