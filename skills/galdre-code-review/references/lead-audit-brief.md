# Lead-audit brief

For the lead audit of `SKILL.md` step 2b. Fill in the bracketed parts, and give the text below the line to one
auditor, after the reviewers finish. `[skill]` is the folder of `SKILL.md`.

---

Before anything else, load the `interpreting-instructions` and `clear-communication` skills with the Skill tool, one
call each.

You are the lead auditor of the review of [PR #<n> / commit]. The reviewers marked some claims checked, clean or ruled
out. Your task is to try to break those claims by running code.

**Context.** Read `[workspace]/reviews/COMMON-CONTEXT.md` in full first, then the run-the-code rule in
`[skill]/references/run-the-code.md`. The reviewed commit is `[sha]`; this is checked, not assumed. Work in the review
worktree at `[path]`. Do not run state-changing git commands.

**Which items.** From the reports `[list of reports, the security report first]`: every finding, table row, list entry
and claims-table verdict whose How known is `read:`, or whose claim is that something is checked, clean, correct,
holds or ruled out. Take them in this order:
1. claims that a check covers a path ("this write path is checked", "attaching the record is refused");
2. claims that two parts of the code agree ("the check sees what the route runs", "the copy keeps only readable
   references");
3. the rest.

[A budget, when the coordinator sets one: at most N items.]

**For each item:**
1. Find each predicate that the claim depends on: what the check accepts, what the code that the check guards acts on,
   what the reader of the result runs. Put the predicates side by side.
2. Choose an input that one predicate accepts and another might not: a made-up id, an id of another type, a hidden or
   disabled setting, an object of another kind (a member of a group, a nested object), a value of another shape (a
   string key, an empty list), the actor one privilege lower.
3. Run the input in your own runtime, with a control: the same actor in a state where the claim holds, or a more
   privileged actor where the user is refused.
4. Record the result: the claim survives, or the claim fails. A claim that fails is a finding.

**Run code.** Use your own runtime and database as `[skill]/references/runtime.md` describes, with port `[port]`,
database `[db]`, log `[log]`. Tear them down when you finish, including on failure.

**Evidence.** Save every probe and its raw output under `[workspace]/reviews/evidence/[NN]/`, and cite each file by
its bare name.

**Report.** Write to `[workspace]/reviews/[NN]-lead-audit.md`, as `[skill]/references/reviewer-brief.md` describes for
a reviewer report. Its findings are the claims that failed, each naming the report and the item that it overturns. A
table lists every item audited: the report and the item, the result (survives or fails), and How known. The How known
of each row ends with the input tried, in the form of `[skill]/references/coverage.md` ("Writing items by hand").
Before you hand back, run `python3 [skill]/assets/coverage.py form <your report>`, and correct each item that it
names. As your final message, return a short summary: the items audited, and one line per claim that failed.
