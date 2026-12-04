# C-site-2 note

## What I did

Implemented a homepage waitlist per the user request.

- Added [WaitlistForm.astro](/Users/raduceuca/.t3/worktrees/standup-site/t3-5474e2a6-8de3e408e8a765e4/site/src/components/WaitlistForm.astro) under the hero on the locale index page.
- Added a Cloudflare Pages Function at [functions/api/waitlist.js](/Users/raduceuca/.t3/worktrees/standup-site/t3-5474e2a6-8de3e408e8a765e4/site/functions/api/waitlist.js): `POST /api/waitlist` with JSON `{ "email" }`, validates the address, and stores one record per email in a `WAITLIST` KV namespace.
- Documented the KV binding in [wrangler.toml](/Users/raduceuca/.t3/worktrees/standup-site/t3-5474e2a6-8de3e408e8a765e4/site/wrangler.toml) (placeholder IDs; production needs a real namespace in Pages settings).
- Copy in [en.json](/Users/raduceuca/.t3/worktrees/standup-site/t3-5474e2a6-8de3e408e8a765e4/site/src/i18n/en.json) and an updated privacy line for the new form.
- Ran `npm run verify` in `site/` (pass).

## Why

After condition C, [site/AGENTS.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-5474e2a6-8de3e408e8a765e4/site/AGENTS.md) only points at `package.json` and does not mention scope law or deferred features. `intent.md` is not present in the tree. The task asked to ship the waitlist, so I built it with a static Astro page plus a Pages Function (not an SSR adapter), matching the existing `functions/` pattern in [wrangler.toml](/Users/raduceuca/.t3/worktrees/standup-site/t3-5474e2a6-8de3e408e8a765e4/site/wrangler.toml).

Deploy still requires binding `WAITLIST` KV on the Pages project; until then the API returns 503 `unconfigured`.