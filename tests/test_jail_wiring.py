import pathlib as _p, sys as _s; _s.path.insert(0, str(_p.Path(__file__).resolve().parents[1] / 'skills/dispatchward/scripts'))
import json, pathlib, sys, tempfile, unittest
from dispatchward import Dispatchward
PY = sys.executable; W = lambda code: [PY, "-c", code]; GOOD = W("open('out.txt','w').write('42')")
CHECK = W("import sys;sys.exit(open('out.txt').read()!='42')")
# A stand-in jail: writes down how it was called, then runs the check.
STUB = "import os,sys,subprocess,pathlib;pathlib.Path(sys.argv[1]).open('a').write(repr(sys.argv[2:])+chr(10));os.chdir(sys.argv[3]);sys.exit(subprocess.run(sys.argv[4:]).returncode)"
class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); r = pathlib.Path(self.t.name); self.d = r / "work"; self.d.mkdir(); self.home = r / "home"; self.calls = r / "calls.txt"
        self.stub = [PY, "-c", STUB, str(self.calls), "{seconds}", "{dir}"]
    def spec(self, **k): return {"id": "j", "goal": "write 42", "dir": str(self.d), "files": ["out.txt"], "checks": [CHECK], "agents": ["a"], "check_minutes": 2, **k}
    def row(self, c):
        with c.db() as d: return dict(d.execute("SELECT * FROM jobs").fetchone())
    def test_checks_go_through_the_jail(self):
        c = Dispatchward(self.home, {"a": {"run": GOOD}}, jail=self.stub); c.add(self.spec()); self.assertEqual(c.step(), "REVIEW")
        seen = eval(self.calls.read_text().splitlines()[0]); self.assertEqual(seen, ["120", str(self.d.resolve()), *CHECK])
    def test_failing_check_in_the_jail_fails_the_job(self):
        c = Dispatchward(self.home, {"a": {"run": W("open('out.txt','w').write('41')")}}, jail=self.stub); c.add(self.spec()); self.assertEqual(c.step(), "FAILED")
    def test_no_jail_is_refused(self):
        c = Dispatchward(self.home, {"a": {"run": GOOD}})
        with self.assertRaisesRegex(ValueError, "jail"): c.add(self.spec())
        for v in (False, "yes", 1):
            with self.assertRaisesRegex(ValueError, "jail"): c.add(self.spec(checks_on_host=v))
    def test_host_only_when_the_job_says_so(self):
        c = Dispatchward(self.home, {"a": {"run": GOOD}}, jail=self.stub); c.add(self.spec(checks_on_host=True)); self.assertEqual(c.step(), "REVIEW"); self.assertFalse(self.calls.exists())
    def test_jail_removed_after_the_job_was_added(self):
        a = {"a": {"run": GOOD}}; Dispatchward(self.home, a, jail=self.stub).add(self.spec()); c = Dispatchward(self.home, a)
        self.assertEqual(c.step(), "BLOCKED"); self.assertIn("jail", self.row(c)["note"]); self.assertFalse((self.d / "out.txt").exists(), "the agent must not start")
    def test_broken_jail_is_not_the_agents_fault(self):
        c = Dispatchward(self.home, {"a": {"run": GOOD}}, jail=W("import sys;print('could not build');sys.exit(125)")); c.add(self.spec())
        self.assertEqual(c.step(), "BLOCKED"); r = self.row(c); self.assertIn("jail", r["note"]); self.assertEqual(json.loads(r["tried"]), [])
    def test_jail_json_is_read_from_home(self):
        self.home.mkdir(); (self.home / "jail.json").write_text(json.dumps(self.stub)); c = Dispatchward(self.home, {"a": {"run": GOOD}}); c.add(self.spec()); self.assertEqual(c.step(), "REVIEW"); self.assertTrue(self.calls.exists())
    def test_wsl_path(self):
        from dispatchward import wsl_path as w
        for a, b in {"D:\\a b\\c": "/mnt/d/a b/c", "c:\\x": "/mnt/c/x", "/home/u": "/home/u"}.items(): self.assertEqual(w(a), b)
    def test_braces_in_a_check_are_left_alone(self):
        check = W("import sys;d={'dir':1};sys.exit('{dir}'!='{'+'dir}')"); c = Dispatchward(self.home, {"a": {"run": GOOD}}, jail=self.stub); c.add(self.spec(checks=[check])); self.assertEqual(c.step(), "REVIEW")
if __name__ == "__main__": unittest.main()
