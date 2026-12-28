import pathlib as _p, sys as _s; S = _p.Path(__file__).resolve().parents[1] / 'skills/dispatchward/scripts'; _s.path.insert(0, str(S))
"""Defects found by an independent review before 0.1.0. Each test failed before its fix."""
import json, os, pathlib, subprocess, sys, tempfile, unittest
from unittest import mock
import dispatchward as dw
PY = sys.executable; W = lambda code: [PY, "-c", code]; GOOD = W("open('out.txt','w').write('42')"); CHECK = W("import sys;sys.exit(open('out.txt').read()!='42')")
class T(unittest.TestCase):
    def setUp(self): self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.r = pathlib.Path(self.t.name); self.d = self.r / "w"; self.d.mkdir(); self.home = self.r / "home"; self.home.mkdir()
    def spec(self, id="j", **k): return {"id": id, "goal": "g", "dir": str(self.d), "files": ["out.txt"], "checks": [CHECK], "agents": ["a"], "checks_on_host": True, **k}
    def make(self, **a): return dw.Dispatchward(self.home, {k: v if isinstance(v, dict) else {"run": v} for k, v in a.items()})
    def row(self, c, id="j"):
        with c.db() as d: return dict(d.execute("SELECT * FROM jobs WHERE id=?", (id,)).fetchone())
    def cli(self, *a):
        p = subprocess.run([PY, "-B", str(S / "dispatchward.py"), "--home", str(self.home), *a], capture_output=True, text=True, encoding="utf-8", timeout=60); return p.stdout + p.stderr
    def test_once_waits_for_the_fallback_agent(self):
        slow = W("import time;time.sleep(1.5);open('out.txt','w').write('1')"); (self.home / "agents.json").write_text(json.dumps({"a": {"run": slow}, "b": {"run": GOOD}})); self.make(a=slow, b=GOOD).add(self.spec(agents=["a", "b"]))
        self.cli("run", "--once"); self.assertIn("REVIEW", self.cli("status"))
    def test_once_reaches_a_second_job_in_the_same_folder(self):
        slow = W("import time;time.sleep(1.5);open('out.txt','w').write('42')"); (self.home / "agents.json").write_text(json.dumps({"a": {"run": slow}, "b": {"run": W("open('two.txt','w').write('2')")}})); c = self.make(a=slow, b=GOOD); c.add(self.spec()); c.add(self.spec("k", agents=["b"], files=["two.txt"], checks=[W("open('two.txt')")]))
        self.cli("run", "--once"); self.assertEqual(self.cli("status").count("REVIEW"), 2)
    def test_once_says_what_is_left(self):
        (self.home / "agents.json").write_text(json.dumps({"a": {"run": W("print('usage limit reached')")}})); self.make(a=GOOD).add(self.spec()); self.assertIn("1 job still waiting", self.cli("run", "--once"))
    def test_codex_without_node_is_skipped(self):
        js = self.r / "codex.js"; js.write_text("")
        with mock.patch.object(dw.shutil, "which", lambda n: str(js) if n == "codex" else None): self.assertNotIn("codex", dw.find_agents())
    def test_agy_wrapper_is_not_written(self):
        if os.name != "nt": self.skipTest("Windows only")
        with mock.patch.object(dw.shutil, "which", lambda n: r"C:\x\agy.cmd" if n == "agy" else None): self.assertNotIn(".cmd", json.dumps(dw.find_agents()))
    def test_link_to_a_file_outside_is_blocked(self):
        c = self.make(a=W("import os;open('../ext.txt','w').write('42');os.symlink('../ext.txt','out.txt')"))
        try: os.symlink("x", self.r / "probe")
        except OSError: self.skipTest("links need a right this user lacks")
        c.add(self.spec()); self.assertEqual(c.step(), "BLOCKED"); self.assertIn("out.txt", self.row(c)["note"])
    def test_replaced_run_does_not_touch_parking(self):
        c = self.make(a=W("open('out.txt','w').write('42')"))
        c.add(self.spec()); real = dw.run
        def replaced(cmd, *a, **k):
            r = real(cmd, *a, **k)
            if cmd == c.agents["a"]["run"]:
                with c.db() as d: d.execute("UPDATE jobs SET token='other'"); d.execute("INSERT INTO agents VALUES('a',9e9,1)")
            return r
        with mock.patch.object(dw, "run", replaced): self.assertEqual(c.step(), "DROPPED")
        with c.db() as d: self.assertEqual(tuple(d.execute("SELECT parked,strikes FROM agents").fetchone()), (9e9, 1))
    def test_show_lists_only_its_own_logs_and_keeps_every_log(self):
        now = [1000.0]; c = dw.Dispatchward(self.home, {"a": {"run": W("print('usage limit reached')")}}, lambda: now[0]); c.add(self.spec("fix")); c.step(); now[0] += 1e5; c.step(); (self.home / "logs" / "fix-1+1+a.log").write_text("other"); (self.home / "agents.json").write_text(json.dumps(c.agents))
        out = [x for x in self.cli("show", "fix").splitlines() if x.startswith("log")]; self.assertEqual(len(out), 2, out); self.assertNotIn("fix-1+1", " ".join(out))
    def test_folder_name_with_a_quote_keeps_the_settings_valid(self):
        self.assertEqual(json.loads(dw.fill(['{"a":"{jsondir}/*"}'], dw.agent_values("b", '/tmp/a"b'))[0]), {"a": '/tmp/a"b/*'})
    def test_missing_check_program_on_the_host_starts_no_agent(self):
        c = self.make(a=GOOD); c.add(self.spec(checks=[["no-such-program"]])); self.assertEqual(c.step(), "BLOCKED"); self.assertFalse((self.d / "out.txt").exists())
    def test_agent_that_cannot_start_is_named(self):
        c = self.make(a=["no-such-agent"]); c.add(self.spec()); self.assertEqual(c.step(), "FAILED"); self.assertIn("could not start", self.row(c)["note"])
    def test_file_deleted_during_checks_is_named(self):
        (self.d / "keep.txt").write_text("k"); c = self.make(a=GOOD); c.add(self.spec(checks=[W("import os\nif os.path.exists('out.txt'): os.path.exists('keep.txt') and os.remove('keep.txt')")])); self.assertEqual(c.step(), "BLOCKED"); self.assertIn("keep.txt", self.row(c)["note"])
    def test_interrupted_job_is_shown_as_such(self):
        c = self.make(a=GOOD); (self.home / "agents.json").write_text(json.dumps(c.agents)); c.add(self.spec())
        with c.db() as d: d.execute("UPDATE jobs SET state='RUNNING',pid=999999,agent='a'")
        self.assertIn("BLOCKED", self.cli("status"))
    def test_wrong_types_are_refused(self):
        c = self.make(a=GOOD)
        for k in ({"after": "first"}, {"files": "out.txt"}, {"agents": "a"}, {"files": [1]}, {"checks": "x"}, {"minutes": "5"}, {"check_minutes": 0}, {"minutes": True}, {"goal": ["x"]}, {"id": 5}, {"checks": [{"run": ["x"], "expect": 5}]}, {"space_mb": 8}, {"space_mb": "900"}, {"space_mb": 1.5}, {"space_mb": True}):
            with self.subTest(k), self.assertRaises(ValueError): c.add(self.spec(**k))
        with self.assertRaises(ValueError): c.add(["x"])
    def test_jail_that_the_system_forbids_is_not_a_failed_check(self):
        if sys.platform != "linux" or os.geteuid() == 0: self.skipTest("Linux, not as root")
        b = self.r / "bin"; b.mkdir(); (b / "unshare").write_text("#!/bin/sh\nexit 1\n"); (b / "unshare").chmod(0o755)
        r = subprocess.run(["sh", str(S / "jail.sh"), "5", str(self.d), "true"], env={"PATH": f"{b}:/usr/bin:/bin"}, capture_output=True); self.assertEqual(r.returncode, 125, r.stderr)
    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_junction_out_of_the_folder_is_blocked(self):
        out = self.r / "outside"; out.mkdir(); c = self.make(a=W("import subprocess;open('out.txt','w').write('42');subprocess.run(['cmd','/c','mklink','/J','sub',r'%s'],check=True)" % out)); c.add(self.spec(files=["out.txt", "**"])); self.assertEqual(c.step(), "BLOCKED"); self.assertIn("sub", self.row(c)["note"])
    def test_five_errors_on_different_days_do_not_stop_a_lane(self):
        c = self.make(a=GOOD); seen = []
        def step(n):
            seen.append(1)
            if len(seen) in (1, 3, 5, 7, 9): raise RuntimeError("x")
            return None if len(seen) > 12 else "REVIEW"
        c.step = step; dw.work(c, True); self.assertGreater(len(seen), 12)
    def test_marker_files_and_commits_in_git_are_fine_but_hooks_are_not(self):
        for path, want in ((".git/opencode", "REVIEW"), (".git/refs/heads/config", "REVIEW"), (".git/objects/info/alternates", "REVIEW"), (".git/COMMIT_EDITMSG", "REVIEW"), (".git/hooks/pre-push", "BLOCKED"), (".git/info/attributes", "BLOCKED"), (".git/config.worktree", "BLOCKED"), (".git/modules/x/config", "BLOCKED"), (".git/modules/x/hooks/post-checkout", "BLOCKED"), ("sub/.git", "BLOCKED"), ("sub/.git/config", "BLOCKED")):
            with self.subTest(path), tempfile.TemporaryDirectory() as t:
                d = pathlib.Path(t, "w"); d.mkdir(); c = dw.Dispatchward(pathlib.Path(t, "h"), {"a": {"run": W(f"import pathlib;p=pathlib.Path('{path}');p.parent.mkdir(parents=True,exist_ok=True);p.write_text('x');open('out.txt','w').write('42')")}}); c.add(self.spec(dir=str(d))); self.assertEqual(c.step(), want)
if __name__ == "__main__": unittest.main()
