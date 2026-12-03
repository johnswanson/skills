# Removing duplication

Remove duplication with the same moves, gate and record as the rest of the run. A run that names everything but
leaves three copies of the same algorithm has stopped early.

Start after the naming moves. Renamed locals stop showing up as differences, so the real variation is easier to see.

## 1. Find it mechanically

Do not look for duplication by eye: copies that differ only in the functions they call look different when read.
Run the `abstraction-discovery` skill's tools from that skill's folder:

```bash
bb --classpath <abstraction-discovery>/assets -m design.antiunify src/       # same skeleton, different details
bb --classpath <abstraction-discovery>/assets -m design.discriminators src/  # one value tested in many places
```

Each anti-unification candidate is a pattern with holes: the parts the copies share, and a hole where they differ.
A hole in call position is a function the shared version would take as an argument. Each discriminator candidate is
one value (such as `(:category item)`) tested in several definitions: callers reaching into a representation. What a
discriminator candidate proposes is operations on the thing that holds the value, named for what callers mean
(`(services? item)`, `(backordered-lines order)`, not a getter per key such as `(item-category item)`), with one
dispatch point or one table of variants behind them where behavior varies by value. Several families of values on one
key are one idiom repeated, as `abstraction-discovery` says. A family tested across namespaces is an entity to define
(SKILL.md, "Defining an entity"). If `abstraction-discovery` is not installed, read for duplication instead, and say
so in the report.

`abstraction-discovery` has the same tools for TypeScript and JavaScript, in `assets/ts/`. Run them at the project
root, and write the reports outside the worktree: the gate refuses untracked files.

```bash
node <abstraction-discovery>/assets/ts/antiunify.mjs src/ > ../au.txt                # functions and methods
node <abstraction-discovery>/assets/ts/antiunify.mjs --subtrees src/ > ../au-sub.txt # statements and expressions too
node <abstraction-discovery>/assets/ts/discriminators.mjs src/ > ../disc.txt         # one value tested in many places
```

The reports read as the Clojure tools' do: sets of exact copies first, then groups and pairs, each a pattern with its
holes. Local names match one to one, so copies that differ only in local names are exact. `--subtrees` finds copies
inside functions that differ as a whole. The report can rank the rows of a table of variants high, such as an array
of objects with the same keys; such rows need not be duplication.

When the anti-unifier cannot run (it needs the TypeScript compiler API, which TypeScript 7 lacks), run jscpd, then
read:

```bash
npx jscpd@4 --min-tokens 12 --min-lines 1 --reporters console src/
```

jscpd finds token clones: runs of the same tokens, identifiers included. It does not find copies that differ in the
functions they call or the names they use, which is what anti-unification finds, and it does not find discriminators.
Its default threshold is 50 tokens, and a copied expression can be shorter than that: on one 545-line TypeScript
file, jscpd found nothing at the default, and at 12 tokens it found two of three copies of a document filter and
missed two copies of a display-name expression. Treat its output as a starting list, and read each function the run
touches for the rest.

## 2. Judge each candidate

Remove a duplication when the copies are the same algorithm with different details: they would change together if
the shared part changed. Copies that have diverged (a fix applied to one copy only, a branch the others lack, a
discount one copy skips) are still the same algorithm; the divergence is one more detail. For example, three document
builders that differ in how lines are priced, in what the discount is computed on, and in the sign are one algorithm
with three details.

- **Unify them with the divergence as a parameter.** The shared version takes the differing part as an argument (a
  function, a flag, a value), and each call passes what its copy did. Behavior is unchanged, so this is a category 1
  move, and the divergence becomes visible: a named argument instead of a difference buried in two copies.
- **Ask your superior whether each divergence is intended,** naming the parameter. Making the copies agree (picking one
  copy's behavior for all) is a behavior change: a proposal (category 3), never part of the unification.

Leave copies apart only when they share less than their differences: when the shared version would need more
parameters than it saves code, or no reader could name what it does.

## 3. Make the copies identical, one move at a time

Bring the copies together with category 1 moves until their text is the same apart from the holes. Each move is its
own commit:

- rename locals so the copies use the same names;
- reorder independent bindings so the copies have the same order;
- extract the part that varies, divergences included, into a local or a function argument, so the rest is
  identical;
- swap an idiom for its equivalent where the copies use different ones.

A step that would make two copies agree on behavior they do not share now is not a move. Turn that difference into
a parameter instead (step 2).

## 4. Extract once, then replace each copy

Extract the shared version from one copy (its holes become parameters). Then replace each other copy with a call to
it: one move per copy, or one batch of that same move across all copies. Name the shared function for what it does,
and say in its docstring what each parameter varies.

```
Category 1: rename locals in invoice-totals to match credit-note-totals (by hand)
Category 1: extract totals from invoice-totals (by hand)
Category 1: replace credit-note-totals and proforma-totals with calls to totals (by hand)
```

## 5. Report

List the duplications removed (the shared function and the copies it replaced), the candidates judged not to be
duplicates and why, and the divergences proposed to your superior.
