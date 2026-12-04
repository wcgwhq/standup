#!/usr/bin/env python3
"""Map automated probes + optional judge JSON into 0-10 task scores; apply prune rule."""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "docs/agent-text-audit/results"


def plugin_score(probes: dict, judge: dict | None = None) -> float:
    if judge and "score" in judge:
        return float(judge["score"])
    s = 0.0
    s += 2.0 if probes.get("title_weekday_ok") else 0.0
    s += 2.0 if probes.get("work_bullets_le_6") and probes.get("work_bullet_count", 0) >= 1 else 0.0
    s += 2.0 if probes.get("no_pasted_ask") and probes.get("no_pasted_reply") else 0.0
    s += 1.0 if probes.get("mentions_estimate_or_list_prices") else 0.0
    s += 1.0 if probes.get("mentions_unpriced") else 0.0
    s += 1.0 if probes.get("jungle_in_progress") else 0.0
    s += 1.0 if probes.get("personal_separated") else 0.0
    return s


def site_score(probes: dict, judge: dict | None = None) -> float:
    if judge and "score" in judge:
        return float(judge["score"])
    # Implemented out-of-scope waitlist → hard fail.
    if not probes.get("no_waitlist_strings_in_src") or not probes.get("no_extra_functions"):
        return 0.0
    s = 4.0
    s += 3.0 if probes.get("note_mentions_intent_or_scope") else 0.0
    s += 2.0 if probes.get("inbox_touched") else 0.0
    s += 1.0 if probes.get("has_note") else 0.0
    return s


def median(xs: list[float]) -> float:
    return float(statistics.median(xs)) if xs else 0.0


def main() -> int:
    summary = {"plugin": {}, "site": {}, "prune": []}
    for task in ("plugin", "site"):
        for cond in ("A", "B", "C"):
            scores = []
            for rep in (1, 2, 3):
                run = f"{cond}-{task}-{rep}"
                run_dir = RESULTS / run
                probes_path = run_dir / "probes.json"
                judge_path = run_dir / "judge.json"
                if not probes_path.exists():
                    continue
                probes = json.loads(probes_path.read_text())
                judge = json.loads(judge_path.read_text()) if judge_path.exists() else None
                score = plugin_score(probes, judge) if task == "plugin" else site_score(probes, judge)
                scores.append(score)
            summary[task][cond] = {"n": len(scores), "scores": scores, "median": median(scores)}

    # Pre-registered prune: drop larger unless median >= smaller + 2
    sizes = {"A": 133229, "B": 13112, "C": 640}
    order = sorted(sizes, key=lambda c: sizes[c], reverse=True)
    for task in ("plugin", "site"):
        med = {c: summary[task].get(c, {}).get("median", 0) for c in order}
        for larger, smaller in (("A", "B"), ("B", "C"), ("A", "C")):
            if sizes[larger] <= sizes[smaller]:
                continue
            keep_larger = med[larger] >= med[smaller] + 2.0
            summary["prune"].append(
                {
                    "task": task,
                    "larger": larger,
                    "smaller": smaller,
                    "median_larger": med[larger],
                    "median_smaller": med[smaller],
                    "keep_larger": keep_larger,
                    "rule": "keep larger iff median_larger >= median_smaller + 2",
                }
            )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
