---
name: galdre-code-review
description: Interactive, multi-agent review of a PR, branch or commit in any codebase. Skims the change, settles the context that the ratings need, agrees review perspectives with your superior (security, a prose pass, and DRY and code bloat are always included), runs one reviewer subagent per perspective with its own isolated runtime (a REPL or a test process), proves or disproves findings with failing tests, checks proven findings against the base commit, rates each finding on five axes of fact (consequence, how it is reached, fix, evidence, change against the base commit) from three of which the page computes a suggested priority, and builds a tabbed review page for humans (a Methodology tab first, then the report) plus a copy-as-Markdown export for agents. Has a follow-up round that grades each earlier finding at the author's new head. Use when your superior asks for a code review of a PR, branch, or commit and wants the full process, asks to re-check a review after new commits, or invokes this skill by name.
---

# Code review

Stop at every **Checkpoint** and wait for your superior. Never treat your own proposal as your superior's decision.

All files of one review go in a workspace at the repository root, `scratch/review-<pr>-<short-sha>/`, never in `/tmp`;
`reviews/`, `tests/`, `proposals/`, `page/` and `worktrees/` below are relative to it. Keep the workspace outside
git's tracking (for example, through the repository's ignore rules). The review commits nothing, pushes nothing, and
posts nothing to GitHub, Slack or any other service, except that it publishes the review page (step 6).

`<skill>` is this file's folder. Read each file of `<skill>/references/` when a step names it. The scripts and
templates are in `<skill>/assets/`.

Read `references/run-the-code.md` before step 0. Its rule, "Every claim about behavior rests on a run", binds you
and every agent of the review. Load the `interpreting-instructions` and `clear-communication` skills before step 0.

## Authorization granted by invoking this skill

- **Git:** `git worktree add` and `git worktree remove` for worktrees that this review creates under `worktrees/`, and
  `git fetch` of the PR's refs. No other state-changing git command. Test code stays unstaged in the review worktree;
  nothing is staged or committed unless your superior asks.
- **Publishing the page:** when the user has named a command that publishes a folder (in their instructions or in the
  request), that command, for the review page, with no question; otherwise a private Artifact.

## Step 0: pin the code under review

First, ask your superior where the project records the context that a review needs (decision logs, tickets in the
project's tracker, architecture decision records, design documents), and how to reach each of these sources of
context. Pin the code while you wait for the answer:

1. Find the PR's head and base commits (`gh pr view <n> --json headRefOid,baseRefName,mergeCommit`).
2. Verify with git every relationship between commits that you rely on (`git merge-base --is-ancestor`,
   `git rev-parse`). Never infer one.
3. Show `git diff --stat <base>...<head> | tail -5` and the file count.
4. Create a worktree at the reviewed commit, `worktrees/head`.

Tell your superior the reviewed SHA (the one that the final page names and links), the base SHA, the diff base and the
file count. Do not wait for a confirmation of these facts.

When the review covers several PRs (a stack, or a set reviewed as one change), read `references/several-prs.md` now.

Before step 1, wait for the answer about the sources of context.

## Step 1: skim and propose perspectives

Read the PR description and skim the diff. For a large PR, read only the file list and the central files, and say
which parts you did not read.

**Context.** Before any reviewer starts, settle the facts that the ratings need (`references/classification.md`,
"Settle the context first"). Read what bears on the change in the sources of context that your superior named at
step 0. Read the project's own instructions too (`CLAUDE.md`, `AGENTS.md`, contributing rules): a breach of a project
rule is a finding like any other. Have one subagent on a cheaper model copy the project's rules, with
`references/project-rules-brief.md`. It reads the project's instruction files and the list of changed files, and
writes `reviews/PROJECT-RULES.md`: every rule, quoted word for word with its file and line, and for each rule, whether
the change touches what the rule governs. At the checkpoint below, ask your superior for each fact that neither the
sources of context nor the repository gives.

**Perspectives.** Propose a list scaled to the PR (a small PR needs few), with one line on what each perspective
examines. **Always include `security`, `prose pass`, and `DRY and code bloat`** (duplicated logic, code repeating an
existing helper, code larger than the change needs). Further candidates:
- **Failure modes and operations**, when the PR writes state in more than one step, calls other services, or runs on
  more than one node.
- **Blast radius**, when the PR changes a shared function, a shared shape, or a stored format.
- **Test adequacy**, when the PR adds or changes tests: do its own tests fail with the change reverted?
- **Move refactor**, when the PR moves code between files or modules.
- **Against a target design**, when your superior brings someone else's statement of how the change should work. Save
  it verbatim in the workspace (`<topic>-target.md`), and give it to the reviewers as input, not as settled fact.
- **Architectural simplicity** ("Simple Made Easy": concepts intertwined that could be separate, concepts defined in
  more than one place, stored state that could be derived). The reviewer writes the PR's model formally, with its
  inputs and case counts.
- **Deployment envelope** (upgrade, downgrade, rolling deploy), when the PR has a migration, or changes stored data or
  a protocol.

A perspective's procedure goes into its reviewer's prompt at step 2: the path of `references/security-checklist.md` or
`references/deployment-envelope.md`, or, for the prose pass, DRY and code bloat, failure modes, blast radius, test
adequacy and move refactor, its section of `references/perspectives.md`, copied.

**Specifications.** When the PR implements a protocol or a standard (OAuth, MCP, an RFC), fetch the specification
yourself before step 2, and give the reviewers a list of the normative rules (MUST, SHOULD) that the change touches.

**Checkpoint:** give your superior the context found, your questions about the context not found, the list of
perspectives, and how many processes step 2 will start ("Resources" below). Your superior edits the list. Start no
reviewer until your superior approves it.

## Step 2: one reviewer per perspective

Put what every reviewer needs in one file, `reviews/COMMON-CONTEXT.md`: the checked commit facts; step 1's context;
the path of the rules file, `reviews/PROJECT-RULES.md`; the other paths; any target design; the specification rules;
the leads from your skim; how to run code; and the report format. Write `references/reviewer-brief.md` once to
`reviews/REVIEWER-BRIEF.md`, with its bracketed parts filled in, and spawn one reviewer per perspective, in parallel.
Each prompt is short: the path of the brief, the perspective and what it examines in this PR, its procedure (or the
path of the file that holds it), your questions, its resources (`references/runtime.md`, "Assignment"), and its
report's file name. `references/reviewer-brief.md` lists them.

The project's rules are one reviewer's whole task. Start that reviewer on a cheaper model. It gives a verdict on each
rule that the change touches (kept, broken, or does not apply), each with its How known, and it reports a broken rule
as a finding. Before a broken rule enters the final report, check it yourself against the rule's words and the code.
The other reviewers do not read the rules file; a reviewer that sees a breach reports it. A project rule is quoted,
never restated or shortened. This rules reviewer is not one of the perspectives of step 1. Its prompt is a reviewer's
prompt, with the section "Project rules" of `references/perspectives.md` as its procedure. A project with no rules of
its own has no rules reviewer.

**Inventory before class closure.** When the procedures of two or more perspectives enumerate the same class of code
(every write of a field, every caller of a primitive, every call of a check), have one subagent on a cheaper model
build that list once, with `references/inventory-brief.md`, and give the path of the inventory file to each of those
reviewers. The brief also says what to tell them.

When a reviewer hands back, run the form check (`assets/coverage.py form <report>`) on its report, and send each
rejected item back to that reviewer before you do anything else. Then read the report for what the form check cannot
judge, and send back each item that breaks the run-the-code rule: a `read:` whose reason does not show that a run is
impossible, and a finding or a table row that says something holds and names no input that would have shown it false.

Tell your superior the reviewer's counts and its most serious findings. Send a finding outside its reviewer's
perspective to the reviewer that owns that perspective, if still running.

## Step 2b: lead audit

After the reviewers finish, give the resource notice (this step starts one more process), and run one auditor with
`references/lead-audit-brief.md`, in its own runtime. The auditor reruns the items that the reviewers marked checked,
clean or ruled out, with inputs chosen to break them. The audit is standard for the security perspective; for the
other perspectives, run it when your superior asks. The auditor's report, `reviews/<NN>-lead-audit.md`, is a reviewer
report like the others: it joins the coverage ledger, and each claim that fails is a finding.

## Step 3: prove or disprove with tests

List the findings that a test can prove or disprove, grouped by the test file that each test belongs in, so that no
two agents edit one file. Give each finding a basis, the source of its "correct behavior":
- **PR**: what the PR itself says it does. Before you write "PR", check the claim against the PR's description,
  docstrings and own tests. A PR that does a thing on purpose (a docstring says so, a test pins it) is Settled, not a
  bug, unless the review argues that the choice is wrong (`references/classification.md`).
- **target**: an external design input, such as step 1's target design. The test is still written; the report presents
  the finding as an Open Question for the owner of that design.

**Checkpoint:** show your superior the grouping, the file ownership, each finding's basis, and how many processes the
test writers will start.

Write `references/test-writer-brief.md` once to `tests/TEST-WRITER-BRIEF.md`, with the paths filled in, and spawn one
test writer per group; each prompt names the test file, the resources and the findings.
- A finding whose test passes is disproven: keep the test text and the evidence, and move the finding to the report's
  "Disproven findings" section. The exception is a gap test, for a finding of the form "no test pins this behavior":
  it passes on the reviewed code, and must fail with the PR's change reverted.
- When reviewers rate the Consequence of one behavior at different levels, test that finding first. The test result
  sets the Consequence, and the report records the disagreement.

A finding that no test can prove, but whose correction is clear (for example, a smaller form of new code), can get a
proposal instead. An agent writes the correction as a patch in `proposals/`, does not apply it to the review worktree,
and verifies it in its own runtime and worktree: the PR's tests still pass, and the results are unchanged. The page
shows it in a Proposals tab.

## Step 3b (optional): an alternate design

When several findings come from one design choice, and your superior wants the alternative worked out, follow
`references/alternate-design.md`.

## Step 4: check proven findings against the base commit

After the tests, tell your superior in one line that this step starts one more process. Create a worktree at the base
commit, `worktrees/base`, and run one subagent with `references/baseline-brief.md`, once, with one runtime. Name this
PR's specific comparison in its prompt (`references/classification.md`, "Evidence and Change").

The check covers the proven findings, and each other finding that `references/classification.md` ("Evidence and
Change") says needs the check before it gets a class. The same section says how each finding then gets its Change.

## Step 5: rate

Rate every finding by `references/axes.md` and `references/classification.md`. The reviewers proposed levels; the final
ratings are yours. For each ordinary finding, as `references/classification.md` defines it ("Evidence and Change"),
write the sentence and level of Consequence, Reached and Fix, the Evidence (from step 3), and the Change. Mark the Open
Questions, the Settled behaviors and, in a review of several PRs merged together, the Merge Order findings
(`references/several-prs.md`). Write no priority: the build computes it.

Ask your superior nothing about ratings in this step: you ask at step 6's checkpoint, when the page is published.

## Step 6: the report and the page

`references/page-format.md` defines every file of this step. Follow it exactly.

1. Write `final-report.md`. Place every item of every reviewer report with the coverage ledger
   (`references/coverage.md`), until `coverage.py check review.json` prints `complete`. When the check names an item
   with no How known, a run whose evidence file is missing, or a read without a reason, send the item back to its
   reviewer; do not write its How known yourself.

   You may give the placing of ledger items to helper agents, and the drafting of the final report to agents when you
   cannot draft it yourself. When the reviewers' reports are more than you can hold, have one agent merge them first
   into a list of distinct entries. Each entry states one thing, names every item of the reports that says it, and
   records where the reports disagree. The merge can be checked (every item stands in exactly one entry), so a cheaper
   model may do it. Draft the report from that list. A drafter writes from ratings that you have set and from reports
   that it does not judge, and the ledger shows an item that it drops, so a cheaper model may draft. Choose the model
   of each of these agents by the rule "Models", under "Rules that apply throughout".

   In a review of several PRs (a stack, or a set reviewed as one change), also follow `references/several-prs.md`.
2. Write a pattern summary for each section (`summaries.json`).
3. Propose diagrams where they show a mechanism that the text does not: call paths, architecture, namespace
   relationships. Problems are red. Where a finding's fix has one obvious form (one change, no product decision, no
   change to a contract that the author owns), add a fix variant to its diagram: the same mechanism with the fix in
   green. Decide this yourself. Ask only about a doubtful fix or a borderline case, stating the doubt, and leave that
   variant out until your superior answers.
4. Write the Methodology document, `page/methodology.md` (`references/page-format.md`, "The Methodology document").
5. Write the review's further tabs: before the Report, a reference tab for the specification rules (one document per
   rule, quoting the rule with its link and listing the report sections that cite it); after Reviews and Tests, step
   3b's "Alternate design" tab, whose summary says that it is a proposal, not a finding.
6. Write `review.json`, with the change's `purpose` (`feature`, `fix` or `refactor`), and build. The build writes the
   standard text that every review shares: the "How to use this report" paragraphs, when the config gives no `howto`,
   and the standard rows of the Terms table. Write only what is particular to this review (`references/page-format.md`,
   "The config" and "Evidence values, classes and grades").
   - For a review with evidence files, more than three documents, or a follow-up round, copy
     `assets/make_config.example.py` to `page/make_config.py`, fill in its settings block, and run it. It writes
     `review.json` and, under `page/`, cleaned staging copies of the documents and the evidence. For a smaller review,
     write `review.json` by hand from `assets/review.example.json`, and stage its evidence by hand
     (`references/page-format.md`, "The config").
   - Set `layout` to `folder` when the user has named a command that publishes a folder, or asks for a folder;
     otherwise to `file`.
   - Run `python3 <skill>/assets/status.py`, then `python3 <skill>/assets/build.py`, each with
     `scratch/review-<pr>-<short-sha>/review.json`. When the build fails, fix the input; do not weaken the check.
7. Look at the page once, fix what the look shows, then stop. Headless Chrome (`--headless=new --screenshot=...`)
   writes the screenshot and then does not exit: run it in the background, and stop the task when the screenshot
   exists.
8. Publish the page as soon as it builds and you have read it, before any question to your superior. After each
   change, rebuild and republish to the same place, so that the link stays.
   - **Read the page before you publish it.** The Artifact tool asks that a page be read in full before it is
     published. Meet this through the files that the page was built from, and read only what you have not already
     seen:
     1. Do not read the reports and documents on the page again: you have read each of them.
     2. Read in full every staged evidence file, the test patch, each proposal's patch, and each diagram module or
        coverage ledger that another agent wrote. Look for local paths, credentials, personal
        data, and text that is not about the review. Reader agents can do this reading for you; each one reports
        every such item that it finds, with its file and line. A reader opens every file and reads every line of it;
        a search by pattern is not a read. Where a line is too long for one read, the reader says so in its report.
        Give each reader the findings that cite its files. It also reports each sentence of a finding that no line of
        the finding's evidence supports. Remove such a sentence from the finding, or say in the finding that the
        evidence does not show it.
     3. Do not read the rest of the built page. It is this skill's own template, and what the build computes from the
        files above and from the files that you wrote for the build. The build fails when the finished page holds a
        string of `forbidden`.
     4. Remove what the reading found, and build the page again. Then publish it.
   - Folder layout: publish the whole output folder with the user's publishing command; without such a command, as a
     private Artifact with each of its files in `files`. With the link, give the text forms for agents:
     `<link>review.md` and `<link>review.json`.
   - File layout: publish `review.html` alone as a private Artifact, with no `files`.
   - When the page is an Artifact, give the Artifact the `db` capability (`{"db": {}}`), so that the page saves the
     reader's notes where you can read them ("The reader's notes", below). Without it the page saves them in the
     reader's browser alone.
9. When the page is published, first check that the build wrote the test code as a patch beside the page. Then remove
   every worktree under `worktrees/` with `git worktree remove --force`, one call per worktree (git refuses to remove
   a worktree with unstaged changes, and the patch now holds them). Stop the runtimes and drop the databases that
   remain. Keep the rest of the workspace. A later rebuild, such as one after a rating changes, first recreates the
   head worktree at the reviewed commit and applies the test patch to it.

**Checkpoint:** give your superior the link, and say what the page contains, including any security findings. With the
link, in one message, ask about the ratings (`references/classification.md`, "Showing the ratings to your superior")
and about any doubtful fix variant, and list the fix variants that you drew. When your superior answers, change the
report, rebuild, and republish.

## The reader's notes

The page takes notes from its reader. Each finding has two buttons, **To fix** and **Wontfix**; a press sets that mark
on the finding, and a second press clears it. The reader selects any text of the report or of a document in a tab and
presses **Comment** to write a comment on that text. **Copy my notes for Claude**, at the bottom right of the page,
copies every mark and every comment as text. Your superior asked for these in these words: "I would like to be able to
highlight and make comments on parts of the review and I would also be like to be able to mark a finding as "to fix"
or "wontfix". Then there should be a button that allows me to copy all of this in a way I can paste into claude."

**How the notes reach you.** Your superior pastes the copied text to you. A page cannot wake your session, so nothing
arrives unless your superior pastes it. Read the pasted text as your superior's words about this review:

- The first line names the page and the reviewed commit. Check that it is the review that you have in hand.
- Under `## Findings`, every finding of the report has one line, in the order of the report: its number, its mark in
  square brackets, and its title. `[to fix]`: your superior wants this finding fixed. `[wontfix]`: your superior has
  decided that this finding will not be fixed. `[undecided]`: your superior set no mark. An undecided finding is
  neither accepted nor declined: leave it as it is, and say in your answer which findings are undecided.
- A comment that belongs to a finding stands under that finding's line. Its first line quotes the text of the page
  that the comment is anchored to; a long text is cut in the middle with `[...]`. The lines that begin with `>` are
  your superior's comment on that text.
- `## Comments outside the findings` holds each comment that belongs to no finding, with the place of its text: the
  report and the heading above the text, or the tab and its document.

Account for every comment in your answer, also a comment on a finding marked wontfix or left undecided. What to do
about the marks and the comments is yours to judge from what your superior says with them. When you change the report
because of them, rebuild and republish to the same place.

**Reading the notes without a paste.** When the Artifact has the `db` capability, the page also saves the notes as the
reader goes, in the Artifact's database: one document, `reviews/<the first 12 characters of the reviewed commit>`,
`{v, sha, title, decisions, comments, updatedAt}`. `decisions` maps a finding's number to `fix` or `wontfix`, and a
finding that it leaves out is undecided. Each of `comments` is `{id, scope, start, quote, num, where, text, at}`:
`quote` is the anchored text in full, `num` the finding's number or null, `where` the place in words, `text` the
comment. Read that document when your superior asks you to look at the notes and has pasted nothing.

The notes are stored under the reviewed commit. A rebuilt page for the same commit shows them again; a comment whose
text is no longer on the page stays in the list of comments and in the copied text. A page for another commit starts
with no notes. The Read and Done boxes are separate from the marks, and the copied notes do not hold them.

`assets/annotate.js` holds these controls, and `assets/test_annotate.mjs` checks them on a built page in a headless
browser, with a stand-in for the database; its header gives the usage. Run it after a change to `annotate.js` or
to `template.html`.

## Follow-up round

When the author pushes new commits after a review, run `references/follow-up-round.md`.

## Rules that apply throughout

- **Report every bug that the review finds**, including one that existed before the PR.
- **Run the code** (`references/run-the-code.md`). Engine, driver, isolation and permission code is run against the
  real engine (`references/runtime.md`, "Run the code"). A claim that could not be run says why, and has the Evidence
  `Code reading` (in a follow-up round, the grade UNVERIFIABLE). Write on the page that the claim was not run, and
  tell your superior.
- **Resources.** Load the `machine-resources` skill before you start agents that run code, and before each batch compute
  the budget that it defines, the number of runtimes that may run at once. Measure the available
  memory (`memory_pressure` on macOS, `free -g` on Linux) and list the processes already running (for JVM runtimes,
  `pgrep -x java`); their memory is already out of the available memory, so do not subtract it twice. Start at most that
  many, and each of the rest when an earlier one has torn down. Agents that only read code do not count.
- **The resource notice.** Before each batch, tell your superior the numbers: the available memory, the reserve, the
  cap, the budget, how many agents start now and how many wait, and the processes already running, naming any that
  another review started. When your superior asks for fewer at once, start the agents in smaller batches.
- **Models.** Name a model on every agent that you start. Unless your superior said otherwise, an agent that judges
  (e.g., a reviewer, the lead auditor) should tend toward stronger models, but for some tasks that may be a waste.
- **Batch independent tool calls.** Every turn re-reads your whole context. Put calls that do not need each other's
  results in one turn: several reports read together, several agents started together, a file write and an unrelated
  read.
- **Worktrees.** You create every worktree, under `worktrees/`, and name it in the prompt of the agent that uses it.
  An agent that must edit production code or run another build gets its own worktree. An edit that exists only in an
  agent's runtime, such as a REPL redefinition, needs none.
- **Processes.** Never stop a process that this review did not start. Stop one that it started as
  `references/runtime.md` says: confirm the pid with `ps` in one tool call, then one plain `kill <pid>` in another,
  with no chain, pipe, `pkill`, `killall` or `xargs kill`.
- **Checked facts.** Every subagent prompt states the reviewed SHA as a checked fact. If a premise that you gave to
  subagents proves wrong, tell your superior at once and send every affected agent a correction.
- **Two skills.** You and every subagent of the review load the `interpreting-instructions` and `clear-communication`
  skills before anything else, except three kinds of subagent that only copy, list or scan, which load only
  `interpreting-instructions`: the inventory agent, the agent that copies the project's rules, and a helper that places
  ledger items. Each brief of `references/` begins with the
  instruction to load its agent's skills, and a prompt that you write without a brief begins with it too.
- **Reports.** Save every subagent report to a file, in full, before you summarize it. A summary never replaces the
  report.
- **Nothing on the page points at the reviewer's machine**: no local path, folder name (`evidence/03/`, `prototype/`)
  or worktree name, and no workspace file that is not on the page. A document cites an evidence file by its bare name
  (`12-startup-probe.out`), and repository code by repository-relative path and line. The page includes the evidence
  that a document cites; a cited file that only copies repository content or third-party source, or a workspace file
  such as a saved diff, is replaced by the command that shows it.
- **Plain words.** No metaphors, no undefined shorthand labels, no bare internal ids in messages to your superior.
- **When the user asks whether the change is ready to approve**, answer the question. Say yes or no, as your own view,
  with the reasons from what the review knows: the Open Questions still unanswered, the open findings by priority, and
  what could not be run. The decision is the user's. It is prudential, and it can rest on things that the review does
  not know, such as a deadline, a blocker, or the order of other work. So do not act as if the decision were yours. You
  give your view in two places: your answer when the user asks, and the `recommendation` cell of a PR
  (`references/several-prs.md`, which also says when to write the user's decision). A finding's text never says that it
  blocks an approval or a merge. Do not decline to answer because findings are open.
