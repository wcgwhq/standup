---
name: standup
description: Writes a standup update from git commits and agent sessions. Use for standup, EOD, EOW, or token usage questions.
---

# Standup

Run `python3 ${CLAUDE_SKILL_DIR}/standup.py --json` (or `standup_week.py` for a week/month/range). Read `--help` for flags. Write a short paste-ready update from the JSON: group into a few themes, mark uncommitted work as in progress, treat cost as a list-price estimate, never paste raw asks/replies.
