"""
killfeed.py - finds the moments YOU got a kill by watching the game's kill feed.

WHY it exists:
    A gameplay video has no speech to analyse, so the "viral moment" is the kill itself.
    In Valorant, every kill adds a row to the kill feed (top-right corner), and the rows for
    YOUR kills are drawn with a coloured highlight. If we can count those highlighted rows
    over time, every time the count goes UP a new kill just happened.

HOW it works (step by step):
    1. ffmpeg crops only the kill-feed area (the "ROI" = region of interest), samples it a few
       times per second (default 8) and shrinks it. This is the slow part, so we let ffmpeg do
       it instead of Python. It sends raw pixels to us.
    2. For each sample we make a "mask": which pixels have the highlight colour (hue,
       saturation, brightness are tested - see viral/game profile `highlight`).
    3. We look at the mask row by row. A kill-feed entry looks like a wide, horizontal bar that
       touches the RIGHT edge. Scan-lines that match are grouped into "bands"; each band about
       one row tall = one kill-feed entry. (Taller bands count as several merged entries.)
       Bands that are too tall (a full-screen red flash) are thrown away as false alarms.
    4. We smooth the count over time (median of 3 samples) so one noisy frame can't fake a kill.
    5. Every increase of the smoothed count = one kill at that time.

HONEST LIMITS:
    - The default colours/area are a best guess. HUD scale, resolution, colour-blind mode and
      game updates can change them. Run `python -m shortsforge calibrate ...` on a frame of
      YOUR footage to check and fix them (takes 2 minutes).
    - If a feed row disappears in the same 1/8 second that another appears, one kill is missed.
    - It cannot tell a kill from an assist if both use the same highlight.

HOW TO IMPROVE:
    - Track each row by its colour signature so a "swap" can never hide a kill.
    - Read the player name/agent icon with OCR or template matching to separate kills / deaths.
    - Add the kill SOUND as a second, independent signal and keep only kills seen by both.
    - Support other games by adding a new profile in games/ (Apex, CS2, Fortnite, ...).
"""

import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

from . import progress
from .imgio import draw_hlines, enlarge, write_png
from .picture import area, locate, picture_of, roi_box  # noqa: F401 (roi_box is used elsewhere)

# Keys of the game profile that change the detection result. If any of them change,
# the cached result on disk is thrown away and detection runs again.
_SIGNATURE_KEYS = ("roi", "scan_fps", "scan_width", "scan_height", "row_height_ref",
                   "highlight", "min_row_fill", "right_edge_frac", "right_edge_fill",
                   "min_band_fraction", "max_band_rows", "max_rows", "smooth_window",
                   "method", "style", "name_template_id", "name_threshold", "victim_gap",
                   "name_fps", "roi_of", "bar_colour", "min_start_fill", "min_bar_fill",
                   "min_run_rows", "line_gap", "line_value", "line_contrast", "min_edge_colour")


def row_height_scaled(info: dict, gp: dict) -> float:
    """How tall (in scaled sample pixels) one kill-feed row is."""
    _, _, _, ch = area(info, gp)
    # A row is ~40 px tall in a 1080p game picture; scale for other sizes, then for our resize.
    return gp["row_height_ref"] * (picture_of(info)[3] / 1080.0) * (gp["scan_height"] / ch)


def scan_frames(video, info: dict, gp: dict, start: float = 0.0, duration=None):
    """Yield small RGB pictures (numpy arrays) of the kill-feed area, `scan_fps` per second."""
    x, y, w, h = area(info, gp)
    out_w, out_h = gp["scan_width"], gp["scan_height"]
    vf = f"fps={gp['scan_fps']},crop={w}:{h}:{x}:{y},scale={out_w}:{out_h}:flags=area"
    cmd = ["ffmpeg", "-v", "error", "-nostdin"]
    if start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(video)]
    if duration is not None:
        cmd += ["-t", f"{duration:.3f}"]
    cmd += ["-an", "-sn", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frame_bytes = out_w * out_h * 3
    produced = 0
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)      # blocks until a whole picture arrives
            if len(buf) < frame_bytes:
                break
            produced += 1
            if produced % 25 == 0:                   # now and then: honour Cancel / Pause and move the progress bar
                progress.checkpoint()
                total_seconds = duration if duration is not None else max(0.0, float(info.get("duration", 0)) - start)
                if total_seconds:
                    progress.report(produced / max(1.0, total_seconds * gp["scan_fps"]), "Looking for kills")
            yield np.frombuffer(buf, dtype=np.uint8).reshape(out_h, out_w, 3)
    finally:
        proc.kill()                                  # always stop ffmpeg, even on errors
        proc.wait()
        proc.stdout.close()                          # release the pipe (avoids a warning)
    if produced == 0:
        raise RuntimeError("ffmpeg produced no frames. Is the video path correct and readable?")


def rgb_to_hsv(rgb):
    """Convert an RGB picture to hue (0-360), saturation (0-1), value/brightness (0-1)."""
    x = rgb.astype(np.float32) / 255.0
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    mx, mn = x.max(axis=-1), x.min(axis=-1)
    d = mx - mn
    hue = np.zeros_like(mx)
    nz = d > 1e-6                                    # grey pixels have no hue
    is_r = nz & (mx == r)
    is_g = nz & (mx == g) & ~is_r
    is_b = nz & ~is_r & ~is_g
    hue[is_r] = ((g - b)[is_r] / d[is_r]) % 6
    hue[is_g] = (b - r)[is_g] / d[is_g] + 2
    hue[is_b] = (r - g)[is_b] / d[is_b] + 4
    hue *= 60.0
    sat = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0.0)
    return hue, sat, mx


def highlight_mask(rgb, hl: dict, hsv=None):
    """True where a pixel has the 'my kill' highlight colour.

    hsv: pass rgb_to_hsv(rgb) when you already have it (it is the slow part).
    """
    hue, sat, val = hsv or rgb_to_hsv(rgb)
    in_hue = np.zeros(hue.shape, dtype=bool)
    for lo, hi in hl["hue_ranges"]:                  # several ranges because red wraps around 360
        in_hue |= (hue >= lo) & (hue <= hi)
    return in_hue & (sat >= hl["min_saturation"]) & (val >= hl["min_value"])


def find_rows(mask, gp: dict, row_h: float) -> list:
    """Find kill-feed entries in a mask. Returns a list of (y_start, y_end, number_of_rows)."""
    fill = mask.mean(axis=1)                         # share of matching pixels on each scan-line
    edge_n = max(1, int(mask.shape[1] * gp["right_edge_frac"]))
    edge = mask[:, -edge_n:].mean(axis=1)            # same, but only the right-hand edge
    active = (fill >= gp["min_row_fill"]) & (edge >= gp["right_edge_fill"])

    bands, y, total = [], 0, len(active)
    while y < total:
        if not active[y]:
            y += 1
            continue
        y2 = y
        while y2 + 1 < total and active[y2 + 1]:
            y2 += 1                                  # extend the band downwards
        height = y2 - y + 1
        if height >= row_h * gp["min_band_fraction"]:        # ignore thin specks
            rows = max(1, int(round(height / row_h)))
            if rows <= gp["max_band_rows"]:                  # ignore giant flashes
                bands.append((y, y2, rows))
        y = y2 + 1
    return bands


def find_border_rows(mask, gp: dict, row_h: float) -> list:
    """Find entries that are marked by a thin coloured OUTLINE instead of a filled bar.

    WHY: some games draw only a bright border around YOUR kill-feed line.
    HOW: look for thin horizontal lines of the colour, then pair a top line with a bottom line
    that is about one row lower. Each pair is one entry.
    HOW TO IMPROVE: also check the left and right sides of the rectangle.
    """
    fill = mask.mean(axis=1)
    active = fill >= gp.get("min_line_fill", 0.18)
    lines, y, total = [], 0, len(active)
    while y < total:
        if active[y]:
            y2 = y
            while y2 + 1 < total and active[y2 + 1]:
                y2 += 1
            if y2 - y + 1 <= max(3, row_h * 0.35):          # thin = a line, not a filled area
                lines.append((y + y2) / 2.0)
            y = y2 + 1
        else:
            y += 1
    bands, i = [], 0
    while i < len(lines) - 1:
        gap = lines[i + 1] - lines[i]
        if 0.55 * row_h <= gap <= 1.35 * row_h:
            bands.append((int(lines[i]), int(lines[i + 1]), 1))
            i += 2
        else:
            i += 1
    return bands


def longest_run(line, max_gap: int) -> tuple:
    """(start, end) of the longest stretch of True on one scan-line, ignoring small holes."""
    xs = np.flatnonzero(line)
    if len(xs) == 0:
        return 0, 0
    breaks = np.flatnonzero(np.diff(xs) > max_gap + 1)
    starts = np.concatenate(([xs[0]], xs[breaks + 1]))
    ends = np.concatenate((xs[breaks], [xs[-1]])) + 1
    best = int(np.argmax(ends - starts))
    return int(starts[best]), int(ends[best])


def thin_bright_lines(frame, reach: int, min_value: float, contrast: float):
    """True where a pixel is part of a thin bright horizontal line: brighter than both the
    pixel `reach` above it and the pixel `reach` below it."""
    value = frame.max(axis=2).astype(np.float32) / 255.0
    above = np.concatenate((value[:reach], value[:-reach]))
    below = np.concatenate((value[reach:], value[-reach:]))
    return (value >= min_value) & (value - np.maximum(above, below) >= contrast)


def find_outline_rows(frame, gp: dict, row_h: float) -> list:
    """Find YOUR kill-feed lines in a game that puts a FRAME around them (Valorant).

    WHY: Valorant draws a thin pale frame around your own kill line. Its left end (around your
         portrait) is yellow, then it fades to almost white. Other players' lines have none.
         There is too little yellow to find it by colour alone.
    HOW: 1. mark pixels that belong to a thin bright horizontal line;
         2. long stretches of them on one scan-line are possible frame edges;
         3. pair a top edge with a bottom edge one row lower that starts at about the same place;
         4. keep the pair only if the left end is yellow (gp["highlight"]) and the team colour
            of the line is there too (gp["bar_colour"]). This rejects walls and menus.
    HOW TO IMPROVE: read the victim side to tell which enemy it was; handle the colour-blind
         bar colours automatically.
    """
    reach = max(2, int(round(row_h * 0.1)))
    edges = thin_bright_lines(frame, reach, gp.get("line_value", 0.6), gp.get("line_contrast", 0.08))
    height, width = edges.shape
    gap = int(gp.get("line_gap", 4))
    min_len = gp.get("min_run_rows", 1.6) * row_h
    # Most scan-lines have almost no such pixels; skipping them keeps long videos fast.
    enough = edges.sum(axis=1) >= min_len * 0.5
    runs = [longest_run(edges[y], gap) if enough[y] else (0, 0) for y in range(height)]
    lines, y = [], 0                                   # [(y, x0, x1)] one per frame edge
    while y < height:
        if runs[y][1] - runs[y][0] < min_len:
            y += 1
            continue
        y2 = y
        while y2 + 1 < height and runs[y2 + 1][1] - runs[y2 + 1][0] >= min_len:
            y2 += 1
        best = max(range(y, y2 + 1), key=lambda i: runs[i][1] - runs[i][0])
        lines.append((float(best), runs[best][0], runs[best][1]))
        y = y2 + 1

    if len(lines) < 2:                                 # no frame possible: stop early (fast)
        return []
    hsv = rgb_to_hsv(frame)
    yellow = highlight_mask(frame, gp["highlight"], hsv)
    bar = gp.get("bar_colour")
    bar_mask = highlight_mask(frame, bar, hsv) if bar else None
    # The feed is right-aligned: a real line is still coloured at the right end of the area.
    coloured = (hsv[1] >= 0.35) & (hsv[2] >= 0.35)
    edge_n = max(1, int(width * gp["right_edge_frac"]))
    bands, used = [], set()
    for i, (top, left, right) in enumerate(lines):
        if i in used:
            continue
        for j in range(i + 1, len(lines)):
            bottom, left2, right2 = lines[j]
            if bottom - top > 1.35 * row_h:
                break
            overlap = min(right, right2) - max(left, left2)
            if j in used or bottom - top < 0.6 * row_h \
                    or overlap < 0.5 * min(right - left, right2 - left2):
                continue
            y0, y1 = max(0, int(top) - 1), min(height, int(bottom) + 2)
            x0 = max(left, left2)
            start = yellow[y0:y1, max(0, int(x0 - row_h)):min(width, int(x0 + 1.5 * row_h))]
            if start.mean() < gp.get("min_start_fill", 0.03):
                continue
            if bar_mask is not None and \
                    bar_mask[y0:y1, x0:min(width, int(x0 + 6 * row_h))].mean() < gp.get("min_bar_fill", 0.12):
                continue
            if coloured[y0:y1, -edge_n:].mean() < gp.get("min_edge_colour", 0.15):
                continue
            bands.append((int(top), int(bottom), 1))
            used.update((i, j))
            break
    return bands


def rows_in_frame(frame, gp: dict, row_h: float) -> list:
    """The highlighted entries of one picture: style 'fill' bar, 'border' or 'outline'."""
    if gp.get("style") == "outline":
        return find_outline_rows(frame, gp, row_h)
    mask = highlight_mask(frame, gp["highlight"])
    finder = find_border_rows if gp.get("style") == "border" else find_rows
    return finder(mask, gp, row_h)


def smooth_counts(counts, window: int):
    """Median filter: each value becomes the middle of itself and its neighbours."""
    counts = np.asarray(counts, dtype=np.int32)
    if window <= 1 or len(counts) < window:
        return counts
    pad = window // 2
    padded = np.pad(counts, (pad, pad), mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, window)
    return np.median(windows, axis=1).astype(np.int32)


def counts_to_kill_times(counts, fps: float, start: float = 0.0) -> list:
    """Every increase of the row count is a kill. Returns a list of times in seconds."""
    kills, previous = [], 0
    for i, c in enumerate(counts):
        if c > previous:
            kills.extend([round(start + i / fps, 2)] * int(c - previous))
        previous = int(c)
    return kills


def _signature(gp: dict, info: dict) -> str:
    """A fingerprint of the settings + video, used to know if the cache is still valid."""
    payload = {k: gp.get(k) for k in _SIGNATURE_KEYS}
    payload["measure"] = 2                 # raise this when the way of measuring changes
    payload["video"] = [info["width"], info["height"], round(info["duration"], 1)]
    return hashlib.md5(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def detect(video, info: dict, gp: dict, work_dir: Path, log=print,
           debug_dir=None, force: bool = False) -> list:
    """Scan the whole video and return the list of kill times (seconds)."""
    work_dir.mkdir(parents=True, exist_ok=True)
    cache = work_dir / "killfeed.json"
    signature = _signature(gp, info)
    if cache.exists() and not force and not debug_dir:
        data = json.loads(cache.read_text())
        if data.get("signature") == signature:
            log("Using cached kill-feed scan.")
            return data["kills"]

    info = locate(video, info)                       # leave black borders out of every measure
    if gp.get("method") == "name":                   # you taught the app your name (teach.py)
        from . import namefeed
        kills = namefeed.detect(video, info, gp, log=log)
        log(f"Found {len(kills)} kill(s).")
        cache.write_text(json.dumps({"signature": signature, "kills": kills}))
        return kills

    fps = gp["scan_fps"]
    row_h = row_height_scaled(info, gp)
    expected = max(1, int(info["duration"] * fps))
    counts, stash, previous, next_report = [], {}, 0, 0.1
    log("Scanning the kill feed (this is the slow step) ...")

    for i, frame in enumerate(scan_frames(video, info, gp)):
        bands = rows_in_frame(frame, gp, row_h)
        n = min(sum(b[2] for b in bands), gp["max_rows"])
        counts.append(n)
        if debug_dir and n > previous:               # remember the picture for the debug folder
            stash[i] = (frame.copy(), bands)
        previous = n
        if i / expected >= next_report:
            log(f"  ... {int(next_report * 100)}%")
            next_report += 0.1

    smooth = smooth_counts(counts, gp["smooth_window"])
    kills = counts_to_kill_times(smooth, fps)
    log(f"Found {len(kills)} kill(s).")

    if debug_dir:
        _write_debug(debug_dir, smooth, kills, stash, fps)

    cache.write_text(json.dumps({"signature": signature, "kills": kills}))
    return kills


def _write_debug(debug_dir: Path, smooth, kills: list, stash: dict, fps: float) -> None:
    """Save one picture per detected kill so you can SEE what the detector saw."""
    debug_dir.mkdir(parents=True, exist_ok=True)
    for n, t in enumerate(kills, start=1):
        centre = int(round(t * fps))
        near = [k for k in stash if abs(k - centre) <= 3]      # raw frame close to this kill
        if not near:
            continue
        frame, bands = stash[min(near, key=lambda k: abs(k - centre))]
        picture = frame.copy()
        for y0, y1, _ in bands:
            draw_hlines(picture, y0, y1)                       # green lines = detected rows
        write_png(debug_dir / f"kill_{n:02d}_{t:07.2f}s.png", enlarge(picture, 2))


def grab_roi(video, info: dict, gp: dict, time_s: float):
    """One kill-feed picture at a given time (used by the calibrate tool)."""
    info = locate(video, info)
    for frame in scan_frames(video, info, gp, start=max(0.0, time_s), duration=1.0):
        return frame.copy()
    raise RuntimeError("Could not read a frame at that time.")
