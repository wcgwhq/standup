#!/usr/bin/env python3
"""Mechanical contracts that used to live as agent-facing prose.

Run from the repository root. Exit 0 when every check passes.
Python 3.9+, stdlib only (same bar as the plugin engine).
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
errors: list[str] = []


def fail(msg: str) -> None:
    errors.append(msg)


def load_json(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def check_versions() -> None:
    files = [
        "plugin/plugin.json",
        "plugin/.claude-plugin/plugin.json",
        "plugin/.cursor-plugin/plugin.json",
        "gemini-extension.json",
    ]
    versions = {f: load_json(f)["version"] for f in files}
    if len(set(versions.values())) != 1:
        fail(f"version mismatch: {versions}")


def check_voices() -> None:
    voices = sorted(p.stem for p in (ROOT / "plugin/skills/standup/voices").glob("*.md"))
    expected = ["corporate", "genz", "observational", "one-liner", "pirate"]
    if voices != expected:
        fail(f"built-in voices {voices} != {expected}")


def check_skill_defers_to_help() -> None:
    """Flags live in argparse. SKILL.md must not carry a Flags table cache."""
    skill = (ROOT / "plugin/skills/standup/SKILL.md").read_text(encoding="utf-8")
    if re.search(r"^## Flags\b", skill, re.M):
        fail("plugin/skills/standup/SKILL.md still has ## Flags; defer to standup.py --help")
    if re.search(r"^\| Flag \| Meaning \| Default \|", skill, re.M):
        fail("plugin/skills/standup/SKILL.md still has a Flag|Meaning|Default table")
    help_text = subprocess.check_output(
        [sys.executable, str(ROOT / "plugin/skills/standup/standup.py"), "--help"],
        text=True,
    )
    for flag in re.findall(r"^\s{2}(--[\w-]+)", help_text, re.M):
        if flag not in help_text:
            fail(f"argparse missing from --help: {flag}")


def check_skill_description() -> None:
    """Apps that load skills drop or cut a description past 1024 characters, and the agent then
    runs the skill only when the user names it. The asks it answers go first."""
    skill = (ROOT / "plugin/skills/standup/SKILL.md").read_text(encoding="utf-8")
    m = re.search(r"^description: (.*)$", skill, re.M)
    if not m:
        fail("plugin/skills/standup/SKILL.md has no one-line description")
        return
    d = m.group(1)
    if len(d) > 1024:
        fail(f"SKILL.md description is {len(d)} characters; keep it to 1024")
    if ": " in d:
        fail("SKILL.md description has ': ', which ends a YAML plain value early")
    if "what did I work on today" not in d[:300]:
        fail("SKILL.md description: name the everyday ask (\"what did I work on today?\") in its first 300 characters")


def check_day_report_schema() -> None:
    """Empty-window JSON keeps the keys the skill's writing rules name."""
    out = subprocess.check_output(
        [
            sys.executable,
            str(ROOT / "plugin/skills/standup/standup.py"),
            "--json",
            "--since",
            "2099-01-01",
            "--until",
            "2099-01-01",
        ],
        text=True,
        cwd=str(ROOT),
    )
    report = json.loads(out)
    # Keys the skill's writing rules name. (`asks` lands when Wrapped ships; not required yet.)
    required = {
        "unit",
        "window",
        "commits",
        "personal_commits",
        "tokens",
        "personal_tokens",
        "contributed",
        "sessions",
        "activity",
        "worked_on",
        "worked_on_trimmed",
    }
    missing = required - set(report)
    if missing:
        fail(f"day --json missing keys the skill names: {sorted(missing)}")
    token_keys = {"by_model", "totals", "cost_usd_estimate", "unpriced", "prices_as_of"}
    missing_tk = token_keys - set(report["tokens"])
    if missing_tk:
        fail(f"tokens missing keys: {sorted(missing_tk)}")


def check_agents_md_budget() -> None:
    """Always-loaded root instructions stay short; restates belong in checks."""
    size = (ROOT / "AGENTS.md").stat().st_size
    if size > 2500:
        fail(f"AGENTS.md is {size} bytes; keep it under 2500")


def check_icon_size() -> None:
    """awesome-codex-plugins turns down an icon over 50 KB."""
    interface = load_json("plugin/plugin.json")["extensions"]["com.openai"]["interface"]
    icon = ROOT / "plugin" / interface["composerIcon"]
    if icon.stat().st_size > 50 * 1024:
        fail(f"{icon.relative_to(ROOT)} is {icon.stat().st_size / 1024:.0f} KB; keep it under 50 KB")


def check_server_never_hangs() -> None:
    """The Claude app ends a tool call at 60 seconds and restarts the server: a slow script has to
    answer "still reading", and the same call again has to pick up the same run."""
    engine = ROOT / "plugin/skills/standup"
    with tempfile.TemporaryDirectory() as tmp:
        slow = Path(tmp) / "slow.py"
        slow.write_text("import time; time.sleep(1); print('done')")
        code = f"""
import standup_mcp as m
assert 0 < m.PATIENCE_STDIO <= 45, "PATIENCE_STDIO is too close to the 60 seconds an app allows"
m.call_tool = lambda *a: (*m.run({str(slow)!r}, []), None, None)
m.PATIENCE = 0.1
first = m.tool_result({{"name": "x"}})
assert first["_meta"] == {{m.WAIT: True}} and not first["isError"], first
started = m.JOBS[({str(slow)!r},)][0].pid
m.tool_result({{"name": "x"}})
assert m.JOBS[({str(slow)!r},)][0].pid == started, "the second call started over"
m.PATIENCE = 30
last = m.tool_result({{"name": "x"}})
assert last["content"][0]["text"].strip() == "done" and not m.JOBS, last
"""
        run = subprocess.run([sys.executable, "-B", "-c", code], cwd=engine, capture_output=True, text=True)
        if run.returncode:
            fail(f"a slow tool call: {run.stderr.strip().splitlines()[-1]}")


def check_server_reloads() -> None:
    """An app updates the files under a running server: it has to start again in place and say so."""
    if sys.platform == "win32":
        return
    with tempfile.TemporaryDirectory() as tmp:
        plugin = Path(tmp) / "plugin"
        shutil.copytree(ROOT / "plugin", plugin, ignore=shutil.ignore_patterns("__pycache__"))
        server = subprocess.Popen(
            [sys.executable, "-B", "-c", "import standup_mcp as m; m.IDLE_SECONDS = 0.2; m.main()"],
            cwd=plugin / "skills/standup", stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

        def version(i: int) -> str:
            server.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": "initialize", "params": {}}) + "\n")
            server.stdin.flush()
            return json.loads(server.stdout.readline())["result"]["serverInfo"]["version"]

        before = version(1)
        manifest = plugin / "plugin.json"
        manifest.write_text(manifest.read_text(encoding="utf-8").replace(f'"{before}"', '"99.0.0"'), encoding="utf-8")
        timer = threading.Timer(20, server.kill)
        timer.start()
        said = server.stdout.readline()
        if "notifications/tools/list_changed" not in said:
            fail(f"the server did not start again after an update: {said!r}")
        elif version(2) != "99.0.0":
            fail("the server started again on the old version")
        timer.cancel()
        server.stdin.close()
        server.wait(10)
        server.stdout.close()


def check_unlogged_price() -> None:
    """Prompts whose logs are gone cost what that agent's logged prompts cost, or the year's rate
    when it logged fewer than 10; an agent with every log adds nothing."""
    sys.path.insert(0, str(ROOT / "plugin/skills/standup"))
    import standup_wrapped
    logs = {"Claude Code": {"logged": 20, "unlogged": 100}, "Grok CLI": {"logged": 3, "unlogged": 4},
            "Codex CLI": {"logged": 50, "unlogged": 0}}
    got = {p["agent"]: (p["usd"], p["own_rate"]) for p in
           standup_wrapped.price_unlogged(logs, {"Claude Code": 40.0, "Grok CLI": 30.0, "Codex CLI": 9.0}, 1.5)}
    if got != {"Claude Code": (200.0, True), "Grok CLI": (6.0, False)}:
        fail(f"unlogged prompts priced wrong: {got}")


def check_unzip() -> None:
    """Codex's compressed sessions open with whatever this computer has; with nothing, the report says
    how many were left out and how to read them."""
    sys.path.insert(0, str(ROOT / "plugin/skills/standup"))
    import standup
    with tempfile.TemporaryDirectory() as tmp:
        line = b'{"type":"session_meta","payload":{"cwd":"/x"}}\n'
        packed = Path(tmp) / "sessions/2026/01/02/rollout-a.jsonl.zst"
        packed.parent.mkdir(parents=True)
        try:
            from compression import zstd
            packed.write_bytes(zstd.compress(line))
        except ImportError:
            if not shutil.which("zstd"):
                return
            packed.write_bytes(subprocess.run(["zstd", "-cq"], input=line, capture_output=True, check=True).stdout)
        was = standup.CODEX_DIR, standup._unzipper
        standup.CODEX_DIR = tmp
        try:
            for how in filter(None, [standup._unzipper(), ("python", standup._newer_python())]):
                if how[1] is not None or how[0] == "here":
                    standup._unzipper = lambda how=how: how
                    with standup._open_log(str(packed)) as fh:
                        if fh.read() != line:
                            fail(f"a compressed Codex session read wrong with {how[0]}")
            standup._unzipper = lambda: None
            unread = standup.codex_unread()
            if not unread or not unread["left_out"].startswith("1 finished Codex session") or not unread["install"]:
                fail(f"with nothing to open them, compressed Codex sessions are not reported: {unread}")
            if standup.codex_rollouts() != []:
                fail("compressed Codex sessions are listed with nothing to open them")
        finally:
            standup.CODEX_DIR, standup._unzipper = was


def check_log_cache() -> None:
    """A log read from the cache is the log as it is now, with its secrets hidden."""
    sys.path.insert(0, str(ROOT / "plugin/skills/standup"))
    import standup
    with tempfile.TemporaryDirectory() as tmp:
        standup.CACHE_DB = str(Path(tmp) / "cache.sqlite")
        log = Path(tmp) / "session.jsonl"

        def ask(text: str) -> str:
            return json.dumps({"type": "user", "timestamp": "2026-01-02T10:00:00Z", "cwd": tmp,
                               "message": {"role": "user", "content": text}}) + "\n"

        def fresh() -> list:
            standup._READ.clear()
            return [o.get("ask") for o in standup.read_log(str(log), standup.claude_lines)]

        log.write_text(ask("fix the login page"), encoding="utf-8")
        if fresh() != ["fix the login page"] or fresh() != ["fix the login page"]:
            fail("read_log: a log read twice did not give the same prompt")
        with log.open("a", encoding="utf-8") as fh:
            fh.write(ask("set API_KEY=sk-ant-abcdefghijklmnopqrstuvwxyz0123 for the build"))
        asks = fresh()
        if len(asks) != 2:
            fail("read_log: a log that grew was read from the cache as it was")
        elif "sk-ant" in json.dumps(asks):
            fail("read_log: a secret was kept")
        if (Path(standup.CACHE_DB).stat().st_mode & 0o077) and sys.platform != "win32":
            fail("read_log: the cache can be read by other users")


def every_agent_home(home: Path, first: dt.date, env: dict) -> tuple:
    """A home folder with two repositories, alpha and beta, and a little work in each agent's own
    log format, on days first+0 to first+9. Returns (what Standup should find, a function that adds
    a prompt to a Claude Code transcript and to a Codex rollout and to what it should find)."""
    dev, me = home / "development", "dana@example.test"
    alpha, beta = str(dev / "alpha"), str(dev / "beta")
    asks, tokens, commits = [], {}, []

    def at(day: int, hour: int, minute: int = 0, second: int = 0) -> dt.datetime:
        return dt.datetime.combine(first + dt.timedelta(days=day), dt.time(hour, minute, second)).astimezone()

    def z(t: dt.datetime) -> str:
        return t.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")

    def ms(t: dt.datetime) -> int:
        return int(t.timestamp() * 1000)

    def spent(model: str, **counts) -> None:
        tokens.setdefault(model, collections.Counter()).update(counts)

    def lines(path: Path, rows: list, mode: str = "w") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open(mode, encoding="utf-8") as fh:
            fh.writelines(json.dumps(r) + "\n" for r in rows)

    def database(path: Path, tables: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(path))
        for name, (columns, rows) in tables.items():
            db.execute(f"create table {name} ({', '.join(columns)})")
            db.executemany(f"insert into {name} values ({', '.join('?' * len(columns))})", rows)
        db.commit()
        db.close()

    (home / ".claude/standup").mkdir(parents=True)
    (home / ".claude/standup/config.json").write_text(json.dumps({"dev_roots": [str(dev)], "authors": [me], "setup_done": True}))
    (home / ".gitconfig").write_text(f"[user]\n\tname = Dana Example\n\temail = {me}\n")
    for repo, day, subject, email in (("alpha", -3, "chore: before the window", me), ("alpha", 0, "feat: login page", me), ("alpha", 4, "fix: flaky test", me),
                                      ("beta", 5, "feat: dark mode", me), ("beta", 5, "feat: by someone else", "other@example.test")):
        folder = dev / repo
        if not folder.is_dir():
            folder.mkdir(parents=True)
            subprocess.run(["git", "-C", str(folder), "init", "-q", "-b", "main"], env=env, check=True)
        when = at(day, 12).isoformat()
        subprocess.run(["git", "-C", str(folder), "commit", "-q", "--allow-empty", "-m", subject], check=True,
                       env={**env, "GIT_AUTHOR_EMAIL": email, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})
        if email == me and day >= 0:
            commits.append((repo, subject))

    # Claude Code: a session; the same session resumed, which copies its lines into a new file; a
    # subagent's transcript; and a prompt left only in history.jsonl, its transcript pruned.
    projects = home / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", alpha)

    def said(t, content, cwd=alpha, **more) -> dict:
        return {"type": "user", "timestamp": z(t), "cwd": cwd, "sessionId": "s1", "gitBranch": "main", "entrypoint": "cli", **more,
                "message": {"role": "user", "content": content}}

    def answered(t, mid, model, usage, content=({"type": "text", "text": "Done."},), cwd=alpha, **more) -> dict:
        return {"type": "assistant", "timestamp": z(t), "cwd": cwd, "sessionId": "s1", "gitBranch": "main", "requestId": "req-" + mid, **more,
                "message": {"id": mid, "role": "assistant", "model": model, "content": list(content), "usage": usage}}

    usage = {"input_tokens": 100_000, "output_tokens": 40_000, "cache_read_input_tokens": 1_000_000, "cache_creation_input_tokens": 200_000,
             "cache_creation": {"ephemeral_5m_input_tokens": 200_000, "ephemeral_1h_input_tokens": 0}}
    session = [said(at(0, 10), "add a login page to alpha"),
               answered(at(0, 10, 1), "m1", "claude-sonnet-4-6", usage),
               # The same reply again, streamed on: one reply, counted once, at its final output.
               answered(at(0, 10, 1), "m1", "claude-sonnet-4-6", {**usage, "output_tokens": 50_000}, [{"type": "tool_use", "name": "Bash", "input": {}}]),
               said(at(0, 10, 2), [{"type": "tool_result", "tool_use_id": "x", "content": "ok"}]),
               answered(at(0, 10, 3), "m2", "claude-sonnet-4-6", {"input_tokens": 10_000, "output_tokens": 5_000, "cache_read_input_tokens": 500_000})]
    lines(projects / "s1.jsonl", session)
    resumed = projects / "s2.jsonl"
    lines(resumed, session + [said(at(1, 10), "now add a logout button"), answered(at(1, 10, 1), "m3", "claude-sonnet-4-6", {"input_tokens": 30_000, "output_tokens": 20_000})])
    lines(projects / "s1/subagents/agent-a1.jsonl", [said(at(0, 10, 5), "look for flaky tests in alpha", isSidechain=True),
                                                    answered(at(0, 10, 6), "m4", "claude-haiku-4-5-20251001", {"input_tokens": 20_000, "output_tokens": 10_000}, isSidechain=True)])
    lines(home / ".claude/history.jsonl", [{"display": "add a login page to alpha", "timestamp": ms(at(0, 10)), "project": alpha, "sessionId": "s1"},
                                           {"display": "add a login page to alpha", "timestamp": ms(at(0, 10)), "project": alpha},  # older lines name no session
                                           {"display": "now add a logout button", "timestamp": ms(at(1, 9, 59, 59)), "project": alpha, "sessionId": "s2"},  # typed a second before it was logged
                                           {"display": "/model", "timestamp": ms(at(1, 11)), "project": alpha, "sessionId": "s2"},
                                           {"display": "rename the beta settings screen", "timestamp": ms(at(2, 9)), "project": beta, "sessionId": "s0"}])
    asks += [("Claude Code", "alpha", "add a login page to alpha"), ("Claude Code", "alpha", "now add a logout button"),
             ("Claude Code", "beta", "rename the beta settings screen")]
    spent("sonnet-4-6", input=140_000, cw5m=200_000, read=1_500_000, output=75_000, calls=3)
    spent("haiku-4-5", input=20_000, output=10_000, calls=1)

    # Cowork: Claude Code's transcript from the VM, placed by the folder the session was given.
    cowork = home / "Library/Application Support/Claude/local-agent-mode-sessions/account/org/local_c1"
    vm_usage = {"input_tokens": 300_000, "output_tokens": 120_000, "cache_read_input_tokens": 3_000_000}
    lines(cowork / ".claude/projects/-sessions-c1/c1.jsonl", [said(at(3, 11), "draft release notes for beta", cwd="/sessions/c1"),
                                                             answered(at(3, 11, 2), "m5", "claude-opus-5-5", vm_usage, cwd="/sessions/c1"),
                                                             answered(at(3, 11, 2), "m5", "claude-opus-5-5", vm_usage, [{"type": "tool_use", "name": "Write", "input": {}}], cwd="/sessions/c1")])
    (cowork.parent / "local_c1.json").write_text(json.dumps({"userSelectedFolders": [beta]}))
    asks.append(("Cowork", "beta", "draft release notes for beta"))
    spent("opus-5-5", input=300_000, read=3_000_000, output=120_000, calls=1)

    # Codex: an older rollout that writes each message as both kinds of event, and a newer one, archived,
    # that ran in a T3 Code worktree of beta since deleted.
    def codex(t, kind, **payload) -> dict:
        return {"timestamp": z(t), "type": kind, "payload": payload}

    def codex_tokens(t, last, total) -> dict:
        return codex(t, "event_msg", type="token_count", info={"last_token_usage": last, "total_token_usage": total})

    def codex_message(t, kind, text) -> dict:
        return codex(t, "event_msg", type="item_completed", item={"type": kind, "content": [{"type": "text" if kind == "UserMessage" else "Text", "text": text}]})

    rollout = home / f".codex/sessions/{first:%Y/%m/%d}/rollout-{first}T09-00-00-0001.jsonl"
    last = {"input_tokens": 1_000_000, "cached_input_tokens": 600_000, "output_tokens": 80_000}
    lines(rollout, [codex(at(4, 9), "session_meta", cwd=alpha, source="cli", model_provider="openai"),
                    codex(at(4, 9), "turn_context", cwd=alpha, model="gpt-6.2-sol"),
                    codex(at(4, 9), "response_item", type="message", role="user", content=[{"type": "input_text", "text": "fix the flaky alpha test"}]),
                    codex(at(4, 9), "event_msg", type="user_message", message="fix the flaky alpha test"),
                    codex_message(at(4, 9), "UserMessage", "fix the flaky alpha test"),
                    codex(at(4, 9, 1), "event_msg", type="agent_message", message="Fixed."),
                    codex_message(at(4, 9, 1), "AgentMessage", "Fixed."),
                    codex_tokens(at(4, 9, 1), last, last),
                    codex_tokens(at(4, 9, 1), last, last)])  # written twice, the running total unchanged
    worktree = str(home / ".t3/worktrees/beta/t3-5f3e2a1b")
    later = {"input_tokens": 2_000_000, "cached_input_tokens": 1_500_000, "output_tokens": 100_000}
    lines(home / f".codex/archived_sessions/rollout-{first}T16-00-00-0002.jsonl",
          [codex(at(5, 16), "session_meta", cwd=worktree, source="vscode"), codex(at(5, 16), "turn_context", cwd=worktree, model="gpt-6.2-sol"),
           codex_message(at(5, 16), "UserMessage", "speed up the beta search page"), codex_message(at(5, 16, 1), "AgentMessage", "Faster now."),
           codex_tokens(at(5, 16, 1), later, later)])
    asks += [("Codex", "alpha", "fix the flaky alpha test"), ("Codex", "beta", "speed up the beta search page")]
    spent("gpt-6.2-sol", input=900_000, read=2_100_000, output=180_000, calls=2)
    # Codex compresses a finished rollout, where something here can.
    archived = home / f".codex/archived_sessions/rollout-{first}T16-00-00-0002.jsonl"
    try:
        from compression import zstd
        archived.with_suffix(".jsonl.zst").write_bytes(zstd.compress(archived.read_bytes()))
        archived.unlink()
    except ImportError:
        if shutil.which("zstd"):
            subprocess.run(["zstd", "-q", "--rm", str(archived)], check=True)
    # A scheduled automation: its tokens are spent, its prompt is not the person's.
    auto = {"input_tokens": 50_000, "cached_input_tokens": 0, "output_tokens": 5_000}
    lines(home / f".codex/sessions/{first:%Y/%m/%d}/rollout-{first}T06-00-00-0003.jsonl",
          [codex(at(6, 6), "session_meta", cwd=alpha, source="vscode", thread_source="automation"),
           codex(at(6, 6), "turn_context", cwd=alpha, model="gpt-6.2-sol"),
           codex_message(at(6, 6), "UserMessage", "Automation: Update AGENTS.md Automation ID: update-agents-md"),
           codex_tokens(at(6, 6, 1), auto, auto)])
    spent("gpt-6.2-sol", input=50_000, output=5_000, calls=1)

    # Grok: a prompt that arrived in two chunks, in a folder inside alpha.
    def grok(t, kind, **update) -> dict:
        return {"timestamp": t.timestamp(), "method": "session/update", "params": {"update": {"sessionUpdate": kind, **update}}}

    grok_session = home / ".grok/sessions/alpha/g1"
    lines(grok_session / "updates.jsonl", [grok(at(6, 15), "user_message_chunk", content={"type": "text", "text": "write docs for the"}),
                                           grok(at(6, 15, 0, 1), "user_message_chunk", content={"type": "text", "text": " alpha config file"}),
                                           grok(at(6, 15, 1), "agent_message_chunk", content={"type": "text", "text": "Wrote them."}),
                                           grok(at(6, 15, 1), "tool_call", title="edit"),
                                           grok(at(6, 15, 2), "turn_completed", usage={"modelUsage": {"grok-4.7": {
                                               "inputTokens": 5_000_000, "cachedReadTokens": 4_000_000, "outputTokens": 300_000, "cacheCreationTokens": 0, "modelCalls": 3}}})])
    (grok_session / "summary.json").write_text(json.dumps({"info": {"cwd": alpha + "/docs"}, "current_model_id": "grok-4.7"}))
    asks.append(("Grok", "alpha", "write docs for the alpha config file"))
    spent("grok-4.7", input=1_000_000, read=4_000_000, output=300_000, calls=3)

    # Gemini CLI: a chat a line at a time, its folder named in projects.json.
    (home / ".gemini").mkdir()
    (home / ".gemini/projects.json").write_text(json.dumps({"projects": {beta: "beta"}}))
    lines(home / f".gemini/tmp/beta/chats/session-{first}T10-00-g1.jsonl",
          [{"sessionId": "g1", "startTime": z(at(7, 10))},
           {"type": "user", "timestamp": z(at(7, 10)), "content": [{"text": "translate the beta onboarding copy"}]},
           {"type": "gemini", "timestamp": z(at(7, 10, 1)), "content": "Translated.", "model": "gemini-3-flash-preview",
            "tokens": {"input": 800_000, "output": 60_000, "cached": 500_000, "thoughts": 40_000}}])
    asks.append(("Gemini CLI", "beta", "translate the beta onboarding copy"))
    spent("gemini-3-flash-preview", input=300_000, read=500_000, output=100_000, calls=1)

    # opencode: its SQLite store, with a model that has no price.
    database(home / ".local/share/opencode/opencode.db", {
        "session": (["id", "directory", "title"], [("ses1", alpha, "Alpha cleanup")]),
        "message": (["id", "session_id", "data"], [
            ("msg1", "ses1", json.dumps({"role": "user", "time": {"created": ms(at(8, 9))}})),
            ("msg2", "ses1", json.dumps({"role": "assistant", "time": {"created": ms(at(8, 9, 1)), "completed": ms(at(8, 9, 2))}, "modelID": "big-pickle",
                                         "path": {"cwd": alpha}, "tokens": {"input": 700_000, "output": 90_000, "reasoning": 10_000, "cache": {"read": 2_000_000, "write": 50_000}}}))]),
        "part": (["id", "session_id", "message_id", "time_created", "data"], [
            ("prt1", "ses1", "msg1", ms(at(8, 9)), json.dumps({"type": "text", "text": "remove the unused alpha helpers"})),
            ("prt2", "ses1", "msg1", ms(at(8, 9)), json.dumps({"type": "text", "synthetic": True, "text": "Called the Read tool"})),
            ("prt3", "ses1", "msg2", ms(at(8, 9, 1)), json.dumps({"type": "text", "text": "Removed them."}))])})
    asks.append(("opencode", "alpha", "remove the unused alpha helpers"))
    spent("big-pickle", input=700_000, read=2_000_000, cw5m=50_000, output=100_000, calls=1)

    # Cursor: a chat in the editor, its output estimated from what it wrote, and an agent run that keeps
    # tokens but no prompt, started from T3 Code in a worktree of beta.
    reply, edit = "The header now stays at the top.", json.dumps({"path": "src/header.css", "contents": "position: sticky; " * 2000})
    database(home / "Library/Application Support/Cursor/User/globalStorage/state.vscdb", {
        "composerHeaders": (["composerId", "value"], [("chat1", json.dumps({"workspaceIdentifier": {"uri": {"fsPath": alpha}}}))]),
        "cursorDiskKV": (["key", "value"], [
            ("composerData:chat1", json.dumps({"modelConfig": {"modelName": "composer-2.5"}})),
            ("bubbleId:chat1:b1", json.dumps({"type": 1, "text": "make the alpha header sticky", "createdAt": z(at(2, 11))})),
            ("bubbleId:chat1:b2", json.dumps({"type": 2, "text": reply, "createdAt": z(at(2, 11, 1)), "toolFormerData": {"rawArgs": edit}}))])})
    database(home / ".cursor/projects/t3-worktrees-beta/sdk-agent-store/store1/index.db", {
        "agents": (["agent_id", "workspace_ref"], [("agent-1", str(home / ".t3/worktrees/beta/t3-9c8d7e6f"))]),
        "runs": (["agent_id", "model", "model_params_json", "usage_json", "created_at", "started_at", "finished_at", "updated_at"], [
            ("agent-1", "default", '[{"id":"reasoning_effort","value":"high"}]',
             json.dumps({"inputTokens": 9_000_000, "outputTokens": 400_000, "cacheReadTokens": 8_000_000, "cacheWriteTokens": 100_000}),
             z(at(2, 14)), z(at(2, 14)), z(at(2, 14, 5)), z(at(2, 14, 5)))])})
    asks += [("Cursor", "alpha", "make the alpha header sticky"), ("Cursor", "beta", "cache the beta API responses")]
    spent("composer-2.5", output=-(-len(reply + edit) // 4), calls=1)
    spent("cursor-auto", input=1_000_000, read=8_000_000, cw5m=100_000, output=400_000, calls=1)

    # Antigravity: a transcript, placed by its store's summary index.
    store = home / ".gemini/antigravity"
    lines(store / "brain/conv1/.system_generated/logs/transcript.jsonl", [
        {"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": z(at(9, 10)), "content": "<USER_REQUEST>add dark mode to beta</USER_REQUEST>"},
        {"type": "PLANNER_RESPONSE", "created_at": z(at(9, 10, 1)), "content": "Dark mode is in.", "model": "gemini-3.1-pro-preview",
         "input_tokens": 4_000_000, "output_tokens": 250_000, "cache_read_tokens": 3_000_000}])
    database(store / "conversation_summaries.db", {
        "conversation_summaries": (["conversation_id", "workspace_uris", "parent_conversation_id"], [("conv1", json.dumps(["file://" + beta]), None)])})
    asks.append(("Antigravity", "beta", "add dark mode to beta"))
    spent("gemini-3.1-pro-preview", input=4_000_000, read=3_000_000, output=250_000, calls=1)

    # T3 Code: the prompt of the Cursor run above; a prompt Claude Code's own log already has; a subagent's thread.
    database(home / ".t3/userdata/statev2.sqlite", {
        "projection_projects": (["project_id", "workspace_root"], [("p-alpha", alpha), ("p-beta", beta)]),
        "orchestration_v2_projection_threads": (["thread_id", "default_provider", "title", "project_id"], [
            ("t-cursor", "cursor", "Beta caching", "p-beta"), ("t-claude", "claudeAgent", "Login", "p-alpha"), ("t-sub", "codex", "Review", "p-alpha")]),
        "orchestration_v2_projection_messages": (["thread_id", "role", "created_at", "payload_json"], [
            ("t-cursor", "user", z(at(2, 14)), json.dumps({"text": "cache the beta API responses", "createdBy": "user"})),
            ("t-cursor", "assistant", z(at(2, 14, 5)), json.dumps({"text": "Cached."})),
            ("t-claude", "user", z(at(0, 9, 59, 50)), json.dumps({"text": "add a login page to alpha", "createdBy": "user"})),
            ("t-sub", "user", z(at(4, 9, 30)), json.dumps({"text": "review the alpha diff carefully", "createdBy": "user"}))]),
        "orchestration_v2_projection_subagents": (["child_thread_id", "provider", "started_at"], [("t-sub", "codex", z(at(4, 9, 30)))])})

    expect = {"asks": asks, "tokens": tokens, "commits": commits,
              "sessions": {"grok": {"sessions": 1, "asks": 1}, "gemini": {"sessions": 1, "asks": 1}, "opencode": {"sessions": 1, "asks": 1},
                           "cursor": {"sessions": 2, "asks": 2}, "antigravity": {"sessions": 1, "asks": 1}}}

    def grow() -> None:
        lines(resumed, [said(at(1, 10, 30), "also add a remember-me checkbox"),
                        answered(at(1, 10, 31), "m6", "claude-sonnet-4-6", {"input_tokens": 7_000, "output_tokens": 3_000})], "a")
        lines(rollout, [codex(at(4, 13), "event_msg", type="user_message", message="and the alpha retry test too"),
                        codex_tokens(at(4, 13, 1), {"input_tokens": 100_000, "cached_input_tokens": 0, "output_tokens": 10_000},
                                     {"input_tokens": 1_100_000, "cached_input_tokens": 600_000, "output_tokens": 90_000})], "a")
        asks.extend([("Claude Code", "alpha", "also add a remember-me checkbox"), ("Codex", "alpha", "and the alpha retry test too")])
        spent("sonnet-4-6", input=7_000, output=3_000, calls=1)
        spent("gpt-6.2-sol", input=100_000, output=10_000, calls=1)

    return expect, grow


YEAR_REPORT = """
import json, sys, standup_week, standup_year
args = standup_week.parser().parse_args(sys.argv[1:])
report = standup_year.scan(args)
report["ledger"] = standup_year.ledger(report["commits"], report["asks"]["rows"], report["unit"])
print(json.dumps(report))
"""


def check_found(name: str, report: dict, expect: dict) -> None:
    """Every agent's prompts, tokens and sessions, once each, in the right repository."""
    def wrong(msg: str) -> None:
        fail(f"every agent, {name}: {msg}")

    rows = report["worked_on"]
    found = collections.Counter((r["agent"], r["repo"], t["ask"]) for r in rows if not r.get("scripted") for t in r["turns"])
    want = collections.Counter(expect["asks"])
    if found != want:
        wrong(f"prompts missing {sorted((want - found).elements())}, extra {sorted((found - want).elements())}")
    if [(r["agent"], r["repo"]) for r in rows if r.get("scripted")] != [("Codex", "alpha")]:
        wrong("the Codex automation is not the one run by a script")
    by_model = report["tokens"]["by_model"]
    if set(by_model) != set(expect["tokens"]):
        wrong(f"models {sorted(by_model)}, want {sorted(expect['tokens'])}")
    for model, counts in expect["tokens"].items():
        got = {k: by_model.get(model, {}).get(k, 0) for k in counts}
        if got != dict(counts):
            wrong(f"{model} tokens {got}, want {dict(counts)}")
    priced = {m: b["cost_usd"] for m, b in by_model.items() if m != "big-pickle"}
    if not all(priced.values()) or by_model.get("big-pickle", {}).get("cost_usd", 0) is not None or "big-pickle" not in report["tokens"]["unpriced"]:
        wrong(f"costs {priced}, unpriced {report['tokens']['unpriced']}")
    if report["sessions"] != expect["sessions"]:
        wrong(f"sessions {report['sessions']}, want {expect['sessions']}")
    commits = sorted((c["repo"], c["subject"]) for c in report["commits"])
    if commits != sorted(expect["commits"]):
        wrong(f"commits {commits}")
    if "asks" not in report:
        return
    by_agent = {a["name"]: a["asks"] for a in report["asks"]["by_agent"]}
    if by_agent != dict(collections.Counter(a for a, _, _ in expect["asks"])) or report["asks"]["claude_pruned"] != 1:
        wrong(f"prompts by agent {by_agent}, {report['asks']['claude_pruned']} from pruned Claude Code transcripts")
    folders = report["ledger"]["folders"]
    for repo in ("alpha", "beta"):
        days = [d for m in folders.get(repo, {}).get("months", {}).values() for d in m["days"].values()]
        got = (sum(d[0] for d in days), sum(d[1] for d in days))
        want_here = (sum(r == repo for _, r, _ in expect["asks"]), sum(r == repo for r, _ in expect["commits"]))
        if got != want_here:
            wrong(f"the year has {got} prompts and commits in {repo}, want {want_here}")
    if set(folders) != {"alpha", "beta"}:
        wrong(f"the year's folders are {sorted(folders)}")


def check_every_agent() -> None:
    """Standup reads every agent it supports, from a made-up home folder: each one's prompts, tokens
    and sessions, once, in the right repository. Read again it says the same, from its cache; a log
    that grew is read again. STANDUP_ENGINE=<folder> checks another copy of the engine."""
    engine = Path(os.environ.get("STANDUP_ENGINE") or ROOT / "plugin/skills/standup").resolve()
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        env = {**{k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "GIT_"))},
               "HOME": str(home), "CLAUDE_CONFIG_DIR": str(home / ".claude"), "PYTHONDONTWRITEBYTECODE": "1"}
        first = dt.date.today() - dt.timedelta(days=12)
        expect, grow = every_agent_home(home, first, env)
        window = ["--since", first.isoformat(), "--until", (first + dt.timedelta(days=9)).isoformat()]

        def read() -> tuple:
            out = []
            for command, cwd in (([str(engine / "standup_week.py"), "--json", "--path", str(home / "development"), "--all-branches"], home),
                                 (["-c", YEAR_REPORT], engine)):
                run = subprocess.run([sys.executable, "-B", *command, *window], cwd=cwd, env=env, capture_output=True, text=True)
                if run.returncode:
                    fail(f"every agent: {command[0]} failed: {run.stderr.strip()[-600:]}")
                    return ()
                out.append(run.stdout)
            return tuple(out)

        def check(reports: tuple) -> None:
            for name, text in zip(("week", "year"), reports):
                check_found(name, json.loads(text), expect)

        before = read()
        check(before)
        again = read()
        if before and again != before:
            x, y = next((x, y) for x, y in zip(before, again) if x != y)
            at = next((i for i, (a, b) in enumerate(zip(x, y)) if a != b), min(len(x), len(y)))
            fail(f"every agent: a second run, from the cache, said something else: …{x[at - 150:at + 80]}… then …{y[at - 10:at + 80]}…")
        if "cache.sqlite" in (engine / "standup.py").read_text(encoding="utf-8") and not (home / ".claude/standup/cache.sqlite").is_file():
            fail("every agent: no cache was kept")
        grow()
        check(read())


def main() -> int:
    check_versions()
    check_voices()
    check_skill_defers_to_help()
    check_skill_description()
    check_day_report_schema()
    check_agents_md_budget()
    check_icon_size()
    check_server_never_hangs()
    check_server_reloads()
    check_log_cache()
    check_unzip()
    check_unlogged_price()
    check_every_agent()
    if errors:
        print("check-agent-contracts: FAIL")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("check-agent-contracts: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
