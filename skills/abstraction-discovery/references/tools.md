# The tools: how they read code, what their reports mean, what they cost

## What the tools read

antiunify compares `defn`, `defmacro`, and `defmethod` bodies, each arity of each, and methods of records, types, and
`reify`. It also reads a project's own defining macros: a head named `defn`, `defn-`, `defmacro`, or `defmethod` in
any namespace (a schema library's `defn`), and any other head named `def...` whose form has an argument vector
followed by a body (a web framework's endpoint macro). antiunify, footprint, and namesakes take `--def-macros` and
`--not-defs`.

Babashka and the JVM expand syntax-quote and `#(...)` differently, so macro bodies and anonymous functions can pair
a little differently under each, and the discriminator search can list a subject under one that it does not list
under the other.

## antiunify's report

- **Exact copies.** Three or more sets of copies between the same files are one entry: a file copied whole.
- **Groups.** A member is one definition or a set of exact copies of it, joined by `=`. A member joins a group only
  if the group's pattern, with that member added, keeps 80% of the shared nodes that it had.
- **Pairs.** Every pair that is not inside one group is listed as a pair: one between two groups, one from a group
  to a definition that did not fit, one that matched only through a context.
- **Links.** A group's "related" line names the pairs from its members and the groups at the other ends of those
  pairs. A pair names the group that each side is in, and each side's other exact copies. Where following those
  links reaches more entries, a "family" line lists them all.
- **Contexts.** A context is the call around a wrapped copy, at any depth. It can be a guard or binding
  (`(and (seq xs) ...)`, `(let [...] ...)`) or any other call (`(log/with-context ctx (process x))` pairs with
  `(process x)`), and a symbol argument can match a leaf (`(str s)` with `s`). `--no-contexts` leaves only guards
  and bindings as contexts.

## `--subtrees`

Each unit (a subtree, or a whole body) is named by its file, line, and definition. The Clojure tool adds a subtree's
path in the body (`[5 1 2]`), and the TypeScript tool adds the kind of the unit's node (`> IfStatement`). Under
`--subtrees`, a copy inside a wrapper is found only as a unit of its own, so a wrapped copy of fewer than 15 nodes
is not found (2% of the pairs on the corpora under "Cost"); a run over whole bodies finds wrapped copies from 10
shared nodes. A `--subtrees` run costs about three to eight times a run over whole bodies; under Babashka, it takes
about six times as long as on the JVM.

## The discriminator search

Several families of values on one key, such as `:status` of orders, of shipments, and of users, are not noise,
although the things that have the key are unrelated. They are one idiom repeated (a thing that has a status), each
with an undeclared set of values, unchecked tests, and repeated defaults. The candidate is then a shared contract
for the idiom, such as declared variant families with checked dispatch, as well as a dispatch point per family. A
namespace testing its own data is fine. Beside each definition, the report shows the values that the definition
tests when they are not all of the family's.

Entity declarations are described in legacy-refactoring's `references/entities.md`. For a leak that the search lists
with them, such as `(= :backordered (order/line-status line))` in a namespace that builds a report, the candidate is
an operation that answers the caller's question, such as `(backordered-lines order)`.

## footprint

Definitions connected through footprint's top pairs are one entry, a family with its members: siblings that share
one library (three linters of unresolved names). The other entries are pairs, such as two HTTP fetchers that do one
job twice.

## Cost

antiunify's cost grows with the number of pairs of similar definitions and with their size: many similar bodies, and
large ones, cost the most. Measured on one thread, in seconds:

| Corpus | Bodies | Mean size (nodes) | Pairs anti-unified | antiunify JVM / bb | `--subtrees` JVM |
|---|---|---|---|---|---|
| Four libraries | 2,172 | 45 | 35,000 | 3 / 10 | 9 |
| The same, with the libraries they vendor | 4,293 | 39 | 114,000 | 6 / 29 | 23 |
| An application with many similar, large bodies | 2,613 | 89 | 95,000 | 12 / 43 | 100 |
| A large application with defining macros of its own | 22,140 | not measured | not measured | 88 / not measured | 244 |

footprint and the discriminator search take about a second on each corpus, and up to 4 s on the largest; namesakes
takes about a second, and 25 s on the largest (18,000 definitions).

The output is the same at any parallelism. On the largest corpus, with 15 threads, `--subtrees` took 33 s and whole
bodies 15 s.

## TypeScript and JavaScript

The tools in `assets/ts/` run on Node. They load the `typescript` package of the project at `--root DIR` (by default
the current folder), or else the global one: install the project's dependencies first. They need the TypeScript
compiler API, which TypeScript 7 lacks.

**What they read.** A body is a function declaration, a method, a constructor, an accessor, or a function bound to a
name (a variable, a property, a class field, an assignment). An anonymous function passed to a call is a body when no
named body holds it, and is named by its call (`test("parses")`). Only the body is compared, not the parameters.
`{ price }` names a key as well as a variable, so it is never read as a local.

**Test files** (`.test.`, `.spec.`, `__tests__/`) are skipped unless `--tests` is given. antiunify's `--only-tests`
reads only them. `nodes.mjs` always counts them, and totals them apart from the source files; without `--base`, it
prints the nodes of each file.

**What differs from the Clojure tools:**

- antiunify has no contexts: a copy inside a guard is found by `--subtrees`, never marked "one copy is wrapped". The
  minimum for whole bodies is 15 shared nodes, as for subtrees (`--min N` sets both): an operator and a property
  name are nodes, so a line of TypeScript holds more nodes than a line of Clojure.
- discriminators reads `===`, `==`, `!==`, and `!=` against a literal or a member of a capitalized object
  (`Kind.Card`), `switch` cases, and `[...].includes(x)`. `typeof` tests are left out. A subject is `.status` for a
  property however it is reached, `kindOf()` for a call of a named function with at most one argument, `.getKind()`
  for a method called with no argument, and the name itself for a bare name. Any other expression is its own text,
  cut at 60 characters. A definition is the outermost named function around the test. A family is "across files"
  unless its files are in one folder, or in a folder and its parent. There are no entity declarations. A `switch` on
  the `.kind` of a discriminated union, in the module that defines the union, is the dispatch point; the finding is
  the same tests in other modules.
- namesakes reads top-level functions, not methods.
- footprint keys are property names, short string literals, and the project names that a body refers to through
  relative imports or its file's own top-level names, types included. Packages and globals are left out.
- The TypeScript tools run on one thread, and take no `--parallelism`, `--def-macros`, or `--not-defs`.

**Cost.** On a TypeScript CLI and its client, 492 source files with 1,706 bodies: antiunify 1 s, `--subtrees` 4 s
(6,400 subtrees, 350 MB), `--only-tests --min 25` 3.5 s over 170 test files, each other tool under 1 s.
