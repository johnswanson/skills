---
name: writing-tests
description: Write tests whose result means something - a test proves a claim only if it could have come out the other way. Covers what to decide before writing, what each test asserts, how to show a test can fail (controls, deliberate breaks, reverting the fix, two-sided proof of a fix), the test-environment traps that give false greens, how to report results, and how to use a test as evidence for a claim (a bug exists, a fix works, a path is safe). Use whenever writing, planning or reviewing tests, writing a repro for a bug or a review finding, proving a fix, or recording a negative or CLEAN verdict.
---

# Writing tests that can fail

Terms:

- **Claim:** the sentence that a test is evidence for: "the bug exists", "the fix works", "this path refuses a caller
  without the permission".
- **Control:** a case run next to the test to show what the test's result depends on.
- **Characterization test:** a test that pins what the code does now, right or wrong, and says so.

A test proves a claim only if it could have come out the other way: a green regression test, a failing repro, or a
CLEAN verdict proves nothing when it gives the same result whether the claim is true or false.

## 1. Before writing

- **State the claim and the test's question in one sentence.** A test without a stated question can be read as an
  answer to a wider one.
- **Write the predicted outcome of each test before you run it:** pass, fail, characterize, or unknown. Without a
  prediction, any result looks like support.
- **Explore first, then write the test.** Learn the data shapes and the API by running the real code (at the REPL,
  where the language has one). Write what you learned (an API shape, a measured number, a library quirk) into the
  plan before the test, so that the reason for the test survives the session.
- **Write the test before the fix, and see it fail.** A test written after the fix has never been seen to fail.
- **Check that the state the test sets up is reachable through the ordinary entry points.** If a test must build
  state that no caller can create, say so before you rate the finding: an unreachable defect is a different finding.
- **Reuse the project's own test conventions:** its helpers, fixtures, naming, and runner.

## 2. What each test asserts

- **Assert the correct behavior.** A repro asserts what the code should do and fails on the defect, for the reason the
  claim gives. A test that asserts the defect is a characterization test; name it as one, so that a later fix that
  turns it red is not read as a regression.
- **Derive expected values by hand,** from the fixture and the meaning of the rule. A value copied from the code's
  output shows only that the code equals itself.
- **Each case exercises something new:** a distinct path, branch, boundary, or deliberate omission. A case that runs
  the same logic on other data adds no coverage; a test that mirrors a data table row by row restates the code.
- **Group cases that share expensive setup** under one test.
- **Build the fixture from edge cases:**
  - a zero case for every join and aggregation (an entity with no matches);
  - multiplicity: a group with two or more members, a parent with two or more children;
  - one dirty row for each defect the input can carry (an orphan reference, an out-of-range value, a duplicate key);
  - boundary values (exactly the threshold, empty, nil).

  An all-clean fixture proves the happy path and nothing else.
- **Pin how "nothing" is represented** (nil, 0, empty) in an expected value.
- **Leave values that change between runs (timestamps, generated ids) out of exact comparisons;** assert their form
  instead.
- **Keep generator domains small** in property tests (a few keys, a few values), so that generated calls collide on
  the same key.
- **Separate premise assertions from claim assertions.** "The fixture holds the row" is a premise; "the caller cannot
  read it" is the claim. An assertion that mixes two causes cannot say which one failed.
- **Name each test, and each named expectation, for the behavior it pins:** "revenue is never negative", not
  "check 3".
- **Prefer a test to a comment** for a deliberate choice: if a reader "fixes" the choice, the test fails and says
  why.

## 3. Prove it can fail

- **Read the failure output every time.** A failure from setup, a compile error, or a wrong fixture proves nothing
  about the claim. Classify each repro:

  | Outcome | Meaning |
  |---|---|
  | Fails as expected | The failure is the defect the claim describes |
  | Disproven | The test passes: the claim is wrong. Keep the test text and what you ran |
  | Fails differently | Investigate until the failure is the claim's, or say what the claim got wrong |
  | Skipped | Not testable deterministically, or the correct behavior is a product decision. Say which |

- **Positive control: one case that passes and shows that the harness works.** Without it, a run of failures cannot
  tell a defect from a broken harness.
- **Refused or privileged control** for a missing guard: an actor who holds the permission succeeds, and an actor who
  does not is refused. A repro that shows only the bad case cannot tell "the guard is missing" from "no guard was
  needed".
- **A green test counts only after a deliberate defect turns it red.** Then undo the defect. Ways to turn it red:
  - corrupt one expected value, and confirm that the failure names exactly that value;
  - perturb one input, and confirm that exactly the declared outputs move;
  - break the code: flip an operator, move a boundary (`>` to `>=`), drop an effect or a throw, change a collection
    type. Each break must be caught: add boundary cases until every break is.

  A break that the tests cannot tell from the original code even with ten times the cases is equivalent to the
  original, and does not count against the tests. An assertion that the output is empty passes on an empty output,
  so a green test can still be vacuous.
- **Revert the fix: the new tests must fail on the old code.**
  1. Copy the fixed files aside.
  2. Restore the old code.
  3. Run only the new tests.
  4. Restore the fix.
  5. Confirm with `git diff` that the fix is back, before any other step.

  If a permission system refuses the revert, do not try the revert again with another tool: label the result
  "reasoning, not measured", and say that no revert was run.
- **Prove a fix on two sides:** the bad case is refused, and the legitimate users of the same path still work. A fix
  that closes a hole can break a background job that relied on the hole, and code that catches and logs the exception
  keeps every test green. Run such a job on the path that it takes in production, and report its result.
- **Control with a temporary fix** when reverting is not possible: apply a fix only in the REPL, see the test pass,
  and remove the fix.

## 4. Environment traps

A test environment is not production.

- **Instrumentation that runs only in development or test.** A schema check or an assertion that is compiled out of
  release builds can throw under test before the real guard runs. Judge an outcome by the shape of the exception (its
  status code, its error type, the guard's own message), not by the fact that something threw.
- **The wrong database engine.** A test can pass on an embedded test database and fail on the production engine. Test
  a claim about a database on the engine that the claim is about.
- **A mock is not the real thing.** A mock HTTP client is not a socket; a stub provider is not a configured one. Never
  write that a test exercised something that the test replaced.
- **Configuration that stops the path early.** With a feature unconfigured, a handler can fail before it reads the
  input under test. Confirm that the test reaches the code it is about.
- **The common path can hide the broken one.** When code has a fast path and a fallback, a test on the fast path stays
  green whatever the fallback does. Force the path that the claim is about.
- **Races.** Force the order of operations (promises, latches, redefinitions), and run the test at least three times.
  All runs must agree.
- **A warm process holds stale state.** Deleted definitions, cached handlers, and load order can make a test pass only
  in a long-running REPL. Run the final check the way the project's runner runs it, in a fresh process, before you
  report: some test annotations make a test fail only under the project's runner.

## 5. Results

- **The verdict is pass, or the failing tests with their output.** Do not report, compare, or confirm test or
  assertion counts. Mention a number only when it is the finding.
- **Zero tests ran is a failure, not a pass.** A namespace or file that ran no test, or a run that stopped before
  later files, can print a passing summary line. Check that each named test ran.
- **Paste the verbatim failure output from a real run,** with the command and the number of runs.
- **A measured number carries the fixture that produced it,** so that the number can be derived again. Without the
  fixture, give a ratio, not the number.
- **Never soften a test to green.** An expected value changed to match buggy output records the bug as intended. When
  the fix must wait, keep the correct expectation and record the red test, with the fix it needs, where the work is
  tracked.
- **Never keep a test that you expect to stay red.** A test that is red on every run gives the same result whether
  or not something new breaks. Pin a tolerated oddity in the expected output, and list it as a known quirk with the
  reason.
- **Report what you did not verify,** and the tests that you chose not to write, each with the reason.

## Using a test as evidence for a claim

- **A CLEAN or negative verdict names its question,** the proof that the probe could have found a positive, and the
  paths that the probe did not trace.
- **Before you record a negative, say what a positive would look like, and confirm that the probe could produce
  one.**
- **A check on a proxy carries its domain with its answer.** A check that runs on the artifact the claim is about
  (the code, the file, the rows) can be trusted as it stands. From a check that runs on a proxy (the commit graph, a
  truncated list, the call paths a tool modeled), "zero found" means "not found in that domain".
- **Keep "we looked and found nothing" apart from "we did not look".**
- **Before you conclude that a guard is absent, look for it downstream:** model policy, middleware, the execution
  path, the scheduler.
- **A well-evidenced negative is a valid result.** Keep, as regression tests, the green assertions that prove the
  guard, and mark which assertions reached the sink (the place where the input takes effect) and which were stopped
  earlier.
- **A description is not the artifact.** A ticket, a PR title, a commit message, and a docstring describe the code;
  test the code.

## Worked examples

**A probe that could not find anything.** A probe sent a few values to a parameter that takes an address, and
reported "nothing gets through". It could not have found anything, for two separate reasons: the feature was
switched off, so the handler failed before it read the parameter; and every probe value had a form that the
guard accepts by design. Switching the feature on alone would still have given zero hits. The rule: say what a
positive looks like, and confirm that the probe can produce one.

**A probe with predictions and a control.** For a probe of a query rewriter, eleven tests were written, each
with a predicted result, before the first run; the first was a passing control. Every predicted failure failed for the
predicted reason, the characterization tests recorded what they found, and one new defect came out of a test outside
the plan. A failure that matched no prediction would have been investigated, not counted.

## Language specifics

`references/clojure.md`: clojure.test and REPL traps (zero-test runs, stale test vars, instrumentation, forcing a path
with redefinitions). Running tests in an nREPL: the `clojure-nrepl` skill.
