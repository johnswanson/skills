#!/usr/bin/env python3
"""Render one reladraw diagram as two inline SVGs, light and dark, for a page that shows the one matching its theme.

Shared by the page builders of galdre-code-review and handoff-package.

Library:
    sys.path.insert(0, <this folder>); import reladraw_themes
    html = reladraw_themes.render(source_text, key)   # two <svg class="rd-svg rd-light|rd-dark"> elements
    css = reladraw_themes.CSS                          # rules that show the SVG matching the page theme

Command line:
    python3 reladraw_themes.py DIAGRAM.reladraw --key KEY   # prints the two SVGs
    python3 reladraw_themes.py --css                        # prints the CSS

Each SVG's ids get the prefix `<key>-<theme>-`. A page holds many SVGs, and reladraw reuses the same ids in every
diagram, so without the prefix an arrow marker can resolve to another diagram's marker, or to the hidden copy in the
other theme. Give every diagram on a page its own key.

The page theme follows the convention of these builders: `prefers-color-scheme`, overridden by
`data-theme="light"` or `data-theme="dark"` on the root element.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

# reladraw's syntax still changes between versions, so every builder renders with this one.
RELADRAW_VERSION = "0.15.1"

SVG_ID_RE = re.compile(r'(\bid="|url\(#|href="#)([^")]+)')
KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")

CSS = """\
.rd-svg { display: block; max-width: 100%; height: auto; margin: 0 auto; }
.rd-dark { display: none; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) .rd-light { display: none; }
  :root:not([data-theme="light"]) .rd-dark { display: block; }
}
:root[data-theme="dark"] .rd-light { display: none; }
:root[data-theme="dark"] .rd-dark { display: block; }
"""


class RenderError(Exception):
    pass


def command():
    """The reladraw command: the pinned version through npx, or a reladraw on the PATH when npx is missing."""
    if shutil.which("npx"):
        return ["npx", "--yes", f"reladraw@{RELADRAW_VERSION}"]
    if shutil.which("reladraw"):
        return ["reladraw"]
    raise RenderError(f"neither npx nor reladraw is installed; install Node (for npx reladraw@{RELADRAW_VERSION})")


def render(source, key):
    """The reladraw `source` text as two SVGs, light then dark, with ids prefixed by `key`. Raises RenderError."""
    if not KEY_RE.match(key):
        raise RenderError(f"diagram key {key!r}: use a letter, then letters, digits, - or _")
    cmd = command()
    out = []
    # reladraw reads only a file, not standard input.
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, f"{key}.reladraw")
        with open(src, "w") as f:
            f.write(source)
        for theme in ("light", "dark"):
            p = subprocess.run([*cmd, src, "-o", "-", "--theme", theme], capture_output=True, text=True)
            if p.returncode != 0 or "<svg" not in p.stdout:
                msg = (p.stderr or p.stdout).strip().replace(tmp + "/", "")
                raise RenderError(f"diagram {key}: reladraw failed: {msg}")
            svg = SVG_ID_RE.sub(lambda m: f"{m.group(1)}{key}-{theme}-{m.group(2)}", p.stdout.strip())
            out.append(svg.replace("<svg ", f'<svg class="rd-svg rd-{theme}" ', 1))
    return "".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("file", nargs="?", help="a .reladraw file")
    ap.add_argument("--key", help="the id prefix, unique on the page (default: the file name)")
    ap.add_argument("--css", action="store_true", help="print the CSS that shows the matching SVG")
    a = ap.parse_args()
    if a.css:
        print(CSS, end="")
        return
    if not a.file:
        ap.error("give a .reladraw file, or --css")
    key = a.key or re.sub(r"\.reladraw$", "", a.file.rsplit("/", 1)[-1])
    try:
        with open(a.file) as f:
            print(render(f.read(), key))
    except (OSError, RenderError) as e:
        sys.exit(f"reladraw_themes.py: {e}")


if __name__ == "__main__":
    main()
