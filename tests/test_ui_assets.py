"""
test_ui_assets.py - cheap checks that the page, its scripts and its icons agree with each other.

WHY: the screens are plain HTML + JavaScript with no build step, so a typo (a missing icon, a
     button id the script cannot find, a broken script) only shows as a blank screen on your PC.
     These tests catch that here, in a second.
HOW: read the files as text; run `node --check` on the scripts when Node is installed.
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "shortsforge" / "app" / "static"


class UiAssets(unittest.TestCase):
    def setUp(self):
        self.html = (STATIC / "index.html").read_text(encoding="utf-8")
        self.scripts = {p.name: p.read_text(encoding="utf-8") for p in STATIC.glob("*.js")}

    def test_every_icon_exists(self):
        icons = set(re.findall(r'"([a-z0-9-]+)":"<', self.scripts["icons.js"]))
        used = set(re.findall(r'data-icon="([a-z0-9-]+)"', self.html))
        for name, text in self.scripts.items():
            used |= set(re.findall(r"""data-icon=["']([a-z0-9-]+)["']""", text))
            used |= set(re.findall(r"""svg\(\s*['"]([a-z0-9-]+)['"]""", text))
        self.assertEqual(sorted(used - icons), [], "icons used but missing from icons.js")

    def test_scripts_find_their_elements(self):
        ids = set(re.findall(r'\bid="([^"]+)"', self.html))
        for name in ("editor.js", "voice.js"):
            wanted = set(re.findall(r"\$\('#([A-Za-z0-9_-]+)'\)", self.scripts[name]))
            made_by_script = set(re.findall(r'\bid="([^"]+)"', self.scripts[name]))      # drawn later by the script
            self.assertEqual(sorted(wanted - ids - made_by_script), [], f"{name} looks for ids the page does not have")

    def test_no_duplicate_ids(self):
        ids = re.findall(r'\bid="([^"]+)"', self.html)
        self.assertEqual(sorted({i for i in ids if ids.count(i) > 1}), [])

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_scripts_have_valid_syntax(self):
        import tempfile
        blocks = re.findall(r"<script(?![^>]*src)[^>]*>(.*?)</script>", self.html, re.S)
        for n, code in enumerate(blocks):
            with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
                fh.write(code)
            r = subprocess.run(["node", "--check", fh.name], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[:400])
        for name in self.scripts:
            r = subprocess.run(["node", "--check", str(STATIC / name)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, name + ": " + r.stderr[:400])


if __name__ == "__main__":
    unittest.main()
