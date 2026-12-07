---
name: standup
description: Writes the user's standup update, what they and their coding agents did, from git commits and agent sessions, with token usage and an estimated cost, for today, a week, a month or any date range. Use when the user says "standup", "write my standup update", "what have we done today", "what have you worked on today", "what did I work on this week", "what did we ship this month", asks for an EOD, an EOW, a daily summary or a week recap, or asks "how many tokens did we use". Works on a git branch, a worktree path or a predefined named unit. Reads Claude Code, Codex, Grok, Claude Cowork, Gemini CLI, opencode, Cursor and Antigravity, including work run in orchestrator worktrees (T3 Code, Superconductor, Conductor and others). Personal projects the user lists are kept separate from the work totals. Designed to run cold in a fresh session with no prior chat context.
argument-hint: "[today | yesterday | this week | last week | this month] [unit] [voice]"
allowed-tools: mcp__plugin_standup_standup__standup_report, mcp__plugin_standup_standup__standup_check, Bash(python3 ${CLAUDE_SKILL_DIR}/standup.py *), Bash(python3 ${CLAUDE_SKILL_DIR}/standup.py), Bash(python3 ${CLAUDE_SKILL_DIR}/standup_week.py *), Bash(python3 ${CLAUDE_SKILL_DIR}/standup_week.py)
---

# Standup

## Which report

| The user means | Do this |
| --- | --- |
| Today, yesterday, one named day, or no period at all | This file (`standup.py`) |
| This week, last week, a month, or a range of dates | Read `week.md` (`standup_week.py`) |

No period named → today. Do not ask. Flags and collectors: `standup.py --help` / `--check`.

Asked what Standup can do (or `help`) → five lines at most: the periods, their units from `~/.claude/standup/units.json`, the voices, and one example to try.

## How to run

Have the Standup MCP tool `standup_report`? Use it, not the scripts: `period` `day` (`week` for `week.md`), `args` the same flags, always with `--unit <name>`, or `--path` and the current folder when no unit fits. It reads the same data, and apps that show its report view draw it as cards. Its `settings` holds `style` (their `style.md`: follow it), `voice` (their default) and `own_voices`.

No tool: run the script. `${CLAUDE_SKILL_DIR}` is this folder. Prefer `--json`.

```bash
python3 ${CLAUDE_SKILL_DIR}/standup.py --json
python3 ${CLAUDE_SKILL_DIR}/standup.py --unit my-app --json
python3 ${CLAUDE_SKILL_DIR}/standup.py --since 2026-06-10 --until 2026-06-16 --json
```

Usual request "everything today" → `--unit work` when defined. Branch/project → `--branch` / `--unit`. "last 7 days" → `--days 7`. Week/month/range → `week.md`.

### Sandbox (Cowork etc.)

If home is not `/Users/…` or `/home/…`, the tools run on the user's machine: `--path`/`--unit` as real paths, `standup_check` for setup, feedback saved with `standup_remember`, not a file edit. If the tools are missing there, say sessions/tokens/cost cannot be read; never present that report as complete.

### Date window (verify before reporting)

Resolve weekdays to `YYYY-MM-DD`, then confirm with `date` (macOS `date -j -f "%Y-%m-%d" DATE "+%A %Y-%m-%d"`; Linux `date -d DATE "+%A %Y-%m-%d"`). Recompute every time. Title: `Standup EOD <Weekday>, <Month> <ordinal>, <year>` — weekday and date must agree.

### First run

`--check` when unset; `--init` only if the user agrees (never overwrites).

## Write the update

From commits + `worked_on` + `activity`: projects first, a few work items under each (not one bullet per commit). Own words only—never paste asks/replies. Uncommitted/`activity` work = in progress, not shipped. A commit's `agent` made it with you (`by_agent`: alone); `agent_prs` are pull requests agents opened elsewhere (cloud, a server): their work too. Personal/`group` stay in their sections. Token headline: output + fresh input, grand total mostly cache reads; name only `contributed`; sources in `estimated` are estimates. Cost ≈ list prices as of `prices_as_of`; call out `unpriced`. Follow `style.md` if it exists, else `style.example.md` (Slack markup → `style.slack-markup.example.md`).

## Voices and feedback

Voices in `voices/` (or `~/.claude/standup/voices/`) change wording only when named or set in `config.json`. Facts, order, and the dated title stay literal. Save lasting preferences under `## Learned from feedback` in `style.md`.

## After

If the report's `note` says the app shows the report view, call `standup_report` once more with the same `period` and `args` and `update` set to what you wrote, by voice (`{"plain": "…"}`). It reuses the report, so nothing is read again, and the cards show the update.

Numbers the update leaves out on purpose (a `style.md` rule): when the `note` says the app shows the report view, say nothing about them, not even that the cards show them. Elsewhere, at most one plain sentence, like `Left out of the update: 14 commits and about $301 of agent work at list prices.` Never cache reads, fresh input or call counts there.

One "Try next" line outside the paste, unless they asked for the update only.
