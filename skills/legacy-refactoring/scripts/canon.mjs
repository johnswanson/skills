// The canonical form of a JavaScript value, for the TypeScript oracle: two values a caller can tell apart encode
// differently, and a recorded observation compares with a replayed one by its encoding.
//
// encode(x) returns plain JSON data. JSON.stringify(encode(x)) is the canonical string. decode reverses encode for
// plain data (the values a case may hold).
//
// What the encoding keeps apart, where JSON.stringify merges or drops it:
//   undefined, a missing key and null          {"$":"undefined"}; an absent key stays absent; null
//   -0, NaN, Infinity, -Infinity               {"$":"number","v":"-0"} and so on
//   BigInt                                     {"$":"bigint","v":"12"}
//   Date                                       {"$":"date","v":"<ISO string>"} ("Invalid Date" when invalid)
//   Map, Set                                   {"$":"map","entries":[[k,v],...]}, {"$":"set","values":[...]}
//   a hole in a sparse array                   {"$":"hole"}
//   an object with a null prototype            {"$":"object","proto":null,"entries":[[k,v],...]}
//   a class instance                           {"$":"instance","class":"Foo","props":{...own enumerable...}}
//   an Error                                   {"$":"error","class":"TypeError","props":{...}}: no message, no stack
//   a function, a symbol, a RegExp             {"$":"function","name":...}, {"$":"symbol",...}, {"$":"regexp",...}
//   a cycle                                    {"$":"cycle","up":n}: the value is the n-th enclosing one
//
// Order is kept wherever a caller can see it: object keys in Object.keys order (integer-like keys first, then
// insertion order), Map and Set in insertion order. Two objects with the same entries in another order differ.
// A plain object holding a key "$" or "__proto__" encodes as {"$":"object","entries":[[k,v],...]}.
// Shared references are not tracked: an object reachable twice encodes twice.

const TAG = "$";

function encodeNumber(n) {
  if (Object.is(n, -0)) return { [TAG]: "number", v: "-0" };
  if (Number.isNaN(n)) return { [TAG]: "number", v: "NaN" };
  if (n === Infinity) return { [TAG]: "number", v: "Infinity" };
  if (n === -Infinity) return { [TAG]: "number", v: "-Infinity" };
  return n;
}

function className(x) {
  const proto = Object.getPrototypeOf(x);
  if (proto === null) return null;
  const ctor = proto.constructor;
  return typeof ctor === "function" && ctor.name ? ctor.name : "(anonymous)";
}

function ownProps(x, stack) {
  const out = {};
  for (const k of Object.keys(x)) {
    Object.defineProperty(out, k, { value: enc(x[k], stack), enumerable: true, writable: true, configurable: true });
  }
  return out;
}

function enc(x, stack) {
  switch (typeof x) {
    case "undefined":
      return { [TAG]: "undefined" };
    case "boolean":
    case "string":
      return x;
    case "number":
      return encodeNumber(x);
    case "bigint":
      return { [TAG]: "bigint", v: x.toString() };
    case "symbol":
      return { [TAG]: "symbol", v: x.description ?? null };
    case "function":
      return { [TAG]: "function", name: x.name };
  }
  if (x === null) return null;
  const up = stack.indexOf(x);
  if (up >= 0) return { [TAG]: "cycle", up: stack.length - up };
  stack.push(x);
  try {
    return encObject(x, stack);
  } finally {
    stack.pop();
  }
}

function encObject(x, stack) {
  const proto = Object.getPrototypeOf(x);
  if (Array.isArray(x) && proto === Array.prototype) {
    const out = [];
    for (let i = 0; i < x.length; i++) out.push(i in x ? enc(x[i], stack) : { [TAG]: "hole" });
    return out;
  }
  if (proto === null) {
    return { [TAG]: "object", proto: null, entries: Object.keys(x).map((k) => [k, enc(x[k], stack)]) };
  }
  if (proto === Object.prototype) {
    const keys = Object.keys(x);
    if (keys.includes(TAG) || keys.includes("__proto__")) {
      return { [TAG]: "object", entries: keys.map((k) => [k, enc(x[k], stack)]) };
    }
    return ownProps(x, stack);
  }
  if (x instanceof Map) return { [TAG]: "map", entries: [...x].map(([k, v]) => [enc(k, stack), enc(v, stack)]) };
  if (x instanceof Set) return { [TAG]: "set", values: [...x].map((v) => enc(v, stack)) };
  if (x instanceof Date) return { [TAG]: "date", v: Number.isNaN(x.getTime()) ? "Invalid Date" : x.toISOString() };
  if (x instanceof RegExp) return { [TAG]: "regexp", v: String(x) };
  if (x instanceof Error) return { [TAG]: "error", class: className(x), props: ownProps(x, stack) };
  return { [TAG]: "instance", class: className(x), props: ownProps(x, stack) };
}

/** The canonical encoding of x, as plain JSON data. */
export function encode(x) {
  return enc(x, []);
}

/** The canonical string of x: equal strings iff a caller cannot tell the two values apart (within the rules above). */
export function canonical(x) {
  return JSON.stringify(encode(x));
}

/**
 * The value an encoding stands for. Throws on an encoding of something that is not plain data (an instance, an
 * error, a function, a symbol, a cycle): such a value cannot be rebuilt, so it cannot be a case.
 */
export function decode(e) {
  if (e === null || typeof e !== "object") return e;
  if (Array.isArray(e)) {
    const out = new Array(e.length);
    e.forEach((v, i) => {
      if (!(v !== null && typeof v === "object" && v[TAG] === "hole")) out[i] = decode(v);
    });
    return out;
  }
  if (!Object.hasOwn(e, TAG)) {
    const out = {};
    for (const k of Object.keys(e)) out[k] = decode(e[k]);
    return out;
  }
  switch (e[TAG]) {
    case "undefined":
      return undefined;
    case "number":
      return Number(e.v);
    case "bigint":
      return BigInt(e.v);
    case "date":
      return new Date(e.v === "Invalid Date" ? NaN : e.v);
    case "map":
      return new Map(e.entries.map(([k, v]) => [decode(k), decode(v)]));
    case "set":
      return new Set(e.values.map(decode));
    case "object": {
      const out = e.proto === null ? Object.create(null) : {};
      for (const [k, v] of e.entries) {
        Object.defineProperty(out, k, { value: decode(v), enumerable: true, writable: true, configurable: true });
      }
      return out;
    }
    default:
      throw new Error(`not plain data, so it cannot be a case: ${JSON.stringify(e).slice(0, 200)}`);
  }
}

/** The path to the first place two encodings differ, as a string such as `.findings[3].message`; null when equal. */
export function firstDifference(a, b, path = "") {
  if (JSON.stringify(a) === JSON.stringify(b)) return null;
  const objects = a !== null && b !== null && typeof a === "object" && typeof b === "object";
  if (!objects || Array.isArray(a) !== Array.isArray(b)) return path || "(top)";
  if (Array.isArray(a)) {
    for (let i = 0; i < Math.max(a.length, b.length); i++) {
      if (i >= a.length || i >= b.length) return `${path}[${i}]`;
      const d = firstDifference(a[i], b[i], `${path}[${i}]`);
      if (d) return d;
    }
    return path || "(top)";
  }
  const ka = Object.keys(a), kb = Object.keys(b);
  for (let i = 0; i < Math.max(ka.length, kb.length); i++) {
    if (ka[i] !== kb[i]) return `${path} keys at position ${i}: ${ka[i] ?? "(none)"} vs ${kb[i] ?? "(none)"}`;
    const d = firstDifference(a[ka[i]], b[kb[i]], `${path}.${ka[i]}`);
    if (d) return d;
  }
  return path || "(top)";
}
