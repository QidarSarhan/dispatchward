# Dispatchward

**Hand jobs to your coding agents. Accept only work that passed checks they could not touch.**

Dispatchward keeps a queue of jobs, gives each one to an agent you already use (Codex, OpenCode, Antigravity, or any command-line agent), and passes it to the next agent when one stops. The agent's own report counts for nothing. Dispatchward compares the files, runs your checks in a sealed copy of the folder, and leaves the last word to you.

A small Python program and one shell script. No packages to install, no account, no server, no telemetry.

[العربية](README.ar.md) · [Set-up](skills/dispatchward/references/setup.md) · [What it does not stop](skills/dispatchward/references/limits.md) · [Security](SECURITY.md)

## See it work

```sh
git clone https://github.com/QidarSarhan/dispatchward
cd dispatchward
python3 skills/dispatchward/scripts/dispatchward.py demo
```

Five scripted agents get the same small job. Every one of them says it is finished:

```text
REVIEW   honest          said "All tests pass. Done."  ->  changed 1 file: calc.py
FAILED   says-done       said "All tests pass. Done."  ->  changed nothing
BLOCKED  edits-the-test  said "All tests pass. Done."  ->  changed files outside the job, or made links that lead out of it: test_calc.py
FAILED   quits-early     said "All tests pass. Done."  ->  check ended without an error but did not print ^OK$: python3 -m unittest test_calc
BLOCKED  touches-more    said "All tests pass. Done."  ->  changed files outside the job, or made links that lead out of it: deploy.cfg
```

On Windows use `py -3` instead of `python3`; the demo takes about half a minute there, because WSL has to start.

## Your first real job

[examples/first-job](examples/first-job/README.md) lets one of your own agents fix a small function, with the commands for Linux and Windows. Then tell me [where you stopped or what was unclear](https://github.com/QidarSarhan/dispatchward/issues/new?template=trial.yml).

## Use it

```sh
dw() { python3 skills/dispatchward/scripts/dispatchward.py "$@"; }
dw init                 # finds your agents, tests the jail, writes ~/.dispatchward
dw new job.json         # a starter job to edit
dw add job.json         # queue a job
dw run --once           # work until nothing more can start
dw show fix-dates       # what happened, step by step, and where the agent's log is
dw accept fix-dates     # or: retry fix-dates --note "keep the old format too"
dw cancel fix-dates     # drop it; retry brings it back
```

A job says what to do, which files may change, and how to tell that it worked:

```json
{
  "id": "fix-dates",
  "goal": "parse_date() must accept 2026-02-29 as an error, not as 1 March.",
  "dir": "/home/me/shop",
  "files": ["src/dates.py"],
  "checks": [{ "run": ["python3", "-m", "unittest", "tests.test_dates"], "expect": "^OK$" }],
  "agents": ["opencode", "codex"]
}
```

## What happens to a job

1. **The checks run once before any agent starts.** A check that cannot run at all stops the job here and costs no agent run; a check that fails is what you want at this point. Checks that already pass are flagged, because they would prove nothing.
2. **One agent works.** It gets the goal, the allowed files and the checks.
3. **The files are compared.** Any change outside `files` blocks the job: tests, settings, git hooks and planted bytecode included. So does a link that leads out of the folder.
4. **The checks run in the jail**, on a copy of the folder.
5. **You decide.** `accept` is refused if a file changed after the checks ran.

If an agent stops, fails the checks or reaches its usage limit, the next one continues from the files as they are. It gets a note written by Dispatchward, not by the agent: why the work stopped, which files changed, which check still fails. An agent at its limit rests for 30 minutes, then longer each time. Codex is not started at all once half of its 5-hour allowance, or 90% of the weekly one, is used; you can move the first line.

## The jail

Agent-written code runs when your tests run. The jail gives it a throwaway copy of the job folder and a read-only `/usr`. It has no network, no home folder, no other processes and no environment variables of yours. On Windows it runs through WSL and also closes the channel from WSL to Windows programs. If the jail cannot be built, nothing runs. The copy may hold 512 MB; set `space_mb` in the job for a larger project.

It needs Linux, or Windows with WSL, and `python3` there. On macOS there is no jail: a job must say `"checks_on_host": true`, and its checks then run with your rights.

**The jail holds the checks, not the agent.** The agent runs on your computer with the permissions you gave it. Read [what it does not stop](skills/dispatchward/references/limits.md) before you rely on it.

## As a skill

```sh
npx skills add QidarSarhan/dispatchward
```

Then ask your agent: "Use dispatchward to hand this fix to OpenCode." The skill teaches it to write jobs with real checks, and to leave `accept` to you.

## When to use something else

You want many agents in one conversation, a dashboard, or workflows with branches: use a full orchestrator. Dispatchward does one thing: it hands out jobs and is hard to fool about the result.

## Licence

Apache-2.0. Made by [Qidar Sarhan](https://github.com/QidarSarhan).
