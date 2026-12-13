"""v0.25 tests: the export crash on pictures, the manual end marker, and Library "fx" clips that sit on their own row.

WHY: these are new engine paths. Each test really renders a tiny video with ffmpeg (a typo in a filter would fail here).
HOW TO IMPROVE: add a frame-by-frame comparison for every effect name (only a sample is checked now)."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shortsforge import editor, ingest

NEEDS = unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")


def make(path, args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, str(path)], check=True)


def mean_luma(video: Path, at: float) -> float:
    """Average brightness (0-255) of one frame, read with ffmpeg's signalstats."""
    out = subprocess.run(["ffmpeg", "-v", "info", "-ss", str(at), "-i", str(video), "-frames:v", "1",
                          "-vf", "signalstats,metadata=print", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    for row in out.splitlines():
        if "lavfi.signalstats.YAVG" in row:
            return float(row.split("=")[1])
    raise AssertionError("no luma found: " + out[-300:])


@NEEDS
class PictureProbeTests(unittest.TestCase):
    def test_a_picture_has_no_duration_and_probe_does_not_crash(self):
        with tempfile.TemporaryDirectory() as d:
            png = Path(d) / "pic.png"
            make(png, ["-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1"])
            info = ingest.probe(png)                 # used to raise KeyError: 'duration'
            self.assertGreaterEqual(info["duration"], 0.0)


@NEEDS
class EndAndFxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        cls.src = cls.dir / "src.mp4"
        make(cls.src, ["-f", "lavfi", "-i", "color=gray:s=320x240:r=25:d=6", "-f", "lavfi", "-i", "sine=d=6",
                       "-shortest", "-pix_fmt", "yuv420p"])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def plan(self, **more):
        base = {"aspect": "9:16", "resolution": 480, "segments": [{"source": str(self.src), "start": 0, "end": 6}]}
        base.update(more)
        return base

    def render(self, name, **more):
        out = self.dir / name
        editor.render(self.plan(**more), out, log=lambda *_: None)
        return out, ingest.probe(out)["duration"]

    def test_end_at_shortens_and_lengthens(self):
        _, short = self.render("short.mp4", end_at=3)
        self.assertAlmostEqual(short, 3, delta=0.2)
        _, long = self.render("long.mp4", end_at=9)
        self.assertAlmostEqual(long, 9, delta=0.3)

    def test_fx_clip_is_kept_and_not_drawn_as_text(self):
        fx = {"label": "blur", "effect": "blur"}
        clean = editor.clean(self.plan(texts=[{"text": "", "start": 1, "end": 4, "fx": fx}]))
        self.assertEqual(len(clean["texts"]), 1)
        self.assertEqual(clean["texts"][0]["fx"]["effect"], "blur")
        self.assertEqual(editor.clean(self.plan(texts=[{"text": "", "start": 1, "end": 4}]))["texts"], [])

    def test_every_effect_and_filter_renders_as_a_clip(self):
        for e in editor.EFFECTS[1:]:
            with self.subTest(effect=e):
                out, _ = self.render("e.mp4", texts=[{"text": "", "start": 1, "end": 3, "fx": {"effect": e}}])
                self.assertTrue(out.is_file())
        out, _ = self.render("f.mp4", texts=[{"text": "", "start": 1, "end": 3, "fx": {"filter": "black and white"}}])
        self.assertTrue(out.is_file())

    def test_fade_clip_dips_to_black_in_the_middle_only(self):
        out, _ = self.render("fade.mp4", texts=[{"text": "", "start": 1, "end": 5, "fx": {"transition": "fadeblack"}}])
        before, middle = mean_luma(out, 0.3), mean_luma(out, 3.0)
        self.assertGreater(before, middle + 40)       # darker in the middle
        self.assertGreater(mean_luma(out, 5.6), middle + 40)   # back to normal after the clip

    def test_fx_clip_only_acts_inside_its_range(self):
        out, _ = self.render("bw.mp4", texts=[{"text": "", "start": 3, "end": 5, "fx": {"effect": "none", "brightness": 0.3}}])
        self.assertGreater(mean_luma(out, 4.0), mean_luma(out, 1.0) + 10)


if __name__ == "__main__":
    unittest.main()


class LocalPackTests(unittest.TestCase):
    """v0.25: adding your own file or zip to the Library (same safe sorting as a GitHub repo)."""

    def test_single_picture_and_zip_and_bad_files(self):
        import zipfile
        from shortsforge import packs
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            png = d / "flame_burst.png"
            png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 50)
            m = packs.add_local(d / "out", str(png))
            self.assertEqual(len(m["items"]), 1)
            z = d / "mine.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("fire.gif", b"GIF89a" + b"0" * 20)
                zf.writestr("run.exe", b"MZ")                      # code is skipped, never extracted
                zf.writestr("../evil.png", b"x")                   # unsafe path is skipped
            m2 = packs.add_local(d / "out", str(z))
            names = [i["file"] for i in m2["items"]]
            self.assertEqual(names, ["fire.gif"])
            self.assertGreaterEqual(m2["skipped"]["code_or_other"], 1)
            with self.assertRaises(ValueError):
                packs.add_local(d / "out", str(d / "missing.zip"))
            bad = d / "tool.exe"
            bad.write_bytes(b"MZ")
            with self.assertRaises(ValueError):
                packs.add_local(d / "out", str(bad))


class LegalPagesTests(unittest.TestCase):
    """v0.25: the legal pages must not contain unfilled [[placeholders]] or an invented personal name/email."""

    def test_no_placeholders_left(self):
        legal = Path(__file__).resolve().parent.parent / "shortsforge" / "app" / "static" / "legal"
        pages = list(legal.glob("*.html"))
        self.assertGreaterEqual(len(pages), 5)
        for page in pages:
            text = page.read_text(encoding="utf-8")
            self.assertNotIn("[[", text, page.name)
            self.assertNotIn("mailto:", text, page.name)


class LibraryAssetsTests(unittest.TestCase):
    """The small black-and-white Library pictures and the new editor pieces are shipped in the page."""

    def test_assets_exist_and_are_wired(self):
        static = Path(__file__).resolve().parent.parent / "shortsforge" / "app" / "static"
        self.assertIn("SF.libIcon", (static / "libicons.js").read_text(encoding="utf-8"))
        js = (static / "editor.js").read_text(encoding="utf-8")
        for needle in ("addFx(", "endDrag", "reshape('collapse')", "paintSecond", "pbar"):
            self.assertIn(needle, js)
        self.assertNotIn("Export ends here", js)
        html = (static / "index.html").read_text(encoding="utf-8")
        for needle in ('id="eCollapse"', 'id="eExpand"', 'id="eGuide"', "Properties"):
            self.assertTrue(needle in html or needle in js, needle)


@NEEDS
class PictureAiPackTests(unittest.TestCase):
    """v0.25: uploaded files are read by the (local) picture AI when there is one; a broken AI never blocks the upload."""

    def test_ai_names_and_sorts_and_failure_is_harmless(self):
        from shortsforge import packs
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            png = d / "x1.png"
            make(png, ["-f", "lavfi", "-i", "color=orange:s=64x64", "-frames:v", "1"])
            seen = []

            def look(system, question, url):
                seen.append(url[:22])
                return 'Sure: {"name": "Orange flame!", "tab": "effects", "what": "an orange glow"}'
            m = packs.add_local(d / "out", str(png), look=look)
            self.assertEqual(m["analysed"], 1)
            self.assertEqual(m["items"][0]["tab"], "effects")
            self.assertEqual(m["items"][0]["name"], "Orange flame")
            self.assertTrue(seen[0].startswith("data:image/png"))

            def broken(*_):
                raise RuntimeError("AI offline")
            m2 = packs.add_local(d / "out", str(png), look=broken)
            self.assertEqual(m2["analysed"], 0)
            self.assertEqual(len(m2["items"]), 1)
            self.assertEqual(packs.add_local(d / "out", str(png))["analysed"], 0)   # no picture AI at all


@NEEDS
class RealCrossFadeTests(unittest.TestCase):
    """v0.25: a transition clip sitting on a cut makes a REAL cross-fade there (frames of both pieces mixed)."""

    def test_dissolve_on_a_cut_mixes_both_pieces_and_only_that_cut(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            red, blue = d / "red.mp4", d / "blue.mp4"
            for f, colour in ((red, "red"), (blue, "blue")):
                make(f, ["-f", "lavfi", "-i", f"color={colour}:s=320x240:r=25:d=4", "-f", "lavfi", "-i", "sine=d=4",
                         "-shortest", "-pix_fmt", "yuv420p"])
            base = {"aspect": "9:16", "resolution": 480,
                    "segments": [{"source": str(red), "start": 0, "end": 4}, {"source": str(blue), "start": 0, "end": 4}]}
            plain = d / "plain.mp4"
            editor.render(base, plain, log=lambda *_: None)
            withfx = d / "fx.mp4"
            editor.render({**base, "texts": [{"text": "", "start": 3, "end": 5, "fx": {"transition": "dissolve"}}]},
                          withfx, log=lambda *_: None)
            self.assertAlmostEqual(ingest.probe(plain)["duration"], 8, delta=0.2)
            self.assertAlmostEqual(ingest.probe(withfx)["duration"], 6.2, delta=0.3)    # the 1.8 s overlap shortens it
            # at the middle of the cross-fade (about 3.1 s) the picture is a mix: its brightness sits between red and blue
            red_l, blue_l, mix = mean_luma(withfx, 1.0), mean_luma(withfx, 5.5), mean_luma(withfx, 3.1)
            self.assertGreater(red_l, blue_l + 20)
            self.assertTrue(blue_l + 8 < mix < red_l - 8, (red_l, mix, blue_l))
            self.assertTrue(withfx.is_file())
