# Test-writer brief

Fill in the bracketed parts, and give the text below the line to one agent per group of test files. `[skill]` is the
folder of `SKILL.md`.

---

Before anything else, load the `interpreting-instructions`, `clear-communication`, and `writing-tests` skills with the
Skill tool, one call each.

**Goal.** For each assigned finding, write one test that asserts the correct behavior and fails on the reviewed code
for the reason that the finding gives. Do not change production code. The `writing-tests` skill has the rules that
make a test prove a finding (controls, predicted outcomes, no vacuous passes); follow it where this brief is silent.

**The code.** Work in the review worktree at `[path]`, checked out at the reviewed commit `[sha]`. You may edit only
these files: `[list]`. Other agents are editing other test files now. Leave your changes unstaged. Run no git command
that changes state.

**Findings.** [For each: the plain-language statement, the source report and finding number, the basis, and what a
failing test should show.] Read the cited report sections and the code that they cite before you write a test.

**Basis.** Each finding is marked:
- **PR**: the correct behavior follows from what the PR states it does. If the PR does the opposite on purpose (a
  docstring says so, or one of its own tests pins it), report it: the finding becomes Settled, or an Open Question if
  the review doubts the choice.
- **target**: the correct behavior follows from an external design input ([path to the target]). Write the test
  anyway, with a test description that states the target behavior plainly, and record "basis: target".

**Outcomes, all valid:**
- **FAILS-AS-EXPECTED**: the failure (assertion or exception) is the problem that the finding describes.
- **GAP-TEST**, only for a finding of the form "no test pins this behavior": the test passes on the reviewed code and
  fails with the PR's change reverted. Show both runs. Revert the change only in your own worktree at
  `[path, when the group has such a finding]`.
- **DISPROVEN**: the test of any other finding passes, so the finding is wrong. Keep the test text in
  `[workspace]/tests/disproven/<finding>.<ext>` (not in the repository file), with what you ran and observed.
- **FAILS-DIFFERENTLY**: investigate until the failure is the finding's, or say what the finding got wrong.
- **SKIPPED**: not testable deterministically, or the correct behavior is a product decision. Say which.

A failure caused by test setup proves nothing; read the failure output every time. For a race, force the order of
operations (redefinitions, promises) and run the test at least three times; all runs must agree. Where useful, show
that the test is about the defect with a control: a temporary fix that makes the test pass, removed afterwards. Make
the fix in your runtime only (a REPL redefinition), or in your own worktree when this prompt names one. Where you can,
keep a control assertion in the test itself (the same actor in a state where the code is correct), so that a later
round can tell "fixed" from "test broke".

**Standards.** Write tests as the project writes them: follow its test-writing skills and its instructions
(`CLAUDE.md`, `AGENTS.md`), and the conventions of the file that you edit; reuse its helpers, fixtures, and naming.
Repair and lint each file that you change with the tools that the project and the user's instructions name. A
formatter can change code that you did not touch: check `git diff` afterwards, and restore any hunk that is not yours.
Test descriptions state the behavior, tersely. No comments that narrate the review. Give each test a name that is
unique in the file; in a Clojure project, name it `<behavior>-test`.

**Batch independent tool calls.** Every turn re-reads your whole context. Put calls that do not need each other's
results in one turn (the cited report sections, the code that they cite, the test file's helpers).

**Runtime.** Use your own runtime and database as `[skill]/references/runtime.md` describes: port `[port]`, database
`[db]`, log `[log]`. Tear them down when you finish, including on failure. Before you start, read the run-the-code
rule in `[skill]/references/run-the-code.md`.

**Report.** Append to `[workspace]/tests/[agent]-report.md`, one section per finding: the finding, the basis, the
outcome, the test name and file:line, the exact failure output from a real run, and the number of runs. As your final
message, return a short summary.
