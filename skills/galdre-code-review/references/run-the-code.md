# Every claim about behavior rests on a run

This rule binds every agent of the review, the coordinator included.

No agent of the review writes "checked", "confirmed", "verified", "holds", "clean", "correct" or "ruled out" about how
code behaves without running code that confirms it, unless a run is impossible.

1. **Scope.** The rule covers every claim about what code does: a finding, every table row (a claims-table verdict, a
   chokepoint row, a read-path row), every entry under "checked and clean" or "ruled out", a prose-pass verdict on
   whether a docstring states what the code does, a follow-up grade, and a `recommendation` on a PR or an answer on
   whether a change is ready to approve.
2. **Impossible.** A run is impossible when the claim is not about behavior (the grammar of a sentence, whether a
   docstring exists, what a comment literally says), or when no runtime can be had after the alternatives in
   `references/runtime.md` were tried. Costly is not impossible: a claim that needs a database engine, a premium
   feature, a second user or a container is run.
3. **How known.** Every item of every reviewer report says how it is known: `run: <evidence files>`, or
   `read: <why a run is impossible>`. A claim known by reading has the Evidence `Code reading`; it is never reported
   as checked. An item that says something holds, is clean or is ruled out, and is known by a run, also names the
   input that would have shown it false, at the end of its How known (`references/coverage.md`, "Writing items by
   hand").
4. **A run must be able to fail.** A run that confirms a claim includes a control (the `writing-tests` skill), and an
   input chosen so that the run shows the claim false if the code is wrong. For a claim that a check covers a path,
   the input is one that the guarded code accepts and that the check's own predicate might not accept: a made-up id, a
   hidden setting, an object of another kind, a value of another shape. A run of the ordinary case says nothing about
   whether a check covers a path.
5. **Briefs carry the rule.** In a brief, never offer reading in place of a run ("or traced it end to end"), and never
   tell an agent not to start a runtime when its claims need one; give a runtime to a prose reviewer too, when its
   verdicts are about behavior. Send a report that breaks the rule back to its author.
