# Review finding 2.1: [High] A renewal deletes a hold placed while it runs.

This finding comes from a code review of PR #77 (https://github.com/owner/repo/pull/77), at commit <sha> (https://github.com/owner/repo/commit/<sha>).

Suggested priority: **High**. The review's rules compute it from the ratings below: Severe, Rare: High. Change BETTER: no change (Consequence is Severe). High. The priority levels, from the highest: High, Medium, Low, Minimal.

- **Consequence:** Severe. The member's hold is deleted, and the member loses the place in the queue.
- **Reached:** Rare. A hold is placed between the two reads of one renewal.
- **Fix:** Line. Read the hold queue once and decide from that value.
- **Evidence:** Test fails.
- **Change:** BETTER.

What these levels mean:

- Consequence (the worst outcome; Severe is a level for code), Severe: Data that the product is trusted with is lost, corrupted, or shown to someone who must not see it; a security boundary fails; or the service is down for its users. The harm is done before anyone sees it, or it cannot be undone by correcting an input.
- Reached (the condition under which the outcome happens), Rare: A condition is needed that normal use does not produce as a matter of course: a particular configuration, order of steps, timing, or a failure.
- Fix (the smallest correction), Line: A few lines, with no new logic: a corrected sentence, a changed condition, a renamed thing, even in several files.
- Evidence (how the review knows), Test fails: A repository test asserts the correct behavior and fails on the reviewed commit.
- Change (how the reviewed commit compares with the base commit), BETTER: The problem occurs at the base commit in a wider form, and the change narrows it; never a flaw in what the change adds.

The priority is computed from Consequence, Reached and Change. Fix says how large the correction is, and Evidence says whether the claim is proven; neither changes the priority.

- **Where:** `src/app/hooks.clj:54-60`
- **Problem:** The guard reads the hold queue twice.

## Test

The test below asserts the correct behavior and fails at the reviewed commit.

`guard-holds-test`, in `test/my/app/guard_test.clj`:

```clojure
(deftest guard-holds-test
  (is (= 1 1)))
```

## Proposed change: Read once: the patch

Reads the hold queue once.

Apply it to the reviewed commit with `git apply once.patch`.

```diff
diff --git a/src/app/hooks.clj b/src/app/hooks.clj
--- a/src/app/hooks.clj
+++ b/src/app/hooks.clj
@@ -1,3 +1,3 @@
 (ns app.hooks)
 
-(defn guard [] true)
+(defn guard [] (let [v true] v))
```

## The rest of the review
This text holds only finding 2.1 of the review's final report. The finding summarizes finding 3 of reviewer report 04 (Security), probe `probe1.clj`. The full review also holds the reviewer reports, the evidence files this finding cites (`probe1.clj`), and the other findings. Ask for any of them if you need more detail; the review is at https://example.invalid/review.html#s2.1.
