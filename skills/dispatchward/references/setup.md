# Set-up

`init` writes two files to `~/.dispatchward` (or the folder given with `--home`, before the command). It never overwrites them.

## agents.json

```json
{
  "opencode": {
    "run": ["/usr/bin/opencode", "run", "{brief}", "--dir", "{dir}"],
    "env": { "OPENCODE_CONFIG_CONTENT": "{\"permission\":{\"edit\":\"allow\",\"bash\":\"deny\"}}" }
  }
}
```

| Field | Meaning |
|---|---|
| `run` | program and arguments. `{brief}` is the job text, `{dir}` the folder, `{jsondir}` the folder with forward slashes, safe inside a JSON text. The agent starts in the job folder and must finish by itself |
| `env` | extra environment variables |
| `minutes` | time limit for this agent |
| `limit` | pattern for the agent's own "usage limit" message, looked for in its last 30 lines |
| `usage`, `start_below` | a command that prints the percentage already used, and the highest value at which the agent may start (default 50). If the number cannot be read, the agent waits |

For Codex, `init` sets `usage` to `codex_usage.py`. It reads the session files Codex keeps on this computer, prints the used part of the 5-hour allowance, and counts 90% of the weekly one as full. It cannot see use from other devices until Codex runs here again. Change `start_below` to keep more or less for yourself.

`init` knows Codex, OpenCode and Antigravity (`agy`). For any other agent, add its non-interactive command. On Windows name the real program, not a `.cmd` file: those cut a text of several lines.

## jail.json

The words placed before every check. `{seconds}`, `{dir}` and `{wsldir}` are filled in. When a job sets `space_mb`, `{seconds}` carries it too, for example `600:2048`; a jail of your own must understand that form.

- **Linux:** `["sh", "/path/jail.sh", "{seconds}", "{dir}"]`
- **Windows:** `["wsl", "-u", "nobody", "--exec", "sh", "/mnt/c/path/jail.sh", "{seconds}", "{wsldir}"]`

`jail.sh` needs `unshare`, `setpriv`, `prlimit`, `mount`, `pivot_root` (package util-linux) and `python3`. It refuses to run as root.

**"could not build the jail" on Ubuntu 23.10 or later:** the system may forbid user namespaces to ordinary programs. An administrator can allow them with `sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0`. That loosens a protection for the whole computer, so decide it knowingly.

**A check program is not found:** the jail sees only `/usr`. Tools in a home folder, a virtual environment outside the project, or `/opt` are not there. Install them under `/usr`, inside WSL on Windows.
