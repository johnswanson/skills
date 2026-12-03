---
name: diagrams
description: How to draw a diagram - reladraw first, mermaid as the fallback - with the reladraw syntax in short, how to render it on the command line and in a web page, and its limits. Use whenever a document, page, review, course or decision page needs a box-and-line diagram; other skills that draw diagrams refer here.
---

# Diagrams: reladraw first, mermaid as the fallback

Draw diagrams in reladraw (https://github.com/reladraw/reladraw). Use mermaid only in the cases that section 3, "When to use mermaid", lists.

## 1. A short example

```
node app     "Web app"
node app.ui  "Interface"
node app.api "API"  below app.ui

node store "Database"  right of app  level with app

edge app.api -> store  "queries"  from: right  to: left
```

- `node NAME "text"` makes a box. `app.ui` is a box inside `app`.
- A placement says where a box goes: `above`, `below`, `left of`, `right of`, the four diagonals such as `below-left of`, and `level with`. A box can have more than one placement.
- Among the boxes that are inside no other box, exactly one has no placement. Boxes inside one box stack downward in written order unless they are placed.
- reladraw refuses a diagram with two placements that cannot both hold, or with an axis that no placement fixes.
- `edge a -> b "text"` draws an arrow. `<-`, `<->` and `--` (no arrow head) also work. `from:` and `to:` name the side where the edge meets each box.
- `style bad  border: #d1242f  text: (color: #d1242f)` defines a style; `style: bad` on a node uses it. `line: (color: #d1242f)` colors an edge. Use red (`#d1242f`) for a problem and green (`#1a7f37`) for an approved fix.
- `//` starts a comment. An indented line continues the statement above it.

The full syntax is in `SYNTAX.md` in the reladraw repository.

## 2. How to render a reladraw diagram

- **Command line:** `npx --yes reladraw@0.15.1 diagram.reladraw -o diagram.svg`, or `npm install -g reladraw` and then `reladraw diagram.reladraw -o diagram.svg`. `-o -` writes the SVG to standard output. `--theme light` or `--theme dark` (and others) sets the colors; the default is dark.
- **In a web page:** load `<script type="module" src="https://cdn.jsdelivr.net/npm/reladraw@0.15.1/dist/element.js"></script>`, then write the source inside `<reladraw-diagram theme="light"> ... </reladraw-diagram>`. Where a letter follows a `<` in the source, write the `<` as `&lt;`. Unverified: that the element renders.
- **Pin a version.** reladraw's syntax still changes between versions, so name one version (for example `reladraw@0.15.1`) wherever a page or a script renders reladraw.
- **In a page that a script builds,** inline a light and a dark SVG of each diagram with `reladraw_themes.py` in this skill's folder. `python3 reladraw_themes.py DIAGRAM.reladraw --key KEY` prints the two SVGs, and `python3 reladraw_themes.py --css` prints the rules that show the SVG matching the page theme. Python builders import the script (`reladraw_themes.render(source, key)`). Through npx, the script pins reladraw's version; without npx it runs the `reladraw` on the PATH. Give each diagram on a page its own key: the script prefixes every id with the key, because reladraw reuses the same ids in every diagram, and two diagrams on one page otherwise share arrow markers.
- **An agent skill for reladraw:** `npx skills add reladraw/reladraw -g -a claude-code` installs a copy. Run the command again to update the copy.

## 3. When to use mermaid

- **Sequence diagrams, Gantt charts, pie charts and other charts of data.** reladraw draws boxes and lines only.
- **A large graph where you do not care where each box goes.** reladraw needs a placement for every box but one; an automatic layout is less work there.
- **A place that renders mermaid code blocks and not reladraw,** for example a GitHub Markdown file or a Claude Docs document. Unverified: whether Claude Docs renders reladraw; assume that it does not. In such a place, either use mermaid, or render the reladraw source to SVG on the command line and add the image.

## 4. Limits of reladraw

- Nothing keeps a line away from a box that the line does not connect, and an edge's text can land on a box. Route such a line with `between <a> and <b>` or `below <node>`, and look at the result.
- A long or dense diagram renders even when its lines cross badly. The source confirms the arrangement you meant, not how the picture looks: look at the SVG before you publish it.
