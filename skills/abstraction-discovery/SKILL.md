---
name: abstraction-discovery
description: Use during code review, refactoring, or before finishing a change, to find code that is the same algorithm subject to different details (candidates for one higher-order function or shared abstraction), and code that does the same job in different code (candidates for one new primitive that both call). Finds the first kind mechanically by anti-unification and the second by directed reading, then judges both. Use it instead of eyeballing for duplication.
---

# Abstraction discovery

Do not try to spot by eye that two pieces of code are the same thing, modulo the functions they call. Find such code
mechanically, then judge what the machine finds. The machine sees only syntax: two definitions that do one job in
different code (a `loop` and a `reduce`, a map of handlers and a `case`) share no pattern, and only reading finds
them. Step 2 is that reading.

`references/tools.md` has what this file leaves out: what each tool reads, the other markers and options of the
reports, and the cost on codebases of several sizes.

## Procedure

1. **Find.** Run the tools from the project root, over the changed code and its neighbors. Leave them in this
   skill's folder: copy nothing into the project.

   ```
   bb --classpath <this skill>/assets -m design.antiunify src/
   clojure -M -i <this skill>/assets/design/antiunify.clj -m design.antiunify src/    # without Babashka
   node <this skill>/assets/ts/antiunify.mjs src/                                     # TypeScript and JavaScript
   ```

   `references/tools.md` says what the TypeScript tools (in `assets/ts/`) read and what they lack. For other
   languages, parse to an AST and apply the same least general generalization: walk two trees in parallel, keep what
   matches, put a hole where they differ, and reuse a hole for a repeated pair of differences. Report every
   candidate; do not filter by intuition first.

   - The report starts with the exact copies (the same code up to the names of locals), whatever their size. Read
     all of that section: a small exact copy is the cheapest extraction.
   - Groups and pairs follow, ranked by the nodes that an extraction would remove. A group has one pattern for all
     its members, and each hole shows one part per member, in the members' order. Read a group's "related" and
     "family" lines, and read a family together: one job can span a group and pairs, and a large family can hold
     several jobs.
   - In a pair marked "one copy is wrapped", one copy stands inside a call that the other copy lacks: that call, the
     wrapper, is the difference.
   - On stderr, the Clojure antiunify lists the macros through which it read definitions, and the `def...` heads
     that it did not read as functions. Check both lists. `--def-macros a,b` reads more heads as functions, for a
     defining macro that the reading missed. `--not-defs a,b` stops reading some, for a macro that takes an argument
     vector but defines data.
   - For an audit of a whole codebase, not for each change, add `--subtrees`: every subtree of 15 nodes or more is
     compared, so a block repeated inside two different functions is found too, at several times the cost of a
     whole-body run.
   - The TypeScript tools other than `nodes.mjs` skip test files. To read tests for duplication, make a separate
     run of `antiunify.mjs --only-tests --min 25`: tests repeat setup on purpose, and at the default minimum the
     setup fills the report.
   - The Clojure antiunify, footprint, and namesakes use half the free cores by default; `--parallelism N` asks for
     N threads, capped at the free cores. On a machine that other work shares, leave the default or pass
     `--parallelism 1`.

   Also run the discriminator search the same way (`-m design.discriminators`; for TypeScript,
   `assets/ts/discriminators.mjs`). It finds one value tested in many places, such as
   `(filter #(= :backordered (:status %)) (:lines order))` in five functions.

   - A subject (the thing tested, here `:status`) that is tested in several definitions means that callers reach into
     a representation. The candidate is the thing's operations, named for what callers mean
     (`(backordered-lines order)`), with nothing outside the owning namespace touching its keys. Where behavior
     varies by value, one dispatch point, or one table of what each value provides, sits behind those operations.
   - A subject tested across unrelated parts of the code is split into families of values: each family is one set of
     variants, and several families on one key are one idiom repeated.
   - A family marked "across namespaces" is one namespace reading another's representation: the strongest signal in
     the report. A definition that is in such a family through one common value (a local named `status` compared to
     `:open`) is usually a coincidence of names.
   - With entity declarations in `design/entities/` (or in the folder given by `--entities DIR`, which goes before
     the paths), the search also lists each test in another namespace that compares the result of a function of the
     entity's owning namespace with constants: the same leak behind a getter.

2. **Look for one job done in different code.** The question is "A and B do the same thing in much the same way,
   though their code differs: would a new primitive C, with the best of both, let A and B just call C?" Do not read
   the codebase at random. Start from two lists.

   The namesakes list:

   ```
   bb --classpath <this skill>/assets -m design.namesakes src/
   clojure -M -i <this skill>/assets/design/antiunify.clj -i <this skill>/assets/design/namesakes.clj -m design.namesakes src/    # without Babashka
   node <this skill>/assets/ts/namesakes.mjs src/    # TypeScript
   ```

   It lists definitions in different namespaces with the same or similar names (`fetch-json` in three namespaces,
   `retry` and `with-retry`), then pairs whose docstrings share rare words. Sets that no code calls by name and whose
   bodies are unrelated come in a second part: event handlers and entry points that a convention names alike
   (`on-click` in every widget, `-main`), and code that is called only from outside the code read or by hand. Read
   the first 40 entries of the first part and of the docstring pairs (`--top N` sets the number), and skim the second
   part for that code. One name can name a different job in each namespace (`start!`, `valid?`), and a wrapper shares
   the name of what it wraps (marked "calls"): reading decides.

   The footprint index:

   ```
   bb --classpath <this skill>/assets -m design.footprint src/
   clojure -M -i <this skill>/assets/design/antiunify.clj -i <this skill>/assets/design/footprint.clj -m design.footprint src/    # without Babashka
   node <this skill>/assets/ts/footprint.mjs src/    # TypeScript
   ```

   It ranks pairs of definitions by the rare keywords and project functions that they share, and leaves out step
   1's pairs; siblings form one family entry. Read the 30 entries that it shows; where most are families inside one
   file, read on with `--top 60`. Of a family, ask whether one step inside it is a shared job. Some entries share a
   structure but not a job: a parser and the pass that refines its output, or a caller and its callee (marked "one
   calls the other").

   Then read from:
   - parallel features: two importers, exporters, retry loops, caches, validators, parsers of one format, walkers of
     one structure;
   - the variants behind one discriminator family, and the functions that handle each variant;
   - definitions that read the same keys or call the same library functions, and step-1 pairs that failed only on
     the thresholds;
   - the step-1 copies that you extract, read side by side.

   For each pair, write the job in one sentence that fits both. Then write how each does it, and every place where
   their behavior differs: edge cases, errors, nil, laziness, order, what one handles and the other does not. Each
   difference is a decision for C: say which behavior C takes and why. Reject the pair when the sentence needs "or",
   or when the shared part is already one library call.

   Check whether the copies have diverged: a fix in some copies only. Read the history of each copy (`git log -L
   <first>,<last>:<file>` on each), and the comments that name a bug, an incident, or a date. A fix that only some
   copies have is a finding in itself, even when C is rejected.

   Then ask what the callers' outputs depend on: random draws and their order, the iteration order of maps and sets,
   threads, I/O and its order, timing. C must keep each of these for each caller, or the change is a behavior
   change. Say in the proposal which stored or visible values change.

   This is not a refactoring: C changes at least one of A and B, so a candidate here is a proposal to your superior.
   Judge yourself whether a pair is one job, and record why in the proposal, so that your superior can see the reasoning
   and challenge it. Your superior need not confirm each judgment. Always ask your superior about:
   - each difference whose choice changes what users see, what is stored, or what is generated;
   - a proposal whose evidence leaves real doubt, with the doubt stated.

   Ask about anything else whenever your superior's view would help. When your superior questions a judgment, re-examine the
   evidence rather than defend it. Where you claim that no caller can see a difference, give the evidence (the
   callers, a test), and choose C's behavior yourself. Once your superior has answered, write C's contract first,
   prove C against it, then move A and B onto C; in legacy code that is a Category 3 change
   (legacy-refactoring).

3. **Read the pattern, not the code.** For each step-1 candidate, the pattern with its holes IS the proposed
   abstraction. Holes in call position are the functions that the abstraction would take as arguments. A hole of an
   exact copy is a renamed local, not variation. In a group or a pair of the Clojure report, a hole whose sides are
   locals is a rename unless one of its names also stands in the pattern, or in another hole with other partners.
   The TypeScript report never shows a rename as a hole: there, such a hole means that one copy uses one name where
   another uses two.

4. **Judge each candidate.** Extract only if all hold:
   - The holes play one nameable role each (a predicate, an update, a key). A hole at the root of the pattern that
     holds different functions, such as `+` and `max` around two distances, can mean two jobs: name each member's
     job before you extract.
   - You can name the abstraction in words a reader would recognize (`swap-when!`, `retrying`, `paginate`), and its
     docstring is one sentence.
   - The instances would change together if the shared part changed.
   - The extraction removes syntax nodes overall, counting the new definition.

   Otherwise record why not. Coincidental similarity is a valid reason. Copies that have DIVERGED (a fix applied to
   one copy only) are not duplicates: merging them changes behavior. Record the divergence and propose it; do not
   extract over it.

5. **Extract and prove it.** Write the abstraction, rewrite every instance, and rerun the tests or contract
   evidence. Report nodes before and after. For TypeScript, `node <this skill>/assets/ts/nodes.mjs --base <rev> src/`
   lists each changed file's nodes at the revision and now; it has no Clojure counterpart.

6. **Record decisions.** Append each judged candidate to `.agent-records/abstractions.edn` (at the root of the main
   checkout, excluded from git) as `{:pattern ... :decision :extract|:keep :why
   ...}`, or for a step-2 candidate `{:job ... :instances [...] :differences [...] :decision :propose|:keep :why
   ...}`, so the next review does not relitigate it.

## Reporting

For each extraction: the name, the pattern with holes, the instances replaced, and the size change in syntax nodes
(lines are too coarse for small refactors). For each step-2 candidate: the job in one sentence, the instances, each
difference with the behavior proposed for C, and C's contract in a few lines. For each rejection: one line of why.
