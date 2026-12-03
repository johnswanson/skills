# Perspective procedures

The coordinator copies a perspective's procedure into its reviewer's prompt (`SKILL.md` step 2). Each procedure ends
in a table or a list that the reviewer's report must contain.

## Failure modes and operations

The question: when a step fails or a process dies part way, what state is left, and what repairs it?

1. **Crash-window walk.** List every write and every external call of the changed path, in order (database commits,
   file writes, messages sent, calls to other services). For each gap between two of them: if the process dies here,
   what does the next run see, and which code path repairs the state, if any?
2. **Partial failure.** For each external call: what happens on a timeout, an error, and a success whose answer is
   lost? Is the retry safe to run twice (idempotent)?
3. **More than one node.** If two nodes, or two runs, execute the path at once: which locks or constraints order them?
   For a race, compare the old code and the new code under each ordering: which side wins, and is the harm worse now?
4. **Resources.** Can the path exhaust a pool (connections, threads, memory) under load, or hold a lock while it calls
   out?

Output: a table with one row per gap or ordering: the window, what the next run sees, the repair path or "none", and
How known.

## Blast radius

The question: who else sees the change?

1. **Call-site inventory.** List every caller of each changed function, and every consumer of each changed file, shape
   or format. Use the language's tools (find-usages, a call-graph query), not only text search, and say which you
   used.
2. For each caller, ask:
   - Is the output stored on write, or recomputed on read? A stored output keeps its old value after an upgrade; a
     computed one changes at once.
   - Is the output used as an identity (a key, a name, a hash of a durable record)? A change to such an output orphans
     the records that the old value names.
   - Does a test compare the function's output with itself (both sides of the assertion call the changed function)?
     Then "all tests pass" is no evidence.
   - Do stored inputs in the old form exist? Name the query that finds them in production data, and ask the user to
     run it; do not run it yourself.
3. **History.** Read the history of the behavior that changes (`git log -L`, `git log -S`), so that a reader knows
   whether the old behavior was a decision or an accident.
4. **A renamed stored shape** (a key, a column, an enum value): is every reader converted? Is there data on disk in
   the old shape, and a backfill migration? Without one, the code that accepts both shapes is permanent. Are both
   sides of each change-detection comparison in the same shape?

Output: the call-site table (site, how it calls, affected or not, why), then the findings.

## Test adequacy

The question: do the PR's own tests prove what the PR claims?

Load the `writing-tests` skill first.

1. **Claim-to-test map.** List each claim of the PR description and each behavior change in the diff. For each, name
   the test that pins it, or "none".
2. **Revert check.** In your own worktree, which the coordinator created for this check, revert the production change
   and keep the PR's tests (unstaged edits only). Never make this edit in the review worktree. Run the tests. Each
   test meant to pin the change must fail. A test that passes both ways tests something else: say what.
3. **Vacuous assertions.** For each new test, look for an assertion that can pass when the code is wrong, and show the
   plausible defect that it lets through:
   - a result that the test discards, so that the assertion checks an unrelated value;
   - a predicate on global state that holds when the operation did nothing or failed;
   - an assertion that a value exists, on a helper that already throws when it does not;
   - a pattern that unrelated errors also match;
   - two values compared that are both computed by the code under test;
   - a misspelled fixture key that disables the test's setup.
4. **What the tests do not assert.** A test that checks a refusal: does it also check that the side effect did not
   happen? Does a test pin the legitimate request beside the refused one?
5. **Isolation.** Does a test leak state into a shared database, and can that make a sibling test depend on order? Are
   fabricated fixtures valid for the schema? Does a stub hide the path under test, or only isolate it? Does the test
   environment have a guard that production lacks (for example, a test database that refuses a statement that the
   production database runs)?
6. **Gaps.** For a behavior that nothing pins, a test writer writes the missing test. It passes on the reviewed
   commit, so it must fail with the PR's change reverted. Its Evidence is `Gap test`.

Output: the claim-to-test map with a status per row (pinned, pinned but vacuous, passes both ways, none), then the
findings.

## Move refactor

The question: did the moved code arrive intact, and does each old entry point still behave the same?

1. Extract each top-level definition from the old file and from each new file, and compare them pairwise: a plain diff
   with moved-line detection (`git diff --color-moved`) misses changed definitions inside moved blocks. Tabulate each
   definition: identical, docstring-only change, or changed (with the reason).
2. For each check at an old call site (permission, validation, limit), record where it is now, and whether each caller
   (the old entry point and any new one) still passes through it. A check that moved deeper, into the shared function,
   is the safe direction. Response shaping may stay behind; a check may not.
3. Run the old entry point's test suite as the oracle.
4. Look for code that was copied, not moved: copies with different checks are a finding.

Output: the definition table and the check table.

## Prose pass

The question: does the prose say what the code does, does it follow the rules of the `docstrings` skill, and can a
reader take only one meaning from it?

1. **Accuracy first.** For each changed docstring, comment, test description and doc paragraph: does it assert
   something false about the code at the reviewed commit? Evidence is the code lines that contradict it. For a text
   that states what the code does (who may run what, what a check covers, which side a choice errs on), the evidence
   is also a run in your runtime that shows the behavior. Only a verdict on wording alone is `read:`. Common false
   prose: a component described that does not exist yet; "documented on X" where X does not document it; a reason that
   names a nonexistent caller; inverted terms ("fails closed" for code that fails open); a stated return shape that
   the code cannot produce; a test description that claims more than its assertions check. Forward-looking prose is a
   finding unless marked as such. Check also the text that the diff did not change but whose subject it did: a spec's
   pointers into the code, an error message's advice, a setting's description. Report every false item.
   `references/axes.md` ("Consequence") decides which ones are False (false formal documentation) and which
   are Untidy (test comments and descriptions, descriptions of merged PRs).
2. **Then style, item by item.** Load the `docstrings` skill and apply each of its rules to each item. Style is a
   separate pass from accuracy. Check, at least:
   - **the contract test**: each sentence stays true after a full rewrite of the body; a sentence about how the body
     works (why a lock is detached, which helper it calls) is implementation, and belongs in a comment or nowhere;
   - **deviations, not conformance**; **no outward pointers**; **the right level**;
   - for a comment: **a local "why"** that the names do not carry; no **drift-bait**, **editorializing** or
     **monologue**;
   - **emphasis by word choice**, and **a check over prose** where a test or an assertion could hold the claim.
3. **Then clarity.** Load the `clear-communication` skill and read each item against its principles: each sentence,
   and each paragraph, section or document as a whole. Can a reader who has only the page take more than one meaning
   from the text, have to read it twice, or be unable to tell who must act? Report each fault in three parts:
   - **Quote** the text that has the fault, as it stands, in a fenced code block: the sentence, or the whole passage
     when the fault lies in how its sentences fit together.
   - **Explain** in place, in plain words, what a reader can misread and why: the two meanings that the words allow,
     the word that has no clear referent, the words that a reader groups wrongly on the first read, the two sentences
     that say one thing twice or contradict each other. Do not cite the skill, a principle by name or number, or a
     label for a kind of fault: the explanation must stand on its own for a reader who has never seen the skill.
   - **Propose** an edit at the unit that has the fault, as the replacement text in a fenced code block. When the
     fault lies in how sentences fit together, rewrite them together; when a paragraph's structure is the fault,
     rewrite the paragraph whole.

   Text that only resembles a faulty pattern is not a finding. A repair that changes what the text says is an accuracy
   question, not a clarity one.
4. **Text a model reads** (a tool description, a prompt, an error that a model acts on) is prompt text: second person,
   facts that repeat the schema, and facts that save a model a round trip are correct there. A missing fact is a
   finding.
5. **Moved prose** is out of scope when it moved word for word, unless the move made it false.
6. Before you call a pattern a deviation, count it in the surrounding code and in the rest of the repository.

Output: one item per finding, in three parts: the current text in a fenced code block, with its file and lines; what
is wrong with it, in plain words (for an accuracy finding, the code that contradicts it; for a style finding, the rule
that it breaks; for a clarity finding, the explanation of step 3); and the proposed text in a fenced code block, or
"keep as is" with the reason. Then a table with one row per text that step 1 names: each docstring, comment, message,
setting description, doc paragraph and test description that the diff adds or changes, and each unchanged text whose
subject it changed. A text that you did not judge has a row that says so. A row gives the text (file and name), the
accuracy verdict with its evidence, the style verdict with the rules applied, and the clarity verdict. "Clean" in the
style column names the rules checked: a bare "clean", or a list of clean items with only accuracy evidence, means that
the style pass was not done. "Clean" in the clarity column means that each sentence, and each passage as a whole, was
read against the principles.

## DRY and code bloat

The question: does the change repeat logic that exists, or add more code than it needs?

1. Find duplication mechanically, not by eye: use the `abstraction-discovery` skill, where the language allows it.
2. For each new helper, search for an existing helper that does the same work.
3. For each large new block, write the smaller form and compare. A clear smaller form can become a proposal patch
   (`SKILL.md` step 3).

Output: each candidate with the existing code that it repeats, or the smaller form, and the judgment.

## Project rules

The question: does the change keep each project rule that it touches?

1. Read `reviews/PROJECT-RULES.md` in full. For each rule that the file marks as touched by the change, read the code
   that the rule governs.
2. Give each such rule a verdict: kept, broken, or does not apply.
3. Report each broken rule as a finding, with the rule quoted.

Output: a table with one row per rule that the file marks as touched: the rule (its number, file and line), the
verdict, and How known.
