# Slop classes

These are kinds of bad prose that can occur in any text that an agent writes: reports, PR descriptions, handoffs,
READMEs, tickets, docstrings. One test covers them all: does the sentence earn the reader's time? The list is not
complete: a text can hold bad prose of a kind that is not listed.

## The target

State the mechanism in plain words before you name the component. Give the cause before the effect. Each sentence
depends only on the sentences before it. A citation supports a sentence; it never replaces one.

> *Too much.* Rated medium. In our scheme, medium means a workaround exists, and high means none does. Medium rather
> than high: the export fails only when the file has more than 10,000 rows, and the user can split the file. No admin
> rights, no special setting and no API key are needed to see the failure.
>
> *Right.* Rated medium: splitting the file avoids the failure. Any user who exports more than 10,000 rows sees it.

The second version keeps every fact that the reader needs. It drops a scale explained to readers who know the scale,
a list of what is not needed, and a rating that was considered and rejected.

## Classes

| Class | Test | Example, then the fix |
|---|---|---|
| Presumed context | List every term that the project or the author coined. Each such term must be defined at first use or replaced by plain words; otherwise the paragraph fails. Then ask: can each sentence be understood from the sentences above it alone? Presumed context has four forms: coined terms used as if known; forward references; a mechanism given as a chain of function names with no plain sentence; pointers to project files in place of content ("see the dive report"). | "The retry path skips the fence." → "When a request fails, the client sends it again without the lock that the first attempt took." |
| Negatives and rejected alternatives | Does the text list what is not the case, or argue against a choice that it did not make? State the choice and its one reason; alternatives go in a note, if anywhere. | "No login, no token, no cookie and no header are needed." → "It needs no authentication." |
| Fragments where sentences belong | Does each step have a subject, a verb and an object? Arrows, colons, labels and code notation are not verbs. The fix can be longer than the fragment; that is correct. | "Control: `GET /items` → 403" → "As an anonymous client, request `GET /items`. The server returns 403. This is the control: the server refuses a caller with no session." |
| Emphasis with no budget | Each bold or italic must mark something that the reader must not miss. A bolded long sentence is a font change, not emphasis. | Bold on the first sentence of every paragraph → bold on the one finding the reader must not miss, or none. |
| Bold on the objection | Is the bolded sentence the conclusion, or the view that the text then refutes? A reader who reads only the bold takes the refuted view for the conclusion. | "**The UI already shows these fields, so this is not a leak.**" (refuted in the next sentence) → bold the refutation, or nothing. |
| Private vocabulary | Can the reader look the term up? A self-coined metaphor in the register of real jargon ("the write seam", "a green guard") fails. One word for two things also fails ("column" for a table column and for a list of values). | "the cache half of the fix" → "the change to the cache" |
| Metaphorical verbs | Does the verb say what the code does? *Hands*, *funnels*, *drops*, *collapses*, *survives*, *puts X on the caller* each need a translation. An ordinary metaphor needs one as much as an exotic coinage does. | "all three routes funnel through this path" → "all three routes call this function" |
| Reader instructions | Does the sentence tell the reader how to read or what not to argue? State the claim instead. | "Do not read this as a regression." → "The behavior is the same as in version 2." |
| Pre-empting the reader | Does the text predict the reader's reaction? It is condescending even when the prediction is right. | "the first thing a reviewer will ask" → state the answer. |
| "Not X but Y" | Count the antitheses on the page. Where there are several, the page fails. Keep the positive half of an antithesis, unless a standard that the reader works by defines the distinction. | "measured rather than estimated" → "measured" |
| Sentences about the sentence | Does a clause explain why the text says something? Cut the clause. | "…listed here so they are not derived again" → cut. |
| Announcing an insight | Does a sentence say that a point is coming, or that this is the point, instead of making the point? | "**And this is the key.**" → the key fact itself. |
| Abstract-noun pileup | Is there a verb doing work? Nouns stacked on nouns hide who does what. | "the payload is user-derived stored values crossing the configured boundary" → "the server returns values that users saved, to a caller the setting should refuse" |
| Compression into opacity | Can a reader who has only the text expand the shorthand? | "the config goes on the second axis" → "the setting affects how likely the failure is, not how bad it is" |
| The punchline | A short closing sentence that sounds like a conclusion and states none. One mark is "the" before a noun that the text never defined. Can the reader write the sentence as subject, verb, object without the paragraph? | "These three routes are the gap." → "Two handlers refuse archived items; these three routes do not." |
| Prior decision by paraphrase | Can the reader find the decision? Give its identifier or a link to it. | "per the earlier ruling on error text" → "per decision 4 in DESIGN.md" |
| Harness terms | Does the text use a term of the agent's tools or process ("the coordinator", "driven", "the tool pass")? Say what happened. | "driven through the harness" → "I sent these as HTTP requests to a local server." |

## Two traps for the editor

- **Shared context hides presumed context.** An editor who knows what the author's coined terms mean can read past
  them. For each paragraph, write down the coined terms before you judge the prose. The paragraph fails, however it
  reads to you, if a term on the list has no definition in the paragraph and none above it that is near enough to be
  still in the reader's mind.
- **Clean citations are not clean prose.** When every citation resolves, an editor can come to trust the sentences
  as well. Check the citations and the sentences separately. Late in a long session you can come to read for shape: before a prose pass, read the classes again, then read
  the text one sentence at a time. If someone finds a sentence that you missed, redo the whole pass: one missed
  sentence is evidence that the read was shallow.
