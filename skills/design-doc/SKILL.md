---
name: design-doc
description: 'How to write a design, a review or a report file that another person or agent reads and acts on: the design first, then the choices with one recommendation each, then the reasons and the evidence. Use it whenever an agent writes a design document, a plan, a review, an audit, an investigation result or a hand-off report. Also use it to review such a document that someone else wrote.'
---

# Write a design, review, or report

## Order

Write three parts, in this order. Never write the text in the order in which you found things.

1. **The design: what it is.** The states, the verbs or commands, the files and folders, and the rules. For a review or a report: what is true now, and what changed. A reader who stops here knows the result.
2. **The choices.** Keep the three kinds of choice apart; "Decisions, proposals and open questions" below defines them. For each proposal or open question: the options, one recommendation, and the pros and cons of each option. Write the pros and cons so that a reader can judge them without a study of the mechanism: give the effect (what breaks, what it costs, who must act), not the internals.
3. **The reasons and the evidence.** What you ran, what you read (file and line), what you inferred, and what you did not check. Keep "we looked and found nothing" apart from "we did not look".

## Decisions, proposals and open questions

Label every choice as one of three kinds:

- **Decision.** Someone with the authority to make it made it, and it constrains the work: a team's ruling in a thread, an agreed specification, a product requirement, an owner's answer. The reader cannot change it alone. Give who decided, where, when, and a link; quote the ruling, and do not widen it. List decisions in their own section, apart from the proposals.
- **Proposal.** A choice made while scoping the work, which the reader may change: your superior's answers to your questions (in chat or on a decision page), and choices your superior told you to make. Give the proposal, the alternatives considered, the reasons, and what it shapes. Say that changing it changes what it shapes.
- **Open question.** A choice nobody has made. Name who must answer it: an owner (it blocks the work or carries a risk), or whoever builds the work (it can be settled while building).

A proposal written as a decision takes a choice away from the reader; a decision written as a proposal invites the reader to undo it.

Rules:

- **Your superior's answers are proposals, not decisions,** unless your superior says that someone with the authority settled them.
- **Your own unconfirmed framing is neither a decision nor a proposal.** A choice that you suggested and your superior did not confirm is a draft: ask your superior, or mark it as your suggestion.
- **Words.** Never write "decided", "settled", "agreed", "final", or "all decisions are made" about a proposal. Title the section that holds the proposals "Proposed choices" or similar. Before you hand the document over, search it for those words and check each use.

## Evidence labels

When a document mixes evidence of different strength, mark each statement inline: **[measured]** (observed in a run: say when, and on which build), **[read]** (read in the code: say at which commit), **[inferred]** (follows from the code; nothing ran it). Define the labels once near the top. Pin one commit, and cite every `file:line` at that commit. Where something was not checked, say so in that place.

## Language

- Write by the `clear-communication` skill.
- No metaphors. Name the literal thing: a "problem", not a "limb"; a "path", not a "leg".
- Define each term the first time you use it, or do not use it. Never use a private label (a code that you made up) as the name of a thing.
- Never name the user. Write "the user".
- Write no number by hand that a program can compute (counts go stale).

## File names

- Never start a file name with `report`, `summary`, `analysis`, or `findings`, in any letter case. Claude Code refuses to let a subagent write such a Markdown file.
- Use names such as `DESIGN.md`, `REVIEW-<topic>.md`, `RESULT-<topic>.md`, or `<subject>-<what>.md`.
- Write the file where the task says.

## Review someone else's report

To review a design, report, ticket, or handoff that another person or agent wrote:

- **Output.** Numbered comments, each with the line it is about, grouped: substance, precision, structure, prose.
  Do not rewrite the draft. Save the comments in a file beside the draft. On a later pass, keep the earlier comments
  file, mark it superseded, and begin the new comments with what the author fixed.
- **The reader first.** Write down who reads the document, what they already know, what they do not, and the few
  questions each sentence must serve. Judge every comment against that reader.
- **Substance before prose.** Check that each section does what its heading says, that no two parts contradict each
  other, that the title claims no more than the stated bounds, that the conclusion matches the evidence, and that no
  unconditional sentence describes conditional code.
- **Check claims at the source.** Check each citation in the code or the cited file, including the callers of a
  cited function. Check against the source, not against the reports the draft relays. Label what you checked and
  what you only relay.
- **Before flagging a gap,** search the document for the justification. When the draft is right, say so.
- **Close with two lists:** what to keep and why, so that a later edit does not cut it (bounds, negative results,
  citations, evidence labels); and what you checked and chose not to flag.
