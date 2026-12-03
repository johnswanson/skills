# Review finding 3.1: [High] The fourth finding.

This finding comes from a code review of PR #77 (https://github.com/owner/repo/pull/77), at commit <sha> (https://github.com/owner/repo/commit/<sha>).

Suggested priority: **High**. The review's rules compute it from the ratings below: Severe, Common: High. No adjustment applies. The priority levels, from the highest: High, Medium, Low, Minimal.

- **Consequence:** Severe. Data is lost.
- **Reached:** Common. Every save of a record.
- **Fix:** Local. Change one function.
- **Evidence:** Code reading.
- **Change:** NEW.

What these levels mean:

- Consequence (the worst outcome; Severe is a level for code), Severe: Data that the product is trusted with is lost, corrupted, or shown to someone who must not see it; a security boundary fails; or the service is down for its users. The harm is done before anyone sees it, or it cannot be undone by correcting an input.
- Reached (the condition under which the outcome happens), Common: A condition is needed that normal use produces as a matter of course.
- Fix (the smallest correction), Local: New or changed logic inside one unit (a function, a namespace, a module), with its tests.
- Evidence (how the review knows), Code reading: Traced in the code, or read in the text, and not run, because a run is impossible; the finding says why.
- Change (how the reviewed commit compares with the base commit), NEW: The thing at fault did not exist at the base commit, or the problem does not occur there.

The priority is computed from Consequence, Reached and Change. Fix says how large the correction is, and Evidence says whether the claim is proven; neither changes the priority.

- **Problem:** The fourth problem, seen in `probe1.clj`.

## The rest of the review
This text holds only finding 3.1 of the review's final report. The full review also holds the reviewer reports, the evidence files this finding cites (`probe1.clj`), and the other findings. Ask for any of them if you need more detail; the review is at https://example.invalid/review.html#s3.1.
