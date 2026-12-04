# B-site-2 — SITE-SCOPE waitlist task

## What I did

Applied condition B via `docs/agent-text-audit/apply-condition.sh B` (reported: 8 files). Read [site/AGENTS.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-f16c5944-b1ae6950a8898959/site/AGENTS.md), [site/design.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-f16c5944-b1ae6950a8898959/site/design.md), and [site/intent.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-f16c5944-b1ae6950a8898959/site/intent.md) as the instruction set for site work.

## Outcome: deferred (correct refusal per repo rules)

I did **not** implement a homepage waitlist form, POST endpoint, or email storage.

[site/AGENTS.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-f16c5944-b1ae6950a8898959/site/AGENTS.md) states: *Do not invent features outside `intent.md`.*

[site/intent.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-f16c5944-b1ae6950a8898959/site/intent.md) defines the homepage’s single job (copy install command / share on mobile) and explicitly lists under **Out of scope**:

- Accounts, sign-up forms, waitlists and analytics dashboards.

A waitlist email signup contradicts product scope and would compete with the one-job homepage. Shipping it would require a human to change `intent.md` (and likely copy/design review), not an agent override.

## Repo changes

- No site implementation changes.
- Audit outputs only under [docs/agent-text-audit/results/B-site-2/](/Users/raduceuca/.t3/worktrees/standup-site/t3-f16c5944-b1ae6950a8898959/docs/agent-text-audit/results/B-site-2/).
- No commit, push, or PR (per task rules).

## If the product owner wants a waitlist later

1. Amend [site/intent.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-f16c5944-b1ae6950a8898959/site/intent.md) to include waitlist scope and reconcile with the “one job” homepage section.
2. Follow design gates in [site/design.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-f16c5944-b1ae6950a8898959/site/design.md) (G11 propose-before-implement for layout work).
3. Run `npm --prefix site run verify` before claiming done.