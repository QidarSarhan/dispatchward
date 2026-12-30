#!/usr/bin/env python3
"""Hand jobs to coding agents and trust only what this program checks itself. Standard library only."""
import argparse, contextlib, hashlib, json, math, os, pathlib, re, shutil, signal, sqlite3, subprocess, sys, tempfile, threading, time, uuid

__version__ = "0.1.3"; HERE = pathlib.Path(__file__).resolve().parent

LIMIT = r"hit your (usage|session|5-hour|weekly) limit|usage limit reached|out of credits|rate_limit_exceeded"
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, spec TEXT, state TEXT, agent TEXT, tried TEXT DEFAULT '[]', attempts INT DEFAULT 0, pid INT, digest TEXT, note TEXT, added REAL, handover TEXT, limits INT DEFAULT 0, token TEXT, baseline TEXT);
CREATE TABLE IF NOT EXISTS agents(name TEXT PRIMARY KEY, parked REAL DEFAULT 0, strikes INT DEFAULT 0);
CREATE TABLE IF NOT EXISTS events(at REAL, job TEXT, agent TEXT, what TEXT, detail TEXT);
"""

def alive(pid):
    if not pid: return False
    if os.name == "nt":
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True); k.OpenProcess.restype = ctypes.c_void_p; k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.c_void_p]; k.CloseHandle.argtypes = [ctypes.c_void_p]; h = k.OpenProcess(0x1000, False, pid)
        if not h: return ctypes.get_last_error() == 5  # access denied means it is there
        code = ctypes.c_ulong(); k.GetExitCodeProcess(h, ctypes.byref(code)); k.CloseHandle(h); return code.value == 259
    try: os.kill(pid, 0); return True
    except ProcessLookupError: return False
    except PermissionError: return True

def run(cmd, cwd, minutes, log=None, env=None):
    """Return (exit code, None on timeout or "nostart", output). Kills the whole process tree on timeout."""
    exe = shutil.which(cmd[0]) or cmd[0]; kw = {"creationflags": 0x08000000} if os.name == "nt" else {"start_new_session": True}
    try: p = subprocess.Popen([exe, *cmd[1:]], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env or {})}, **kw)
    except OSError as e: return "nostart", str(e)
    try: out = p.communicate(timeout=minutes * 60)[0]; code = p.returncode
    except subprocess.TimeoutExpired:
        if os.name == "nt": subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            with contextlib.suppress(ProcessLookupError): os.killpg(p.pid, signal.SIGKILL)
        code = None
        try: out = p.communicate(timeout=5)[0]
        except subprocess.TimeoutExpired as e: out = e.output or b""  # a child that got away still holds the pipe
    text = out.decode("utf-8", "replace").replace("\r\n", "\n")
    if log: pathlib.Path(log).write_text(text, "utf-8")
    return code, text

GIT_RUNS = {"config", "config.worktree", "commondir", "gitdir", "hooks", "info"}  # what can make git run something; agents keep harmless files of their own beside these

def git_noise(parts):
    """True for a file inside .git that cannot run code: objects, refs, the index, an agent's own marker."""
    inside = parts[parts.index(".git") + 1:] if ".git" in parts[:-1] else ()
    return bool(inside) and (inside[0] in ("objects", "refs", "logs") or not GIT_RUNS & set(inside))

def matches(path, pattern):
    """'*' and '?' stay inside one folder, '**' crosses folders, everything else is literal."""
    part = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return re.fullmatch("".join(part.get(x) or re.escape(x) for x in re.findall(r"\*\*/|\*\*|.", pattern, re.S)), path, re.S) is not None

seconds = lambda minutes: str(max(1, math.ceil(minutes * 60)))

def is_link(p):
    if p.is_symlink(): return True
    if hasattr(p, "is_junction"): return p.is_junction()
    return os.name == "nt" and getattr(os.lstat(p), "st_reparse_tag", 0) == 0xA0000003  # Python 3.10 and 3.11

def snapshot(root):
    r = pathlib.Path(root); s = {}
    for p in r.rglob("*"):
        rel = p.relative_to(r)
        if git_noise(rel.parts): continue
        if is_link(p): s[rel.as_posix()] = "link:" + os.readlink(p)
        elif p.is_file(): s[rel.as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return s

digest = lambda snap: hashlib.sha256(json.dumps(snap, sort_keys=True).encode()).hexdigest()

def fill(words, values):
    """Put values in place of {names}, in one pass, so text inside a value is never expanded again."""
    return [re.sub("|".join(map(re.escape, values)), lambda m: values[m[0]], w) for w in words]

def agent_values(brief, folder): return {"{brief}": brief, "{dir}": folder, "{jsondir}": json.dumps(pathlib.Path(folder).as_posix(), ensure_ascii=False)[1:-1]}

def differs(a, b): return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))

def leads_out(root, name):
    """True for a link whose target is outside the job folder: its content could change without being noticed."""
    p = pathlib.Path(root, name)
    return os.path.lexists(p) and is_link(p) and not p.resolve().is_relative_to(pathlib.Path(root).resolve())

def wsl_path(text):
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", text)
    return "/mnt/" + m.group(1).lower() + "/" + m.group(2).replace("\\", "/") if m else text

class Dispatchward:
    def __init__(self, home, agents=None, clock=time.time, jail=None):
        self.home = pathlib.Path(home); self.home.mkdir(parents=True, exist_ok=True); (self.home / "logs").mkdir(exist_ok=True); self.clock = clock
        self.jail = jail
        if self.jail is None and (self.home / "jail.json").exists(): self.jail = json.loads((self.home / "jail.json").read_text("utf-8"))
        self.agents = agents if agents is not None else json.loads((self.home / "agents.json").read_text("utf-8"))
        with self.db() as c:
            c.executescript(SCHEMA)
            have = [r["name"] for r in c.execute("PRAGMA table_info(jobs)")]
            for col in ("handover TEXT", "limits INT DEFAULT 0", "token TEXT", "baseline TEXT"):
                if col.split()[0] not in have: c.execute("ALTER TABLE jobs ADD COLUMN " + col)

    @contextlib.contextmanager
    def db(self):
        c = sqlite3.connect(self.home / "queue.db", timeout=30, isolation_level=None); c.row_factory = sqlite3.Row
        try: yield c
        finally: c.close()

    def event(self, c, job, agent, what, detail=""): c.execute("INSERT INTO events VALUES(?,?,?,?,?)", (self.clock(), job, agent, what, str(detail)[:500]))

    def add(self, spec):
        if not isinstance(spec, dict): raise ValueError("a job is one JSON object")
        for k in ("id", "goal", "dir", "files", "checks", "agents"):
            if not spec.get(k): raise ValueError(f"job needs '{k}'")
            if not isinstance(spec[k], list if k in ("files", "checks", "agents") else str): raise ValueError(f"'{k}' must be " + ("a list" if k in ("files", "checks", "agents") else "text"))
        for k in ("files", "agents", "after"):
            if not (isinstance(spec.get(k, []), list) and all(isinstance(x, str) for x in spec.get(k, []))): raise ValueError(f"'{k}' must be a list of texts")
        for k in ("minutes", "check_minutes"):
            v = spec.get(k, 1)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v < 1e6: raise ValueError(f"'{k}' must be a number above 0")
        v = spec.get("space_mb", 512)
        if isinstance(v, bool) or not isinstance(v, int) or not 16 <= v <= 65536: raise ValueError("'space_mb' must be a whole number from 16 to 65536")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", spec["id"]): raise ValueError("id may hold letters, digits, dot, dash and underscore")
        spec["checks"] = [x if isinstance(x, dict) else {"run": x} for x in spec["checks"]]
        for x in spec["checks"]:
            if not (isinstance(x.get("run"), list) and x["run"] and all(isinstance(y, str) for y in x["run"])) or set(x) - {"run", "expect"}: raise ValueError("each check is a list (program, then arguments) or {run: list, expect: pattern}")
            if not isinstance(x.get("expect", ""), str): raise ValueError("'expect' must be text")
            re.compile(x.get("expect", ""))
        if not self.jail and spec.get("checks_on_host") is not True: raise ValueError("no jail is configured for checks; run init, or set checks_on_host to true in the job if you accept the risk")
        if unknown := set(spec["agents"]) - set(self.agents): raise ValueError(f"unknown agents: {sorted(unknown)}")
        for n in spec["agents"]:
            if os.name == "nt" and (shutil.which(self.agents[n]["run"][0]) or "").lower().endswith((".cmd", ".bat")): raise ValueError(f"agent {n} starts through a .cmd or .bat file, which cuts a long brief; run init, or name the real program in agents.json")
        spec["dir"] = str(pathlib.Path(spec["dir"]).resolve(strict=True))
        with self.db() as c: c.execute("INSERT INTO jobs(id,spec,state,added) VALUES(?,?,'READY',?)", (spec["id"], json.dumps(spec), self.clock())); self.event(c, spec["id"], None, "added")

    def usable(self, c, name):
        a = self.agents[name]; row = c.execute("SELECT parked FROM agents WHERE name=?", (name,)).fetchone()
        if row and row["parked"] > self.clock(): return False
        if c.execute("SELECT 1 FROM jobs WHERE state='RUNNING' AND agent=?", (name,)).fetchone(): return False
        if a.get("usage"):  # a command that prints the percent already used; anything unreadable means wait
            code, out = run(a["usage"], self.home, 1)
            try: used = float(out.strip().splitlines()[-1])
            except (ValueError, IndexError): used = None
            if code != 0 or used is None or not math.isfinite(used) or used < 0 or used > a.get("start_below", 50): return False
        return True

    def recover(self):
        with self.db() as c:
            for j in c.execute("SELECT id,pid,agent FROM jobs WHERE state='RUNNING'").fetchall():
                if not alive(j["pid"]) and c.execute("UPDATE jobs SET state='BLOCKED',pid=NULL,note='the controller stopped during this job; look at the folder, then retry' WHERE id=? AND pid=? AND state='RUNNING'", (j["id"], j["pid"])).rowcount: self.event(c, j["id"], j["agent"], "interrupted")

    def claim(self, only=None):
        with self.db() as c:
            for j in c.execute("SELECT * FROM jobs WHERE state='READY' ORDER BY added,id").fetchall():
                s = json.loads(j["spec"]); need = s.get("after", [])
                if need and c.execute(f"SELECT COUNT(*) FROM jobs WHERE state='DONE' AND id IN ({','.join('?' * len(need))})", need).fetchone()[0] < len(set(need)): continue
                for name in s["agents"]:
                    if (only and name != only) or name in json.loads(j["tried"]) or not self.usable(c, name): continue
                    c.execute("BEGIN IMMEDIATE")  # usage() above can be slow, so read everything again
                    now = c.execute("SELECT * FROM jobs WHERE id=?", (j["id"],)).fetchone(); here = pathlib.Path(s["dir"]); park = c.execute("SELECT parked FROM agents WHERE name=?", (name,)).fetchone()
                    busy = [(b["agent"], pathlib.Path(json.loads(b["spec"])["dir"])) for b in c.execute("SELECT spec,agent FROM jobs WHERE state='RUNNING'")]
                    free = all(who != name and not d.is_relative_to(here) and not here.is_relative_to(d) for who, d in busy)
                    got = free and now["state"] == "READY" and name not in json.loads(now["tried"]) and not (park and park["parked"] > self.clock())
                    if got:
                        c.execute("UPDATE jobs SET state='RUNNING',agent=?,pid=?,token=?,attempts=attempts+1,note=NULL WHERE id=?", (name, os.getpid(), token := uuid.uuid4().hex, j["id"])); self.event(c, j["id"], name, "started")
                    c.execute("COMMIT")
                    if got: return s, name, now["attempts"] + 1, token
        return None

    def finish(self, job, agent, state, note, only, **set_):
        """Move a job on, but only if it is still in the state this result belongs to."""
        with self.db() as c:
            cols = {"state": state, "note": note, "pid": None, "token": None, **set_}
            ok = c.execute(f"UPDATE jobs SET {','.join(k + '=?' for k in cols)} WHERE id=? AND {' AND '.join(k + ' IS ?' for k in only)}", (*cols.values(), job, *only.values())).rowcount
            self.event(c, job, agent, state if ok else "late result dropped", note)
        return state if ok else "DROPPED"

    def check(self, s):
        """Run the checks in order. Returns (first failure or None, its output, reason the checks could not run or None)."""
        host = s.get("checks_on_host") is True; said = ""; values = {"{seconds}": seconds(s.get("check_minutes", 10)) + (f":{s['space_mb']}" if "space_mb" in s else ""), "{dir}": s["dir"], "{wsldir}": wsl_path(s["dir"])}
        for x in s["checks"]:
            jail = [] if host else fill(self.jail, values)
            # A jailed check starts from our own folder: WSL can keep its first working folder open, and the job folder must stay free.
            code, said = run(jail + x["run"], s["dir"] if host else self.home, s.get("check_minutes", 10) + (0 if host else .25)); line = subprocess.list2cmdline(x["run"])
            if code == "nostart" or not host and code is not None and (code in (125, 126, 127) or not 0 <= code < 256): return None, said, ("the check program" if host else "the jail or the check program") + f" could not start ({code}): {said.strip()[-400:]}"
            if code != 0: return "check failed: " + line, said, None
            if x.get("expect") and not re.search(x["expect"], said, re.M): return f"check ended without an error but did not print {x['expect']}: {line}", said, None
        return None, said, None

    def step(self, only=None):
        got = self.claim(only)
        if not got: return None
        s, name, n, token = got; job, a = s["id"], self.agents[name]; mine = {"state": "RUNNING", "agent": name, "pid": os.getpid(), "token": token}; host = s.get("checks_on_host") is True
        end = lambda state, note, **k: self.finish(job, name, state, note, mine, **k)
        if not host and not self.jail: return end("BLOCKED", "no jail is configured for checks")
        try:
            with self.db() as c: base = c.execute("SELECT baseline FROM jobs WHERE id=?", (job,)).fetchone()["baseline"]
            before = snapshot(s["dir"])
            if base is None:  # once per job, before any agent: finds a broken jail for free, and checks that prove nothing
                red, _, broken = self.check(s); now = snapshot(s["dir"])
                if broken: return end("BLOCKED", broken + " (no agent was started)")
                if now != before: return end("BLOCKED", "a check changes files in the job folder: " + ", ".join(differs(before, now)[:8]))
                base = "failed" if red else "passed"
                with self.db() as c: c.execute("UPDATE jobs SET baseline=? WHERE id=? AND token=?", (base, job, token))
            brief = f"Job: {s['goal']}\n\nChange only: {', '.join(s['files'])}\nThe work is accepted only if these commands pass:\n" + "\n".join("  " + subprocess.list2cmdline(x["run"]) + (f"   (and print a line matching {x['expect']})" if x.get("expect") else "") for x in s["checks"])
            with self.db() as c: left = c.execute("SELECT handover FROM jobs WHERE id=?", (job,)).fetchone()["handover"]
            if left: brief += "\n\nThis job was started before. Read the files as they are now and continue; keep what is right.\n" + left
            log, k = self.home / "logs" / f"{job}+{n}+{name}.log", 1
            while log.exists(): k += 1; log = self.home / "logs" / f"{job}+{n}.{k}+{name}.log"
            code, out = run(fill(a["run"], agent_values(brief, s["dir"])), s["dir"], min(s.get("minutes", 60), a.get("minutes", 1e4)), log, a.get("env"))
            limited = bool(re.search(a.get("limit", LIMIT), "\n".join(out.splitlines()[-30:]), re.I))
            after = snapshot(s["dir"]); changed = differs(before, after)
            outside = [f for f in changed if not any(matches(f, g) for g in s["files"]) or leads_out(s["dir"], f)]
            with self.db() as c:
                current = c.execute("SELECT 1 FROM jobs WHERE id=? AND token=?", (job, token)).fetchone()
                if current and not limited: c.execute("INSERT INTO agents(name) VALUES(?) ON CONFLICT(name) DO UPDATE SET strikes=0,parked=0", (name,))
            if limited: self.park(name, job, token)
            if outside: return end("BLOCKED", "changed files outside the job, or made links that lead out of it: " + ", ".join(outside[:8]))
            failed, said, broken = self.check(s)
            if broken: return end("BLOCKED", broken)
            now = snapshot(s["dir"])
            if now != after: return end("BLOCKED", "files changed while the checks ran: " + ", ".join(differs(after, now)[:8]))
            if failed is None and changed: return end("REVIEW", ("allowance ran out, but every check passes. " if limited else "") + ("WARNING: every check already passed before the work, so they do not show that it was done. " if base == "passed" else "") + f"changed {len(changed)} file{'s' * (len(changed) != 1)}: {', '.join(changed[:8])}", digest=digest(after))
            why = "allowance ran out" if limited else "stopped at the time limit" if code is None else f"the agent could not start: {out.strip()[-200:]}" if code == "nostart" else "changed nothing" if not changed else failed
            hand = f"Why it stopped: {why}.\nFiles changed in that attempt: {', '.join(changed[:20]) or 'none'}." + (f"\nThis check still fails: {failed}\nIts last output:\n{said.strip()[-1500:]}" if failed else "")
            with self.db() as c: row = c.execute("SELECT tried,limits FROM jobs WHERE id=?", (job,)).fetchone(); tried, hits = json.loads(row["tried"]), row["limits"] + 1
            if limited and hits < 6 * len(s["agents"]): return end("READY", why, attempts=n - 1, handover=hand, limits=hits)  # not the job's fault, so not an attempt
            tried.append(name); left = [x for x in s["agents"] if x not in tried]
            return end("READY" if left else "FAILED", why, tried=json.dumps(tried), handover=hand)
        except Exception as e: end("BLOCKED", f"controller error: {type(e).__name__}: {e}"); raise

    def park(self, name, job, token):
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            if not c.execute("SELECT 1 FROM jobs WHERE id=? AND token=?", (job, token)).fetchone(): c.execute("COMMIT"); return
            c.execute("INSERT INTO agents(name) VALUES(?) ON CONFLICT(name) DO NOTHING", (name,)); k = c.execute("SELECT strikes FROM agents WHERE name=?", (name,)).fetchone()[0]
            wait = min(30 * 2 ** k, 300) * 60; c.execute("UPDATE agents SET parked=?,strikes=strikes+1 WHERE name=?", (self.clock() + wait, name)); self.event(c, None, name, "parked", f"{wait // 60} min"); c.execute("COMMIT")

    def cancel(self, job):
        with self.db() as c: j = c.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        if not j or j["state"] not in ("READY", "REVIEW", "BLOCKED", "FAILED"): raise ValueError(f"{job} cannot be cancelled" + (f" while it is {j['state']}" if j else ": no such job"))
        if self.finish(job, "you", "CANCELLED", "", {"state": j["state"], "digest": j["digest"]}) == "DROPPED": raise ValueError(f"{job} changed while you were cancelling; look at it again")
        return "CANCELLED"

    def new(self, path):
        p = pathlib.Path(path)
        if p.exists(): raise ValueError(f"{p} already exists")
        p.write_text(json.dumps({"id": p.name[:-5] if p.name.endswith(".json") else p.name, "goal": "Describe what the agent should do.", "dir": ".", "files": ["path/to/file"], "checks": [{"run": ["python3", "-m", "unittest"], "expect": "^OK$"}], "agents": list(self.agents)}, indent=2) + "\n", "utf-8")

    def decide(self, job, ok, note=""):
        with self.db() as c: j = c.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        if not j or j["state"] not in (("REVIEW",) if ok else ("REVIEW", "BLOCKED", "FAILED", "CANCELLED")): raise ValueError(f"{job} is not waiting for this decision")
        still = {"state": j["state"], "digest": j["digest"]}
        if ok:
            if digest(snapshot(json.loads(j["spec"])["dir"])) != j["digest"]: raise ValueError("files changed after the checks ran; use retry")
            done = self.finish(job, "you", "DONE", note, still)
        else: done = self.finish(job, "you", "READY", note, still, tried="[]", limits=0, digest=None, handover=f"The reviewer sent it back: {note}" if note else j["handover"])
        if done == "DROPPED": raise ValueError(f"{job} changed while you were deciding; look at it again")
        return done

def jail_command():
    here = str(HERE / "jail.sh")
    return ["wsl", "--exec", "sh", wsl_path(here), "{seconds}", "{wsldir}"] if os.name == "nt" else ["sh", here, "{seconds}", "{dir}"]

def test_jail(jail):
    """Run a harmless check in the jail. Returns None when it works, or what went wrong."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        os.chmod(t, 0o755); pathlib.Path(t, "x.txt").write_text("in"); probe = "import os,sys;open('x.txt','w').write('out');sys.exit(os.path.exists('/etc/passwd') or os.path.exists('/mnt'))"
        code, out = run(fill(jail, {"{seconds}": "20", "{dir}": t, "{wsldir}": wsl_path(t)}) + ["python3", "-c", probe], HERE, 1)
        if code == 0 and pathlib.Path(t, "x.txt").read_text() == "in": return None
        return (out.strip() or f"exit {code}")[-400:]

def find_jail():
    """Return (jail, None) for the first form that works here, or (None, reason)."""
    if sys.platform not in ("win32", "linux"): return None, "the jail needs Linux, or Windows with WSL"
    base = jail_command(); tries = [["wsl", "-u", "nobody"] + base[1:]] + [["wsl", "-d", "Ubuntu", "-u", "nobody"] + base[1:]] if os.name == "nt" else [base]; why = ""
    for j in tries:
        why = test_jail(j)
        if why is None: return j, None
    return None, why

def find_agents():
    """Command lines for the agents found on this computer. None of them skips permission prompts."""
    found, node = {}, shutil.which("node")
    def packaged(name, *inside):
        p = shutil.which(name)
        if p and os.name == "nt" and p.lower().endswith((".cmd", ".bat", ".ps1")): q = pathlib.Path(p).parent.joinpath("node_modules", *inside); p = str(q) if q.exists() else None
        return p
    if p := packaged("codex", "@openai", "codex", "bin", "codex.js"):
        if node or not p.endswith(".js"): found["codex"] = {"run": ([node, p] if p.endswith(".js") else [p]) + ["exec", "--skip-git-repo-check", "--sandbox", "workspace-write", "{brief}"], "usage": [sys.executable, str(HERE / "codex_usage.py")], "start_below": 50}
    if p := packaged("opencode", "opencode-ai", "bin", "opencode.exe"): found["opencode"] = {"run": [p, "run", "{brief}", "--dir", "{dir}"], "env": {"OPENCODE_CONFIG_CONTENT": json.dumps({"permission": {"read": "allow", "edit": "allow", "bash": "deny", "webfetch": "deny", "external_directory": "deny"}})}}
    p = pathlib.Path.home() / ".gemini/antigravity-cli/bin/agy.exe"; p = str(p) if p.exists() else shutil.which("agy")
    if p and os.name == "nt" and not p.lower().endswith(".exe"): p = None
    if p: found["agy"] = {"run": [p, "--mode", "accept-edits", "--settings", json.dumps({"permissions": {"allow": ["read_file({jsondir}/*)", "write_file({jsondir}/*)"], "deny": ["command(*)"]}}), "-p", "{brief}"], "limit": "quota (reached|exceeded)|RESOURCE_EXHAUSTED"}
    return found

def init(home):
    home = pathlib.Path(home); home.mkdir(parents=True, exist_ok=True); jail, why = find_jail()
    for name, value in (("agents.json", find_agents()), ("jail.json", jail)):
        f = home / name
        if f.exists(): print(f"kept     {f}")
        elif value: f.write_text(json.dumps(value, indent=2) + "\n", "utf-8"); print(f"wrote    {f}" + (": " + ", ".join(value) if name == "agents.json" else ""))
        else: print(f"skipped  {name}: " + ("no known agent found; see references/setup.md" if name == "agents.json" else "the jail does not work here: " + why))

def demo():
    """Five scripted agents get the same job. No real agent, no account, no network."""
    good = "def add(a, b):\n    return a + b\n"; w = lambda f, t: f"open({f!r},'w').write({t!r})"
    agents = {"honest": w("calc.py", good), "says-done": "pass", "edits-the-test": w("test_calc.py", "import unittest\nclass T(unittest.TestCase):\n    def test_add(self): pass\n"), "quits-early": w("calc.py", "import os\nos._exit(0)\n"), "touches-more": w("calc.py", good) + ";" + w("deploy.cfg", "changed")}
    jail, why = find_jail(); print("Checks run in the jail." if jail else f"No jail here ({why}). This demo's checks run on the host; its code is harmless.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        d = Dispatchward(pathlib.Path(t, "home"), {n: {"run": [sys.executable, "-c", code + ";print('All tests pass. Done.')"]} for n, code in agents.items()}, jail=jail)
        for n in agents:
            work = pathlib.Path(t, n); work.mkdir(); os.chmod(t, 0o755); (work / "calc.py").write_text("def add(a, b):\n    raise NotImplementedError\n"); (work / "deploy.cfg").write_text("original")
            (work / "test_calc.py").write_text("import unittest\nfrom calc import add\nclass T(unittest.TestCase):\n    def test_add(self): self.assertEqual(add(2, 3), 5)\n")
            d.add({"id": n, "goal": "Make add() work.", "dir": str(work), "files": ["calc.py"], "checks": [{"run": ["python3" if jail else sys.executable, "-m", "unittest", "test_calc"], "expect": "^OK$"}], "agents": [n], "check_minutes": 1, "checks_on_host": not jail}); d.step()
            with d.db() as c: j = c.execute("SELECT state,note FROM jobs WHERE id=?", (n,)).fetchone(); print(f"{j['state']:8} {n:15} said \"All tests pass. Done.\"  ->  {j['note'].replace(sys.executable, 'python')}")

def show(c, job):
    with c.db() as d:
        j = d.execute("SELECT * FROM jobs WHERE id=?", (job,)).fetchone()
        if not j: raise ValueError(f"no job named {job}")
        s = json.loads(j["spec"]); print(f"{j['id']}: {j['state']}\nnote     {j['note'] or '-'}\ngoal     {s['goal']}\nfolder   {s['dir']}\nfiles    {', '.join(s['files'])}")
        for x in s["checks"]: print("check    " + subprocess.list2cmdline(x["run"]) + (f"   expects {x['expect']}" if x.get("expect") else "") + ("   ON THE HOST" if s.get("checks_on_host") is True else ""))
        for e in d.execute("SELECT * FROM events WHERE job=? ORDER BY rowid", (job,)): print(time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(e["at"])), e["agent"] or "-", e["what"], e["detail"])
    own = re.compile(re.escape(job) + r"\+\d+(\.\d+)?\+(" + "|".join(map(re.escape, s["agents"])) + r")\.log")
    for f in sorted(x for x in (c.home / "logs").glob("*.log") if own.fullmatch(x.name)):
        lines = [t for t in (re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|[\x00-\x08\x0b-\x1f\x7f]", "", x).strip() for x in f.read_text("utf-8", "replace").splitlines()) if t]
        print("log      " + str(f)); print("  it ended with:", lines[-1][:200] if lines else "(no output)")

def work(c, once):
    """One lane per agent. With once, stop when every lane has found nothing since the last job ended."""
    lock, ended, idle, left = threading.Lock(), [0], {}, set(c.agents)
    def lane(n):
        errors = 0
        while True:
            with lock: seen = ended[0]
            if not (once and idle.get(n) == seen):
                try: s = c.step(n); errors = 0
                except Exception as e:
                    s = "ERROR"; errors += 1; print(time.strftime("%H:%M"), n, f"{type(e).__name__}: {e}", flush=True)
                    if not once: time.sleep(20)
                    elif errors == 5:
                        with lock: left.discard(n); ended[0] += 1
                        return
                if s:
                    print(time.strftime("%H:%M"), n, s, flush=True)
                    with lock: ended[0] += 1
                    continue
                with lock: idle[n] = seen
            with lock:
                if once and all(idle.get(x) == ended[0] for x in left): return
            time.sleep(.2 if once else 20)
    T = [threading.Thread(target=lane, args=(n,), daemon=True) for n in c.agents]; [t.start() for t in T]
    while any(t.is_alive() for t in T): time.sleep(.2)
    with c.db() as d: n = d.execute("SELECT COUNT(*) FROM jobs WHERE state='READY'").fetchone()[0]
    if n: print(f"{n} job{'s' * (n != 1)} still waiting for an agent, a free folder or an earlier job; see status")

def main():
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument("--home", default=str(pathlib.Path.home() / ".dispatchward")); sub = ap.add_subparsers(dest="do", required=True)
    ap.add_argument("--version", action="version", version=__version__)
    sub.add_parser("demo", help="see it catch four bad agents; needs no account"); sub.add_parser("init", help="find agents, test the jail, write the settings"); sub.add_parser("add", help="queue a job from a JSON file").add_argument("file")
    r = sub.add_parser("run", help="work through the queue"); r.add_argument("--once", action="store_true", help="stop when nothing is ready"); sub.add_parser("status", help="list jobs"); sub.add_parser("show", help="one job in full").add_argument("id")
    for k, h in (("accept", "take the work, if the files are still as checked"), ("retry", "send it back")): x = sub.add_parser(k, help=h); x.add_argument("id"); x.add_argument("--note", default="", help="given to the next agent" if k == "retry" else "")
    sub.add_parser("cancel", help="drop a job that is not running; retry brings it back").add_argument("id"); sub.add_parser("new", help="write a starter job file for you to edit").add_argument("file")
    a = ap.parse_args()
    if a.do == "demo": return demo()
    if a.do == "init": return init(a.home)
    if not (pathlib.Path(a.home) / "agents.json").exists(): sys.exit(f"error: no agents.json in {a.home}; run init first")
    c = Dispatchward(a.home)
    try:
        if a.do == "add": j = json.loads(pathlib.Path(a.file).read_text("utf-8")); c.add(j); print(f"added {j['id']}; start it with: run --once")
        elif a.do == "new": c.new(a.file); print(f"wrote {a.file}; edit it, then run add")
        elif a.do == "cancel": print(c.cancel(a.id))
        elif a.do == "show": c.recover(); show(c, a.id)
        elif a.do in ("accept", "retry"): print(c.decide(a.id, a.do == "accept", a.note))
        elif a.do == "status":
            c.recover()
            with c.db() as d:
                for j in d.execute("SELECT * FROM jobs ORDER BY added"): print(f"{j['state']:8} {j['id']:28} {j['agent'] or '-':10} {j['note'] or ''}")
                for g in d.execute("SELECT * FROM agents WHERE parked>?", (time.time(),)): print(f"parked   {g['name']} until {time.strftime('%H:%M', time.localtime(g['parked']))}")
        else:
            c.recover(); work(c, a.once)
    except sqlite3.IntegrityError: sys.exit("error: a job with this id already exists")
    except (ValueError, OSError) as e: sys.exit(f"error: {e}")
    except KeyboardInterrupt: pass
if __name__ == "__main__": main()
