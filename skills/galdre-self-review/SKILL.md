---
name: galdre-self-review
description: Multi-agent self-review of the user's own branch or PR, before they share it, in any codebase. The same review as the galdre-code-review skill (perspective reviewers with their own isolated runtime, findings proven or disproven with tests, a base-commit check, each finding rated on five axes of fact with a computed suggested priority, a tabbed review page that opens on a Methodology tab), trimmed for an audience of one - no checkpoints before the page, ratings set without asking, no proposal patches by default. Use when the user asks for a self-review of their own work, or invokes this skill by name. For a review that someone else will read, use galdre-code-review.
---

# Self-review

The same review as `galdre-code-review`, for the user's own work. The user is the only reader, and can argue with the
page once it exists. So do not stop to ask during the process: build the whole page, and then give your superior the
link.

`CR` below stands for the folder of the `galdre-code-review` skill, `../galdre-code-review/` relative to this file's
folder. The two skills must be installed side by side; their folders can have any names. Read `CR/SKILL.md` in full
first: its process and its rules hold here, except where this file states a difference. Read each file of
`CR/references/` and `CR/assets/` when a step here or in `CR/SKILL.md` points to it.

Invoking this skill authorizes what invoking `galdre-code-review` authorizes.

The run-the-code rule of `CR/references/run-the-code.md` ("Every claim about behavior rests on a run") holds here in
full: read that file at the start.

## What differs from galdre-code-review

| Topic | Here |
|---|---|
| Checkpoints | None before the page. Stop only when a fact blocks the review (for example, the base commit is ambiguous). |
| Proposals | No proposal patches by default. A finding with a clear fix gets a `**Possible correction:**` paragraph. Write a verified patch only when your superior asks, or when a paragraph does not make the fix clear. |
| Alternate design | Only when your superior asks (`CR/SKILL.md` step 3b, `CR/references/alternate-design.md`). |
| Diagrams | Only where a diagram shows a mechanism that the text does not. Problems are red. Draw no green fix variants. |
| Report | The format of `CR/references/page-format.md`. Keep "Changes to the initial assessment" to what the review actually corrected. |

The steps below state further differences; each holds over `CR/SKILL.md`.

## Steps

### 0. Pin

As `CR/SKILL.md` step 0 says; for a branch without a PR, the branch that your superior names gives the head commit.
Give one status line, which carries the question about the sources of context, and go on without waiting for the
answer.

### 1. Perspectives

Read the PR description and skim the diff. Gather the context as `CR/SKILL.md` step 1 says, without waiting for an
answer from your superior: use what your superior has stated, and record each fact that you cannot find as an Open
Question, as `CR/references/classification.md` says ("Settle the context first").

Choose the perspectives: always security, the prose pass, DRY and code bloat, and blast radius, and at most two more
that this change needs (`CR/SKILL.md` step 1 lists the candidates). These perspectives do not include the reviewer
of the project's rules (`CR/SKILL.md` step 2); that reviewer runs as well. Use the procedures in
`CR/references/perspectives.md` and `CR/references/security-checklist.md`. Give one status line with the list, and go
on.

Ask your superior two kinds of question about context, and wait for no answer:
- in your first message, step 0's status line: where the project records context, and how to reach each source
  (`CR/SKILL.md` step 0);
- with the status line of the perspectives, the context questions that decide ratings.

When the answer about the sources arrives, read what in them bears on the change. When any answer arrives, re-rate as
`CR/references/classification.md` says.

When your superior gives a target design, save it verbatim in the workspace, as input for the reviewers, whether or
not you choose the perspective "Against a target design".

### 2. Reviewers

Write `reviews/COMMON-CONTEXT.md` and `reviews/REVIEWER-BRIEF.md` as `CR/SKILL.md` step 2 says, and run one subagent
per perspective, and one for the project's rules, in parallel, each with its own runtime and database as
`CR/references/runtime.md` assigns them. Add to the brief:
- Run the tests that answer your question (a probe, one test, one file or namespace), in your own runtime. Do not
  start a fresh process to run tests (a per-run test runner), unless that is the point of the test.
- A test result is "pass", or the failures with their output. Do not report or confirm counts of tests.
- Save your report to the workspace as you go.

Save every report in full. Until the page is ready, tell your superior only the status lines, the questions about
context (step 1), the resource notices, and a failure that stops the review.

### 2b. Lead audit

As `CR/SKILL.md` step 2b says.

### 3. Prove or disprove

Group the testable findings by test file, so that no two agents edit one file, and give each finding its basis, PR or
target, as `CR/SKILL.md` step 3 says. There is no checkpoint for the grouping. Give the resource notice, and run one
test writer per group, with `CR/references/test-writer-brief.md`.

- A finding whose correct behavior is a design choice that nobody has made is an Open Question.
- A finding whose test passes is disproven, unless the test is a gap test.
- A finding that no test can prove keeps the Evidence that it was known by: `Probe run`, or `Code reading` only where
  a run is impossible.

### 4. Base-commit check

Give the resource notice: this step starts one more process. Create a worktree at the base commit, `worktrees/base`,
and run one agent with `CR/references/baseline-brief.md`, only for the findings whose Change the diff does not plainly
give. `CR/references/classification.md` ("Evidence and Change") says how each finding gets its Change: every ordinary
finding gets one, except one that the check could not class.

### 5. Ratings

Rate every finding yourself, as `CR/SKILL.md` step 5 says, with no questions. When you are unsure of a fact, look for
it; what stays unknown is an Open Question. In Section 1.3 of the report, state the context that the review assumed,
and that the ratings were set without asking.

### 6. The page

Write the files, build, look at the page once, publish, and remove the worktrees, as `CR/SKILL.md` step 6 says, items
1 to 9. The Methodology document says that the ratings were set without asking.

Give your superior the link, with the number of findings at each suggested priority, each High-priority finding in one
line, and any security finding. Then stop. When your superior argues with a rating, change the report, rebuild, and
publish again.

When your superior pastes notes that the page copied (the To fix and Wontfix marks, and the comments), read them as
`CR/SKILL.md` says ("The reader's notes").

After the user pushes fixes, a second round follows `CR/references/follow-up-round.md`. In it, inform your superior of
every change of a rating, or ask your superior about it.

## Rules that apply throughout

- A premise that you gave to subagents and that proves wrong: send every affected agent a correction at once, as
  `CR/SKILL.md` says ("Checked facts"), and tell your superior only if it stops the review.
- The resource notice: before each batch, give one line with the numbers that `CR/SKILL.md`
  lists ("The resource notice"). Do not wait for an answer. When your superior asks for fewer at once, stop starting
  new agents, and start the rest in smaller batches.
- When the user asks whether the change is ready to approve, answer as the rule of that name in `CR/SKILL.md` says.
