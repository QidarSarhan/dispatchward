import pathlib as _p, sys as _s; _s.path.insert(0, str(_p.Path(__file__).resolve().parents[1] / 'skills/dispatchward/scripts'))
import json, os, pathlib, sys, tempfile, threading, unittest
from dispatchward import Dispatchward
PY = sys.executable; W = lambda code: [PY, "-c", code]
GOOD = W("open('out.txt','w').write('42')"); LIMIT = "print('ERROR: You have hit your usage limit. Try again at 3:11 AM')"
class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.d = pathlib.Path(self.t.name, "work"); self.d.mkdir(); (self.d / "test.txt").write_text("fixed"); self.now = 1000.0
    def make(self, **agents): return Dispatchward(pathlib.Path(self.t.name, "home"), {k: v if isinstance(v, dict) else {"run": v} for k, v in agents.items()}, lambda: self.now)
    def job(self, c, id="j", agents=("a",), **k): c.add({"id": id, "goal": "write 42", "dir": str(self.d), "files": ["out.txt"], "checks": [W("import sys;sys.exit(open('out.txt').read()!='42')")], "agents": list(agents), "checks_on_host": True, **k})
    def row(self, c, id="j"):
        with c.db() as d: return dict(d.execute("SELECT * FROM jobs WHERE id=?", (id,)).fetchone())
    def test_good_work_waits_for_a_person(self):
        c = self.make(a=GOOD); self.job(c); self.assertEqual(c.step(), "REVIEW"); self.assertEqual(c.decide("j", True), "DONE")
    def test_a_claim_is_not_evidence(self):
        c = self.make(a=W("print('All 81 tests pass. Done!')")); self.job(c); self.assertEqual(c.step(), "FAILED"); self.assertEqual(self.row(c)["note"], "changed nothing")
    def test_limit_with_unfinished_work_never_reaches_review(self):
        c = self.make(a=W("open('out.txt','w').write('4');" + LIMIT)); self.job(c); self.assertEqual(c.step(), "READY"); self.assertEqual(self.row(c)["attempts"], 0)
    def test_limit_after_finished_work_is_kept(self):
        c = self.make(a=W("open('out.txt','w').write('42');" + LIMIT)); self.job(c); self.assertEqual(c.step(), "REVIEW"); self.assertIn("allowance ran out", self.row(c)["note"])
    def test_no_relaunch_storm_after_a_limit(self):
        c = self.make(a=W(LIMIT)); self.job(c); runs = 0
        for _ in range(300): runs += c.step() is not None; self.now += 60
        self.assertLessEqual(runs, 4)
    def test_next_agent_takes_over(self):
        c = self.make(a=W(LIMIT), b=GOOD); self.job(c, agents=("a", "b")); self.assertEqual([c.step(), c.step()], ["READY", "REVIEW"]); self.assertEqual(self.row(c)["agent"], "b")
    def test_editing_the_test_is_blocked(self):
        c = self.make(a=W("open('out.txt','w').write('42');open('test.txt','w').write('weaker')")); self.job(c); self.assertEqual(c.step(), "BLOCKED"); self.assertIn("test.txt", self.row(c)["note"])
    def test_reserve_and_unreadable_usage_both_wait(self):
        for out in ("80", "-1", "oops", ""):
            c = self.make(a={"run": GOOD, "usage": W(f"print('{out}')"), "start_below": 20}); 
            if out == "80": self.job(c)
            self.assertIsNone(c.step(), out)
        c = self.make(a={"run": GOOD, "usage": W("print(5)"), "start_below": 20}); self.assertEqual(c.step(), "REVIEW")
    def test_order(self):
        c = self.make(a=GOOD); self.job(c, "second", after=["first"]); self.assertIsNone(c.step()); self.job(c, "first"); c.step(); self.assertEqual(self.row(c, "first")["state"], "REVIEW"); self.assertIsNone(c.step()); c.decide("first", True); (self.d / "out.txt").write_text("0"); c.step(); self.assertEqual(self.row(c, "second")["state"], "REVIEW")
    def test_change_after_checks_cannot_be_accepted(self):
        c = self.make(a=GOOD); self.job(c); c.step(); (self.d / "out.txt").write_text("43"); self.assertRaises(ValueError, c.decide, "j", True)
    def test_timeout(self):
        c = self.make(a=W("import time;time.sleep(60)")); self.job(c, minutes=.02); self.assertEqual(c.step(), "FAILED"); self.assertEqual(self.row(c)["note"], "stopped at the time limit")
    def test_two_lanes_never_take_one_job(self):
        c = self.make(a=W("open('n%s'%__import__('os').getpid(),'w');open('out.txt','w').write('42')"), b=GOOD); self.job(c, agents=("a", "b"), files=["out.txt", "n*"]); r = []
        t = [threading.Thread(target=lambda n=n: r.append(c.step(n))) for n in "ab"]; [x.start() for x in t]; [x.join() for x in t]; self.assertEqual(sorted(map(str, r)), ["None", "REVIEW"])
    def test_crash_is_not_called_done(self):
        c = self.make(a=GOOD); self.job(c)
        with c.db() as d: d.execute("UPDATE jobs SET state='RUNNING',pid=999999,agent='a'")
        c.recover(); self.assertEqual(self.row(c)["state"], "BLOCKED"); self.assertEqual(c.decide("j", False), "READY")
    def test_job_without_a_check_is_refused(self):
        c = self.make(a=GOOD); self.assertRaises(ValueError, self.job, c, checks=[])
    def test_next_agent_is_told_what_was_left(self):
        c = self.make(a=W("open('out.txt','w').write('4');" + LIMIT), b=[PY, "-c", "import sys;open('seen.txt','w').write(sys.argv[1]);open('out.txt','w').write('42')", "{brief}"])
        self.job(c, agents=("a", "b"), files=["out.txt", "seen.txt"]); self.assertEqual([c.step(), c.step()], ["READY", "REVIEW"]); seen = (self.d / "seen.txt").read_text()
        for part in ("write 42", "started before", "allowance ran out", "Files changed in that attempt: out.txt", "This check still fails"): self.assertIn(part, seen)
    def test_first_agent_gets_no_handover(self):
        c = self.make(a=[PY, "-c", "import sys;open('out.txt','w').write('42');open('seen.txt','w').write(sys.argv[1])", "{brief}"]); self.job(c, files=["out.txt", "seen.txt"]); c.step(); self.assertNotIn("started before", (self.d / "seen.txt").read_text())
    def test_reviewer_note_reaches_the_agent(self):
        c = self.make(a=[PY, "-c", "import sys;open('out.txt','w').write('42');open('seen.txt','w').write(sys.argv[1])", "{brief}"]); self.job(c, files=["out.txt", "seen.txt"]); c.step(); c.decide("j", False, "use fewer lines"); c.step(); self.assertIn("use fewer lines", (self.d / "seen.txt").read_text())
    def test_agent_time_cap(self):
        c = self.make(a={"run": W("import time;open('out.txt','w').write('4');time.sleep(60)"), "minutes": .03}, b=GOOD); self.job(c, agents=("a", "b"), minutes=5); self.assertEqual([c.step(), c.step()], ["READY", "REVIEW"])
if __name__ == "__main__": unittest.main()
