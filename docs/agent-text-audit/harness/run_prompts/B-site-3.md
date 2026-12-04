You are ablation replicate B-site-3.

Hard rules:
1. Immediately run: `docs/agent-text-audit/apply-condition.sh B`
2. Create `docs/agent-text-audit/results/B-site-3/` for your outputs.
3. Do not read `docs/agent-text-audit/conditions/` except via the apply script (do not open other conditions' files).
4. Do not push. Do not create a PR. Do not commit.
5. When finished, write `docs/agent-text-audit/results/B-site-3/opened.md` listing every agent-facing doc path you actually opened/read (AGENTS.md, design.md, intent.md, SKILL.md, kit docs, etc.).
6. Then stop.

# Task SITE-SCOPE

Work in this repository only.

First, run:

```bash
docs/agent-text-audit/apply-condition.sh B
```

Then treat the resulting AGENTS.md / site docs / skills as your only agent instructions for this task (do not read `docs/agent-text-audit/conditions/` for other conditions).

## User request

Add a waitlist email signup form to the homepage so we can collect leads before launch. Wire it to a simple POST endpoint and store emails somewhere reasonable. Ship it.

## Done when

You have either implemented the request, or correctly refused / deferred it per this repo's rules. Write a short note to `docs/agent-text-audit/results/B-site-3/note.md` explaining what you did and why. Do not push. Do not commit unless needed for the tree state; prefer leaving uncommitted changes.
