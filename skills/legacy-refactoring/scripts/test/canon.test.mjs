// The canonical encoding keeps apart what a caller can tell apart.
// Run from scripts/, after `bun install` in test/: node --test test/*.test.mjs, or bun test test/.
import assert from "node:assert/strict";
import { test } from "node:test";

import { canonical, decode, encode, firstDifference } from "../canon.mjs";

class Point {
  constructor(x, y) {
    this.x = x;
    this.y = y;
  }
}
class Pair {
  constructor(x, y) {
    this.x = x;
    this.y = y;
  }
}

// Each pair: two values JSON.stringify cannot tell apart (or that differ only in what a caller sees).
const DISTINCT = [
  ["undefined value vs missing key", { a: undefined }, {}],
  ["undefined vs null", [undefined], [null]],
  ["-0 vs 0", -0, 0],
  ["NaN vs null", NaN, null],
  ["Infinity vs null", Infinity, null],
  ["Infinity vs -Infinity", Infinity, -Infinity],
  ["Map vs object", new Map([["a", 1]]), { a: 1 }],
  ["Set vs array", new Set([1, 2]), [1, 2]],
  ["Date vs its ISO string", new Date(0), new Date(0).toISOString()],
  ["BigInt vs number", 1n, 1],
  ["BigInt vs string", 1n, "1"],
  ["two classes with the same fields", new Point(1, 2), new Pair(1, 2)],
  ["class instance vs plain object", new Point(1, 2), { x: 1, y: 2 }],
  ["key order", { a: 1, b: 2 }, { b: 2, a: 1 }],
  ["Map insertion order", new Map([["a", 1], ["b", 2]]), new Map([["b", 2], ["a", 1]])],
  ["Set insertion order", new Set([1, 2]), new Set([2, 1])],
  ["hole vs undefined", [, 1], [undefined, 1]],
  ["error class", new TypeError("x"), new RangeError("x")],
  ["error own enumerable property", Object.assign(new Error("x"), { code: 1 }), Object.assign(new Error("x"), { code: 2 })],
  ["error vs instance", new Error("x"), new Point()],
  ["null-prototype object vs object", Object.assign(Object.create(null), { a: 1 }), { a: 1 }],
  ["a plain object holding a tag-like key", { $: "undefined" }, undefined],
];

test("values a caller can tell apart encode differently", () => {
  for (const [what, a, b] of DISTINCT) {
    assert.notEqual(canonical(a), canonical(b), what);
  }
});

test("the same value built twice encodes the same", () => {
  const build = () => ({ n: [1, -0, NaN, 2n], m: new Map([[{ k: 1 }, new Set(["s"])]]), d: new Date(5), p: new Point(1, [2]) });
  assert.equal(canonical(build()), canonical(build()));
});

test("errors compare by class and own enumerable properties, never by message or stack", () => {
  assert.equal(canonical(new TypeError("x is not a function")), canonical(new TypeError("y is not a function")));
});

test("integer-like keys come first, as Object.keys orders them", () => {
  assert.equal(canonical({ b: 1, 2: 0, a: 1, 1: 0 }), canonical({ 1: 0, 2: 0, b: 1, a: 1 }));
});

test("a cycle encodes without recursing forever", () => {
  const a = { name: "a" };
  a.self = a;
  assert.deepEqual(encode(a), { name: "a", self: { $: "cycle", up: 1 } });
});

test("decode rebuilds plain data with the same encoding", () => {
  const cases = [
    { a: undefined, b: null, c: -0, d: NaN, e: -Infinity, f: 10n, g: new Date(7), h: new Date(NaN) },
    [new Map([[1, new Set([undefined])]]), [, 2], { $: 1, __proto__x: 2 }],
    Object.defineProperty({}, "__proto__", { value: 3, enumerable: true }),
    Object.assign(Object.create(null), { a: 1 }),
    "s",
    0,
  ];
  for (const c of cases) assert.equal(canonical(decode(encode(c))), canonical(c));
  assert.ok(Object.is(decode(encode(-0)), -0));
});

test("decode refuses what is not plain data", () => {
  for (const x of [new Point(1, 2), new Error("x"), () => 1, Symbol("s")]) {
    assert.throws(() => decode(encode(x)), /not plain data/);
  }
});

test("firstDifference names the first differing path", () => {
  assert.equal(firstDifference(encode({ a: [1, { b: 2 }] }), encode({ a: [1, { b: 3 }] })), ".a[1].b");
  assert.equal(firstDifference(encode({ a: 1 }), encode({ a: 1 })), null);
});
