"""
editor.py - the manual video editor engine (cut, join, speed, filters, effects, text, music).

WHY it exists:
    The automatic shorts are a first draft. Like in CapCut you want to cut, slow down, colour,
    add text and music, and join pieces. This file turns that wish list into a finished MP4.

HOW it works:
    A "timeline" is plain data (a dict):
        segments   - pieces of videos, in order, each with its own settings
        overlays   - pictures, videos and stickers on top (see editor_layers.py)
        audio      - extra sounds placed at any time
        transition - how one piece changes into the next
        texts      - words shown over the video for a while
        music      - a song mixed under the sound
    1. clean() checks every value and forces it into a safe range.
    2. Each segment is rendered to a temporary file with ffmpeg filters (all the same size,
       frame rate and sound format, so they can be joined).
    3. A final pass joins them (with transitions), draws the text and mixes the music.

HONEST LIMITS:
    - Masks do not move on their own; speed curves are chosen from a list.
    - The preview in the window is approximate; "Quick preview" shows the real result.

HOW TO IMPROVE:
    - Draw your own speed curve.
    - Use the graphics card (h264_nvenc) to export faster.
    - Put each effect in a small plug-in file so new ones are easy to add.
"""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import editor_extras as extras
from . import editor_layers as layers
from . import ingest, matting, progress
from . import tracks as trk

# (0, 0) means "the same shape as the first video" (see canvas_size). A typed size like "1280x720" is
# also accepted as a shape (see parse_custom) so you can ask for any size by hand.
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350),
         "original": (0, 0)}
FITS = ("crop", "blur", "bars")
FPS = 30
MAX_SEGMENTS, MAX_TEXTS, MAX_SECONDS = 1000, 1000, 14400     # v0.20: was 60 pieces / 10 minutes; now 4 hours
TEXT_ANIMATIONS = ("none", "pop", "fade", "slide up", "slide left")
RESOLUTIONS = (0, 480, 720, 1080, 1440, 2160)   # short side in pixels; 0 = as big as the original video
MAX_REVERSE = 120                              # seconds of one reversed piece (ffmpeg keeps it all in memory)
MAX_OUTPUTS = 4                                  # extra outputs made together in one click
FRAME_RATES = (24, 25, 30, 50, 60)

# name -> ffmpeg filter. The window shows these names in a drop-down.
FILTERS = {
    "none": "",
    "black and white": "hue=s=0",
    "warm": "colorbalance=rs=0.12:rm=0.08:bs=-0.10:bm=-0.06",
    "cool": "colorbalance=bs=0.12:bm=0.08:rs=-0.10:rm=-0.06",
    "vivid": "eq=saturation=1.55:contrast=1.10",
    "cinematic": "eq=contrast=1.12:saturation=0.92,colorbalance=bs=0.10:rh=0.10:bh=-0.06",
    "vintage": "curves=preset=vintage",
    "faded": "eq=contrast=0.85:saturation=0.75:brightness=0.04",
    "sepia": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
    "negative": "negate",
}
EFFECTS = ("none", "shake", "zoom in", "zoom out", "zoom punch", "glitch", "vhs", "vignette",
           "blur", "sharpen", "flash", "pixelate", "film grain", "mirror split", "edge glow",
           "pulse", "spin in")
TRANSITIONS = ("none", "fade", "dissolve", "fadeblack", "fadewhite", "slideleft", "slideright",
               "slideup", "wipeleft", "circleopen", "pixelize", "zoomin")
TEXT_STYLES = ("outline", "box", "plain")
AUDIO_TYPES = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}


def _num(value, default, low, high):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    return default if value != value else min(high, max(low, value))


def _pick_number(value, allowed, default):
    """A whole number that must be one of `allowed` (the window may send it as text)."""
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return default
    return number if number in allowed else default


def _choice(value, allowed, default):
    return value if value in allowed else default


def parse_custom(text):
    """'1280x720' (or '1280 x 720', '1280*720') -> (1280, 720) rounded to even numbers, else None."""
    m = re.fullmatch(r"\s*(\d{2,5})\s*[x×*]\s*(\d{2,5})\s*", str(text or "").lower())
    if not m:
        return None
    w, h = (min(7680, max(128, int(v))) // 2 * 2 for v in m.groups())
    return w, h


def _shape(value, default="9:16"):
    """A shape name from SIZES, or a typed size 'WxH' (kept in its clean 'WxH' form)."""
    if value in SIZES:
        return value
    custom = parse_custom(value)
    return f"{custom[0]}x{custom[1]}" if custom else default


def clean_output(raw) -> dict:
    """One extra output: a shape (or typed size) and a size. Used for 'export desktop AND mobile at once'."""
    raw = raw if isinstance(raw, dict) else {}
    out = {"aspect": _shape(raw.get("aspect")),
           "resolution": _pick_number(raw.get("resolution"), RESOLUTIONS, 1080)}
    if raw.get("fit") in FITS:                     # an extra output may fit the picture its own way
        out["fit"] = raw["fit"]
    if raw.get("bar_color"):
        out["bar_color"] = _bar_color(raw["bar_color"])
    return out


BAR_COLORS = {"black": "000000", "gray": "808080", "darkgray": "2a2a2a", "white": "ffffff"}


def _bar_color(value) -> str:
    """Colour of the bars of a "whole picture" (full frame) fit: a name (black, gray ...) or 6 hex letters."""
    text = str(value or "").strip().lstrip("#").lower()
    if text in BAR_COLORS:
        return BAR_COLORS[text]
    return text if len(text) == 6 and all(c in "0123456789abcdef" for c in text) else "000000"


def canvas_size(plan: dict, preview: bool = False) -> tuple:
    """(width, height) in pixels of the finished picture. Never below the typed or chosen size.

    - a typed size "WxH" is used exactly;
    - "original" keeps the shape of the first video; resolution 0 keeps its full size (a 4K video stays 4K);
    - otherwise the short side is `resolution` pixels (1080 = 1080x1920 for tall, 1920x1080 for wide).
    """
    aspect, res = plan["aspect"], plan["resolution"]
    custom = parse_custom(aspect)
    if custom and aspect not in SIZES:
        return (custom[0] // 2 // 2 * 2, custom[1] // 2 // 2 * 2) if preview else custom
    src_w = src_h = 0
    if aspect == "original" or res == 0:
        try:
            seg = plan["segments"][0]
            info = ingest.probe(Path(seg["source"]))
            src_w, src_h = info["width"], info["height"]
            if seg.get("rotate") in (90, 270):
                src_w, src_h = src_h, src_w
        except Exception:                                  # unreadable: fall back to Full HD
            src_w, src_h = 1920, 1080
    if aspect == "original":
        w, h = src_w, src_h
        short = min(w, h)
        target = short if res == 0 else res
    else:
        w, h = SIZES[aspect]
        short = min(w, h)
        target = min(src_w, src_h) if res == 0 else res
        target = max(2, min(target, 2160))
    scale = (1 / 2 if preview else 1) * target / max(1, short)
    return max(2, int(w * scale) // 2 * 2), max(2, int(h * scale) // 2 * 2)


def _range(raw):
    """The marked area (I and O keys) as (from, to) seconds, or None."""
    if not isinstance(raw, dict):
        return None
    a = _num(raw.get("in"), 0.0, 0.0, MAX_SECONDS)
    b = _num(raw.get("out"), 0.0, 0.0, MAX_SECONDS)
    return (a, b) if b - a >= 0.2 else None


FX_PROPS = {"filter": FILTERS, "effect": EFFECTS, "transition": TRANSITIONS}


def clean_fx(raw):
    """v0.25: a Library item (look / filter / effect / transition) that lives on its own row for a time range.
    It is stored as a text item with an empty text plus this small `fx` dict, so it moves, cuts, copies,
    deletes and undoes exactly like every other clip. Returns None for an ordinary text."""
    if not isinstance(raw, dict):
        return None
    out = {"label": str(raw.get("label") or "")[:40],
           "filter": _choice(raw.get("filter"), FILTERS, "none"),
           "effect": _choice(raw.get("effect"), EFFECTS, "none"),
           "transition": _choice(raw.get("transition"), TRANSITIONS, "none"),
           "brightness": _num(raw.get("brightness"), 0.0, -0.3, 0.3),
           "contrast": _num(raw.get("contrast"), 1.0, 0.5, 2.0),
           "saturation": _num(raw.get("saturation"), 1.0, 0.0, 3.0)}
    return out


def fx_chain(fx: dict, start: float, end: float, width: int, height: int, uid: str = "0"):
    """ffmpeg filters for one fx clip, or ("transition", filters) / ("effect", filters).
    Time inside effects counts from the start of the clip: `T` below is (t - start). A transition is a dip to
    black (or white) in the middle of the clip: fade, dissolve and friends all use this simple dip in the export
    (the live preview shows the same dip). HOW TO IMPROVE: render real xfade between two pieces under the clip."""
    T = f"max(0,t-{start:.3f})"        # never negative before the clip starts (a smaller-than-frame zoom would fail)
    d = max(end - start, 0.1)
    if fx["transition"] != "none" and fx["effect"] == "none" and fx["filter"] == "none":
        mid, half = (start + end) / 2, max((end - start) / 2, 0.05)
        sign = "" if fx["transition"] == "fadewhite" else "-"
        return "transition", f"eq=brightness='{sign}max(0,1-abs(t-{mid:.3f})/{half:.3f})':eval=frame"
    steps = []
    if FILTERS[fx["filter"]]:
        steps.append(FILTERS[fx["filter"]])
    if (fx["brightness"], fx["contrast"], fx["saturation"]) != (0.0, 1.0, 1.0):
        steps.append(f"eq=brightness={fx['brightness']:.3f}:contrast={fx['contrast']:.3f}:saturation={fx['saturation']:.3f}")
    e = fx["effect"]
    grow = {"zoom in": f"1+0.25*min({T}/{d:.3f},1)", "zoom out": f"1.25-0.25*min({T}/{d:.3f},1)",
            "zoom punch": f"1+0.22*max(0,1-{T}/0.45)"}.get(e)
    if grow:
        steps.append(f"scale=w='2*trunc({width}*({grow})/2)':h='2*trunc({height}*({grow})/2)':eval=frame,"
                     f"crop={width}:{height}:(iw-{width})/2:(ih-{height})/2")
    elif e == "shake":
        steps.append(f"scale={int(width * 1.08) // 2 * 2}:{int(height * 1.08) // 2 * 2},"
                     f"crop={width}:{height}:(iw-{width})/2+sin(t*47)*{width * 0.02:.1f}:(ih-{height})/2+cos(t*39)*{height * 0.012:.1f}")
    elif e == "glitch":
        steps.append("rgbashift=rh=14:bh=-14,noise=alls=18:allf=t")
    elif e == "vhs":
        steps.append("rgbashift=rh=5:bh=-5,noise=alls=12:allf=t+u,eq=saturation=1.2:contrast=0.95")
    elif e == "vignette":
        steps.append("vignette=PI/4")
    elif e == "blur":
        steps.append("gblur=sigma=10")
    elif e == "sharpen":
        steps.append("unsharp=5:5:1.2")
    elif e == "flash":
        steps.append(f"eq=brightness='0.8*max(0,1-{T}*3)':eval=frame")
    elif e == "pixelate":
        steps.append(f"scale={width // 24 * 2}:{height // 24 * 2}:flags=area,scale={width}:{height}:flags=neighbor")
    elif e == "film grain":
        steps.append("noise=alls=22:allf=t+u,eq=contrast=1.05:saturation=0.9")
    elif e == "mirror split":
        steps.append(f"split[ml{uid}][mr{uid}];[ml{uid}]crop={width // 2}:{height}:0:0[mh{uid}];"
                     f"[mr{uid}]crop={width // 2}:{height}:0:0,hflip[mf{uid}];[mh{uid}][mf{uid}]hstack")
    elif e == "edge glow":
        steps.append(f"split[ea{uid}][eb{uid}];[eb{uid}]edgedetect=mode=colormix:high=0.2,gblur=sigma=3[ec{uid}];"
                     f"[ea{uid}][ec{uid}]blend=all_mode=screen")
    elif e == "pulse":
        steps.append(f"scale=w='2*trunc({width}*(1.03+0.03*sin(t*8))/2)':h='2*trunc({height}*(1.03+0.03*sin(t*8))/2)':eval=frame,"
                     f"crop={width}:{height}:(iw-{width})/2:(ih-{height})/2")
    elif e == "spin in":
        steps.append(f"rotate='6.2832*max(0,1-{T}/0.5)':c=black")
    return "effect", ",".join(steps)


def fx_graph(items: list, video: str, width: int, height: int):
    """Filter-graph lines that apply every fx clip to `video` only while the clip is on. Returns (lines, new video label)."""
    lines = []
    for n, it in enumerate(items):
        kind, chain = fx_chain(it["fx"], it["start"], it["end"], width, height, str(n))
        if not chain:
            continue
        on = f"between(t,{it['start']:.3f},{it['end']:.3f})"
        if kind == "transition":                 # no copy of the picture needed: the filter is zero outside its range
            lines.append(f"[{video}]{chain}[fx{n}]")
        else:
            lines.append(f"[{video}]split[fa{n}][fb{n}];[fb{n}]{chain}[fc{n}];[fa{n}][fc{n}]overlay=enable='{on}'[fx{n}]")
        video = f"fx{n}"
    return lines, video


def clean(timeline: dict) -> dict:
    """A safe copy of the timeline. Raises ValueError with a message you can show."""
    timeline = trk.apply(timeline)                           # hidden / muted / layer settings of the tracks
    segments = []
    for raw in (timeline.get("segments") or [])[:MAX_SEGMENTS]:
        if raw.get("disabled"):                              # switched off with the V key
            continue
        source = str(raw.get("source") or "").strip().strip('"')
        if not Path(source).is_file():
            raise ValueError(f"Video not found: {source or '(empty)'}")
        start = _num(raw.get("start"), 0.0, 0.0, 1e7)
        end = _num(raw.get("end"), 0.0, 0.0, 1e7)
        freeze = _num(raw.get("freeze"), 0.0, 0.0, 30.0)
        if freeze:
            end = start + freeze                             # a still picture of that moment
        if end - start < 0.2:
            raise ValueError("Every piece must be at least 0.2 seconds long.")
        rotate = int(_num(raw.get("rotate"), 0, 0, 270))
        curve = _choice(raw.get("curve"), extras.CURVES, "")
        bg = _choice(raw.get("bg"), matting.BACKGROUNDS[:-1], "")
        segments.append({
            "source": source, "start": start, "end": end,
            "speed": _num(raw.get("speed"), 1.0, 0.25, 4.0),
            "volume": _num(raw.get("volume"), 1.0, 0.0, 3.0),
            "filter": _choice(raw.get("filter"), FILTERS, "none"),
            "effect": _choice(raw.get("effect"), EFFECTS, "none"),
            "brightness": _num(raw.get("brightness"), 0.0, -0.3, 0.3),
            "contrast": _num(raw.get("contrast"), 1.0, 0.5, 2.0),
            "saturation": _num(raw.get("saturation"), 1.0, 0.0, 3.0),
            "clarity": _num(raw.get("clarity"), 0.0, -1.0, 1.0),      # sharper (+) or softer (-)
            "zoom": _num(raw.get("zoom"), 1.0, 1.0, 4.0),
            "pan_x": _num(raw.get("pan_x"), 0.0, -1.0, 1.0),
            "pan_y": _num(raw.get("pan_y"), 0.0, -1.0, 1.0),
            "mirror": bool(raw.get("mirror")), "reverse": bool(raw.get("reverse")),
            "stabilize": bool(raw.get("stabilize")), "enhance": bool(raw.get("enhance")),      # Enhance menu
            "denoise": bool(raw.get("denoise")), "voice": bool(raw.get("voice")),
            "rotate": rotate if rotate in (0, 90, 180, 270) else 0,
            "fade_in": _num(raw.get("fade_in"), 0.0, 0.0, 5.0),
            "fade_out": _num(raw.get("fade_out"), 0.0, 0.0, 5.0),
            "freeze": freeze, "curve": "" if freeze else curve, "bg": bg,
            "mask": extras.clean_mask(raw.get("mask"), layers.number),
            "keyframes": layers.keyframes(raw.get("keyframes"), {
                "zoom": (1.0, 1.0, 4.0), "pan_x": (0.0, -1.0, 1.0), "pan_y": (0.0, -1.0, 1.0)}),
        })
        if freeze:
            segments[-1].update({"speed": 1.0, "reverse": False})
        if segments[-1]["curve"]:
            segments[-1]["speed"] = 1.0                      # the curve decides the speed
    if not segments:
        raise ValueError("Add at least one video to the timeline.")
    total = sum((s["end"] - s["start"]) / s["speed"] * extras.curve_factor(s["curve"])
                for s in segments)
    if total > MAX_SECONDS:
        raise ValueError("The edit is longer than 4 hours.")
    if any(s["reverse"] and s["end"] - s["start"] > MAX_REVERSE for s in segments):
        raise ValueError(f"Reverse works on pieces up to {MAX_REVERSE} seconds (it needs a lot of memory). Cut the piece shorter first.")

    texts = []
    for raw in (timeline.get("texts") or [])[:MAX_TEXTS]:
        words = str(raw.get("text") or "").strip()[:200]
        fx = clean_fx(raw.get("fx"))
        if not words and not fx:
            continue
        start = _num(raw.get("start"), 0.0, 0.0, MAX_SECONDS)
        color = str(raw.get("color") or "#ffffff").lstrip("#")
        if len(color) != 6 or any(c not in "0123456789abcdefABCDEF" for c in color):
            color = "ffffff"
        texts.append({"text": words, "fx": fx, "start": start,
                      "end": _num(raw.get("end"), start + 3, start + 0.2, MAX_SECONDS + 5),
                      "x": _num(raw.get("x"), 0.5, 0.0, 1.0), "y": _num(raw.get("y"), 0.2, 0.0, 1.0),
                      "size": _num(raw.get("size"), 80, 20, 300), "color": color,
                      "style": _choice(raw.get("style"), TEXT_STYLES, "outline"),
                      "rotate": _num(raw.get("rotate"), 0.0, -360.0, 360.0), "mirror": bool(raw.get("mirror")),
                      "pop": bool(raw.get("pop", True)),
                      "anim": _choice(raw.get("anim"), TEXT_ANIMATIONS,
                                      "pop" if raw.get("pop", True) else "none")})

    music = None
    raw = timeline.get("music") or {}
    if raw.get("path"):
        if not Path(str(raw["path"])).is_file():
            raise ValueError("The music file was not found.")
        music = {"path": str(raw["path"]), "volume": _num(raw.get("volume"), 0.4, 0.0, 2.0),
                 "start": _num(raw.get("start"), 0.0, 0.0, 1e6)}
    transition = timeline.get("transition") or {}
    return {"aspect": _shape(timeline.get("aspect")),
            "outputs": [clean_output(o) for o in (timeline.get("outputs") or [])[:MAX_OUTPUTS]],
            "end_at": _num(timeline.get("end_at"), 0.0, 0.0, 14400.0),     # v0.24: end marker moved by hand (0 = automatic)
            "fit": _choice(timeline.get("fit"), FITS, "crop"),
            "bar_color": _bar_color(timeline.get("bar_color")),
            "segments": segments, "texts": texts, "music": music,
            "overlays": layers.clean_overlays(timeline.get("overlays")),
            "audio": layers.clean_audio(timeline.get("audio"), AUDIO_TYPES),
            "resolution": _pick_number(timeline.get("resolution"), RESOLUTIONS, 1080),
            "range": _range(timeline.get("range")),
            "hide_main": bool(timeline.get("hide_main")),
            "fps": _pick_number(timeline.get("fps"), FRAME_RATES, FPS),
            "transition": {"type": _choice(transition.get("type"), TRANSITIONS, "none"),
                           "seconds": _num(transition.get("seconds"), 0.5, 0.1, 2.0)}}


def segment_filter(seg: dict, width: int, height: int, fit: str, bar: str = "000000") -> str:
    """The ffmpeg video filter chain for one piece (ends with a stream called [v])."""
    length = (seg["end"] - seg["start"]) / seg["speed"]
    chain = []
    if seg["reverse"]:
        chain.append("reverse")
    chain.append(f"setpts=(PTS-STARTPTS)/{seg['speed']:.4f}")
    chain.append({90: "transpose=1", 180: "hflip,vflip", 270: "transpose=2"}.get(seg["rotate"], "null"))
    if seg["mirror"]:
        chain.append("hflip")
    if seg["zoom"] > 1.001:
        z = seg["zoom"]
        chain.append(f"crop=iw/{z:.3f}:ih/{z:.3f}:(iw-iw/{z:.3f})*{(seg['pan_x'] + 1) / 2:.3f}"
                     f":(ih-ih/{z:.3f})*{(seg['pan_y'] + 1) / 2:.3f}")
    head = ",".join(chain)

    if fit == "blur":
        graph = (f"[0:v]{head},split[a][b];"
                 f"[a]scale={width}:{height}:force_original_aspect_ratio=increase,"
                 f"crop={width}:{height},boxblur=24:2[bg];"
                 f"[b]scale={width}:{height}:force_original_aspect_ratio=decrease:"
                 f"force_divisible_by=2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    elif fit == "bars":
        graph = (f"[0:v]{head},scale={width}:{height}:force_original_aspect_ratio=decrease:"
                 f"force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x{bar}")
    else:
        graph = (f"[0:v]{head},scale={width}:{height}:force_original_aspect_ratio=increase,"
                 f"crop={width}:{height}")

    after = [f"fps={seg.get('out_fps', FPS)}", "setsar=1"] + layers.enhance_video(seg)
    if FILTERS[seg["filter"]]:
        after.append(FILTERS[seg["filter"]])
    if (seg["brightness"], seg["contrast"], seg["saturation"]) != (0.0, 1.0, 1.0):
        after.append(f"eq=brightness={seg['brightness']:.3f}:contrast={seg['contrast']:.3f}"
                     f":saturation={seg['saturation']:.3f}")
    if abs(seg.get("clarity", 0.0)) > 0.01:                  # clarity: sharpen or soften
        after.append(f"unsharp=5:5:{seg['clarity'] * 1.5:.3f}:5:5:0")
    effect, d = seg["effect"], max(length, 0.1)
    grow = {"zoom in": f"1+0.25*min(t/{d:.3f},1)", "zoom out": f"1.25-0.25*min(t/{d:.3f},1)",
            "zoom punch": "1+0.22*max(0,1-t/0.45)"}.get(effect)
    keys = seg.get("keyframes") or []
    if keys:
        zoom = layers.expression(keys, "zoom")
        px, py = layers.expression(keys, "pan_x"), layers.expression(keys, "pan_y")
        after.append(f"scale=w='2*trunc({width}*({zoom})/2)':h='2*trunc({height}*({zoom})/2)':eval=frame,"
                     f"crop={width}:{height}:x='(iw-{width})*(({px})+1)/2':y='(ih-{height})*(({py})+1)/2'")
    if grow:
        after.append(f"scale=w='2*trunc({width}*({grow})/2)':h='2*trunc({height}*({grow})/2)'"
                     f":eval=frame,crop={width}:{height}:(iw-{width})/2:(ih-{height})/2")
    elif effect == "shake":
        after.append(f"scale={int(width * 1.08) // 2 * 2}:{int(height * 1.08) // 2 * 2},"
                     f"crop={width}:{height}:(iw-{width})/2+sin(t*47)*{width * 0.02:.1f}"
                     f":(ih-{height})/2+cos(t*39)*{height * 0.012:.1f}")
    elif effect == "glitch":
        after.append("rgbashift=rh=14:bh=-14,noise=alls=18:allf=t")
    elif effect == "vhs":
        after.append("rgbashift=rh=5:bh=-5,noise=alls=12:allf=t+u,eq=saturation=1.2:contrast=0.95")
    elif effect == "vignette":
        after.append("vignette=PI/4")
    elif effect == "blur":
        after.append("gblur=sigma=10")
    elif effect == "sharpen":
        after.append("unsharp=5:5:1.2")
    elif effect == "flash":
        after.append("fade=t=in:st=0:d=0.35:color=white")
    elif effect == "pixelate":
        after.append(f"scale={width // 24 * 2}:{height // 24 * 2}:flags=area,"
                     f"scale={width}:{height}:flags=neighbor")
    elif effect == "film grain":
        after.append("noise=alls=22:allf=t+u,eq=contrast=1.05:saturation=0.9")
    elif effect == "mirror split":                  # left half repeated as a reflection
        after.append(f"split[ml][mr];[ml]crop={width // 2}:{height}:0:0[mh];"
                     f"[mr]crop={width // 2}:{height}:0:0,hflip[mf];[mh][mf]hstack")
    elif effect == "edge glow":
        after.append("split[ea][eb];[eb]edgedetect=mode=colormix:high=0.2,gblur=sigma=3[ec];"
                     "[ea][ec]blend=all_mode=screen")
    elif effect == "pulse":
        after.append(f"scale=w='2*trunc({width}*(1.03+0.03*sin(t*8))/2)':"
                     f"h='2*trunc({height}*(1.03+0.03*sin(t*8))/2)':eval=frame,"
                     f"crop={width}:{height}:(iw-{width})/2:(ih-{height})/2")
    elif effect == "spin in":
        after.append("rotate='6.2832*max(0,1-t/0.5)':c=black")
    if seg["fade_in"] > 0:
        after.append(f"fade=t=in:st=0:d={seg['fade_in']:.2f}")
    if seg["fade_out"] > 0:
        after.append(f"fade=t=out:st={max(0.0, length - seg['fade_out']):.2f}:d={seg['fade_out']:.2f}")
    after.append("format=yuv420p")
    return f"{graph},{','.join(after)}[v]"


def audio_filter(seg: dict) -> str:
    """Sound for one piece: same speed, volume and fades as the picture."""
    length = (seg["end"] - seg["start"]) / seg["speed"]
    chain = ["areverse"] if seg["reverse"] else []
    speed = seg["speed"]
    while speed < 0.5:                      # atempo cannot go below 0.5 in one step
        chain.append("atempo=0.5")
        speed /= 0.5
    while speed > 2.0:
        chain.append("atempo=2.0")
        speed /= 2.0
    chain += layers.enhance_audio(seg) + [f"atempo={speed:.4f}", f"volume={seg['volume']:.3f}"]
    if seg["fade_in"] > 0:
        chain.append(f"afade=t=in:st=0:d={seg['fade_in']:.2f}")
    if seg["fade_out"] > 0:
        chain.append(f"afade=t=out:st={max(0.0, length - seg['fade_out']):.2f}:d={seg['fade_out']:.2f}")
    chain += ["aresample=48000", "aformat=channel_layouts=stereo", "apad"]
    return ",".join(chain)


def _ffmpeg(args: list, cwd=None, duration=None) -> None:
    """Run one ffmpeg step. duration (seconds of output) turns on the real progress bar; Cancel and Pause work."""
    try:
        progress.run_ffmpeg(["ffmpeg", "-y", "-v", "error", "-nostdin", *args], cwd=cwd, duration=duration)
    except subprocess.CalledProcessError as err:
        raise RuntimeError("Video processing failed: " + str(err.stderr or "").strip()[-400:]) from err


def _prepare(seg: dict, info: dict, out: Path, fps: int, log) -> tuple:
    """Jobs that need their own pass first: background removal, then curve speed.

    Returns the (possibly changed) piece and the facts about its video.
    """
    if seg.get("bg") and not seg.get("freeze"):
        length = seg["end"] - seg["start"]
        cut = matting.process(seg["source"], seg["start"], length,
                              out.with_name(out.stem + "_bg.mkv"), seg["bg"], fps=fps, log=log)
        seg = {**seg, "source": str(cut), "start": 0.0, "end": length}
        info = ingest.probe(cut)
        seg["end"] = min(seg["end"], info["duration"])
    if seg.get("curve"):
        length = seg["end"] - seg["start"]
        timed = out.with_name(out.stem + "_curve.mkv")
        graph = extras.curve_graph(seg["curve"], length, info["has_audio"], fps)
        _ffmpeg(["-ss", f"{seg['start']:.3f}", "-t", f"{length:.3f}", "-i", seg["source"],
                 "-filter_complex", graph, "-map", "[v]",
                 *(["-map", "[a]", "-c:a", "pcm_s16le"] if info["has_audio"] else []),
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", str(timed)])
        info = ingest.probe(timed)
        seg = {**seg, "source": str(timed), "start": 0.0, "end": info["duration"], "speed": 1.0}
    return seg, info


def render_segment(seg: dict, out: Path, width: int, height: int, fit: str,
                   fps: int = FPS, log=print, bar: str = "000000") -> float:
    """Render one piece; returns its real length in seconds."""
    info = ingest.probe(Path(seg["source"]))
    end = min(seg["end"], info["duration"])
    if end - seg["start"] < 0.2:
        raise ValueError("A piece starts after the end of its video.")
    seg = {**seg, "end": end, "out_fps": fps}
    seg, info = _prepare(seg, info, out, fps, log)
    end = seg["end"]
    if seg.get("freeze"):                                    # take one frame and hold it
        seg["end"] = seg["start"] + seg["freeze"]
        still = out.with_suffix(".png")
        _ffmpeg(["-ss", f"{min(seg['start'], max(0.0, info['duration'] - 0.1)):.3f}", "-i",
                 seg["source"], "-frames:v", "1", str(still)])
        length = seg["freeze"]
        args = ["-loop", "1", "-framerate", str(fps), "-t", f"{length:.3f}", "-i", str(still)]
    else:
        length = (end - seg["start"]) / seg["speed"]
        args = ["-ss", f"{seg['start']:.3f}", "-t", f"{end - seg['start']:.3f}", "-i", seg["source"]]
    graph = segment_filter(seg, width, height, fit, bar)
    if info["has_audio"] and not seg.get("freeze"):
        graph += f";[0:a]{audio_filter(seg)}[a]"
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        graph += ";[1:a]anull[a]"
    if seg.get("mask"):                                      # hide everything outside the shape
        extras.draw_mask(width, height, seg["mask"], out.with_suffix(".mask.png"))
        number = args.count("-i")
        args += ["-loop", "1", "-framerate", str(fps), "-i", str(out.with_suffix(".mask.png"))]
        graph = graph.replace("format=yuv420p[v]", "format=gbrp[vm]", 1)
        graph += (f";[{number}:v]format=gbrp[mk];[vm][mk]blend=all_mode=multiply:shortest=1,"
                  f"format=yuv420p[v]")
    _ffmpeg(args + ["-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-t", f"{length:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                    "-c:a", "aac", "-b:a", "192k", str(out)], duration=length)
    return ingest.probe(out)["duration"]


def _ass_time(t: float) -> str:
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def build_text_file(texts: list, width: int, height: int) -> str:
    """Subtitle file (ASS) that draws every text box."""
    head = ("[Script Info]\nScriptType: v4.00+\n"
            f"PlayResX: {width}\nPlayResY: {height}\nWrapStyle: 0\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
            "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
            "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")
    for name, border, outline in (("outline", 1, 5), ("box", 3, 10), ("plain", 1, 0)):
        head += (f"Style: {name},Arial,80,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,"
                 f"100,100,0,0,{border},{outline},1,5,40,40,40,1\n")
    head += ("\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
             "Effect, Text\n")
    lines = []
    for t in texts:
        # Remove characters that ASS would read as commands.
        words = t["text"].replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", "\\N")
        r, g, b = t["color"][0:2], t["color"][2:4], t["color"][4:6]
        tags = f"\\an5\\pos({int(t['x'] * width)},{int(t['y'] * height)})\\fs{int(t['size'])}\\c&H{b}{g}{r}&"
        if t.get("rotate"):
            tags += f"\\frz{-t['rotate']:.1f}"          # ASS turns the other way round, so the sign is flipped
        if t.get("mirror"):
            tags += "\\fry180"                          # flip the letters left to right
        anim = t.get("anim", "pop" if t.get("pop") else "none")
        if anim == "pop":
            tags += "\\fscx60\\fscy60\\t(0,160,\\fscx100\\fscy100)"
        elif anim == "fade":
            tags += "\\fad(300,300)"
        elif anim in ("slide up", "slide left"):
            x, y = int(t["x"] * width), int(t["y"] * height)
            from_x, from_y = (x, y + height // 8) if anim == "slide up" else (x + width // 4, y)
            tags = tags.replace(f"\\pos({x},{y})", f"\\move({from_x},{from_y},{x},{y},0,250)")
            tags += "\\fad(150,0)"
        lines.append(f"Dialogue: 0,{_ass_time(t['start'])},{_ass_time(t['end'])},{t['style']},,"
                     f"0,0,0,,{{{tags}}}{words}")
    return head + "\n".join(lines) + "\n"


def render(timeline: dict, out_file, log=print, preview: bool = False, output=None) -> float:
    """Render the whole timeline to out_file. Returns its length in seconds.

    preview=True makes a small, fast copy to check the look (half size, so you can still judge it).
    output={"aspect","resolution"} renders the SAME edit in another shape/size (used for "desktop and
    mobile at once"); it always starts again from the original videos, never from another export.
    """
    plan = clean(timeline)
    if output:
        plan.update(clean_output(output))
    width, height = canvas_size(plan, preview)
    base_h = SIZES.get(plan["aspect"], (0, 0))[1] or height
    shrink = height / base_h if base_h else 1                     # text grows and shrinks with the picture
    fps = FPS if preview else plan["fps"]
    if abs(shrink - 1) > 0.001:
        for t in plan["texts"]:
            t["size"] *= shrink
    out_file = Path(out_file).resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="sf_edit_"))
    try:
        parts, lengths = [], []
        count = len(plan["segments"])
        total_in = sum(max(0.1, s["end"] - s["start"]) for s in plan["segments"]) or 1.0
        done_in = 0.0
        for i, seg in enumerate(plan["segments"], start=1):
            log(f"Preparing piece {i} of {count} ...")
            parts.append(work / f"part{i:03d}.mp4")
            share = max(0.1, seg["end"] - seg["start"]) / total_in      # long pieces take a bigger part of the bar
            with progress.span(0.6 * done_in / total_in, 0.6 * (done_in / total_in + share),
                               f"Preparing piece {i} of {count}"):
                lengths.append(render_segment(seg, parts[-1], width, height, plan["fit"], fps, log, plan["bar_color"]))
            done_in += max(0.1, seg["end"] - seg["start"])

        progress.report(0.6, "Joining, adding text and music")
        log("Joining, adding text and music ...")
        args, graph = [], []
        for part in parts:
            args += ["-i", str(part)]
        kind = plan["transition"]["type"]
        fade = min(plan["transition"]["seconds"], min(lengths) * 0.45)
        # v0.25: a Library TRANSITION clip that covers a cut between two pieces becomes a REAL cross-fade / slide / wipe
        # there (xfade). Only that one cut changes; the other cuts keep the global setting. A transition clip that
        # covers no cut falls back to the simple dip in fx_graph below. `_cut` marks clips that were used here.
        per_cut, cut_at = {}, 0.0
        cut_times = []
        for length in lengths[:-1]:
            cut_at += length
            cut_times.append(cut_at)
        for t in plan["texts"]:
            f = t.get("fx")
            if not f or f["transition"] == "none" or f["effect"] != "none" or f["filter"] != "none" or not cut_times:
                continue
            mid = (t["start"] + t["end"]) / 2
            near = min(range(len(cut_times)), key=lambda c: abs(cut_times[c] - mid))
            if t["start"] - 0.05 <= cut_times[near] <= t["end"] + 0.05 and (near + 1) not in per_cut:
                per_cut[near + 1] = (f["transition"], max(0.2, min(2.0, t["end"] - t["start"])))
                t["_cut"] = True
        if len(parts) > 1 and (kind != "none" or per_cut):
            video, audio, total = "0:v", "0:a", lengths[0]
            for i in range(1, len(parts)):
                k, sec = per_cut.get(i, (kind, plan["transition"]["seconds"]))
                sec = min(sec, min(lengths[i - 1], lengths[i]) * 0.45)
                if k == "none":                                  # a hard cut between two cross-faded cuts
                    graph.append(f"[{video}][{i}:v]concat=n=2:v=1:a=0[v{i}]")
                    graph.append(f"[{audio}][{i}:a]concat=n=2:v=0:a=1[a{i}]")
                    video, audio, total = f"v{i}", f"a{i}", total + lengths[i]
                    continue
                graph.append(f"[{video}][{i}:v]xfade=transition={k}:duration={sec:.3f}"
                             f":offset={total - sec:.3f}[v{i}]")
                graph.append(f"[{audio}][{i}:a]acrossfade=d={sec:.3f}[a{i}]")
                video, audio, total = f"v{i}", f"a{i}", total + lengths[i] - sec
        else:
            pads = "".join(f"[{i}:v][{i}:a]" for i in range(len(parts)))
            graph.append(f"{pads}concat=n={len(parts)}:v=1:a=1[vc][ac]")
            video, audio, total = "vc", "ac", sum(lengths)

        # v0.20: pictures, texts and sounds may run LONGER than the main video. The result is then as long as
        # the longest of them, and the main video is followed by black (like CapCut). A sound with the "until
        # the end" marker (>= layers.END) does not stretch anything.
        reach = [o["end"] for o in plan["overlays"]] + [t["end"] for t in plan["texts"] if not t.get("fx")] \
            + [a["end"] for a in plan["audio"] if a["end"] < layers.END - 1]
        longest = max([total] + reach)
        if longest > total + 0.05:
            graph.append(f"[{video}]tpad=stop_mode=add:stop_duration={longest - total:.3f}:color=black[vpad]")
            graph.append(f"[{audio}]apad=pad_dur={longest - total:.3f}[apad]")
            video, audio, total = "vpad", "apad", longest
        if plan.get("hide_main"):               # main row hidden: show / play nothing of it
            graph.append(f"[{video}]drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill[vhid]")
            graph.append(f"[{audio}]volume=0[ahid]")
            video, audio = "vhid", "ahid"
            # v0.24: ...and stop where the last VISIBLE picture, text or sound ends, instead of rendering
            # the rest of the hidden video as empty black.
            if reach and max(reach) > 0.2 and max(reach) < total - 0.05:
                stop = max(reach)
                graph.append(f"[{video}]trim=end={stop:.3f},setpts=PTS-STARTPTS[vend]")
                graph.append(f"[{audio}]atrim=end={stop:.3f},asetpts=PTS-STARTPTS[aend]")
                video, audio, total = "vend", "aend", stop
        # v0.24: the end marker the user dragged by hand wins over the automatic end: shorter = cut there, longer = black.
        want = float(plan.get("end_at") or 0.0)
        if want > 0.2 and abs(want - total) > 0.05:
            if want < total:
                graph.append(f"[{video}]trim=end={want:.3f},setpts=PTS-STARTPTS[vman]")
                graph.append(f"[{audio}]atrim=end={want:.3f},asetpts=PTS-STARTPTS[aman]")
            else:
                graph.append(f"[{video}]tpad=stop_mode=add:stop_duration={want - total:.3f}:color=black[vman]")
                graph.append(f"[{audio}]apad=pad_dur={want - total:.3f}[aman]")
            video, audio, total = "vman", "aman", want
        # v0.25: Library looks / filters / effects / transitions placed on their own row act on the picture here,
        # below the overlays and text (so text stays sharp). They are stored as texts that carry an `fx` dict.
        fx_items = [t for t in plan["texts"] if t.get("fx") and not t.get("_cut")]
        plan["texts"] = [t for t in plan["texts"] if not t.get("fx")]
        fx_lines, video = fx_graph(fx_items, video, width, height)
        graph += fx_lines
        # Layers on top of the joined video: overlays first, then text above everything.
        extra, parts_graph, video, sounds = layers.overlay_graph(
            plan["overlays"], video, width, height, len(parts), total, work,
            lambda p: ingest.probe(Path(p))["has_audio"], log)
        args += extra
        graph += parts_graph
        next_input = len(parts) + extra.count("-i")
        if plan["texts"]:
            (work / "texts.ass").write_text(build_text_file(plan["texts"], width, height),
                                            encoding="utf-8")
            graph.append(f"[{video}]subtitles=texts.ass[vt]")   # plain name: we run inside `work`
        else:
            graph.append(f"[{video}]null[vt]")
        extra, parts_graph, more = layers.audio_graph(plan["audio"], next_input, total)
        args += extra
        graph += parts_graph
        sounds += more
        next_input += len(more)
        if plan["music"]:
            music = plan["music"]
            args += ["-stream_loop", "-1", "-ss", f"{music['start']:.3f}", "-i",
                     str(Path(music["path"]).resolve())]
            graph.append(f"[{next_input}:a]volume={music['volume']:.3f},aresample=48000,"
                         f"afade=t=out:st={max(0.0, total - 1.0):.3f}:d=1[m]")
            sounds.append("m")
        if sounds:
            mix = "".join(f"[{s}]" for s in [audio, *sounds])
            graph.append(f"{mix}amix=inputs={len(sounds) + 1}:duration=first:normalize=0,"
                         f"alimiter=limit=0.95[at]")
        else:
            graph.append(f"[{audio}]anull[at]")
        cut = []
        if plan["range"]:                        # export only the marked area
            a, b = plan["range"][0], min(plan["range"][1], total)
            if b - a >= 0.2:
                cut, total = ["-ss", f"{a:.3f}"], b - a
        quality = ["-preset", "ultrafast", "-crf", "26"] if preview else ["-preset", "medium", "-crf", "20"]
        with progress.span(0.6, 1.0, "Joining, adding text and music"):
          _ffmpeg(args + ["-filter_complex", ";".join(graph), "-map", "[vt]", "-map", "[at]",
                        *cut, "-t", f"{total:.3f}", "-c:v", "libx264", *quality, "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_file)],
                cwd=work, duration=total)
        return ingest.probe(out_file)["duration"]
    finally:
        shutil.rmtree(work, ignore_errors=True)
