#!/usr/bin/env python3
"""Standup as a local MCP server, for agents that run in a sandbox (Claude Cowork).

A sandboxed agent cannot read the user's agent sessions: Claude's own folders
are never shared into Cowork. This server is started by the Claude app on the
user's computer, runs standup.py there as the user, and hands back the same
report the script prints. The agent in the sandbox writes the update from it.

Four tools:
  standup_check    -> `standup.py --check`, plus where the server is running
  standup_report   -> `standup.py --json` (a day or a range) or
                      `standup_week.py --json` (a week or a month), plus the
                      user's style.md, default voice and own voices, which a
                      sandbox can't read
  standup_remember -> add or remove one line under "## Learned from feedback"
                      in style.md
  standup_setup    -> save the first-run answers (where the update is posted,
                      who reads it, the voice, which projects are personal) to
                      config.json; these two and --init are all that write

Two prompts, so a host can offer Standup in a menu: `standup` (period, unit
and voice, each with completions) and `setup`.

One interactive view (MCP Apps, `ui://standup/report.html`), put together
from app/ when a host asks for it: hosts that render MCP Apps show
standup_report's result as report cards (a poster, the update, an hour-by-hour
map and a receipt), and its nav asks this server for other periods.

Only a host that says at initialize that it shows MCP Apps gets the view's
data: the whole report as structuredContent, and a line telling the agent to
send the written update back for the view. Other hosts get the report as text,
without the hour-by-hour map, which only the view draws. (Claude Code gives its
agent structuredContent in place of the text, so sending it to a host with no
view would only cost the agent tokens.) The update call reuses the report it
follows instead of reading everything again, and answers the agent in a line.

For agents that can't show the view, `standup_mcp.py --view` opens the same
cards in a browser, served from this machine (see view()).

MCP over stdio: one JSON-RPC message per line. Python 3.9, no packages, no
network. It runs the scripts as they are, so the report is the same one a
terminal agent gets. Only the flags listed in FLAGS reach them: nothing that
writes a file outside ~/.claude/standup or opens a browser.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = {"day": "standup.py", "week": "standup_week.py"}

# The flags each script takes here, and whether a flag takes a value (True),
# none (False) or may take one (OPTIONAL). The same flags SKILL.md and week.md
# document; --wrapped, --open and --pricing are left out because they write or
# read files by path.
OPTIONAL = None
_SHARED = {"--unit": True, "--path": True, "--branch": True, "--author": True,
           "--since": True, "--until": True, "--all-branches": False,
           "--all-authors": False, "--no-codex": False, "--no-grok": False,
           "--no-cowork": False, "--skip": True}
FLAGS = {
    "day": {**_SHARED, "--days": True},
    "week": {**_SHARED, "--week-offset": True, "--month": OPTIONAL},
}

PROTOCOL = "2025-06-18"

APP_URI = "ui://standup/report.html"
APP_MIME = "text/html;profile=mcp-app"
APP_DIR = os.path.join(HERE, "app")
APP_FONTS = [  # (file, weight, extra descriptors)
    ("bricolage-grotesque-latin-standard-normal.woff2", "200 800", "font-stretch:75% 100%;unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD;"),
    ("bricolage-grotesque-latin-ext-wght-normal.woff2", "200 800", "unicode-range:U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF;"),
    ("jetbrains-mono-latin-400-normal.woff2", "400", ""),
    ("jetbrains-mono-latin-700-normal.woff2", "700", ""),
]
VOICES = ["plain", "pirate", "genz", "corporate", "oneliner", "observational"]

TOOLS = [
    {
        "name": "standup_check",
        "description": (
            "First run, or when a report looks empty: shows Standup's config, the "
            "code folders it found, which agents have data on this computer, and "
            "problems to fix. Set init to write the missing config files first. "
            "Runs on the user's computer, not in the sandbox."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "init": {"type": "boolean",
                         "description": "Write the missing config files in ~/.claude/standup, then check."},
            },
            "additionalProperties": False,
        },
        # init only adds missing files, so running it twice changes nothing.
        "annotations": {"title": "Standup check", "readOnlyHint": False, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "standup_report",
        "description": (
            "The data behind a standup update, read on the user's computer: commits, "
            "uncommitted work, what each agent session was about, tokens and "
            "estimated cost. Returns the report JSON that `standup.py --json` "
            "prints. period 'day' covers today, or --since/--until/--days; period "
            "'week' covers the current week, --week-offset, --month or "
            "--since/--until. Pass the same flags the standup skill documents in "
            "args, and always one of --unit <name> or --path <folder>, e.g. "
            "[\"--unit\", \"work\"]: there is no current folder here. A path is a "
            "path on the user's computer (~ works); a Cowork path under "
            "/sessions/.../mnt/ is mapped back when the match is unambiguous. "
            "In a week or month report, by_day holds each day's commit count; "
            "the commits themselves, with their dates, are in commits. "
            "settings holds style_base (the built-in style) and style (the user's "
            "style.md, which wins where they differ), their setup answers and "
            "default voice, and the text of their own voices. Once the update is "
            "written, call again with the same period and args and set update to "
            "the texts by voice (plain, pirate, genz, corporate, one-liner, "
            "observational): the server checks them against the style and says "
            "what to fix, and hosts that show the report view show them."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "period": {"type": "string", "enum": ["day", "week"],
                           "description": "'day' runs standup.py, 'week' runs standup_week.py. Default 'day'."},
                "args": {"type": "array", "items": {"type": "string"},
                         "description": "Flags for the script, as separate items."},
                "update": {"type": "object", "additionalProperties": {"type": "string"},
                           "description": "The written update by voice, for the report view, e.g. "
                                          "{\"plain\": \"...\", \"pirate\": \"...\"}."},
            },
            "additionalProperties": False,
        },
        # Hosts that render MCP Apps show the result in the report view. The
        # flat key is the spec's older form, kept for hosts that still read it.
        "_meta": {"ui": {"resourceUri": APP_URI}, "ui/resourceUri": APP_URI},
        # Read-only, so hosts can run it (and the view's period switches) without asking.
        "annotations": {"title": "Standup report", "readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "standup_remember",
        "description": (
            "Save how the user wants their updates written, for every later update: adds a "
            "dated line under '## Learned from feedback' in their style.md, or removes the "
            "line matching `forget`. Use it when the user corrects an update in a way that "
            "should hold next time, or says 'forget that'. One preference per call, in the "
            "user's terms. Never the content of the work, anything pasted, or a secret."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "add": {"type": "string", "description": "The preference, one line, e.g. 'Codex image runs are one line.'"},
                "replaces": {"type": "string", "description": "Text of an older line this one changes; that line is removed."},
                "forget": {"type": "string", "description": "Remove the one learned line containing this text. Several matches are refused and listed."},
            },
            "additionalProperties": False,
        },
        "annotations": {"title": "Remember a preference", "readOnlyHint": False,
                        "destructiveHint": True, "openWorldHint": False},
    },
    {
        "name": "standup_setup",
        "description": (
            "Save the user's first-run answers, for every later update: where they post "
            "it (sets the report view's copy key), who reads it (team or boss: no token "
            "or cost numbers; me: numbers welcome), their default voice, which projects "
            "are personal, and what to call a project. Only what the user chose; give "
            "only the answers they gave."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "paste_app": {"type": "string", "enum": ["slack", "teams", "gchat", "email", "whatsapp", "discord", "plain"]},
                "audience": {"type": "string", "enum": ["team", "boss", "me"]},
                "voice": {"type": "string", "description": "plain, pirate, genz, corporate, one-liner, observational, or one of theirs"},
                "personal_add": {"type": "array", "items": {"type": "string"}, "description": "Projects (repo names) to keep out of the work totals."},
                "personal_remove": {"type": "array", "items": {"type": "string"}},
                "names": {"type": "object", "additionalProperties": {"type": "string"},
                          "description": "A repo name to what the update calls it, e.g. {\"standup-site\": \"Standup\"}."},
            },
            "additionalProperties": False,
        },
        "annotations": {"title": "Save Standup setup", "readOnlyHint": False,
                        "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
]

PERIODS = ["today", "yesterday", "this week", "last week", "this month", "last month"]

PROMPTS = [
    {
        "name": "standup",
        "title": "Standup update",
        "description": "Write the standup update: what you and your agents did, with tokens and cost.",
        "arguments": [
            {"name": "period", "description": "today (default), yesterday, this week, last week, "
                                              "this month, last month, or any dates"},
            {"name": "unit", "description": "Which unit from units.json. Default: work, when it exists"},
            {"name": "voice", "description": "pirate, genz, corporate, one-liner, observational, "
                                             "or one of yours. Default: plain"},
        ],
    },
    {
        "name": "setup",
        "title": "Set up Standup",
        "description": "Check what Standup can read on this computer and create the missing settings.",
    },
]


# What the host said at initialize: whether it shows MCP Apps.
CLIENT = {"ui": False}
UI_EXTENSION = "io.modelcontextprotocol/ui"

# The last few reports, so the update call that follows one, and the view asking
# for the report it was just sent, don't read everything again:
# {(period, args, today): (time, report)}. The update call reuses a report for 15
# minutes; any other call for a minute, so a new request still gets fresh data.
REPORTS: dict = {}
REUSE_SECONDS = {"update": 15 * 60, "other": 60}
KEEP_REPORTS = 4


def shows_view(params: dict) -> bool:
    """True when an initialize request says the host renders MCP Apps."""
    caps = (params or {}).get("capabilities") or {}
    return any(isinstance(group, dict) and UI_EXTENSION in group
               for group in (caps.get("extensions"), caps.get("experimental")))


def check_args(period: str, args: list) -> str | None:
    """An error message, or None when every flag is allowed."""
    allowed = FLAGS[period]
    i = 0
    while i < len(args):
        flag = args[i]
        if not isinstance(flag, str) or flag not in allowed:
            return f"{flag!r} is not a flag standup_report takes for period {period!r}. " \
                   f"Allowed: {', '.join(sorted(allowed))}."
        has_value = i + 1 < len(args) and isinstance(args[i + 1], str)
        if allowed[flag] is True:
            if not has_value:
                return f"{flag} needs a value."
            i += 1
        elif allowed[flag] is OPTIONAL and has_value and not args[i + 1].startswith("--"):
            i += 1
        i += 1
    return None


# Cowork shows a folder the user added at /sessions/<id>/mnt/<folder name>/...
_SANDBOX_PATH = re.compile(r"^/sessions/[^/]+/mnt/([^/]+)(/.*)?$")


def engine():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import standup
    return standup


def code_roots() -> list:
    s = engine()
    roots = s.load_config().get("dev_roots") or s.DEV_ROOTS_DEFAULT
    return [os.path.abspath(os.path.expanduser(r)) for r in roots]


def host_path(value: str) -> tuple[str | None, str]:
    """(the folder on this computer, a note) for a --path value. A sandbox path
    is mapped back when exactly one code folder, or one folder in the home
    folder, has the mounted folder's name."""
    path = os.path.expanduser(value)
    if os.path.isdir(path):
        return path, ""
    m = _SANDBOX_PATH.match(value)
    if m:
        name, rest = m.group(1), (m.group(2) or "").lstrip("/")
        found = {r for r in code_roots() if os.path.basename(r) == name}
        if os.path.isdir(os.path.join(os.path.expanduser("~"), name)):
            found.add(os.path.join(os.path.expanduser("~"), name))
        hits = [os.path.join(r, rest) for r in found if os.path.isdir(os.path.join(r, rest))]
        if len(hits) == 1:
            return hits[0], f"Read {value} as {hits[0]} on the user's computer."
    return None, (f"{value} is not a folder on the user's computer. Sandbox paths don't exist "
                  f"here: give the folder's path on the computer (~ works), or a unit.")


def scope_args(args: list) -> tuple[list | None, str]:
    """args with --path made a folder on this computer, or (None, why not).

    A report with no --unit and no --path would read the server's own current
    folder, which is nothing the user picked, so one of the two is required."""
    if "--path" in args:
        i = args.index("--path") + 1
        path, note = host_path(args[i])
        if path is None:
            return None, note
        return args[:i] + [path] + args[i + 1:], note
    if "--unit" in args:
        return args, ""
    units = ", ".join(sorted(u for u in engine().load_units() if not u.startswith("_"))) or "none set up yet"
    return None, ("Name what to report on: --unit <name> (units: " + units + ") or --path "
                  "<folder on the user's computer>. There is no current folder here.")


def read_text(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def settings() -> dict:
    """What the skill reads from ~/.claude/standup before writing, for an agent
    that can't reach that folder: style.md, the default voice, the user's voices."""
    s = engine()
    own = {}
    folder = os.path.join(s.CONFIG_DIR, "voices")
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            if name.endswith(".md"):
                text = read_text(os.path.join(folder, name))
                if text:
                    own[name[:-3]] = text[:8000]
    style = read_text(s.style_path())
    return {"style_base": s.base_style(), "style": style, "learned": s.learned_lines(style),
            "setup": s.setup_state(), "voice": s.load_config().get("voice"), "own_voices": own}


def remember(add: str, replaces: str, forget: str) -> tuple:
    return engine().remember(add, replaces, forget)


def compact_report(report: dict) -> dict:
    """The report with nothing said twice. `by_day` repeats every commit under
    its day (a quarter of a month's report); here it holds the count, and each
    commit still carries its date. The indented form was a quarter whitespace."""
    by_day = report.get("by_day")
    if isinstance(by_day, dict):
        report["by_day"] = {day: len(c) if isinstance(c, list) else c for day, c in by_day.items()}
    report["settings"] = settings()
    return report


RUN_TIMEOUT = 600  # seconds; a year of history on a big machine takes well under this


def run(script: str, args: list) -> tuple[bool, str]:
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, script), *args],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False, timeout=RUN_TIMEOUT)
    if proc.returncode != 0:
        return False, (proc.stderr or proc.stdout).strip() or f"{script} exited {proc.returncode}"
    return True, proc.stdout


def host_line() -> str:
    # Says where the server runs: macOS here means the reading happens on the
    # user's Mac, which is the point of this server.
    return f"Standup server running on {platform.system()} {platform.release()}, " \
           f"home {os.path.expanduser('~')}, Python {platform.python_version()}."


def plugin_version() -> str:
    try:
        with open(os.path.join(HERE, "..", "..", "plugin.json"), encoding="utf-8") as f:
            return json.load(f).get("version") or "0"
    except (OSError, ValueError):
        return "0"


def voice_texts(update) -> dict:
    """The update's texts keyed the way the view names voices ("one-liner" is "oneliner")."""
    if not isinstance(update, dict):
        return {}
    out = {}
    for key, text in update.items():
        voice = re.sub(r"[^a-z]", "", str(key).lower())
        if voice in VOICES and isinstance(text, str) and text.strip():
            out[voice] = text.strip()
    return out


def call_tool(name: str, arguments: dict) -> tuple:
    """(ok, the text the agent reads, structuredContent or None, _meta or None).

    The update call's structuredContent is only the update: the report the view
    shows goes in _meta, which the spec keeps out of the agent's context, so the
    agent isn't sent the report twice."""
    if name == "standup_check":
        ok, out = run(SCRIPTS["day"], ["--init"] if arguments.get("init") else ["--check"])
        return ok, host_line() + "\n\n" + out, None, None
    if name == "standup_report":
        period = arguments.get("period") or "day"
        if period not in SCRIPTS:
            return False, "period must be 'day' or 'week'.", None, None
        args = arguments.get("args") or []
        if not isinstance(args, list):
            return False, "args must be a list of strings.", None, None
        args = [a for a in args if a != "--json"]  # the report is always JSON
        problem = check_args(period, args)
        if problem:
            return False, problem, None, None
        args, note = scope_args(args)
        if args is None:
            return False, note, None, None
        is_update = "update" in arguments
        updates = voice_texts(arguments.get("update"))
        if is_update and not isinstance(arguments.get("update"), dict):
            return False, "update is the written update by voice, e.g. {\"plain\": \"...\"}.", None, None
        if is_update and CLIENT["ui"] and not updates:
            return True, ("The view shows only these voices: " + ", ".join(VOICES).replace("oneliner", "one-liner") + ". Send the update under "
                          "one of them (an own voice as plain) to show it."), None, None
        key = (period, tuple(args), dt.date.today().isoformat())
        held = REPORTS.get(key)
        if held and time.time() - held[0] < REUSE_SECONDS["update" if is_update else "other"]:
            report = held[1]
        else:
            ok, out = run(SCRIPTS[period], [*args, "--json"])
            if not ok:
                return False, out, None, None
            try:
                report = compact_report(json.loads(out))
            except ValueError:
                return True, out, None, None
            REPORTS.pop(key, None)
            REPORTS[key] = (time.time(), report)
            while len(REPORTS) > KEEP_REPORTS:
                REPORTS.pop(next(iter(REPORTS)))
        if is_update:
            w = report.get("window") or {}
            problems = [f"{voice}: {p}" for voice, t in arguments["update"].items() if isinstance(t, str)
                        for p in engine().lint_update(t, w.get("start"), w.get("end"))] if w.get("start") else []
            if problems:
                return True, ("Not shown yet: the update breaks the style. Fix these, then call again "
                              "with the same period and args:\n- " + "\n- ".join(problems[:20])), None, None
            if not CLIENT["ui"]:
                return True, "Checked: the update follows the style.", None, None
        if updates:
            text = f"The view shows the update in {len(updates)} voice{'s' if len(updates) != 1 else ''}."
            return True, (note + "\n" + text) if note else text, {"updates": updates}, \
                {"standup/report": {**report, "updates": updates}}
        # The agent reads the report without the hour-by-hour map; the view gets all of it.
        text = json.dumps({k: v for k, v in report.items() if k != "hours"}, separators=(",", ":"), ensure_ascii=False)
        if not CLIENT["ui"]:
            return True, (note + "\n" + text) if note else text, None, None
        ask = ("This app shows the report view. Once the update is written, call standup_report "
               "again with the same period and args, and update set to the texts by voice.")
        note = (note + "\n" if note else "") + ask
        # Some hosts (Claude Code among them) give the agent structuredContent and not the text.
        return True, note + "\n" + text, {**report, "note": note}, None
    if name == "standup_remember":
        ok, text = remember(arguments.get("add"), arguments.get("replaces"), arguments.get("forget"))
        return ok, text, None, None
    if name == "standup_setup":
        ok, text = engine().save_setup(arguments)
        return ok, text, None, None
    return False, f"Unknown tool {name!r}.", None, None


def units() -> list:
    return sorted(u for u in engine().load_units() if not u.startswith("_"))


def voices() -> list:
    """The built-in voices and the user's own, by file name."""
    names = {"plain"}
    for folder in (os.path.join(HERE, "voices"), os.path.join(engine().CONFIG_DIR, "voices")):
        try:
            names.update(f[:-3] for f in os.listdir(folder) if f.endswith(".md"))
        except OSError:
            pass
    return sorted(names)


def get_prompt(name: str, arguments: dict) -> dict | None:
    if name == "setup":
        text = ("Set up Standup: run the setup check, then ask me the setup questions "
                "(where I post the update, who reads it, my voice, which projects are personal) "
                "and save my answers.")
    elif name == "standup":
        period = (arguments.get("period") or "today").strip().replace("-", " ")
        unit = (arguments.get("unit") or "").strip()
        if not unit and "work" in units():
            unit = "work"
        voice = (arguments.get("voice") or "").strip()
        text = f"Write my standup update for {period}"
        if unit:
            text += f" for the {unit} unit"
        if voice and voice != "plain":
            text += f", in {voice} voice"
        text += "."
    else:
        return None
    return {"description": next(p["title"] for p in PROMPTS if p["name"] == name),
            "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}


def complete(ref: dict, argument: dict) -> list:
    """Suggestions for a prompt argument, best matches first."""
    if ref.get("type") != "ref/prompt" or ref.get("name") != "standup":
        return []
    options = {"period": lambda: PERIODS, "unit": units, "voice": voices}.get(argument.get("name"))
    if options is None:
        return []
    typed = (argument.get("value") or "").lower()
    found = options()
    starts = [o for o in found if o.lower().startswith(typed)]
    return starts + [o for o in found if typed in o.lower() and o not in starts]


def app_html() -> str:
    """The view as one file: app/index.html with its fonts, styles and scripts put in."""
    def read(name: str) -> str:
        with open(os.path.join(APP_DIR, name), encoding="utf-8") as f:
            return f.read()

    faces = []
    for name, weight, extra in APP_FONTS:
        family = "JetBrains Mono" if name.startswith("jetbrains") else "Bricolage Grotesque"
        with open(os.path.join(APP_DIR, "fonts", name), "rb") as f:
            data = base64.b64encode(f.read()).decode("ascii")
        faces.append(f"@font-face{{font-family:'{family}';font-style:normal;font-display:block;"
                     f"font-weight:{weight};src:url(data:font/woff2;base64,{data}) format('woff2');{extra}}}")
    slots = {"/*FONTS*/": "\n".join(faces), "/*CSS*/": read("view.css"), "/*GSAP*/": read("gsap.min.js"),
             "/*JS*/": read("voices.js") + "\n" + read("view.js") + "\n" + read("bridge.js")}
    html = read("index.html")
    for slot, text in slots.items():
        html = html.replace(slot, text.replace("</script", "<\\/script"), 1)
    return html


def read_resource(uri: str) -> dict | None:
    if uri != APP_URI:
        return None
    html = app_html()
    return {"contents": [{"uri": APP_URI, "mimeType": APP_MIME, "text": html}]}


def handle(msg: dict) -> dict | None:
    """One message in, its reply out (None for a notification or a response). Nothing a client
    sends, and no broken config file, may stop the server: every failure becomes an error reply."""
    if "id" not in msg or "method" not in msg:
        return None  # a notification (notifications/initialized), or a response to nothing we asked
    try:
        return _handle(msg)
    except SystemExit as exc:  # the engine stops on a broken config file; say why instead
        return {"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32603, "message": str(exc.code or "Stopped.")}}
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32602, "message": f"{type(exc).__name__}: {exc}"}}


def _handle(msg: dict) -> dict | None:
    method, mid = msg.get("method"), msg.get("id")
    if method == "initialize":
        CLIENT["ui"] = shows_view(msg.get("params"))
        asked = (msg.get("params") or {}).get("protocolVersion")
        result = {"protocolVersion": asked or PROTOCOL,
                  "capabilities": {"tools": {}, "prompts": {}, "resources": {}, "completions": {},
                                   "extensions": {"io.modelcontextprotocol/ui": {"mimeTypes": [APP_MIME]}}},
                  "serverInfo": {"name": "standup", "title": "Standup", "version": plugin_version()}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "prompts/list":
        result = {"prompts": PROMPTS}
    elif method == "prompts/get":
        params = msg.get("params") or {}
        result = get_prompt(params.get("name"), params.get("arguments") or {})
        if result is None:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32602, "message": f"Unknown prompt: {params.get('name')}"}}
    elif method == "completion/complete":
        params = msg.get("params") or {}
        values = complete(params.get("ref") or {}, params.get("argument") or {})
        result = {"completion": {"values": values[:100], "total": len(values), "hasMore": len(values) > 100}}
    elif method == "resources/list":
        result = {"resources": [{"uri": APP_URI, "name": "report", "title": "Standup report",
                                 "description": "The interactive view for standup_report.",
                                 "mimeType": APP_MIME}]}
    elif method == "resources/read":
        result = read_resource((msg.get("params") or {}).get("uri"))
        if result is None:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32002, "message": "Resource not found"}}
    elif method == "tools/call":
        params = msg.get("params") or {}
        try:
            ok, text, view, meta = call_tool(params.get("name"), params.get("arguments") or {})
        except SystemExit as exc:  # a broken config file: the agent reads why
            ok, text, view, meta = False, str(exc.code or "Stopped."), None, None
        except Exception as exc:  # report it to the agent, keep the server up
            ok, text, view, meta = False, f"{type(exc).__name__}: {exc}", None, None
        result = {"content": [{"type": "text", "text": text}], "isError": not ok}
        if view is not None:
            result["structuredContent"] = view
        if meta is not None:
            result["_meta"] = meta
    else:
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


VIEW_IDLE_SECONDS = 30 * 60


def view(argv: list) -> int:
    """Open the report cards in the browser, for agents that can't show them.

    standup_mcp.py --view [day|week] [report args] [--updates FILE|-]

    --updates is the written update as JSON by voice ({"plain": "..."}), from a file or
    stdin; it is checked like the update call, and the problems printed in place of the view.
    The cards are served on 127.0.0.1 under a random path, so other pages can't reach them,
    by a process that leaves the terminal at once and stops after 30 minutes unused."""
    import http.server
    import secrets
    import webbrowser

    argv = list(argv)
    period = argv.pop(0) if argv and argv[0] in SCRIPTS else "day"
    arguments = {"period": period}
    if "--updates" in argv:
        i = argv.index("--updates")
        source = argv[i + 1] if i + 1 < len(argv) else "-"
        del argv[i:i + 2]
        try:
            text = sys.stdin.read() if source == "-" else open(os.path.expanduser(source), encoding="utf-8").read()
            arguments["update"] = json.loads(text)
        except (OSError, ValueError) as exc:
            print(f"--updates: {exc}", file=sys.stderr)
            return 2
    arguments["args"] = argv
    CLIENT["ui"] = True
    first = handle({"id": 1, "method": "tools/call", "params": {"name": "standup_report", "arguments": arguments}})["result"]
    if first.get("isError") or ("structuredContent" not in first):
        print(first["content"][0]["text"], file=sys.stderr)
        return 1
    start = json.dumps({"input": {k: v for k, v in arguments.items() if k != "update"}, "result": first},
                       ensure_ascii=False)
    # It goes inside a <script>: no character in it may close the tag or start markup.
    start = start.translate({ord("<"): "\\u003c", ord(">"): "\\u003e", ord("&"): "\\u0026",
                             0x2028: "\\u2028", 0x2029: "\\u2029"})
    with open(os.path.join(APP_DIR, "local.html"), encoding="utf-8") as f:
        page = f.read().replace("/*START*/null", start, 1).encode("utf-8")
    app = app_html().encode("utf-8")
    token = secrets.token_urlsafe(18)
    last = [time.time()]

    busy = threading.Lock()

    class Handler(http.server.BaseHTTPRequestHandler):
        def send(self, code: int, body: bytes = b"", kind: str = "text/plain; charset=utf-8") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def route(self) -> str | None:
            prefix = f"/{token}/"
            return self.path[len(prefix):] if self.path.startswith(prefix) else None

        def do_GET(self) -> None:
            last[0] = time.time()
            path = self.route()
            if path == "":
                self.send(200, page, "text/html; charset=utf-8")
            elif path == "app":
                self.send(200, app, "text/html; charset=utf-8")
            elif path == "ping":
                self.send(204)
            else:
                self.send(404, b"Not found")

        def do_POST(self) -> None:
            last[0] = time.time()
            if self.route() != "rpc":
                return self.send(404, b"Not found")
            try:
                size = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                size = -1
            if not 0 < size <= 1_000_000:
                return self.send(413 if size > 0 else 400, b"Bad length")
            try:
                params = json.loads(self.rfile.read(size))
            except ValueError:
                return self.send(400, b"Bad JSON")
            with busy:  # one tool call at a time, as over stdio
                reply = handle({"id": 1, "method": "tools/call", "params": params})
            self.send(200, json.dumps(reply.get("result") or {}).encode("utf-8"), "application/json")

        def log_message(self, *args) -> None:
            pass

    # Threads, so a browser's idle spare connection can't hold up the page.
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{server.server_address[1]}/{token}/"
    # Leave the terminal at once, so an agent's command returns; serve from a child.
    if hasattr(os, "fork") and os.fork() > 0:
        webbrowser.open(url)
        print(f"Standup cards: {url}")
        return 0
    if hasattr(os, "setsid"):
        os.setsid()
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(null, fd)
    else:
        webbrowser.open(url)
        print(f"Standup cards: {url} (Ctrl+C to stop)")
    server.timeout = 60
    while time.time() - last[0] < VIEW_IDLE_SECONDS:
        server.handle_request()
    return 0


def main() -> None:
    if sys.argv[1:2] == ["--view"]:
        sys.exit(view(sys.argv[2:]))
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None,
                     "error": {"code": -32700, "message": "Parse error"}}
        else:
            reply = handle(msg) if isinstance(msg, dict) else None
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
