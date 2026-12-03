# More worked examples

Each example is based on a real example: one sentence, or a short passage. Each gives the context and who found the fault, an analysis that names the faults, the effect on the reader, the repair, and the principles applied. The principles and the kinds of fault are in SKILL.md. "The owner" is the person for whom the text was written.

## A label that the reader had never seen

Context: a note from an agent to the owner of a skill, `writing-old-english-poetry`. The note had not used the skill's name. It was about a second skill, which the agent proposed. The owner found the faults.

> The controlled-language skill bans the passive voice. This skill says that the passive is right when the reader does not need the actor. Your note on the decision page supports this skill. Shall I change the controlled-language skill?

Analysis:
- "The controlled-language skill" is a signifier with nothing signified: the writer coined the label, and no skill has that name.
- Ambiguous reference: "this skill" appears twice, beside another skill that has only a coined label, and the reader must work out each time which skill is meant.

The effect: the owner spent four minutes finding out which of the owner's own skills the first sentence was about, and had to reread the sentence.

Repair, in the owner's words: "The writing-old-english-poetry skill bans the passive voice. This grammar skill says that the passive is right when the reader does not need the actor. That is on purpose, because of your note on the decision page. Shall I change the old-english skill?"

Principles applied: 2 (the skill has its own name at its first mention, and the short form follows in the same paragraph); 3 ("this grammar skill" has one candidate).

## A term that the text had not introduced

Context: a skill about how an agent reads instructions. The text had not said which tradition it meant. The owner found the fault.

> The tradition has a matching rule.

Analysis:
- "The tradition" is a signifier with nothing signified. The definite article tells the reader that the tradition is already known, and it is not.

The effect, in the owner's words: ""The tradition" is a bit ambiguous and vague and abstract here. Has it been introduced in the skill so far?"

Repair: say the thing itself: "Moral reasoning separates two doubts."

Principle applied: 2.

## A pronoun in a heading

Context: a section heading in the same skill. The owner's whole comment was: "It?"

> How is it met, here and now?

Analysis:
- Ambiguous reference: a heading has nothing before it, so "it" has no referent.

The effect: the reader must read the section to learn what the heading asks.

Repair: "How is the obligation met, here and now?"

Principle applied: 3.

## A relative clause with two places to attach

Context: a skill, on what happens when a record holds a sentence that its supposed speaker never said. An agent found the fault in a check of its own text.

> an owner who finds one sentence in a record that the owner never said

Analysis:
- Attachment: "that the owner never said" follows two nouns, "sentence" and "record", and can modify either. Its position favors "record", which the writer did not mean.

The effect: the reader takes the wrong meaning first, finds it absurd, and reads again.

Repair: "an owner who finds, in a record, one sentence that the owner never said"

Principle applied: 4 (the clause stands beside the noun that it modifies).

## A "which" with two places to attach

Context: the description of a test. An agent found the fault in a review.

> The usage report as the root user, which flushes the pending writes first.

Analysis:
- Attachment: "which" follows "the root user" and attaches to it. The writer meant the report.

The effect: the reader learns that the root user flushes the writes, which is false.

Repair: "The usage report, run as the root user. The report flushes the pending writes first."

Principle applied: 4.

## An added item with two places to belong

Context: the docstring of a function that returns items. An agent found the fault in a review.

> Returns the items with their errors, leaving out archived ones, and content the system manages itself.

Analysis:
- Coordination: "and content the system manages itself" can be joined to "the items" (the function also returns that content) or to "archived ones" (the function also leaves that content out). The comma before "and" favors the first reading, and the writer meant the second.

The effect: the reader of the docstring expects the function to return content that the function in fact leaves out.

Repair: "Returns the items with their errors. Leaves out archived items, and leaves out content that the system manages itself."

Principles applied: 4 (the verb is repeated, so that the added item can join only one thing); 10 (the repair uses no pronoun, because the only referent for "it" would be the function, which the docstring does not name).

## A vague qualifier and a figure of speech

Context: the docstring of a function that runs a job under a lock. The owner had written "or `busy` when another runner holds that lock". An agent rewrote that clause to cover a second cause of `busy`. The owner found the faults.

> or `busy` when one attempt cannot take that lock, usually because another runner holds it

Analysis:
- Figurative language: an attempt does not take a lock. A runner does. The wording moves the real cause into a trailing clause.
- Vagueness: "usually" tells the reader that `busy` has another cause, and does not say what the other cause is.

The effect: the caller of the function cannot tell what else produces `busy`, and so cannot decide how to handle it.

Repair: the owner's clause was restored: "or `busy` when another runner holds that lock". The other cause was real, and the agent stated it in a note beside the docstring.

Principle applied: 6 (the literal statement; a qualifier that is spelled out or removed).

## A figurative verb

Context: a docstring. An agent found the fault in a review.

> the analysis the background jobs owe

Analysis:
- Figurative language: jobs do not owe. The phrase could mean that the jobs must produce the analysis, that the jobs have not yet run, or that another process waits for them.

The effect: two readers translate the figure in two ways.

Repair: say which is meant. If the jobs have not yet produced the analysis: "the analysis that the background jobs have not finished".

Principles applied: 6; 4 ("that" marks the relative clause).

## Attention drawn to a point that was not the point

Context: a skill that gives an agent a set of questions to reason with. The owner found the fault.

> They are not a checklist. An agent that runs them by the letter has made the mistake that this skill is written against.

Analysis:
- The first sentence defines by negation. The second holds two relative clauses ("that runs them by the letter", "that this skill is written against") and describes the skill by the mistake that it opposes.
- This is a rhetorical structure. In the owner's words: "This is how you write if you want to make a strong rhetorical point and the complications draw your attention to what you want attention drawn to."

The effect: the reader's attention goes to a remark about a possible mistake, and away from what the questions are for.

Repair: "They are not a governing checklist. They guide a prudential judgment, and that judgment is the point of this skill."

Principle applied: 8.

## A roundabout phrase

Context: a line that an agent proposed for a skill, about participles. The owner found the fault.

> The participle must keep a subject that the reader can name.

Analysis:
- Roundabout wording: "a subject that the reader can name" stands for "a clear subject". The reader has to work out what it means for a reader to be able to name a subject, and what the alternative would be.
- The wording also invites a wrong inference: that a participle is not allowed when its subject is clear but implicit.

The effect: more effort for the reader, and a line that is stricter than its writer intended.

Repair, in the owner's words: "The participle must have a clear referent or subject."

Principle applied: 6.

## A pointer by number

Context: a skill whose sections were numbered questions. The owner found the fault.

> you have a doubt that an existing obligation has ended (question 3)

Analysis:
- "(question 3)" is a signifier that the reader must look up. A number says nothing of what the reader will find.

The effect: the reader either goes to find question 3, or carries on without knowing what the pointer adds.

Repair: the pointer was removed. A later sentence, which the owner preferred, did the pointer's work by naming the section and saying what it holds.

Principle applied: 2.
