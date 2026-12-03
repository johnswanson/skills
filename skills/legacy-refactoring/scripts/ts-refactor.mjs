// Refactorings of the TypeScript language service, from a shell: the operations an editor offers, on the project's
// own tsconfig.json and compiler.
//
//   node ts-refactor.mjs rename FILE LINE:COL NEW-NAME            rename the symbol at LINE:COL everywhere
//   node ts-refactor.mjs refactors FILE LINE:COL[-LINE:COL]        list the refactorings offered for a position or range
//   node ts-refactor.mjs apply FILE LINE:COL-LINE:COL ACTION [--name NEW-NAME] [--to TARGET-FILE]
//                                                                 apply one listed action ("function_scope_0",
//                                                                 "constant_scope_0", "Inline variable", "Move to file")
//   node ts-refactor.mjs organize-imports FILE
//
// LINE and COL count from 1. A range that ends past the end of its line ends at the line's end. Every command takes
// --dry-run, which prints the edits instead of writing them. An extraction names the new function or constant
// "newFunction" or "newLocal"; --name renames it in the same run. An extracted function goes directly after the
// top-level statement that calls it, imports the types it needs with `import type`, and declares the return type the
// checker infers; a return type it cannot declare (one that holds `any`, names a type the file does not import, or
// adds a type error) gets a warning instead. --to names the target of "Move to file".
//
// After a move, every changed file loses any import of itself, keeps the type markers and module specifiers the
// project wrote for names it imported before, and has its imports organized (sorted, merged, unused ones removed).
// The moved statements keep their comments and the blank lines between them. Edits use the file's indentation and
// are otherwise unformatted: run the project's formatter afterwards.
// Run from the project root; the compiler is loaded from the project's node_modules.
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { relative, resolve } from "node:path";

import { keyOf, loadTypeScript } from "./ts-forms.mjs";

const root = process.cwd();
const ts = loadTypeScript(root);

function fail(msg) {
  console.error(msg);
  process.exit(1);
}

function projectFiles() {
  const configPath = ts.findConfigFile(root, ts.sys.fileExists, "tsconfig.json");
  if (!configPath) fail("no tsconfig.json at or above the current directory");
  const config = ts.readConfigFile(configPath, ts.sys.readFile);
  return ts.parseJsonConfigFileContent(config.config, ts.sys, resolve(configPath, ".."));
}

const parsed = projectFiles();
const texts = new Map(), versions = new Map();
const text = (f) => {
  if (!texts.has(f)) texts.set(f, existsSync(f) ? readFileSync(f, "utf8") : undefined);
  return texts.get(f);
};
const extra = new Set();
const host = {
  getScriptFileNames: () => [...new Set([...parsed.fileNames, ...extra])],
  getScriptVersion: (f) => String(versions.get(f) ?? 0),
  getScriptSnapshot: (f) => (text(f) === undefined ? undefined : ts.ScriptSnapshot.fromString(text(f))),
  getCurrentDirectory: () => root,
  getCompilationSettings: () => parsed.options,
  getDefaultLibFileName: (o) => ts.getDefaultLibFilePath(o),
  fileExists: (f) => texts.has(f) ? texts.get(f) !== undefined : ts.sys.fileExists(f),
  readFile: (f) => text(f),
  readDirectory: ts.sys.readDirectory,
  directoryExists: ts.sys.directoryExists,
  getDirectories: ts.sys.getDirectories,
};
const service = ts.createLanguageService(host, ts.createDocumentRegistry());
/** The language service's format settings, with the indentation F uses: tabs, or its narrowest indent in spaces. */
function format(f) {
  const t = text(f) ?? "";
  const widths = [...t.matchAll(/^( +)[^\s*]/gm)].map((m) => m[1].length);
  const tabs = /^\t+\S/m.test(t) && !widths.length;
  const size = widths.length ? Math.min(...widths) : 4;
  return { ...ts.getDefaultFormatCodeSettings("\n"), indentSize: size, tabSize: size, convertTabsToSpaces: !tabs };
}
const preferences = {
  quotePreference: "auto",
  importModuleSpecifierEnding: "auto",
  allowRenameOfImportPath: false,
  allowTextChangesInNewFiles: true,
  preferTypeOnlyAutoImports: true,
};

/** The offset of LINE:COL. The end of a range past the end of its line is the line's end; any other position past
 * the end of its line or file is refused. */
function position(file, lineCol, { isEnd = false } = {}) {
  const [line, col] = lineCol.split(":").map(Number);
  if (!line || !col) fail(`not a LINE:COL position: ${lineCol}`);
  const sf = service.getProgram().getSourceFile(file);
  const starts = sf.getLineStarts(), name = relative(root, file);
  if (line > starts.length) fail(`${name} has ${starts.length} lines; ${lineCol} is past its end`);
  const length = sf.text.slice(starts[line - 1], starts[line] ?? sf.text.length).replace(/\r?\n$/, "").length;
  if (col > length + 1 && !isEnd) {
    fail(`line ${line} of ${name} has ${length} characters; column ${col} is past its end`);
  }
  return starts[line - 1] + Math.min(col, length + 1) - 1;
}

function range(file, spec) {
  const [a, b] = spec.split("-");
  const pos = position(file, a);
  return b ? { pos, end: position(file, b, { isEnd: true }) } : pos;
}

function setText(file, t) {
  texts.set(file, t);
  versions.set(file, (versions.get(file) ?? 0) + 1);
  extra.add(file);
}

/** Applies FileTextChanges to the in-memory files; returns the changed file names. */
function applyChanges(changes) {
  for (const { fileName, textChanges } of changes) {
    let t = text(fileName) ?? "";
    for (const c of [...textChanges].sort((x, y) => y.span.start - x.span.start)) {
      t = t.slice(0, c.span.start) + c.newText + t.slice(c.span.start + c.span.length);
    }
    setText(fileName, t);
  }
  return changes.map((c) => c.fileName);
}

function rename(file, pos, newName) {
  const info = service.getRenameInfo(file, pos, preferences);
  if (!info.canRename) fail(`cannot rename here: ${info.localizedErrorMessage}`);
  const locs = service.findRenameLocations(file, pos, false, false, preferences) ?? [];
  const byFile = new Map();
  for (const l of locs) {
    const edits = byFile.get(l.fileName) ?? [];
    edits.push({ span: l.textSpan, newText: (l.prefixText ?? "") + newName + (l.suffixText ?? "") });
    byFile.set(l.fileName, edits);
  }
  return applyChanges([...byFile].map(([fileName, textChanges]) => ({ fileName, textChanges })));
}

const isMove = (action) => action === "Move to file" || action === "Move to a new file";

/** The layout of the top-level statements a move takes from FILE: each one's key, its own leading comments, whether
 * a blank line precedes it, and its trailing comment. */
function moveLayout(f, r) {
  const sf = service.getProgram().getSourceFile(f), t = sf.text;
  const { pos, end } = typeof r === "number" ? { pos: r, end: r + 1 } : r;
  const sts = sf.statements.filter((st) => st.end > pos && st.getStart(sf) < end);
  return sts.map((st, i) => {
    // A comment on the line where the statement before ends is that statement's trailing comment.
    const own = (ts.getLeadingCommentRanges(t, st.pos) ?? []).filter((c) => t.slice(st.pos, c.pos).includes("\n"));
    const leadStart = own[0]?.pos ?? st.getStart(sf);
    return {
      key: keyOf(ts, st, st.getText(sf)),
      lead: t.slice(leadStart, st.getStart(sf)),
      blank: i > 0 && /\n[ \t]*\n/.test(t.slice(sts[i - 1].end, leadStart)),
      trailing: (ts.getTrailingCommentRanges(t, st.end) ?? []).map((c) => t.slice(c.pos, c.end)).join(" "),
    };
  });
}

/** Gives the moved statements in F their layout in the source: comments, blank lines between them, and one blank
 * line before them. The language service reprints them without blank lines and can detach a JSDoc. */
function restoreLayout(f, layout) {
  const t = text(f), sf = ts.createSourceFile(f, t, ts.ScriptTarget.Latest, true);
  const idx = layout.map((l) => sf.statements.findIndex((st) => keyOf(ts, st, st.getText(sf)) === l.key));
  if (!idx.length || idx.some((x, i) => x < 0 || x !== idx[0] + i)) return;
  const sts = idx.map((i) => sf.statements[i]);
  let end = sts.at(-1).end;
  for (const c of ts.getTrailingCommentRanges(t, end) ?? []) end = c.end;
  let out = idx[0] > 0 ? "\n\n" : "";
  layout.forEach((l, i) => {
    if (i > 0) out += l.blank ? "\n\n" : "\n";
    out += l.lead + sts[i].getText(sf) + (l.trailing ? ` ${l.trailing}` : "");
  });
  setText(f, t.slice(0, sts[0].pos) + out + t.slice(end));
}

/** {local name: {specifier, isType}} for the imports in the text T of F. */
function importsByName(f, t) {
  const sf = ts.createSourceFile(f, t, ts.ScriptTarget.Latest, true), byName = new Map();
  for (const d of sf.statements.filter(ts.isImportDeclaration)) {
    const clause = d.importClause, specifier = d.moduleSpecifier.text;
    if (!clause) continue;
    if (clause.name) byName.set(clause.name.text, { specifier, isType: clause.isTypeOnly });
    const named = clause.namedBindings;
    if (named && ts.isNamespaceImport(named)) byName.set(named.name.text, { specifier, isType: clause.isTypeOnly });
    for (const e of named && ts.isNamedImports(named) ? named.elements : []) {
      byName.set(e.name.text, { specifier, isType: clause.isTypeOnly || e.isTypeOnly });
    }
  }
  return byName;
}

/** Replaces spans of F's text, given as [start, end, newText]. */
function replaceSpans(f, spans) {
  let t = text(f);
  for (const [start, end, newText] of [...spans].sort((a, b) => b[0] - a[0])) t = t.slice(0, start) + newText + t.slice(end);
  setText(f, t);
}

/** Removes the imports of F from F itself, which the move writes when moved code used names F already declared. */
function dropSelfImports(f) {
  const program = service.getProgram(), checker = program.getTypeChecker(), sf = program.getSourceFile(f);
  const selfs = sf.statements.filter((st) => ts.isImportDeclaration(st)
    && checker.getSymbolAtLocation(st.moduleSpecifier)?.declarations?.includes(sf));
  replaceSpans(f, selfs.map((st) => [st.getStart(sf), sf.text[st.end] === "\n" ? st.end + 1 : st.end, ""]));
}

/** Rewrites the import declarations of F that the move wrote or changed. A name imported before the move, by F or by
 * the source, keeps its type marker and its module specifier as the project wrote them (the language service swaps
 * markers when it merges into an existing import, and writes "node:fs" for "fs"). A name new to both, such as a moved
 * declaration, is imported as a type iff it has no value. */
function fixImports(f, before, sourceImports) {
  const program = service.getProgram(), checker = program.getTypeChecker(), sf = program.getSourceFile(f);
  const own = importsByName(f, before), known = (n) => [own.get(n), sourceImports.get(n)].filter(Boolean);
  const spans = [];
  for (const d of sf.statements.filter(ts.isImportDeclaration)) {
    if (before.includes(d.getText(sf)) || !d.importClause) continue;
    const clause = d.importClause, named = clause.namedBindings, specifier = d.moduleSpecifier.text;
    const elements = named && ts.isNamedImports(named) ? [...named.elements] : [];
    const names = [clause.name, named && ts.isNamespaceImport(named) ? named.name : undefined, ...elements.map((e) => e.name)]
      .filter(Boolean).map((n) => n.text);
    const written = new Set(names.map((n) => known(n)[0]?.specifier));
    const [w] = written;
    const newSpecifier = !specifier.startsWith(".") && written.size === 1 && w && w !== specifier && !w.startsWith(".")
      ? w : specifier;
    const want = elements.map((e) => {
      const k = known(e.name.text);
      if (k.length) return k.every((x) => x.isType);
      const sym = checker.getSymbolAtLocation(e.name);
      const target = sym && sym.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(sym) : sym;
      if (!target || target === checker.unknownSymbol) return clause.isTypeOnly || e.isTypeOnly;
      return !(target.flags & ts.SymbolFlags.Value);
    });
    const markersWrong = elements.some((e, i) => want[i] !== (clause.isTypeOnly || e.isTypeOnly));
    if (markersWrong && !clause.name) {
      const allType = want.every(Boolean), q = d.moduleSpecifier.getText(sf)[0];
      const specs = elements.map((e, i) => `${!allType && want[i] ? "type " : ""}`
        + `${e.propertyName ? `${e.propertyName.getText(sf)} as ` : ""}${e.name.text}`);
      const attributes = d.attributes ? ` ${d.attributes.getText(sf)}` : "";
      spans.push([d.getStart(sf), d.end,
        `import ${allType ? "type " : ""}{ ${specs.join(", ")} } from ${q}${newSpecifier}${q}${attributes};`]);
    } else if (newSpecifier !== specifier) {
      spans.push([d.moduleSpecifier.getStart(sf) + 1, d.moduleSpecifier.end - 1, newSpecifier]);
    }
  }
  replaceSpans(f, spans);
}

/** After a move: the moved statements' layout, then the imports of every changed file (no self-imports, the
 * project's markers and specifiers), organized. BEFORE maps each changed file to its text before the move. */
function tidyMove(source, files, before, layout) {
  const sourceImports = importsByName(source, before.get(source));
  for (const f of files) if (f !== source) restoreLayout(f, layout);
  for (const f of files) dropSelfImports(f);
  for (const f of files) fixImports(f, before.get(f) ?? "", sourceImports);
  for (const f of files) {
    applyChanges(service.organizeImports({ type: "file", fileName: f }, format(f), preferences));
    // Removing the imports at the top of a file leaves the blank line that followed them.
    if (!(before.get(f) ?? "").startsWith("\n")) setText(f, text(f).replace(/^\n+/, ""));
  }
}

const OVERLAP = "TypeScript's Move to file wrote overlapping edits (\"Changes overlap\"): move fewer declarations at a time";

/** The language service's edits for ACTION, and the imports held out of FILE while they were computed. Move to file
 * fails inside TypeScript ("Changes overlap") when it both adds names to and removes names from FILE's import of the
 * target. The move is then computed with that import held out: replaced by an import of no module, of the same length
 * so that offsets stay valid, beside which the language service puts the imports it adds. restoreHeld puts it back. */
function refactorEdits(f, r, refactorName, action, target) {
  const get = () => service.getEditsForRefactor(f, format(f), r, refactorName, action, preferences,
    target ? { targetFile: target } : undefined);
  try {
    return { edits: get(), held: [] };
  } catch (e) {
    if (!target || !/Changes overlap/.test(e.message)) fail(`TypeScript failed on ${action}: ${e.message.split("\n")[0]}`);
  }
  const program = service.getProgram(), checker = program.getTypeChecker(), sf = program.getSourceFile(f);
  const held = sf.statements.filter((st) => ts.isImportDeclaration(st)
    && checker.getSymbolAtLocation(st.moduleSpecifier)?.declarations?.some((d) => ts.isSourceFile(d) && resolve(d.fileName) === target))
    .map((st) => ({ start: st.getStart(sf), end: st.end, text: sf.text.slice(st.getStart(sf), st.end) }));
  if (!held.length || held.some((h) => h.end - h.start < 10)) fail(OVERLAP);
  const original = sf.text;
  setText(f, held.reduce((t, h) => `${t.slice(0, h.start)}import "${" ".repeat(h.end - h.start - 10)}";${t.slice(h.end)}`, original));
  try {
    return { edits: get(), held };
  } catch {
    setText(f, original);
    fail(OVERLAP);
  }
}

/** Puts the HELD imports back into F, after the TEXT-CHANGES that the language service computed without them. */
function restoreHeld(f, held, textChanges) {
  const spans = held.map((h) => {
    let shift = 0;
    for (const c of textChanges) {
      const cEnd = c.span.start + c.span.length;
      if (c.span.start < h.end && (cEnd > h.start || c.span.start > h.start)) fail(OVERLAP);
      if (cEnd <= h.start) shift += c.newText.length - c.span.length;
    }
    return [h.start + shift, h.end + shift, h.text];
  });
  replaceSpans(f, spans);
}

/** The declaration of the function or method NAME in F, in the current program. */
function functionNamed(f, name) {
  const sf = service.getProgram().getSourceFile(f);
  let decl;
  const visit = (n) => {
    if (decl) return;
    if ((ts.isFunctionDeclaration(n) || ts.isMethodDeclaration(n)) && n.name?.getText(sf) === name) decl = n;
    else ts.forEachChild(n, visit);
  };
  visit(sf);
  return { sf, decl };
}

/** Moves the top-level function NAME in F to directly after the top-level statement that calls it. The language
 * service puts a function extracted to module scope before the next function declaration after the extracted code,
 * or at the end of the file when none follows. A function declaration is hoisted, so its place does not change
 * behavior. */
function placeNextToCaller(f, name) {
  const { sf, decl } = functionNamed(f, name);
  if (!decl || decl.parent !== sf) return;
  const uses = (n) => (ts.isIdentifier(n) && n.text === name) || Boolean(ts.forEachChild(n, uses));
  const i = sf.statements.indexOf(decl);
  const caller = sf.statements.find((st) => st !== decl && uses(st));
  if (!caller || sf.statements[i - 1] === caller) return;
  let end = caller.end;
  for (const c of ts.getTrailingCommentRanges(sf.text, end) ?? []) end = c.end;
  replaceSpans(f, [[decl.pos, decl.end, ""], [end, end, `\n\n${decl.getText(sf)}`]]);
}

/** Declares the return type the checker infers for the function NAME in F, when it has none. Warns instead when the
 * type contains `any` (an extraction infers it from an expression of type `any`), when it names a type F does not
 * import (`import("./x.js").T`), and when declaring it adds a type error. */
function declareReturnType(f, name) {
  const { sf, decl } = functionNamed(f, name);
  const checker = service.getProgram().getTypeChecker();
  const sig = decl && checker.getSignatureFromDeclaration(decl);
  if (!sig || decl.type) return;
  const type = checker.typeToString(checker.getReturnTypeOfSignature(sig), decl, ts.TypeFormatFlags.NoTruncation);
  if (/\bany\b/.test(type)) {
    console.error(`warning: ${name}'s inferred return type is ${type}${type === "any" ? "" : ", which contains any"}: `
      + "declare the type it returns.");
    return;
  }
  const unimported = [...new Set([...type.matchAll(/import\("[^"]*"\)\.([\p{L}\p{N}_$.]+)/gu)].map((m) => m[1]))];
  const shown = type.replace(/import\("[^"]*"\)\./g, "");
  const byHand = `declare ${name}'s return type by hand: ${shown}`;
  if (unimported.length) {
    console.error(`warning: ${name}'s inferred return type names ${unimported.join(", ")}, which this file does not `
      + `import; ${byHand}, and import ${unimported.length > 1 ? "them" : "it"} with import type.`);
    return;
  }
  const errors = () => service.getSemanticDiagnostics(f).length;
  const before = errors(), original = sf.text;
  const close = sf.text.indexOf(")", decl.parameters.end);
  replaceSpans(f, [[close + 1, close + 1, `: ${type}`]]);
  if (errors() > before) {
    setText(f, original);
    console.error(`warning: declaring ${name}'s inferred return type adds a type error; ${byHand}`);
  }
}

function write(files, dryRun) {
  for (const f of new Set(files)) {
    if (dryRun) {
      console.log(`--- ${relative(root, f)}\n${text(f)}`);
    } else {
      writeFileSync(f, text(f));
      console.log(`wrote ${relative(root, f)}`);
    }
  }
}

const args = process.argv.slice(2);
const flag = (name) => {
  const i = args.indexOf(name);
  return i < 0 ? undefined : args.splice(i, 2)[1];
};
const dryRun = args.includes("--dry-run") && (args.splice(args.indexOf("--dry-run"), 1), true);
const newName = flag("--name"), target = flag("--to");
const [cmd, fileArg, where, third] = args;
if (!cmd || !fileArg) fail("usage: see the header of ts-refactor.mjs");
const file = resolve(root, fileArg);
if (!service.getProgram().getSourceFile(file)) fail(`${fileArg} is not in the project's tsconfig.json`);

if (cmd === "rename") {
  if (!third) fail("usage: rename FILE LINE:COL NEW-NAME");
  write(rename(file, position(file, where), third), dryRun);
} else if (cmd === "refactors") {
  const r = range(file, where);
  for (const ref of service.getApplicableRefactors(file, r, preferences, undefined, undefined, true)) {
    for (const a of ref.actions) {
      console.log(`${a.name}\t${a.description}${a.notApplicableReason ? `\t(not applicable: ${a.notApplicableReason})` : ""}`);
    }
  }
} else if (cmd === "apply") {
  if (!third) fail("usage: apply FILE LINE:COL-LINE:COL ACTION [--name NEW-NAME] [--to TARGET-FILE]");
  const r = range(file, where);
  const ref = service.getApplicableRefactors(file, r, preferences, undefined, undefined, Boolean(target)).find((x) => x.actions.some((a) => a.name === third));
  if (!ref) fail(`no refactoring offers ${third} here; list them with: refactors ${fileArg} ${where}`);
  const layout = isMove(third) ? moveLayout(file, r) : null;
  const sourceBefore = text(file);
  const { edits, held } = refactorEdits(file, r, ref.name, third, target && resolve(root, target));
  if (!edits) fail(`${third} produced no edits`);
  const before = new Map(edits.edits.map((c) => [c.fileName, c.fileName === file ? sourceBefore : text(c.fileName) ?? ""]));
  const changed = applyChanges(edits.edits);
  if (held.length) restoreHeld(file, held, edits.edits.find((c) => c.fileName === file)?.textChanges ?? []);
  if (layout) tidyMove(file, [...new Set(changed)], before, layout);
  const renamable = edits.renameFilename && edits.renameLocation !== undefined;
  const extracted = renamable && /^[\p{L}_$][\p{L}\p{N}_$]*/u.exec(text(edits.renameFilename).slice(edits.renameLocation))?.[0];
  if (newName && renamable) changed.push(...rename(edits.renameFilename, edits.renameLocation, newName));
  if (third.startsWith("function_") && extracted) {
    const f = edits.renameFilename, name = newName ?? extracted;
    fixImports(f, before.get(f) ?? "", importsByName(f, before.get(f) ?? ""));
    placeNextToCaller(f, name);
    declareReturnType(f, name);
  }
  write(changed, dryRun);
} else if (cmd === "organize-imports") {
  write(applyChanges(service.organizeImports({ type: "file", fileName: file }, format(file), preferences)), dryRun);
} else {
  fail(`unknown command ${cmd}`);
}
