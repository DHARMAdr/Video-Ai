"""
test_v018_editor.py - timelines side by side, moving a part between timelines, Media tab list, typo help, spell check.

WHY: v0.18 added these; each one must keep working.
HOW: small direct calls on the python modules (no server needed except the thumbnail check).
HOW TO IMPROVE: add a test for dragging pieces between timeline rows once that exists.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import sequences  # noqa: E402
from shortsforge.app import fuzzy, router  # noqa: E402


def make_video(path, seconds=30):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate=25:duration={seconds}",
                    "-pix_fmt", "yuv420p", "-preset", "ultrafast", str(path)], check=True)


class Timelines(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        self.video = self.out / "long.mp4"
        make_video(self.video)
        tl = {"aspect": "9:16", "resolution": 360, "segments": [{"source": str(self.video), "start": 0, "end": 30}]}
        sequences.add_sequence(self.out, "Seq A", tl)
        sequences.timeline_new(self.out, "Second")
        sequences.timeline_switch(self.out, 1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_listing_has_bars_for_stacked_rows(self):
        rows = sequences.listing(self.out)["timelines"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["bars"], [[0.0, 30.0]])
        self.assertEqual(rows[1]["bars"], [])

    def test_copy_part_to_other_timeline_keeps_source(self):
        sequences.move_to_timeline(self.out, 2, 10, 20, cut=False)
        rows = sequences.listing(self.out)["timelines"]
        self.assertAlmostEqual(rows[0]["seconds"], 30, delta=0.2)
        self.assertAlmostEqual(rows[1]["seconds"], 10, delta=0.2)

    def test_move_part_removes_it_from_source(self):
        sequences.move_to_timeline(self.out, 2, 10, 20, cut=True)
        rows = sequences.listing(self.out)["timelines"]
        self.assertAlmostEqual(rows[0]["seconds"], 20, delta=0.2)
        self.assertAlmostEqual(rows[1]["seconds"], 10, delta=0.2)

    def test_bad_requests(self):
        with self.assertRaises(ValueError):
            sequences.move_to_timeline(self.out, 1, 1, 2)          # same timeline
        with self.assertRaises(ValueError):
            sequences.move_to_timeline(self.out, 2, 5, 5)          # empty range

    def test_used_media_skips_deleted_files(self):
        names = [m["name"] for m in sequences.used_media(self.out)]
        self.assertEqual(names, ["long.mp4"])
        self.video.unlink()
        self.assertEqual(sequences.used_media(self.out), [])


class Words(unittest.TestCase):
    def test_typos_and_polite_words(self):
        for text, intent in (("opn the editr", "screen"), ("hey forge can you trim clip 2 from 2 to 6 for me", "trim"),
                             ("could you please combinee all shotz", "combine")):
            found = None
            for v in fuzzy.variants(text):
                found = (router.parse(v) or {}).get("intent")
                if found:
                    break
            self.assertEqual(found, intent, text)

    def test_forge_is_not_changed_to_forget(self):
        self.assertEqual(fuzzy.fix_typos("forge combine"), "forge combine")

    def test_quotes_are_untouched(self):
        self.assertIn('"Jettt acee"', fuzzy.fix_typos('title it "Jettt acee" please'))

    def test_spell_check(self):
        if not fuzzy.available():
            self.skipTest("pyspellchecker not installed")
        bad = [m["word"] for m in fuzzy.check("Helo wrld gaming clip")]
        self.assertEqual(bad, ["Helo", "wrld"])
        self.assertIn("World", fuzzy.suggest("Wrld"))


if __name__ == "__main__":
    unittest.main()


class MoveEverything(unittest.TestCase):
    def test_moving_the_whole_timeline_leaves_it_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            video = out / "v.mp4"
            make_video(video, 6)
            sequences.add_sequence(out, "S", {"aspect": "9:16", "resolution": 360, "segments": [{"source": str(video), "start": 0, "end": 6}]})
            sequences.timeline_new(out, "Two")
            sequences.timeline_switch(out, 1)
            sequences.move_to_timeline(out, 2, 0, 6, cut=True)
            rows = sequences.listing(out)["timelines"]
            self.assertEqual(rows[0]["seconds"], 0)
            self.assertAlmostEqual(rows[1]["seconds"], 6, delta=0.2)


class NewUiPiecesExist(unittest.TestCase):
    """Cheap guard: the v0.18.1 UI pieces must stay in the shipped files.
    (Real behaviour was checked in a browser mock; this only stops them being deleted by accident.)"""

    def _read(self, name):
        from pathlib import Path
        import shortsforge
        return (Path(shortsforge.__file__).parent / "app" / "static" / name).read_text(encoding="utf-8")

    def test_page_has_menu_bar_and_underlines(self):
        html = self._read("index.html")
        self.assertIn("menubar", html)
        self.assertIn("spellback", html)

    def test_editor_has_row_drag_and_inspector_groups(self):
        js = self._read("editor.js")
        self.assertIn("tl_move", js)
        self.assertIn("groupInspector", js)
