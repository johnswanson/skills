# Worked example: three cases from one codebase

The codebase is a bookkeeping service in which companies keep their general ledgers.

## 1. Audit only: does closing a period keep every write out of the period?

**Setup.** A branch adds period closing. Closing a period (one month of a company's books) sets `closed?` on its
row. The branch puts a call of `periods/closed?` (the closed check) before each write that its author knew of.
Every journal line stores its period in `:line/period-id` (the stored period). Every line also has a date, and
`calendar/period-of` computes a period from a date (the computed period). The two periods differ when an accountant
moves a line to a period that does not contain the line's date: a bank fee dated January 2 that belongs in
December's books.

**Question.** "With a period closed, is it structurally impossible for any code to insert, change, or delete a
journal line stored in that period?" Scope: writes of journal lines only; reads only where a read feeds the period
that a closed check names.

**Primitives.** Listed from `ledger/store.clj`, which defines every operation on the journal table: seven write
operations (`insert-lines!`, `update-line!`, `replace-statement!`, `set-period!`, `reassign-account!`,
`renumber-lines!`, `restore-lines!`). The read-only neighbours checked and excluded are `lines-in-period`,
`sum-lines`, and `lock-lines`. Two primitives (`renumber-lines!`, `restore-lines!`) have no production callers.

**Sweeps.** Three read-only subagents: one for posting, one for bank feeds, and one for scheduled jobs, maintenance
tools, and the year-end close. The main report says that it re-verified at the source every claim that its verdict
or a finding rests on.

**Call sites.** Eight. The protected input is the period that the closed check names: the target period of a
write, or the stored or the computed period of an existing line.

| # | Call site | Primitive | Protected input | One step back | Class |
|---|---|---|---|---|---|
| 1 | `posting/journal.clj:41` | `insert-lines!` | target period | the period field of the request | holds by convention |
| 2 | `posting/move.clj:33` | `set-period!` | stored period, target period | the line, read by id; the period field of the request | holds by convention |
| 3 | `bank/reapply_rules.clj:48` | `update-line!` | computed period | the lines that the rule matches, `bank/db.clj:22` | reachable now |
| 4 | `bank/replace.clj:52` | `replace-statement!` | computed period | the lines of the statement, `bank/db.clj:31` | holds by convention |
| 5 | `jobs/revalue.clj:44` | `update-line!` | computed period | lines selected by date, `jobs/revalue.clj:30` | holds by convention |
| 6 | `jobs/recurring.clj:23` | `insert-lines!` | target period | today's period, checked against a list of open periods read once per run, `jobs/recurring.clj:12` | reachable now |
| 7 | `maint/merge_accounts.clj:71` | `reassign-account!` | none: the path has no closed check | every line of the merged account | reachable now |
| 8 | `close/carry_forward.clj:15` | `insert-lines!` | target period | `periods/first-of-next-year` of the year being closed | structurally safe |

In rows 1 and 2 the closed check names every period that the write changes, but only a reading of the code shows
it. Row 8 has a lasting guard: no caller can set its target period, and a test pins `periods/first-of-next-year`
and the closed check.

**Root cause, stated once.** A line's period can be read two ways: stored or computed. Any write path that makes
its closed check on the computed period of an existing line can pass the check on an open period and change a line
that is stored in a closed period. The branch checks the stored period where a line is moved (row 2), and the
computed period in bank feeds and in revaluation (rows 3, 4, and 5).

**Findings by class.**

- *Reachable now, unintended.* Row 3. Re-applying a bank rule changes the account of every line that the rule
  matches. For a bank line, a check written for another purpose stops the change: a period closes only when every
  bank line stored in it is reconciled, and the re-apply skips a reconciled line. A cash line has no statement and
  is never reconciled, by design, so the re-apply changes a cash line that is dated in January and stored in closed
  December.
- *Reachable now, intended.* Row 7. Merging two accounts moves every line of the merged account, lines in closed
  periods included, and a test pins that the whole history moves. Intended is still a break of the property as
  stated; the report asks for a product decision.
- *Reachable now, not closable at this layer.* The support console runs an operator's SQL on a database role, and
  the migration files grant that role update and delete on the journal table. The path calls no primitive, so it
  has no row among the call sites. On this path the property can hold only in the database, by a trigger or by
  narrower grants.
- *Ambient context.* The recurring-entries job (row 6, reachable now) reads the list of open periods once, at the
  start of a run that posts for every company; a period that is closed during the run still receives lines.
  `periods/closed?` returns false when its lookup fails, so a database timeout turns every closed check off without
  a message. The posting screen and the bank-feed worker read `closed?` through caches of different lifetimes.
- *Holds by convention.* Row 4 makes the same closed check as row 3, and only an unrelated flag keeps row 4 safe:
  the replace refuses a statement that has `edited?` set. Every manual change to a line sets that flag, to keep a
  replace from discarding an accountant's work, and the move of a line to another period is a manual change. Row 5
  is safe only because two errors cancel: the revaluation job selects lines by date, and its update filters on the
  computed period, so the update matches no row for a line that is stored in another period. Nothing in the job
  reads the stored period.
- *Holds by convention, and the layering forbids a guard.* The module-boundary config forbids `ledger.store`,
  which owns every primitive, from depending on `periods`, which owns `closed?`. A closed check inside a primitive
  would fail the linter.

**Options and pick.** Move `closed?` into `ledger.store`, so that every primitive makes the closed check itself
(no caller of a primitive bypasses it; inverts two modules in the boundary config and changes every reader of the
flag). Call `periods/closed?` inside each primitive (not expressible under the module rules). Make every primitive
demand a distinct type, `CheckedScope`, that `ledger.store` defines and that only `periods/checked-scope` builds,
from stored periods that are open (no change to the module rules; changes the eight call sites and adds a lint
rule that keeps the constructor inside `periods`). Pick: the distinct type, plus targeted fixes for rows 3 and 6,
plus the product decision on row 7, plus a plain statement that the console is bounded only by the grants of its
database role.

**Could not determine, and what would settle it.** Whether the console's role has those grants in production,
where grants can differ from the migration files: read the grants on the production database. Whether an import of
a company archive keeps `edited?` on a statement with a moved line: a round-trip test. The report says "traced
statically, not executed" for each.

**Verified clean.** Two items that were in doubt and are safe, each with its reason: reversing a journal entry
changes no existing line, because the reversal is a new entry through row 1; a refusal in row 1 or row 2 leaves
nothing written, because the closed check comes before any write of the request.

## 2. Audit then enforce on write: no budget rows on summary accounts

**Setup.** An account is either a posting account, which holds journal lines, or a summary account, which only
totals the accounts below it. A defect, since repaired, gave every new cost center a budget row on every account,
summary accounts included, and those rows remain. An earlier fix filters summary accounts out at two read sites:
the account picker of the budget editor and the budget report.

**Principle.** The stored budget rows are the record of truth. Writing a forbidden row and filtering it on read is
a guard, not a fix. Enforce the rule where rows are written, and delete the rows that exist.

**Two properties.** No budget row references a summary account. An account's `summary?` column is set at insert
and never changed, because changing a posting account into a summary account later is the other way to make a
summary account with budget rows.

**Enforcement point, chosen by listing writers.** Exactly one insert path feeds the budget table, so a
before-insert hook on the budget model covers every present and future caller. The only production writer of
`summary?` is the INSERT that creates an account, so a before-update hook that throws when `summary?` is in the
pending changes forbids a change in either direction and allows a no-op save. Each hook calls an explicit, named
check function. A commented-out call in `budget/insert-batch!`, which writes with a raw statement and has no
production caller, marks the invariant for a writer that bypasses the hook.

**Existing violations, proved inert by listing readers.** The budget check at posting reads the row of the line's
own account, and a line on a summary account is already refused. The roll-up totals a summary account from the
rows of the posting accounts below it. The budget report filters summary accounts out. So no reader uses a summary
account's budget row for a decision. A migration then deletes every budget row on a summary account. That deletion
is broader than the query that listed the affected cost centers.

**Old guards kept.** The two read-side filters stay. They no longer carry the rule: the picker's filter stops an
edit that the hook would refuse, and the report's filter guards again if the hook is removed.

**Tests.** The guard breaks every test that creates a posting account and then changes it into a summary account.
Those tests are rewritten to insert the summary account with the column set, as production does. One test needs a
summary account with a budget row, to prove that the roll-up, by itself, ignores such a row. The test forces the
row with a raw insert that bypasses the hook, under a comment that states what the insert forces and what the test
proves.

**Clean slate.** A test dataset cached for the whole session already holds the account of one fixture as a summary
account, so that fixture's "change it into a summary account" step is a no-op and the break stays hidden. A run
with a fresh test database shows the break. Suite failures in that run are compared against the base commit and
re-run before they are called unrelated.

## 3. A single accessor that fell back to convention

**Setup.** A vendor record gains a bank account number. The rule: one accessor, `vendors/bank-account`, returns the
number, and the accessor returns the full number only inside an explicit dynamic binding for a payment run.

**Audit.** Every site in the payment, report, and export namespaces that reads the number. The audit keeps two
kinds apart: a site that extracts the number from the vendor map (route it through the accessor) and a function
that receives the number as a parameter (fine; its callers are the sites).

**Outcome.** A design document cites a guard test meant to fail when a new site extracts the number, but the test
is not on the main branch, and no lint rule forbids reading the key directly. After the audit, the rule holds by
convention again.
