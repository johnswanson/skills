# Methodology

The review ran <N> reviewers, each on one perspective in its own runtime, then <N> test writers who turned proven
findings into repository tests, a base-commit check<, and a prose check>. <A follow-up round graded every finding at
the new head `<short sha>`.>

## Reviewers

<N> reviewers, one perspective each. Each ran code in its own runtime: <the runtime, for example an nREPL with its
own application database, and the database or service containers the perspective needed>.

- report 01: security <of what>;
- report 02: <perspective> (<what ran live: engines, versions; what was only read, and why>);
- report 03: <perspective> (<how it ran: for example, every request ordering forced, three runs each>);
- report 04: the prose pass <over what>;
- report 05: DRY and code bloat <, with an abstraction-discovery pass>.

<Live:> <databases or services that ran live, with versions>. <Read only:> <those that were only read, and why: no
local image, did not start>.

## Test writers and checks

- **<N> test writers** turned proven findings into repository tests: <A for ..., B for ...> (Tests tab; their
  reports in the Test reports tab). Each test asserts the correct behavior and fails on the reviewed commit, unless
  it is a gap test.
- <**A lead audit** reran <N> items that the reviewers marked checked or ruled out, with inputs chosen to break them
  (report <NN>); <M> failed and became findings.>
- **A base-commit check** ran <N> proven findings at the base commit `<short sha>` (Checks tab).
- <**A prose check** vetted each of the <N> prose findings against the code and the diff (Checks tab).>
- <Any report written at another commit, and why its findings still hold.>

## Follow-up rounds

<Delete this section when there was none.> <N> graders, one per area, graded every finding at the new head
`<short sha>`, except the disproven ones (Follow-up tab). Each re-ran the earlier tests unchanged and checked each test
that now passes against the reviewed commit, reviewed its PRs' new commits, and checked their descriptions. <Which
graders ran code, and where; which only read.> Section 1.<N> lists every grade.

## How the findings were rated

Each finding carries five axes: Consequence, Reached and Fix, each with a level and one sentence of fact, then
Evidence (how the review knows) and Change (how the reviewed commit compares with the base commit). The panel above
gives the meaning of each level, and every level on the page shows its meaning on hover. <Who rated: the coordinator,
from the reviewers' facts; which ratings the user changed.>

No reviewer wrote a priority. The page build computes the suggested priority of each finding from its Consequence,
Reached and Change, as the panel above shows; Fix and Evidence do not change it. <If the user changed the rules for this review, or set a priority against them: what
they changed, and why. Section 1.3 lists the findings by priority.>
