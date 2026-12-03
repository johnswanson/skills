# Review finding 2.1: A title.

This finding comes from a contract review of PR #77 (https://github.com/owner/repo/pull/77), at commit <sha> (https://github.com/owner/repo/commit/<sha>).

Label: **Blocks**. A finding with the label Blocks blocks the merge.

- **Kind:** Gap. **Status:** Confirmed.
- **Problem:** It fails.

## Test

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
This text holds only finding 2.1 of the review's final report. The finding summarizes reviewer report 04 (Security), `probe1.clj`. The full review also holds the reviewer reports, the evidence files this finding cites (`probe1.clj`), and the other findings. Ask for any of them if you need more detail; the review is at https://example.invalid/review.html#s2.1.
