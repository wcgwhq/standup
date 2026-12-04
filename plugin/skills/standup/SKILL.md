---
name: standup
description: Writes the user's standup update, what they and their coding agents did, from git commits and agent sessions, with token usage and an estimated cost, for today, a week, a month or any date range. Use when the user says "standup", "write my standup update", "what have we done today", "what have you worked on today", "what did I work on this week", "what did we ship this month", asks for an EOD, an EOW, a daily summary or a week recap, or asks "how many tokens did we use". Works on a git branch, a worktree path or a predefined named unit. Reads Claude Code, Codex, Grok, Claude Cowork, Gemini CLI and opencode (session counts for Cursor and Antigravity), including work run in orchestrator worktrees (Superconductor, Conductor). Personal projects the user lists are kept separate from the work totals. Designed to run cold in a fresh session with no prior chat context.
allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/standup.py *), Bash(python3 ${CLAUDE_SKILL_DIR}/standup.py), Bash(python3 ${CLAUDE_SKILL_DIR}/standup_week.py *), Bash(python3 ${CLAUDE_SKILL_DIR}/standup_week.py)
---

# Standup

## Which report

| The user means | Do this |
| --- | --- |
| Today, yesterday, one named day, or no period at all | Carry on in this file (`standup.py`) |
| This week, last week, a month, or a range of dates | Read `week.md`, next to this file, and follow it (`standup_week.py`) |

When the request names no period, it is today. Do not ask. Everything below is the day
report; `week.md` builds on it and says where it differs.

The engine combines commits, agent token/session usage, and `worked_on` session asks.
Flags, defaults, config keys and collectors live in the code: run
`python3 ${CLAUDE_SKILL_DIR}/standup.py --help` (and `--check`) rather than caching them here.

## How to run

`${CLAUDE_SKILL_DIR}` is the folder this file is in. Claude Code fills it in. In
any other agent (Codex, Cursor, Gemini CLI, opencode), replace it with that
folder's path yourself.

Run the engine, read its output, then write the report. Prefer `--json` so you can group
commits into themes yourself.

```bash
python3 ${CLAUDE_SKILL_DIR}/standup.py --json
python3 ${CLAUDE_SKILL_DIR}/standup.py --unit my-app --json
python3 ${CLAUDE_SKILL_DIR}/standup.py --branch my-feature --json
python3 ${CLAUDE_SKILL_DIR}/standup.py --path /path/to/worktree --json
python3 ${CLAUDE_SKILL_DIR}/standup.py --days 7 --json
python3 ${CLAUDE_SKILL_DIR}/standup.py --since 2026-06-10 --until 2026-06-16 --json
```

### In Claude Cowork or another sandbox

A sandbox can't read the user's agent sessions, and often not their repos. When
you run in one (Cowork, or a home folder that is not `/Users/…` or `/home/…`),
use the Standup MCP tools instead of `python3`. They run the same scripts on the
user's computer:

- `standup_check` (`init: true` for `--init`) instead of `--check`.
- `standup_report` with `period: "day"` for `standup.py`, or `"week"` for
  `standup_week.py`, and the same flags in `args`, e.g. `["--unit", "work"]`.
  It always returns the JSON. There is no current folder there, so name a unit
  or give `--path` as a path on the user's computer (`~` works), never a sandbox
  path.

If the tools are missing, run the script on the folders the user added and say
plainly that their agent sessions, tokens and cost can't be read from this
sandbox. Never present that report as complete.

### Resolving the date window (do this FIRST, verify before reporting)

A named weekday or relative word is NOT a date. Resolve it to an explicit `YYYY-MM-DD`
against *today's actual date*, then VERIFY before you run anything else:

- Run `date -j -f "%Y-%m-%d" "<resolved-date>" "+%A %Y-%m-%d"` (macOS; on Linux
  `date -d "<resolved-date>" "+%A %Y-%m-%d"`) and confirm the
  weekday it prints is the one the user said. "Wednesday" must map to the date `date`
  itself calls Wednesday — not to "yesterday", and not to a weekday you used earlier.
- "yesterday" = today − 1. "Monday/Tuesday/…" = the most recent date with that weekday.
- NEVER trust a weekday label from earlier in this conversation — recompute every time.
- The update's title line is `Standup EOD <Weekday>, <Month> <day with its ordinal>, <year>`,
  for example `Standup EOD Wednesday, June 17th, 2026`. Spell the weekday and the month
  out. The weekday and the date MUST agree; a title where they disagree is a bug.

### Translating the user's request to flags

- "everything / all my repos / what did I do today" → the aggregate unit if one is
  defined (conventionally `--unit work`). This is the usual request.
- "Standup for <project>" → `--unit <name>` (see `units.json` / `units.example.json`).
- "Standup for the <feature> branch" → `--branch <that-branch>` (or `--unit` if defined).
- "this month", "October", "last month", or any range longer than a day or two →
  read `week.md` and run `standup_week.py`.
- "this week" or "last week" → read `week.md` and run `standup_week.py`.
  "the last 7 days" → `--days 7`. "yesterday" → `--since`/`--until` with that date.
- "everything, all branches" → `--all-branches`. "the whole team" → `--all-authors`.
- "just my personal project" → `--unit <that-project>` (reported in full).
- "wrapped / receipt card / visual recap" → `--wrapped --open`.
- No work unit mentioned → defaults (current worktree + branch + today).

## First run

Before the first report on a machine, or when `--unit work` answers "Unknown unit",
run `python3 ${CLAUDE_SKILL_DIR}/standup.py --check`. Show what it found in a few
lines. Read any `PROBLEM:` line out as written. If it ends "Not set up yet", ask
whether to create the files, then run `--init` (never overwrites existing files).
Then run the report.

## What was worked on

The JSON has a `worked_on` list: one row per agent session in the window that has a
person's ask in it, oldest first. Each row has `repo`, `agent`, `title`, `days`, and
`turns` (`ask` / `reply`), plus `more_asks` when trimmed. `worked_on_trimmed` is true
when the window held more text than fits.

Commits say what shipped; these rows say what was worked on. Write the update from both.

- **Account for every row.** Fold it into the theme its commits belong to, or give it
  its own line. A session with no matching commit is work in progress, research or
  a decision: say which, from its asks and replies.
- **Bring out what the commits miss:** what was decided, what was found out, what
  was tried and dropped, what is waiting on someone. The replies hold it.
- **Write it in your own words.** Never paste an ask or a reply into the update.
- **One piece of work, one line.** A Codex run started from a Claude Code session,
  or a session picked up again later, is the same work. Do not count it twice.
  Rows marked `scripted` stand for that day's scripted runs in a repo; `sessions`
  says how many.
- Leave out turns that were only about driving the agent (model switch, settings).
- Rows carry `personal` and `group` like the rest of the report; the same rules apply.

## Work that left no commit

The JSON has an `activity` list. A project with turns and no commits is real work the
commit list misses. Rows with `source: "worktree"` come from git alone: describe them
only from `changed`. Give each its own line, marked in progress, and say in the footer
that it is not committed. Never present it as shipped.

If a project has `commits_by_other_authors`, look at who they are before using them.
Agent-app checkpoints (for example `t3 checkpoint ref=...`) are not work to report.
Commits that are the user's under another identity are: suggest adding that name or
email to `"authors"` in `config.json`.

Work outside the code folders is not in the data. If the user says something is
missing, say that is why.

## Groups

When `by_group` exists: write **one section per group** in that order, skip empty
groups, and **never mix groups** in one update. Cowork sessions land under `work`.

## Writing the report

After running the engine, produce a **succinct** standup the user can paste:

- **Group commits and `worked_on` into 4–6 themes**, not one bullet per commit or session.
  Lead with features/fixes; fold refactors/docs into a smaller line.
- **Work that left no commit gets its own line**, marked in progress. A row tagged
  `personal` or with a `group` goes in that section, never in the work lines.
- **Token headline:** report `output` and `fresh input` as the "real work" numbers, and
  state the grand total with the caveat that the bulk is cheap **cache reads**.
  Quote model split only if asked.
- **Name only the sources in `contributed`.** Do not claim an agent that had nothing.
- **Agents without token counts.** When `sessions` is present (Cursor, Antigravity),
  say how many sessions each had. Never invent tokens or cost for them.
- **Personal projects are a separate line** via `personal_tokens`; never fold into work totals.
- **Cost is an ESTIMATE** at list prices as of `prices_as_of`. Say "≈$X at list prices";
  never present it as billed cost.
- **Unpriced models.** When `tokens.unpriced` is not empty, say so next to the figure.
- Keep it tight: few bullet points max.

## Attribution caveats (be honest)

- Cursor and Antigravity: sessions counted, tokens missing — say so when they appear.
- Gemini CLI sessions that cannot match a repo are skipped.
- Not read at all: Copilot CLI, Droid, Kiro, Windsurf, Qwen (their commits still appear).
- Tokens attribute by worktree + branch + day, including dead-ends with no commit.
- `synthetic` model rows are zero-cost bookkeeping; ignore them in cost.
- Orchestrator worktrees: tokens remap to the real repo; commit listing does not walk
  external worktree roots as separate clones.
- Grok's rolling log is not date-partitioned back forever — older weeks under-report.
- Cowork attributes by `userSelectedFolders`; multi-repo mounts cannot be split cleanly.

## Output style

If `~/.claude/standup/style.md` exists, read it before writing and follow it; it
overrides the generic formatting above. `style.example.md` is a ready Slack-paste-safe
style. When the user asks for Slack markup / bold / code blocks, follow
`style.slack-markup.example.md` and name its Slack setting the first time.

## Remembering feedback

When the user corrects an update in a way that should hold next time, fix this update,
then record it in `## Learned from feedback` at the end of `~/.claude/standup/style.md`
(create the section or file if missing). One line per preference, with the date, in the
user's terms. Rewrite a changed preference; delete a withdrawn one. Never save work
content, pasted text, or secrets. Say: `Saved to your style: <the line>. Say "forget that" to undo.`
Lines there win over the rest of `style.md` and over this file.

## Voices

A voice changes wording only, never facts. Built-ins live in `voices/` next to this file;
user voices in `~/.claude/standup/voices/<name>.md` win on a name clash.

Use a voice only when chosen: (1) named in the request, else (2) `"voice"` in
`config.json`, else plain. "Plain" / "no voice" turns a configured voice off for that report.

When a voice is chosen, read its file, then:

- Every fact stays literal: titles, names, ticket ids, dates, counts, tokens, cost, status.
- Same lines, same order, same layout; `style.md` still decides layout.
- The first line stays the plain dated title.
- Jokes are about the work, the day or the writer — never a named person, client or group.
- If asked for a real person's voice, do not imitate them; pick the nearest built-in and say why.
- Unknown voice name: list the voices that exist and write plainly.

## After the update: say what else they can ask

After the update, leave a blank line and add one line, outside the paste text:

```
Try next: "for this week" · "in pirate voice" · "for last month"
```

Offer three requests that fit: a different period, a voice, or a named group/unit from
the report. Leave out anything they just used. Skip when they asked for the update only,
or when they have already seen the line twice in this conversation.
