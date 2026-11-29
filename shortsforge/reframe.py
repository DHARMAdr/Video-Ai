"""
reframe.py - turns a wide (16:9) video into a tall (9:16, 1080x1920) short.

WHY it exists:
    Shorts and Reels are vertical. Just squeezing a landscape video makes it tiny. We either
    crop around the speaker's face, or show the full video over a blurred copy of itself
    (the style most reels use).

HOW it works:
    - detect_face_x(): samples a frame per second with OpenCV's built-in face detector and
      returns the typical horizontal face position (or None if faces are rare).
    - build_filter(): creates the ffmpeg filter text for the chosen mode:
        auto   -> face crop if a face was found, otherwise blur
        face   -> crop around the face
        center -> crop the middle
        blur   -> full video on a blurred background
    - If the source is ALREADY vertical we just scale it to 1080x1920.

HOW TO IMPROVE:
    - Follow the face smoothly over time (moving crop) instead of one fixed position.
    - Support two speakers (split screen) and screen-recordings (zoom on the active area).
    - Use a better detector (MediaPipe / YOLO face) for side-faces and small faces.
"""

from pathlib import Path

from . import follow

OUT_W, OUT_H = 1080, 1920      # the default picture size (9:16). v0.13: any shape/size, see canvas_for()

# ---- v0.13: choices for the shape, size, fit and quality of the finished picture ----------
ASPECTS = {"9:16": (9, 16), "1:1": (1, 1), "4:5": (4, 5), "16:9": (16, 9)}   # plus "original"
SIZES = (480, 720, 1080, 1440, 2160)        # length of the SHORT side in pixels (1080 = "1080p": 1080x1920 tall, 1920x1080 wide); "native" also allowed
FITS = ("auto", "face", "center", "blur", "black", "color")
QUALITIES = ("draft", "balanced", "high", "max")
FPS_CHOICES = (24, 25, 30, 50, 60)


def _even(number) -> int:
    """Nearest even whole number (video sizes must be even)."""
    return max(2, int(round(number)) // 2 * 2)


def _hex(text, default="000000") -> str:
    """A colour such as 'ffcc00' (6 hex letters) or the default."""
    text = str(text or "").lstrip("#")
    return text.lower() if len(text) == 6 and all(c in "0123456789abcdefABCDEF" for c in text) else default


def clean_output(data) -> dict:
    """Make the output settings from the window safe. Unknown values fall back to good defaults."""
    data = data if isinstance(data, dict) else {}
    aspect = data.get("aspect") if data.get("aspect") in ASPECTS or data.get("aspect") == "original" else "9:16"
    size = data.get("size")
    try:
        size = "native" if size == "native" else (int(size) if int(size) in SIZES else 1080)
    except (TypeError, ValueError):
        size = 1080
    try:
        fps = int(data.get("fps")) if int(data.get("fps")) in FPS_CHOICES else None
    except (TypeError, ValueError):
        fps = None
    return {"aspect": aspect, "size": size, "fit": data.get("fit") if data.get("fit") in FITS else "auto",
            "quality": data.get("quality") if data.get("quality") in QUALITIES else "high", "fps": fps,
            "color": _hex(data.get("color")), **clean_frame(data)}


def clean_frame(data) -> dict:
    """The hand-made framing of one clip: zoom (1 to 4) and pan (-1 to 1 left/right, up/down)."""
    data = data if isinstance(data, dict) else {}

    def num(key, low, high, default):
        try:
            return min(high, max(low, float(data.get(key, default))))
        except (TypeError, ValueError):
            return default
    out = {"zoom": round(num("zoom", 1.0, 4.0, 1.0), 3), "pan_x": round(num("pan_x", -1, 1, 0.0), 3),
           "pan_y": round(num("pan_y", -1, 1, 0.0), 3)}
    if data.get("fit") in FITS:                       # a clip may choose its own fit
        out["fit"] = data["fit"]
    return out


def canvas_for(aspect, size, src_w: int, src_h: int, crops: bool):
    """(width, height) of the finished picture.

    size = short side in pixels (like "1080p"), or "native" = never enlarge the original pixels:
      crops=True  -> the biggest cut-out of that shape that fits inside the source
      crops=False -> the smallest picture that holds the whole source at its own size
    """
    src_ar = src_w / src_h
    ar = src_ar if aspect in (None, "", "original") else ASPECTS.get(aspect, (9, 16))[0] / ASPECTS.get(aspect, (9, 16))[1]
    if size in (None, "", "native"):
        if crops:
            w, h = (src_h * ar, src_h) if src_ar > ar else (src_w, src_w / ar)
        else:
            w, h = (src_w, src_w / ar) if src_ar > ar else (src_h * ar, src_h)
        return _even(w), _even(h)
    short_side = int(size)
    w, h = (short_side * ar, short_side) if ar >= 1 else (short_side, short_side / ar)
    return _even(w), _even(h)


def resolve_mode(mode: str, face_x) -> str:
    """auto -> face crop when a face was found, else blurred whole picture. face without face -> center."""
    if mode == "auto":
        mode = "face" if face_x is not None else "blur"
    if mode == "face" and face_x is None:
        mode = "center"
    return mode


def enlargement(mode: str, src_w: int, src_h: int, canvas, zoom: float = 1.0) -> float:
    """How many times the original pixels are stretched (1.0 = sharp, 2.0 = twice as big = soft)."""
    cw, ch = canvas
    src_ar, ca = src_w / src_h, cw / ch
    zoom = max(1.0, float(zoom))
    if mode in ("face", "center"):
        crop_w = (src_h * ca if src_ar > ca else src_w) / zoom
        return round(cw / crop_w, 2)
    fit_w = cw if src_ar >= ca else ch * src_ar
    return round(fit_w * zoom / src_w, 2)





def detect_face_x(video: Path, start: float, end: float, src_w: int):
    """Typical face centre (x pixel) in [start, end], or None if no reliable face."""
    try:
        import cv2
    except ImportError:
        return None   # OpenCV not installed -> caller falls back to blur/center
    if not hasattr(cv2, "CascadeClassifier"):
        return None   # OpenCV 5 removed this detector (requirements keep us on 4.x)
    cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(str(video))
    xs, tried, t = [], 0, start
    while t < end and tried < 40:            # at most 40 samples keeps it fast
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        scale = 480 / frame.shape[0]         # shrink for speed
        small = cv2.resize(frame, None, fx=scale, fy=scale)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        faces = cascade.detectMultiScale(gray, 1.2, 5, minSize=(40, 40))
        if len(faces):
            x, y, w, h = max(faces, key=lambda f: f[2] * f[3])   # biggest face
            xs.append((x + w / 2) / scale)   # back to original pixel scale
        tried += 1
        t += 1.0
    cap.release()
    if tried == 0 or len(xs) / tried < 0.2:  # found in fewer than 20% of samples
        return None
    xs.sort()
    return xs[len(xs) // 2]                  # median = ignores odd outliers


def build_filter(mode: str, src_w: int, src_h: int, face_x=None, canvas=None, zoom: float = 1.0,
                 pan=(0.0, 0.0), color: str = "000000") -> str:
    """Return the ffmpeg -vf text that makes the finished picture (default 1080x1920).

    mode:   face / center = cut-out (crop) of the picture;  blur / black / color = whole picture
            inside the frame with a blurred / black / coloured background;  auto = face or blur
    canvas: (width, height) of the finished picture      zoom: 1 to 4 (hand zoom)
    pan:    (left-right, up-down) from -1 to 1            face_x: one position, or a list from follow.py
    """
    cw, ch = canvas or (OUT_W, OUT_H)
    zoom = min(4.0, max(1.0, float(zoom)))
    px, py = (min(1.0, max(-1.0, float(v))) for v in (pan or (0.0, 0.0)))
    src_ar, ca = src_w / src_h, cw / ch
    mode = resolve_mode(mode, face_x)

    if abs(src_ar / ca - 1) < 0.02 and zoom == 1.0 and px == 0 and py == 0:   # already the right shape
        return f"scale={cw}:{ch}:flags=lanczos"

    if mode in ("face", "center"):
        crop_w, crop_h = (src_h * ca, src_h) if src_ar > ca else (src_w, src_w / ca)
        crop_w, crop_h = min(_even(crop_w / zoom), src_w // 2 * 2), min(_even(crop_h / zoom), src_h // 2 * 2)
        centre = face_x if (mode == "face" and face_x is not None) else src_w / 2
        spare_x, spare_y = src_w - crop_w, src_h - crop_h
        if isinstance(centre, list):                   # the crop moves during the clip
            x = follow.crop_x(centre, crop_w, src_w)
        else:
            x = int(min(max(centre - crop_w / 2 + px * spare_x / 2, 0), spare_x))
        y = int(min(max(spare_y / 2 + py * spare_y / 2, 0), spare_y))
        return f"crop={crop_w}:{crop_h}:{x}:{y},scale={cw}:{ch}:flags=lanczos"

    fit_w = cw if src_ar >= ca else ch * src_ar        # width of the whole picture inside the frame
    fg_w = _even(fit_w * zoom)
    if mode == "blur":
        back = f"[a]scale={cw}:{ch}:force_original_aspect_ratio=increase,crop={cw}:{ch},boxblur=25:5[bg];"
    else:
        colour = "000000" if mode == "black" else _hex(color)
        back = f"[a]scale={cw}:{ch},drawbox=x=0:y=0:w=iw:h=ih:color=0x{colour}@1:t=fill[bg];"
    return ("split[a][b];" + back + f"[b]scale={fg_w}:-2:flags=lanczos[fg];"
            f"[bg][fg]overlay=x=(W-w)/2+({px:.3f}*W/2):y=(H-h)/2+({py:.3f}*H/2)")


def build_game_filter(layout: str, src_w: int, src_h: int, facecam=None, canvas=None, zoom: float = 1.0,
                      pan=(0.0, 0.0), fit=None, color: str = "000000") -> str:
    """ffmpeg filter text for a gameplay short. fit (from the window) may override the layout."""
    cw, ch = canvas or (OUT_W, OUT_H)
    if layout == "stack" and facecam and fit in (None, "auto"):
        top_h = _even(ch * 2 / 3)
        bot_h = ch - top_h                                # gameplay on top, facecam below
        gw = min(src_w, int(src_h * cw / top_h)) // 2 * 2
        gx = (src_w - gw) // 2
        fx, fy, fw, fh = facecam
        cx, cy = int(fx * src_w), int(fy * src_h)
        fcw = max(16, min(int(fw * src_w), src_w - cx)) // 2 * 2
        fch = max(16, min(int(fh * src_h), src_h - cy)) // 2 * 2
        return (
            "split=2[g][f];"
            f"[g]crop={gw}:{src_h}:{gx}:0,scale={cw}:{top_h}:flags=lanczos[top];"
            f"[f]crop={fcw}:{fch}:{cx}:{cy},scale={cw}:{bot_h}:"
            f"force_original_aspect_ratio=increase:flags=lanczos,crop={cw}:{bot_h}[bot];"
            "[top][bot]vstack"
        )
    mode = "blur" if layout == "blur" else "center"
    if fit in ("center", "blur", "black", "color"):
        mode = fit
    elif fit == "face":
        mode = "center"
    return build_filter(mode, src_w, src_h, None, canvas, zoom, pan, color)
