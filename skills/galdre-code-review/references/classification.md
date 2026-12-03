# Rating findings

A finding carries no verdict from the reviewer. It carries five facts, called axes, and the page build computes a
suggested priority from three of them.

## Settle the context first

Gather these facts before the reviewers start (`SKILL.md` step 1), and give them to every reviewer in
`reviews/COMMON-CONTEXT.md`:

- **What the change is for:** a new feature, a fix of a known problem, a refactor or a move. A change that ships a new
  feature is expected to ship it without defects; one that narrows an old problem is not expected to remove the whole
  problem. Record it as `purpose` in `review.json` (`feature`, `fix` or `refactor`), and state it in Section 1.3 of
  the report.
- **How the product is deployed:** one process or several nodes, whether an instance is upgraded in place or replaced,
  the supported versions and engines, who the users are.
- **For code about isolation, permissions or data safety, the threat model:** who the adversary is (a careless caller
  or agent, or one that someone steers on purpose), and whether reads count as well as writes and deletes.

Look for each fact first in the repository and in the change's description. Ask your superior for what you cannot
find. Record a fact that nobody can give yet as an Open Question in its own finding (below). A finding whose Reached
turns on that fact has Reached Unknown, and so is an Open Question about that finding (the build refuses Reached
Unknown on a finding that is not an Open Question), until the answer arrives; then re-rate it. A finding gets Reached
Unknown on this ground only when its Reached sentence names the Open Question of that fact by its section number.
Write the context into Section 1.3 of the report and into the Methodology document.

## The five axes

`references/axes.md` defines the five axes and the levels of each.

### Evidence and Change

Evidence is how the review knows: one of the evidence values of `references/page-format.md`.

Every ordinary finding (one that is not Settled, Disproven, an Open Question or a Merge Order finding) gets a Change,
except one that the base-commit check could not class (UNDETERMINED): that finding carries no `**Change:**` bullet,
and says in a `**Note:**` why the check could not decide. Where the check ran (`references/baseline-brief.md`), it
gives the class. Where it did not, set NEW from the diff when the thing at fault is plainly the change's own. A
finding whose Change the diff does not plainly give needs the check before it gets a class. So does every finding
whose fault lies in code that the change did not add.

First ask of the thing at fault (the code, the guard, the guarantee, the text): did it exist at the base commit?

- **NEW**: the thing at fault did not exist at the base commit, or it existed and the problem does not occur there. A
  flaw in something that the change adds is NEW: a feature that does not do what it is meant to do, a guard with a
  hole, a guarantee that the change states and does not keep. This holds even when the product was worse off without
  the thing: compare the problem at the two commits, never the product with and without the feature.
- **WORSE**: the thing at fault existed at the base commit with the same problem, and the change makes the problem
  more frequent, more severe, or reachable by more routes.
- **SAME**: the thing at fault existed at the base commit, and the problem occurs there in the same way.
- **BETTER**: the thing at fault existed at the base commit with the problem in a wider form, and the change narrows
  the problem without removing it. BETTER is never the class of a flaw in what the change adds.

Where the checks give a class for the whole finding and for a part, use the class of the part that the finding is
about. Name this PR's specific comparison when you brief the check. For example, a PR that added a new type of record
to an existing export asked: "does the problem occur only for the new type, or is it worse for the new type than for
the types that already existed?"

For a finding about a text, Change comes from the diff:

- NEW when the change wrote the text, or made a true text false;
- NEW also when the text was already false and the change rewrote it and left it false, or changed the code that the
  text describes and did not correct the text: the change had the text in its hands;
- SAME only when the text was already false and the change touched neither the text nor the code that it describes.

A problem that existed before the change is reported like any other, and a Severe one stays Severe.

## The suggested priority

`assets/build.py` computes each finding's suggested priority from its Consequence, Reached and Change, by the rules in
`assets/priority.json`. Fix says how large the correction is, and Evidence says whether the claim is proven: the
finding shows both, and neither changes the priority. The levels are High, Medium, Low and Minimal, in that order. A
level is a rank: it says which findings to look at first, and it gives no verdict on the change.

- No agent sets a priority: the build computes it. An agent may report the priorities that the build computed. To
  change a priority, correct the axis that is wrong.
- Your superior may set a priority against the rules. Record it in the finding as
  `**Priority:** <level>. <who set it, and the reason>.`, and never write that bullet on your own judgment.
- Your superior may change the rules for one review (for example, "a problem that this change did not introduce ranks
  no higher than Low"). Put the changed rules in the workspace, name them in `review.json`, and state the change in
  Section 1.3.

## Findings without a priority

**Open Question.** Nobody yet knows whether the current behavior is acceptable: whether it is a defect or intended,
whether a risk can be accepted, or (Reached: Unknown) whether the state occurs at all. The review cannot answer the
question, and a person must. Use it both for "what should the behavior be?" and for "is this risk acceptable?". The
finding names who answers (the author, the product owner, a security reviewer), states the question, and gives each
answer with its cost and any specification rule that bears on it. An Open Question about one finding carries its other
axes, rated as if the answer were the worse one, except that its Reached is Unknown when the answer decides whether
the state occurs. An Open Question about a fact of the context (the threat model, for example) carries no Consequence,
Reached or Fix. The build requires only `**Evidence:**` of an Open Question, and validates Consequence, Reached and
Fix when they are given. Put Open Questions in one section.

Do not use Open Question for a choice already made. When the change does a thing on purpose (a docstring states it, a
test pins it), or the owner has answered, the behavior is **Settled**:

- if the review agrees, it is not a finding; where a reader would otherwise ask, record it as "Settled: <who> chose
  <what>";
- if the review argues that the choice is wrong, it is a finding like any other, with the owner's reasons quoted.

When an Open Question is answered, the finding becomes FIXED (the code changed to the chosen behavior), Settled (the
current behavior was the choice), or an ordinary finding with all five axes.

**Merge Order** findings exist only in a review of several PRs: `references/several-prs.md` defines them.

**Disproven** findings have no axes. They go in the report's "Disproven findings" section.

## Prose findings

Before you rate a prose finding, read the cited text and the code that it describes, and decide whether you agree. A
prose finding that you do not agree with stays in the report, rated Untidy: state that a reviewer raised it and why
you disagree.

## Showing the ratings to your superior

Do not ask your superior about ratings before the page exists. Build and publish the page, and then ask, in one
message:

1. the context that the review assumed, in two or three sentences;
2. the ratings that you doubt, each with the full context needed to decide and the fact that would settle it. When a
   case turns on a standard or on client behavior that your superior may not know, give the rule, its link, and what
   each kind of client does;
3. the Open Questions, each with who can answer.

Never ask finding by finding. Your superior's ratings and priorities are final: record them in the report, and do not
change them without asking. An Open Question that your superior cannot answer stays an Open Question, for the person
whom the finding names. A doubted rating that your superior cannot settle makes its finding an Open Question for the
PR's author, with the doubt as the question.
