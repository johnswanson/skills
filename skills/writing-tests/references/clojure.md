# Clojure specifics

## Zero tests and stale tests

- **A `clojure.test/test-vars` run over a namespace with no tests gives all-zero counts,** which read as clean. Check
  that the namespace has test vars before you call a run a pass.
- **`:reload` does not remove a deleted `deftest`.** The old var survives and still runs. Run `(remove-ns 'the.ns)`,
  then `(require 'the.ns :reload)`.
- **An eval that runs several namespaces can stop at an error** after an earlier namespace printed a passing summary.
  Read past the first summary line.
- **The project's runner can fail a test that passes in the REPL:** parallel-test annotations, global setup that
  `test-vars` skips, a fresh classpath. Run new tests once through the project's runner before you report them.

## What a test asserts

- **A `testing` string states the behavior,** tersely.
- **`thrown?` is not enough to test a guard.** Use `thrown-with-msg?`, or catch the exception and assert on its
  `ex-data` (a status code, an error type), so that an unrelated exception does not pass the test.
- **Find out which checks the release build runs.** A project can instrument malli function schemas only in dev and
  test, and `:pre`, `:post`, and `assert` are compiled out when `*assert*` is false. Assert on the guard's own error,
  not on an exception from a schema check.
- **Group cases that share a costly fixture** in one `deftest` with several `testing` blocks, and give each error case
  its own `testing` block, not its own `deftest`.

## Forcing a path or an order

- **`with-redefs` forces a path:** redefine the predicate that picks the fast path to `(constantly false)`, so that the
  test runs the fallback. `with-redefs` is global to the process, so the test must not run in parallel with others.
- **Promises and latches force an order** for a race: block one thread on a promise at the point of interest, run the
  other, then deliver.
- **A temporary fix as a control:** redefine the faulty function at the REPL, run the test, and see it pass. Then
  reload the namespace and see the test fail again.

## Breaking the code to grade a test

The `legacy-refactoring` skill's `assets/contract/mutate.clj` makes source-level mutants of named top-level forms
(operator swaps, dropped throws, dropped effects). `legacy-refactoring`'s `references/verification.md` ("Verified and
unverified moves") shows how to grade a recorded oracle against them in one JVM.
