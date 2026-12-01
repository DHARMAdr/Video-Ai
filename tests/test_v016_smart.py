"""
test_v016_smart.py - automatic action shots: sustained fights win, empty stretches are skipped.

WHY: only 1 of 5 automatic shots was good. A lone loud bang or a quiet stretch must not become a shot.
HOW: made-up clue lines (no video needed) go through pick_moments.
HOW TO IMPROVE: replay real clue files from the Sample1 stream.
"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shortsforge import smart   # noqa: E402


def clues(n, fights=(), bang=None):
    z = np.zeros(n)
    c = {k: z.copy() for k in ("shots", "loud", "motion", "feed", "total")}
    for a, b in fights:                                   # seconds
        i, j = int(a / smart.HOP), int(b / smart.HOP)
        c["shots"][i:j:2] = 1; c["loud"][i:j] = .7; c["motion"][i:j] = .6; c["feed"][i + 4:i + 8] = 1
    if bang is not None:
        c["shots"][int(bang / smart.HOP)] = 1; c["loud"][int(bang / smart.HOP)] = 1
    total = sum(smart.WEIGHTS[k] * c[k] for k in smart.WEIGHTS)
    c["total"] = np.convolve(total, np.ones(7) / 7, mode="same")
    return c


class Pick(unittest.TestCase):
    def test_fights_are_picked_and_empty_parts_are_not(self):
        n = 600 * 2
        got = smart.pick_moments(clues(n, fights=[(100, 118), (300, 320)]), 600, 5)
        self.assertEqual(len(got), 2)                      # asked for 5, only 2 real fights: no filler
        starts = [p["start"] for p in got]
        self.assertTrue(90 <= starts[0] <= 110 and 290 <= starts[1] <= 312, starts)

    def test_one_lone_bang_is_not_a_shot(self):
        self.assertEqual(smart.pick_moments(clues(1200, bang=200), 600, 5), [])

    def test_silent_video_gives_nothing(self):
        self.assertEqual(smart.pick_moments(clues(1200), 600, 5), [])


if __name__ == "__main__":
    unittest.main()
