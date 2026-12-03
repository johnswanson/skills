# Review finding 2.2: [High] The second finding.

This finding comes from a code review of PR #77 (https://github.com/owner/repo/pull/77), at commit <sha> (https://github.com/owner/repo/commit/<sha>).

Suggested priority: **High**. The review's rules compute it from the ratings below: Wrong, Common: High. No adjustment applies. The priority levels, from the highest: High, Medium, Low, Minimal.

- **Consequence:** Wrong. A feature fails.
- **Reached:** Common. Every save of a record.
- **Fix:** Local. Change one function.
- **Evidence:** Code reading.
- **Change:** NEW.

What these levels mean:

- Consequence (the worst outcome; Wrong is a level for code), Wrong: A feature gives a wrong result or fails.
- Reached (the condition under which the outcome happens), Common: A condition is needed that normal use produces as a matter of course.
- Fix (the smallest correction), Local: New or changed logic inside one unit (a function, a namespace, a module), with its tests.
- Evidence (how the review knows), Code reading: Traced in the code, or read in the text, and not run, because a run is impossible; the finding says why.
- Change (how the reviewed commit compares with the base commit), NEW: The thing at fault did not exist at the base commit, or the problem does not occur there.

The priority is computed from Consequence, Reached and Change. Fix says how large the correction is, and Evidence says whether the claim is proven; neither changes the priority.

- **Where:** `src/app/hooks.clj:1`
- **Problem:** The second problem.

## The rest of the review
This text holds only finding 2.2 of the review's final report. The finding summarizes reviewer report 04 (Security). The full review also holds the reviewer reports, their evidence files, and the other findings. Ask for any of them if you need more detail; the review is at https://example.invalid/review.html#s2.2.
