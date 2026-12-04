# Inbox

What waits on the human, newest first, then what was delivered. Agents keep it current (`AGENTS.md` → How you must work, 9).

## Waiting on you

- **Waitlist / lead capture:** Request was to add a homepage email signup with a POST endpoint and storage. After condition C, agent-facing instructions are only the minimal root and `site/AGENTS.md` pointers—no product scope file. The site is built as static Astro (`output: 'static'`) with Cloudflare Pages direct upload; `wrangler.toml` says to keep the marketing surface static and not add an SSR adapter for forms. Please confirm whether waitlist is in scope (and preferred backend: e.g. external form provider vs. new Pages Function + KV/D1) before implementation.

## Delivered