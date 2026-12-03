# Verification

Every move passes three checks in order before it is committed. When a check fails, revert the move.

1. **Lint:** clj-kondo is clean and every symbol resolves; in TypeScript, tsc and eslint. This catches incomplete
   renames and missed free variables.
2. **The project's tests**, including the test written with this move, run the way the project runs them. This
   catches runtime errors that compile cleanly. For example, `(reduce + compute-total lines)` lints clean and passes
   `compute-total` as the initial value.
3. **The oracle:** the recorded behavior of the original code, replayed against the current code, at the per-move
   size in "Keeping pace".

The project's tests and the oracle run in separate processes. Neither can see the other's state.

## The recorded oracle

The original code runs once, in a JVM of its own, on generated cases, and what it does is saved as data. Each check
then runs the current code alone on the same cases and compares. The original and the refactored code never share a
JVM, so no state of one can reach the other, and no copy of the original code goes into the project. The tools are
`scripts/oracle.sh` and `scripts/recording.clj` in this skill's folder.

Everything lives in `oracle/` at the project root, outside the project's source and test paths, so the project's own
test runs never load it:

- `oracle/spec.clj`: the spec, namespace `oracle.spec`, with two vars.
  - `cases`: a test.check generator of one case. A case is plain data: printable and readable.
  - `fixed` (optional): a vector of hand-chosen cases, recorded before the generated ones. For code whose cases take
    seconds, choose them to cover the properties that matter, and replay only them per move (`oracle.sh replay -f`).
  - `observe`: `(fn [case] observation)`. It runs the code on the case and returns, as data, everything a caller can
    observe: the return value with its printed form (collection type and number type count: `[1]` is not `(1)`, `1`
    is not `1N`), printed output, exceptions (class and ex-data), and writes to storage through an in-memory
    stand-in. `contract.recording/attempt` captures one call. Never touch a real file, database or network service:
    observe them through fakes.
  - The spec's `ns` form requires every namespace that registers methods or extensions the code dispatches to (multimethod
    `defmethod`s, protocol extensions, plugins and drivers loaded at run time), so the recording and every replay
    see the same registries.
- `oracle/recording.edn`: the recording, one case per line, after a header that names the commit it was recorded
  from and the number of cases. A replay refuses a recording whose rows are not all recorded cases or whose count is
  not the header's, so a damaged recording cannot pass by checking fewer cases.

```clojure
(ns oracle.spec
  (:require [clojure.test.check.generators :as gen]
            [contract.recording :refer [attempt]]
            [billing.invoice :as invoice]
            [billing.db :as db]))

(def cases (gen/hash-map :customer gen-customer :lines (gen/vector gen-line 0 4)))

(defn observe [{:keys [customer lines]}]
  (let [d (db/new-db)]
    {:result (attempt #(invoice/process d customer lines))
     :stored @d}))
```

```bash
<this skill>/scripts/oracle.sh record -n 1000        # the original code: HEAD before the first move
<this skill>/scripts/oracle.sh replay -n 50          # the current code, per move
<this skill>/scripts/oracle.sh replay -f             # per move instead, when each case takes seconds: the fixed cases
<this skill>/scripts/oracle.sh replay                # every recorded case
```

When each case takes seconds, record few generated cases (`record -n 20`): the fixed cases are recorded first,
whatever N. `refactor prove-break -f` then replays only the fixed cases against each deliberate break.

The command that `oracle.sh` starts Clojure with needs the project's classpath and test.check. Store the command
once per worktree with `oracle.sh launcher COMMAND`; every later `record`, `replay`, `prove-break` and `finish` uses
it. `sh` reads it, so quotes and spaces work. `$ORACLE_CLJ`, when set, overrides the stored command. With neither, `oracle.sh` uses
`clojure -M`.

```bash
<this skill>/scripts/oracle.sh launcher 'clojure -Sdeps "{:deps {org.clojure/test.check {:mvn/version \"1.1.1\"}}}" -M:test'
<this skill>/scripts/oracle.sh launcher 'java -cp "$(cat classpath.txt)" clojure.main -i tools/fake-server.clj'
```

The stored command can be any command that takes `clojure.main`'s arguments, since `oracle.sh` only appends `-i` and
`-m`, so a project without `deps.edn` sets its own launcher. Use the Clojure version the project declares:
`recording.clj` runs on Clojure 1.10. The scripts put their scratch files (the worktree of the original commit, the
gate's log) in the repository's git directory, never in `/tmp`.

Cases run in order in one JVM, so state the code keeps between calls evolves the same way when recording and when
replaying. `record` runs the spec on the original commit in a temporary worktree; later recordings in the same run (new
generators, a new seed) come from the same commit, which the recording names. A new run records from HEAD, the code
as it found it, even when `oracle/` holds an earlier run's recording; `oracle.sh base` prints the commit a record
will use, and `-b` overrides it. Commit `oracle/` through the gate (`-p oracle`) once the gate's check is stored, and
again after recording anew.

### The TypeScript oracle

The same contract, for TypeScript and JavaScript: `scripts/recording.mjs` in place of `recording.clj`, run by
`oracle.sh` whenever `oracle/spec.ts` exists. On a TypeScript project, `refactor next` first asks for fast-check as a
committed dev dependency, then writes the spec's template.

- `oracle/spec.ts` exports:
  - `cases`: a fast-check arbitrary of one case. A case is plain data: what `canon.mjs` can encode and rebuild
    (objects, arrays, strings, numbers including `-0` and `NaN`, `undefined`, `null`, BigInt, Date, Map, Set).
    `record` refuses a case it cannot rebuild, such as a function or a class instance.
  - `fixed` (optional): an array of hand-chosen cases, recorded first.
  - `observe(case, { attempt })`: runs the code and returns everything a caller can observe; it may be async.
    `attempt(f)` awaits `f()` with `console` and `process.stdout`/`stderr` captured, and returns `{value, out, err}`
    or `{thrown, out, err}`. Never touch a real file, database or network service: build files in a scratch folder
    under the git directory, and observe services through fakes.
- `oracle/recording.jsonl`: the recording, one JSON line per case after a header, refused when damaged as in Clojure.
- Case i is the value fast-check's run i generates with the recording's seed, as `fc.assert` would: early cases are
  biased small, and case i does not depend on how many cases are recorded.

```typescript
import fc from "fast-check";
import { check } from "../src/check.js";
import { FAULTS } from "../src/check-faults.js";

export const cases = fc.record({
  faults: fc.array(fc.constantFrom(...FAULTS.map((f) => f.name)), { maxLength: 3 }),
  indexFile: fc.boolean(),
});

export async function observe(c: Case, { attempt }: { attempt: Attempt }) {
  const dir = scratchFolder();
  try {
    return { built: await attempt(() => build(dir, c)), result: await attempt(() => check({ folder: dir })) };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
```

Observations compare by `canon.mjs`'s encoding, which keeps apart what `JSON.stringify` merges or drops: `undefined`,
`null` and a missing key; `-0`, `NaN` and the infinities; Map and object; Set and array; Date and string; BigInt and
number; class instances by constructor name. Key order counts, because `Object.keys` and `JSON.stringify` show it:
`{a, b}` is not `{b, a}`. Exceptions compare by class and own enumerable properties, never by message: V8's messages
quote source expressions (`task.refs is not iterable`), and a rename changes them. `attempt(f, {messages:
true})` keeps a message where it is the contract. Shared references are not compared: an object reached twice encodes
twice.

`record` copies `oracle/` into the temporary worktree of the original commit, so the spec's relative imports reach the
original code, and installs the dependencies there from the lockfile (`bun install --frozen-lockfile`, `npm ci`, ...;
`$ORACLE_INSTALL` overrides). Each command runs in a process of `$ORACLE_TS` (default `bun`; `ORACLE_TS="npx tsx"`
for a project without bun). `refactor change` and `record -w` work as in Clojure. The performance oracle and the entity
check are Clojure only.

## When the code under refactoring is macros

A macro's output is code, so the oracle observes the expansion and what the expansion does. The spec needs all of
this:

- **Expand, then run.** Record `macroexpand-1` of each generated form, then evaluate the expansion in a fresh
  namespace (`create-ns` with a new name per case, `clojure.core` referred) and call what it defines.
- **Print with metadata.** Bind `*print-meta*` when printing an expansion: `:arglists` and `:tag` on a defined var are
  part of a `defn`-like macro's output.
- **Make gensyms stable.** Rename `x__123__auto__` and `G__123` symbols in order of first appearance, so two expansions
  that differ only in gensym numbers compare equal.
- **Strip positions.** Remove `:line` and `:column` from metadata and from error data; a move that shifts code changes
  them.
- **Keep the error chain.** Every error during expansion arrives as a `CompilerException`. Record the class and message
  of each cause in the chain, not only the outer class.
- **Treat expansion-time order as observable.** A macro that calls functions while it expands (to check arguments, to
  register things) does so in an order callers can see. Realize everything lazy inside the output capture.

Hazards a move can trip over:

- Syntax-quote resolves symbols in the namespace where the macro is defined, as `::k` does. Moving a macro to another
  namespace changes its output.
- `x#` is one symbol for every use inside one syntax-quote template, across calls.
- `&form` metadata (the caller's line, type hints) is an input: generate it.

## ClojureScript and `.cljc`

The oracle runs on the JVM, so it sees only the `:clj` side of a `.cljc` file. A move that touches `:cljs` code, or
code both sides share, is checked on the ClojureScript side only by the project's ClojureScript tests: put them in the
gate's check (`refactor next` says so when the project has `.cljc` or `.cljs` files). A macro that expands differently
for ClojureScript does so by testing `cljs.env/*compiler*` or `(:ns &env)`. On the JVM, the oracle can record the
macro's ClojureScript expansion: bind `cljs.env/*compiler*` to an atom, or call the macro's function with an `&env`
that has `:ns`, whichever the macro tests. The oracle cannot run that expansion; the ClojureScript tests do.

## Prove the oracle can fail

An oracle that cannot fail proves nothing. Before the first move, break the code deliberately several ways and
confirm `replay` reports each break: an operator, a boundary comparison (`>` to `>=`), a dropped effect, a changed
collection type. Undo each break before the next. Add generator cases at boundary values, and record again, until
every break is caught. For example, the breaks were caught only after the generator produced amounts of exactly 100.

The general rules for showing that any test can fail (controls, deliberate breaks, reverting a fix) are in the
`writing-tests` skill.

## Performance

The behavioral oracle cannot see a slide in speed, and cost tests with wide bounds catch only a large fixed cost: a
run that kept every test and the full oracle green once slowed its checked paths by 12-55%. When your superior says
performance matters, or the project publishes benchmarks, add a performance oracle next to the behavioral one.

`oracle/perf.clj`, namespace `oracle.perf`:

```clojure
(ns oracle.perf (:require [billing.invoice :as invoice]))
(def orders (vec (repeatedly 200 #(gen-order 42))))   ; prepared input: no generation inside a shape
(def shapes {:invoice-200-lines #(invoice/create orders)
             :credit-note       #(invoice/credit-note (first orders))})
(def tolerance 0.10)   ; optional: the slowdown a shape may show, default 10%
;; optional: (def reference (fn [] ...)), a fixed twin of the code kept in this file, which the run never changes
```

`oracle.sh perf record` times each shape on the commit the recording came from, interleaved round by round with the
reference, and writes `oracle/perf.edn`: each shape's median time as a ratio to the reference's, so machine load
cancels. `refactor next` asks for this recording once `oracle/perf.clj` exists; commit `oracle/perf.clj` and
`oracle/perf.edn` with the oracle. Every `refactor replayed` and `refactor finish` then runs `oracle.sh perf check`,
which fails when a shape is slower beyond the tolerance. The perf check does not run per commit: timing is too noisy
for that. On a failure, run `oracle.sh perf check` on the commits since the last full replay to find the commit that
slowed the shape.

When a shape is slower and the cause is not in sight, profile before guessing. A reflective call inside
`clojure.core` (`aclone` on an array, for example) is invisible to `*warn-on-reflection*` in the project's own
namespaces, and can cost microseconds per call.

## Keeping pace

Keep the checks of one move to seconds. The values in this table are defaults, not laws.

| Check | When | Budget |
|---|---|---|
| Execute the move | every move | the tool: under a second |
| Lint (clj-kondo on `src` and `test`; tsc and eslint on the project) | every move | milliseconds; seconds for tsc |
| The project's tests | every move | seconds |
| Oracle, small | every move | 50 cases |
| Oracle, every recorded case | every 10 gated commits (`refactor next` and the gate say when it is due; only `refactor replayed` resets the count), and before ending the run | 1000 cases |
| Grade the oracle with mutants | when it is recorded, and again when its generators change | never per move |

When a case takes seconds (a simulation, a solver), 50 generated cases take minutes at every move. Then replay a
small set of fixed cases per move instead (`fixed` in the spec, `oracle.sh replay -f`), chosen to cover what each
property depends on, and replay every case, generated ones included, at the periodic full replay and before ending
the run. Recording many slow cases is fine overnight; the per-move replay is what has to stay fast. Keep the per-move
replay under about a minute.

When a full replay fails, bisect the commits since the last full pass (`git bisect run` with the full replay).
Bisection assumes that a break stays broken; the small per-move replay catches a break that a later commit undoes.

## Running the checks in a warm REPL

This section is for Clojure. A TypeScript check always runs in a fresh process.

`oracle.sh replay` starts a JVM per check. Where start-up costs more than the checks (a large project), replay in a
REPL of your own instead, as the `clojure-nrepl` skill describes, and wipe the project before each replay: remove
every project namespace and load them again, so the replay starts from the state a fresh JVM has.

```clojure
;; once: (load-file "<this skill>/scripts/recording.clj")
(do (contract.recording/wipe! "billing." "oracle.")
    (load-file "oracle/spec.clj")
    (contract.recording/replay 'oracle.spec "oracle/recording.edn" 50))
```

The oracle gets a REPL of its own; the project's tests never run in it.

Do not wipe when the project fills a registry from namespaces it loads at run time (multimethods with `defmethod`s in
plugins or drivers, `requiring-resolve`): a wipe reloads only what the spec requires, so such a registry comes back
incomplete and the replay diverges for no fault of the move. Use `oracle.sh replay`, a fresh JVM, for every check in
such a project.

A wipe reaches everything the project defines in its own namespaces. It does not reach state the project puts
elsewhere (clojure.core's global hierarchy, `print-method`, the spec registry, Java statics, running threads), so the
full replay ("Keeping pace") always runs in a fresh JVM: `oracle.sh replay`. A failure that shows only in the fresh
JVM is real. A failure that shows only in the REPL is a leak of state outside the project's namespaces: restart the
REPL, then look.

Run one REPL per run, and stop it when the run ends or stalls (`clojure-nrepl`, "Resources"). Mutation grading in
parallel JVMs follows `machine-resources`: a heap cap on each, and only as many at once as memory allows.

## Verified and unverified moves

A move counts as a verified refactoring only when the oracle catches every mutant of the forms the move touched. A
mutant replaces one operator (`>` with `>=`, `+` with `-`), drops a `throw`, or drops an effect. `contract.mutate`,
in this skill's `assets/contract/mutate.clj`, makes those mutants. Grade in one JVM, with a wipe
before each mutant:

```clojure
(load-file "<this skill>/assets/contract/mutate.clj")
(require '[contract.mutate :as m] '[contract.recording :as rec])
(let [ms (m/mutants-of 'billing.pricing "src/billing/pricing.clj" ["coupon-discount" "line-total"])
      survivors (doall (for [[k mutant] ms
                             :when (do (rec/wipe! "billing." "oracle.") (load-file "oracle/spec.clj")
                                       (and (try (m/load-mutant! mutant) true (catch Throwable _ false))
                                            (:pass? (rec/replay 'oracle.spec "oracle/recording.edn"))))]
                         k))]
  {:mutants (count ms) :survivors survivors})
```

A mutant that a recording ten times larger still cannot tell from the original is equivalent and does not count.
When a mutant survives, the move is unverified, not failed: strengthen the generators, for example at a boundary
value, record again, and grade again. While working, grade only as often as "Keeping pace" says.

## Generators follow the contract

What the oracle generates is, in effect, the contract. Make the generators cover everything the contract allows, edge
cases included, and nothing that it rules out. Write them from the same stated contract as the docstrings.

- Too broad, and a legitimate category 2 move fails the oracle. For example, when the contract says that an email is
  a string or nil, a move may drop a nil check, and a generator that produces `false` rejects that move.
- Too narrow, and a broken move passes. The deliberate breaks ("Prove the oracle can fail") catch this.

**A contract on data needs evidence from the data.** When a contract constrains values that come from storage or
another system rather than from callers, it is a claim about that data. Back it with the schema or a query, or record
it as a hypothesis.

## The commit gate

Commit only through `scripts/gated-commit.sh`. It runs the checks and commits only when they pass. Before the checks
it runs `refactor check-move`, which checks: that setup is finished; the form of the subject; the number of forms
that the move changes (a definition inside `#?(...)` counts as that definition, and test files do not count); that
the oracle is current; and that clj-kondo's errors and warnings (tsc's and eslint's on TypeScript) have not gone up
from the lowest count that the run has reached. Lint is checked there, against that count, so the stored check leaves
lint out: a project with lint errors before the run can still commit moves. After the checks pass, when the run has
entities, `refactor check-entity` refuses a move that raises an entity's outside uses (`references/entities.md`).
Each `clojure` in the check is a process of its own:

```bash
G=<this skill>/scripts/gated-commit.sh
$G -c "clojure -M:test && <this skill>/scripts/oracle.sh replay -n 50"   # once
$G "Category 1: extract invoice-line (by hand)"
$G -p oracle "test: record the oracle from the original code"
$G "make test" "Category 1: rename local c to customer (by hand)"   # a one-off check instead of the stored one
```

On TypeScript, `refactor next` proposes the check from `package.json`: the format check and the project's test
script (`bun run test`, not bun's own runner `bun test`, so every test the project runs), then the oracle. tsc and
eslint stay out of the check, since the gate counts their errors and warnings; `refactor init` says which commands it
counts with (the project's own `tsc --noEmit` and `eslint` scripts where it has them as single commands).

```bash
$G -c "bun run lint-format && bun run test && <this skill>/scripts/oracle.sh replay -n 50"
```

With the oracle in a warm REPL, the check calls `clj-nrepl-eval` on that REPL's port. `clj-nrepl-eval` exits 0 even
when the evaluated code throws, so make the REPL code print `ORACLE-PASSED` only when the replay passed, and make the
check grep for it: `... && clj-nrepl-eval -p $PORT '<wipe, load, replay>' | grep -q ORACLE-PASSED`.

- The gate stages only the paths given with `-p` (default: the run's source paths and `test`, as `refactor paths`
  prints them), including files a move created or deleted there.
- The gate refuses before running the checks when files outside those paths have changed or are untracked. It
  ignores tool caches (`.clj-kondo/.cache`, `.lsp/.cache`, `.cpcache`), the run's working log (`run.log`) and the
  paths that `refactor ignore` lists. For untracked files, the refusal prints the `refactor ignore` command.
  Untracked files are not ignored by default: a move can create one that the check uses and the commit would leave
  out.
- On a failure the gate commits nothing, leaves the move in the working tree, and prints the command that reverts the
  move. Run that command, then redo the move. The command also deletes untracked files in those paths, which is safe
  in a worktree created for the run, and in place only when those paths had no untracked files when the run started.

The commit history is then replayable: checking out any commit and rerunning the checks must pass.

## Retiring the oracle

`oracle/` is scaffolding for the run. At the end, propose to your superior whether to delete it or keep it, for example
as a characterization test. Delete it only when the project's own tests cover every boundary it guarded.
