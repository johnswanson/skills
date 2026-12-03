---
name: clojure-nrepl
description: Work at the REPL (design first by prototyping, then build; run the real code instead of reasoning from reading it), launch, use and safely tear down your own nREPL in a Clojure project, run clojure.test there quietly, and know how a warm REPL misleads. Use when a session or subagent needs to evaluate code or run tests and the project (or worktree) has no nREPL of its own, when several agents need REPLs at once, or when running tests in an nREPL.
---

# Working at the REPL

**Design, then build.** Design fully first, often by prototyping at the REPL: data shapes, small candidate
implementations, the assumptions they test. On a larger project this repeats top-down: write the code you wish
existed, then design each wished-for piece the same way. When a prototype gives a real answer (an API shape, a
measured number, a library quirk), write that answer into the design doc before you write the tests.

**Run the real code; do not reason from reading it.** For a question about runtime behavior (what this call returns,
which path runs, what reaches the database), instrument the real code path (`tap>`, a log line, a temporary
`println`, `:reload`) and run the real entry point. If you cannot run the code, label an answer composed from
reading it as a guess.

# Launching and managing your own nREPL

Use only an nREPL started in this worktree; if the worktree has none, launch your own. If you cannot launch one, say
so, and state that the code was not run.

**1. Launch it in the background, with its output in a logfile of its own**, so that concurrent agents never read
each other's output. Record the pid of the process. With the deps CLI and an alias that puts nREPL on the classpath:

```bash
clojure -M:<aliases> -m nrepl.cmdline > scratch/<task>-nrepl.log 2>&1 &
echo $! > scratch/<task>-nrepl.pid
```

Record the start time of that pid too: `LC_ALL=C TZ=UTC ps -o lstart= -p <pid>`.

`nrepl.cmdline` with no `-p` picks a free port. If the project's own `:nrepl` alias hardcodes a port, a second REPL
launched through that alias collides with the first; call `nrepl.cmdline` directly instead.

**2. Read the port from your own logfile**, never from `.nrepl-port`: whichever nREPL started last overwrites that
file.

```bash
grep "nREPL server started" scratch/<task>-nrepl.log
```

Poll for that line; do not sleep a fixed interval. Startup takes from seconds (warm deps) to a minute (cold).

**3. Evaluate only against the port of the nREPL you launched**:
`clj-nrepl-eval -p <your-port> --timeout <ms> "<code>"`. Do not run `--discover-ports` to find a port: that is how
you end up in another worktree's REPL.

`clj-nrepl-eval` is part of https://github.com/bhauman/clojure-mcp-light and is installed with bbin.

**4. Clean up after yourself when done, including on failure.** Stop your nREPL, and drop any database or other
resource that you created for it. Stop the nREPL by the pid that you recorded at launch, never by name, so that you
stop yours and not another agent's. Confirm the pid in one tool call, and stop it in another:

1. Confirm that the pid is still your nREPL: `LC_ALL=C TZ=UTC ps -p <pid> -o pid=,lstart=,command=`. The start time
   must be the one that you recorded at launch. Process ids are reused, and two nREPLs of one project have the same
   command line, so the start time is what tells yours from another's. If the start time differs, stop nothing, and
   report what `ps` showed.
2. Stop it: `kill <pid>`. Wait about 15 seconds, and send `SIGKILL` (`kill -KILL <pid>`, again alone in its own tool
   call) only if the process still runs.

Each `kill` command names one pid, written as a number, and does nothing else: no `&&`, `;` or pipe, no pid read
from a file or from `$(...)`, and no `pkill`, `killall` or `xargs kill`.

Also remove any worktree that you created for the work. Stop only processes that you or your subagents started.
Leave every JVM, database, and worktree that neither you nor your subagents created, and name them in your report,
so that your superior can decide.

**Fresh state.** To reset, do not scrub state by hand: stop the REPL (step 4), recreate what it depends on, and
relaunch.

**Resources.** A JVM holds hundreds of megabytes to gigabytes. Before you launch a REPL, check free memory and how
many JVMs already run (on Linux, `free -g` and `pgrep -c java`). Run one REPL per task, not per check. Stop it as
soon as the task ends or stalls. When several subagents each need a REPL, start only as many as memory allows, and
queue the rest. For every JVM, not only REPLs (heap caps, how many at once, a session that survives a runaway job),
see the `machine-resources` skill.

**Delegating REPL work to subagents.** Give each subagent its own logfile and port (and database, if any). State
teardown as mandatory in the prompt. Have each subagent append results to a file as it goes, not write them at the
end. When a subagent that you briefed stalls, its teardown has not run: find its JVM and stop it as step 4 says.

# A warm REPL misleads in specific ways

A warm REPL, one that has loaded code many times, holds state that the source no longer has:

- **Deleted vars survive.** `:reload` does not unmap them, so code that still calls a deleted function keeps working
  in the REPL and breaks everywhere else, and a deleted `deftest` still runs. Lint first (clj-kondo reports
  unresolved vars). For a namespace that lost definitions, `(remove-ns 'some.ns)` before
  `(require 'some.ns :reload)`.
- **Some forms do not redefine on reload.** `defonce` keeps its value; `defmulti` keeps its old dispatch function;
  a changed `defprotocol` or `defrecord` makes new classes, while old instances and extensions keep the old ones.
- **Load order hides missing requires.** A namespace that uses another without requiring it works in a REPL where
  the other was loaded first, and fails in a fresh JVM.
- **State persists between checks:** atoms, open connections, dynamic bindings set with `alter-var-root`, and caches
  (a memoized handler, a compiled route table, a template cache). When a change seems to have no effect, suspect a
  cache before you suspect the change.

Reload each changed namespace and the namespaces that depend on it, in dependency order. Run the full checks in a
fresh JVM at a fixed cadence (the calling skill says how often), and always before you report work as done. A
failure that appears only in the fresh JVM is real. A failure that appears only in the warm REPL can be stale state:
restart the REPL before you investigate that failure.

# Running tests in the nREPL

This pattern runs the `clojure.test` vars of a namespace and returns only the counts, which keeps test output out of
the eval result:

```clojure
(require 'some.test-ns :reload)
(let [results (atom {:pass 0 :fail 0 :error 0})]
  (binding [clojure.test/*test-out* (java.io.StringWriter.)
            clojure.test/report (fn [m]
                                  (when (#{:pass :fail :error} (:type m))
                                    (swap! results update (:type m) inc)))]
    (clojure.test/test-vars
     (vals (ns-publics 'some.test-ns))))
  @results)
```

To diagnose failures, extend the report function to `conj` `:fail-details` / `:error-details` onto the results atom.
Binding `*out*` / `*err*` does not silence a logging framework (log4j, logback). Rebinding `report` keeps
clojure.test's own output out of the eval result, because the replacement prints nothing.

`clojure.test/test-vars` runs the `:each` and `:once` fixtures registered in the namespace, but skips whatever global
setup the project's test runner does. If tests pass under the runner and fail in the REPL, look at that setup first.

Run tests in your nREPL, not in a per-run JVM, unless a fresh JVM is the point of the test.

Report a test run as pass, or as the failing tests with their output. Never write test or assertion counts into a
status file, plan, handoff, or commit message: a count is stale after the next change, and nothing checks it.

What a test asserts, and how to show that it can fail, is in the `writing-tests` skill.
