# 04: Failure modes and ordering (change 212 at 9d41c07e2a55)

Perspective: what a crash, a retry, or two requests at once do to the loans and holds of the lending desk.

## Findings

### 1. A hold placed while a renewal is being written is lost when the renewal commits

**How known:** run: `race_hold_during_renewal.py`, `race_hold_during_renewal.out`

## Crash-window and ordering table

| Path | Window | What the next request sees | Repair path | How known |
|---|---|---|---|---|
| `renew_loan` | after the due-date write, before the notice is queued | loan extended, member not told | the nightly notice sweep | run: `crash_after_due_write.out` |
| return at the desk vs renewal | return between the renewal's loan read and its write | loan closed, then reopened with a new due date | a second return at the desk (the same window existed in the base; the lending/returns.py docstring names it) | run: `return_during_renewal.out` |

## Leads checked and ruled out

- **The hold notice is queued before the hold is saved.** Ruled out: `place_hold` commits the hold and only then
  queues the notice, with the hold's id.
  How known: run: `hold_notice_order.out` (control).
- **The renew button of the member page skips the hold check.** Ruled out:
  `desk/api.py:112-130` calls `renew_loan` as the desk does. Run with a tool that has one hold:
  `POST /members/:id/loans/:loan/renew` from the member page was refused with 409; the control, the same request for
  a tool with no hold, renewed the loan. How known: run: `member_renew.py`, `member_renew.out` (m2).
- **`hold_queue` reads every hold of the library on each renewal.** Ruled out: one renewal of a tool with three
  holds made one select, limited to that tool; a renewal of a tool with no hold made one too, and neither read
  the holds of another tool. How known: run: `hold_query_count.py`, `hold_query_count.out`.
- **Two renewals of one loan at once extend it twice.** Not shown: in the run, the second renewal waited on the row
  lock and then saw the new due date. The lock is taken only on PostgreSQL
  (`toolshed/db.py:30-34`), so on SQLite both renewals may pass the check.
  How known: run: `double_renewal.out` (PostgreSQL only).

## Verified clean

- `renew_loan` with no hold and no failure: due date, renewal count and reminder agree afterwards; the reminder is
  moved inside the transaction and the notice is queued after the commit.
  How known: run: `crash_after_due_write.out` (control), `reminder_timing.out`.
- Returning a tool that has a hold moves it to the hold shelf and queues one notice, to the first member in the
  queue. How known: run: `hold_notice_order.out` (control).
- Cancelling a hold with no failure gives its place to the next member in the queue.
  How known: run: `hold_cancel.out` (control).
- The nightly notice sweep sends every notice that the windows above leave unsent.
  How known: run: `sweep_after_crash.out`, `double_renewal.out`, `return_during_renewal.out`.
