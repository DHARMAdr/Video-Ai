"""
test_v017_safety.py - checks the v0.17 safety rules and the extra timelines inside one sequence.

WHY: a voice command about cropping once deleted every shot, and an empty list meant "all".
HOW: calls edits / sequences directly with small fake projects (no video needed).
HOW TO IMPROVE: add a test for every new destructive command.
"""
import json
import tempfile
import unittest
from pathlib import Path

from shortsforge import sequences, timeline_ops
from shortsforge.app import edits


def seg(a=0, b=5):
    return {"aspect": "9:16", "resolution": 0, "fit": "crop", "segments": [{"source": "/x/v.mp4", "start": a, "end": b}]}


class Safety(unittest.TestCase):
    def project(self, n=3):
        folder = Path(tempfile.mkdtemp()) / "P"
        (folder / "clips").mkdir(parents=True)
        entries = []
        for i in range(n):
            (folder / "clips" / f"short_{i + 1:02d}.mp4").write_bytes(b"x")
            entries.append({"file": f"short_{i + 1:02d}.mp4", "title": f"C{i + 1}", "start": 0, "end": 3})
        (folder / "shorts.json").write_text(json.dumps(entries))
        return folder

    def test_empty_list_never_means_all(self):
        folder = self.project()
        for bad in (None, [], ()):
            with self.assertRaises(ValueError):
                edits.delete_clips(folder, bad)
        self.assertEqual(len(json.loads((folder / "shorts.json").read_text())), 3)

    def test_all_must_be_explicit(self):
        folder = self.project()
        self.assertEqual(edits.delete_clips(folder, None, all_clips=True), 3)

    def test_some_by_number(self):
        folder = self.project()
        self.assertEqual(edits.delete_clips(folder, [2]), 1)
        self.assertEqual(len(json.loads((folder / "shorts.json").read_text())), 2)


class Timelines(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp())
        timeline_ops.Draft(self.out)._save(seg())

    def test_new_copy_switch_are_independent(self):
        sequences.timeline_new(self.out, copy=True)            # Timeline 2 = a copy of Timeline 1
        d = timeline_ops.Draft(self.out)
        tl = d.load(); tl["segments"][0]["end"] = 9; d._save(tl)  # change only the copy
        rows = sequences.listing(self.out)["timelines"]
        self.assertEqual([r["name"] for r in rows], ["Timeline 1", "Timeline 2 copy"])
        self.assertEqual(len(rows), 2)
        sequences.timeline_switch(self.out, 1)
        self.assertEqual(timeline_ops.Draft(self.out).load()["segments"][0]["end"], 5)   # the original is untouched
        sequences.timeline_switch(self.out, 2)
        self.assertEqual(timeline_ops.Draft(self.out).load()["segments"][0]["end"], 9)

    def test_many_timelines_and_delete(self):
        for _ in range(11):
            sequences.timeline_new(self.out)
        self.assertEqual(len(sequences.listing(self.out)["timelines"]), 12)
        sequences.timeline_delete(self.out, 12)
        self.assertEqual(len(sequences.listing(self.out)["timelines"]), 11)

    def test_last_timeline_cannot_be_deleted(self):
        with self.assertRaises(ValueError):
            sequences.timeline_delete(self.out, 1)

    def test_other_sequence_unaffected(self):
        sequences.new(self.out, "Second")
        sequences.timeline_new(self.out)
        sequences.switch(self.out, "Sequence 1")
        self.assertEqual(len(sequences.listing(self.out)["timelines"]), 1)


if __name__ == "__main__":
    unittest.main()


class Approved(unittest.TestCase):
    def test_records_once_and_summarises(self):
        from shortsforge import approved
        out = Path(tempfile.mkdtemp())
        proj = out / "P"
        proj.mkdir()
        entries = [{"file": "a.mp4", "start": 0, "end": 20, "score": {"total": 60}, "title": "A"},
                   {"file": "b.mp4", "start": 30, "end": 50, "score": {"total": 80}, "title": "B"}]
        self.assertEqual(approved.record(proj, entries), 2)
        self.assertEqual(approved.record(proj, entries), 0)            # saving again adds nothing
        s = approved.summary(out)
        self.assertEqual((s["count"], s["typical_length"], s["average_score"]), (2, 20.0, 70.0))
        self.assertIsNone(approved.preferred_length(out))              # too few shots to trust
        self.assertTrue(approved.forget(out))
        self.assertEqual(approved.summary(out)["count"], 0)


class AppIcon(unittest.TestCase):
    def test_custom_icon_roundtrip(self):
        import io
        from PIL import Image
        from shortsforge.app import appicon
        out = Path(tempfile.mkdtemp())
        buf = io.BytesIO()
        Image.new("RGB", (300, 200), "red").save(buf, "PNG")
        appicon.save_custom(out, buf.getvalue())
        self.assertTrue(appicon.is_custom(out))
        self.assertEqual(Image.open(appicon.current_png(out)).size, (512, 512))
        appicon.reset(out)
        self.assertFalse(appicon.is_custom(out))
        with self.assertRaises(ValueError):
            appicon.save_custom(out, b"not a picture")

    def test_built_in_icon_has_no_watermark_file_and_is_square(self):
        from PIL import Image
        from shortsforge.app import appicon
        img = Image.open(appicon.STATIC / "icon.png")
        self.assertEqual(img.size[0], img.size[1])
        px = img.convert("RGBA").getpixel((img.width - 60, img.height - 60))   # where the tool star sat
        self.assertEqual(px[3], 0)                                              # transparent: nothing drawn there
