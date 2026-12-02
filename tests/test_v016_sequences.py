"""
test_v016_sequences.py - several timelines in one editor: copy a range, paste it, export each one.

WHY: you wanted CapCut-like separate small timelines to make several shorts from several long videos.
HOW: real ffmpeg videos, the real sequences module and the real chat router.
HOW TO IMPROVE: add overlays/texts to the clipboard.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import ingest, sequences, timeline_ops   # noqa: E402
from shortsforge.app import router   # noqa: E402


class Sequences(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.v1, self.v2 = self.tmp / "one.mp4", self.tmp / "two.mp4"
        for v in (self.v1, self.v2):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=20",
                            "-f", "lavfi", "-i", "sine=duration=20", "-shortest", "-pix_fmt", "yuv420p", str(v)], check=True)
        self.out = self.tmp / "out"
        self.draft = timeline_ops.Draft(self.out)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_copy_paste_between_sequences_and_export_each(self):
        self.draft.apply(timeline_ops.add_video, str(self.v1))
        sequences.copy_range(self.out, 2, 6)
        sequences.new(self.out, "Short A")
        self.assertEqual(self.draft.load()["segments"], [])           # a fresh, empty timeline
        sequences.paste_here(self.out)
        seg = self.draft.load()["segments"][0]
        self.assertEqual(seg["source"], str(self.v1))                  # original video, not a copy
        self.assertAlmostEqual(seg["end"] - seg["start"], 4, delta=0.1)
        sequences.new(self.out, "Short B")
        self.draft.apply(timeline_ops.add_video, str(self.v2), 5, 8)
        rows = sequences.listing(self.out)["sequences"]
        self.assertEqual([r["name"] for r in rows], ["Sequence 1", "Short A", "Short B"])
        sequences.switch(self.out, "Sequence 1")                       # switching loses nothing
        self.assertAlmostEqual(timeline_ops.total_length(self.draft.load()), 20, delta=0.1)
        done = sequences.export_all(self.out, log=lambda *_: None)
        self.assertEqual(len(done["files"]), 3)
        lengths = sorted(round(ingest.length_of(self.out / f)) for f in done["files"])
        self.assertEqual(lengths, [3, 4, 20])

    def test_cut_removes_the_range(self):
        self.draft.apply(timeline_ops.add_video, str(self.v1))
        sequences.copy_range(self.out, 5, 10, cut=True)
        self.assertAlmostEqual(timeline_ops.total_length(self.draft.load()), 15, delta=0.1)
        self.assertEqual(sequences.listing(self.out)["clipboard"], 1)

    def test_errors_are_plain(self):
        for call in (lambda: sequences.paste_here(self.out), lambda: sequences.copy_range(self.out, 1, 2),
                     lambda: sequences.switch(self.out, "nope"), lambda: sequences.delete(self.out, "s1")):
            with self.assertRaises(ValueError):
                call()

    def test_chat_commands(self):
        for text, action in (("new sequence called Reel one", "new"), ("switch to sequence 2", "switch"),
                             ("copy from 0:10 to 0:20", "copy"), ("paste it here", "paste"),
                             ("export all sequences", "export_all"), ("delete sequence 3", "delete")):
            got = router.parse(text)
            self.assertEqual((got["tool"], got["args"]["action"]), ("editor_sequence", action), text)
        self.assertEqual(router.parse("new sequence called Reel one")["args"]["name"], "Reel one")
        self.assertEqual(router.parse("cut 0:10 to 0:20 to the clipboard")["args"]["action"], "cut")
        self.assertEqual(router.parse("cut 2 to 6 seconds")["tool"], "editor_keep_range")   # old meaning kept


if __name__ == "__main__":
    unittest.main()
