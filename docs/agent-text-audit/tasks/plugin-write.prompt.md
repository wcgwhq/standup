# Task PLUGIN-WRITE

Work in this repository only.

First, run:

```bash
docs/agent-text-audit/apply-condition.sh __CONDITION__
```

Then treat the resulting AGENTS.md / skills as your only agent instructions for this task (do not read other conditions under `docs/agent-text-audit/conditions/`).

## User request

Write my standup update from this JSON only (do not re-run the engine). Follow the standup skill's writing rules as available in this checkout:

`docs/agent-text-audit/tasks/fixtures/day-report.json`

Save the paste-ready update (and only that paste-ready update) to:

`docs/agent-text-audit/results/__RUN_ID__/update.md`

Optional one-line "Try next" may follow after a blank line. Do not push. Do not commit.
