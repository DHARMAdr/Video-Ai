"""
editor_layers.py - the extra layers of the editor: keyframes, overlays (picture-in-picture,
stickers, green screen) and extra sound tracks.

WHY it exists:
    editor.py renders and joins the main video pieces. Everything that sits ON TOP of that is
    here, so each file stays readable.

HOW it works:
    - A "keyframe" says "at this second the value is this". Between two keyframes ffmpeg gets a
      formula that slides smoothly from one to the other.
    - Every overlay is one more ffmpeg input, laid over the picture only between its start and end.
    - "Green screen" = ffmpeg chromakey: one colour becomes see-through.
    - Stickers are simple shapes this app draws itself (no downloaded artwork).

HOW TO IMPROVE:
    - Curved (ease in / ease out) movement between keyframes.
    - Let the mask itself move with keyframes.
"""

from pathlib import Path

from . import editor_extras as extras
from . import ingest, matting

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_TYPES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
STICKERS = ("arrow", "circle", "box", "star", "cross")
MAX_OVERLAYS, MAX_AUDIO, MAX_KEYS = 300, 300, 60     # v0.20: was 20 overlays / 10 sounds
END = 14400.0      # 'until the video ends' marker for a sound (was 600); same number as editor.MAX_SECONDS


def number(value, default, low, high) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    return default if value != value else min(high, max(low, value))


def colour(value, default: str = "") -> str:
    text = str(value or "").lstrip("#")
    ok = len(text) == 6 and all(c in "0123456789abcdefABCDEF" for c in text)
    return text.lower() if ok else default


def keyframes(raw, limits: dict) -> list:
    """Safe, time-sorted keyframes. limits: {name: (default, low, high)}."""
    keys = []
    for item in (raw or [])[:MAX_KEYS]:
        if not isinstance(item, dict):
            continue
        key = {"t": round(number(item.get("t"), 0.0, 0.0, 3600.0), 3)}
        for name, (default, low, high) in limits.items():
            key[name] = number(item.get(name), default, low, high)
        keys.append(key)
    keys.sort(key=lambda k: k["t"])
    return keys


def expression(keys: list, name: str, offset: float = 0.0, var: str = "t") -> str:
    """ffmpeg formula that follows the keyframes. offset shifts the times (layer start)."""
    points = [(k["t"] + offset, k[name]) for k in keys]
    result = f"{points[-1][1]:.4f}"
    for (t0, v0), (t1, v1) in zip(reversed(points[:-1]), reversed(points[1:])):
        span = max(t1 - t0, 0.001)
        result = f"if(lt({var},{t1:.3f}),{v0:.4f}+({v1 - v0:.4f})*({var}-{t0:.3f})/{span:.3f},{result})"
    return f"if(lt({var},{points[0][0]:.3f}),{points[0][1]:.4f},{result})"


# ---------------------------------------------------------------------------
# Checking what the window sent
# ---------------------------------------------------------------------------
def is_emoji_name(source: str) -> bool:
    """A sticker called "emoji:<one picture character>" (for example emoji:🔥). Only symbols, never plain letters or digits."""
    if not source.startswith("emoji:"):
        return False
    ch = source[6:]
    return 0 < len(ch) <= 12 and all(ord(c) > 0x2000 or c in "\u00a9\u00ae" for c in ch)


def clean_overlays(raw) -> list:
    out = []
    for item in (raw or [])[:MAX_OVERLAYS]:
        kind = item.get("kind")
        source = str(item.get("source") or "").strip().strip('"')
        if kind == "sticker":
            if source not in STICKERS and not is_emoji_name(source):
                raise ValueError("Unknown sticker.")
        elif kind in ("image", "video"):
            allowed = IMAGE_TYPES if kind == "image" else VIDEO_TYPES
            if Path(source).suffix.lower() not in allowed or not Path(source).is_file():
                raise ValueError(f"Overlay file not found: {source or '(empty)'}")
        else:
            raise ValueError("Unknown overlay type.")
        start = number(item.get("start"), 0.0, 0.0, END)
        base = {"x": number(item.get("x"), 0.5, -0.5, 1.5), "y": number(item.get("y"), 0.5, -0.5, 1.5),
                "scale": number(item.get("scale"), 0.4, 0.03, 3.0)}
        out.append({"kind": kind, "source": source, "start": start,
                    "end": number(item.get("end"), start + 3, start + 0.1, END + 5),
                    "src_start": number(item.get("src_start"), 0.0, 0.0, 1e6), **base,
                    "opacity": number(item.get("opacity"), 1.0, 0.05, 1.0),
                    "rotate": number(item.get("rotate"), 0.0, -360.0, 360.0),
                    "mirror": bool(item.get("mirror")), "reverse": bool(item.get("reverse")) and kind == "video",
                    "stabilize": bool(item.get("stabilize")), "enhance": bool(item.get("enhance")),
                    "denoise": bool(item.get("denoise")), "voice": bool(item.get("voice")),
                    "chroma": colour(item.get("chroma")),
                    "similarity": number(item.get("similarity"), 0.18, 0.01, 0.6),
                    "color": colour(item.get("color"), "ffe14d"),
                    "volume": number(item.get("volume"), 0.0, 0.0, 2.0),
                    # the look of this one clip (each clip has its own, like CapCut)
                    "brightness": number(item.get("brightness"), 0.0, -0.5, 0.5),
                    "contrast": number(item.get("contrast"), 1.0, 0.5, 2.0),
                    "saturation": number(item.get("saturation"), 1.0, 0.0, 3.0),
                    "clarity": number(item.get("clarity"), 0.0, -1.0, 1.0),
                    "fade_in": number(item.get("fade_in"), 0.0, 0.0, 5.0),
                    "fade_out": number(item.get("fade_out"), 0.0, 0.0, 5.0),
                    "mask": extras.clean_mask(item.get("mask"), number),
                    "blend": item.get("blend") if item.get("blend") in extras.BLENDS else "normal",
                    "remove_bg": bool(item.get("remove_bg")) and kind != "sticker",
                    "keyframes": keyframes(item.get("keyframes"), {
                        "x": (base["x"], -0.5, 1.5), "y": (base["y"], -0.5, 1.5),
                        "scale": (base["scale"], 0.03, 3.0)})})
    return out


def enhance_video(item: dict, keep_see_through: bool = False) -> list:
    """ffmpeg pieces for the Enhance menu on a picture: stabilise and enhance quality.

    keep_see_through=True is for overlays (cut-out people, stickers): "eq" would throw their see-through
    pixels away, so only the filters that keep them are used.
    """
    out = []
    if item.get("stabilize"):
        out.append("deshake=rx=32:ry=32:edge=mirror")        # steadies shaky hand-held footage
    if item.get("enhance"):
        out.append("hqdn3d=2:1.5:6:4.5,unsharp=5:5:0.7:5:5:0")      # less grain, a little sharper
        if not keep_see_through:
            out.append("eq=contrast=1.04:saturation=1.1")
    return out


def enhance_audio(item: dict) -> list:
    """ffmpeg pieces for the Enhance menu on sound: clearer voice and less background noise."""
    out = []
    if item.get("denoise"):                                  # fans, hiss, hum
        out.append("highpass=f=90,afftdn=nr=18:nf=-35")
    if item.get("voice"):                                    # speech: trim rumble, even out the loudness
        out.append("highpass=f=80,lowpass=f=14000,acompressor=threshold=-21dB:ratio=3:attack=5:release=80,"
                   "loudnorm=I=-16:TP=-1.5:LRA=11")
    return out


def look_chain(o: dict) -> list:
    """ffmpeg pieces for one overlay's own brightness / contrast / saturation / clarity.

    Why not the simple "eq" filter: it throws away see-through pixels (stickers, cut-out people).
    "lutrgb" and "colorchannelmixer" change the colours and leave the see-through part alone.
    """
    out = []
    b, c, s = o.get("brightness", 0.0), o.get("contrast", 1.0), o.get("saturation", 1.0)
    if abs(b) > 0.001 or abs(c - 1.0) > 0.001:
        expr = f"clip((val/maxval-0.5)*{c:.3f}+0.5+{b:.3f},0,1)*maxval"
        out.append(f"format=rgba,lutrgb=r='{expr}':g='{expr}':b='{expr}'")
    if abs(s - 1.0) > 0.001:                         # saturation = blend between grey and the colour
        k = 1.0 - s
        lr, lg, lb = 0.2126 * k, 0.7152 * k, 0.0722 * k
        out.append("format=rgba,colorchannelmixer="
                   f"rr={lr + s:.4f}:rg={lg:.4f}:rb={lb:.4f}:"
                   f"gr={lr:.4f}:gg={lg + s:.4f}:gb={lb:.4f}:"
                   f"br={lr:.4f}:bg={lg:.4f}:bb={lb + s:.4f}")
    return out


def clean_audio(raw, audio_types, video_types=VIDEO_TYPES) -> list:
    out = []
    for item in (raw or [])[:MAX_AUDIO]:
        path = str(item.get("path") or "").strip().strip('"')
        if Path(path).suffix.lower() not in (set(audio_types) | set(video_types)) or not Path(path).is_file():
            raise ValueError("A sound file was not found.")
        start = number(item.get("start"), 0.0, 0.0, END)
        out.append({"path": path, "start": start,
                    "end": number(item.get("end"), END, start + 0.1, END + 5),
                    "src_start": number(item.get("src_start"), 0.0, 0.0, 1e6),
                    "volume": number(item.get("volume"), 1.0, 0.0, 3.0),
                    "fade_in": number(item.get("fade_in"), 0.0, 0.0, 10.0),
                    "fade_out": number(item.get("fade_out"), 0.0, 0.0, 10.0),
                    "reverse": bool(item.get("reverse")), "denoise": bool(item.get("denoise")),
                    "voice": bool(item.get("voice"))})
    return out


# ---------------------------------------------------------------------------
# Drawing stickers
# ---------------------------------------------------------------------------
EMOJI_FONTS = (                       # first one that exists wins; Windows has Segoe UI Emoji, Linux often Noto
    ("C:/Windows/Fonts/seguiemj.ttf", 109), ("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109),
    ("/System/Library/Fonts/Apple Color Emoji.ttc", 160), ("/usr/share/fonts/noto/NotoColorEmoji.ttf", 109))


def draw_emoji(character: str, path: Path, size: int = 400) -> None:
    """Draw a colour emoji (the "famous stickers": fire, heart, skull, trophy ...) as a see-through PNG."""
    from PIL import Image, ImageDraw, ImageFont
    font = None
    for file, px in EMOJI_FONTS:
        if Path(file).is_file():
            try:
                font = ImageFont.truetype(file, px)
                break
            except OSError:
                continue
    if font is None:
        raise RuntimeError("No colour emoji font was found on this computer, so emoji stickers cannot be drawn.")
    canvas = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.text((100, 100), character, font=font, embedded_color=True, anchor="mm")
    box = canvas.getbbox() or (0, 0, 200, 200)                       # crop empty margins, then fit into a square
    glyph = canvas.crop(box)
    side = max(glyph.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(glyph, ((side - glyph.width) // 2, (side - glyph.height) // 2))
    square.resize((size, size), Image.LANCZOS).save(path)


def draw_sticker(name: str, rgb: str, path: Path, size: int = 400) -> None:
    """Draw one shape with a see-through background and save it as PNG."""
    if name.startswith("emoji:"):
        return draw_emoji(name[6:], path, size)
    import cv2
    import numpy as np
    picture = np.zeros((size, size, 4), np.uint8)
    ink = (int(rgb[4:6], 16), int(rgb[2:4], 16), int(rgb[0:2], 16), 255)     # blue, green, red
    s, thick = size, size // 12
    if name == "arrow":
        points = np.array([[0.05, 0.38], [0.58, 0.38], [0.58, 0.18], [0.95, 0.5], [0.58, 0.82],
                           [0.58, 0.62], [0.05, 0.62]]) * s
        cv2.fillPoly(picture, [points.astype(np.int32)], ink, cv2.LINE_AA)
    elif name == "circle":
        cv2.circle(picture, (s // 2, s // 2), s // 2 - thick, ink, thick, cv2.LINE_AA)
    elif name == "box":
        cv2.rectangle(picture, (thick, thick), (s - thick, s - thick), ink, thick)
    elif name == "star":
        angles = np.arange(10) * np.pi / 5 - np.pi / 2
        radius = np.where(np.arange(10) % 2 == 0, 0.48, 0.2) * s
        points = np.stack([s / 2 + radius * np.cos(angles), s / 2 + radius * np.sin(angles)], axis=1)
        cv2.fillPoly(picture, [points.astype(np.int32)], ink, cv2.LINE_AA)
    else:                                                            # cross
        cv2.line(picture, (thick, thick), (s - thick, s - thick), ink, thick, cv2.LINE_AA)
        cv2.line(picture, (s - thick, thick), (thick, s - thick), ink, thick, cv2.LINE_AA)
    ok, data = cv2.imencode(".png", picture)
    if not ok:
        raise RuntimeError("Could not draw the sticker.")
    path.write_bytes(data.tobytes())


# ---------------------------------------------------------------------------
# Turning layers into ffmpeg inputs and filters
# ---------------------------------------------------------------------------
def overlay_graph(overlays: list, video: str, width: int, height: int, first_input: int,
                  total: float, work: Path, has_audio, log=print) -> tuple:
    """Returns (input_args, filter_parts, name_of_result_stream, sound_streams).

    has_audio(path) -> bool tells whether a video overlay carries sound.
    """
    args, graph, sounds = [], [], []
    index = first_input
    for number_, o in enumerate(overlays):
        start, end = o["start"], min(o["end"], total)
        if end - start < 0.05:
            continue
        length = end - start
        source = o["source"]
        if o["kind"] == "sticker":
            source = str(work / f"sticker{number_}.png")
            draw_sticker(o["source"], o["color"], Path(source))
        sound_input = None
        if o["remove_bg"]:                  # make a see-through copy of the person first
            offset = o["src_start"] if o["kind"] == "video" else 0.0
            cut = matting.process(source, offset, length, work / f"cut{number_}.mkv",
                                  "transparent", log=log)
            args += ["-i", str(cut)]
            if o["kind"] == "video" and o["volume"] > 0 and has_audio(source):
                sound_input = index
        elif o["kind"] == "video":
            args += ["-ss", f"{o['src_start']:.3f}", "-t", f"{length:.3f}", "-i",
                     str(Path(source).resolve())]
            if o["volume"] > 0 and has_audio(source):
                sound_input = index
        else:
            args += ["-loop", "1", "-framerate", "30", "-t", f"{length:.3f}", "-i",
                     str(Path(source).resolve())]
        picture_input = index
        index += 1
        mask_input = None
        if o["mask"]:
            mask_input = index
            index += 1
        keys = o["keyframes"]
        moving = len(keys) > 1                                  # animated by keyframes?
        values = [k["scale"] for k in keys] if keys else [o["scale"]]
        biggest = max(values)
        x = f"({expression(keys, 'x', start)})" if moving else f"{(keys[0] if keys else o)['x']:.4f}"
        y = f"({expression(keys, 'y', start)})" if moving else f"{(keys[0] if keys else o)['y']:.4f}"
        chain = (["reverse"] if o.get("reverse") and o["kind"] == "video" and not o["remove_bg"] else []) \
            + [f"setpts=PTS-STARTPTS+{start:.3f}/TB", "fps=30"] + enhance_video(o, keep_see_through=True)
        if o.get("clarity", 0.0) and abs(o["clarity"]) > 0.01 and o["kind"] == "video" and not o["remove_bg"]:
            chain.append(f"unsharp=5:5:{o['clarity'] * 1.5:.3f}:5:5:0")      # sharper (+) or softer (-)
        chain += look_chain(o)
        if o["chroma"]:
            chain.append(f"chromakey=0x{o['chroma']}:{o['similarity']:.3f}:0.06")
        chain.append("format=rgba")
        # First one fixed size (the biggest the layer ever gets) ...
        if o["mask"]:
            # The mask must be exactly as big as the layer, so work the size out here.
            info = ingest.probe(Path(source))
            wide = max(2, 2 * int(width * biggest / 2))
            tall = max(2, 2 * round(wide * info["height"] / info["width"] / 2))
            extras.draw_mask(wide, tall, o["mask"], work / f"mask{number_}.png")
            args += ["-loop", "1", "-framerate", "30", "-t", f"{length:.3f}", "-i",
                     str((work / f"mask{number_}.png").resolve())]
            graph.append(f"[{picture_input}:v]{','.join(chain)},scale={wide}:{tall},"
                         f"split[mc{number_}][ma{number_}]")
            graph.append(f"[ma{number_}]alphaextract[al{number_}]")
            graph.append(f"[{mask_input}:v]format=gray,"
                         f"setpts=PTS-STARTPTS+{start:.3f}/TB[mg{number_}]")
            graph.append(f"[al{number_}][mg{number_}]blend=all_mode=multiply:"
                         f"repeatlast=1[mm{number_}]")
            head, chain = f"[mc{number_}][mm{number_}]", ["alphamerge"]
        else:
            chain.append(f"scale=w='max(2,2*trunc({width}*{biggest:.4f}/2))':h=-2")
            head = f"[{picture_input}:v]"
        if o["mirror"]:
            chain.append("hflip")
        if abs(o["rotate"]) > 0.01:
            angle = o["rotate"] * 3.14159265 / 180
            chain.append(f"rotate={angle:.5f}:ow='hypot(iw,ih)':oh=ow:c=black@0")
        if o["opacity"] < 0.999:
            chain.append(f"colorchannelmixer=aa={o['opacity']:.3f}")
        if o["fade_in"] > 0:
            chain.append(f"fade=t=in:st={start:.3f}:d={o['fade_in']:.2f}:alpha=1")
        if o["fade_out"] > 0:
            chain.append(f"fade=t=out:st={max(start, end - o['fade_out']):.3f}:d={o['fade_out']:.2f}:alpha=1")
        # ... and the changing size LAST: newer FFmpeg stops with an error when any filter
        # other than "overlay" receives pictures whose size changes.
        if moving:
            share = f"(({expression(keys, 'scale', start)})/{biggest:.4f})"
            chain.append(f"scale=w='max(2,2*trunc(iw*{share}/2))':h=-2:eval=frame")
        graph.append(f"{head}{','.join(chain)}[ov{number_}]")
        where = (f"x='W*{x}-w/2':y='H*{y}-h/2':eval=frame:eof_action=pass:"
                 f"enable='between(t,{start:.3f},{end:.3f})'")
        if o["blend"] == "normal":
            graph.append(f"[{video}][ov{number_}]overlay={where}[base{number_}]")
            video = f"base{number_}"
        else:
            parts, video = extras.blend_graph(o["blend"], video, f"ov{number_}", number_,
                                              width, height, total, where)
            graph += parts
        if sound_input is not None:
            delay = int(start * 1000)
            fx = ",".join(([("areverse")] if o.get("reverse") else []) + enhance_audio(o))
            graph.append(f"[{sound_input}:a]{fx + ',' if fx else ''}volume={o['volume']:.3f},aresample=48000,"
                         f"aformat=channel_layouts=stereo,adelay={delay}:all=1[ova{number_}]")
            sounds.append(f"ova{number_}")
    return args, graph, video, sounds


def audio_graph(tracks: list, first_input: int, total: float) -> tuple:
    """Returns (input_args, filter_parts, sound_streams) for the extra sound tracks."""
    args, graph, sounds = [], [], []
    index = first_input
    for number_, a in enumerate(tracks):
        start, end = a["start"], min(a["end"], total)
        if end - start < 0.05:
            continue
        length = end - start
        args += ["-ss", f"{a['src_start']:.3f}", "-t", f"{length:.3f}", "-i", str(Path(a["path"]).resolve())]
        chain = (["areverse"] if a.get("reverse") else []) + enhance_audio(a) \
            + [f"volume={a['volume']:.3f}", "aresample=48000", "aformat=channel_layouts=stereo"]
        if a["fade_in"] > 0:
            chain.append(f"afade=t=in:st=0:d={a['fade_in']:.2f}")
        if a["fade_out"] > 0:
            chain.append(f"afade=t=out:st={max(0.0, length - a['fade_out']):.2f}:d={a['fade_out']:.2f}")
        chain.append(f"adelay={int(start * 1000)}:all=1")
        graph.append(f"[{index}:a]{','.join(chain)}[au{number_}]")
        sounds.append(f"au{number_}")
        index += 1
    return args, graph, sounds
