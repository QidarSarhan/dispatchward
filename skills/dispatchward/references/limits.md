# What Dispatchward does not stop

- **The agent itself.** It runs on your computer with the permissions you gave it. Dispatchward sees changes in the job folder only, and only after the agent has finished. Use the agent's own sandbox.
- **Code that cheats on purpose.** Your tests and the agent's code run in one process. Code can print the line that `expect` looks for. `expect` stops an early exit, not a forger. Read the change before you accept it.
- **Weak checks.** Work that passes a poor test is still poor.
- **A flaw in the Linux kernel.** The jail uses kernel namespaces and a socket filter. It is not a virtual machine.
- **Heavy use of the computer.** Time, file space (512 MB, or `space_mb`), processes and memory per process are limited. Total memory is not.
- **Very large folders.** The whole job folder is copied into memory for every check. If it does not fit in `space_mb`, the job is blocked before any agent starts. For a very large project, point `dir` at the part the job needs, if the checks can run there.
- **What agents print.** Their output is kept in `logs` in the settings folder until you delete it, and it may contain private data.
- **Things it does not look at.** Empty folders and file permissions. Inside `.git` only what can make git run something is watched: hooks, settings, attributes and the files that point to another repository. Commits, branches and an agent's own markers there are not.
- **Edits by you during a job.** They count as the agent's changes.

Jailed checks have no network. Checks that need one must run on the host (`checks_on_host`), and then agent-written code runs with your rights.
