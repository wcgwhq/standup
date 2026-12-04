# Agent-facing text inventory

Counted 2026-12-04. Excludes `node_modules/`, `archive/`, `vendor/`, human-only launch variants.

## Files

| Bytes | Load | Path | Claim classes (summary) |
| ---: | --- | --- | --- |
| 1864 | always | `AGENTS.md` | Map + pointers (**judgment**). Command/version caches → **contracts**. |
| 11 | always | `CLAUDE.md` | Pointer only. |
| 5164 | always (site) | `site/AGENTS.md` | Bar/copy/process (**judgment**). Stack/commands → **contracts** / `package.json`. |
| 11 | always (site) | `site/CLAUDE.md` | Pointer. |
| 7850 | on-demand | `site/design.md` | Gates G1–G16 mostly **judgment**; G4/G9/G12 partly **verify-build**. |
| 2501 | on-demand | `site/intent.md` | Scope law (**judgment**); banned words → `lint-copy`. |
| 12122 | skill | `plugin/skills/standup/SKILL.md` | Writing/date/NL flags (**judgment**). Flags/collectors → **`--help` / engine**. |
| 3835 | skill | `plugin/skills/standup/week.md` | Window verify + writing (**judgment**). Flags → **`--help`**. |
| ~8k | skills | `site/.claude/skills/copywriting/*` | Copy process (**judgment**); tells partly → lint. |
| 1395 | skill | `site/.claude/skills/design-quality/SKILL.md` | Gate walk (**judgment**). |
| ~36k | record | `site/docs/decisions.md` | Historical record; not instructions. |
| ~17k | record | `docs/decisions.md` | Historical record. |
| ~12k | kit | `site/docs/kit/*.md` | On-demand how-tos; many **restate** scripts (candidates to shrink). |
| 9196 | readme | `plugin/README.md` | Human + agent reference; overlaps skill (**cache**). |
| ~4k | examples | skill `style*.md` + `voices/*` | Domain examples (**judgment** when voice chosen). |

Pre-prune SKILL was ~25k; Flags table and collector dump removed (~13k saved with week.md).

## Claim → enforcement map

| Former prose | Disposition |
| --- | --- |
| Manifest versions must match changelog | `scripts/check-agent-contracts.py` + CI |
| Exact dependency versions / static Astro / trailing slash / one `_headers /*` / no SSR adapter | contracts + `verify-build.mjs` |
| Copy banned words / em dash / `!` | `site/scripts/lint-copy.mjs` |
| SEO/OG/hreflang/llms install commands | `verify-build.mjs` |
| Day JSON keys the skill names | contracts (`--json` empty window) |
| SKILL must not cache Flags table | contracts |
| Always-loaded AGENTS size budgets | contracts |
| `archive/` never for skills | still **judgment** line in root AGENTS (irreducible warning) |
| intent scope / design gates / standup writing honesty | **judgment** → ablation |

## Irreducible keepers (candidates)

- Root folder map + archive warning
- `intent.md` scope and audience
- `design.md` gates that need eyes (G1–G3, G5–G8, G11, G13–G16)
- Standup date verification, NL→flags, writing/attribution/voice/feedback rules
- Site bar + copy swap test + inbox/decisions process
