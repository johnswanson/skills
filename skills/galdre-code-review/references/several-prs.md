# A review of several PRs

Read this file at step 0 when the review covers several PRs (a stack, or a set reviewed as one change). It adds to
`SKILL.md` steps 5 and 6, to `references/classification.md`, to `references/page-format.md` and to
`references/follow-up-round.md`.

## Merge Order findings

**Merge Order**, in a review of several PRs merged together: a test, or other code, that is right on its own PR and
fails once another PR is merged under it. Neither PR can carry the fix alone, so the PR that merges second fixes it
when it rebases. The finding names that PR under the author's planned order, and says what changes if the order
changes; with no planned order it names both PRs and says that the second to merge acts. A finding that one PR can fix
by itself is an ordinary finding.

## The report

In a review of several PRs (a stack, or a set reviewed as one change), give every finding its `**PR:**` bullet
("The bullets of a finding" below):
- Attribute a finding by `git blame` of its cited lines at the reviewed commit, never by which PR's diff contains
  the file. `python3 <skill>/assets/pr_attribution.py review.json` maps the lines of each cited range to the PRs
  (from the config's `prs`, `prs_base` and `prs[].commits`), and writes `pr-attribution.txt`.
- Then judge each finding. The primary PR is where the cause lives, and blame does not always show that PR: a PR
  can expose a fault in code that no PR of the review wrote, and a cause can lie in lines that the finding does not
  cite. When your judgment departs from blame, say why in the bullet.

## The bullets of a finding

- In a review of several PRs (a stack, or a set reviewed as one change), `**PR:** #<primary> (also #<n>, #<m>).` in
  every section that has a rating bullet: a Settled record, a disproven finding, and a finding that is a whole
  `## N.` section need one too, and a section of information needs none. The primary PR is where the cause lives; an
  "also" PR holds a necessary part of the cause. "The report" above says how to attribute.
  - When the cause is in code that the PRs sit on, which the bullet calls `master`, and a PR only exposes that code,
    write that PR as primary and `master` in the also list: `**PR:** #14 (also master).`
  - When your judgment differs from what `git blame` of the cited lines shows, say why in a clause after a
    semicolon: `**PR:** #13 (also #12); blame gives #12 more lines, but the cost is #13's views.`
  - The page shows the PRs as chips on the finding's heading, and adds a PR filter. The Markdown export puts
    `[PR #<primary>, also #<n>]` in the heading.
  - The build refuses a malformed `**PR:**` bullet, two of them in one section and, once any section has one, a
    section that has a rating bullet and no `**PR:**` bullet.
- In a Merge Order finding, `**Who acts:**` the PR that updates the code, and what changes if the merge order
  changes.
- In a review of several PRs, the build refuses a finding whose typed Where entries are all `master` (the text or code
  is unchanged, so no PR's diff shows it) and that has no `**Where to comment:**` bullet with a link.

## The config

- In a review of several PRs, list the PRs in `prs`, each with `stacked_on` when it is stacked on another PR of
  the review, and write your `recommendation` for each PR there ("Generated status" below).
- **`prs`** lists the PRs of a review of several PRs, bottom of the stack first. `status.py` reads `pr`, `graded_head`,
  `recommendation`, `verdict` and `verdict_at` ("Generated status" below). `stacked_on` is the number of the PR of `prs`
  that this PR is stacked on, for the map of the Merge order tab; leave it out of a PR that is stacked on no PR of the
  review. The order of the list does not give that relation. `assets/pr_attribution.py` also reads the commits of each
  PR:
  - `prs[].commits`: the PR's commits. Without it, a PR owns
    `git rev-list <previous PR's graded_head>..<its graded_head>`, which is right for a stack; give `commits` for PRs
    that are not stacked.
  - `prs_base`: the commit that the bottom PR sits on, needed when some PR has no `commits`. A blamed commit that is
    in no PR and is an ancestor of `prs_base` counts as `master`.

## Generated status

- `<!-- prs:begin -->` and `<!-- prs:end -->`, in 1.2 of a review of several PRs: one row per PR of the config's `prs`
  list (`{"pr": 123, "graded_head": "<sha>", "stacked_on": 122, "recommendation": "...", "verdict": "...",
  "verdict_at": "<sha>"}`), with its state on GitHub, a flag when the head moved past the graded one, and, with
  `reviewer_login` in the config, the reviewer's latest GitHub review and whether it is on the current head.
  `status.py` also writes what GitHub answered to `pr-status.json` beside the config, for the Merge order tab. Two
  cells are written by hand, in `prs` and never in the report. The table and the Merge order tab show both, and no
  script fills either:
  - `recommendation` is the reviewing agent's own recommendation, under the heading "Reviewer agent's recommendation".
    Write it on your own judgment, without asking. At every regrade, write it again for the graded head, or remove it.
    A stacked PR contains the code of the PRs under it, so its recommendation takes account of their findings not
    done. An Open Question bears on every PR that it names, as primary or as an "also" PR. A PR without one shows
    "None given."
  - `verdict` is the decision that the user made, under the heading "Decision", and `verdict_at` is the commit at
    which the user made it. Write the two only when the user has explicitly ruled on that PR, the decision in the
    user's words, and never propose a value for either. A PR without them shows "No decision is recorded." The build
    refuses a `verdict` without `verdict_at`, and a `verdict_at` without a `verdict`.
    - A recorded decision stays until the user changes it: never remove or change one, whatever the PR's later
      commits do.
    - The page shows the decision with its commit: "<verdict> (decided at `abc1234`)". When the PR's head on GitHub is
      no longer that commit, it adds "the PR has 3 newer commits", or "the PR has newer commits" when GitHub's list
      of the PR's commits no longer holds the commit of the decision (after a rebase, for example). Tell the user
      that the PR has moved since the decision, and leave the cell as it is.
- `<!-- prfind:begin -->` and `<!-- prfind:end -->`, in 1.2 of a review of several PRs whose findings carry `**PR:**`
  bullets: one row per PR, with two counts of the findings not done, each by suggested priority (an Open Question and
  a Merge Order finding by its label). A finding is not done while its grade is any but FIXED, DISMISSED or REFUTED.
  - The findings that have the PR as primary: the findings whose cause that PR holds.
  - The findings that have the PR as primary or as an "also" PR: use this count for the Open Questions, each of which
    bears on every PR that it names.

## The Merge order tab

- **The Merge order tab** is built by the build itself, as the first tab after the Report, when `prs` in the config
  lists two or more PRs ("Generated status" above). It shows:
  - a map with one box per PR, and an arrow from a PR to the PR that it is stacked on. The relation comes only from
    `stacked_on` in the entries of `prs`. When no entry has `stacked_on`, the map shows the PRs side by side and says
    that no order was given;
  - for each PR: its title and its state on GitHub, as `assets/status.py` recorded them in `pr-status.json`; the
    counts of the prfind block; each Open Question and Merge Order finding not done that names the PR, with a link;
    the reviewing agent's recommendation; and the user's decision.

  The build refuses a `stacked_on` that is not the number of another PR of `prs`, a relation that goes in a circle, a
  missing `pr-status.json` or one that lacks a PR of `prs` (run `assets/status.py`), and a view of the config with
  the key `mergeorder`.

## The decision on a PR

Write a `verdict` cell, with the commit of the decision in `verdict_at`, only when the user has explicitly ruled on that
PR, in the user's words, and never propose a value for it. A recorded decision stays until the user changes it: when the
PR has moved since, tell the user, and leave the cell as it is.

## Several PRs, regraded one at a time

When the review covers several PRs (a stack, or a set reviewed as one change), each PR is regraded at its own new
head, because the author can fix and push PR by PR. Each such regrade is a follow-up round for that PR's findings, and
step 9 of `references/follow-up-round.md` is part of it, not a later cleanup:

- In the same step that records the regrade, add the `**At <short sha>:**` bullet to every finding that the regrade
  graded, with the sha of that PR's graded head, and add every new finding to the report, rated.
- Give every new finding its `**PR:**` bullet, and check the bullets of the regraded findings. Attribute by `git blame`
  of the cited lines at the new head, never by which PR's diff contains the file, then judge ("The report" above). Run
  `assets/pr_attribution.py review.json` with `reviewed_sha` set to the new head; it takes a finding's citations from
  the citation table of that file's step 4 when the finding has rows there.
- Then record the PR's graded head in the config's `prs`. Write the PR's `recommendation` there again for the graded
  head, or remove it. Write its `verdict` and `verdict_at` only when the user has explicitly ruled on that PR, in
  the user's words, and leave a recorded decision as it is: the page says when the PR has moved since the decision,
  and you tell the user so ("Generated status" above). Run `assets/status.py`, update the
  section summaries, rebuild, and publish to the same place.
- A round's other work goes into the tabs where the first round's work of the same kind is, in the same step, and not
  only into the Follow-up tab: its test runs and probes into the test reports, its test code into the Tests tab (as a
  document when it does not apply to the review worktree), its checks into Checks, its reports into the coverage
  ledger, any correction of the review's own earlier work into "Changes to the initial assessment", and any change of
  method (live databases or not, for example) into the Methodology tab.
- A grade that exists only in a regrade file, a comment or a chat message is not recorded. The page's FIXED and OPEN
  counts must always describe the latest graded heads.
- The Methodology document states, for each PR, what its grades rest on: the review's own tests, a live run, or the
  author's runs. Code that touches a database engine, a driver, isolation or permissions is run against the engine
  (`references/runtime.md`, "Run the code"). A `recommendation` to approve that rests on reading, because no run was
  possible, says why; get an independent second reader of that code before you write the recommendation.
- Before you tell your superior the state of a PR, check just then, and say: whether the host's head is the graded
  head, what the author's latest word on the PR is, and the state of every PR under it.
- A PR that was not regraded since the last round keeps its last grades. Where its author claims a fix that no regrade
  has checked, say so in the finding's latest bullet ("author reports FIXED at <sha>, not verified").
