# Changelog

## 0.1.3

- Fixed: when an agent stopped at once, for example because of an invalid API key, `show` said only "changed nothing". It now prints the last line of each agent's log.
- New: `examples/first-job`, a small real job for your own agent, with the commands for Linux and Windows.
- `add` confirms the job and names the next command. The starter job from `new` now also checks for the final `OK`.

## 0.1.2

- Fixed: a job folder larger than 512 MB, or with more than about 100,000 files, could not be checked, and the message did not say why. A job can now set `space_mb`, and the message gives the size found and the size allowed.
- New: `cancel ID` drops a job that is not running. `retry` brings it back.
- New: `new FILE` writes a starter job file for you to edit. It never overwrites a file.

## 0.1.1

- Fixed: every OpenCode job inside a git repository was blocked, because OpenCode keeps a marker file in `.git`. Only the parts of `.git` that can run something are watched now.
- New: `init` gives Codex a usage check. It reads the session files Codex keeps on this computer and does not start Codex when half of the 5-hour allowance is used, or 90% of the weekly one.

## 0.1.0

First version: job queue, hand-over between agents, allowed files, jailed checks on Linux and Windows with WSL, checks before the work, `init`, `show` and `demo`.
