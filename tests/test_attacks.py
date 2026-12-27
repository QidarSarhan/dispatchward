import pathlib as _p, sys as _s; _s.path.insert(0, str(_p.Path(__file__).resolve().parents[1] / 'skills/dispatchward/scripts'))
"""What a careless or hostile agent could do. Each test failed before the fix it covers."""
import json, os, pathlib, sys, tempfile, threading, time, unittest
from dispatchward import Dispatchward, matches, run, snapshot
PY = sys.executable; W = lambda code: [PY, "-c", code]; GOOD = W("open('out.txt','w').write('42')"); CHECK = W("import sys;sys.exit(open('out.txt').read()!='42')")
class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); r = pathlib.Path(self.t.name); self.d = r / "work"; self.d.mkdir(); self.home = r / "home"; self.now = 1000.0
    def make(self, jail=None, **agents): return Dispatchward(self.home, {k: v if isinstance(v, dict) else {"run": v} for k, v in agents.items()}, lambda: self.now, jail=jail)
    def job(self, c, id="j", **k): c.add({"id": id, "goal": "write 42", "dir": str(self.d), "files": ["out.txt"], "checks": [CHECK], "agents": ["a"], "checks_on_host": True, **k})
    def row(self, c, id="j"):
        with c.db() as d: return dict(d.execute("SELECT * FROM jobs WHERE id=?", (id,)).fetchone())
    def test_planted_bytecode_and_git_hook_are_seen(self):
        for p in ("__pycache__/x.cpython-312.pyc", ".git/hooks/pre-commit", ".git/config"):
            with self.subTest(p):
                c = self.make(a=W(f"import os;os.makedirs(os.path.dirname('{p}'),exist_ok=True);open('{p}','w').write('x');open('out.txt','w').write('42')")); self.job(c, p.replace("/", "-").strip("._"))
                self.assertEqual(c.step(), "BLOCKED"); (self.d / p).unlink(); (self.d / "out.txt").unlink()
    def test_star_stays_in_its_folder(self):
        for path, glob, want in [("a.py", "*.py", True), ("tests/a.py", "*.py", False), ("src/a.py", "src/*.py", True), ("src/t/a.py", "src/*.py", False), ("src/t/a.py", "src/**", True), ("src/t/a.py", "**/*.py", True), ("a.py", "**/*.py", True), ("ab", "a?", True), ("a/", "a?", False), ("a.py\n", "a.py", False), ("axpy", "a.py", False), ("[a].py", "[a].py", True)]: self.assertEqual(matches(path, glob), want, (path, glob))
    def test_file_added_while_checks_run_is_not_sealed_in(self):
        c = self.make(a=GOOD); self.job(c, checks=[W("open('late.txt','w').write('x')")]); self.assertEqual(c.step(), "BLOCKED"); self.assertIn("late.txt", self.row(c)["note"])
    def test_folder_inside_a_busy_folder_waits(self):
        sub = self.d / "sub"; sub.mkdir(); c = self.make(a=W("import time;open('out.txt','w').write('42');time.sleep(2)"), b=GOOD); self.job(c); self.job(c, "k", dir=str(sub), agents=["b"])
        t = threading.Thread(target=c.step, args=("a",)); t.start(); time.sleep(1); self.assertIsNone(c.step("b")); t.join(); self.assertEqual(c.step("b"), "REVIEW")
    def test_tired_agent_is_not_started_from_an_old_reading(self):
        c = self.make(a=GOOD); self.job(c); real = c.usable
        def slow(d, name):
            ok = real(d, name)
            with c.db() as e: e.execute("UPDATE jobs SET tried='[\"a\"]'")
            return ok
        c.usable = slow; self.assertIsNone(c.step())
    def test_late_decision_cannot_overwrite_a_newer_state(self):
        c = self.make(a=GOOD); self.job(c); c.step()
        import dispatchward as conductor; real = conductor.digest
        def meanwhile(s):
            with c.db() as d: d.execute("UPDATE jobs SET state='RUNNING',digest=NULL")
            return real(s)
        conductor.digest = meanwhile
        try: self.assertRaises(ValueError, c.decide, "j", True)
        finally: conductor.digest = real
        self.assertEqual(self.row(c)["state"], "RUNNING")
    def test_result_of_a_replaced_run_is_dropped(self):
        c = self.make(a=W("import time;open('out.txt','w').write('42');time.sleep(1)")); self.job(c); t = threading.Thread(target=c.step); t.start(); time.sleep(.5)
        with c.db() as d: d.execute("UPDATE jobs SET state='RUNNING',pid=1,agent='b'")
        t.join(); self.assertEqual((self.row(c)["state"], self.row(c)["agent"]), ("RUNNING", "b"))
    def test_very_short_check_time_is_not_unlimited(self):
        c = self.make(jail=[PY, "-c", "import sys;sys.exit(sys.argv[1]!='1')", "{seconds}"], a=GOOD); self.job(c, checks_on_host=False, check_minutes=.001 * 5); self.assertIn(c.step(), ("REVIEW", "FAILED")); 
        import dispatchward as conductor; self.assertEqual(conductor.seconds(.001), "1"); self.assertEqual(conductor.seconds(2), "120")
    def test_unreadable_usage_nan(self):
        c = self.make(a={"run": GOOD, "usage": W("print('nan')")}); self.job(c); self.assertIsNone(c.step())
    def test_child_that_survives_does_not_hang_the_lane(self):
        if os.name == "nt": self.skipTest("POSIX sessions")
        t = time.time(); run(W("import os,time\nif os.fork()==0: os.setsid()\ntime.sleep(25)"), self.t.name, .01); self.assertLess(time.time() - t, 12)
    def test_limit_words_do_not_retry_for_ever(self):
        c = self.make(a=W("print('rate_limit_exceeded')")); self.job(c); states = []
        for _ in range(12): states.append(c.step()); self.now += 6 * 3600
        self.assertIn("FAILED", states)
    def test_leaving_early_is_not_a_pass(self):
        c = self.make(a=W("open('out.txt','w').write('42')")); quit_early = W("import os;os._exit(0)")
        self.job(c, checks=[{"run": quit_early, "expect": r"^OK$"}]); self.assertEqual(c.step(), "FAILED"); self.assertIn("did not print", self.row(c)["note"])
        self.job(c, "k", checks=[{"run": W("print('Ran 3 tests');print('OK')"), "expect": r"^OK$"}]); (self.d / "out.txt").unlink(); self.assertEqual(c.step(), "REVIEW")
    def test_checks_that_passed_before_the_work_are_flagged(self):
        c = self.make(a=GOOD); self.job(c, checks=[W("pass")]); self.assertEqual(c.step(), "REVIEW"); self.assertIn("already passed before", self.row(c)["note"])
        self.job(c, "k"); (self.d / "out.txt").unlink(); self.assertEqual(c.step(), "REVIEW"); self.assertNotIn("already passed", self.row(c, "k")["note"])
    def test_flag_is_about_the_start_not_the_last_attempt(self):
        c = self.make(a=W("open('out.txt','w').write('42');print('usage limit reached')"), b=GOOD); self.job(c); c.step(); c.decide("j", False, "again"); (self.d / "out.txt").write_text("0"); self.now += 1e5; c.step(); self.assertNotIn("already passed", self.row(c)["note"])
    def test_broken_check_costs_no_agent_run(self):
        c = self.make(jail=[PY, "-c", "import sys;sys.exit(125)"], a=W("open('ran.txt','w')")); self.job(c, checks_on_host=False); self.assertEqual(c.step(), "BLOCKED"); self.assertFalse((self.d / "ran.txt").exists())
if __name__ == "__main__": unittest.main()
