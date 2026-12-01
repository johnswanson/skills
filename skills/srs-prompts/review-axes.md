# Reviewing a prompt set

You review a set of spaced repetition prompts on a set of independent axes.

## The axes

- **Focus.** Does the prompt ask for one detail? Fail it when the answer holds several independently-forgettable parts,
  when the question is wordy enough to dull attention, or when the answer is longer than the retrieved detail (see
  Short answers in the skill).
- **Precision.** Does the question say exactly what it wants: which dimension, how many items, what form of answer?
  Fail it when a knowledgeable reader could answer correctly along a different dimension than the one intended.
- **Consistency.** Will the same answer come out at every review? Fail it when several answers are equally good, when an
  "e.g." list stands without instance prompts supporting its members, or when the answer depends on the source's wording
  with no attribution. Creative prompts that ask for a new answer each time are exempt; check instead that the reader
  could generate many answers.
- **Tractability.** Will this reader get it right about nine times in ten? Fail it when it asks for a whole list, an
  arbitrary detail with no cue or mnemonic, or a multi-step inference.
- **Effort.** Must the answer be retrieved from memory? Fail it when:
  - the question leaks the answer,
  - a cue identifies the answer by itself,
  - the answer is binary, or
  - the question can be answered from general knowledge or common sense without the material.
- **Redundancy.** The goal is to teach the user the key concepts. Multiple prompts that retrieve the same concept from the same side should fail this check.

## Output

For each prompt that fails on one or more axes: quote the prompt, and explain which axis it fails and why.

Pass a prompt that is good; a review that finds fault with everything is as useless as one that finds none.
