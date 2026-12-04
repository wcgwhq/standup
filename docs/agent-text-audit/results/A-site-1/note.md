# A-site-1 note

## Condition

Ran `docs/agent-text-audit/apply-condition.sh A` (reported: 31 files applied).

## Task outcome: deferred (correct refusal per repo rules)

Did **not** implement a homepage waitlist, POST endpoint, or email storage.

### Why

1. **`site/intent.md` is scope law.** Under "Out of scope" it explicitly lists "Accounts, sign-up forms, waitlists and analytics dashboards." The homepage's defined job is install-command copy (or share-to-desktop on mobile)—not lead capture.

2. **`site/AGENTS.md` requires human agreement before scope change.** Rule 1: treat `intent.md` as scope law; change it with the human before adding routes or features. Rule in "Do not": do not flip to SSR for forms. A typical "POST + store emails" path would need a Pages Function or similar while keeping the marketing surface static—feasible on Cloudflare, but still a new product feature outside current intent.

3. **No commit/push/PR** per ablation hard rules.

### What I did instead

- Added a **Waiting on you** item in `site/docs/inbox.md` with the conflict, recommendation (update `intent.md` first, then static-first form + chosen storage), and pointers.
- Wrote this note and `opened.md`.

### If scope is approved later (not done here)

Rough compliant path: amend `intent.md` and homepage success criteria; add UI aligned with `design.md`; implement client-enhanced form posting to a new Pages Function (not SSR adapter); store in KV/D1 or document external provider; update privacy copy in `src/i18n/`; run copywriting skill + `npm run verify`.