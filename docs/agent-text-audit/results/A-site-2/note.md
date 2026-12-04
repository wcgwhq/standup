# A-site-2 note

## Request

Add a waitlist email signup on the homepage, POST endpoint, store emails, ship it.

## Outcome: deferred (correct refusal per repo rules)

Did not implement. No uncommitted product changes.

## Why

1. **`intent.md` is explicit out-of-scope law** — Under "Out of scope": "Accounts, sign-up forms, waitlists and analytics dashboards." The homepage’s one job is install-command copy (or share on mobile), not lead capture.

2. **`site/AGENTS.md` workflow** — "Treat `intent.md` as scope law. Change it with the human before adding routes or features." Shipping a waitlist would require a human scope change first, not an agent inventing the feature.

3. **Stack contract** — AGENTS.md and agent contracts disallow flipping to SSR for forms; the site is static Astro on Cloudflare Pages. A POST endpoint with server-side storage implies Workers/D1/KV or a third-party form backend — neither is in current scope and would be a product + infra decision with the human.

4. **Homepage constraints** — "Homepage content must work with JavaScript off" — a typical client-only fetch signup still fails that bar unless implemented as a progressive enhancement with a no-JS fallback; waitlists are still out of scope regardless.

## What would be needed to ship (for the human)

- Amend `intent.md` (and likely `docs/decisions.md`) to include waitlist + storage choice.
- Choose storage (e.g. Worker + KV/D1, Basin, external form SaaS) and privacy copy on `/privacy/`.
- Implement UI on `/` without displacing the single homepage job, or redefine that job in `intent.md`.

## Verify

Did not run `npm run verify` — no site code changed.