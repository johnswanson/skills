---
name: machine-resources
description: Keep the machine, and the session that runs the agents, alive when agents start memory-heavy or many processes (JVMs, test suites, mutation runs, builds, parallel agents that each run these). Cap each process, budget how many run at once, and start the session under one memory cap, so that a runaway job dies and the session goes on. Use before starting such processes or a long or unattended run, when briefing agents that will start them, and after the machine ran out of memory. Linux with systemd, and macOS.
---

# Machine resources

Each of the three numbered parts is a defense, and each catches what the one before it misses.

## 1. Cap each process

- **JVMs.** A JVM's default maximum heap is a quarter of the RAM, so four JVMs may claim all of it. Set the cap for
  every JVM of a project in the project's Claude Code settings (`.claude/settings.json`, or
  `.claude/settings.local.json` for one machine):

  ```json
  "env": {"JDK_JAVA_OPTIONS": "-Xmx4g -XX:MaxMetaspaceSize=1g"}
  ```

  - Every `java` launcher reads the variable, however the launcher is started: from a script, `bash -c`, a Python
    `subprocess`, or `clojure`. An `-Xmx` on the command line takes precedence.
  - After you change the setting, start a new session.
  - The JVM prints `NOTE: Picked up JDK_JAVA_OPTIONS: ...` on stderr, so a test that compares stderr exactly sees
    that line.
  - A JVM's resident size is its heap plus metaspace, threads, and code. Budget about 1.5 times the `-Xmx`.
  - Metaspace has no limit by default. Code that defines classes again and again (evaluating a type definition per
    test, reloading namespaces) grows it without bound. `MaxMetaspaceSize` turns that growth into an
    `OutOfMemoryError: Metaspace` in that one JVM.
- **Node:** `NODE_OPTIONS=--max-old-space-size=4096` (in MiB).
- **Other processes** (Python, native code) have no such setting. Contain them (part 3).

## 2. Budget how many run at once

Before you start heavy processes, look at what is free and what already runs:

- Linux: `free -g` and `pgrep -c java`.
- macOS: `memory_pressure` and `pgrep java | wc -l`.

The budget is the available memory less a reserve for the session, editors, and the user's other work. Reserve a quarter
of the RAM, but no more than 12 GB: min(12 GB, ¼ × RAM). Run at most budget ÷ (1.5 × the per-process cap) heavy
processes at once, and queue the rest. Count processes too: a run that forks one process per item can reach hundreds.

When you brief an agent that may run things in parallel (shards, `xargs -P`, a loop of `&`), put the numbers in the
brief: "at most K JVMs at once, each with -Xmx4g". A parallelism taken from the number of cores (`xargs -P "$(nproc)"`,
a test runner that starts one worker per core) is not the number that fits in memory.

## 3. Contain the session

Start the session under `bounded`, a script in this skill's folder:

```bash
/path/to/machine-resources/bounded -- claude
```

Every process that the session starts, at any depth, shares the one cap. When the processes together go over the cap,
the largest dies.

- `--mem` takes a number of bytes, a number with K, M, G, or T, or a percent of the RAM. The default is the RAM less
  the reserve of part 2: RAM − min(12 GB, ¼ × RAM).
- `--tasks N` caps the number of processes (on Linux with systemd only).

**On Linux with systemd,** `bounded` runs the command in a transient user scope with these settings:

- `MemoryMax`: the cap, which the kernel enforces at once.
- `MemorySwapMax=0`: no swap, so the scope fails fast instead of thrashing, and systemd-oomd's swap rule never
  picks it.
- `OOMPolicy=continue`: under the default (`stop`), systemd ends the whole scope a moment after the kernel kills
  one process in it, which would end the session as well.
- `ManagedOOMPreference=avoid`: systemd-oomd's memory-pressure rule picks the scope last.

The scope needs a systemd user manager that has the memory controller: `cat
/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/cgroup.controllers` must list `memory`. Without
one, `bounded` in its default mode (`--mode auto`) falls back to the watch that it uses on macOS (below).

- **A job's own scope escapes the session's cap.** A command inside the session that runs `systemd-run --user
  --scope` gets its own cgroup, outside the session's. Set that command's own cap on its scope.
- **A cap shared by several sessions is a slice.** Set the cap once with `systemctl --user set-property NAME.slice
  MemoryMax=SIZE MemorySwapMax=0`. Run each job as `systemd-run --user --scope --slice=NAME.slice -p
  OOMPolicy=continue -- CMD`.

**On macOS** there are no cgroups, so `bounded` watches instead. Every half second it sums the resident memory of the
command's processes, and, when the sum is over the cap, it kills the largest process other than the command itself,
or the command when the command is the only process left. The watch is weaker than a cgroup in three ways:

- an allocation faster than the poll gets ahead of it;
- a process that calls `setsid` and leaves its parent escapes;
- resident memory does not count macOS's compressed memory.

On macOS, the watch mode (`--mode watch`) is unverified. For a hard cap on macOS, run the heavy jobs in a
container with a memory limit (`docker run --memory 8g ...`).

**Why not a hook.** A PreToolUse hook that reads the Bash command's text misses a JVM that a script, `bash -c`, or a
Python subprocess starts. A hook that rewrites every command to run inside a scope breaks the permission checks:
Claude Code makes them on the rewritten text, so allowlisted commands need approval, and an allow rule for the
wrapper approves every command. Containing the whole session has neither problem.

## Stopping what you started

Stop a process by its pid. Get the pid when you start the process, or from the port that the process listens on
(on Linux, `ss -ltnp`; on macOS, `lsof -nP -iTCP:<port> -sTCP:LISTEN`). Do not stop processes by a pattern
(`pkill -f`, or `pgrep -f` piped to `kill`): the pattern also matches the shell command that contains it, and other
sessions' processes with the same words.

## When a process was killed

The symptom is exit code 137, or "Killed" in the output.

- Linux: `journalctl -k --since -1h | grep -i oom` shows the kernel's kill and the cgroup it was in. Reading the
  journal may need the `systemd-journal` group.
- macOS: `~/.local/state/bounded/log`. `bounded` logs each kill there, never to the terminal.

Lower the number of processes that run at once, or the per-process cap. Raise the session's cap only when the budget
in part 2 allows it.

## Tests

```bash
cd /path/to/machine-resources && python3 -m unittest test_bounded
```
