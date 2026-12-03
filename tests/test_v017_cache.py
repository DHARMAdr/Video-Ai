"""
test_v017_cache.py - Clear cache removes temporary files and NEVER exported or original videos.

WHY: you asked for a clear-cache button that is safe for your finished videos.
HOW: a fake output folder with everything the app keeps; check what goes and what stays.
HOW TO IMPROVE: test a symlink pointing outside the folder on Windows too.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shortsforge import cache, pipeline   # noqa: E402


class Cache(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp())
        p = self.out / "Game"
        (p / "work").mkdir(parents=True)
        (p / "clips").mkdir()
        (p / "debug").mkdir()
        for name in ("clips/clip_1.mp4", "work/kills.json", "work/transcript.json", "work/frames.bin", "debug/a.png", "clips/clip_2.part.mp4"):
            (p / name).write_bytes(b"x" * 100)
        (p / "shorts.json").write_text("[]")
        self.video = self.out / "_uploads" / "orig.mp4"
        self.video.parent.mkdir()
        self.video.write_bytes(b"ORIGINAL")
        (p / "project.json").write_text(json.dumps({"video": str(self.video)}))
        (self.out / "Edits" / "clips").mkdir(parents=True)
        (self.out / "Edits" / "clips" / "edit_001.mp4").write_bytes(b"EXPORT")
        (self.out / "Edits" / "shorts.json").write_text("[]")
        (self.out / "_editor" / "strips").mkdir(parents=True)
        (self.out / "_editor" / "strips" / "s.mp4").write_bytes(b"s" * 50)
        (self.out / "_editor" / "draft.json").write_text("{}")
        (self.out / "_editor" / "sequences.json").write_text("{}")

    def tearDown(self):
        shutil.rmtree(self.out, ignore_errors=True)

    def test_clear_removes_only_temporary_files(self):
        before = cache.summary(self.out)["total"]
        self.assertGreater(before, 300)
        done = cache.clear(self.out)
        self.assertEqual(done["freed"], before)
        g = self.out / "Game"
        self.assertTrue((g / "clips" / "clip_1.mp4").exists())            # shots stay
        self.assertTrue((g / "work" / "transcript.json").exists())         # needed for captions
        self.assertTrue((g / "shorts.json").exists() and (g / "project.json").exists())
        self.assertEqual(self.video.read_bytes(), b"ORIGINAL")             # uploads stay
        self.assertEqual((self.out / "Edits" / "clips" / "edit_001.mp4").read_bytes(), b"EXPORT")
        self.assertTrue((self.out / "_editor" / "draft.json").exists())    # editor projects stay
        self.assertTrue((self.out / "_editor" / "sequences.json").exists())
        self.assertFalse((g / "work" / "kills.json").exists())
        self.assertFalse((g / "debug").exists())
        self.assertFalse((g / "clips" / "clip_2.part.mp4").exists())
        self.assertFalse((self.out / "_editor" / "strips").exists())

    def test_downloaded_original_inside_work_is_kept(self):
        g = self.out / "Game"
        dl = g / "work" / "download.mp4"
        dl.write_bytes(b"DOWNLOADED")
        (g / "project.json").write_text(json.dumps({"video": str(dl)}))
        cache.clear(self.out, "Game")
        self.assertEqual(dl.read_bytes(), b"DOWNLOADED")

    def test_one_project_only_and_a_link_is_never_followed(self):
        outside = Path(tempfile.mkdtemp())
        try:
            (outside / "precious.mp4").write_bytes(b"P")
            link = self.out / "Game" / "work" / "evil"
            try:
                os.symlink(outside, link)
            except OSError:
                self.skipTest("links not allowed here")
            cache.clear(self.out, "Game")
            self.assertEqual((outside / "precious.mp4").read_bytes(), b"P")   # nothing outside was removed
            self.assertTrue((self.out / "_editor" / "strips").exists())        # other places not touched by a project clear
        finally:
            shutil.rmtree(outside, ignore_errors=True)


class ProjectNames(unittest.TestCase):
    def test_same_name_different_video_gets_a_new_folder(self):
        out = Path(tempfile.mkdtemp())
        try:
            a = out / "x" / "game.mp4"
            b = out / "y" / "game.mp4"
            for f in (a, b):
                f.parent.mkdir()
                f.write_bytes(b"v")
            first = pipeline._project_folder(out, a)
            first.mkdir()
            (first / "project.json").write_text(json.dumps({"video": str(a)}))
            self.assertEqual(pipeline._project_folder(out, a), first)          # same video: same folder (work is reused)
            second = pipeline._project_folder(out, b)
            self.assertEqual(second.name, "game_2")                              # different video: its own folder
        finally:
            shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
