# galdre-code-review

A Claude Code skill for an interactive, multi-agent review of a PR, a branch or a commit, in any codebase. The prefix
in its name keeps it apart from Claude Code's built-in `/code-review` command.

## What it does

1. Pins the reviewed commit and the base commit.
2. Settles the context that the ratings need, and agrees the review perspectives with the superior. Security, a prose
   pass, and DRY and code bloat are always included.
3. Runs one reviewer per perspective, each with its own isolated runtime. When the project has rules of its own, one
   more reviewer judges the change against them.
4. Proves or disproves findings with failing tests, and checks the proven findings against the base commit.
5. Rates each finding on five axes of fact: its consequence, the condition under which it is reached, the size of the
   fix, the evidence, and the change against the base commit. The page computes a suggested priority from the
   consequence, the condition and the change, and shows its rules.
6. Builds a tabbed review page with a copy-as-Markdown export for agents. The left-most tab is the Methodology
   document.

A follow-up round grades each earlier finding at the author's new head.

The review commits nothing and pushes nothing. It publishes the page as a private Artifact, or with a publishing
command that the user has named.

## What it needs

- Claude Code with subagents, `git`, and `python3`. `gh` for a PR on GitHub.
- For diagrams, `reladraw` on the PATH, or `npx`. For the folder layout of the page, `node`.
- For the screenshot of the page, a Chromium-based browser. For code that is run against a database engine, a
  container runtime.
- These skills, installed beside it: `clear-communication`, `writing-tests`, `docstrings`, `chokepoint-audit`,
  `abstraction-discovery`, `machine-resources`, `diagrams`, `interpreting-instructions`,
  and, for a Clojure project, `clojure-nrepl`.

## Install

Link the folder into the skills folder of Claude Code:

```bash
ln -s <repository>/skills/galdre-code-review ~/.claude/skills/galdre-code-review
```

Invoke it by asking Claude Code for a code review of a PR, or with `/galdre-code-review`.

## The self-review skill (`../galdre-self-review/`)

A second skill, `galdre-self-review`, reviews your own branch before you share it. It runs the same reviewers, tests
and page build, trimmed for an audience of one: no checkpoints before the page, ratings set without asking, and no
proposal patches by default. It reads the briefs, the page format and the page build from `../galdre-code-review/`,
relative to its own folder, so the two folders must stay side by side. Link it too:

```bash
ln -s <repository>/skills/galdre-self-review ~/.claude/skills/galdre-self-review
```

Invoke it by asking for a self-review of your own work, or with `/galdre-self-review`.

## Contents

- `SKILL.md`: the process, its checkpoints, and what invoking it authorizes.
- `references/`: the briefs for the reviewer, the project-rules agent, the inventory agent, the lead auditor, the test
  writer and the base-commit check; the procedures of the perspectives; the rating of findings; the follow-up round;
  the page format; the coverage ledger; runtime isolation. Each is read when a step of `SKILL.md` names it, except:
  - `run-the-code.md`, the rule that every claim about behavior rests on a run: the coordinator reads it at the
    start, and the briefs of the reviewer, the lead auditor, the test writer and the base-commit check send their
    agents to it.
  - `axes.md`, the five axes of a finding and their levels: every reviewer reads it from its brief, and the
    coordinator reads it with `classification.md` when it rates.
  - `several-prs.md`, what differs in a review of several PRs (a stack, or a set reviewed as one change): the
    coordinator reads it at step 0 of such a review, and only then.
  - `label-mode.md`, the label mode of the page build and its vocabulary keys: only a skill that uses this builder with labels of its own reads
    it; a code review and a self-review do not.
  - `alternate-design.md`, the optional Alternate design tab (step 3b) and the diagrams of a document: read when the
    superior wants an alternate design, or when a document carries diagrams of its own.
- `assets/`: the page build (`build.py`), the rules of the suggested priority (`priority.json`), the generated status
  blocks (`status.py`), the coverage ledger (`coverage.py`), the attribution of findings to PRs
  (`pr_attribution.py`), the page template, the Markdown export (`export.js`), the reader's notes (`annotate.js`), the diagram library, and examples of a diagram module, a config, a config script (`make_config.example.py`) and a
  Methodology document (`methodology.example.md`).

Build a review page: `python3 assets/status.py <workspace>/review.json`, then
`python3 assets/build.py <workspace>/review.json`.
