#!/usr/bin/env python3
"""The year (standup_year, Wrapped's month posters) for people unlike each other.

    python3 scripts/eval-year.py                         # counts only, no model: runs in CI
    python3 scripts/eval-year.py --agent haiku           # Claude Code names the work and prints Wrapped
    python3 scripts/eval-year.py --agent sonnet --only solo --keep DIR
    python3 scripts/eval-year.py --agent haiku --ask "What did I work on this year?"

Each person is a made-up home folder: git repositories and Claude Code sessions from January to
December. Nothing is read from, or written to, the real one. With --agent it starts
`claude -p` with only Standup's tools, on your own account, then checks what was saved.
Python 3.9+, stdlib only.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "plugin/skills/standup"
YEAR = dt.date.today().year if dt.date.today().month > 2 else dt.date.today().year - 1
EMAIL = "dana@example.test"
FORMS = ["{}", "can you help me with this: {}", "ok now {}", "{}. keep it simple", "this still isn't right, {}", "let's do this next: {}"]

# One product all year: twelve months of (scope, what was done).
LUMO = [
    [("auth", "sign in with a magic link"), ("auth", "passkeys on the login page"), ("onboarding", "three-step signup"), ("design-system", "new button and form styles")],
    [("invoices", "recurring invoices"), ("invoices", "pdf invoices in four languages"), ("emails", "payment reminder emails"), ("auth", "session expiry bug")],
    [("billing", "annual plans"), ("billing", "vat for eu customers"), ("pricing", "new pricing page"), ("invoices", "credit notes")],
    [("mobile", "invoice list on phones"), ("mobile", "photo of a receipt becomes an expense"), ("onboarding", "sample invoice for new accounts"), ("api", "public api keys")],
    [("reports", "profit and loss report"), ("reports", "csv export for accountants"), ("search", "search across clients and invoices"), ("mobile", "offline drafts")],
    [("kyc", "identity check with id upload"), ("kyc", "manual review queue"), ("billing", "failed card retries"), ("reports", "monthly summary email")],
    [("design-system", "dark theme"), ("design-system", "new icon set"), ("invoices", "invoice editor rewrite"), ("search", "recent searches")],
    [("integrations", "xero sync"), ("integrations", "quickbooks import"), ("api", "webhooks for paid invoices"), ("emails", "branded email templates")],
    [("payments", "bank transfer matching"), ("payments", "payment links"), ("mobile", "push notification when paid"), ("kyc", "faster business checks")],
    [("teams", "invite a colleague"), ("teams", "accountant role with read access"), ("billing", "per-seat pricing"), ("reports", "cash flow forecast")],
    [("payments", "refunds"), ("invoices", "client portal"), ("integrations", "calendar time tracking import"), ("teams", "activity log")],
    [("reports", "year-end tax pack"), ("emails", "holiday schedule for reminders"), ("invoices", "bulk send"), ("api", "rate limits")],
]
CLIENTS = {"Brightwater Dental": "brightwater", "Osterly Hotels": "osterly", "Kinfolk Coffee": "kinfolk", "Halden Shipping": "halden", "Maison Verre": "maison-verre",
           "Tallis Records": "tallis", "Norrland Skis": "norrland", "Civic Library Trust": "civic-library", "Pomelo Kids": "pomelo"}
JOBS = [("website", "Marketing website"), ("booking-app", "Online booking"), ("shop", "Online shop"), ("brand-kit", "Brand guidelines"), ("newsletter", "Newsletter templates"),
        ("dashboard", "Numbers for the management team"), ("campaign-lp", "Campaign landing page"), ("staff-portal", "Staff portal")]
WRITING = [("spring-campaign", 1, 4, ["spring campaign brief", "three headline options for the spring campaign", "media plan budget table", "posters for the bus shelters"]),
           ("blog", 1, 12, ["blog post on heat pumps", "blog post on solar for renters", "editorial calendar", "blog post on reading an energy bill", "interview with an installer"]),
           ("press-kit", 2, 3, ["press release for the new tariff", "questions journalists may ask", "spokesperson biography"]),
           ("webinar-heat-pumps", 4, 6, ["webinar outline", "invitation email", "slides for the webinar", "follow-up email to people who came"]),
           ("annual-report", 6, 9, ["chairman's letter", "chapter on community projects", "captions for the photographs", "index of figures"]),
           ("tariff-faq", 8, 10, ["answers about the winter tariff", "plain language check", "call centre script"]),
           ("winter-appeal", 10, 12, ["appeal letter for winter hardship fund", "radio script", "thank-you letter to donors"])]
TEACHING = [["seating plan for year 9", "quiz on fractions", "parents evening notes"], ["worksheet on photosynthesis", "quiz on cells", "school trip letter"],
            ["marking guide for essays", "worksheet on fractions", "assembly about kindness"], ["revision timetable", "practice exam for biology", "quiz on cells"],
            ["practice exam for biology", "report card comments", "revision cards"], ["report card comments", "sports day plan", "end of year letter"],
            ["scheme of work for autumn", "reading list"], ["scheme of work for autumn", "classroom rules poster"], ["seating plan for year 10", "worksheet on photosynthesis", "science club plan"],
            ["science club plan", "quiz on forces", "parents evening notes"], ["experiment on forces", "marking guide for essays", "school play programme"], ["school play programme", "report card comments"]]


def days_of(month: int, rnd: random.Random, share: float) -> list:
    day, out = dt.date(YEAR, month, 1), []
    while day.month == month and day <= dt.date.today():
        if day.weekday() < 5 and rnd.random() < share:
            out.append(day)
        day += dt.timedelta(1)
    return out


class Home:
    def __init__(self, path: Path) -> None:
        self.path, self.evidence, self.prompts, self.repos = path, [], [], {}
        (path / "development").mkdir(parents=True)
        (path / ".claude/projects").mkdir(parents=True)
        (path / ".claude/standup").mkdir()
        (path / ".gitconfig").write_text(f"[user]\n\tname = Dana Example\n\temail = {EMAIL}\n", encoding="utf-8")
        (path / ".claude/standup/config.json").write_text(json.dumps({"dev_roots": [str(path / "development")], "authors": [EMAIL], "setup_done": True}), encoding="utf-8")
        self.env = {**{k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "GIT_"))}, "HOME": str(path), "CLAUDE_CONFIG_DIR": str(path / ".claude"), "PYTHONDONTWRITEBYTECODE": "1"}

    def repo(self, name: str, readme: str = "", owner: str = "") -> None:
        folder = self.path / "development" / name
        folder.mkdir()
        self.repos[name] = {"owner": owner, "commits": []}
        if readme:
            (folder / "README.md").write_text(readme, encoding="utf-8")
            self.evidence.append(readme)

    def commit(self, repo: str, day: dt.date, subject: str, hour: int = 11) -> None:
        self.repos[repo]["commits"].append((dt.datetime.combine(day, dt.time(hour, len(subject) % 60)), subject))
        self.evidence.append(subject)

    def chat(self, folder: str, day: dt.date, asks: list) -> None:
        cwd = str(self.path / "development" / folder) if folder else str(self.path)
        slug, sid = re.sub(r"[^A-Za-z0-9]", "-", cwd), str(uuid.uuid4())
        where = self.path / ".claude/projects" / slug
        where.mkdir(exist_ok=True)
        rows, at = [], dt.datetime.combine(day, dt.time(9, 30), dt.timezone.utc)
        for ask in asks:
            at += dt.timedelta(minutes=14)
            head = {"cwd": cwd, "sessionId": sid, "isSidechain": False, "userType": "external", "version": "2.0.0", "gitBranch": "main"}
            rows.append({**head, "type": "user", "uuid": str(uuid.uuid4()), "timestamp": at.isoformat().replace("+00:00", "Z"), "message": {"role": "user", "content": ask}})
            rows.append({**head, "type": "assistant", "uuid": str(uuid.uuid4()), "requestId": str(uuid.uuid4()), "timestamp": (at + dt.timedelta(minutes=2)).isoformat().replace("+00:00", "Z"),
                         "message": {"id": str(uuid.uuid4()), "role": "assistant", "model": "claude-sonnet-4-5", "content": [{"type": "text", "text": "Done."}],
                                     "usage": {"input_tokens": 900, "output_tokens": 400, "cache_read_input_tokens": 20000, "cache_creation_input_tokens": 500}}})
            self.prompts.append(ask)
            self.evidence.append(ask)
        with open(where / f"{sid}.jsonl", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)

    def write(self) -> None:
        for name, repo in self.repos.items():
            folder = self.path / "development" / name
            git = lambda *a, **k: subprocess.run(["git", "-C", str(folder), *a], env=self.env, check=True, capture_output=True, **k)
            git("init", "-q", "-b", "main")
            if repo["owner"]:
                git("remote", "add", "origin", f"git@github.com:{repo['owner']}/{name}.git")
            stream = []
            for at, subject in sorted(repo["commits"]):
                who = f"Dana Example <{EMAIL}> {int(at.timestamp())} +0000"
                stream.append(f"commit refs/heads/main\nauthor {who}\ncommitter {who}\ndata {len(subject.encode())}\n{subject}\nM 644 inline notes.txt\ndata {len(subject.encode())}\n{subject}\n")
            git("fast-import", "--quiet", "--force", input="\n".join(stream).encode())


def solo(h: Home, rnd: random.Random) -> None:
    """One product, all year."""
    h.repo("lumo-web", "# Lumo\n\nInvoicing for freelancers who would rather be working.\n", "northwind-labs")
    for month, themes in enumerate(LUMO, 1):
        for day in days_of(month, rnd, 0.85):
            scope, what = rnd.choice(themes)
            h.chat("lumo-web", day, [rnd.choice(FORMS).format(what)] + [f"{rnd.choice(['check', 'look at', 'try'])} the {scope} part again" for _ in range(rnd.randint(1, 5))])
            for kind in rnd.sample(["feat", "fix", "refactor", "feat"], rnd.randint(1, 3)):
                h.commit("lumo-web", day, f"{kind}({scope}): {what}", rnd.randint(10, 18))


def many(h: Home, rnd: random.Random) -> None:
    """An agency: nine clients, seventy-two jobs."""
    jobs = []
    for client, slug in CLIENTS.items():
        for job, title in JOBS:
            h.repo(f"{slug}-{job}", f"# {title}\n\n{title} for {client}.\n", "studio-dana")
            jobs.append((f"{slug}-{job}", title.lower()))
    rnd.shuffle(jobs)
    for month in range(1, 13):
        here = jobs[(month - 1) * 6 % 72:][:9] + rnd.sample(jobs, 5)
        for day in days_of(month, rnd, 0.9):
            for repo, title in rnd.sample(here, 3):
                part = rnd.choice(["menu", "photo gallery", "opening hours", "contact form", "translations", "prices", "checkout", "search"])
                h.commit(repo, day, rnd.choice([f"feat({part.split()[0]}): {part} for the {title}", f"Add {part}", f"fix: {part} on small phones"]), rnd.randint(10, 18))
                h.chat(repo, day, [rnd.choice(FORMS).format(f"add the {part} to the {title}")])


def writer(h: Home, rnd: random.Random) -> None:
    """A communications manager at an energy company: folders of documents, no code."""
    for name, *_ in WRITING:
        h.repo(name)
        del h.repos[name]
    for month in range(1, 13):
        here = [w for w in WRITING if w[1] <= month <= w[2]]
        for day in days_of(month, rnd, 0.7):
            name, _, _, pieces = rnd.choice(here)
            h.chat(name, day, [rnd.choice(FORMS).format(f"draft the {rnd.choice(pieces)} for Fenmoor Energy")] + ["make the opening warmer", "shorter please"][: rnd.randint(0, 2)])


def loose(h: Home, rnd: random.Random) -> None:
    """A teacher who opens a chat from nowhere in particular."""
    for month, pieces in enumerate(TEACHING, 1):
        for day in days_of(month, rnd, 0.5):
            h.chat("", day, [rnd.choice(FORMS).format(f"write a {rnd.choice(pieces)}"), "add an easier version"][: rnd.randint(1, 2)])


PEOPLE = {f.__name__: f for f in (solo, many, writer, loose)}


def check_counts(who: str, h: Home) -> list:
    """Every month has enough for its poster before anyone names a thing."""
    out = subprocess.run([sys.executable, str(ENGINE / "standup_year.py"), "--json", "--since", f"{YEAR}-01-01"], env=h.env, capture_output=True, text=True)
    if out.returncode:
        return [out.stderr.strip()[-400:]]
    year, bad = json.loads(out.stdout), []
    months = [m for m in year["months"] if m["days"] > 4]
    if len(months) < dt.date.today().month - 1:
        bad.append(f"only {len(months)} months")
    for m in months:
        if len(m["rows"]) < 2:
            bad.append(f"{m['month']}: {len(m['rows'])} rows")
        if m["split"] != (who in ("solo", "loose")) and m["project_count"] != 2:
            bad.append(f"{m['month']}: split is {m['split']} with {m['project_count']} projects")
    if not year["topics"] or len(year["rows"]) < 3:
        bad.append(f"{len(year['topics'])} topics, {len(year['rows'])} timeline rows")
    return bad


def check_labs(h: Home) -> list:
    """The posters of who the year was worked with: one agent here, and the ids models go by in the logs."""
    sys.path.insert(0, str(ENGINE))
    import standup_labs as labs
    out = subprocess.run([sys.executable, str(ENGINE / "standup_wrapped.py"), "--json", "--since", f"{YEAR}-01-01"], env=h.env, capture_output=True, text=True)
    if out.returncode:
        return [out.stderr.strip()[-400:]]
    year, bad = json.loads(out.stdout), []
    got = ([x["name"] for x in year["labs"]], [(a["name"], a["days"] > 60, len(a["months"])) for a in year["agents"]], year["model_count"])
    if got != (["Anthropic"], [("Claude Code", True, dt.date.today().month)], 1):
        bad.append(f"labs and agents: {got}")
    for bucket, name, lab in (("opus-5-5", "Opus 5.5", "Anthropic"), ("3-7-sonnet", "3.7 Sonnet", "Anthropic"), ("gpt-6.2-sol", "GPT-6.2 Sol", "OpenAI"),
                              ("google/gemini-3-flash-preview", "Gemini 3 Flash", "Google"), ("grok-4.7-build", "Grok 4.7", "xAI"), ("cursor-auto", "", "Cursor"),
                              ("moonshotai/kimi-k2-thinking", "Kimi k2", "Moonshot AI"), ("big-pickle", "Big Pickle", labs.OTHER)):
        if (labs.model_name(bucket), labs.lab_of(bucket)[0]) != (name, lab):
            bad.append(f"{bucket} reads as {labs.model_name(bucket)!r} by {labs.lab_of(bucket)[0]}")
    return bad


def check_hidden(h: Home) -> list:
    """A hidden name is nowhere in the page, however it is written; the rest still is."""
    sys.path.insert(0, str(ENGINE))
    import standup_year
    path = h.path / ".claude/standup/projects.json"
    held = path.read_text(encoding="utf-8") if path.is_file() else None
    seen = {"Lumo": "lumo", "Osterly": "osterly", "heat pumps": "heat pumps", "photosynthesis": "photosynthesis"}
    path.write_text(json.dumps({"hidden": {k: True for k in seen}}), encoding="utf-8")
    out = subprocess.run([sys.executable, str(ENGINE / "standup_wrapped.py"), "--no-open", "--since", f"{YEAR}-01-01"], env=h.env, capture_output=True, text=True)
    path.write_text(held, encoding="utf-8") if held else path.unlink()
    pages = list((h.path / ".claude/standup/wrapped").glob("*.html"))
    if out.returncode or not pages:
        return [out.stderr.strip()[-400:] or "no page"]
    page = pages[0].read_text(encoding="utf-8")
    data = page[page.rindex("wrapped({"):].split("data:image", 1)[0].lower()
    pages[0].unlink()
    bad = [f"{k} is still in the page" for k, v in seen.items() if re.search(rf"\b{v.replace(' ', '.?')}\b", data)]
    return bad + ([] if standup_year.BAND in data or "\\u2588" in data else ["no band on the page"])


def run_agent(h: Home, model: str, skill: bool, ask: str) -> str:
    server = {"command": sys.executable, "args": [str(ENGINE / "standup_mcp.py")], "env": {**{k: h.env[k] for k in ("HOME", "CLAUDE_CONFIG_DIR", "PYTHONDONTWRITEBYTECODE")}, "BROWSER": "true"}}
    config = h.path / "mcp.json"
    config.write_text(json.dumps({"mcpServers": {"standup": server}}), encoding="utf-8")
    command = ["claude", "-p", ask, "--model", model, "--mcp-config", str(config), "--strict-mcp-config", "--setting-sources", "project",
               "--allowedTools", "mcp__standup__standup_year", "mcp__standup__standup_wrapped", "Read", "--disallowedTools", "Bash", "Write", "Edit", "Agent",
               "--output-format", "stream-json", "--verbose", "--max-turns", "30"]
    if skill:
        body = (ENGINE / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[2].replace("${CLAUDE_SKILL_DIR}", str(ENGINE))
        command += ["--append-system-prompt", f"The user invoked the standup skill. Its folder: {ENGINE}\n{body}", "--add-dir", str(ENGINE)]
    work = h.path / "chat"
    work.mkdir(exist_ok=True)
    done = subprocess.run(command, cwd=work, capture_output=True, text=True, timeout=1500, stdin=subprocess.DEVNULL)
    (h.path / "run.jsonl").write_text(done.stdout + done.stderr, encoding="utf-8")
    return done.stdout


def check_names(who: str, h: Home, log: str) -> tuple:
    """(what is wrong, one line of numbers) with what the agent saved, against what it was shown."""
    calls, last = [], ""
    for row in log.splitlines():
        try:
            o = json.loads(row)
        except ValueError:
            continue
        for c in (o.get("message") or {}).get("content") or [] if o.get("type") == "assistant" else []:
            if c.get("type") == "tool_use":
                calls.append(c["name"].split("__")[-1] + (":save" if "save" in (c.get("input") or {}) else ""))
        last = o.get("result") or last
    path, bad = h.path / ".claude/standup/projects.json", []
    if not path.is_file():
        return [f"saved nothing; calls {calls}"], ""
    saved = json.loads(path.read_text(encoding="utf-8"))
    folders = [p.name for p in (h.path / "development").iterdir()] if who != "loose" else ["(no folder)"]
    names = {f: saved["projects"][f]["name"] for f in folders if f in saved["projects"]}
    if len(names) < len(folders) * 0.8:
        bad.append(f"{len(names)} of {len(folders)} folders named")
    bad += [f"folder name as a name: {n}" for f, n in names.items() if n == f or re.search(r"\w-\w+-\w|_", n)]
    if who == "many" and len({(saved["projects"][f]["name"], saved["projects"][f].get("company")) for f in names}) < 40:
        bad.append(f"{len(names)} jobs became {len(set(names.values()))} projects")
    types = {p.get("type") for p in saved["projects"].values() if p.get("type")}
    if not 1 <= len(types) <= 7:
        bad.append(f"{len(types)} types")
    months, shown = saved["months"], " ".join(h.evidence).lower()
    want = [f"{YEAR}-{m:02d}" for m in range(1, dt.date.today().month + 1)]
    left = [m for m in want if m not in months]  # a month with no lines shows its commits
    if len(left) > 3:
        bad.append(f"not written: {', '.join(left)}")
    known = set(re.findall(r"\d+", shown)) | {"one", str(YEAR)}
    committed = {subject.split(": ", 1)[-1] for repo in h.repos.values() for _, subject in repo["commits"]}
    lines = [(m, d) for m, ds in months.items() for d in ds]
    for m, ds in months.items():
        days, running = len({d["date"] for d in ds}), m == want[-1]  # this month has only begun
        if days < min(2 if running else 3, len(ds)) or len(ds) < 2 and not running:
            bad.append(f"{m}: {len(ds)} lines on {days} days")
    for m, d in lines:
        if set(re.findall(r"\d+", d["text"])) - known:
            bad.append(f"a number from nowhere, {m}: {d['text']}")
        if re.search(r"\b(feat|fix|refactor)[(:]|\w+-(web|lp|app)\b", d["text"]):
            bad.append(f"commit or folder wording, {m}: {d['text']}")
        if any(len(p.split()) > 6 and p.lower() in d["text"].lower() and p not in committed for p in h.prompts):
            bad.append(f"a prompt quoted, {m}: {d['text']}")
    parts = {v for v in saved["topics"].values() if v}
    if who in ("solo", "loose"):
        with_part = sum(1 for _, d in lines if d.get("part"))
        if with_part < len(lines) * 0.7:
            bad.append(f"{with_part} of {len(lines)} lines say which part")
        if not 4 <= len(parts) <= 16:
            bad.append(f"{len(parts)} parts named")
    if not list((h.path / ".claude/standup/wrapped").glob("*.html")) or not calls or calls[-1] != "standup_wrapped":
        bad.append(f"Wrapped not printed last: {calls}")
    facts = f"{len(names)}/{len(folders)} folders → {len({(n, saved['projects'][f].get('company')) for f, n in names.items()})} projects, {len(parts)} parts, {len(types)} types, {len(lines)} lines; calls {' '.join(calls)}"
    return bad, facts + "\n    said: " + " ".join(last.split())[:400]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--agent", metavar="MODEL", help="also have Claude Code do it with this model")
    p.add_argument("--skill", action="store_true", help="give the agent SKILL.md as well as the tools")
    p.add_argument("--ask", default="standup wrapped", help="what the agent is asked; it must print Wrapped")
    p.add_argument("--only", choices=sorted(PEOPLE))
    p.add_argument("--keep", metavar="DIR", help="leave the homes here")
    args = p.parse_args()
    base, failed = Path(args.keep or tempfile.mkdtemp(prefix="standup-year-")), 0
    for who, make in PEOPLE.items():
        if args.only and who != args.only:
            continue
        h = Home(base / who)
        make(h, random.Random(who))
        h.write()
        bad, facts = check_counts(who, h) + check_labs(h) + check_hidden(h), ""
        if args.agent and not bad:
            bad, facts = check_names(who, h, run_agent(h, args.agent, args.skill, args.ask))
        failed += bool(bad)
        print(f"{'FAIL' if bad else 'ok  '} {who}: {make.__doc__}" + (f"\n    {facts}" if facts else ""), *(f"    - {b}" for b in bad[:12]), sep="\n", flush=True)
    if not args.keep:
        shutil.rmtree(base, ignore_errors=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
