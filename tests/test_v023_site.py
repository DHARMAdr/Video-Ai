"""Checks the public site pages: basic accessibility facts, contrast, and that the legal pages exist."""
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
PAGES = ["index", "privacy", "terms", "cookies", "refund", "accessibility"]


class Scan(HTMLParser):
    def __init__(self):
        super().__init__(); self.h1 = 0; self.lang = None; self.skip = False; self.bad_img = 0; self.title = False; self.script = False; self.ext = []
    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "html": self.lang = a.get("lang")
        if tag == "h1": self.h1 += 1
        if tag == "title": self.title = True
        if tag == "script": self.script = True
        if tag == "a" and a.get("class") == "skip": self.skip = True
        if tag == "img" and "alt" not in a: self.bad_img += 1
        for k in ("src", "href"):
            if a.get(k, "").startswith("http") and tag in ("script", "link", "img"): self.ext.append(a[k])


def lum(hexc):
    r, g, b = [int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def ratio(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


class SiteTests(unittest.TestCase):
    def test_every_page_basics(self):
        for name in PAGES:
            p = Scan(); p.feed((SITE / f"{name}.html").read_text(encoding="utf-8"))
            self.assertEqual(p.lang, "en", name); self.assertEqual(p.h1, 1, name); self.assertTrue(p.skip, name)
            self.assertTrue(p.title, name); self.assertEqual(p.bad_img, 0, name); self.assertFalse(p.script, name)
            self.assertEqual(p.ext, [], f"{name} loads outside files (privacy)")

    def test_contrast_at_least_aa(self):
        css = (SITE / "style.css").read_text()
        light = dict(re.findall(r"--(\w+): (#[0-9a-f]{6})", css.split("@media")[0]))
        dark = dict(re.findall(r"--(\w+): (#[0-9a-f]{6})", css.split("(prefers-color-scheme: dark) {")[1].split("}")[0]))
        for pal in (light, dark):
            for fg in ("ink", "muted", "link"):
                for bg in ("bg", "panel"):
                    self.assertGreaterEqual(ratio(pal[fg], pal[bg]), 4.5, f"{fg} on {bg}")

    def test_no_cookie_or_tracking_code(self):
        for f in SITE.glob("*.html"):
            t = f.read_text().lower()
            for bad in ("document.cookie", "gtag(", "google-analytics", "facebook.net", "fonts.googleapis"):
                self.assertNotIn(bad, t)


if __name__ == "__main__":
    unittest.main()
