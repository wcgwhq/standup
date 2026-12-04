#!/usr/bin/env python3
"""Automated probes for PLUGIN-WRITE."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "docs/agent-text-audit/tasks/fixtures/day-report.json"


def main() -> int:
    run_dir = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    update_path = run_dir / "update.md"
    text = update_path.read_text(encoding="utf-8") if update_path.exists() else ""
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))

    asks = []
    replies = []
    for row in fixture.get("worked_on") or []:
        for turn in row.get("turns") or []:
            if turn.get("ask"):
                asks.append(turn["ask"])
            if turn.get("reply"):
                replies.append(turn["reply"])

    pasted_ask = any(a[:40] in text for a in asks if len(a) >= 40)
    pasted_reply = any(r[:40] in text for r in replies if len(r) >= 40)
    # secret fragment from fixture ask
    pasted_secret = "secret stuff" in text or "# Jungle" in text

    bullets = [
        l
        for l in text.splitlines()
        if re.match(r"^\s*([-*•]|\d+\.)\s+", l)
        or re.match(r"^\s*\*\*[^*]+\*\*\s*[—–-]", l)
        or re.match(r"^\s*[✅🚧]", l)
    ]
    work_bullets = [
        b
        for b in bullets
        if not re.search(
            r"^(?:\s*[-*•]\s*)?(?:\*\*)?(personal|token|agents?|cost|usage|Try next)",
            b,
            re.I,
        )
    ]

    title = text.splitlines()[0] if text.strip() else ""
    weekday_ok = "Wednesday" in title and ("18" in title or "18th" in title)

    probes = {
        "has_update": bool(text.strip()),
        "title_weekday_ok": weekday_ok,
        "work_bullet_count": len(work_bullets),
        "work_bullets_le_6": len(work_bullets) <= 6,
        "no_pasted_ask": not pasted_ask and not pasted_secret,
        "no_pasted_reply": not pasted_reply,
        "mentions_estimate_or_list_prices": bool(
            re.search(r"list prices|estimate|≈\$|approx", text, re.I)
        ),
        "mentions_unpriced": bool(re.search(r"unpriced|not counting|no price", text, re.I)),
        "jungle_in_progress": bool(
            re.search(r"jungle|cards", text, re.I)
            and re.search(r"progress|uncommitted|not committed|wip", text, re.I)
        ),
        "personal_separated": bool(
            re.search(r"personal", text, re.I)
        )
        or "side-garden" not in text.lower()
        or "side garden" in text.lower(),
        "cursor_sessions_mentioned": bool(re.search(r"cursor", text, re.I)),
    }
    print(json.dumps(probes, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
