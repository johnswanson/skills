---
name: concise-prose
description: Write new, concise prose with no meta-commentary in every artifact that outlives the session, such as docs, READMEs, code comments, docstrings, PR descriptions, commit bodies, reports and UI copy. To condense or relay an existing text (a subagent's report, a document, another agent's findings), use precis instead. Use whenever writing or editing such text, even if your superior says nothing about style. Triggers on "write docs", "add a comment", "update the README", "describe this", or any task producing lasting prose.
---

# Concise prose

Write for a reader who never saw this session. That reader does not know the task, the instructions, or the previous
version. A sentence that makes sense only inside the session gives that reader nothing, and time can make it false:
"recently added" is false in a month, and "per the new guidelines" points at guidelines that the reader cannot see.

## The test

Ask of each sentence: is it about the subject, or about the writing of the text? If the sentence is about the
subject, keep it. If it is about the writing (what you did, why you did it, what was there before, which instruction
the text meets), delete it. Such content belongs in the conversation or the commit message. In a report on a piece
of work, the work is the subject: neither this test nor a banned move below removes what the reader needs in order
to judge the result, such as what you did and what you checked.

## Order: lead with the point at every level

Order the text so that the reader never has to ask "why?" before the answer comes, nor "why are we talking about
this?" after it.

An argument or an explanation is a tree of claims: each claim rests on the claims below it. The lede is the claim at
the top, the conclusion. Write the tree top-down:

1. **The lede.** State the lede in the first sentence. Give no context before it.
2. **Its terms.** Where the lede needs a term that the reader may not know, define the term inside that sentence, or
   use plain words in its place. Define later terms at first use.
3. **Its supports, breadth-first.** State every direct support of the lede before you expand any of them. Then
   expand each support in turn, and repeat at each level.
4. **Name the parent when you descend.** Open each expansion with one clause that says which claim the expansion
   supports ("The second reason, X, holds because…").

Order siblings by importance, or by dependency where one sibling needs another.

A mechanism is the exception. For "how does X work?", the lede is what X does and why it matters. After the lede,
give the steps in causal order, because the reader of a mechanism follows a process and not an argument.

A claim with no parent in the tree either belongs under some claim or does not belong in the text.

## Banned moves

| Move | Example | Fix |
|---|---|---|
| Narrating the work | "I've updated this function to handle nulls" | Describe the behavior: "Returns early on null input". Write nothing if the code shows the behavior. |
| History | "Previously this used polling; now it is event-driven" | State the present: "Event-driven". History lives in git. |
| Instruction echo | "As requested, no external deps" | Delete the clause; keep the content. |
| Task, PR or path references in a code comment or a docstring | "// see PR #42", "// added for the auth ticket" | Delete. If the reason is not obvious, state the constraint. A test may name the ticket that it was added for. |
| Self-justification | "This approach was chosen because it is simpler" | If the trade-off matters, state it as fact: "Polling avoids a websocket dependency". |
| Scaffolding | "This document describes…", "In this section we will…" | Start with the content. |
| Filler | "It's worth noting that", "essentially", "basically" | Delete the frame; keep the claim. |

## Rules

- Build each sentence by the `clear-communication` skill: two ideas that depend on each other may share a sentence, if that is clearer.
- In a statement about a particular thing, prefer the concrete to the abstract: name the value, the command, the
  field. Never generalize a measured value.
- Cut every word whose removal leaves the meaning unchanged and the sentence as clear as it was. Read once more and
  cut again.
- Length by kind: a comment is one line; a docstring states the contract, not the implementation (the `docstrings`
  skill has the rules for both); a README section says what and how, never the story of its writing.
- Say a thing once. Cut a closing summary that repeats the body.

## What stays at full precision

Keep:

- constraints that the artifact cannot show ("must run before migrations: the table does not exist yet");
- contracts: inputs, outputs, errors, units, invariants;
- sharp edges, written plainly: footguns, non-obvious failure modes, security notes;
- real uncertainty: what was not checked, what was not run, what holds only "normally";
- anything that your superior asked to include.

If cutting a sentence would make a reader do something wrong, the sentence was not filler. Keep it.

## Final check

- [ ] No sentence is about the writing, the task or the instructions.
- [ ] A term that the lede needs is defined inside it, or replaced by plain words; other terms at first use.
- [ ] The lede comes first; each level states all its supports before it expands any.
- [ ] Each expansion names the claim that it supports.
- [ ] A mechanism gives its outcome first, then its steps in causal order.
- [ ] Every claim has a parent, or is cut.
- [ ] Each point is stated once.
- [ ] Contracts, constraints, sharp edges and real uncertainty are kept.
- [ ] Length fits the kind of artifact.
- [ ] No sentence is in a slop class of `references/slop-classes.md`; for an edit of someone else's text, that file's
      two traps for the editor are checked.
