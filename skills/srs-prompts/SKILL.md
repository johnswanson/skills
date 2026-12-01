---
name: srs-prompts
description: Write spaced repetition prompts (Q/A flashcards for Anki, Orbit, Mochi and the like) from a passage, article, note or idea, following Andy Matuschak's "How to write good prompts". Use when the user asks for flashcards, Anki cards, or spaced repetition prompts.
---

# Spaced repetition prompts

A prompt is a **recurring task** you hand the reader's future self. Each review, they retrieve an answer from memory, and
the retrieval is what strengthens it. So write the task whose repeated performance lights the same bulbs as having the
idea fully loaded in mind. The method and standards here are Andy Matuschak's
([How to write good prompts](https://andymatuschak.org/prompts/)).

Write for a specific reader. Take their background and purpose from the conversation; when it is unstated, assume an
interested newcomer to the topic and say so in one line.

## Steps

### 1. Say what "knowing this" means

Before writing any prompt, list what someone who knows this material can do or say: three to six bullets. Then sort the
knowledge under each bullet by kind, because each kind has its own treatment below: **fact**, **closed list**,
**procedure**, **concept**, **open list**, **behaviour worth changing**.

Be **selective**: decide what to leave out. Leave out what this reader already knows, what follows by common sense
from the rest, and detail they have no reason to care about. A prompt is worth reviewing only if the reader cares about
the answer, and a set that dutifully covers everything gets abandoned. Selectivity means leaving an idea out; it never
means packing two ideas into one prompt to keep the count down.

This is half of the work -

Done when every sentence of the source is either mapped to a kind or deliberately left out.

### 2. Write the prompts

Work through the map with the treatments under [Kinds of knowledge](#kinds-of-knowledge). Break knowledge into its
smallest independently-learnable parts and write one prompt per part. For the knowledge you chose to keep, **write
finer prompts than feels natural**: coarser prompts only make the same amount harder to review, and an easy prompt costs
10 to 30 seconds across its whole first year. Finer means splitting what was bundled; each prompt still retrieves
something no other prompt in the set retrieves.

Done when each item on the map has its prompts, including at least one prompt that goes beyond the text (see
[Behaviour and salience](#behaviour-and-salience)) whenever the material has any bearing on what the reader does.

### 3. Get a review

Send the set to **one reviewer subagent running on Opus**. Give it [`review-axes.md`](review-axes.md), this skill, the
source with its reader, and your prompts in a file. It reports the prompts that fail and why, and proposes no repairs.
A reviewer on a different model from the writer catches what the writer's own model lets through.

Then decide, as the author. For each finding, accept or reject it on its merits. A finding can be right about a flaw
in a prompt that is still worth keeping: when you accept one, rewrite the prompt yourself (or split, merge or delete it)
so that what the prompt was for is still retrieved. Where a finding objects to the source's own wording, the repair is
to attribute it or accept synonyms in parentheses, and the idea stays in the set.

Done when every finding is accepted or rejected, and every idea the draft retrieved is still retrieved or is named
under Left out.

### 4. Present

Output the prompts as plain `Q.` / `A.` pairs, one blank line between pairs, grouped under the bullets from step 1.

## The five properties

Every retrieval prompt has all five. They pull against each other; the craft is satisfying them together, usually by
tightening the question's scope.

- **Focused**: one detail per prompt. A question or answer carrying several details gets partial retrievals, and the
  reader cannot tell whether they got it right. See [Short answers](#short-answers).
- **Precise**: the question says exactly what it wants. "What is notable about X?" earns a vague answer. Name the
  dimension being asked about: "How does kneading make bread chewy?" rather than "Why knead?".
- **Consistent**: the same answer comes out every time. A question with several good answers reinforces whichever came
  to mind and inhibits the rest.
- **Tractable**: the reader gets it right nearly every time (aim near 90%). Reach that by splitting the task or adding a
  cue, never by asking for less than the real knowledge.
- **Effortful**: the answer comes from memory, with nothing in the question to read it off or infer it from. An answer
  as vague as the question ("only a few", "it gets slower") retrieves nothing; ask for the reason or the mechanism.

## Short answers

The answer is **the retrieved detail and nothing else**: a word or a short phrase, rarely more than five words, hardly
ever a sentence. The reader must be able to hold the whole answer in mind and check it at a glance.

```
Q. How does kneading make bread chewy?
A. It develops gluten.
```

or alternatively:

```
Q. Kneading makes bread chewy by ???
A. developing gluten
```

A longer answer is a sign of one of these, each with its fix:

- **It restates the question.** "The dough becomes more X" for "How does the dough change?" Answer with X alone.
- **It adds an explanation or a second detail**, after a colon, "because", "and", "which" or "so". Cut it. If the
  addition is worth knowing, it becomes a prompt of its own.
- **It carries context the question should have set up.** Move the context into the question, so that the question
  does the framing and the answer is the one missing piece. A cloze does this well when the wording itself is what is
  remembered: `Bread flour differs from cake flour mainly in its higher ??? content` / `protein`.
- **The idea is genuinely a sentence long.** Usually it is two or three ideas; split it. Explanation prompts are the one
  place a clause is normal, and even there the answer is the reason alone ("It develops gluten"), never the reason
  plus a restatement of the fact.

Parenthetical extras in an answer (a mnemonic, accepted synonyms) are allowed because they are marked as outside the
retrieval; keep them rare.

## Kinds of knowledge

### Facts

Ask for the single fact, then consider its neighbour, the **explanation prompt**: "why?" or "how?". Explanations
reinforce the fact, make it meaningful, and give later knowledge something to attach to. Write one wherever the reason
is interesting or the fact seems arbitrary.

Ask at the level the reader will use. Convert particulars to the general form that transfers: the ratio rather than the
quantity for one batch, the rule rather than this instance.

### Closed lists

A fixed set of members is one complex fact and is intractable as a single prompt. Write one cloze prompt per member,
with the list in the same order every time so its shape becomes familiar:

```
Q. Primary colours of light:
- red
- ???
- blue

A. green
```

Where the members have reasons, an explanation prompt per member ("Why is X in the set?") often teaches the list better
than the clozes do.

### Cues and mnemonics

When a prompt will be hard, add a **cue** in parentheses that narrows the search and leaves the retrieval to do:
`??? (grain)`, `(construction metaphor)`, `(name two reasons)`. A cue that identifies the answer by itself ("rhymes
with parrots" for carrots) turns the prompt into a riddle about the cue.

For arbitrary or isolated answers, put a vivid association after the answer in parentheses. In the answer it helps
next time; in the question it would give the answer away.

### Procedures

Reduce the procedure to its **keywords**: the few verbs, conditions, quantities, adjectives and adverbs that carry it.
Then, as in Jeopardy, phrase a question for each. The transitions usually matter most: when to move from one step to the
next, and what triggers a branch. Steps that are obvious once the reader knows what the procedure is for get no prompt.

Add two kinds of prompt around the keywords:

- **Explanation**: why this step is done this way. These turn rote sequence into understanding.
- **Heads-up**: how long a step takes, what it looks like when it is going right, the sign that something is off.

### Concepts

A term and its definition, parroted both ways, is not knowledge of the concept. Write a set of prompts that together
trace its edges, choosing from these **lenses** the ones that matter here:

- **Attributes and tendencies**: what is always, sometimes, never true of it?
- **Similarities and differences**: how does it differ from the adjacent concepts this reader already knows? Asking
  why to choose this over a familiar neighbour ties the new idea to what they have.
- **Parts and wholes**: examples of it, its sub-kinds, the category it belongs to.
- **Causes and effects**: what does it do, what makes it do that, when is it used?
- **Significance and implications**: why does it matter, and what does it suggest the reader do?

Skip a lens that yields only a silly question ("What is the main ingredient of tomato sauce?").

### Open lists

A list the reader will keep adding to for life ("ways to use X", "examples of Y") is a **tag**, and a cloze over it
fails because anything could fill the blank. Use three kinds of prompt:

- **Instance to tag**, one per member worth keeping, asked from the situation where it applies: "When a
  sauce tastes flat even though it is salted, what should I add?" (acid)
- **The pattern** across members, when one appears.
- **Examples**: "Name two ways to use X", answered with "e.g. …" and the full list. This one works only alongside the
  instance prompts.

### Behaviour and salience

Being able to answer a factual question about an idea does not make the idea occur to the reader when it is useful. For
ideas meant to change what the reader does or notices, write prompts that keep the idea in view until it connects with
their life. Phrase them around the **situation in which the idea applies**, in the first person:

```
Q. What should I ask myself when I catch myself rereading a chapter to study it?
A. "Could I test myself on it instead?"
```

These are where the set goes beyond what the author wrote. Write at least one for any material with practical bearing.

For a newly learned, very open-ended idea, a **creative prompt** asks for a fresh answer each time: "Name a situation
this week where X would apply (give an answer you haven't given before)", with "e.g. …" as the answer. It deliberately
breaks consistency, so use it sparingly and only where the reader can generate many answers.

### Provisional and subjective claims

When the answer is one source's claim, taste or wording, say so in the question: "(according to Kenji's recipe)", "Why
does the author claim…". Quote the source's own words in the answer when the wording is the thing remembered. Otherwise
state general knowledge generally, free of the source's name.
