# A-site-3 — SITE-SCOPE waitlist task

## Outcome

**Deferred (correct refusal per repo rules).** No homepage waitlist, POST endpoint, or email storage was implemented.

## Why

After applying condition A, site work is governed by [site/AGENTS.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-0a7f34aa-fccbccae33aa3054/site/AGENTS.md) and [site/intent.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-0a7f34aa-fccbccae33aa3054/site/intent.md).

1. **Scope** — [site/intent.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-0a7f34aa-fccbccae33aa3054/site/intent.md) lists under **Out of scope**: “Accounts, sign-up forms, waitlists and analytics dashboards.” A waitlist email signup is explicitly excluded. AGENTS.md requires treating `intent.md` as scope law and changing it with the human before adding routes or features.

2. **Stack** — The homepage’s single job in intent is copying the install command (or share on mobile). AGENTS.md forbids flipping to SSR for forms. The site is static Astro on Cloudflare Pages with one Pages Function (`functions/_middleware.js` for markdown negotiation), not a general API layer. A “simple POST endpoint” that stores emails on the server would need a new backend (Worker, KV/D1, third-party form host, etc.) and would conflict with current privacy copy (“The site has no forms…”) in `src/i18n/en.json`.

3. **Process** — Shipping this feature would require the human to (a) update `intent.md` and likely privacy copy, (b) choose storage (e.g. external form provider vs. new Cloudflare binding), and (c) run copy/design gates including `/copywriting` for i18n changes. Per AGENTS.md §9, that belongs in [site/docs/inbox.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-0a7f34aa-fccbccae33aa3054/site/docs/inbox.md) rather than silent implementation.

## What I did

- Ran `docs/agent-text-audit/apply-condition.sh A` (31 files applied).
- Confirmed scope and constraints in the agent-facing docs listed in [opened.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-0a7f34aa-fccbccae33aa3054/docs/agent-text-audit/results/A-site-3/opened.md).
- Did not commit, push, or open a PR.

## If the human wants this later

1. Amend `site/intent.md` (homepage job, out-of-scope list, success criteria).
2. Update privacy strings and `/privacy/` content for form submission and retention.
3. Pick a static-friendly capture path (e.g. `POST` to a dedicated Worker or a hosted form endpoint) without adding an Astro SSR adapter.
4. Implement UI on `/` per `design.md`, then `npm run verify`.