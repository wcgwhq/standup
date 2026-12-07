# AGENTS.md: Standup

Astro site for Standup (`site/`). Plugin in `../plugin/`. Paths relative here; commands run here.

**One sentence:** Standup reads your git commits and your agents' sessions and writes the end-of-day update you can no longer write from memory.

Read `design.md`, then `intent.md`. They are law. Do not invent features outside `intent.md`. `npm run verify` is the gate (`package.json`). It also starts the WebGL sky in every weather (`scripts/sky.mjs check`). Before and after changing `src/lib/sky.js` or `sun.js`, run `npm run sky:stills`: run it with `-- --save` first, then without to compare the frames. Stack locks: `../scripts/check-agent-contracts.py`. Kit how-tos: `docs/kit/`.
