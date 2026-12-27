# Changelog

## 0.1.1

- Fixed: every OpenCode job inside a git repository was blocked, because OpenCode keeps a marker file in `.git`. Only the parts of `.git` that can run something are watched now.
- New: `init` gives Codex a usage check. It reads the session files Codex keeps on this computer and does not start Codex when half of the 5-hour allowance is used, or 90% of the weekly one.

## 0.1.0

First version: job queue, hand-over between agents, allowed files, jailed checks on Linux and Windows with WSL, checks before the work, `init`, `show` and `demo`.
