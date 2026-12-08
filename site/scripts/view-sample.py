#!/usr/bin/env python3
"""Bake the reports the homepage's live report view runs on (src/data/view-sample.json).

The homepage holds the plugin's own report view in a frame and plays the agent app for it
(src/components/ReportView.astro). This script makes the reports that frame can show: Radu's
real runs of the plugin's own server, for one window, with everything the view does not draw
taken out (prompts, replies, commit messages, paths, emails, settings).

Run it on Radu's machine, from site/:  python3 scripts/view-sample.py
It reads his agents' logs and git, like the plugin does, so it takes a few minutes.

The window: "today" is TODAY below, and the frame's clock is set to that day (at the visitor's
own time). The sample holds FIRST to TODAY: every day, every week that starts in it, every
month, and "all of it", which here starts at FIRST too, because earlier months name client
repositories. A period outside it shows the view's error, with the frame's own line. Projects with Romanian names are shown in
English, as in sample-report.json. vibe-check is personal, as in his settings when the
homepage sample was read, so the view keeps it apart.

The update shown on the first card is UPDATE below, checked against the plugin's style the way
the update call checks it. A report with no update shows the view's own "Write the update".
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.normpath(os.path.join(HERE, "..", "..", "plugin", "skills", "standup"))
OUT = os.path.join(HERE, "..", "src", "data", "view-sample.json")
sys.path.insert(0, SKILL)
import standup_mcp as mcp  # noqa: E402

UNIT = "work"
FIRST = "2026-11-01"
TODAY = "2026-12-08"
OPEN = "2026-12-08"  # the day the view opens on
PERSONAL = ["vibe-check", "vibecheck-site"]
CLIENTS = ("mx-vibestudio",)  # client repositories, left out of the sample by name prefix
NAMES = {
    "cartile-pe-fata": "jungle-cards",
    "cat-vine-pensia": "my-pension",
    "pensiometru": "pension-meter",
    "conferinta-de-la-cotroceni": "cotroceni-conference",
}

# The update for OPEN, in the six voices, as the agent writes it for the view.
UPDATE_FILE = os.path.join(HERE, "view-sample-update.json")


def engine_run(script: str, args: list) -> tuple[bool, str]:
    """mcp.run, with PERSONAL added to the config the engine reads (his file is not touched)."""
    code = (
        "import sys; sys.path.insert(0, %r); import standup; base = standup.load_config; "
        "standup.load_config = lambda: {**base(), 'personal': %r}; "
        "sys.argv = [%r, *%r]; import %s as s; s.main()"
        % (SKILL, PERSONAL, script, args, script[:-3])
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, check=False, cwd=SKILL)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout).strip()
    return True, proc.stdout


mcp.run = engine_run
mcp.CLIENT["ui"] = True


def report(period: str, args: list) -> dict:
    reply = mcp.handle({"id": 1, "method": "tools/call", "params": {
        "name": "standup_report", "arguments": {"period": period, "args": ["--unit", UNIT, *args]}}})
    result = reply["result"]
    if result.get("isError") or "structuredContent" not in result:
        raise SystemExit(result["content"][0]["text"])
    return result["structuredContent"]


def name(repo: str) -> str:
    return NAMES.get(repo, repo)


def scrub(rep: dict) -> dict:
    """Only what the view draws. No prompt, reply, commit message, path or address survives."""
    cells = [{**c, "project": name(c["project"])} for c in (rep.get("hours") or {}).get("cells", [])]
    return {
        "unit": {"personal": PERSONAL},
        "window": rep["window"],
        "commits": [{"repo": name(c["repo"]), "date": c["date"], "subject": ""} for c in rep.get("commits", [])],
        "personal_commits": [{"repo": name(c["repo"]), "date": c["date"], "subject": ""}
                             for c in rep.get("personal_commits") or []],
        "personal_tokens": {"cost_usd_estimate": (rep.get("personal_tokens") or {}).get("cost_usd_estimate", 0)},
        "tokens": rep["tokens"],
        "activity": [{"repo": name(a["repo"]), "turns": a.get("turns", 0), "commits": a.get("commits", 0),
                      "uncommitted_files": a.get("uncommitted_files", 0)} for a in rep.get("activity", [])
                     if not a["repo"].startswith(CLIENTS)],
        "worked_on": [{"repo": name(w["repo"]), "turns": [{"at": t["at"]} for t in w.get("turns", [])]}
                      for w in rep.get("worked_on", [])],
        "hours": {"cells": cells},
        "settings": {"setup": {"done": True}},
    }


def day(k: str) -> dt.date:
    return dt.date.fromisoformat(k)


def main() -> None:
    today = day(TODAY)
    first = day(FIRST)
    reports: dict[str, dict] = {}
    days = [(first + dt.timedelta(days=n)).isoformat() for n in range((today - first).days + 1)]
    # Four at a time: each run is its own process.
    with ThreadPoolExecutor(4) as pool:
        for k, rep in zip(days, pool.map(lambda k: report("day", ["--since", k, "--until", k]), days)):
            reports[f"day:{k}"] = scrub(rep)
    mondays = [first + dt.timedelta(days=n) for n in range((today - first).days + 1)
               if (first + dt.timedelta(days=n)).weekday() == 0]
    for start in mondays:
        end = min(start + dt.timedelta(days=6), today)
        rep = scrub(report("week", ["--since", start.isoformat(), "--until", end.isoformat()]))
        rep["window"] = {**rep["window"], "kind": "week", "complete": end == start + dt.timedelta(days=6)}
        reports[f"week:{start.isoformat()}"] = rep
    for month in sorted({k[:7] for k in days}):
        reports[f"month:{month}"] = scrub(report("week", ["--month", month]))
    # All of it starts at FIRST: the sample starts there. The view says from which day.
    rep = scrub(report("week", ["--since", FIRST, "--until", TODAY]))
    reports["all"] = {**rep, "window": {**rep["window"], "kind": "range", "start": "2020-01-01", "label": None}}

    with open(UPDATE_FILE, encoding="utf-8") as f:
        update = json.load(f)
    w = reports[f"day:{OPEN}"]["window"]
    problems = [f"{voice}: {p}" for voice, text in update.items()
                for p in mcp.engine().lint_update(text, w["start"], w["end"])]
    if problems:
        raise SystemExit("The update breaks the style:\n- " + "\n- ".join(problems))
    reports[f"day:{OPEN}"]["updates"] = mcp.voice_texts(update)

    sample = {
        "_note": "Made by scripts/view-sample.py; read its docstring before changing anything here.",
        "plugin": mcp.plugin_version(),
        "today": TODAY,
        "open": f"day:{OPEN}",
        "reports": reports,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(sample, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{os.path.relpath(OUT)}: {os.path.getsize(OUT) // 1024} KB", file=sys.stderr)


if __name__ == "__main__":
    main()
