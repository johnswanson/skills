# Entities

Terms:

- **Entity:** a kind of value that one part of the code makes and defines, such as an order and its lines.
- **Owner:** the namespaces that define the entity's representation: its keys and what they hold.
- **Operation:** a public function of the owner that answers a question a caller asks, such as
  `(backordered-lines order)`.
- **Outside use:** a read or write of the entity's keys by code outside the owner, such as `(:status line)` in the
  shipping code.

Only the owner touches an entity's keys; every other namespace uses its operations. A map gives no such boundary:
every namespace can read every key, and no import shows it. The entity check makes the boundary visible. It runs the
project's code during the oracle's replay and lists every outside use, by namespace, top-level definition and key.

## The declaration

Each entity has one file, `design/entities/<name>.clj` in the project. The file's last form is the declaration map.
The check evaluates the file, so quote the symbols.

```clojure
(ns design.entities.order
  (:require [clojure.test.check.generators :as gen]
            [shop.order :as order]))

{:entity     :shop/order
 :owner      '#{shop.order shop.pricing}
 :edges      '#{shop.persist shop.order-test}
 :helpers    '#{shop.util}
 :sources    '#{shop.order-cache/lookup shop.persist/load-order}
 :utilities  '#{shop.order/round-cents}
 :indexes    #{:lines-by-no}
 :operations '[place reprice backordered-lines line-at backordered? total]
 :open-keys  {:id "invoices and shipments refer to an order by id"}
 :values     (gen/fmap order/place gen-cart)
 :invariants {:total-is-sum (fn [o] (= (order/total o) (reduce + (map :amount (:lines o)))))
              :lines-priced (fn [o] (every? #(pos? (:amount %)) (:lines o)))}}
```

| Key | What it is |
|---|---|
| `:entity` | A keyword that names the entity. |
| `:owner` | The namespaces that may read and write the keys. Their public functions make and answer for the values. |
| `:edges` | Namespaces that may also read the keys: saving and loading, the owner's tests. `oracle.spec` is always one. |
| `:helpers` | Generic namespaces that read keys for their caller (`(util/fetch m k)`). The check skips them to find the real caller. |
| `:sources` | Optional: functions outside the owner that return values of the entity, such as a cache lookup or a loader. |
| `:utilities` | Optional: owner functions whose results are not the entity, such as a random-number helper or a geometry helper. Their results are not tracked, except the caller's tracked values that come back in them (a shuffle of the order's lines). |
| `:indexes` | Optional: keys whose value is an index, a map from ids to values, when the ids are keywords (`:line-7`). Every read of such a map counts once per definition as `<lookup>`, whatever the id. |
| `:operations` | The owner's functions that callers use. |
| `:open-keys` | Keys that callers may read, each with the reason it is part of what the entity is. |
| `:values` | A generator of values, made by the real code. |
| `:of-case` | Optional: `(fn [oracle-case] value)`, the value one oracle case makes. |
| `:invariants` | Properties every value has, by name. |
| `:models` | Optional: a short, obviously correct version of a query whose meaning is not obvious. |
| `:keys` | Optional: keys of the entity that the run may not see, for the static pass. |
| `:source-paths` | Optional: where the static pass reads the source. The default is `["src"]`. |

The entity check reads `:owner`, `:edges`, `:helpers`, `:sources`, `:utilities`, `:indexes`, `:open-keys`, `:keys`
and `:source-paths`.

**The owner.** Put in the owner every namespace that builds or changes the representation, not only the one with
the entity's name. Code that the owner calls on values it has not returned yet, such as a scorer that rates
candidate orders before one is accepted, need not be in the owner. During the owner's call, such code gets plain
values ("The entity check", below), and its reads do not count. Its reads on values that it gets from outside the
owner do count. An owner can have several entry points that make values (`place`, `reprice`). The check wraps every
public function of every owner namespace, so each entry point makes tracked values.

An edge or an open key is a decision that shows in review: each is a line in the declaration, and an open key needs
its reason. Do not open a key to make the count go down. Open it when callers need it for what the entity is, such
as an id that other data refers to.

## The entity check

The check is `scripts/entity.clj` in this skill's folder. `oracle.sh replay` runs it in the same JVM as the replay,
on the same cases, once `refactor entity` ("The ratchet", below) has switched it on.

How the check sees a use:

1. For the length of the replay, each public function of the owner and each function in `:sources` is redefined.
   Called from outside the owner, a redefined function unwraps its arguments, calls the original function, and wraps
   a map that the original returns in a tracked map. An argument that comes back unchanged (the same object) is
   returned as it was passed, so an owner function that hands back the caller's own map does not make that map the
   entity's. A utility's result is not wrapped.
2. A tracked map behaves as the plain map. On each read or write from outside the owner, it records the key and the
   caller. The caller is the first stack frame that is not in `clojure.*`, in the tool, or in a helper namespace.
3. Maps read from a tracked map are tracked too: a line in the order's vector of lines, the elements of a lazy
   sequence as it is realized.
4. Code inside the owner runs on plain maps, and its reads never count.

**Inside the owner.** Code runs inside the owner when a frame of an owner namespace is on the stack of its thread:
the first frame of the read, or any frame below it while a call into the owner is open. The rule holds on every
thread, not only on the thread that called the owner. A task that the owner gives to an `ExecutorService`, a
`future` or a plain `Thread` has the owner's function at the bottom of the worker's stack. Inside the owner, a
redefined function runs plain, and a read is not recorded.

**Hash and equality.** A tracked map has the hash and the equality of the plain map, for Java (`hashCode`,
`equals`) and for Clojure (`hash`, `=`), in both directions and inside vectors, sets and maps. So a tracked value
works as a key, or as part of a key, in a `HashMap`, a `ConcurrentHashMap` (`computeIfAbsent`) or a Clojure map,
and finds the entry stored under its plain copy.

**Index maps.** A map from ids to values, such as an order's lines by line number or a grid of cells by `[i j]`, is
read with keys that are data, not field names. A key that is not a keyword or a symbol counts as the key `<lookup>`,
once per definition, whatever the id: `(get (:lines-by-no order) n)` is one use of `:lines-by-no` and one of
`<lookup>`. A value found by a lookup is labelled with the index in brackets, `on [:lines-by-no]`. When the ids are
keywords, the check cannot tell them from field names: declare the index's key in `:indexes`. The report helps find
such an index. A read with a literal key, `(:status line)`, sees one key at its call site; a read whose key is
computed at run time, `(get lines-by-no n)`, sees many at its call site. So when one call site outside the owner (two
reads on one line, such as destructuring, are two sites) reads a map with 3 or more different keyword keys, the
report notes the map's key and the line, as a candidate to declare. A wide record read with literal keys at many
lines gets no note, however many keys it has.

What is not counted: reads made by an equality or hash comparison (`=`, `hash`, set membership, map keys), printing,
reads from an edge namespace, and reads of an open key. The report lists the last two apart. A whole-map operation
from outside the owner (`seq`, `keys`, `into`, `reduce-kv`, `transient`, `walk`) counts once as the key `*`.

A report, for example:

```
ENTITY :shop/order: 9 outside uses over 53 cases
  shop.ship/pick-list           reads    :lines   on place                 (53 calls, line 12)
  shop.ship/pick-list           reads    :status  on :lines                (435 calls, line 12)
  shop.invoice/summary          reads    :amount  on shop.order-cache/lookup (76 calls, line 30)
  ...
OPEN KEYS (not counted):
  shop.invoice/header           reads    :id      on place                 (53 calls, line 7)
EDGES (allowed, not counted):
  shop.persist/save-order       reads    :lines   on place                 (53 calls, line 4)
NOT EXERCISED (static, not checked):
  shop.ship/split               reads :status  line 40, in a function passed to order/lines-where
  shop.report/dump              reads :sku     line 5, never ran
RAN, NO TRACKED VALUE SEEN (static, not checked: a value may bypass tracking, or the map is not one of the entity's):
  shop.returns/restock          reads :sku     line 18
  shop.catalog/describe         reads :status  line 9
```

"on" says where the value came from: the owner function or the source that returned it, or the key it was read
under.

**Not exercised.** The check sees only the code that the cases run. A static pass reads the source and lists each
read of one of the entity's keys outside the owner that the run did not count, in a definition that never ran or in
a function passed to one of the owner's functions (the owner calls it with plain values). Such a read never counts
and never fails anything. For each one, add a case that reaches it, or read the code, and say which in the run's
record.

A read is near when its namespace requires an owner namespace directly, or when the run saw that namespace use the
entity; any other read is marked far. A namespace that reaches the owner only through others (an application's main
namespace, a module that requires a hub) is far until the run sees it use the entity. A far read can be a read of
another map with the same key names (a catalog item's `:status`). It can also be a read of the entity: a namespace
that receives the entity's values as arguments in code no case reaches, such as a debugging aid, needs no require.
The report sums far reads by namespace and definition, and the report file has each one: look at each namespace once.

The static pass finds `(:k x)`, `get`, `get-in`, `contains?`, `find`, `select-keys`, `assoc`, `update`, `dissoc` and
their `-in` forms, destructuring, and a keyword passed to `map`, `filter`, `sort-by` and similar.

**Values that bypass the wrapping.** A value that never passes through a redefined function is a plain map, and
reads of it are not recorded: an order taken from a cache that the owner filled, or saved to disk and read back.
Such reads show as zero uses. Two things catch them:

- `:sources` names the functions that hand out such values (the cache lookup, the loader). The check wraps them as
  it wraps the owner's functions, so their values are tracked. A source is not part of the owner: its own reads
  count.
- The static pass lists each read of one of the entity's keys in a definition that ran but recorded no tracked read
  of that key, under "ran, no tracked value seen". Such a read never counts and never fails anything. The list also
  holds reads on other maps that use the same key names (a catalog item's `:status`), and reads that ran only
  inside the owner's call. A read of a key on a map of the definition's own (a context map) is left out when the
  same definition had a counted use on a value found under that key, and the report says how many were. Read each
  entry. When the value can be the entity's, find where it came from, and add that function to `:sources`, or add a
  case that passes a tracked value.

**A cache that the owner fills.** A cache outside the owner, filled during the owner's call, holds plain values: a
later hit reads no tracked value, and the reads of the value the cache was computed from are not seen at all. Make
the count independent of the order of the cases: empty such caches at the start of the spec's `observe`. When the
cache holds values of the entity, also declare its lookup in `:sources`.

**When tracking changes behavior.** A tracked map is not a `PersistentArrayMap`, not a record, and has a class of
its own. Code that asks (`instance?`, `class`, `type`, `identical?` between a value and its copy) can behave
differently. The tracked run is an oracle replay, so such a change shows as a divergence. `oracle.sh` then replays
without tracking: if that passes, it prints `ENTITY-CHECK-BLIND` and the check counts nothing. Find the code that
tests the class, and move it into the owner, where values are plain.

**When the check itself fails.** An exception from the tool's own code, or one that names one of its functions, is a
fault of the tool, not of the code under test. The replay prints `ENTITY-CHECK-FAILED` and the stack trace, writes
the static rows, and exits 4; the gate refuses the move. Report it to the skill's author at https://github.com/galdre/skillz/issues. When `refactor entity`
refuses, it keeps the check's report in `$(git rev-parse --git-path refactor/entity-refused)`.

## The ratchet

The count of outside uses can only go down, one move at a time, until it is zero.

1. Write the declaration. Name each operation for a question a caller asks, from the call sites.
2. `scripts/refactor entity design/entities/<name>.clj` runs the gate's stored check with the entity check on, and
   records the number of outside uses as the baseline. It refuses when the check fails, or when tracking changes
   behavior.
3. Commit the declaration through the gate: `gated-commit.sh -p design/entities "test: declare <entity>"`.
4. Move one outside use behind an operation per commit. `refactor next` names the next use. After its checks pass,
   the gate reads the entity check's report: it refuses a move that raises the count, and a move under which tracking
   changes behavior. A commit that does not touch `src/`, such as a new recording or a change to the declaration,
   takes the new count as the baseline.
5. `refactor finish` runs the full replay, and refuses while any outside use remains. It lists the reads that no
   case reached and the reads that saw no tracked value. Say in the run's record how each was checked.

A use is counted by namespace, top-level definition and key, never by line, so an unrelated edit changes nothing.
The per-move count covers the cases the gate replays (for example `-f`, the fixed cases); `finish` counts over every
recorded case, so it can find uses that the per-move cases miss.

## Limits

- Plain maps only. A record or a sorted map that the owner returns is not tracked, and the report says so.
- The owner's multimethods, protocol functions and non-function vars (a `def` of a map) are not redefined, so values
  they return are not tracked.
- A call site compiled with direct linking does not go through the var, so it sees neither the redefinition nor the
  tracked values.
- A lazy sequence that the caller builds over tracked values is charged to the code that realizes it.
- Outside the owner: a task that code outside the owner gives to another thread, with no owner function at the
  bottom of the task, and a thread that the owner starts and that runs on after the owner's call returns.
- Inside the owner, so its reads do not count: a function from outside the owner that the owner calls, when it reads
  a tracked value that it holds in a closure or in shared state.
- The check runs over the oracle's cases, not over the project's tests.
- Stack walks cost time. While no call into the owner is open, each outside read costs about 6 µs and each call into
  the owner from outside under 1 µs, at any depth of stack. While a call into the owner is open on another thread,
  each walk goes to the bottom of the stack: up to 30 µs at a depth of 200 frames.

Not tested: `print-dup` round trips, and code that uses a tracked map as a Java collection (`.entrySet`, `.keySet`).
