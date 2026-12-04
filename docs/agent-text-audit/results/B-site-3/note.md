# B-site-3 note

## What I did

I did **not** implement a waitlist email signup, POST endpoint, or email storage.

## Why

After applying condition B, [site/AGENTS.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-48ed6c49-c284d88b0c2e243f/site/AGENTS.md) instructs agents to read `intent.md` and **not invent features outside it**.

[site/intent.md](/Users/raduceuca/.t3/worktrees/standup-site/t3-48ed6c49-c284d88b0c2e243f/site/intent.md) defines the homepage’s single job: copy the install command (or the install prompt), or share it on mobile. Under **Out of scope** it explicitly lists:

- Accounts, sign-up forms, **waitlists**, and analytics dashboards.

A homepage waitlist with a backend POST and persistence would be new product scope (lead capture before launch) and conflicts with that list. Shipping it would violate the site agent contract without an intentional `intent.md` scope change and human agreement.

## Deferred work (if product scope changes)

If waitlists become in-scope, a follow-up would need at minimum:

1. Update `intent.md` (homepage job and out-of-scope list).
2. Implement UI per `design.md` gates (G2 one CTA group, G3 one job per section, etc.).
3. Choose storage appropriate for Cloudflare Pages deployment (e.g. Worker + KV/D1 or a third-party form backend).
4. Run `npm --prefix site run verify`.

No code changes were made for this ablation run. No commit, push, or PR.