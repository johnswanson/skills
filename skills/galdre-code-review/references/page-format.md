# Page format

`assets/build.py` parses these conventions: follow them exactly. When the build refuses an input, fix the input; do
not weaken the check.

A config that gives `labels` is read in the label mode, for a skill that uses this builder with labels of its own:
`references/label-mode.md` describes it.

## The final report (`final-report.md`)

- One `#` title.
- **Section 1** is `## 1. Scope` (the page finds it by its number). It opens with a one-paragraph summary of the scope
  that points to the Methodology tab for how the review was done. Then: the scope's details (what was reviewed, the
  commits, the diff base), `### 1.1 Terms`, `### 1.2 Summary` (counts; in a follow-up round or a review of several PRs,
  the blocks of "Generated status" below, of `references/follow-up-round.md` and of `references/several-prs.md`), and
  `### 1.3 Context and ratings`. How the review was done goes in the Methodology document. Write no grade and no count
  of grades in Section 1 by hand: the generated blocks state them ("Generated status"). The page shows the first
  paragraph of Section 1 and folds the rest.
- **`### 1.1 Terms`** opens with one paragraph that says that the terms have tooltips and that the table lists them all.
  The build adds the standard rows ("Evidence values, classes and grades"). The page reads the rows of the table whose
  first header cell is `Term`, and marks each occurrence of a term in
  the report's text, with its meaning on hover. The matching:
  - by whole word, ignoring case, longest term first, with a plural `s` or `es` allowed;
  - a term written entirely in capitals in the table (no lowercase letter, and at least two of the letters A to Z)
    matches only the same capitals: `NEW` marks "**Change:** NEW" and not "a new row";
  - a term cell such as `Old build, new build` also defines each of its comma-separated parts, and `Refusal (409)`
    also defines `Refusal`;
  - a term written as inline code in its cell matches an inline code span whose whole text is that term;
  - no match in code, links, buttons, diagrams, the glossary table, or the keys of a finding's rating row.
- **`### 1.3 Context and ratings`** states the context that the review assumed (what the change is for, how the
  product is deployed, the threat model), who set the ratings, and any priority rules that your superior changed for
  this review. Place the markers `<!-- ratings:begin -->` and `<!-- ratings:end -->` there once: `assets/status.py`
  writes the ratings block between them ("Generated status"). Apart from a `**Priority:**` bullet that your superior
  set, write no priority anywhere else in the report.
- **Sections 2 and later** are `## N. Topic`. A section whose next heading is `### N.M ...` is a group: the page shows
  its pattern summary and folds its findings. A section with no subsections is standalone: a finding if it has rating
  bullets, otherwise information.
- **A finding** is `### N.M Title`, the title one sentence by the `clear-communication` skill. The heading carries no
  label, with two exceptions: `### N.M [Open Question] Title` and `### N.M [Merge Order] Title`. The build refuses any
  other bracketed label.
- **The rating bullets** come first, in this order:
  - `**Consequence:** <Level>. <one sentence>.`
  - `**Reached:** <Level>. <one sentence>.`
  - `**Fix:** <Level>. <one sentence>.`
  - `**Evidence:** <value>. **Change:** <class>.` The bullet holds nothing but the Evidence and the Change. Evidence
    is one of the values below, with no qualification: the build refuses "Test fails (one half)". Change is NEW,
    WORSE, SAME or BETTER; the build also reads a bullet without `**Change:**`.
  - optional `**Priority:** <level>. <who set it, and the reason>.`, written only on your superior's word.

  The levels are those of `references/axes.md`. Some findings carry fewer bullets:
  - A Settled or a Disproven finding has one rating bullet, `**Evidence:** Settled.` or `**Evidence:** Disproven.`
  - An Open Question and a Merge Order finding need only `**Evidence:**`. The build validates Consequence, Reached and
    Fix when they are given; `references/classification.md` ("Findings without a priority") says which of them an Open
    Question carries.
  - A finding that the base-commit check could not class (UNDETERMINED) leaves `**Change:**` out, and says in a
    `**Note:**` bullet why the check could not decide.
- **The other bullets**, in this order, each starting with a bold key:
  - In a review of several PRs, `**PR:**` (`references/several-prs.md`).
  - In a follow-up round, `**At <short sha>:**`, `**Rating changed:**` and `**Answer:**`, and
    `**Earlier, at <short sha>:**` as the last bullet: `references/follow-up-round.md` ("The page format of a round").
  - In an Open Question, `**Who answers:**` the person or role who decides (the author, the product owner, a security
    reviewer). Its `**Problem:**` states the question, and a later bullet (for example `**The choice:**`) gives each
    answer with its cost.
  - In a Merge Order finding, `**Who acts:**` (`references/several-prs.md`).
  - `**Where:**` each file and line range that the finding is about, one per location, as `` `path:12-34` ``, at the
    commit that the finding describes (the build refuses a path that does not exist there). An entry may say what kind
    of location it is, and says it in a finding about a text:
    - ``Text (<who wrote it>): `path:12-14` ``, a location of text that the finding quotes;
    - ``Cause (<who wrote it>): `path:30-38` ``, code that is the defect, or that makes the quoted text wrong.

    `<who wrote it>` is the PR whose commit wrote those lines (`#15`), or `master, unchanged`, as the blame of
    `assets/pr_attribution.py` gives it. An entry with no kind stays valid.
  - `**Current text:**` or `**Current code:**`, when the finding is about a piece of text (a docstring, a comment, a
    message, a spec sentence) or of code: the text or code as it stands, in a fenced code block indented under the
    bullet. When Where has `Text` entries, quote each of them, in the order of Where, each under a sub-bullet that
    names its location:

        - **Current text:**
          - `src/a.clj:12-14`:

            ```clojure
            "The docstring."
            ```

    The build refuses a finding whose quotations and `Text` entries do not match one for one.
  - `**Where to comment:**` a Markdown link to a line where a reviewer can comment on the PR:
    ``[#15, `path:160`](https://github.com/<repo>/pull/15/files#diff-<sha256 of path>R160)``. Print the bullet with
    `assets/pr_attribution.py link review.json '#15' path:160-168`, which picks the first cited line that the PR's
    diff shows, or the shown line nearest to the cited lines; never write the anchor by hand. Add the bullet wherever
    it helps.
  - `**Problem:**` the statement and summary, by the `clear-communication` skill.
  - optional `**Result:**`, `**Cause:**`, `**Scenario:**`, `**Note:**`.
  - `**Proposed text:**` or `**Proposed code:**`, the replacement in a fenced code block indented under the bullet; or
    `**Possible correction:**`, for a fix described in words.
  - `**Test:**` or `**Tests:**`, each test as `` `namespace/test-name` ``. The build links each to its code and fails
    if the test code lacks it; list pre-existing tests in `existing_tests` in the config. The build finds test names
    of two forms: a `deftest` whose name ends in `-test`, and the description of an `it("…")` or `test("…")` block.
    For another test framework, extend `test_names` in `assets/build.py`.
  - `**File:**` the test file, the first time that a file appears.
  - `**Source:**` or `**Sources:**`, with `report NN` references to the reviewer reports.
- **Show text and code; do not describe them inline.** A quotation or an expression goes in a fenced code block under
  its bullet. Inline code is for a single name, such as a function, a key or a setting.
- **Keep locations out of sentences.** File and line go in `**Where:**`. A sentence in `**Problem:**` names code by
  its name, with no path or line number in parentheses.
- **One problem per finding.** Two faults in one docstring are two findings, unless one repair fixes both.
- **Disproven findings** form their own section near the end, `## N. Disproven findings`. Their bullets say which test
  disproved them.
- **The last section** of a first round is `## N. Changes to the initial assessment`: statements from the first skim
  or from the coordinator that the review showed to be wrong.
- **References:** write `Section 2.3` and `report 04`; the page links both. A file reference in inline code
  (`` `path/to/file.clj:12-34` ``) links to those lines at the reviewed commit. Never cite a local path.

## Evidence values, classes and grades

The Evidence values:

- `Test fails`: a repository test asserts the correct behavior and fails on the reviewed commit.
- `Gap test`: a repository test passes on the reviewed commit and fails with the step it pins removed.
- `Probe run`: code that is not a repository test ran and showed the behavior.
- `Code reading`: traced in the code, or read in the text, and not run, because a run is impossible; the finding says
  why.
- `Settled`: the owner has chosen the behavior, and the review agrees with the choice; the finding says who chose what.
- `Disproven`: a run showed that the suspected problem does not occur.

The Change classes are NEW, WORSE, SAME and BETTER (`references/classification.md`, "Evidence and Change").

The build adds the standard rows to the table of `### 1.1 Terms`, after the review's own terms: one row for each
Evidence value and each Change class, and in a follow-up round the rows of `references/follow-up-round.md`. Their
meanings are those of `AXES`, `NO_AXES_EVIDENCE`, `CHANGE_TERMS` and `GRADES` in `assets/build.py`; a Change row
gives the full definition of `references/classification.md`. Write only the rows of the terms that are particular to
the review; a row of the review with the same term replaces the standard one. Write the table's header even when the
review has no terms of its own: a report without the table gets no standard rows.

A trace disproves a finding only where a run is impossible; the finding then gives the reason. A gap test belongs to a
finding of the form "no test pins this behavior". The table carries no rows for the axes and for the levels of
Consequence, Reached and Fix: the build gives each level its tooltip.

## Section summaries (`summaries.json`)

`{"<section number>": "<markdown>"}`, by the `clear-communication` skill. Name the patterns that the section's
findings share, and link each finding as `[2.1](#s2.1)`. Every group section should have one.

## Diagrams (`diagrams.py`)

A module in the workspace that defines `DIAGRAMS = {"<section>": [(diagram, "caption"), ...]}`. Start from
`assets/diagrams.example.py`. Draw one mechanism per diagram: endpoints, functions, and tables, with labeled arrows. A
caption is one or two sentences, by the `clear-communication` skill. The `diagrams` skill has the reladraw syntax and
how to render it.

## Other documents

Reviewer reports (`reviews/NN-*.md`) and check reports (`checks/*.md`) are shown verbatim. Each document gets a
one-paragraph summary in the config, by the `clear-communication` skill.

- **Tab order:** Methodology, any other `before-report` views, Report, then the other views in the order of `views`.
- **A view with `"placement": "before-report"`** holds reference material that the report cites, such as a
  specification, one document per rule. Link to one of its documents as `[text](#<view key>-<item id>)`, for example
  `[resource parameter](#spec-resource)`. The view key must be lowercase letters only.
- **A document's own diagrams**, in any view: `references/alternate-design.md` gives the form.
- **The number beside a tab's name** counts what a reader looks for there, and its hover text says what it counts. The
  Tests tab counts the tests that the review added. Any other view counts its pages, unless it gives `"count"` and
  `"count_title"`: a view of test code shown as documents (later rounds' tests, probes) sets
  `"count": "7 tests · 4 probes"` and `"count_title": "<what is counted, in a sentence>"`. The build fails on a
  `count` without a `count_title`.
- **An item with `"fold_sections": true`** (the Methodology document, for example) shows its first paragraph and folds
  the rest: the text before the first `##` heading as one block, and each `##` subsection under its heading.
- **A view with `"kind": "proposal"`** shows source changes that the review proposes and did not apply. Each entry of
  `proposals` names a patch file in the workspace, a summary, and the report findings that it corrects
  (`"findings": ["3.2"]`). The build fails if a patch does not apply to the review worktree, and writes each patch
  beside the page. Use it for a verified correction that a test cannot prove, and state the verification in the
  proposal's write-up.
- **The Merge order tab**, in a review of several PRs: `references/several-prs.md`.
- **The Tests view** (`"kind": "code"`) lists the review's test files. The build reads each file's changes in the
  review worktree against `tests_diff_against`, and reads whole a new file that git does not track: nothing needs
  staging. It writes the test code as one patch beside the page.

## The Methodology document

Every page has one, as its left-most tab. Start from `assets/methodology.example.md`. It holds who reviewed what (each
perspective and its report number, the runtime in which each reviewer ran code, which databases or services ran live
and which were only read, and what could not be run), the test writers, the checks, any follow-up rounds and their
method, the context that the review assumed, the evidence values (pointing to `### 1.1 Terms`), and who set the
ratings.

## Generated status

The review's state comes only from blocks that `assets/status.py review.json` writes between markers, which the
report's author places once:

- `<!-- ratings:begin -->` and `<!-- ratings:end -->`, in 1.3 of every report.
- `<!-- status:begin -->` and `<!-- status:end -->`, in a follow-up round: `references/follow-up-round.md`.
- `<!-- prs:begin -->` and `<!-- prfind:begin -->`, in a review of several PRs: `references/several-prs.md`.

Run `status.py` after every change of an axis or a grade, and before every build. The build refuses a ratings block
or a status block that does not match the findings; it does not compare the prs block or the `prfind` block. It also
refuses a sentence anywhere else in Section 1 (outside the generated blocks, the tables and 1.1 Terms) that pairs a
finding number with a grade word.

## View intros

A view's `intro` says what the tab contains and how it was produced. It never states the review's current state (a
grade, a count of open findings, which round is the latest), and it never types a count by hand: a count comes from
the config script (`len(...)` of the view's items) or is left out.

## The config (`review.json`)

See `assets/review.example.json`. Paths are relative to the config file.

- **`assets/make_config.example.py`** writes the config and the staging copies for a larger review (`SKILL.md` step
  6). Its settings block holds the repository, the commits, the review worktree, the local-path substitutions, the
  document lists, the evidence folders, the existing tests, and any `howto` paragraphs. Without the script, copy each
  cited evidence file to `page/evidence/<same path>` with local paths and workspace folder names replaced
  (`<workspace>/`, `~/`, `<tmp>/`, `worktrees/head`, `reviews/evidence/NN/`), point `evidence_dir` there, and put the
  workspace folder names in `forbidden` too.
- **`howto`** holds the paragraphs of "How to use this report"; `copy_intro` opens the Markdown export. Leave
  `howto` out: the build then writes the standard paragraphs (`standard_howto` in `assets/build.py`), which say what
  was reviewed and how to read the page, with the paragraphs for a follow-up round, for a review of several PRs and
  for priority rules of the review's own where they apply, and which name the tabs and say what each standard tab
  holds (`TAB_KEY_HOLDS` in `assets/build.py`). Give `howto` only when the review
  needs to say more; it then replaces the standard paragraphs whole. The page explains the axes and shows the priority
  rules itself, so `howto` does not repeat them. `"howto_view": "<view key>"`
  moves the panel from the top of the Report tab to the top of that view's tab; a review page sets it to `"method"`.
  The build fails if no view has that key.
- **`purpose`** is what the change is for: `feature`, `fix` or `refactor` (`references/classification.md`, "Settle
  the context first"). Section 1.3 states it too. Give it in every review: the build accepts a config without it, and
  the page then says that the review recorded no purpose.
- **`priority_rules`** names a copy of `assets/priority.json` in the workspace, when your superior changed the rules
  for this review (`references/classification.md`).
- **`prs`** and **`prs_base`**, in a review of several PRs: `references/several-prs.md`.
- **`review_kind`** (default `Code review`) names the kind of review in the page header, in a finding's Copy text and
  in the standard `howto`. **`failing_status`** (default `Test fails`) is the Evidence value whose tests the page
  counts as failing. **`status_notes`** maps an Evidence value to the sentence that a finding's Copy text puts above
  its tests; it adds to, and replaces entries of, the built-in notes for `Test fails` and `Gap test`.
- **`reviewed_url`** sets the link of the reviewed commit; the default is the commit on GitHub. Set it to `null` for a
  commit that exists only locally (for example, a merge of several PRs made for the review): the page then shows the
  commit and `reviewed_label` with no link, and file references have no link. `source_url` sets the link base of file
  references explicitly (a URL that ends in `/`, to which the path is added). `path_aliases` maps a short prefix used
  in the report to the full folder, for example `{"SRC/": "backend/src/my_app/billing/"}`.
- **`layout`** is `"file"` (the default) or `"folder"`:
  - The file layout writes one HTML file (`out`, default `review.html`) that holds everything, and writes the patches
    beside it in the workspace.
  - The folder layout writes a folder (`out_dir`, default `site`) to publish whole: `index.html`, the patches, and the
    review as text for readers that do not parse HTML (`review.md`, the Markdown export with every part, and
    `review.json`, the page's data). The build needs `node` for it, to run `assets/export.js`. It empties the folder
    first, and fails if the folder exists and holds no page that the build wrote.
- **The Markdown export** ("Copy as text"): a view's `"copy": true` or `"copy": false` changes its default; the
  Alternate design tab takes `"copy": true`.
- **A finding's Copy button** names each `report NN` by its tab name, so write references as `report NN` or
  `report NN (finding M)`.
- **The table at the top of the Report tab** has a box in each row, and a box at the top of that column that selects
  or clears every row shown. **Copy selected** copies the selected findings, shown or hidden, in the order of the
  report: the line that names the review once, then each finding as its own Copy button gives it, with a sentence that
  names the reviewer report it summarizes and the evidence files it cites, then where the rest of the review is. One
  selected finding gives its own Copy text. The page does not store the selection.
- **The reader's notes**: the To fix and Wontfix buttons of each finding, the Comment button that follows a
  selection of text, and **Copy my notes for Claude**. `SKILL.md` ("The reader's notes") says what they store and how
  to read the copied text. Nothing in `review.json` configures them.
