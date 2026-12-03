# Follow-up round

The round answers, for each earlier finding: is it still true at the new head? It also reviews what the new commits
changed.

Terms:

- **Reviewed commit**: the commit that the earlier round examined. **New head**: the commit that this round examines.
- **Grade**: the state of one earlier finding at the new head.
- **Drift**: a citation (file and line) that was correct at the reviewed commit and points elsewhere now, because the
  file changed.

## Grades

| Grade | Meaning |
|---|---|
| **OPEN** | The finding is still true at the new head. Its test still fails for the same reason, or the cited code still does what the finding says. |
| **FIXED** | The finding is not true at the new head, because the code or the text changed, and the change removes the problem. |
| **DISMISSED** | Both sides agree not to fix it in the PRs under review: the owner moved it to a backlog or ruled it unimportant, and the review accepts that. The sentence says who dismissed it and where it went. Like FIXED, it counts as done. |
| **CHANGED** | The finding is not true as written at the new head, because the code changed (or the PR was closed), but the change does not simply fix it: the finding needs a new look. The sentence says what changed. |
| **REFUTED** | The finding was not true at the reviewed commit either: its claim or its citation was wrong when written. |
| **UNVERIFIABLE** | This round cannot decide. The sentence says what is missing: for example, the test no longer runs because its setup broke. |

A finding whose test now passes is FIXED only after step 5's checks. A test whose control assertion now fails grades
UNVERIFIABLE, not FIXED: the test broke.

## Steps

1. **Which commit was reviewed.** Read it from the earlier page or report. If an earlier report names no commit, find
   it: match its quoted diff stat or file list to a commit. Check with git that the reviewed commit is an ancestor of
   the new head (`git merge-base --is-ancestor`). After a rebase or a force-push it is not: then compare by content,
   and say so.
2. **Pin the new head.** Create a new workspace, `scratch/review-<pr>-<new short-sha>/`, and in it a worktree at the
   new head. For side-by-side runs, also create a worktree at the reviewed commit: the first round removed its own
   when it published. Tell your superior both commits, the commits between them
   (`git log --oneline <reviewed>..<new head>`), and the file count of `git diff --stat <reviewed>..<new head>`, and
   go on without waiting for confirmation.
3. **Drift first.** For each finding, list the files that carry its mechanism and run
   `git diff --stat <reviewed>..<new head> -- <files>`. No change in those files is not enough to grade the finding
   OPEN: still run its test. Derive every line number again at the new head; never carry one over.
4. **Citations.** For each file and line that an earlier finding cites:
   - the file did not change, and the line does not show what the finding says: the citation was wrong when written
     (REFUTED, or a corrected citation if the claim still holds elsewhere);
   - the file changed: drift. Give the line at the new head.

   Put both kinds in one table with the columns `Finding`, `At the reviewed commit`, `At the new head` and `Kind`
   (`assets/pr_attribution.py` reads the first and the third). Never report drift as an error of the earlier round.
5. **Re-run the earlier tests unchanged, first.** Load the `writing-tests` skill before the re-run. Report that
   result as the grade's evidence. Then, for each test that now passes:
   - Show that the test still catches the defect: apply it to the reviewed commit, or revert the fix at the new head,
     and see it fail. Revert a fix only in a worktree that the coordinator created for that.
   - Show that it passes for the right reason: the protected value is present and correct, not missing (a row that
     disappeared passes a test that checks that the row has no secret).
   - If the earlier fixture models a state that the new code can no longer produce, write an adapted test. Report it
     apart from the unchanged one, marked supplementary, with the reason.
6. **New findings.** Review the commits between the two heads with the earlier perspectives, smaller in scope.
   Behavior that a fix introduced, or a defect that a fix exposed, is a new finding with a new number.
7. **PR description.** Check each sentence of the current PR description against the code at the new head.
8. **Comment resolution**, when findings of the review were posted as comments on the PR, or your superior gives
   comments: grade each comment ADDRESSED, PARTIALLY ADDRESSED, NOT ADDRESSED, MOOT (the code is gone, or a better
   change replaced the request) or UNCLEAR (the comment asked for no code change). Judge against the file at the new
   head, not against a diff range: a comment can be resolved in a commit before the range. When a finding's heading
   and its recommendation disagree, the recommendation decides. Record "addressed in substance; the suggested test was
   not added" where it applies.
9. **Report and page.** Rebuild by the same `references/page-format.md`:
   - Keep every earlier finding's number. Add the bullet `**At <short sha>:** <GRADE>. <one sentence>.` after its rating
     bullets, one per round. Record a corrected rating with `**Rating changed:**`, and an answered Open Question with
     `**Answer:**`: "The page format of a round" below gives both bullets, and says what an answered Open Question
     becomes.
   - **Rewrite each OPEN or CHANGED finding for the new head.** Its `**Where:**`, its `**Current text:**` or
     `**Current code:**`, and its `**Problem:**` describe the new head: the files, the lines, the quoted text and the
     behavior there, with `Text` and `Cause` entries and `**Where to comment:**` where `references/page-format.md`
     asks for them. Move those bullets, as they were, into a last bullet `**Earlier, at <reviewed short sha>:**`,
     nested and unchanged. The build fails on a Where path that does not exist at `reviewed_sha`, which is now the new
     head.
   - A finding whose files did not change between the two commits keeps its bullets as written, and gets no
     `**Earlier, at ...:**` bullet.
   - A FIXED, DISMISSED or REFUTED finding keeps its `**Where:**`, its `**Current text:**` or `**Current code:**`, and
     its `**Problem:**` as written; the build does not check its paths. Its grade bullet says what changed.
   - Section 1 states both commits. Its counts, its list of what is still open and, for several PRs, its table of each
     PR's state come from `assets/status.py` ("The page format of a round" below, and for several PRs
     `references/several-prs.md`): run it, then the build.
   - New findings and new Open Questions go in new sections, rated as in the first round. The citation table and, when
     step 8 ran, the comment table are sections of their own. "The page format of a round" below says where a round's
     sections go.
   - Set `reviewed_sha` to the new head, and publish to the same place as the earlier page (the same Artifact, or the
     same address with the user's publishing command), so that the link stays.

## The page format of a round

These rules add to `references/page-format.md` for the report of a follow-up round.

The bullets of a finding, at their places in the order of "The other bullets" there:

- In a follow-up round only, `**At <short sha>:** <GRADE>. <one sentence>.`, one bullet per round; the last one is the
  finding's current grade. Nothing but the sha stands before the colon (a PR number or a second sha goes after the
  grade). GRADE is OPEN, FIXED, CHANGED, REFUTED, UNVERIFIABLE or DISMISSED ("Grades" above). The build refuses any
  other word, and any other form of the bullet. A Settled record and a disproven finding carry no such bullet.
- In a follow-up round, `**Rating changed:**` in a finding whose rating the round corrected: which axis, from what
  to what, and the fact that changed.
- In an Open Question that a follow-up round finds answered, `**Answer:**` who answered and what, in every case.
  The rest of the finding then follows the answer:
  - The code changed to the chosen behavior: the finding keeps its `[Open Question]` label, and gets the round's
    grade FIXED.
  - The current behavior was the choice: the finding becomes a Settled record, with no label, the one rating bullet
    `**Evidence:** Settled.` and no grade. Its text says who chose what.
  - The answer leaves a defect: the finding becomes an ordinary finding. The label goes, all five axes are rated
    (Reached is known now), and the finding gets the round's grade like any other finding.
- A test that a later round wrote, and that the page shows as a document, is named in the sentence of the grade and not
  in a `**Test:**` bullet, unless `existing_tests` lists it.
- In a follow-up round only, on a finding that the round rewrote, `**Earlier, at <short sha>:** <what changed, in one
  clause>.` as the finding's last bullet.
  It holds the finding's earlier `**Where:**`, `**Current text:**` or `**Current code:**`, and `**Problem:**` as nested
  bullets, indented two spaces, exactly as they read before the round rewrote them (step 9 above). The page shows this
  bullet closed. The build checks its paths at its own sha.

The report and its generated status:

- A follow-up round renumbers no earlier section, and appends its own sections after the last section of the first
  round, `## N. Changes to the initial assessment`: new findings, new Open Questions, the citation table and, when the
  round has one, the comment table.
- In a follow-up round, the build adds to `### 1.1 Terms` the row `Reviewed commit, new head` (the two commits) and
  one row per grade, with the meanings of "Grades" above. A row of the review with the same term replaces the standard
  one.
- `<!-- status:begin -->` and `<!-- status:end -->`, in 1.2 of a follow-up round: the counts, by priority and grade,
  of every finding except the Settled and the Disproven, and every finding not done, by priority. The grade comes
  from the finding's `**At <sha>:**` bullets. A finding without such a bullet (a finding new in the round) is counted
  as "Not graded", and is listed among the findings not done.
- Every tool that reads grades imports `load_grades` from `assets/build.py`. Never parse the `**At <sha>:**` bullets
  with a pattern of your own.

## Several PRs

When the review covers several PRs, `references/several-prs.md` says how each PR is regraded.

## Rules

- Grade every earlier finding that takes a grade ("The page format of a round" above, at the `**At <short sha>:**`
  bullet, names the two kinds that take none). Such a finding with no grade is a gap in the round.
- An earlier finding's ratings stay unless the new head changes a fact that a rating rests on. Ask your superior
  before you change a rating.
- The round asks about the ratings of new findings only after the page is published (`references/classification.md`,
  "Showing the ratings to your superior").
- Do not run a test whose setup rewrites a tracked file in the worktree; find a check that only reads.
- Tear down every runtime and database as `references/runtime.md` says, and remove this round's worktrees as
  `SKILL.md` step 6 says.
