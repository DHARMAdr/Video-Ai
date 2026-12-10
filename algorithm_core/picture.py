"""
picture.py - finds the real GAME PICTURE inside a video that has black borders.

WHY it exists:
    Many recordings, streams and Shorts do not fill the whole frame: there is a black frame
    around the game, or black above and below it in a vertical video. All our measurements
    ("the kill feed is top right", "a feed line is 40 pixels tall at 1080p", "this name touches
    the right edge, so it is a death") are about the GAME picture, not about the black around it.
    Measuring from the black frame made kill finding miss kills and count deaths as kills.

HOW it works:
    1. Look at a dozen pictures spread over the video.
    2. In each, find the rows and columns that are not (almost) completely black.
    3. Join them all: a part counts as game picture if it was ever lit. So one dark scene
       cannot shrink the picture.
    4. Only trim real borders. If what is left looks too small, use the whole frame.

HONEST LIMITS:
    - Only BLACK borders are found. A blurred background, a webcam frame or stream artwork
      around the game is treated as part of the picture (draw the kill-feed area yourself then).
    - Words written in a black border count as picture, which keeps the whole frame.

HOW TO IMPROVE:
    - Find borders of any plain colour, and blurred backgrounds, by looking for sharp edges
      that stay in the same place all through the video.
"""

import subprocess

import numpy as np

DARK = 32               # a pixel darker than this (0-255) counts as black
LIT_SHARE = 0.04        # a row or column is "picture" when this share of it is not black
SAMPLES = 12            # how many moments of the video we look at
MIN_BORDER = 0.012      # thinner borders than this are ignored
MIN_KEPT = 0.25         # never trim to less than this share of the frame's width or height


def roi_box(src_w: int, src_h: int, roi) -> tuple:
    """Turn the ROI fractions (0-1) into pixel numbers: (x, y, width, height)."""
    x0, y0, x1, y1 = roi
    x, y = int(x0 * src_w), int(y0 * src_h)
    w = min(max(16, int((x1 - x0) * src_w)), src_w - x)
    h = min(max(16, int((y1 - y0) * src_h)), src_h - y)
    return x, y, w // 2 * 2, h // 2 * 2          # even numbers are safest for ffmpeg


def content_box(frames, width: int, height: int) -> tuple:
    """(x, y, w, h) of the picture, from grey frames of size width x height."""
    rows, cols = np.zeros(height, bool), np.zeros(width, bool)
    for gray in frames:
        lit = gray > DARK
        rows |= lit.mean(axis=1) >= LIT_SHARE
        cols |= lit.mean(axis=0) >= LIT_SHARE
    whole = (0, 0, width, height)
    if not rows.any() or not cols.any():
        return whole
    y0, y1 = int(rows.argmax()), height - int(rows[::-1].argmax())
    x0, x1 = int(cols.argmax()), width - int(cols[::-1].argmax())
    if x0 < width * MIN_BORDER:
        x0 = 0
    if width - x1 < width * MIN_BORDER:
        x1 = width
    if y0 < height * MIN_BORDER:
        y0 = 0
    if height - y1 < height * MIN_BORDER:
        y1 = height
    if x1 - x0 < width * MIN_KEPT or y1 - y0 < height * MIN_KEPT:
        return whole
    return x0, y0, x1 - x0, y1 - y0


def sample_frames(video, info: dict):
    """Grey pictures spread over the video (full size)."""
    width, height = info["width"], info["height"]
    duration = max(0.0, float(info.get("duration") or 0.0))
    for i in range(SAMPLES):
        at = duration * (i + 0.5) / SAMPLES
        done = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-ss", f"{at:.3f}",
                               "-i", str(video), "-frames:v", "1", "-an", "-sn",
                               "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                              capture_output=True)
        if len(done.stdout) >= width * height:
            yield np.frombuffer(done.stdout[:width * height], np.uint8).reshape(height, width)


def locate(video, info: dict) -> dict:
    """A copy of `info` that also says where the game picture is (info["picture"])."""
    if info.get("picture"):
        return info
    box = content_box(sample_frames(video, info), info["width"], info["height"])
    return {**info, "picture": list(box)}


def picture_of(info: dict) -> tuple:
    """(x, y, w, h) of the game picture; the whole frame when nobody looked."""
    return tuple(info.get("picture") or (0, 0, info["width"], info["height"]))


def area(info: dict, gp: dict) -> tuple:
    """The kill-feed area in source pixels: (x, y, width, height).

    The built-in area is a part of the GAME PICTURE. An area YOU drew (roi_of == "frame") is
    a part of the whole video, because that is what you saw when you drew it.
    """
    if gp.get("roi_of") == "frame":
        return roi_box(info["width"], info["height"], gp["roi"])
    px, py, pw, ph = picture_of(info)
    x, y, w, h = roi_box(pw, ph, gp["roi"])
    return px + x, py + y, w, h
