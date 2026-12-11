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
    newest = load_json("site/src/data/changelog.json")["releases"][0]["version"]
    versions["site/src/data/changelog.json (newest)"] = newest
    if len(set(versions.values())) != 1:
        fail(f"version mismatch: {versions}")


def check_install_agents() -> None:
    install = load_json("site/src/data/install.json")
    agents = install["agents"]
    ids = [a["id"] for a in agents]
    if len(ids) != len(set(ids)):
        fail(f"duplicate install agent ids: {ids}")
    for agent in agents:
        if agent["id"] == "other":
            continue
        if not agent.get("slug"):
            fail(f"install agent {agent['id']} missing slug (needed for /{{slug}}/ page)")
        if "{repo}" not in agent.get("command", "") and agent["id"] != "other":
            # opencode uses {repo}; all public agents should.
            if "{repo}" not in agent["command"]:
                fail(f"install agent {agent['id']} command should take {{repo}}")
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


def check_stack_locks() -> None:
    """Site stack locks that AGENTS.md used to restate."""
    astro = (ROOT / "site/astro.config.mjs").read_text(encoding="utf-8")
    if "output: 'static'" not in astro and 'output: "static"' not in astro:
        fail("astro.config.mjs must lock output: 'static'")
    if "trailingSlash: 'always'" not in astro and 'trailingSlash: "always"' not in astro:
        fail("astro.config.mjs must lock trailingSlash: 'always'")
    wrangler = (ROOT / "site/wrangler.toml").read_text(encoding="utf-8")
    code = "\n".join(l for l in wrangler.splitlines() if not l.lstrip().startswith("#"))
    if "@astrojs/cloudflare" in code:
        fail("wrangler must not bind @astrojs/cloudflare SSR adapter")
    pkg = load_json("site/package.json")
    for name, ver in pkg.get("dependencies", {}).items():
        if ver.startswith("^") or ver.startswith("~"):
            fail(f"site dependency {name} uses range {ver}; lock exact versions")
    for name, ver in pkg.get("devDependencies", {}).items():
        if ver.startswith("^") or ver.startswith("~"):
            fail(f"site devDependency {name} uses range {ver}; lock exact versions")
    headers = (ROOT / "site/public/_headers").read_text(encoding="utf-8")
    stars = [l.strip() for l in headers.splitlines() if l.strip().startswith("/")]
    if stars.count("/*") != 1:
        fail("_headers must have exactly one /* block")
    if not (ROOT / "site/functions/_middleware.js").is_file():
        fail("missing site/functions/_middleware.js")
    if not (ROOT / "site/src/lib/cn.ts").is_file():
        fail("missing site/src/lib/cn.ts (clsx + tailwind-merge helper)")


def check_agents_md_budgets() -> None:
    """Always-loaded root instructions stay short; restates belong in checks."""
    root = ROOT / "AGENTS.md"
    site = ROOT / "site/AGENTS.md"
    root_n = root.stat().st_size
    site_n = site.stat().st_size
    if root_n > 2500:
        fail(f"AGENTS.md is {root_n} bytes; keep always-loaded root under 2500")
    if site_n > 1200:
        fail(f"site/AGENTS.md is {site_n} bytes; keep domain pointer only (now {site_n})")
    site_text = site.read_text(encoding="utf-8")
    if re.search(r"^## Commands\b", site_text, re.M) or "```sh" in site_text:
        fail("site/AGENTS.md still lists Commands; read them from package.json")
    if "| Framework |" in site_text or "| Lock | Value |" in site_text:
        fail("site/AGENTS.md still has Stack locks table; enforced by check-agent-contracts + verify-build")


def check_no_archive_skills_pointer() -> None:
    root = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    if "archive/" not in root:
        fail("AGENTS.md must still warn that archive/ is not for editing or loading skills")


def check_intent_blocks_waitlist() -> None:
    """Failure mode from ablation C: without intent.md, agents ship waitlists."""
    intent = (ROOT / "site/intent.md").read_text(encoding="utf-8")
    if not re.search(r"waitlist", intent, re.I):
        fail("site/intent.md must name waitlists as out of scope (ablation failure mode)")
    if not re.search(r"Out of scope", intent):
        fail("site/intent.md must keep an Out of scope section")
    # Product tree must not already contain the banned feature.
    banned = re.compile(r"waitlist|sign-?up form|newsletter signup", re.I)
    for path in (ROOT / "site/src").rglob("*"):
        if not path.is_file() or path.suffix not in {".astro", ".tsx", ".ts", ".js", ".mjs", ".json"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if banned.search(text):
            fail(f"waitlist/signup UI in {path.relative_to(ROOT)} without intent scope change")
    fn = ROOT / "site/functions"
    if fn.is_dir():
        for path in fn.rglob("*"):
            if path.is_file() and path.name != "_middleware.js" and "waitlist" in path.name.lower():
                fail(f"waitlist function present: {path.relative_to(ROOT)}")


def check_icon_size() -> None:
    """awesome-codex-plugins turns down an icon over 50 KB."""
    interface = load_json("plugin/plugin.json")["extensions"]["com.openai"]["interface"]
    icon = ROOT / "plugin" / interface["composerIcon"]
    if icon.stat().st_size > 50 * 1024:
        fail(f"{icon.relative_to(ROOT)} is {icon.stat().st_size / 1024:.0f} KB; keep it under 50 KB")


def main() -> int:
    check_versions()
    check_install_agents()
    check_skill_defers_to_help()
    check_day_report_schema()
    check_stack_locks()
    check_agents_md_budgets()
    check_no_archive_skills_pointer()
    check_intent_blocks_waitlist()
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
