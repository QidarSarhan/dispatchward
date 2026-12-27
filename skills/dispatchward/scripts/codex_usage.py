#!/usr/bin/env python3
"""Print the percent of the Codex 5-hour allowance already used, rounded up. Standard library only."""
import argparse, datetime, json, math, os, pathlib, sys, time

FILES, TAIL = 120, 3 * 1024 * 1024

def number(v): return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

def reading(obj, now):
    if not isinstance(obj, dict) or not isinstance(obj.get("timestamp"), str) or not obj["timestamp"].endswith("Z"): return None
    p = obj.get("payload")
    if not isinstance(p, dict) or p.get("type") != "token_count": return None
    rl = p.get("rate_limits")
    if not isinstance(rl, dict): return None
    pri, sec = rl.get("primary"), rl.get("secondary")
    if not isinstance(pri, dict) or not number(pri.get("used_percent")): return None
    try: when = datetime.datetime.fromisoformat(obj["timestamp"][:-1] + "+00:00").timestamp()
    except ValueError: return None
    used = pri["used_percent"]
    if number(pri.get("resets_at")) and pri["resets_at"] <= now: used = 0
    if isinstance(sec, dict) and number(sec.get("used_percent")) and sec["used_percent"] >= 90 and number(sec.get("resets_at")) and sec["resets_at"] > now: used = 100
    return when, used

def files(root):
    found = []
    for folder, _, names in os.walk(root / "sessions"):
        for name in names:
            if name.endswith(".jsonl"):
                p = pathlib.Path(folder, name)
                try:
                    if p.is_file(): found.append((p.stat().st_mtime, p))
                except OSError: pass
    return [p for _, p in sorted(found, key=lambda x: x[0], reverse=True)[:FILES]]

def scan(path, now):
    best = None
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END); f.seek(max(0, f.tell() - TAIL)); data = f.read()
    for raw in data.splitlines():
        try: obj = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError): continue
        r = reading(obj, now)
        if r and (best is None or r[0] > best[0]): best = r
    return best

def main():
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument("--home", default=os.environ.get("CODEX_HOME") or str(pathlib.Path.home() / ".codex"))
    root = pathlib.Path(ap.parse_args().home); found = files(root)
    if not found: print(0); return
    now, best = time.time(), None
    for p in found:
        try: r = scan(p, now)
        except OSError: continue
        if r and (best is None or r[0] > best[0]): best = r
    if best is None: sys.exit("codex_usage: no usable reading in session files")
    print(math.ceil(best[1]))
if __name__ == "__main__": main()
