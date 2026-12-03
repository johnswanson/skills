# The five axes

Read this file before you rate a finding. `references/classification.md` gives the rest of the rating: the context,
Evidence and Change, the suggested priority, and the findings without a priority.

For each of the first three axes, write one sentence of fact first, then the level that it supports.

| Axis | The sentence states | Levels |
|---|---|---|
| **Consequence** | the worst outcome | for code: Severe, Wrong, Fragile, Friction; for prose: False, Unclear, Untidy |
| **Reached** | the condition under which the outcome happens | Always, Common, Rare, Unsupported, Unknown |
| **Fix** | the smallest correction | Line, Local, Design |
| **Evidence** | (no sentence) how the review knows | the evidence values of `references/page-format.md` |
| **Change** | (no sentence) how the reviewed commit compares with the base commit | NEW, WORSE, SAME, BETTER |

Rate each axis by itself. A fact of one axis never moves the level of another: a race's small window is a fact about
Reached, and leaves the Consequence where it was.

## Consequence

Consequence has two scales, and a finding is rated on exactly one. Decide first which: a finding is about the thing
that its correction changes.

- **A finding about the code** (what the code does, or how it is built) is Severe, Wrong, Fragile or Friction.
- **A finding about prose** (a text) is False, Unclear or Untidy.

When code and a text disagree:

- When the code is clearly wrong, the finding is about the code; when the text is clearly wrong, the finding is about
  the text.
- When it is not clear, do not decide. Raise one finding that states the mismatch and says that either the code or the
  documentation is to be corrected. Rate it False: as things stand, the documentation states something that the code
  does not do, whichever of the two is corrected. Its Fix sentence names both corrections, and its level is that of
  the smaller one. The mismatch alone does not make the finding an Open Question.

**A breach of a rule of the project** is rated like any other finding, on the scale of the thing that its correction
changes:

- When the breach leaves documentation false or incomplete, it is a finding about prose, and the definition of False
  decides it: formal documentation that leaves out a fact so that a reader acts wrongly is False.
- When the correction changes code or configuration, it is a finding about the code.

In both cases, the consequence is what the rule protects. A hand edit of a generated file is lost or contradicted at
the next generation: Wrong. A file that skips the project's rule for naming costs each later reader a search:
Friction. When you cannot tell what the rule protects, the finding is Fragile.

On either scale, state the worst outcome that the evidence shows, with no discount for how seldom it happens: that
belongs to Reached.

**A finding about the code:**

| Level | The worst outcome |
|---|---|
| **Severe** | Data that the product is trusted with is lost, corrupted, or shown to someone who must not see it; a security boundary fails; or the service is down for its users. The harm is done before anyone sees it, or it cannot be undone by correcting an input. |
| **Wrong** | A feature gives a wrong result or fails. |
| **Fragile** | Nothing is wrong today, and a later change can break the behavior without anyone noticing: no test pins it, a guard holds only by convention. |
| **Friction** | The code costs more to read, change, test or run than it needs to, and no result is wrong. |

- A failure that the operator sees at once and ends by correcting an input (a refused start on a bad setting, a
  request refused with a clear error) is Wrong at most. The same mistake accepted in silence, with data then written
  to the wrong place, is Severe.
- Size matters for Severe. A disclosure of a low-value fact (a name that the reader could guess) is Wrong.
- **A gap in the tests**, and a hazard that no code path reaches today (nothing stops a later caller from misusing a
  function), are findings about the code, and Fragile. The sentence says what later change would break the behavior
  unnoticed.

**A finding about prose:**

| Level | The worst outcome |
|---|---|
| **False** | Formal documentation is false or misleading: it states or implies something the code does not do, or leaves out a fact so that a reader acts wrongly. A reader acts on it, and wastes the time until they find out. |
| **Unclear** | Formal documentation is true, and has a clarity finding by the `clear-communication` skill: it can be read two ways, or the reader cannot tell what is meant. |
| **Untidy** | Any other fault in a text: false or misleading comments, names and descriptions inside test code; out-of-date descriptions of merged PRs; style, wrapping and redundancy in text that is true. |

- Do not rate a text by what the product then does: the consequence of a false text is the one that the table gives.
- Formal documentation is the text that a reader acts on as on code:
  - production docstrings, and production code comments that state behavior;
  - setting and environment-variable descriptions;
  - API specs and contracts, including their pointers into the code (a pointer that lands on the wrong code is false);
  - error and response messages that give advice (advice that leads to another error is false);
  - customer-facing documentation.
- False applies when the PR wrote the text, when the PR changed behavior that now makes the text false, and to text
  that the PR did not touch when the review finds it false. Change says which.
- Open-findings triage after a review uses the same rule: a False finding is important, and an Untidy one is not.

## Reached

| Level | The condition |
|---|---|
| **Always** | No condition is needed: every use of the changed path meets the problem. For a text: every reader of it is told the false thing. |
| **Common** | A condition is needed, and normal use of the product produces it as a matter of course (a table that has rows, a user who is not an admin, a second request to the same route). |
| **Rare** | A condition is needed that normal use does not produce as a matter of course: a particular configuration, a particular order of steps, a particular timing, or a failure. |
| **Unsupported** | A state that the product does not support. The sentence names the fact that says so. |
| **Unknown** | You could not find out whether the state occurs. |

- Name the condition, and give no probability: "needs two nodes that write at the same moment" can be checked, and
  "unlikely" cannot.
- **A finding about a text is reached by its readers.** A false sentence in a docstring is false for every reader of
  the docstring: Always. Do not rate the product state in which the reader's mistake would matter. The same holds for
  a Fragile finding and for a Friction finding: a missing test is missing in every run, so the level is Always unless
  the weakness exists only under a condition.
- Unsupported needs a source: a document, the deployment facts, or the user's statement. Do not infer it from the
  condition being rare.
- A condition outside the product (the credentials that an operator gave it, for example) is rated like any other:
  Common when normal deployments have it.
- Before you write Unknown, look: in the repository, in the deployment facts, and in what the user has said. A finding
  that stays Unknown becomes an Open Question that names who can answer.

## Fix

| Level | The smallest correction |
|---|---|
| **Line** | A few lines, with no new logic: a corrected sentence, a changed condition, a renamed thing, even in several files. |
| **Local** | New or changed logic inside one unit (a function, a namespace, a module), with its tests. |
| **Design** | A change to a contract, a stored format or a structure, or to several units together. |

Fix never lowers the level of another axis, and a reviewer does not withhold a finding because its fix is large.

Rate the smallest right correction, which may differ from the obvious one. A problem in a state that the product does
not support may need no code: one sentence of documentation that says so is then the fix, and the level is Line.
