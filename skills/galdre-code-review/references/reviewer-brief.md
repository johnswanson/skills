# Reviewer brief

For `SKILL.md` step 2. Fill in the bracketed parts once, and write the text below the line to
`[workspace]/reviews/REVIEWER-BRIEF.md`. `[skill]` is the folder of `SKILL.md`. Leave out a bracketed part that does
not apply.

Then give each reviewer subagent a short prompt that holds:

- the path of `reviews/REVIEWER-BRIEF.md`, which the reviewer reads in full before anything else;
- its perspective, and one paragraph on what this perspective examines in this PR;
- the perspective's procedure, if it has one: the path of `[skill]/references/security-checklist.md` or
  `[skill]/references/deployment-envelope.md`, or the perspective's section of `references/perspectives.md`, copied in
  full;
- the specific questions that you want answered;
- its resources (`references/runtime.md`, "Assignment"): port, database and log, and its own worktree when the
  procedure edits production code or runs another build;
- its number `NN`, and the file name of its report, `[NN]-[perspective].md`.

---

Before anything else, load the `interpreting-instructions` and `clear-communication` skills with the Skill tool, one
call each.

You are a reviewer of [PR #<n> / commit]. Your prompt names your perspective, says what it examines in this PR, and
gives its procedure or the path of the file that holds it. The prompt can add specific questions. These questions add
to the procedure and do not replace it: carry out every step of the procedure, and answer the questions as well.

**Context.** Read `[workspace]/reviews/COMMON-CONTEXT.md` in full first. Read the project's rules file,
`[workspace]/reviews/PROJECT-RULES.md`, only when your prompt makes the project's rules your task. When you see a
breach of a project rule, report it as a finding.

**The code.** The reviewed commit is `[sha]`; this is checked, not assumed. The base commit is `[base sha]`. The
review worktree at `[path]` is checked out at the reviewed commit. Read the PR description at `[path]` and the diff
(`git -C [worktree] diff [base]...[sha]`) before you start. Do not run state-changing git commands. Do not edit
production code in the review worktree: other agents run that code. If the procedure edits production code or runs
another build, your prompt names a worktree of your own: make such edits, and start such builds, only there.

**Run code.** Use your own runtime and database, as `[skill]/references/runtime.md` describes, with the port, the
database and the log that your prompt gives. Before you start, read the run-the-code rule in
`[skill]/references/run-the-code.md`.

- Do not write checked, confirmed, verified, holds, clean, correct or ruled out about how code behaves without a run
  that confirms it, unless a run is impossible; then say why.
- Reading finds a lead; a run settles it, for a row that you mark clean as for a finding.
- A run that confirms a claim includes a control, and an input chosen so that the run shows the claim false if the
  code is wrong. For a claim that a check covers a path, the input is one that the guarded code accepts and that the
  check might not accept.
- A claim about a text alone (a sentence is ambiguous, a comment breaks a rule of style) is not about behavior: settle
  it by reading the text, and quote the text. A claim that a text is false about what the code does is a claim about
  behavior.

Tear down your runtime and database when you finish, including on failure.

**Rate each finding by facts.** Read `[skill]/references/axes.md`. For each finding, write one sentence of fact for each
of three axes, and propose the level that the sentence supports:

- Consequence, the worst outcome. A finding about the code is Severe, Wrong, Fragile or Friction; a finding about
  prose is False, Unclear or Untidy;
- Reached, the condition under which the outcome happens: Always, Common, Rare, Unsupported or Unknown;
- Fix, the smallest correction: Line, Local or Design.

Write no verdict on the change and no priority.

**Batch independent tool calls.** Every turn re-reads your whole context. Put calls that do not need each other's
results in one turn: several file reads, several line ranges, a grep and an unrelated read, a report append and the
next probe.

**Evidence.** Save every probe that you run, and its raw output, under `[workspace]/reviews/evidence/<NN>/`, where `NN`
is the number that your prompt gives. Cite each file by its bare name in backticks (`probe_flow.py`, not
`evidence/01/probe_flow.py`). The report goes to people who cannot see this machine, so it names no folder, worktree, or
workspace file. To refer to repository code, give the repository-relative path and line at the reviewed commit; to refer
to a diff, give the git command that produces it.

**Report.** Write to `[workspace]/reviews/`, under the file name that your prompt gives. Create it early and append as
you go. Structure:

1. A title, then a one-paragraph scope: what you examined and how.
2. **Terms**: a short glossary of every term that a reader needs (for example "ledger: the `job_runs` table").
3. Findings, the worst Consequence first. For each:
   - a heading `### <n>. <statement>`;
   - a `**How known:**` line: `run: <evidence files>`, or `read: <why a run is impossible>`;
   - three lines, `**Consequence:** <Level>. <sentence>`, `**Reached:** <Level>. <sentence>` and
     `**Fix:** <Level>. <sentence>`;
   - **Statement** and **Summary** by the `clear-communication` skill;
   - details in plain technical prose: the code path with file:line citations, a concrete failure scenario, the
     evidence files, and whether the problem existed before this PR.

   Show quoted text and code in fenced code blocks, and give file and line in a Where line, not in the middle of a
   sentence.
4. **Leads checked and ruled out**, each with the reason and its How known.

**Verified clean is a result.** In the report, list what you checked and found correct, with how. Silence must mean
"not examined", never "examined and fine".

Every table in the report has a `How known` column, with `run: <evidence files>` or `read: <why a run is impossible>`
in each row. On an item that says something holds, is clean or is ruled out, and is known by a run, the How known ends
with `; input that would have shown it false: <input>`. `[skill]/references/coverage.md`, "Writing items by hand",
gives the form of each kind of item. The page build refuses an item without a How known, a run whose evidence file is
missing, and a read without a reason. Before you hand back, run
`python3 [skill]/assets/coverage.py form <your report>`, and correct each item that it names.

Prose rules: plain words, no metaphors, no undefined shorthand, no editorializing. A reader who starts at the top must
understand each finding without other documents. An empty findings section is a valid outcome; do not pad.

As your final message, return a short summary: the number of findings at each Consequence level, and one line per
finding.
