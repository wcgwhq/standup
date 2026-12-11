# AGENTS.md: Standup

Standup reads your git commits and your agents' sessions and writes the end-of-day update you can no longer write from memory. This repository is the plugin. The website, https://standup.wcgw.fun, is in another one.

## Where things are

| Path | What it is |
| --- | --- |
| `plugin/` | The product: one skill, `standup` (its instructions, and `week.md` for a week, a month or a range), the Python engine behind them, the writing voices, and the manifest each agent installs from. `plugin/README.md` is the reference. |
| `.claude-plugin/`, `.cursor-plugin/`, `gemini-extension.json`, `skills` | What agents look for at the root when they install by repository address. `skills` is a link to `plugin/skills`. |
| `docs/readme/` | The pictures in `README.md`. |
| `scripts/check-agent-contracts.py` | The checks CI runs. |
| `scripts/eval-year.py` | Wrapped and the yearly review for four made-up people: one project all year, seventy-two, no code, no folder. CI runs the counts. |

Installing copies the whole repository to the user's machine. Keep everything that is not the product out of it.

## How to work here

- There is no build: `python3 plugin/skills/standup/standup.py --check`. Python 3.9, stdlib only.
- Run `python3 scripts/check-agent-contracts.py` before a commit.
- After changing what the year says or what an agent is told about it (`standup_year.py`, `year.md`, the two tools), run `python3 scripts/eval-year.py --agent haiku`, and look at the posters it prints (`--keep DIR`).
- **The manifests are a public contract.** After touching one, also run `claude plugin validate .`, `claude plugin validate plugin`, `gemini extensions validate .` and `grok plugin validate plugin`.
- **A release** changes the version in the four manifests together. The website's build reads `main` here and wants a changelog entry for that version.
