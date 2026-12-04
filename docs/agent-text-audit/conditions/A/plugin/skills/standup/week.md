# Standup: a week, a month or a range

The second half of the standup skill; `SKILL.md` sends you here when the request covers
more than a day or two. Same engine as the day report (`standup.py`); flags and
defaults live in `standup_week.py --help`.

## How to run

`${CLAUDE_SKILL_DIR}` is the folder this file is in. Claude Code fills it in. In
any other agent, replace it with that folder's path yourself.

The week window is computed **deterministically by the script** from the real
system date — you do NOT do date math. Run the engine, read its output, then
write the recap. Prefer `--json`.

```bash
python3 ${CLAUDE_SKILL_DIR}/standup_week.py --json
python3 ${CLAUDE_SKILL_DIR}/standup_week.py --unit my-app --json
python3 ${CLAUDE_SKILL_DIR}/standup_week.py --unit my-app --week-offset -1 --json
python3 ${CLAUDE_SKILL_DIR}/standup_week.py --branch my-feature --json
python3 ${CLAUDE_SKILL_DIR}/standup_week.py --path /path/to/worktree --json
```

### Verify the window before reporting

You don't compute the window, but you DO confirm the script chose the week the
user meant. The header prints both the ISO week number and the Mon -> Sun dates
(e.g. `STANDUP (week 25, 2026)` / `window: 2026-06-15 -> 2026-06-21`):

- "this week" / "the week" / no qualifier → `--week-offset 0` (default).
- "last week" / "previous week" → `--week-offset -1`. Two weeks ago → `-2`, etc.
- A specific past week the user names by date → pick the offset whose printed
  Monday matches, OR confirm against `date` as `SKILL.md` describes.
- The report header MUST state the Mon-Sun range; the recap is about THAT range.

### Translating the user's request to flags

- "everything / all my repos / the whole week" → `--unit work` when defined.
- "Standup for <project> this week" → `--unit <name>`.
- "This week on the <feature> branch" → `--branch` (or `--unit`).
- "last week" → `--week-offset -1`. "two weeks ago" → `--week-offset -2`.
- "everything, all branches" → `--all-branches`. "the whole team" → `--all-authors`.
- "just my personal project" → `--unit <that-project>`.
- No work unit mentioned → defaults.

### Month and range windows

| Flag | Window |
| --- | --- |
| `--month` | Current calendar month. `--month last` or `--month 2026-10` |
| `--since` / `--until` | Any range (`--until` defaults to today) |

A month or range lists only days with commits, under a heading per ISO week. JSON
`window` has `kind`, `label`, `days`, and `complete` (false while the window runs
past today: say "so far" in the title). For a month, write one line per theme across
the whole month, title it `<Month Year>`, and name weeks only where it helps.
Claude Code deletes transcripts after about 30 days, so a month older than that has
commits and few or no tokens: say so.

`worked_on` and `activity` follow `SKILL.md`. Over a month the text is trimmed
hardest; say so when `worked_on_trimmed` is true. First-run setup:
`python3 ${CLAUDE_SKILL_DIR}/standup.py --check` (this script has no `--check`).

## Writing the report

After running the engine, produce a **succinct weekly recap** the user can paste:

- **Group the week's commits and `worked_on` into 4–6 themes**, not one bullet per
  commit and not one bullet per day. The per-day breakdown is evidence, not format.
- Lead with headline outcomes; fold refactors/docs/chores into a smaller trailing line.
- Token headline, `contributed`, `unpriced`, personal line, and cost estimate: same
  rules as `SKILL.md`.
- Groups: one section per `by_group` entry; never mix groups.
- Keep it tight: few bullet points max.

## Style, voices, feedback, caveats

Follow `SKILL.md` for output style, Slack markup, remembering feedback, voices, and
attribution caveats. The week script is the same engine; Grok under-reporting on older
weeks is especially worth naming.
