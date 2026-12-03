"""Tests for reladraw_themes.py. They render with npx reladraw and are skipped without npx.

Run: python3 -m unittest test_reladraw_themes
"""
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reladraw_themes  # noqa: E402

SOURCE = 'node a "A"\nnode b "B"  right of a\nedge a -> b "reads"\n'


@unittest.skipUnless(shutil.which("npx"), "needs npx")
class RenderTest(unittest.TestCase):
    def test_two_svgs_one_per_theme(self):
        out = reladraw_themes.render(SOURCE, "k1")
        self.assertEqual(re.findall(r'<svg class="rd-svg (rd-light|rd-dark)"', out), ["rd-light", "rd-dark"])

    def test_every_id_and_reference_carries_key_and_theme(self):
        out = reladraw_themes.render(SOURCE, "k1")
        ids = re.findall(r'\bid="([^"]+)"', out)
        refs = re.findall(r'(?:url\(#|href="#)([^")]+)', out)
        self.assertTrue(ids, "reladraw emitted no ids; the prefixing is untested")
        for i in ids + refs:
            self.assertRegex(i, r"^k1-(light|dark)-")
        # Each reference resolves to an id in the same theme's SVG.
        for ref in refs:
            self.assertIn(ref, ids)

    def test_two_diagrams_share_no_id(self):
        a = set(re.findall(r'\bid="([^"]+)"', reladraw_themes.render(SOURCE, "a")))
        b = set(re.findall(r'\bid="([^"]+)"', reladraw_themes.render(SOURCE, "b")))
        self.assertFalse(a & b)

    def test_bad_source_raises(self):
        with self.assertRaises(reladraw_themes.RenderError):
            reladraw_themes.render("node a below nowhere\n", "bad")

    def test_cli_prints_css(self):
        css = subprocess.run([sys.executable, str(HERE / "reladraw_themes.py"), "--css"],
                             capture_output=True, text=True, check=True).stdout
        self.assertIn(".rd-dark { display: none; }", css)


class KeyTest(unittest.TestCase):
    def test_key_must_be_an_id(self):
        with self.assertRaises(reladraw_themes.RenderError):
            reladraw_themes.render(SOURCE, "1 bad key")


if __name__ == "__main__":
    unittest.main()
