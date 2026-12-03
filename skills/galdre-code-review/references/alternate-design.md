# An alternate design

Read this file at `SKILL.md` step 3b, which is optional: when several findings come from one design choice, and your
superior wants the alternative worked out. The part on diagrams holds for a document in any view.

When several findings come from one design choice, and your superior wants the alternative worked out, it becomes an
"Alternate design" tab: a proposal for discussion, not a finding.

1. Early, while reviewers or test writers still run, a rough sketch: a short design note, a small pure-function
   prototype in its own runtime, and checks of the prototype against the rule that it implements.
2. After the reviews (or with the test writers, if your superior asks), the full version: a design document with
   diagrams placed in it, a prototype with checks, what the design closes and costs, the open questions, and a path
   from the PR as it stands. It must answer the specification rules of `SKILL.md` step 1.
3. After `final-report.md` is numbered, the design document cites report sections ("closes Section 3.2") only where it
   bears on a finding.

The prototype and its checks go outside the worktree, in `proposals/alt-design/`; on the page they are the design
document's evidence files.

## A document's own diagrams

A document in any view, such as the Alternate design, can carry diagrams: give its item `"diagrams": "<module>.py"`, a
module in the `diagrams.py` format whose keys are names, not section numbers. The Markdown places each key with a line
that holds only `[[diagram:<key>]]`. The build fails unless every key has exactly one such line and every line names a
key.
