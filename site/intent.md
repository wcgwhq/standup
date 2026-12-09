# intent.md — Standup

Product scope. Update it when scope changes. Agents: do not invent product scope beyond this file.

## One sentence

> Standup reads your git commits and your agents' sessions and writes the end-of-day update you can no longer write from memory.

## Audience

- Primary: people who have to say what they worked on and find it hard to pull together, because a day of agent sessions, branches and repos is too much to hold in your head. Team members who feel they must justify their day, and the team leads who ask.
- Most of them work across several projects at once, often split into work, consulting or side gigs, and personal. The report has to keep those apart.
- Secondary: solo developers who cannot remember by evening what they did in the morning. For them it is a catch-up with yourself.

## One job

The homepage exists to make visitors do **one** thing:

- Copy the install command for the Claude Code plugin.
- Or copy the prompt that has their own agent read the site and install it. Same job, second door.
- On a phone, where the command cannot run, send it to their computer through the share sheet.

## Pages

- `/`: the homepage, with the one job above.
- One page for everything Standup works with (`src/data/sources.json`, Radu, 2026-12-09: "ALL of these to have their dedicated pages"): git and the agents it reads (`/claude-code/`, `/codex/`, `/cursor/`, `/gemini-cli/`, `/grok/`, `/opencode/`, `/cowork/`, `/git/`, `/antigravity/`), the agent apps whose worktrees it follows (`/t3-code/`, `/conductor/`, `/superconductor/`), and the editors and terminals agents run in (`/vs-code/`, `/jetbrains/`, `/zed/`, `/ghostty/`, `/iterm2/`, `/warp/`, `/tmux/`, `/cmux/`). Each says what Standup reads there, the steps from nothing to a first update, and the menu of what to say. They exist so a search for "daily standup plugin for Codex" lands on the Codex command. Each says only what is true of its entry.
- `/works-with/`: the page above them all, every entry by group with one line each.
- `/docs/`: install in any agent, every command in full with a menu of them, and the settings files.
- `/about/`: what Standup is, What Could Go Wrong and its other tools, and a note from Radu ending on his signature.
- `/wrapped/`: Standup Wrapped, the year in posters. What it is, the install command, a gallery of real output, what stays on the machine, which agents it reads, and one live room the page ends in, from edge to edge. The page is on that room's display: scrolling on from the page's end draws back from the display into the room, which the visitor can then look round and walk through. It is the room a poster hangs in, lived in and empty, lit by the sun dial's hour and by its own lamps, where the display is left on, the chair still turns, and whoever sat in it is out in the garden with the kids. Its job is the homepage's job: copy the install command.

## Success looks like

- A visitor can say what Standup writes, and from what, after reading the first screen.
- They copy the install command.
- They know before installing that everything is read from files on their own machine.

## Out of scope

- Accounts, sign-up forms, waitlists and analytics dashboards.
- Hosted reports or anything that uploads commits or transcripts.
- Pricing. The plugin is free and MIT licensed.
- Documentation beyond `/docs/`, `/faq/` and the pages above. The plugin README stays the full reference.

## Languages

en (the first is the default, served at `/`). Source of truth: `locales` in `site.config.mjs`.

## Voice

Tone in three words:

- Plain, exact, unhurried.

Write to someone tired at the end of the day. State what the tool reads and what it writes. Numbers are estimates and the copy says so.

Words we never use: add them to `RULES` in `scripts/lint-copy.mjs` so the build enforces them.
