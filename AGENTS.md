# AGENTS.md: Standup

Everything about Standup lives in this one repository.

**One sentence:** Standup reads your git commits and your agents' sessions and writes the end-of-day update you can no longer write from memory.

## Where things are

| Folder | What it is | Its rules |
| --- | --- | --- |
| `plugin/` | The product: one skill, `standup` (its instructions, and `week.md` for a week, a month or a range), the Python engine behind them, the writing voices, and the manifest each agent installs from. | `plugin/README.md` |
| `site/` | The website (Astro, deployed to Cloudflare Pages). | `site/AGENTS.md`, then `site/design.md` and `site/intent.md`. Read them before any site work; they are law there. |
| `docs/` | Research and records that belong to neither: the code review, the publishing steps, the marketplace notes. | |
| `archive/` | Old copies kept for reference. Never edit them, never load skills from them. | |

The repository root holds only what must be at a root: the marketplace manifests (`.claude-plugin/`, `.cursor-plugin/`, `gemini-extension.json`), the git hook, CI, and this file.

## How to work here

- **Site work** lives under `site/` (see `site/AGENTS.md`). Scripts are in `site/package.json`; `npm --prefix site run verify` is the gate.
- **Plugin** has no build: `python3 plugin/skills/standup/standup.py --check`. Python 3.9, stdlib only — CI and `scripts/check-agent-contracts.py` enforce it.
- **Site shows the plugin's real output.** When engine numbers or install commands change, update `site/src/data/sample-report.json` and `site/src/data/install.json` in the same change.
- **Root manifests are a public contract.** After touching one, run `scripts/check-agent-contracts.py` and the agent validators in `docs/publishing.md`.
- Record decisions: site → `site/docs/decisions.md`; otherwise → `docs/decisions.md`.
