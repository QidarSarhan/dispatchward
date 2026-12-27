import pathlib as _p, sys as _s; S = _p.Path(__file__).resolve().parents[1] / 'skills/dispatchward/scripts'; _s.path.insert(0, str(S))
import json, os, pathlib, subprocess, sys, tempfile, unittest
import dispatchward as dw
class T(unittest.TestCase):
    def setUp(self): self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.r = pathlib.Path(self.t.name); self.home = self.r / "home"
    def cli(self, *a):
        p = subprocess.run([sys.executable, "-B", str(S / "dispatchward.py"), "--home", str(self.home), *a], capture_output=True, text=True, encoding="utf-8"); return p.returncode, p.stdout + p.stderr
    def test_demo_catches_four_of_five(self):
        code, out = self.cli("demo"); self.assertEqual(code, 0, out); self.assertEqual([x.split()[0] for x in out.splitlines()[-5:]], ["REVIEW", "FAILED", "BLOCKED", "FAILED", "BLOCKED"], out)
    def test_needs_init(self): self.assertIn("run init first", self.cli("status")[1])
    def test_whole_path(self):
        self.home.mkdir(); w = self.r / "w"; w.mkdir(); (self.home / "agents.json").write_text(json.dumps({"a": {"run": [sys.executable, "-c", "import os,sys;open('o.txt','w').write(os.environ['X']+sys.argv[1])", "{dir}|{brief}"], "env": {"X": "e"}}}))
        job = self.r / "job.json"; job.write_text(json.dumps({"id": "j", "goal": "say {dir}", "dir": str(w), "files": ["o.txt"], "checks": [[sys.executable, "-c", "open('o.txt')"]], "agents": ["a"], "checks_on_host": True}))
        self.assertEqual(self.cli("add", str(job))[0], 0); self.assertIn("already exists", self.cli("add", str(job))[1]); self.assertIn("REVIEW", self.cli("run", "--once")[1]); text = (w / "o.txt").read_text(); self.assertTrue(text.startswith("e" + str(w.resolve()) + "|Job: say {dir}"), text[:200])
        out = self.cli("show", "j")[1]; self.assertIn("ON THE HOST", out); self.assertIn("j+1+a.log", out); self.assertIn("no job named", self.cli("show", "zz")[1]); self.assertIn("DONE", self.cli("accept", "j")[1]); self.assertIn("not waiting", self.cli("accept", "j")[1])
    def test_init_keeps_existing_files(self):
        self.home.mkdir(); (self.home / "agents.json").write_text("{}"); self.assertIn("kept", self.cli("init")[1]); self.assertEqual((self.home / "agents.json").read_text(), "{}")
    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_batch_file_agent_is_refused(self):
        f = self.r / "a.cmd"; f.write_text("@echo off"); w = self.r / "w"; w.mkdir()
        with self.assertRaisesRegex(ValueError, "cuts a long brief"): dw.Dispatchward(self.home, {"a": {"run": [str(f)]}}).add({"id": "j", "goal": "g", "dir": str(w), "files": ["o"], "checks": [["x"]], "agents": ["a"], "checks_on_host": True})
    def test_no_agent_skips_permissions(self):
        text = json.dumps(dw.find_agents()) + (S / "dispatchward.py").read_text("utf-8"); [self.assertNotIn(x, text) for x in ("skip-permissions", "bypass-approvals", "--yolo", "danger-full-access")]
if __name__ == "__main__": unittest.main()
