# Base-commit check brief

For the check of `SKILL.md` step 4. Fill in the bracketed parts, and give the text below the line to the agent.
`[skill]` is the folder of `SKILL.md`.

---

Before anything else, load the `interpreting-instructions` and `clear-communication` skills with the Skill tool, one
call each.

**Question.** For each finding below: did the thing at fault (the code, the guard, the guarantee, the text) exist at
the base commit `[base sha]`, before this PR, and did the same problem occur there?

**Findings.** [The findings to check, and for each the specific comparison that the coordinator wants.]

**Setup.** The coordinator created a worktree at the base commit, `[workspace]/worktrees/base`. Start one runtime
there as `[skill]/references/runtime.md` describes: port `[port]`, database `[db]`. Before you start, read the
run-the-code rule in `[skill]/references/run-the-code.md`. Do not run state-changing git commands.

**Method.** For each finding, run the equivalent scenario at the base commit. Write the closest scenario that the base
code supports, because the PR's own tests might not run there (the PR added the code that they call). For behavior
that the PR introduced, say "not present before the PR". When the coordinator asks, also check whether other types or
code paths have the same defect at the reviewed commit.

When the finding is about new code (a migration, a new write), "not present before the PR" is the start, not the
answer. Check also whether the outcome that the new code leads to (for example, a token that reaches an endpoint)
existed at the base commit by another route. Then class the finding by where the fault is:

- The fault is in what the change adds (the new thing does not do what it is meant to do): NEW.
- The fault is in older code, and the change only adds a route that reaches it: WORSE ("reachable by more routes"), or
  SAME when the new route changes nothing about the problem.

**Classes, one per finding.** "The change" is this PR.
- **NEW**: the thing at fault did not exist at the base commit, or it existed and the problem does not occur there. A
  flaw in something that the change adds is NEW: a feature that does not do what it is meant to do, a guard with a
  hole, a guarantee that the change states and does not keep. This holds even when the product was worse off without
  the thing: compare the problem at the two commits, never the product with and without the feature.
- **WORSE**: the thing at fault existed at the base commit with the same problem, and the change makes the problem
  more frequent, more severe, or reachable by more routes.
- **SAME**: the thing at fault existed at the base commit, and the problem occurs there in the same way.
- **BETTER**: the thing at fault existed at the base commit with the problem in a wider form, and the change narrows
  the problem without removing it. BETTER is never the class of a flaw in what the change adds.
- **UNDETERMINED**: say what is missing.

For WORSE and BETTER, say how. An example of NEW: a change adds a check that refuses an unsafe operation, and the
check has a window in which the operation still goes through. At the base commit every such operation went through.
The class is NEW, not BETTER: the check is the change's own, and it does not do what it is meant to do.

**Batch independent tool calls.** Every turn re-reads your whole context. Put calls that do not need each other's
results in one turn.

**Evidence.** Save each probe and its output under `[workspace]/checks/evidence/[id]/`, and cite the file names.

**Report.** Write `[workspace]/checks/[id].md`: a glossary of terms, then one section per finding with the class, the
scenario run at each commit, the actual output, and the evidence files. Tear down the runtime when you finish. Leave
the base worktree in place: the coordinator removes it.
