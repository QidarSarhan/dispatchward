# Your first real job

One of your own agents fixes a small function. Four of its five tests fail at the start. The agent may change `slug.py` and nothing else.

You need Python 3.10 or later and one coding agent that already works in your terminal. The checks need Linux, or Windows with WSL.

Run everything from the top folder of the repository.

**Linux**

```sh
dw() { python3 skills/dispatchward/scripts/dispatchward.py "$@"; }
```

**Windows (PowerShell)**

```powershell
function dw { py -3 skills\dispatchward\scripts\dispatchward.py @args }
```

**Then, on both**

```sh
dw init
```

`init` prints the agents it found. Open `examples/first-job/job.json` and put one of those names in `"agents"`, inside the brackets: `["codex"]`. This run uses some of that agent's allowance.

```sh
dw add examples/first-job/job.json
dw run --once
dw show first-job
```

| You see | It means |
|---|---|
| `REVIEW` | Only `slug.py` changed and the tests passed in the jail. Read the change, then run `dw accept first-job`. |
| `FAILED` | The agent changed nothing, or a test still fails. Read the "it ended with" line: a missing key or an unknown model shows up there. |
| `BLOCKED` | The agent touched another file, or the checks could not run. `show` says which. |

To start over: `git checkout examples/first-job/slug.py`, delete any extra file the agent left in the folder, then `dw retry first-job`. The queued job keeps the agent it was added with; for another agent, change the `id` and `agents` in `job.json` and add it again. An accepted job cannot be retried; give the job another `id` instead.

**macOS:** there is no jail yet. Add `"checks_on_host": true` to the job only if you accept that the tests run with your rights.

## Tell me how it went

[Five short questions](https://github.com/QidarSarhan/dispatchward/issues/new?template=trial.yml). "I stopped at step two" is as useful as "it worked".
