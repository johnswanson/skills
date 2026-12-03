# Moves

## Category 1: safe anywhere

- **Name the domain before restructuring it.** Introduce accessor functions in a domain namespace for raw keyword
  lookups on entities. A single-key accessor equals the keyword lookup on maps, records, nil and non-maps. For
  example, `(:region c)` becomes `(cust/region c)`, with `region` in a new namespace `billing.customer`.
- **An accessor is the first operation of an entity, not the last.** When callers compare an accessor's result with
  constants (`(= :backordered (line-status l))`), they still know the entity's values. Replace the accessor and the
  comparison with an operation that answers the caller's question (`(backordered-lines order)`), and define the entity
  (SKILL.md, "Defining an entity").
- **Introduce vocabulary even if you may not use it.** An accessor names what a thing is, creates an optional seam,
  and exposes inconsistent modeling when the same concept later turns up obtained another way.
- **Give each entity its own vocabulary namespace when you first meet it.** Exclude a clashing `clojure.core` var
  with `:refer-clojure` rather than avoid the domain word. For example, `billing.customer` defines `name`.
- **Predicates are accessors too.** Name a lookup used as a condition as a `?` predicate. Coerce its result to
  boolean only when every call site uses the result for truthiness.
- **Name literal domain values:** magic keywords and constants become named values in a vocabulary namespace. For
  example, `:eu` becomes `regions/EU`.
- **Rename locals to domain names** while building vocabulary. A rename is safe only when it is capture-free.
- **Extract a coherent chunk, effects and all, into a named function.** Name it for what it does, effects included.
  Its parameters are exactly its free variables (`tools.md` has the checks to make by hand).
- **Known idiom equivalences may ride along** with a move, when each is a law that holds in general. For example,
  `(if-let [x e] x y)` becomes `(or e y)`.
- **Split a shadowed rebinding into distinct names** when the earlier binding is not used after the rebinding. For
  example, `amt` bound twice becomes `subtotal`, then `discounted`.
- **Keep an orchestrating function at one level of abstraction.** Extract formatting and other detail out of it,
  even when trivially simple, so it reads as a sequence of domain steps.
- **Move a form into the namespace it belongs to** once vocabulary namespaces exist, with clj-surgeon's
  `--into-existing` (see `tools.md`).

## Category 2: safe in this context

- **An extracted function states its contract.** Inputs outside the contract are bugs in the caller, not cases to
  preserve. Decide what the function promises when you extract it; which inputs fall outside is a judgment for the
  domain. For example, one extraction put a nil amount outside `apply-discount`'s contract.
- **The unit test is the record of the proof.** With the move, write a test that pins whatever made the
  context-dependent move safe, covering current behavior and boundary values. When the move changes nothing a test
  can observe, such as adding a require that another namespace happened to load first, state the proof in the commit
  body instead (the namespace now loads alone: `clojure -M -e "(require 'the.ns)"`).
- **Reordering evaluation depends on context.** Swapping `and`/`or` operands, or hoisting a test, needs proof that
  the newly early expression is pure and cannot throw on the values that reach it.
- **A filter can move into the function it guards** as a nil return plus `keep` or `filter some?`, when the
  function never returns nil for kept elements.
- **Separate policy from mechanism.** Put the "how" in its own function, which can be private; the public function
  holds the "whether". The docstrings say which is which.

## Category 3: behavior changes, proposed and not made

- **Laziness at a boundary.** A lazy sequence holds deferred work that can throw or cause effects later, in a context
  that does not expect it. Realizing the sequence eagerly is a pure refactoring only when it was fully realized
  anyway before any other observable effect. Otherwise realizing it moves where errors and effects happen: possibly
  the better design, but a behavior change. Laziness is a good tool when it is used for a reason: decide each case,
  and neither remove nor keep laziness by rule.
- **A collection's type crossing a boundary.** `conj` adds at different ends, `pr-str` prints differently, and
  `vector?` and `seq?` answer differently.
- **Keys crossing a boundary.** Prefer namespaced keywords where they fit the domain, and always for keywords that
  never leave a namespace or algorithm. Changing a key that crosses a boundary means updating every consumer.
- **Concurrency and effects.** Moving I/O into or out of `swap!`, changing which operations write, and changing what
  a cache holds are behavior changes. Never put side effects in a function passed to `swap!` or to anything else
  that may retry the function.
- **Removing a throw.** A change that only turns failures into successes cannot affect a caller that succeeds today,
  but a caller can rely on the failure. Propose it with what relied on the failure, if anything.

## Clojure hazards

These are the places where a law that holds for pure code fails silently. Check them before classifying a move as
category 1.

- **Laziness and dynamic scope.** A lazy sequence carried across `binding`, `with-open` or a transaction boundary
  changes when its effects happen, or whether they do.
- **Side effects inside lazy sequences** make realization timing part of behavior. A move that changes how or when a
  sequence is realized must keep when the effects fire.
- **Macros.** Code inside a macro call is not necessarily evaluated as written. Do not transform macro arguments
  unless the macro is known.
- **Hidden impurity.** Atoms, refs, agents and I/O inside functions that look pure. Classify each function's effects
  before applying algebraic moves to it. Flag global and ambient state (atoms, dynamic vars) as soon as you see it.
- **Runtime dispatch.** `resolve`, `requiring-resolve`, `eval`, multimethods and protocol extensions can call code
  that looks unused, and can make a rename unsafe.
- **Data shapes.** An array map becomes a hash map past 8 entries and loses insertion order. `seq`, `empty?` and
  `nil?` are not interchangeable under nil punning. Keywords used as functions defeat reference search.
- **Auto-resolved keywords.** `::k` names the namespace it is read in; moving its form changes its meaning.

## TypeScript hazards

Check these before classifying a TypeScript or JavaScript move as category 1.

- **Narrowing ends at a function boundary.** A check such as `task.refs.status === "known"` narrows
  `task.refs` only in the code that follows it, and not inside a callback or an extracted function. Pass the
  narrowed value as a parameter of its narrow type (`refs: UnitKey[]`), or bind it to a `const` before a callback
  uses it. A cast that "fixes" the lost narrowing hides a real error; tsc proves the parameter version.
- **Typing comes before extracting.** A closure that several blocks call needs a named type before those blocks can
  become functions that take it.
- **Emission order through a shared accumulator is behavior.** Code that pushes into one array or calls one
  `report` function makes loop order observable, as effect order is in Clojure. Splitting one loop into two reorders
  the output: a category 3 change.
- **Getters and proxies make property access impure.** `a.b` can run code, throw, or return a new object each time.
  Hoisting, inlining or repeating a property read is safe only for plain data properties.
- **`??` is not `||`.** `x ?? d` replaces only `null` and `undefined`; `x || d` also replaces `0`, `""`, `false` and
  `NaN`. The same holds for `?.` against `&&`. Swap them only where the value's type rules out the falsy values.
- **`await` is a boundary.** Code after an `await` runs in a later turn, after other code may have run. Moving a
  statement across an `await`, turning sequential awaits into `Promise.all`, or dropping an `async` changes
  interleaving, error timing (a sync throw becomes a rejected promise) and the return type.
- **In-place methods.** `sort`, `reverse`, `splice`, `fill` and `copyWithin` change their receiver and return it.
  Replacing one with `toSorted` or a copy, or the reverse, changes what other holders of the array see. `sort` without
  a comparator compares strings: `[10, 9].sort()` is `[10, 9]`.
- **Object key order is observable.** `Object.keys`, `JSON.stringify` and `for...in` list integer-like keys first in
  ascending order, then the other keys in insertion order. Building an object in a different order, or spreading in a
  different order, changes the output and which duplicate key wins.
- **`this` in an extracted method.** An extracted function or a method passed as a callback loses its receiver:
  `arr.map(this.f)` calls `f` with `this` undefined. Pass the receiver, bind it, or use an arrow function.
- **Imports run code.** A module's top level runs once, at its first import, in import order. Moving a declaration to
  another module, removing an import that looks unused, or reordering imports can change when (and whether) that
  code runs. `organize-imports` removes and sorts imports: check the removed ones for side effects.
- **A move between modules changes when top-level code runs.** A moved top-level initializer (`const RULES =
  build()`) now runs when the target module loads, and the source's importers now load the target and everything it
  imports. The move can also create an import cycle: the target imports a name left in the source while the source
  imports the moved one. In a cycle, code that runs while the modules load can read a binding of the other module
  before it is initialized, and throw a `ReferenceError`. tsc reports neither. Before the move, read the moved
  initializers and the top levels of both modules for effects (I/O, registration, writes to shared state) and for
  reads of the other module. After the move, check that neither module imports the other in return, directly or
  through others. For example, one such move was safe only because no module on the import chain had a top-level
  effect beyond loading one library.
- **Type-only imports.** `import type { X }` always vanishes at compile time. Under `verbatimModuleSyntax`, a plain
  `import { X }` stays even when `X` is used only as a type, so the module still runs. Converting one form into the
  other is a behavior change when the module has effects.
- **`==`, `typeof` and truthiness.** `x == null` is true for `undefined` too; `if (x)` is false for `0` and `""`.
  Rewriting a condition between these forms is safe only where the type excludes the values on which they differ.
- **Hidden state.** Module-level `let` variables, caches in closures, and singletons make a function that looks pure
  depend on the calls before it. Classify each function's effects before applying algebraic moves to it.

## Documentation and style

- **Docstrings record current understanding, and nothing checks them.** Be as precise as the code supports. Mark
  what you inferred rather than read (units, intent) as a hypothesis. Boundary conditions belong in tests. When a
  precise docstring shows the code may not do what was intended, record a question for your superior.
- **Destructure an options map in the parameter list,** so the signature documents its keys and an editor shows
  them: `[db rates customer items {:keys [currency coupon] :as opts}]`. This is category 1 when the body reads only
  those keys; keep `:as opts` when the map is passed on.
- **Keep the original parameter name visible when destructuring** (`{:as _opts :keys [debug]}`): IDEs show
  signatures.
- **A destructured key may stay as documentation when unused**, by project style. Mark it with the explicit
  `{_debug :debug}` form where linting expects it; `{:keys [_debug]}` looks up `:_debug` instead.
- **Cleanup may ride along with a move.** The result must be improved, not necessarily perfect.
- **Note possible future moves without making them.**
