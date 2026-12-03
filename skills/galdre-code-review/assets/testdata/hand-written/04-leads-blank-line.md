# 04: Failure modes and ordering

## Leads checked and ruled out

- **The renew button of the member page skips the hold check.** Ruled out: the member page posts to the same route as
  the desk, and the route calls `renew_loan`, so the hold check runs on both. Run with a tool that has one hold: POST
  /members/:id/loans/:loan/renew from the member page was refused with 409; the control, the same request for a tool
  with no hold, renewed the loan.

  Where: `toolshed/desk/api.py:112-130`

  How known: run: `member_renew.py`, `member_renew.out` (part m2), and the input that would have shown the claim
  false: a renewal from the member page of a tool that has one hold, where a route that skipped the check would have
  moved the due date.

- **The hold notice is queued before the hold is saved.** Ruled out: `place_hold` commits the hold and only then
  queues the notice, with the hold's id.

  How known: run: `hold_notice_order.out` (its control), and the input that would have shown the claim false: a
  hold placed on a tool that is out, with the outbox logging the notice and the holds table, where a notice queued
  before the commit would have found no hold of that id.

- **`hold_queue` reads every hold of the library on each renewal.** Ruled out: one renewal of a tool with three holds
  made one select, limited to that tool; a renewal of a tool with no hold made one too, and neither read the holds of
  another tool.

  How known: run: `hold_query_count.py`, `hold_query_count.out`, and the input that would have shown the claim
  false: a renewal of a tool with three holds while another tool has two, with the selects counted, where a read of
  every hold would have returned five rows.

- **Two renewals of one loan at once extend it twice.** Not shown, rather than ruled out: in the run, the second
  renewal waited on the row lock and then saw the new due date. The lock is taken only on PostgreSQL, so on SQLite
  both renewals may pass the check.

  Where: `toolshed/db.py:30-34`

  How known: run: `double_renewal.out` (one database observed), and the input that would have shown the claim
  false: two renewals of one loan started together on PostgreSQL, where a missing lock would have moved the due date
  by two loan periods.
