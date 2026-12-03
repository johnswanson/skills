---
name: legacy-refactoring
description: Improve tangled existing code that is too complex to understand up front, through small behavior-preserving moves that are each verified mechanically and committed alone, until the design becomes visible. Use when asked to refactor, detangle, untangle, clean up or simplify legacy, inherited or organically grown code, or to understand code nobody understands by refactoring it. Tools for Clojure and TypeScript; the method applies to any language with a refactoring engine and property tests.
---

# Legacy refactoring

Improve code you do not yet understand by applying one small transformation at a time. A tool and a check prove that
each transformation keeps behavior; your understanding never does. Understanding of the whole is an output of the
process, not a precondition.

- **Move:** one named transformation (rename, extract function, introduce accessor), executed by a tool where one
  exists, checked, and committed alone.
- **Oracle:** the original code's behavior, recorded once as data on generated cases and replayed against the current
  code at every check. The original and the refactored code never share a process.
- **Gate:** `scripts/gated-commit.sh`, which runs the checks and commits a move only when they pass.

Where this run stands now, from `scripts/refactor next`:

!`"${CLAUDE_SKILL_DIR}/scripts/refactor" next 2>&1 || true`

## Principles

- **The history is the deliverable.** It exists so that your superior can read, bisect and replay the run one move at a
  time. Code that reaches a good shape through a rewrite fails the method, even when every test passes.
- **Batch one move, never several.** As understanding grows, apply one kind of move to many sites in one commit
  (every caller of a renamed var). Never make a commit that mixes different moves, and never a rewrite.
- **Form no opinion about code you have not read.**
- **The gate proves a move; a tool speeds it up.** Use a tool where one covers the move, above all across files: a
  var rename through clojure-lsp, a form moved between namespaces through clj-surgeon, a TypeScript rename or
  extraction through the language service. Make local moves by hand. `references/tools.md` has the list.
- **Stop at the edge of refactoring.** Propose a behavior change or a design decision with its rationale; never make
  one silently.

## Three categories of move

Classify every move before making it.

| Category | What makes it safe | Handling |
|---|---|---|
| 1. Safe anywhere | A general law of the language | Tool executes; checks; one commit |
| 2. Safe in this context | A fact about the surrounding code | State the contract in the extracted function; a unit test records the proof |
| 3. Behavior change | Nothing: behavior changes | Propose it; do not commit it as a refactoring |

`references/moves.md` has the catalogue of moves and the Clojure and TypeScript hazards that turn an apparently safe
move into a behavior change. Read it before the first move.

When the mandate (Setup, step 1) allows behavior changes and your superior approves one, make it as one commit inside the
run, with every other check still on:

1. Make the change in `src/`.
2. Run `scripts/refactor change`. It proves that the recording fails on the change, re-records the same cases from
   the changed code, and counts the cases that changed.
3. Read a few of the changed cases.
4. Commit code and recording together:
   `scripts/gated-commit.sh -p "src test oracle" "Category 3: <the change> (<tool>)"`.

## Rules the tools enforce

`scripts/refactor` and the gate enforce these rules. Each refusal says what to do next; follow it.

- **Every commit goes through the gate,** setup commits included. `refactor init` installs a git hook that refuses
  any other commit.
- **One move per commit.** The gate refuses a commit that changes more forms than a move touches, unless the subject
  names a batch of one kind of move (`batch: ...`), a rename, a move between namespaces, or replacing copies. Forms in
  test files (`*.test.ts`, `*.spec.tsx`, `*_test.clj`, `__tests__/`) do not count, so a category 2 move commits the
  test that proves it in the same commit.
- **The message names the move:** `Category N: <move> (<tool>)` or `(by hand)`, optionally after a label the task
  asks for (`refactor: Category 1: ...`, `docs: Category 1: ...`, `docs: batch: Category 1: ...`). A var or
  namespace renamed by hand needs the tool's refusal in the parentheses. The gate commits the move alone as the
  subject, and the category and the tool as trailers (`Move: safe anywhere (category 1)`, `Made-with: by hand`).
- **The oracle stays current, and lint errors and warnings never go up.**
- **An entity's outside uses never go up** once `refactor entity` declares it (`references/entities.md`).
- **The breaks prove the current spec.** A break proven against an older `oracle/spec.clj` (or `spec.ts`) does not
  count.

One rule no tool can check: **an edit changes only what its move names.** The one exception is an idiom swap: a
known idiom equivalence that is a law holding in general may share the commit with a move (`references/moves.md`,
"Known idiom equivalences may ride along"). Never write a file or a definition from scratch, never replace a function
body or a namespace in one edit, and never change code through a script that rewrites a file. Splitting a namespace
is a sequence of moves.

## Setup, before the first move

1. **Ask for the mandate** if your superior has not given it: refactoring only (the default), or refactoring plus behavior
   changes your superior approves case by case.
2. **Work where commits are allowed:** in a worktree, or in place when your
   superior or the task already says to commit each step there. Otherwise ask before the first commit.
3. **`scripts/refactor init` switches the tools on.** If it has not run, run it yourself; it detects Clojure or
   TypeScript (`--lang` and `--src` override the language and the source paths). Then run `scripts/refactor next`, do
   the step that it prints, and repeat until it prints `ready`. The steps cover the oracle (write `oracle/spec.clj`
   or `oracle/spec.ts`, record it from the original code, prove three deliberate breaks are caught), the gate's
   check, and the first commit. The judgment in these steps is yours: what a case is, and what a caller can observe
   (`references/verification.md`, "The recorded oracle").
   When your superior says performance matters, or the project publishes benchmarks, also write `oracle/perf.clj`
   (`references/verification.md`, "Performance"): the full replays then check speed too.
4. **Keep a working log in `run.log`** at the root of the working directory: your notes, never committed. The gate
   refuses a commit while other files outside the paths it stages are changed or untracked. For files that stay
   uncommitted, such as files the program writes as it runs or reports you keep at the root,
   `scripts/refactor ignore logs/ NOTES.md` lets the gate ignore them; the gate's refusal prints that command.

## The loop

Repeat until the next improvement is a behavior change or a design decision:

1. Read on from where you stopped, or survey the whole when understanding allows batching.
2. Pick the next move and its category. Note in `run.log` what made it the next move.
3. Execute it: with the tool where one covers the move, by hand otherwise.
4. Commit it: `scripts/gated-commit.sh "<message>"`, with a body saying what you noticed, in the same argument
   (`$'Category 1: ...\n\n<body>'`). When the gate refuses, do what it says. When its checks fail, revert with the
   command it prints and redo the move. Never fix forward.

   ```
   Category 1: extract invoice-line (by hand)
   Category 1: rename local amt to subtotal (by hand)
   Category 1: rename var billing.invoice/calc to billing.invoice/line-total (clojure-lsp rename)
   Category 1: move has-email? into billing.customer (clj-surgeon extract! --into-existing)
   Category 1: rename function upper to upperOrNull (ts-refactor rename)
   Category 2: extract apply-discount, nil amount out of contract (by hand)
   ```
5. Run `scripts/refactor next` now and then: it says when a full replay is due.

## Removing duplication

Removing duplication is part of the run, not a cleanup for later. Once the naming moves have made the code readable,
find duplication mechanically, judge each candidate, bring the copies together move by move, then extract the shared
version once and replace each copy with a call (`references/duplication.md`). Unify copies that have diverged, with
the divergence as a parameter, and ask your superior whether the divergence is intended.

## Defining an entity

An entity is a kind of value that one part of the code makes and defines, such as an order and its lines
(`references/entities.md` has the terms). A caller that reads the keys of a map that another namespace builds knows
the map's representation: `(filter #(= :backordered (:status %)) (:lines order))`. Define the entity when the
discriminator search (`references/duplication.md`, step 1) marks a family of values as tested across namespaces, or
when you add the first accessor for one kind of map. The entity check runs in the Clojure oracle only.

1. Write the declaration, `design/entities/<name>.clj` (`references/entities.md`): the entity's owner, the edges, and
   the operations, each operation named for a question that callers ask.
2. Run `scripts/refactor entity design/entities/<name>.clj`. From then on the gate refuses a move that raises the
   count of outside uses.
3. Move one use at a time behind an operation. `refactor next` names the next use.

**An operation answers a question; a getter only moves the leak.** Callers that compare `(line-status line)` with
`:backordered` still know the statuses. Ask what the caller wants to know: `(backordered-lines order)`. With the
declaration in place, the discriminator search lists each test of an operation's result against constants in another
namespace as a leak behind an operation; run the search again after the uses are moved.

## Ending a run

Collect everything that waits on your superior and present it at once:

- proposed behavior changes (category 3), with what changes for callers;
- questions for your superior, and each divergence turned into a parameter;
- moves you stopped on, and why;
- duplication removed, judged not to be duplication, or left;
- candidate future moves;
- what to do with `oracle/` (`references/verification.md`, "Retiring the oracle").

Write these items, with the commit range of the run, to `.agent-records/legacy-refactoring-<date>.md` at the root of
the main checkout (in a worktree, the first entry of `git worktree list`), or elsewhere with `refactor finish --record
PATH`. Then run `scripts/refactor finish`: it checks that every commit went through the gate and that a full replay
passes, and removes the hooks and the gate's stored check. A run that only measured an entity ends with `refactor
finish --audit`. Stop your REPL, and delete `run.log` once everything in it is in the record.

## When the design becomes visible

The moves show what the code does. A contract designed top-down is a wish: it says what callers need. The two meet
once the structure is visible.

- **Wish top-down only above the frontier of code already read.**
- **A contract serves every caller, not only the one being read.** Weakening it needs evidence from every call site.

A failed check against a wished-for contract is not a bug to fix. Classify it: the wish was wrong, or meeting the
wish is a behavior change to propose, or another caller depends on the behavior that the wish would drop.
