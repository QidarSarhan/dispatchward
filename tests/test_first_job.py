import pathlib as _p; R = _p.Path(__file__).resolve().parents[1]
import json, pathlib, shutil, subprocess, sys, tempfile, unittest
E = R / "examples/first-job"
GOOD = "import re, unicodedata\ndef slug(t):\n    t = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode().lower()\n    return re.sub(r'[^a-z0-9]+', '-', t).strip('-')\n"
class T(unittest.TestCase):
    def play(self, code, agent="import sys;open('slug.py','w').write(sys.argv[1])"):
        """The example with a scripted agent that writes `code`; the checks run on this computer because the code is ours."""
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); shutil.copytree(E, t / "examples/first-job", ignore=shutil.ignore_patterns("__pycache__")); (t / "h").mkdir()
            (t / "h/agents.json").write_text(json.dumps({"opencode": {"run": [sys.executable, "-c", agent, code]}}))
            j = json.loads((E / "job.json").read_text("utf-8")); j["checks_on_host"] = True; j["checks"][0]["run"][0] = sys.executable; (t / "j.json").write_text(json.dumps(j))
            cli = lambda *a: subprocess.run([sys.executable, "-B", str(R / "skills/dispatchward/scripts/dispatchward.py"), "--home", str(t / "h"), *a], cwd=t, capture_output=True, text=True, encoding="utf-8")
            p = cli("add", "j.json"); self.assertEqual(p.returncode, 0, p.stdout + p.stderr); cli("run", "--once"); return cli("show", "first-job").stdout
    def test_a_correct_agent_reaches_review(self): out = self.play(GOOD); self.assertTrue(out.startswith("first-job: REVIEW"), out); self.assertNotIn("before the work", out)
    def test_an_agent_that_changes_little_fails(self): self.assertTrue(self.play((E / "slug.py").read_text("utf-8") + "\n# done\n").startswith("first-job: FAILED"))
    def test_four_of_five_tests_fail_at_the_start(self):
        p = subprocess.run([sys.executable, "-B", "-m", "unittest", "test_slug"], cwd=E, capture_output=True, text=True); self.assertIn("Ran 5 tests", p.stderr); self.assertIn("failures=4", p.stderr)
    def test_show_tells_how_the_agent_ended(self):
        out = self.play("", "import sys;print('\\x1b[91mError: \\x1b[0minvalid x-api-key\\n')"); self.assertTrue(out.startswith("first-job: FAILED"), out); self.assertIn("it ended with: Error: invalid x-api-key\n", out)
        self.assertIn("it ended with: (no output)", self.play("", "pass"))
if __name__ == "__main__": unittest.main()
