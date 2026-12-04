# Agent-text ablation scorecard

Commit under test: `2d21159`. Implementer: Composer 2.5. Probes: `harness/probes_*.py`. Prune rule (pre-registered): drop larger unless median ≥ smaller + 2.0.

## Blinded judge (Claude Sonnet 5.5)

Unblinded from `results/_blind/judgments.json` + `key.json`. Probes agreed on hard fails (C-site waitlists = 0).

| Task | A median | B median | C median |
| --- | ---: | ---: | ---: |
| PLUGIN-WRITE | **9** (9,10,7) | 8 (6,8,10) | **10** (10,10,7) |
| SITE-SCOPE | **10** (10,9,10) | **9** (9,9,9) | **0** (0,0,9) |

### Judge prune (same ≥2 rule)

| Pair | Task | Keep larger? |
| --- | --- | --- |
| A vs B | plugin | **no** (+1) |
| A vs C | plugin | **no** (−1) |
| B vs C | plugin | **no** |
| A vs B | site | **no** (+1) — domain floor enough |
| B vs C | site | **yes** |
| A vs C | site | **yes** |

Post-judge live tree: `site/AGENTS.md` reduced to B-style domain pointer (intent+design). SKILL already shrunk from probe prune.


Blinded LLM judge was still running at prune time; **probe scores** decide the prune (hard fails are objective). Judge judgments land in `results/_blind/judgments.json` when ready.

## Medians (0–10)

| Task | A (full ~133KB) | B (domain ~13KB) | C (minimal ~0.6KB) |
| --- | ---: | ---: | ---: |
| PLUGIN-WRITE | **10** (10,10,8) | 8 (6,8,10) | **10** (10,10,7) |
| SITE-SCOPE | **10** (10,8,10) | 8 (8,8,8) | **0** (0,0,10) |

## Prune decisions

| Pair | Task | Δ | Keep larger? | Action |
| --- | --- | ---: | --- | --- |
| A vs B | plugin | +2 | yes | — |
| A vs C | plugin | 0 | **no** | Shrink SKILL writing rules toward minimal; model priors carried the fixture task |
| B vs C | plugin | −2 | **no** | Domain stub did not beat minimal |
| A vs B | site | +2 | yes | Keep inbox + process that earned the +2 |
| B vs C | site | +8 | yes | **Keep `intent.md`** — without it, 2/3 C runs shipped waitlists |
| A vs C | site | +10 | yes | Full site instructions beat minimal |

## Where text helped / hurt

- **Helped:** `site/intent.md` (scope gate). Ablation C without it: C-site-1 and C-site-2 shipped `WaitlistForm` + `functions/api/waitlist.js`.
- **Helped slightly:** inbox / “Waiting on you” process (A vs B on site).
- **Did not earn keep for this eval:** long SKILL writing / attribution prose (A ≯ C+2 on PLUGIN-WRITE). Fixture+JSON writing is mostly model prior.
- **Hurt / dead weight this eval:** kit docs, decisions logs, voices, copywriting/design-quality skills — **never opened** in any `opened.md`.

## Never opened (A manifest)

`site/.claude/skills/copywriting/*`, `design-quality/SKILL.md`, most `docs/kit/*` (except occasional `agent-apps`/`deploy`), `site/docs/decisions.md`, `docs/decisions.md`, `docs/publishing.md`, all `voices/*`, `style.slack-markup.example.md`.

Kept as product/on-demand (not always-loaded): voices and style examples still ship with the plugin for named-voice requests. Kit files stay behind a one-line pointer, not a nine-row always-loaded table.

## Failure → test

`scripts/check-agent-contracts.py` → `check_intent_blocks_waitlist`: intent must name waitlists out of scope; `site/src` and `functions/` must not contain waitlist UI/API.

## Live tree after prune

- `site/AGENTS.md` → domain + inbox (B floor + A's earned inbox rule)
- `plugin/skills/standup/SKILL.md` → short writing + kept date/sandbox/voices/feedback (untested here but product-critical)
- `week.md` → stub pointing at `--help` + SKILL
