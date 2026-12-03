// Reading TypeScript and JavaScript for the abstraction-discovery tools: the files under some paths, the function
// bodies in them as syntax trees with local names numbered, and the small shapes that the anti-unifier indexes.
//
// TypeScript is loaded from the project's node_modules (--root DIR, default the current directory), else from the
// global npm root.
import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync, realpathSync, statSync } from "node:fs";
import { createRequire } from "node:module";
import { basename, dirname, extname, join, normalize, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export function loadTypeScript(root) {
  const places = [join(resolve(root), "package.json")];
  try {
    places.push(join(execFileSync("npm", ["root", "-g"], { encoding: "utf8" }).trim(), "noop.js"));
  } catch {
    // No npm: the project's own typescript is the only place.
  }
  for (const p of places) {
    try {
      const ts = createRequire(p)("typescript");
      if (typeof ts.createSourceFile === "function") return ts;
    } catch {
      // Try the next place.
    }
  }
  throw new Error(`no typescript compiler API found from ${root} or the global npm root: install the project's dependencies`);
}

/** True when the module at URL is the script node runs. */
export const isMain = (url) => Boolean(process.argv[1]) && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(url));

/**
 * ARGS parsed: {paths, flags: Set, values: {name: string}}. VALUED names the options that take a value; FLAGS the
 * ones that do not. Exits with USAGE on an unknown option.
 */
export function parseArgs(args, { flags = [], valued = [] }, usage) {
  const out = { paths: [], flags: new Set(), values: {} };
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (flags.includes(a)) out.flags.add(a);
    else if (valued.includes(a) && i + 1 < args.length) out.values[a] = args[++i];
    else if (a.startsWith("--")) {
      console.error(usage);
      process.exit(2);
    } else out.paths.push(a);
  }
  if (!out.paths.length) out.paths.push("src");
  return out;
}

export function scriptKind(ts, path) {
  const ext = extname(path);
  if (ext === ".tsx") return ts.ScriptKind.TSX;
  if (ext === ".jsx") return ts.ScriptKind.JSX;
  if ([".js", ".mjs", ".cjs"].includes(ext)) return ts.ScriptKind.JS;
  return ts.ScriptKind.TS;
}

export const isTestFile = (p) => /\.(test|spec)\.[cm]?[jt]sx?$/.test(p) || /(^|\/)__tests__\//.test(p);

/**
 * The .ts, .tsx, .js, .jsx, .mts, .cts, .mjs and .cjs files under PATHS, sorted. Never .d.ts files, node_modules or
 * folders whose names start with a dot. Test files only with TESTS, or only them with ONLY_TESTS. A path of such a
 * name found under PATHS that is not a file, such as a symbolic link to nothing (an editor's lock file), is left out
 * and named on stderr. A path of PATHS itself that does not exist is an error.
 */
export function sourceFiles(paths, { tests = false, onlyTests = false } = {}) {
  const walk = (p, top) => {
    const stat = statSync(p, { throwIfNoEntry: top });
    if (stat?.isDirectory()) {
      if (!top && (basename(p) === "node_modules" || basename(p).startsWith("."))) return [];
      return readdirSync(p).sort().flatMap((f) => walk(join(p, f), false));
    }
    if (!/\.[cm]?[jt]sx?$/.test(p) || /\.d\.[cm]?ts$/.test(p)) return [];
    const test = isTestFile(p);
    if (!(onlyTests ? test : tests || !test)) return [];
    if (stat?.isFile()) return [p];
    console.error(`skipped ${p}: it is not a file (a link to nothing?)`);
    return [];
  };
  return [...new Set(paths.flatMap((p) => walk(p, true)))];
}

export function parse(ts, path, text = readFileSync(path, "utf8")) {
  return ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true, scriptKind(ts, path));
}

export const line = (sf, node) => sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1;

export function isFunctionLike(ts, n) {
  return Boolean(n.body) && (ts.isFunctionDeclaration(n) || ts.isMethodDeclaration(n) || ts.isConstructorDeclaration(n)
    || ts.isGetAccessorDeclaration(n) || ts.isSetAccessorDeclaration(n) || ts.isFunctionExpression(n)
    || ts.isArrowFunction(n));
}

function propertyName(ts, name, sf) {
  if (ts.isIdentifier(name) || ts.isPrivateIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) {
    return name.text;
  }
  return name.getText(sf);
}

function classPrefix(ts, cls) {
  return cls && (ts.isClassDeclaration(cls) || ts.isClassExpression(cls)) ? `${cls.name?.text ?? "(class)"}.` : "";
}

/** The name a function-like node N is defined under, or null for an anonymous function bound to no name. */
export function definedName(ts, n, sf) {
  if (ts.isFunctionDeclaration(n)) return n.name?.text ?? "default";
  if (ts.isMethodDeclaration(n) || ts.isGetAccessorDeclaration(n) || ts.isSetAccessorDeclaration(n)) {
    return classPrefix(ts, n.parent) + propertyName(ts, n.name, sf);
  }
  if (ts.isConstructorDeclaration(n)) return `${classPrefix(ts, n.parent)}constructor`;
  let p = n.parent;
  while (p && (ts.isParenthesizedExpression(p) || ts.isAsExpression(p) || ts.isSatisfiesExpression?.(p))) p = p.parent;
  if (!p) return null;
  if (ts.isVariableDeclaration(p) && ts.isIdentifier(p.name)) return p.name.text;
  if (ts.isPropertyAssignment(p)) return propertyName(ts, p.name, sf);
  if (ts.isPropertyDeclaration(p)) return classPrefix(ts, p.parent) + propertyName(ts, p.name, sf);
  if (ts.isBinaryExpression(p) && p.operatorToken.kind === ts.SyntaxKind.EqualsToken) return p.left.getText(sf);
  if (ts.isExportAssignment(p)) return "default";
  return null;
}

/** A name for an anonymous function passed to a call: the callee and its first string argument, test("parses"). */
function callbackName(ts, n, sf) {
  let p = n.parent;
  while (p && ts.isParenthesizedExpression(p)) p = p.parent;
  if (!p || !(ts.isCallExpression(p) || ts.isNewExpression(p))) return "(anonymous)";
  const callee = p.expression.getText(sf).replace(/\s+/g, "").slice(0, 40);
  const first = p.arguments?.find((a) => ts.isStringLiteral(a) || ts.isNoSubstitutionTemplateLiteral(a));
  return `${callee}(${first ? JSON.stringify(first.text.slice(0, 50)) : ""})`;
}

/** True when identifier ID is a reference to a variable or a declaration of one, not a property name or a label. */
export function isReference(ts, id) {
  const p = id.parent;
  if (!p) return true;
  if ((ts.isPropertyAccessExpression(p) || ts.isQualifiedName(p)) && (p.name === id || p.right === id)) return false;
  if ((ts.isPropertyAssignment(p) || ts.isPropertyDeclaration(p) || ts.isMethodDeclaration(p)
    || ts.isPropertySignature(p) || ts.isMethodSignature(p) || ts.isGetAccessorDeclaration(p)
    || ts.isSetAccessorDeclaration(p) || ts.isEnumMember(p) || ts.isJsxAttribute(p)) && p.name === id) return false;
  // {price} names a key as well as a variable: renaming it changes the key
  if (ts.isShorthandPropertyAssignment(p)) return false;
  if (ts.isBindingElement(p) && (p.propertyName === id || (!p.propertyName && ts.isObjectBindingPattern(p.parent)))) {
    return false;
  }
  if (ts.isImportSpecifier(p) || ts.isExportSpecifier(p) || ts.isLabeledStatement(p) || ts.isBreakStatement(p)
    || ts.isContinueStatement(p)) return false;
  return true;
}

/** The names declared inside NODE: parameters, variables, destructured names, inner functions and classes. */
export function declaredNames(ts, node) {
  const names = new Set();
  const visit = (n) => {
    const name = (ts.isParameter(n) || ts.isVariableDeclaration(n) || ts.isBindingElement(n)
      || (n !== node && (ts.isFunctionDeclaration(n) || ts.isClassDeclaration(n)))) && n.name;
    if (name && ts.isIdentifier(name) && isReference(ts, name)) names.add(name.text);
    ts.forEachChild(n, visit);
  };
  visit(node);
  return names;
}

/** Leaf text for node kinds whose meaning is a property rather than a child node (the operator of !x, const/let). */
function ownText(ts, n, sf) {
  if (ts.isPrefixUnaryExpression(n) || ts.isPostfixUnaryExpression(n)) return ts.tokenToString(n.operator);
  if (ts.isVariableDeclarationList(n)) return n.flags & ts.NodeFlags.Const ? "const" : n.flags & ts.NodeFlags.Let ? "let" : "var";
  if (ts.isTypeOperatorNode(n)) return ts.tokenToString(n.operator);
  if (ts.isMetaProperty(n)) return n.getText(sf);
  return null;
}

/**
 * The syntax tree of NODE: {k: kind, t: text, c: children, size, node, sf, local, name}. A leaf's text is its source
 * text. A reference to a name in LOCALS has the text "$L", is marked local and keeps its name: anti-unification
 * matches local names one to one, so that copies differing only in local names are equal. SELF, when given, is the
 * function's own name, read as $self. Every subtree of a tree is a tree.
 */
export function toTree(ts, node, sf, locals, self = null) {
  const c = [];
  ts.forEachChild(node, (ch) => {
    c.push(toTree(ts, ch, sf, locals, self));
  });
  let t = ownText(ts, node, sf), local = false, name = null;
  if (!c.length) {
    t = node.getText(sf);
    if (ts.isIdentifier(node) && isReference(ts, node)) {
      if (t === self) t = "$self";
      else if (locals.has(t)) [name, t, local] = [t, "$L", true];
    }
  }
  return { k: node.kind, t, c, size: 1 + c.reduce((s, x) => s + x.size, 0), node, sf, local, name };
}

/**
 * Every function body in FILES: function declarations, methods, constructors, accessors, and functions and arrow
 * functions bound to a name (a variable, a property, a class field, an assignment). An anonymous function passed to a
 * call (test("parses", () => ...)) is a body too when no named body holds it. Each is {file, line, name, node, sf,
 * tree, declared, nested, outer}: tree is the syntax tree of the body alone, with its local names (parameters included) marked,
 * nested is true for a body inside another body, outer is the nearest body around it.
 */
export function bodies(ts, files, cwd = process.cwd()) {
  const out = [];
  for (const path of files) {
    const sf = parse(ts, path), file = relative(cwd, path);
    const visit = (n, outer, inNamed) => {
      let here = outer, named = inNamed;
      if (isFunctionLike(ts, n)) {
        const name = definedName(ts, n, sf);
        if (name !== null || !inNamed) {
          const declared = declaredNames(ts, n), self = name?.split(".").pop() ?? null;
          const tree = toTree(ts, n.body, sf, declared, self);
          here = { file, path, line: line(sf, n), name: name ?? callbackName(ts, n, sf), node: n, sf, tree, declared,
            self, nested: Boolean(outer), outer };
          out.push(here);
        }
        named = named || name !== null;
      }
      ts.forEachChild(n, (ch) => visit(ch, here, named));
    };
    visit(sf, null, false);
  }
  return out;
}

export const text = (tree) => tree.node.getText(tree.sf);

/** True when the tree node X is a function in a call: the callee, or the name of a method called on an object. */
export function isOperator(ts, x) {
  const n = x.node, p = n.parent;
  if (!p) return false;
  const callee = (e) => e.parent && (ts.isCallExpression(e.parent) || ts.isNewExpression(e.parent)
    || ts.isTaggedTemplateExpression(e.parent)) && (e.parent.expression === e || e.parent.tag === e);
  return callee(n) || (ts.isPropertyAccessExpression(p) && p.name === n && callee(p));
}

/** What tree node X is for the index, with local names blanked: a call's callee, a literal's type, a name, a kind. */
function label(ts, x) {
  if (!x.c.length) {
    if (x.local) return "_";
    if (x.k === ts.SyntaxKind.StringLiteral || x.k === ts.SyntaxKind.NoSubstitutionTemplateLiteral) return ":str";
    if (x.k === ts.SyntaxKind.NumericLiteral || x.k === ts.SyntaxKind.BigIntLiteral) return ":num";
    return x.k === ts.SyntaxKind.Identifier ? `id ${x.t}` : String(x.k);
  }
  if (x.k === ts.SyntaxKind.CallExpression || x.k === ts.SyntaxKind.NewExpression) {
    const f = x.node.expression;
    if (ts.isIdentifier(f)) return `call ${x.c[0].local ? "_" : f.text}`;
    if (ts.isPropertyAccessExpression(f)) return `call .${f.name.text}`;
    return "call";
  }
  return x.t === null ? String(x.k) : `${x.k} ${x.t}`;
}

/**
 * The small shapes of tree X, as a set of strings: each parent with a child's position and label, once as is, once
 * with the parent blanked (a different function in that place) and once with the child blanked (a hole there). The
 * nth copy of a shape is "shape #n", so the set counts repeats.
 */
export function shapes(ts, x) {
  const counts = new Map();
  const add = (s) => counts.set(s, (counts.get(s) ?? 0) + 1);
  const walk = (y) => {
    const p = label(ts, y);
    y.c.forEach((c, i) => {
      const j = Math.min(i, 4), cl = label(ts, c);
      add(`${p}|${j}|${cl}`);
      add(`*|${j}|${cl}`);
      add(`${p}|${j}|*`);
      if (c.c.length) walk(c);
    });
  };
  walk(x);
  const out = new Set();
  for (const [s, n] of counts) for (let i = 0; i < n; i++) out.add(`${s} #${i}`);
  return out;
}

const EXTENSIONS = ["", ".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs", "/index.ts", "/index.tsx", "/index.js"];

/** The file in KNOWN that module SPEC, imported from FILE, names; null for a package or a file not read. */
export function resolveModule(spec, file, known) {
  if (!spec.startsWith(".")) return null;
  const base = normalize(join(dirname(file), spec)).replace(/\.(m|c)?js$/, "");
  for (const ext of EXTENSIONS) {
    const f = base + ext;
    if (known.has(f)) return f;
  }
  return known.has(normalize(join(dirname(file), spec))) ? normalize(join(dirname(file), spec)) : null;
}

/**
 * The names source file SF (at FILE, relative to the current directory) imports from files in KNOWN:
 * {names: Map(local name -> "file#exported name"), spaces: Map(namespace name -> file)}. Packages are left out.
 */
export function moduleImports(ts, sf, file, known) {
  const names = new Map(), spaces = new Map();
  for (const st of sf.statements) {
    if (!ts.isImportDeclaration(st) || !ts.isStringLiteral(st.moduleSpecifier) || !st.importClause) continue;
    const target = resolveModule(st.moduleSpecifier.text, file, known);
    if (!target) continue;
    const b = st.importClause.namedBindings;
    if (st.importClause.name) names.set(st.importClause.name.text, `${target}#default`);
    if (b && ts.isNamespaceImport(b)) spaces.set(b.name.text, target);
    if (b && ts.isNamedImports(b)) {
      for (const e of b.elements) names.set(e.name.text, `${target}#${(e.propertyName ?? e.name).text}`);
    }
  }
  return { names, spaces };
}
