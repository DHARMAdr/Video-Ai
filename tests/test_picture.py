"""
Tests for black borders (picture.py): everything is measured inside the game picture.

All pictures are drawn here, so no game footage is stored in the project.
HOW TO IMPROVE: add a drawn vertical video with a blurred background once that is supported.
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np

from shortsforge import ingest, killfeed, picture
from shortsforge.config import load_game_profile
from test_game import make_fake_game


def grey(width, height, box, level=120):
    """A black picture with one lit rectangle (x, y, w, h)."""
    image = np.zeros((height, width), np.uint8)
    x, y, w, h = box
    image[y:y + h, x:x + w] = level
    return image


class ContentBox(unittest.TestCase):
    def test_finds_the_picture_inside_borders(self):
        frames = [grey(768, 480, (30, 60, 706, 398))]
        self.assertEqual(picture.content_box(frames, 768, 480), (30, 60, 706, 398))

    def test_a_dark_moment_does_not_shrink_it(self):
        frames = [grey(768, 480, (300, 200, 400, 150)), grey(768, 480, (0, 0, 768, 480))]
        self.assertEqual(picture.content_box(frames, 768, 480), (0, 0, 768, 480))

    def test_all_black_or_tiny_means_the_whole_frame(self):
        self.assertEqual(picture.content_box([grey(640, 360, (0, 0, 0, 0))], 640, 360),
                         (0, 0, 640, 360))
        self.assertEqual(picture.content_box([grey(640, 360, (10, 10, 50, 50))], 640, 360),
                         (0, 0, 640, 360))

    def test_area_built_in_follows_the_picture_but_a_drawn_one_does_not(self):
        info = {"width": 1000, "height": 1000, "picture": [100, 200, 800, 600]}
        roi = [0.5, 0.0, 1.0, 0.5]
        self.assertEqual(picture.area(info, {"roi": roi}), (500, 200, 400, 300))
        self.assertEqual(picture.area(info, {"roi": roi, "roi_of": "frame"}), (500, 0, 500, 500))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class KillsInBorderedVideos(unittest.TestCase):
    """The same drawn game, put inside a vertical video with black above and below."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        wide = cls.tmp / "wide.mp4"
        make_fake_game(wide)
        cls.tall = cls.tmp / "tall.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(wide), "-vf",
                        "scale=1080:608,pad=1080:1920:0:656:black", "-c:v", "libx264",
                        "-preset", "ultrafast", "-crf", "16", "-c:a", "copy", str(cls.tall)],
                       check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_kills_are_found_inside_the_borders(self):
        info = ingest.probe(self.tall)
        box = picture.locate(self.tall, info)["picture"]
        self.assertEqual(box[0], 0)
        self.assertAlmostEqual(box[1], 656, delta=4)
        self.assertAlmostEqual(box[3], 608, delta=6)
        kills = killfeed.detect(self.tall, info, load_game_profile("valorant"), self.tmp / "work",
                                log=lambda *_: None)
        self.assertEqual(len(kills), 4, kills)
        for found, real in zip(kills, [5.0, 8.0, 10.0, 25.0]):
            self.assertAlmostEqual(found, real, delta=0.6)


if __name__ == "__main__":
    unittest.main()
