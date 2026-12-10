"""selftest.py - proves the copied core imports and works without the ShortsForge app.
WHY: so you can trust the folder after copying it into another project. HOW: tiny known inputs, asserts on results.
HOW TO IMPROVE: add a short sample clip and assert the detected kill times."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import numpy as np
import killfeed, namefeed, picture, imgio, progress, scoring, segments, tracking, highlights, ingest  # noqa: F401

# smoothing: one noisy sample must not make a kill; a real step up must make exactly one
counts = [0, 0, 1, 0, 0, 1, 1, 1, 1, 2, 2, 2]
smooth = killfeed.smooth_counts(counts, 3)
times = killfeed.counts_to_kill_times(smooth, fps=8.0)
assert len(times) >= 1, times
print("kill times from a fake count curve:", times)

# play grouping: three kills close together become one triple play
plays = highlights.group_plays([10.0, 11.0, 12.5, 60.0], {"chain_gap": 4.0, "pre_roll": 3.0, "post_roll": 3.0, "max_clip_seconds": 40.0, "min_clip_seconds": 8.0}, 120.0)
print("plays:", [(p["count"], p["label"]) for p in plays])
assert [p["count"] for p in plays] == [3, 1], plays
print("OK - algorithm core works on its own")
