# Tools

Use the first tool in this table that has the operation, and make the move by hand when none does. TypeScript has
its own table below.

| Move | How |
|---|---|
| Rename a var or namespace | `clojure-lsp rename --from ns/old --to ns/new --project-root .`, or clj-surgeon `rename-ns!` |
| Move top-level forms to a new namespace | clj-surgeon `extract!` |
| Move top-level forms into an existing namespace | clj-surgeon `extract! --into-existing` with one anchor |
| Reorder forms in a file | clj-surgeon `mv` |
| Remove unneeded `declare` forms | clj-surgeon `fix-declares!` |
| Clean a namespace form | `clojure-lsp clean-ns --project-root .` |
| Rename a local; extract, inline, thread or unwind within a file | by hand |
| An idiom swap, a docstring, a tool that refuses | by hand |

By hand, check what a tool would have checked:

- **A local rename** must not capture: the new name must not already be bound where the local is used, nor shadow a
  var the body calls.
- **An extracted function** takes exactly its free variables as parameters; clj-kondo's unresolved-symbol warning
  names any you missed, and its unused-binding warning names any you passed in vain.
- **An inlined symbol** must be pure, or used exactly once with no effect between its binding and its use.

## TypeScript and JavaScript

`scripts/ts-refactor.mjs` in this skill's folder drives the TypeScript language service, which has the operations an
editor offers, from a shell, with the project's own `tsconfig.json` and compiler. Run it from the project root;
`--dry-run` prints the edited files instead of writing them.

| Move | How |
|---|---|
| Rename a declaration (function, class, type, const, method, property) | `ts-refactor.mjs rename FILE LINE:COL NEW-NAME` |
| Extract a function or constant | `ts-refactor.mjs refactors FILE L:C-L:C` lists the actions; `ts-refactor.mjs apply FILE L:C-L:C function_scope_1 --name NEW-NAME` (or `constant_scope_0`, ...) |
| Inline a variable | `ts-refactor.mjs apply FILE L:C "Inline variable"` |
| Move top-level declarations to another file | `ts-refactor.mjs apply FILE L:C-L:C "Move to file" --to TARGET`, or `"Move to a new file"` |
| Organize imports | `ts-refactor.mjs organize-imports FILE` |
| Extract a loop body that holds `continue` | by hand, below |
| Rename a local; extract within a function by reasoning; an idiom swap | by hand |

Positions count from 1. The edits use the file's indentation and are otherwise unformatted: run the project's
formatter on the changed files before the gate (`oxfmt FILE`, `prettier --write FILE`).

The script puts a function extracted to module scope directly after the top-level statement that calls it. The
function gets typed parameters and the return type the checker infers. The script declares no return type, and prints
a warning instead, when:

- the type contains `any`: declare the type the function returns, or the `any` spreads to every caller;
- the type names a type the file does not import: declare it by hand, and add the `import type`;
- declaring it adds a type error: declare it by hand.

The script imports a type that the extracted function's parameters need with `import type`, also in a project without
`verbatimModuleSyntax`. The script adds no `readonly`: mark parameters `readonly` by hand where the project's style
asks for it, and let tsc prove the function does not change them.

The language service offers no extraction of a range that holds `continue` or `break` aimed at a loop outside the
range. Extract a loop body that holds `continue` by hand: the body becomes a function that returns `null` where the
body used `continue`, and its result otherwise; the loop calls the function and skips a `null`.

```typescript
for (const t of tasks) {               // before
  const refs = refsOf(t);
  if (refs === null) continue;
  out.push(check(t, refs));
}

for (const t of tasks) {               // after
  const tested = testedTask(t);
  if (tested !== null) out.push(tested);
}

function testedTask(t: Task): Result | null {
  const refs = refsOf(t);
  if (refs === null) return null;
  return check(t, refs);
}
```

The body must have no other exit that a function would change (`break`, a `return` from the enclosing function, a
`yield`), and `null` must not be a result the body can produce otherwise; use `undefined` or a flag when it can. With
an `await` in the body, the function is `async` and the loop awaits it.

After a move to another file, the script corrects what the language service gets wrong in the imports (an import of
the file itself, swapped `type` markers, `"node:fs"` for `"fs"`), then organizes the imports of every file the move
changed.
Organizing also sorts the imports already there and removes unused ones, and removing an import can change whether a
module's top level runs (`moves.md`, "TypeScript hazards"). Read the import lines of each changed file before the
gate.

By hand, check what a tool would have checked:

- **A local rename** must not capture: the new name must not be bound in an inner scope where the local is used, nor
  shadow an import or a global the body uses.
- **An extracted function** takes exactly its free variables. tsc's "Cannot find name" names any you missed;
  eslint's `no-unused-vars` names any you passed in vain.
- **A narrowed value** does not stay narrowed inside the extracted function. Pass the narrowed value as a parameter of
  the narrow type, not its parent object (`moves.md`, "TypeScript hazards").
- **An inlined variable** must be pure, or used exactly once with no effect between its binding and its use.
- **An exported name** may be imported by code outside the project (a published package, a script). The language
  service renames only what the project's `tsconfig.json` includes.

## clojure-lsp

clojure-lsp needs a classpath. In a project without the Clojure CLI, set one in `.lsp/config.edn`, for example
`{:project-specs [{:project-path "bb.edn" :classpath-cmd ["echo" "src:test"]}]}`.

## clj-surgeon

Every write has a dry-run twin without the `!`; run it first and read every reported consequence. Arguments take
either style: `--file x` or `:file x`.

```bash
# inspect
clj-surgeon ls --file src/billing/invoice.clj
clj-surgeon deps --file src/billing/invoice.clj --form process
clj-surgeon ls-extract --file src/billing/invoice.clj --form deliver-invoice!   # the set to move together

# move into a new namespace
clj-surgeon extract! --file src/billing/invoice.clj --forms '[deliver-invoice!]' \
  --to src/billing/delivery.clj --receipt-out /tmp/move.edn

# move into an existing namespace
clj-surgeon extract! --file src/billing/invoice.clj --forms '[has-email?]' \
  --to src/billing/customer.clj --into-existing --below email --receipt-out /tmp/move.edn

clj-surgeon undo-extract! --receipt /tmp/move.edn
```

A move into an existing namespace names exactly one anchor: `--above FORM`, `--below FORM`, `--at-start` or
`--at-end`. It merges requires, rewrites qualifiers to the target's aliases, makes moved private forms the source
still calls public, adds a `:refer` to the source, removes requires only the moved forms used, and restores both
files on a new clj-kondo error. It refuses, before writing:

- an anchor it does not know: declare a custom defining macro under `:aliases` in `.clj-surgeon.edn`, or use
  `--at-start` or `--at-end`;
- an ambiguous anchor: use a typed one, such as `'defmethod render :card'`;
- a name the target already defines, or a symbol that would mean something else in the target;
- a moved form that calls one left behind: move the suggested set together;
- an alias conflict or a circular require.

Callers in other files are reported under `:callers-to-review` and `:quoted-var-references`, not rewritten. Fix them
in the same move, before the gate runs.

Install clj-surgeon before use: when it is run from source, operations that use clj-kondo (`ls` among them) fail
with "Forward-reference analyzer authority is unavailable". From a clone of galdre/clj-surgeon, which is a fork of
https://github.com/realgenekim/clj-surgeon:

```bash
make install-cli install-clj-kondo-admission
```

`--into-existing` is on the fork's `main`; check with `clj-surgeon extract --help`.

## Linting a move's whole reach

clj-kondo reports cross-namespace problems, such as a call to a private var, only when it lints both namespaces
together. Lint `src` and `test` as a whole after every move, not only the changed files. In TypeScript, run `tsc
--noEmit` on the whole project for the same reason: an edit in one file breaks a caller in another.
