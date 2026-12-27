import pathlib as _p, sys as _s; S = _p.Path(__file__).resolve().parents[1] / 'skills/dispatchward/scripts'; _s.path.insert(0, str(S))
import datetime as dt, json, os, pathlib, subprocess, sys, tempfile, unittest
from unittest import mock
import dispatchward as dw
NOW = dt.datetime.now(dt.timezone.utc).timestamp()
def line(ago, used, reset=3600, week=5, week_reset=9e5, **extra):
    t = dt.datetime.fromtimestamp(NOW - ago, dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    return json.dumps({"timestamp": t, "type": "event_msg", "payload": {"type": "token_count", "rate_limits": {"primary": {"used_percent": used, "window_minutes": 300, "resets_at": NOW + reset}, "secondary": {"used_percent": week, "resets_at": NOW + week_reset}}, **extra}})
class T(unittest.TestCase):
    def setUp(self): self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); self.h = pathlib.Path(self.t.name)
    def put(self, name, *lines, age=0):
        f = self.h / "sessions/2026/01/02" / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_text("\n".join(lines) + "\n", "utf-8"); os.utime(f, (NOW - age, NOW - age))
    def ask(self, **env):
        r = subprocess.run([sys.executable, "-B", str(S / "codex_usage.py"), "--home", str(self.h)], capture_output=True, text=True, env={**os.environ, **env}); return r.returncode, r.stdout.strip()
    def test_newest_reading_wins_over_file_age(self):
        self.put("a.jsonl", line(60, 40), age=500); self.put("b.jsonl", line(900, 10), age=1); self.assertEqual(self.ask(), (0, "40"))
    def test_newest_line_in_a_file_wins(self): self.put("a.jsonl", line(900, 10), line(60, 33.4)); self.assertEqual(self.ask(), (0, "34"))
    def test_window_that_ended_counts_as_unused(self): self.put("a.jsonl", line(9000, 95, reset=-10)); self.assertEqual(self.ask(), (0, "0"))
    def test_full_week_means_full(self): self.put("a.jsonl", line(60, 3, week=90)); self.assertEqual(self.ask(), (0, "100"))
    def test_week_that_ended_does_not(self): self.put("a.jsonl", line(60, 3, week=99, week_reset=-5)); self.assertEqual(self.ask(), (0, "3"))
    def test_never_used(self): self.assertEqual(self.ask(), (0, "0"))
    def test_unreadable_is_an_error_not_a_zero(self):
        self.put("a.jsonl", '{"type":"session_meta"}', "broken {", json.dumps({"timestamp": "x", "payload": {"type": "token_count", "rate_limits": None}})); code, out = self.ask(); self.assertNotEqual(code, 0); self.assertEqual(out, "")
    def test_broken_lines_are_skipped(self): self.put("a.jsonl", line(60, 21), '{"token_count" broken', json.dumps({"timestamp": 5, "payload": {"type": "token_count", "rate_limits": {"primary": {"used_percent": "x"}}}})); self.assertEqual(self.ask(), (0, "21"))
    def test_text_of_messages_is_not_a_reading(self): self.put("a.jsonl", line(60, 21), json.dumps({"timestamp": "2099-01-01T00:00:00Z", "payload": {"type": "message", "text": "token_count", "rate_limits": {"primary": {"used_percent": 99, "resets_at": NOW + 99}}}})); self.assertEqual(self.ask(), (0, "21"))
    def test_nothing_is_written(self):
        self.put("a.jsonl", line(60, 21)); before = dw.snapshot(self.h); self.ask(); self.assertEqual(dw.snapshot(self.h), before)
    def test_init_uses_it_for_codex(self):
        exe = self.h / "codex"; exe.write_text("")
        with mock.patch.object(dw.shutil, "which", lambda n: str(exe) if n == "codex" else "/usr/bin/node" if n == "node" else None): c = dw.find_agents()["codex"]
        self.assertEqual(pathlib.Path(c["usage"][-1]).name, "codex_usage.py"); self.assertEqual(c["usage"][0], sys.executable); self.assertEqual(c["start_below"], 50)
if __name__ == "__main__": unittest.main()
