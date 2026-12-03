# Isolated runtimes for review agents

Terms:

- **Runtime**: what an agent uses to run the project's code and tests: a REPL, a test process, a dev server, a
  container. One agent owns it from start to teardown.
- **Database**: a database that the runtime writes to (an application database, a test database), if the project has
  one.

Every agent that runs code gets its own runtime and, if the project uses one, its own database, so that no agent can
change another agent's state. The coordinator assigns the resources in the agent's prompt. The agent never picks them
and never reuses another agent's.

The coordinator finds how to start a runtime against a database of its own, run tests in it, and clean up in the
project's skills and instructions (a skill for the project's REPL or test runner, or its `CLAUDE.md` or `AGENTS.md`),
and writes the commands into the review's `reviews/COMMON-CONTEXT.md`. For a Clojure project, the `clojure-nrepl`
skill has the launch and the teardown. When the project documents none, the coordinator asks its superior before
agents start. A command that starts the runtime follows "Launch" below: only the runtime's command goes to the
background.

## Run the code

Every claim about behavior rests on a run, not on reading (`references/run-the-code.md`).
This section says how to run code whose correctness depends on an engine: database drivers, isolation and permissions,
teardown, SQL dialects.

- Run against the real engine, at each version that the code supports where that is cheap: a container per engine and
  version, on non-default ports, capped in memory.
- When a runtime will not start, try the alternatives before you give up, and say which you tried:
  - another image or version;
  - on Apple silicon, an x86-only image in a separate Colima profile with Rosetta
    (`colima start -p <name> --vm-type vz --vz-rosetta`), which leaves the default VM and its containers alone.
    Starting a profile switches the Docker CLI's current context to it, and deleting the profile does not switch it
    back: note `docker context show` before, and restore it with `docker context use <it>` after you delete the
    profile;
  - a shared cluster or a cloud account that the user names;
  - injecting the failure in a test, where the engine's behavior is known.
- When none works, the claim says `read:` with the alternatives tried, and its Evidence is `Code reading` (in a
  follow-up round, its grade is UNVERIFIABLE). Write on the page, in the finding and in the Methodology document, that
  the review did not run the code, and who ran it (the author's runs are evidence, not a substitute). Tell your
  superior.
- For isolation code, the run includes an enumeration: as the isolated user, try every source of data that the engine
  offers (its table functions, external tables, system tables, scalar functions that read outside the query), compare
  each result with an admin's, and record each as refused, allowed or not tried.

## Assignment

For agent number `k` in a review of PR `<pr>`:

| Resource | Value |
|---|---|
| Port, if the runtime listens on one | `7900 + k` (check first with `lsof -nP -iTCP:<port> -sTCP:LISTEN`; skip a busy port) |
| Database, if any | `cr<pr>_a<k>`, a database of its own on the local database server |
| Log | `scratch/review-<pr>-<sha>/agents/a<k>/runtime.log` |
| Work folder | `scratch/review-<pr>-<sha>/agents/a<k>/` |

`SKILL.md` ("Resources") says how many runtimes run at once. Never run more than 6.

## Launch

This section and the next address the agent that owns the runtime.

Create the database. Then start the runtime, in these steps:

1. Change to your worktree with a `cd` of its own, in the same tool call as step 2, as in
   `cd <worktree>; <the command> > <log> 2>&1 &`. A `cd` in an earlier tool call does not hold: a subagent's shell
   starts each tool call in its first folder.
2. Start the runtime with the project's command, in the background, with its output in the log and its heap
   capped (the `machine-resources` skill). Put only the runtime's command in the background. A list of commands
   that is put in the background together, such as `cd <worktree> && <the command> &`, runs in a shell of its own,
   and the process id that you get is then the shell's.
3. Write the runtime's process id to `pid` in the work folder.
4. Run `ps -p <pid> -o pid=,command=`, and confirm that the command line is the runtime's. The teardown stops only
   the process whose id is in `pid`, and only when its command line is the runtime's.

Read the port from the log, never from a shared file at the project root, which the last started runtime
overwrites. Poll for the port; do not sleep a fixed time. Run code only against your own runtime. Initialize the
database only when the work needs it.

Prefer a long-lived runtime (a REPL, a watch-mode test runner) to a fresh process per test run. Use a fresh process
when that is the point of the check.

## Clean up after yourself, always, including on failure

Clean up everything that you started, as the project's instructions say: stop your runtime, and drop your database.
Remove no worktree: the coordinator creates the worktrees and removes them. Stop a process by the process id that you
recorded, never by its name, in two tool calls:

1. Read the pid from the work folder, and confirm that it is the runtime: `ps -p <pid> -o pid=,command=`. If the
   command line is not the runtime that you started, stop and report it; kill nothing.
2. In a separate tool call, with the number written out: `kill <pid>`.

Put no `&&`, `;` or pipe around the kill. Do not use `pkill`, `killall` or `xargs kill`, and do not read the pid from
a file or from `$(...)` in the same command as the kill: a compound kill command can take down the whole machine. Drop
the database the same way: one plain command in its own tool call.

Touch nothing that another agent or another review started. Name such processes in your report. In your final message,
state what you stopped and removed.

## Option: a Clojure nREPL

For a Clojure project, the runtime is an nREPL. The `clojure-nrepl` skill has the launch, teardown and test patterns,
and the ways in which a warm REPL misleads. In short:

- Read the port from the log line "nREPL server started", never from `.nrepl-port`.
- Evaluate only against your own port. Never discover ports: discovery finds the REPLs of other worktrees.
- `:reload` does not remove deleted vars (use `remove-ns`), and `test-vars` skips the runner's fixture setup.

The project's own skills list its further traps.
