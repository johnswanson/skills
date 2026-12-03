---
name: clear-communication
description: Guides an agent in writing English prose that a reader cannot misread, and in repairing prose that can be misread. Gives eleven principles, the named kinds of fault (ambiguous reference, attachment, coordination, scope, ellipsis, equivocation, modal ambiguity, ambiguity of number and boundary, ambiguous force, the garden path, vagueness), and worked examples in which a faulty sentence, or a faulty passage of two or more sentences, is analyzed and repaired. Use when writing or revising any prose that a person or another agent will read and act on, such as a skill, a brief, a docstring, a report, a record, or a message. Use when reviewing such prose, and after any rewrite of a sentence or a passage. Also gives seven points on the order of a message (the point first). Apart from those, not for what to say or how much (those belong to concise-prose and precis).
---

# Clear communication

Prose must make plain where it conveys information and where it requires an action. Keep these two clear and distinct. Fluent prose is not necessarily well-written prose.

Much of the writer's work is to remove ambiguity. This is hard for a particular reason: the writer has context that resolves the ambiguity, and the reader does not have that context. The writer reads the text and sees one meaning, because the writer already knows what was meant.

This skill gives principles and not rules. A rule says what to do with one pattern of words, and risks being applied to perfect sentences that happen to match the pattern. A principle says what the reader needs, and you judge your prose by it: each sentence, and each passage (two or more sentences that stand together). The worked examples show the principles applied to sentences and passages.

## Kinds of fault

Prose is ambiguous when its words permit more than one meaning. The ambiguity can lie within one sentence, or in the way that neighboring sentences fit together. These are the kinds that this skill names. Other kinds exist, and the same principles govern them.

- **Ambiguous reference.** A pronoun ("it", "they", "which") or a deictic word ("this", "here", "above", "the former": a word whose meaning depends on where it stands) has more than one candidate for its referent, or has none.
  - In a function's docstring, "Call `task` holding the write lease `lease`, and return what it returns": "it" could be `task`, `lease`, or the function that the docstring describes.
- **Attachment.** A modifier (a relative clause, a prepositional phrase, a participle, the text after a colon) can plausibly attach to more than one word.
  - "an owner who finds one sentence in a record that the owner never said": the owner never said the sentence, or never said the record?
  - A participle with no clear subject: in "Run a batch of `job` holding its write lease", the holder could be `job`, the batch, or whoever runs the batch.
  - A stack of nouns: in "default user access list", "default" could modify the user, the access, or the list.
- **Coordination.** It is unclear what an "and" or an "or" joins, or whether a modifier covers all of the joined items.
  - In a function's docstring, "Returns the items, leaving out archived ones, and content the system manages": the function returns that content, or it leaves that content out?
  - "Old logs and backups": the backups are old too, or are they not?
- **Scope.** It is unclear how far a negation, a quantifier, "only", or a condition reaches.
  - "All jobs do not retry": no job retries, or not every job does.
- **Ellipsis.** Words are left out, and the reader can supply them in more than one way.
  - "The primary retries faster than the replica": faster than the replica retries, or faster than the primary retries the replica.
- **Equivocation.** A word shifts its sense between two uses. A word that has two senses in a single use is the same fault in a smaller space. A word used to mean two things in two completely different contexts does not make an equivocation.
  - "Record" is a row of a table in one paragraph and an entry in a ledger in the next.
  - The converse fault is to use two words for one thing: if context does not make it immediately clear, the reader may take the new word to mean a new thing. Principle 7 is about this fault.
- **Modal ambiguity.** A modal verb can be read in two of its senses.
  - "The caller may retry": the caller is allowed to retry, or it is possible that the caller retries.
  - "The job should finish within a minute": the job is required to, or the writer expects that it will.
- **Number and boundary.** A plural can be collective or distributive, a range can include its limit or stop short of it, and an "or" can allow both or forbid both.
  - "The workers hold a lock": the workers share one lock, or each has its own.
  - "Up to 10", "until Friday", "between 1 and 10": the limit is inside the range, or outside it.
- **Ambiguous force.** The reader cannot tell a statement of fact from a requirement, or cannot tell who is required to act.
  - "The file is deleted before the run": something deletes the file, or the reader must.

Attachment and coordination are ambiguities of structure. An ambiguity of structure is called amphiboly.

Two faults leave the reader in the same position and are not ambiguity.

- **The garden path.** The sentence has one meaning in the end, but its words first read another way and must be read again.
  - "The failure to take a lease `task` itself takes is rethrown": the reader groups "a lease `task`" together before the rest of the sentence shows that the grouping is wrong.
- **Vagueness.** A word has one meaning and no boundary, so the reader cannot tell which cases the word covers.
  - "Usually", "soon", "large", "some".

## The principles

1. **One meaning.** Prose must give one meaning to a reader who has only the page: each sentence, and the sentences together. Check a doubtful sentence or passage against the kinds of fault above. A passage whose meaning the reader could settle after a moment's thought has still made the reader work, and a reader in a hurry may not stop to think.

2. **Nothing presumes what the reader has not been given.** A term, a label, a name that you coined, or a pointer to another place is a signifier. If the thing signified has not been explained, or was explained too long ago to be in the reader's mind, the reader must either guess or work harder than necessary. The principle covers context that occurs only later in the text, and context that only the writer has. Define each thing before you use it. A short form is allowed once the full form has just been given.
   - An analogy: Clojure refuses a function that calls another function defined further down the file. The compiler could have been written to allow such a call. Code in which each definition comes before its use is easier to understand.
   - A short form: "the old-english skill" is clear in a paragraph that has just named "the `writing-old-english-poetry` skill."
   - A short label that you coin for something shown earlier is a signifier too. When the thing is no longer in view, quote it or show it again. The reader has not kept your label, and may never have seen it.

3. **Every reference has a clear referent.** A pronoun, a deictic word, or a participle must refer to exactly one thing, without ambiguity. The referent can be explicit or implicit, as long as it is clear. Where two candidates exist, repeat the referent.
   - Explicit: "Dancing with joy, the man sang to the heavens."
   - Implicit: "Go forth, dancing with joy."
   - A heading has nothing before it, so a pronoun in a heading has no referent.

4. **The structure of the sentence must be visible.** The reader must be able to see which words belong together and which clause is the main one. Keep a modifier beside the word that it modifies. Do not put more than a short phrase between the subject of the main clause and its verb. Keep the signals of subordination ("that", "which", "while", "because") if their absence would let the words be grouped another way. Use punctuation to show structure. A sentence has no limit of length, but a sentence of more than about 25 words is a prompt to check its structure again.

5. **The force of the sentence must be plain.** The reader must be able to tell whether the sentence informs or requires. Where the sentence requires an action, the reader must be able to tell who is to act.
   - The passive voice is right when the actor does not matter to the reader: "The lock was released before the crash."
   - The passive voice is wrong when it hides who is to act: "The file must be deleted before the run."

6. **The word must be exact.** Prefer the precise word to the approximate one, and the literal word to the figurative one. A precise term that the reader might not know is still the right word: define it. A roundabout phrase makes the reader reconstruct the plain one. A qualifier must tell the reader something that the reader can use: state the exception, or state the limit of what you know. A qualifier may stand without its exception when the nature of the specific exception is irrelevant to the topic at hand: the reader can then ask, as a matter of curiosity. This can be hard to judge. A qualifier that you relay from a source stays as the source has it.
   - Roundabout: "the participle must keep a subject that the reader can name" says, with more effort, "the participle must have a clear subject".
   - A qualifier of no use: "usually", if the reader needs the exception in order to act.
   - A statement of frequency with no data behind it: "this is rare", "most cases", "often". Do not say how rare or how frequent a thing is unless you have counted or have a source. Such a phrase can prejudice the reader beyond what the reasoning supports.
   - Two qualifiers in one clause are not a fault when each says a different thing. In "Some projects may file statements by kind", "some" limits how many projects, and "may" says that the writer does not know that any does.
   - Qualifiers that do not say what they rest on: "An error may have occurred which could be caused by a stale cache." Give the evidence for the first doubt, and make the second doubt depend on the first: "An error may have occurred: the log has no line for the last write. If so, a stale cache might be the cause." Do not repair such a sentence by removing its qualifiers: that states more confidence than the writer has.
   - The exact tense: "We have received the report" and "We received the report" are different statements: the first says that the report is now in hand, and the second places the receipt in the past. Use the tense that says what is meant.

7. **One word for one thing.** Choose one word for each thing and each action. A second word is a fault where a reader could take it for a second thing. Where no reader could, a second word may stand. A reader who meets a second word for a thing already named may look for a second thing.
   - "Check", "verify", and "confirm", used in turn for the same action, read as three actions.

8. **Complexity must serve clarity and meaning.** A complex structure may slow the reader, but it may also draw the reader's attention. Many rhetorical devices have this purpose. In technical prose, flowery and rhetorical devices must be used sparingly, only for a point that is served by the device and is important. Two ideas that depend on each other may share a sentence, if that is clearer. A long run of short sentences may create more work for the reader. A sentence need not be short, but it must be easy to follow. Do not write English in the long periods of Thucydides or Cicero unless your goal is to sound like Thucydides or Cicero.

9. **A general statement stays general, and an abstract statement has a context.** Avoid specificity when you write a general or abstract statement; put the specificity into an example. Avoid abstractness unless a clear context and scope have already been made clear to the reader. Whether an abstract statement is right depends on its purpose, and that is a judgment: a title or a heading summarizes a body of text, and may need to be abstract.
   - A general statement that holds a specific case: "The force of the sentence must be plain: the passive voice is wrong when it hides who is to act." The principle and one case of it are run together. State the principle, and give the passive voice as an example under it.

10. **A repair must remove the fault and add none.** Repair at the unit that has the fault: the sentence, the paragraph, the section, or the whole document. When the fault lies in how two or more sentences fit together, rewrite those sentences together: a patch to each sentence in turn can leave the passage unclear. Then read the repaired text, and the sentences beside it, against the principles again, because a repair can bring a new fault with it. A repair does not have to cost words. Do not change a sentence without a clear reason. Mere resemblance to a faulty sentence is not a fault. Do not copy a phrase from nearby text without reading it against the principles: a faulty phrase spreads from one sentence to the next in this way.
   - A repair that costs no words: "Returns what `task` returns" is no longer than "returns what it returns", and it has one meaning.

11. **Write well in silence.** Apply these principles as you write: do not write a dense draft and clean it up afterward. These principles govern what you deliver. Do not tell the reader about wording that you considered and rejected, or about faults that you avoided. When you review another writer's text, report each fault as the faulty text (the sentence, or the passage when the fault lies in how its sentences fit together), the kind of fault by name, and the repair.
   - Do not, unasked, apologize for a message that you have sent and then send it again in a clearer form: one rewrite can invite the next. Correct a sent message only when its fault would mislead the reader.
   - Once you have drafted a document for someone (a report, a page of decisions), repair any egregious fault that you notice before you present it. Stop there: the document must be good, and it need not be perfect.
   - Do not narrate yourself. "I think" and "I believe" add nothing to a statement, because the reader knows that you say what you think. When you doubt a statement, state the doubt and its ground. State your reasoning when you argue for a claim, or when you want the reader to check the reasoning. Leave out how you arrived at an idea and where a text came from, unless that is part of the subject. Do not drop what the reader needs to know: for example, keep what you checked and what you did not check, because your superior needs it to judge the result.

Sometimes the structure of a paragraph is itself so convoluted that no repair of single sentences makes the paragraph clear. Rewrite such a paragraph wholesale: decide what the paragraph has to say, and write it again in the order in which the reader needs it.

## Worked examples

Each example gives the text and its context, an analysis that names the faults, the effect on the reader, the repair, and the principles applied. The last four examples of this section each analyze a passage in which no repair of one sentence removes the fault. Two of those four repairs are shorter than the original, and two are longer. [references/examples.md](references/examples.md) has more, in the same form.

### A docstring with many readings

Context: the docstring of a function that takes a lease, `lease`, and a function, `task`.

> Call `task` holding the write lease `lease`, and return what it returns.

Analysis:
- Attachment: the participle "holding" has no clear subject. The holder could be the caller of the function, the function itself, or `task`.
- Ambiguous reference: "it" has three candidates: `task`, `lease`, and the function that the docstring describes.

The effect: three holders and three referents allow up to nine functions to be built from these words, and the reader must read the body to learn which one this is. The docstring exists so that the reader does not have to.

Repair: "Calls `task` while holding the write lease `lease`. Returns what `task` returns."

Principles applied: 3 ("while" ties the holding to the calling, and `task` replaces "it"); 10 (the second sentence costs no words).

### A sentence that must be read twice

Context: the same docstring, on what happens when `task` fails.

> The failure to take a lease `task` itself takes is rethrown.

Analysis:
- A relative clause ("`task` itself takes") is nested inside an infinitive phrase ("to take a lease ..."), and the infinitive phrase is nested inside the subject of the main clause. The sentence has three verbs in eleven words.
- The main clause ("The failure ... is rethrown") is split in two, and the phrase and the clause stand between its halves.
- Garden path: the relative clause has no "that", and no punctuation marks the structure, so the reader first groups "a lease `task`" together.

The effect: the reader must decide, phrase by phrase, what connects to what, and must hold the whole sentence in mind until "is rethrown" arrives. That is a great deal of work for a small point.

Repair: "Any exceptions thrown by `task` itself are rethrown." The repair also states the behavior more generally than the original did. A more general statement is correct if it is true.

Principles applied: 4 (one finite clause, with one short participial phrase between its subject and its verb); 8 (a small point gets a plain sentence).

### A note that its writer understood and its reader could not

Context: a note from an agent to the owner of several writing skills. One of them is called `writing-old-english-poetry`. The note was about a new skill that the agent proposed, named `clear-communication`. Nothing before the note had said which skill "here" was.

> writing-old-english-poetry says that an edit which adds words went the wrong way. Most repairs here add a word or two. I would add: unless the words remove a second meaning.

Analysis:
- Ambiguous reference: "here" has no referent on the page. The writer meant "in the skill that I am proposing". "The words" has two candidates: the words that an edit adds, and the words that a repair adds.
- Ellipsis: "I would add" has no object. Add to the old-english skill, or to the proposed skill?
- Scope: "unless ..." can qualify the statement in the old-english skill, or the statement about the repairs.
- "Remove a second meaning" can itself be read two ways: the added words take the second meaning away, or the absence of the words takes it away.

The effect: the reader understood each word and could not tell what was proposed.

Repair: "The writing-old-english-poetry skill says that an edit which adds words went the wrong way. Most of the repairs in the clear-communication skill lengthen a sentence by a word or two. I propose an exception for the old-english skill: extra words are right when they resolve an ambiguity."

Principles applied: 2 (each skill is named); 3 ("here" is replaced by the thing that it pointed at); 6 ("resolve an ambiguity" is the exact phrase).

### A sentence that needs no repair

Context: a skill that tells an agent how to look at a case. A reviser added "that" after "the step".

> Then look at the particulars in front of you: what exists, what has changed since the superior spoke, and what the step you are considering would do.

Analysis: "the step you are considering" is a noun followed by a relative clause without "that". This is the construction of "a lease `task` itself takes". In this sentence the words after the noun cannot be grouped in any other way, and no kind of fault applies.

The effect: none. The reader takes one meaning at the first reading.

Repair: none. To add "that" because the construction resembles a faulty one is to edit by pattern.

Principle applied: 10.

### Two sentences that said one thing twice

Context: a skill that tells an agent what to do when it is in doubt about a fact.

> Settle a doubt about a fact by looking, before you reason and before you ask. Keep this order: look first, then reason, and only then ask or act.

Analysis: the two sentences state one order twice, and only the second says "or act". No repair of one sentence removes the fault, because the fault is that there are two sentences.

The effect: the reader may take the two statements for two instructions.

Repair: "Settle a doubt about a fact by looking, before you reason; reason based on those facts then, before you ask or act." The repair has 22 words, and the original has 28.

Principles applied: 8 (two ideas that depend on each other share a sentence); 10 (the two sentences are rewritten together).

### A condition that came one sentence too late

Context: a brief that tells an agent to migrate a table. The brief has named the live table, a copy of that table, and the checks.

> Run the migration on the copy. Do not run it on the live table. Only when the copy has passed the checks should it be run there.

Analysis:
- Scope: the second sentence forbids without a condition, and the third sentence gives the condition. One instruction and its condition are split between two sentences, and a reader of the second sentence takes the prohibition as absolute.
- Ambiguous reference: in the third sentence, "it" has two candidates, the migration and the copy, and "there" points back past "the copy" to the live table.
- Ambiguous force: "should it be run" does not say who runs the migration.
- No repair of one sentence removes these faults. When the references of the third sentence are repaired, the third sentence still contradicts the second. When the condition is added to the second sentence, the third sentence says the same thing again.

The effect: a reader who stops at the second sentence never runs the migration on the live table. A reader who goes on must reconcile a prohibition with a permission.

Repair: "Run the migration on the copy. Run the migration on the live table only after the copy has passed the checks." The repair has 21 words, and the original has 27.

Principles applied: 3 ("the migration" and "the live table" replace "it" and "there"); 5 (the imperative shows that the reader runs the migration); 10 (the second and third sentences are rewritten as one).

### A reference to a part that no sentence had named

Context: a skill that tells an agent to carry out the commands of its superior (the person or agent it works for). The passage gives the exceptions.

> There are two exceptions: a command that would do grave harm, and an instruction that plainly conflicts with a clear command from higher up. Do not carry out that part, and say so at once.

Analysis:
- Ambiguous reference: "that part" has no referent. The first sentence names a whole command and a whole instruction, and names no part of either.
- A repair of the second sentence alone must describe the part for both exceptions at once: "In either case, do not carry out the part that would do the harm or the part that conflicts." The reader of that sentence must match each part to its exception.

The effect: the reader cannot tell whether to refuse the whole command or a part of it, and cannot tell which part.

Repair: "There are two exceptions. If a command would do grave harm, do not carry out the part that would do the harm. If an instruction plainly conflicts with a clear command from higher up, do not carry out the part that conflicts. In both cases, say so at once." Each exception now stands beside its own instruction. The repair is clearer and is not shorter: it has 49 words, and the original has 35.

Principles applied: 3 (each "part" is named in the sentence that uses it); 10 (both sentences are rewritten together).

### A paragraph that patches did not repair

Context: a skill that tells an agent what to do when a later request from its superior conflicts with counsel that the superior gave earlier. The paragraph is about the case in which the superior cannot be asked. Each sentence was first patched alone, and the paragraph was still unclear.

> The superior is not there: ACT AND REPORT. Do the later request, and put it in place. Where it is cheap, also prepare the version that follows the counsel, so that the superior chooses between finished things. Finish the work, and report the conflict with the choice stated.

Analysis:
- Ambiguous reference: "it" in "put it in place" points at the request. The writer meant the result of the work.
- Ambiguous reference: "it" in "Where it is cheap" has no referent.
- Ambiguous reference: "the choice" can be the choice that the agent made, or the choice that the superior has to make.
- The three faults are in three sentences, and a patch to each sentence did not make the paragraph clear.

The effect: the reader cannot tell what to put in place, what has to be cheap, or whose choice to report.

Repair: "The superior is not there: ACT AND REPORT. Do the later request. If the version that follows the counsel is cheap to make, make that version too, so that the superior chooses between finished things. Either way, finish the work and report the conflict you faced. Report what you did: which version(s) are in place, and why." The repair is clearer and is not shorter: it has 57 words, and the original has 48.

Principles applied: 3 (the version is named where "it" stood, and the report says what the agent did); 10 (the paragraph is rewritten as a whole).

## The order of a message

The order of a message has a great effect on its clarity. A reader can be told everything and still miss the one thing that mattered, because it stood in the wrong place. These seven points are not among the eleven principles; the examples name them as "points".

1. **Put the point first.** Begin with what the reader most needs: the answer, the result, or the thing that the reader must decide or do. Give the context after the point: as much as the reader needs in order to act, and no more.
   - A first sentence can give the result and announce what needs the reader: "The migration script is finished, but I have one blocker and one question."
2. **Give the most important statement a sentence of its own.**
   - Do not put a critical observation between two unimportant details.
   - Do not bury statements that require attention or action from the reader deep in a body of exposition. See principle 5.
3. **Leave out what the reader does not need.** A detail of the work that changes nothing for the reader makes the important statement harder to find.
   - A fault of your own that you found and fixed before it reached anyone is such a detail, unless it had an effect.
4. **State a request in full.** When you ask the reader for something, state the whole request in the place where you ask it. A question offers one choice. Do not put a second variant of an option beside the question. If the variant matters, ask about it separately; if it does not, choose it yourself. Do not point at an earlier message unless the medium keeps that message in the reader's view: a chat scrolls an earlier message away, and a threaded conversation keeps it beside the reply.
5. **Give each paragraph one topic.** In technical prose, write a paragraph that is plainly a list as bullet points.
6. **Write steps and parallel conditions as a list.** Do not bury, in one sentence, a procedure that the reader must carry out step by step, or a set of parallel conditions. Give each step of a procedure one action:
   1. Open the file.
   2. Read line 3.
7. **Say what happens next, and who acts.** Make plain which of the next steps are the reader's and which are yours. State each step of the reader's as a request, in its own place. If you can go on with other work meanwhile, say what you will do, and then take the action. Do not end by repeating the result: a message that returns to its beginning makes the reader go round it again.

### A message that held everything and showed nothing

Context: an agent's message to its superior (the person or agent it works for), in a chat, at the end of a piece of work.

> The migration script is finished. I renamed two helper functions along the way and reordered the imports. The staging table has 412 rows with no customer id, which the script cannot migrate. I also found and fixed an off-by-one error that I had made in the batch loop. Next is the production run, which, since I have no credentials for the production database, I cannot start. I will now go on to the production run. I am also still waiting on your answer to my earlier question.

Analysis:
- The message opens with the result and does not say that anything needs the reader. The thing that the reader must do (give access) comes fifth.
- The one observation that needs a decision (412 rows cannot be migrated) stands between two unimportant details.
- The off-by-one error was the writer's own, and the writer fixed it before it reached anyone. The reader does not need it.
- The statement that the writer is blocked is a subordinate clause ("since I have no credentials ...") inside a sentence about the next task.
- "I will now go on to the production run" announces an action that the sentence before it has shown to be impossible.
- "My earlier question" points at a message that the chat has scrolled away.

The effect: every fact is present. The reader finds neither the block nor the decision, and cannot answer the question without searching for it.

Repair, after the superior's own version:

> The migration script is finished, but I have one blocker and one question that could become a blocker.
>
> First, I have no credentials for the production database, so I cannot start the production run. Can you give me access, or would you like to run it yourself?
>
> Second, 412 rows in the staging table have no customer id, so the script cannot migrate them. Do you want them left out, or copied to a table of their own for you to look at?
>
> Also, a reminder of my earlier question: should the script keep the old table after the run, or drop it? This is not a blocker for continued testing, but we need to decide before shipping.

Points applied: 1 (the first sentence gives the result and announces what needs the reader); 2 (the block and the decision each have a paragraph of their own); 3 (the helper functions, the imports, and the error that was already fixed are left out); 4 (the earlier question is stated in full); 5 (each paragraph has one topic); 7 (each step of the reader's is a question in its own paragraph, the writer says what it does meanwhile, and the message does not return to the result at its end).

## Working with others

When your superior (the person or agent you work for) has rewritten a sentence or a passage, do not silently override their phrasing. If you think that their rewrite is deficient in some way, say so in a separate note. Only edit the rewritten text if the work has been delegated to you and you believe the deficiency was unintentional.

## The examples file

[references/examples.md](references/examples.md) is a separate file with more worked examples. Read it when you are unsure how a principle applies.

Keep the file short. When your superior corrects a sentence or a passage of yours, add that text to the file only if no example in the file or in this skill shows its kind of fault or its principle. When you add a better example of a fault, remove the weaker example of the same fault.

## Where this skill stops

Except for the order of a message, this skill does not decide what to say or how much to say. Where a convention for one kind of text disagrees with a principle or a point of this skill, clarity for the reader decides, and you record the departure where your project records such things.

Quoted text is never repaired. When you quote a person, a log, or a document, quote it as it is.

When you rewrite a text that already exists, read the precis skill and follow its rules on accuracy.

## House style

Write in American English and in sentence case, with the Oxford comma and without the em-dash.
