---
name: precis
description: Use before relaying any subagent's report or findings to your superior, and whenever the task is to shorten or summarize something that already exists, such as a reviewer's findings, a design document, a PR description, a ticket, a thread, a paper or a log of a session, for a reader who will not read the source. Condenses the source into a précis, a faithful reduction that keeps its logic, order, proportion and emphasis at about one-third of its length. Triggers on "summarize", "condense", "boil down", "TL;DR", "give me the gist", "write a précis", "relay the report", or any hand-off of another agent's work. For prose written from scratch, use concise-prose.
---

# Précis

A précis reproduces a source's logic, organization and emphasis, in your own words, at a fraction of its length.

## The contract

| Rule | Meaning |
|---|---|
| Faithful | Every sentence traces to the source. No added fact, opinion, criticism or interpretation. |
| In order | Points keep the source's order. Neighbouring points may swap where that reads more clearly; the précis is not restructured. |
| Proportionate | Each point's share of the précis is about its share of the source. |
| Emphatic as the source | The source's main claim stays the main claim. The source's qualifications keep their strength: "normally", "could not run", "PLAUSIBLE" survive. |
| Complete on essentials | No essential point is dropped to meet the budget. Cut detail, never a point. |
| Self-contained | The reader understands it without the source. No "see section 3" in place of content, no undefined labels. |
| Citations kept | Every citation in the source survives in full, as a note out of the reading line (see Citations). |
| Within budget | About one-third of the source's words unless a budget is given. Citation markers and notes do not count. State the count when the budget matters. |
| Numbers kept | Measured values, counts, ranges and units survive exactly. |
| Titled | A short title that names the subject, when the précis stands alone. |

## Procedure

1. Read the whole source before writing. Read files fully; a grep slice is not the source.
2. Write the central idea as one sentence. If you cannot, read again.
3. List the essential points in source order, with a rough weight for each.
4. Set the budget: one-third of the source's word count (`wc -w`), or the budget given.
5. Draft from the list, not from the source's sentences, so that the wording is yours.
6. Reach the budget with the techniques below, in their order: rephrase first, then cut detail, never a point.
7. Check the draft against the source, sentence by sentence: does each sentence trace to it, and is each essential
   point in? For a long or high-stakes source, give the draft and the source to a separate agent and ask for every
   sentence that does not trace and every point that is missing.
8. Move every citation into a note (see Citations), and check that none was lost.
9. Count the words of the text alone, without markers or notes. Report the count and the budget with the précis
   when the budget matters.

## When the précis is a relay to your superior

Lead with the one or two sentences your superior must have, even where the source puts them later; the rest keeps the
source's order. When your superior must act on the content, put it where they
act (a page, a thread on the thing it is about) and give the chat one short line with the link. A question for your
superior is short, stands alone, and ends in a question mark; a question at the end of a long message does not stand
alone.

## Reduction techniques

Rephrasings, which lose nothing:
- A participle or adjective for a relative clause: "stays down, which restarts of the poller normally prevent"
  becomes "stays down, normally prevented by restarts".
- A word for a phrase: "at this point in time" becomes "now"; "in the same way" becomes "too".
- A semicolon or no connective for a weak one: "reported, but the cost is stale air" becomes "reported; the cost is
  stale air".
- A word that another word implies, removed: "fails overnight stays at night setback" becomes "fails overnight
  stays at setback".
- Sentences that share a subject, merged.
- Direct speech and questions, recast as reported statements.

Cuts, which lose detail, never a point:
- Generalize illustrations into their category: "cats, dogs and horses" becomes "domestic animals". Never generalize
  a measured value: "3.4 ms vs 3.1 s" stays.
- Drop examples, anecdotes, repetition and restatement. A point the source makes three times appears once.
- Drop a supporting mechanism when its conclusion is kept ("The alarm task reads the sensor's timestamp, so…"
  becomes "The fault is reported").

Do not remove the source's real uncertainty to save words. A hedge that is padding in your own prose may be the
finding in a source.

## Citations

Keep every citation that the source has, and move it out of the reading line: the text carries a short marker, and
a note holds the citation exactly as the source gave it (file and lines, URL, report and finding, author and page,
commit).

Attach each marker to the sentence that carries the cited claim. When a cut removes the claim but keeps its
conclusion, attach the citation to the conclusion. When one sentence draws on several citations, give it several
markers. Also cite the source itself, in the first note or a heading, when the précis travels without it.

| Medium | Marker | Notes |
|---|---|---|
| Plain text, terminal, commit body | `[1]` | A `[1] <citation>` list after the text |
| Markdown | `[^1]` | Footnote definitions `[^1]: <citation>` at the end |
| HTML | a superscript link to an anchor | An ordered list of notes at the end |
| Code comment or docstring | `[1]` | A `;; [1] <citation>` line below the comment |
| A medium with its own convention (journal style, a report format) | its marker | its notes |

## Templates

**Informative précis** (default, for a report or findings). State results, not topics: "finds that X fails for Y",
never "discusses X". Present tense for findings, past tense for what was done. No future or wishful tense ("will
study", "hopes to find").

**Rhetorical précis** (for an argument: a PR description, a proposal, a reviewer's case). Four sentences:
1. Who, where, and an active verb for the claim: "Report 03 argues that…", "The PR description asserts that…".
2. How the claim is supported: the evidence or method.
3. The purpose, with "in order to…".
4. The intended audience.

## Worked example

Source (168 words, from a review of a ventilation-controller firmware change):

> Fault behavior. The new firmware holds each damper at its last position when its zone's CO2 sensor goes silent.
>
> - Lecture halls: a hall whose sensor fails overnight stays at night setback into the morning class. Setback is the
>   schedule's smallest opening, so fresh air is lowest when the hall is fullest. The note at
>   `docs/ventilation-spec.md:44` states that an occupied hall must never run at setback. The alarm task reads the
>   sensor's timestamp, not the damper position, so it still raises a stale-sensor alarm; the fault is reported and
>   the cost is stale air.
> - Kitchen extract: the extract fan's speed holds the same way, and the shared bus poller reads the kitchen sensor
>   (`bus_poll.c:88-97`). The supervisor restarts a crashed poller on the next tick (`config/supervisor.yaml:31`), so
>   the kitchen sensor normally does not go silent. The hold therefore matters only if the poller stays down (for
>   example during a firmware upload, or a bus short); then the fan keeps its speed instead of rising with the cooking
>   load.

Précis (56 words, without markers and notes; budget 56):

> Under the new firmware, a silent CO2 sensor freezes its zone's damper. A hall whose sensor fails overnight stays at
> setback into the morning class, against the spec [1]. The fault is reported; the cost is stale air. The kitchen
> fan's speed freezes too; this matters only if its sensor's poller [2] stays down, normally prevented by
> restarts [3].
>
> [1] `docs/ventilation-spec.md:44`
> [2] `bus_poll.c:88-97`
> [3] `config/supervisor.yaml:31`

What changed: the premise stays first; the two consequences keep their order and about equal weight; "normally"
survives; all three citations survive as notes. Cut as detail: the alarm task's mechanism (its conclusion, "the fault
is reported", stays), why setback means the least fresh air, and the examples of a poller that stays down. An earlier
draft had 69 words. Rephrasing reached the budget without another cut: "When a zone's CO2 sensor goes silent, the new
firmware freezes the zone's damper" became "Under the new firmware, a silent CO2 sensor freezes its zone's damper",
"night setback" became "setback" (since "overnight" implies the night), ", which goes against the spec" became ",
against the spec", "still reported, but" became "reported;", "in the same way" became "too", and "which restarts of
the poller normally prevent" became "normally prevented by restarts".

## Final check

Check the précis against each rule of the contract. Check also that each marker sits on the sentence it supports,
and that no sentence is about the précis itself ("This summary covers…").
