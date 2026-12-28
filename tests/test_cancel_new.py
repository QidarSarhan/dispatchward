import pathlib as _p, sys as _s; S = _p.Path(__file__).resolve().parents[1] / 'skills/dispatchward/scripts'; _s.path.insert(0, str(S))
import json, pathlib, subprocess, sys, tempfile, unittest
import dispatchward as dw
PY = sys.executable
class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.r = pathlib.Path(self.t.name); self.home = self.r / "home"; self.home.mkdir(); self.w = self.r / "w"; self.w.mkdir()
        (self.home / "agents.json").write_text(json.dumps({"a": {"run": [PY, "-c", "open('o.txt','w').write('x')"]}}))
    def cli(self, *a):
        p = subprocess.run([PY, "-B", str(S / "dispatchward.py"), "--home", str(self.home), *a], capture_output=True, text=True, encoding="utf-8"); return p.returncode, p.stdout + p.stderr
    def add(self, id_="j", **k):
        f = self.r / (id_ + ".json"); f.write_text(json.dumps({"id": id_, "goal": "g", "dir": str(self.w), "files": ["o.txt"], "checks": [[PY, "-c", "open('o.txt')"]], "agents": ["a"], "checks_on_host": True, **k})); self.assertEqual(self.cli("add", str(f))[0], 0)
    def state(self, id_="j"): return self.cli("show", id_)[1].splitlines()[0]
    def test_cancelled_job_does_not_run(self):
        self.add(); code, out = self.cli("cancel", "j"); self.assertEqual(code, 0, out); self.assertIn("CANCELLED", out); self.cli("run", "--once"); self.assertEqual(self.state(), "j: CANCELLED"); self.assertFalse((self.w / "o.txt").exists())
    def test_retry_brings_a_cancelled_job_back(self): self.add(); self.cli("cancel", "j"); self.assertEqual(self.cli("retry", "j")[0], 0); self.cli("run", "--once"); self.assertEqual(self.state(), "j: REVIEW")
    def test_waiting_decisions_can_be_cancelled(self): self.add(); self.cli("run", "--once"); self.assertEqual(self.state(), "j: REVIEW"); self.assertEqual(self.cli("cancel", "j")[0], 0); self.assertEqual(self.state(), "j: CANCELLED")
    def test_running_and_done_are_refused(self):
        self.add(); d = dw.Dispatchward(self.home)
        for s in ("RUNNING", "DONE"):
            with self.subTest(s):
                with d.db() as c: c.execute("UPDATE jobs SET state=?", (s,))
                code, out = self.cli("cancel", "j"); self.assertEqual(code, 1, out); self.assertNotIn("Traceback", out); self.assertEqual(self.state(), "j: " + s)
        self.assertEqual(self.cli("cancel", "zz")[0], 1)
    def test_cancel_leaves_a_trace(self): self.add(); self.cli("cancel", "j"); self.assertIn("you CANCELLED", self.cli("show", "j")[1])
    def test_new_writes_a_job_that_add_understands(self):
        f = self.r / "fresh.json"; code, out = self.cli("new", str(f)); self.assertEqual(code, 0, out); j = json.loads(f.read_text("utf-8")); self.assertEqual(set(j), {"id", "goal", "dir", "files", "checks", "agents"}); self.assertEqual(j["agents"], ["a"]); self.assertEqual(j["id"], "fresh")
        j.update(dir=str(self.w), checks_on_host=True); f.write_text(json.dumps(j), "utf-8"); self.assertEqual(self.cli("add", str(f))[0], 0)
    def test_new_never_overwrites(self): f = self.r / "keep.json"; f.write_text("mine"); code, out = self.cli("new", str(f)); self.assertEqual(code, 1); self.assertNotIn("Traceback", out); self.assertEqual(f.read_text(), "mine")
if __name__ == "__main__": unittest.main()
