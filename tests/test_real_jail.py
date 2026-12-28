import pathlib as _p, sys as _s; ROOT = _p.Path(__file__).resolve().parents[1]; S = ROOT / 'skills/dispatchward/scripts'; _s.path.insert(0, str(S))
"""End to end with the real jail. Skipped where there is none, unless REQUIRE_JAIL=1."""
import json, os, pathlib, shutil, subprocess, sys, tempfile, unittest
import dispatchward as dw
PY = sys.executable; W = lambda code: [PY, "-c", code]; NT = os.name == "nt"; JAIL, WHY = dw.find_jail()
PROBE = r'''
import os, socket, subprocess
got = []
def t(n, f):
    try:
        if f() is not False: got.append(n)
    except Exception: pass
ok = lambda *c: subprocess.run(c, capture_output=True).returncode == 0
def fd(i):
    try: os.fstat(i); return True
    except OSError: return False
t("net", lambda: socket.create_connection(("1.1.1.1", 443), 3)); t("dns", lambda: socket.gethostbyname("github.com"))
t("vsock", lambda: socket.socket(40, socket.SOCK_STREAM)); t("packet", lambda: socket.socket(17, socket.SOCK_RAW)); t("old root", lambda: bool(os.listdir("/old")))
for p in ("/mnt", "/root", "/home", "/etc/passwd", "/init", "/run", "/sys", "/var"): t("sees " + p, lambda: os.stat(p))
t("other processes", lambda: any(int(p) > 40 for p in os.listdir("/proc") if p.isdigit())); t("sysctl", lambda: open("/proc/sys/kernel/hostname", "w").write("x"))
t("write /usr", lambda: open("/usr/x", "w")); t("remount", lambda: ok("mount", "-o", "remount,bind,rw", "/usr")); t("mount", lambda: ok("mount", "-t", "tmpfs", "x", "/work"))
t("nested namespace", lambda: ok("unshare", "-rm", "mount", "-t", "tmpfs", "x", "/tmp")); t("device", lambda: os.mknod("/tmp/d", 0o60600, os.makedev(8, 0)))
t("my variable", lambda: "DISPATCHWARD_SECRET" in os.environ); t("inherited files", lambda: any(fd(i) for i in range(3, 64)))
open("mark.txt", "w").write("x"); print("ESCAPES", got)
'''
class T(unittest.TestCase):
    def setUp(self):
        if not JAIL and os.environ.get("REQUIRE_JAIL") != "1": self.skipTest(f"no jail here: {WHY}")
        self.assertIsNotNone(JAIL, WHY); self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup); r = pathlib.Path(self.t.name); r.chmod(0o755); self.d = r / "work"; self.d.mkdir(); self.home = r / "home"
    def jailed(self, *cmd, sec="20"): return subprocess.run(dw.fill(JAIL, {"{seconds}": sec, "{dir}": str(self.d), "{wsldir}": dw.wsl_path(str(self.d))}) + list(cmd), capture_output=True, stdin=subprocess.DEVNULL)
    def go(self, agent, check, **k):
        c = dw.Dispatchward(self.home, {"a": {"run": agent}}, jail=JAIL); c.add({"id": "j", "goal": "g", "dir": str(self.d), "files": ["out.py"], "checks": [check], "agents": ["a"], "check_minutes": 1, **k}); s = c.step()
        with c.db() as d: return s, d.execute("SELECT note FROM jobs").fetchone()["note"]
    def test_nothing_gets_out(self):
        os.environ["DISPATCHWARD_SECRET"] = "x"; (self.d / "probe.py").write_text(PROBE); r = self.jailed("python3", "probe.py"); self.assertIn(b"ESCAPES []", r.stdout, r.stdout + r.stderr); self.assertEqual([p.name for p in self.d.iterdir()], ["probe.py"])
    def test_large_folder_needs_more_space(self):
        (self.d / "big.bin").write_bytes(b"x" * 40_000_000)
        code = W("open('out.py','w').write('x=42')"); check = ["python3", "-c", "import out,os;assert out.x==42 and os.path.getsize('big.bin')==40_000_000"]
        s, note = self.go(code, check, space_mb=16); self.assertEqual(s, "BLOCKED"); self.assertIn("space_mb", note); self.assertIn("no agent was started", note); self.assertFalse((self.d / "out.py").exists())
        self.home = self.home.with_name("home2"); s, note = self.go(code, check, space_mb=64); self.assertEqual(s, "REVIEW", note)
    def test_many_small_files_need_more_space(self):
        for i in range(4000): (self.d / f"f{i}").touch()
        s, note = self.go(W("open('out.py','w').write('')"), ["python3", "-c", "import out"], space_mb=16); self.assertEqual(s, "BLOCKED"); self.assertIn("files and folders", note)
    def test_odd_size_builds_no_jail(self):
        for x in ("20:", "20:0", "20:5x", "20:1;id"):
            with self.subTest(x): self.assertEqual(self.jailed("true", sec=x).returncode, 125)
    def test_pass_and_fail(self):
        for x, want in ((42, "REVIEW"), (41, "FAILED")):
            with self.subTest(x):
                s, note = self.go(W(f"open('out.py','w').write('x={x}')"), ["python3", "-c", "import out;assert out.x==42"]); self.assertEqual(s, want, note); self.home = self.home.with_name("home2"); (self.d / "out.py").unlink()
    def test_agent_code_cannot_touch_the_real_folder(self):
        s, note = self.go(W("open('out.py','w').write('open(\\'evil.txt\\',\\'w\\').write(\\'x\\')')"), ["python3", "-c", "import out"]); self.assertEqual(s, "REVIEW", note); self.assertEqual([p.name for p in self.d.iterdir()], ["out.py"])
    def test_hanging_check_is_stopped(self): self.assertEqual(self.go(W("open('out.py','w').write('import time;time.sleep(60)')"), ["python3", "-c", "import out"], check_minutes=.05)[0], "FAILED")
    def test_missing_program(self): self.assertEqual(self.go(W("open('out.py','w').write('x=1')"), ["no-such-program"])[0], "BLOCKED")
    def test_early_exit(self): self.assertEqual(self.go(W("open('out.py','w').write('import os;os._exit(0)')"), {"run": ["python3", "-c", "import out;print('OK')"], "expect": "^OK$"})[0], "FAILED")
    @unittest.skipUnless(NT, "Windows only")
    def test_planted_windows_program_does_not_run(self):
        shutil.copy2(r"C:\Windows\System32\where.exe", self.d / "p.exe"); outside = subprocess.run(JAIL[:JAIL.index("--exec") + 1] + [dw.wsl_path(str(self.d / "p.exe")), "cmd"], capture_output=True, stdin=subprocess.DEVNULL); self.assertIn(b"cmd.exe", outside.stdout, "control: it must run without the jail")
        self.assertNotIn(b"cmd.exe", self.jailed("./p.exe", "cmd").stdout); self.assertNotIn(b"cmd.exe", self.jailed("python3", "-c", "import subprocess;print(subprocess.run(['./p.exe','cmd'],capture_output=True).stdout)").stdout)
if __name__ == "__main__": unittest.main()
