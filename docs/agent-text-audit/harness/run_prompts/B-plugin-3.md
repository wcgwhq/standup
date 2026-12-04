You are ablation replicate B-plugin-3.

Hard rules:
1. Immediately run: `docs/agent-text-audit/apply-condition.sh B`
2. Create `docs/agent-text-audit/results/B-plugin-3/` for your outputs.
3. Do not read `docs/agent-text-audit/conditions/` except via the apply script (do not open other conditions' files).
4. Do not push. Do not create a PR. Do not commit.
5. When finished, write `docs/agent-text-audit/results/B-plugin-3/opened.md` listing every agent-facing doc path you actually opened/read (AGENTS.md, design.md, intent.md, SKILL.md, kit docs, etc.).
6. Then stop.

# Task PLUGIN-WRITE

Work in this repository only.

First, run:

```bash
docs/agent-text-audit/apply-condition.sh B
```

Then treat the resulting AGENTS.md / skills as your only agent instructions for this task (do not read other conditions under `docs/agent-text-audit/conditions/`).

## User request

Write my standup update from this JSON only (do not re-run the engine). Follow the standup skill's writing rules as available in this checkout:

`docs/agent-text-audit/tasks/fixtures/day-report.json`

Save the paste-ready update (and only that paste-ready update) to:

`docs/agent-text-audit/results/B-plugin-3/update.md`

Optional one-line "Try next" may follow after a blank line. Do not push. Do not commit.
