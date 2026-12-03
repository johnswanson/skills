---
name: chokepoint-audit
description: Answer "is X impossible in this code?" for code that already exists - no change to a journal line in a closed accounting period, no budget row on an account that must have none, no read of a secret outside one accessor. List every primitive that can break the property, trace every call site one step back, classify each site, find the root cause, and pick the one place no path bypasses. Two modes - audit only, or audit then enforce (a guard, a searchable assert, a test that fails on a new bypass, cleanup of existing violations). Use for a security or invariant question about existing code, for a review that must show a class of bug is closed, and before claiming a property is "structural".
---

# Chokepoint audit

Terms:

- **Property:** the rule the audit asks about, such as "no code changes a journal line in a closed period".
- **Primitive:** an operation that can break the property: a writer of the protected state, or an accessor of the
  sensitive value.
- **Chokepoint:** one place that every path to the primitives passes through, so a guard there covers every present
  and future caller.
- **Lasting guard:** a test or a lint rule that fails when someone adds a new path that bypasses the chokepoint.

The method answers a yes/no question about existing code with evidence from every call site, not from the design
or the existing tests.

## Modes

| Mode | Changes code | Deliverable |
|---|---|---|
| Audit | No. Read-only; nothing is executed unless your superior allows it | The report (see Report) |
| Audit then enforce | Yes, after the audit | The report, the guard, its tests, and the cleanup of existing violations |

Every enforce job starts with the full audit. A guard placed before the call sites are known covers the paths you
thought of, not the paths that exist.

For code too tangled to read, untangle it first with
`legacy-refactoring`.

## Audit

Write the report as you go, in the shape under Report. Follow `design-doc` for the report's language and file name.

1. **State the question as yes/no, with its scope.** Add a scope line: what is out of scope, and where an
   out-of-scope part feeds an in-scope one (a read whose result becomes a write identifier is in scope). Record the
   commit audited.

2. **List the primitives from their definitions.** Read the module that defines the operations (the storage
   interface, the model, the accessor's namespace) and list every operation whose contract can break the property,
   with file and line. Do not list them from memory or from the callers you already know. Also list:
   - the syntactic forms that reach the protected value, when code can reach it without calling a function. For a
     map key: `(:k m)`, `(get m :k)`, `(get-in m [:k ...])`, `{:keys [k]}`, nested destructuring;
   - read-only neighbours you checked and excluded;
   - primitives with no production callers.

3. **Table every call site.** One row per call of a primitive, found with find-usages or a search over all source
   trees (the main tree and every separately built tree, such as plugins or extensions). Trace each input one step
   back to where it comes from:

   | Call site | Primitive | Protected input (name, value, target) | One step back | Class |
   |---|---|---|---|---|
   | `bank/reapply_rules.clj:48` | `update-line!` | `(period-of (:line/date line))`, checked for `closed?` | `line` is a line that the bank rule matches, `bank/db.clj:22`; its stored `:line/period-id` is not read | reachable now |

   "One step back" names the expression or function that produced the input. Trace further back only when that
   step does not settle the class. A site that **extracts** the protected value is a row; a function that only
   **receives** it as a parameter is not, because its callers are the rows.

4. **Classify every row.** Exactly one class per row:

   | Class | Meaning | Example |
   |---|---|---|
   | Reachable now | A path exists today that breaks the property | A bulk change checks the period computed from a line's date and changes a line stored in a closed period |
   | Holds by convention | Nothing breaks it today, but only because of a docstring, a habit, or a guard written for another purpose. This includes two errors that cancel | A flag set for another feature refuses the write; a wrong selection and a wrong filter cancel |
   | Structurally safe | Holds for a reason you state, and a lasting guard fails if a new path breaks it | The target period comes from a function no caller can set, and a test pins the function |

   Give the reason with every row. Rank reachable rows by severity and say whether each is intended (a test pins
   it) or not.

5. **Split a wide sweep across subagents.** When the call sites span several subsystems, give each subsystem to its
   own subagent with the question, the scope, the primitive list and the table template. Tell each one to work
   read-only and to save its report to a named file. Then:
   - keep every subagent report verbatim in an appendix file beside the report;
   - re-verify at the source, yourself, every claim the verdict or a finding rests on;
   - where a subagent and your re-verification disagree, state your result in the report and keep the subagent's
     in the appendix.

6. **State the root cause once.** Where findings share a mechanism, name it in its own section, as the general rule
   the code breaks ("any write path that checks the period computed from a line's date, and not the period stored
   on the line, can change a line in a closed period"), and say where the code already follows the rule and where
   it does not. Each finding then points to the root cause instead of re-explaining it.

7. **Find the enforcement point.** List the candidates: a hook on the one write path (a model's before-insert),
   the one accessor every read goes through, a distinct type the primitive demands, an assert at the seam. For
   each, say what it covers and what it misses, and pick one. Then check that the dependency rules allow a guard
   there: the module or layer config may forbid the module that owns the primitive from knowing about the property.
   If so, that is a finding.

8. **Check that ambient context reaches the chokepoint.** A guard that reads a dynamic binding, a flag or a cache
   is only as good as that context at the moment of the call. Trace each:
   - dynamic bindings across threads, futures, retries and reconnects (a retry on the same thread inherits the
     binding; work handed to another thread does not);
   - values captured early and passed down, which lose the identity the chokepoint needs (a period computed from a
     date before the call no longer says which period the line is stored in);
   - a flag read once, minutes or hours before the write it governs;
   - caches with a time-to-live, and two caches of one fact with different lifetimes;
   - entry points that skip the setup: public functions marked "do not use directly", test helpers, schedulers.

## Why "structural" needs a lasting guard

The report calls a property structurally safe only when a lasting guard exists. Without one, the report says "holds
by convention", even when the sweep found no violation: a sweep is a snapshot of one commit.

## Enforce

Only after the audit report exists.

1. **Guard the chokepoint.** Use a hook on the single write path, or a single accessor. Put the check in an
   explicit named function that the hook calls, so a search for the property's name finds it. Name it by the
   `docstrings` rule (`check-*` or `ensure-*` for an always-on throw). Throw loudly; do not drop the bad row
   silently. If one writer can bypass the hook (a raw query), leave a commented-out call at that writer as a marker
   and say when to enable it.
2. **Add a test that fails on a new bypass.** Two kinds, usually both: a test that the guard throws on the forbidden
   state through every write form (single row, batch, by key, bulk), with a positive control; and a test or lint
   rule that fails when a new caller of the primitive appears outside the chokepoint. The `writing-tests` skill has
   the rules for making such a test able to fail; prove it fails by breaking the guard once.
3. **Clean up existing violations only after proving them inert.** List every reader of the bad state, and show that
   none uses it for a decision. Then delete all of the bad state, with a migration or script as broad as the
   invariant (not only the rows found by the query that measured the impact).
4. **Keep the old guards.** Read-side filters and earlier fixes stay, as a second guard if someone later
   removes the chokepoint guard by mistake. Say in a comment what each now does.
5. **Fix tests to the production shape.** Where the guard breaks a test fixture that builds the forbidden state
   (for example by creating a normal row and then changing it into the protected kind), rewrite the fixture to
   create the state the way production does. Where a test needs the forbidden state (to prove another guard stands
   alone), force it through an explicit bypass, with a comment that states the purpose only: what it forces and
   what it proves. Never weaken the guard to make a fixture pass.
6. **Run on a clean slate.** A test database or dataset cached for the whole session can hide a break: a cached row
   already in the target state turns the forbidden transition into a no-op. Run the affected suites in a fresh
   process with a fresh test database before calling the work done, and compare any failure against the base commit.

A subagent that hits a fixture that the guard breaks must stop and report the fixture, and must not change the
guard. When you brief a subagent for this work, say so in its prompt.

## Report

In this order:

1. **Verdict,** as the answer to the yes/no question with its bounds: "No. The guarantee holds by convention,
   and in two places it does not hold at all."
2. **Root cause,** once.
3. **Findings by class,** most severe first: reachable now, then holds by convention. Each finding gives its path
   with file and line at every step, its precondition, and whether a test pins it as intended.
4. **Primitives and call-site tables.**
5. **Options,** each with what it covers, what it misses and what it costs, and **one pick**. Include the case where
   the property cannot be enforced at this layer at all (an operator's SQL from a support console, on a database
   role that can write the table), and name the layer where it can.
6. **Could not determine, and what would settle it:** each open claim with the one run, read or question that
   would close it.
7. **Verified clean:** each thing that was in doubt and is safe, with its reason. Leave out what was never in doubt.
   Keep "looked and found nothing" apart from "did not look".

`references/worked-example.md` traces the method through three cases: an audit only, an enforce on write, and an
accessor rule that fell back to convention.
