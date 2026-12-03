---
name: docstrings
description: Rules for docstrings and code comments - a docstring is the caller's contract, a comment earns its place by a local "why" - with the failures to cut (outward pointers, implementation in the contract, documented conformance, drift-bait, ALL-CAPS emphasis, leftover monologue). Use whenever writing, editing or reviewing a docstring or comment.
---

# Docstrings and comments

A docstring is the caller's contract: what the function does, takes, returns, and throws, and the preconditions and
invariants the caller must respect. A comment earns its place by a local "why" that the code does not show.

## Docstrings

- **The test.** A sentence that is still true after a full rewrite of the body may belong. A sentence about how the
  current body works describes the body, not the contract.
- **Implementation context in a docstring.** Don't necessarily delete it. If it is valuable enough, consider moving it
  to an inline comment where it applies. Delete blather: self-congratulation, the obvious.
- **Deviations, not conformance.** Document where the thing departs from what a reader expects. Do not document a
  property that is the expected default ("works on every supported database").
- **Document the thing itself.** No outward pointers: "see ns docstring", "the API layer maps these to HTTP",
  "consistent with X's taxonomy", caller name-drops ("e.g. used by the retry scheduler").
- **The right level.** A namespace docstring orients: purpose, public surface, the model that cuts across functions.
  It does not re-document one function or other namespaces; a namespace with one public function can need only a
  short pointer to that function. A function owns its contract: its return shape and options belong on the function,
  not in the namespace docstring.
- **Multi-paragraph docstrings** are allowed for a genuinely non-obvious constraint. Ask your superior before writing one.

## Comments

- **A local "why".** If the names carry it, delete the comment. Do not restate a callee's docstring at the call site.
- **Leave unrelated comments alone.** When you edit, a comment is in scope only if it belongs to the changed lines and
  is no longer accurate. A new comment is for a reader who meets the code cold in six months, not for the reviewer of
  this change: explain the code's why, not the change's.
- **Drift-bait and editorializing.** Cut "by design", "kept in one place", literal values the code already shows, and
  comparisons to other constants that go stale ("separately from the N-minute timeout"). If single-sourcing
  matters, a test enforces it, not a comment.
- **Monologue.** Cut thinking-aloud left in source (false starts labeled `Easiest:`, `Simpler:`, `Strategy:`). Keep
  the one real reason.

## Both

- **Emphasis by word choice, not capitals:** "does NOT throw" → "never throws".
- **A check over prose.** For a precondition or a deliberate choice, prefer a runtime assertion or a test: if a reader
  "fixes" the choice, the test fails and says why. A precondition that keeps breaking is the sign that a comment was
  needed too. Name a check honestly: `assert-*` only for a check that has `assert` semantics; an always-on throw is
  `check-*` or `ensure-*`.
- **Voice: terse and dense.** Keep shorthand (`iff`, set notation, ∩). An edit that adds words, or replaces a symbol
  with prose, went the wrong way.
