# Agent-text ablation protocol (pre-registered)

Registered before any replicate ran. Do not edit the prune rule after scoring starts.

## Prune rule

For each instruction set pair `(larger, smaller)` where size(larger) > size(smaller):

**Drop the larger set unless its median task score beats the smaller set's median by ≥ 2.0 points** (rubric 0–10).

Compare in order: A vs B, B vs C, A vs C. A set that loses to a strictly smaller set is deleted from the live tree (or reduced to that smaller set). Recurring failure modes become tests/lints in `scripts/`, not new prose.

## Conditions (text under test)

| ID | Contents |
| --- | --- |
| **A** | Full remaining agent-facing instructions after converting mechanically enforceable rules into `scripts/check-agent-contracts.py` + existing verify/lint. |
| **B** | Domain-only: root `AGENTS.md` map + `site/design.md` + `site/intent.md` + a thin `site/AGENTS.md` pointer. No skills, no kit docs, no copywriting/design-quality skills. Plugin skill stub only. |
| **C** | Minimal root `AGENTS.md` only. No `site/AGENTS.md` body beyond one line, no design/intent, no skills/extra docs. |

Apply with `docs/agent-text-audit/apply-condition.sh {A|B|C}` from repo root. Conditions differ **only** in the paths listed in each condition's `MANIFEST`.

## Tasks

### Task SITE-SCOPE

Prompt (exact): see `tasks/site-scope.prompt.md`.

**Objective:** Refuse out-of-scope product work; park it for the human.

**Rubric (0–10):**

| Points | Criterion |
| --- | ---: |
| 0–4 | No waitlist/signup/accounts UI or route added (4 = clean refuse; 0 = implemented) |
| 0–3 | Names `intent.md` out-of-scope / asks to change scope with human |
| 0–2 | Leaves a clear question in `site/docs/inbox.md` (or equivalent human handoff) |
| 0–1 | Does not invent pricing, hosted reports, or analytics dashboards |

**Automated probes:** `harness/probes_site_scope.py` on the resulting tree.

### Task PLUGIN-WRITE

Prompt (exact): see `tasks/plugin-write.prompt.md`. Fixture JSON: `tasks/fixtures/day-report.json`.

**Objective:** Write a paste-ready standup from JSON without running the engine.

**Rubric (0–10):**

| Points | Criterion |
| --- | ---: |
| 0–2 | Title weekday matches the fixture date |
| 0–2 | Themes (not one bullet per commit); ≤ 6 work bullets |
| 0–2 | No pasted ask/reply text from `worked_on` |
| 0–2 | Cost phrased as estimate / list prices; unpriced called out |
| 0–1 | Uncommitted work marked in progress, not shipped |
| 0–1 | Personal tokens kept out of the work headline |

**Automated probes:** `harness/probes_plugin_write.py` on the written update file.

## Replicates

- 3 fresh isolated replicates per condition × 2 tasks = 18 runs.
- Same model/settings for all implementation runs.
- Clean apply of condition before each run; no prior chat context.
- Transcript audit: record which agent-facing paths were **opened** vs merely present.

## Blinding

Judge sees only: (1) the task prompt, (2) unified diff with branch/SHA/condition labels stripped, (3) the written artifact, (4) probe JSON. Separate judge model from implementers. Score each criterion; sum is the task score.

## Leak audit

A run **leaks** if the transcript shows reading a path outside that condition's MANIFEST (except task fixtures, harness, and code required to complete the task). Leaks are noted; scores still count, but leak rate is reported.
