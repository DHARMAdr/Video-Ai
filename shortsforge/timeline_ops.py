"""
timeline_ops.py - the editing actions of the editor, as plain functions (no window needed).

WHY it exists:
    You asked Forge to do ANYTHING the editor can do, by text or voice: cut 2 to 6 minutes, split,
    speed up, add text and effects, overlays, music, captions, undo, export. The editor screen and
    Forge must work on the SAME data, so the actions live here, tested once, and both use them.

HOW it works:
    - The timeline is the JSON dict the editor already uses (editor.clean() checks it).
    - Every function takes a timeline and returns a NEW one (the old one is not changed), or
      raises ValueError with a sentence that can be shown to the user.
    - Times are "timeline seconds": the position on the finished video, after speed changes.
    - Pieces are counted from 1, like the numbers people say ("piece 2").
    - History(): keeps undo / redo lists next to the draft, so "undo" works from chat too.

HOW TO IMPROVE:
    - Split / keep-range does not work on pieces that use a speed curve or a freeze. Teach it
      to cut inside curves.
    - Add "ripple" options (close the gap after delete) as an explicit choice.
"""

import copy
import json
from pathlib import Path

from . import editor, ingest

MIN_PIECE = 0.2                    # the editor refuses pieces shorter than this
PIECE_FIELDS = {"speed", "volume", "filter", "effect", "zoom", "pan_x", "pan_y", "mirror", "reverse",
                "rotate", "fade_in", "fade_out", "brightness", "contrast", "saturation",
                "stabilize", "enhance", "denoise", "voice"}
MAX_HISTORY = 40


def empty() -> dict:
    return {"aspect": "9:16", "fit": "crop", "segments": [], "texts": [], "overlays": [], "audio": [],
            "music": None, "resolution": 1080, "fps": 30, "range": None,
            "transition": {"type": "none", "seconds": 0.5}}


def _copy(tl: dict) -> dict:
    out = copy.deepcopy(tl) if tl else empty()
    for key in ("segments", "texts", "overlays", "audio"):
        out[key] = out.get(key) or []
    return out


def piece_length(seg: dict) -> float:
    """Seconds the piece takes on the finished video."""
    if seg.get("freeze"):
        return float(seg["freeze"])
    length = (float(seg["end"]) - float(seg["start"])) / max(0.25, float(seg.get("speed") or 1))
    return length * editor.extras.curve_factor(seg.get("curve") or "")


def total_length(tl: dict) -> float:
    return sum(piece_length(s) for s in tl.get("segments", []) if not s.get("disabled"))


def _starts(tl: dict) -> list:
    """Start time of every piece on the timeline."""
    out, at = [], 0.0
    for seg in tl["segments"]:
        out.append(at)
        at += 0 if seg.get("disabled") else piece_length(seg)
    return out


def _index(tl: dict, number) -> int:
    try:
        i = int(number) - 1
    except (TypeError, ValueError):
        raise ValueError("Say which piece (a number, starting at 1).")
    if not 0 <= i < len(tl["segments"]):
        raise ValueError(f"There is no piece {number}. The timeline has {len(tl['segments'])}.")
    return i


def _plain(seg: dict) -> None:
    if seg.get("curve") or seg.get("freeze"):
        raise ValueError("That piece uses a speed curve or a freeze frame, which cannot be cut here. "
                         "Cut it in the editor, or remove the curve first.")


# ---------------------------------------------------------------------------------------------
# Looking
# ---------------------------------------------------------------------------------------------
def describe(tl: dict) -> dict:
    """A short, plain summary the assistant can read (and the user can too)."""
    tl = _copy(tl)
    starts = _starts(tl)
    pieces = []
    for n, (seg, at) in enumerate(zip(tl["segments"], starts), start=1):
        info = {"piece": n, "file": Path(str(seg["source"])).name, "from_source": round(seg["start"], 2),
                "to_source": round(seg["end"], 2), "starts_on_timeline": round(at, 2),
                "seconds": round(piece_length(seg), 2)}
        for key in ("speed", "filter", "effect", "zoom", "volume"):
            if seg.get(key) not in (None, "", "none", 1, 1.0):
                info[key] = seg[key]
        if seg.get("disabled"):
            info["switched_off"] = True
        pieces.append(info)
    return {"pieces": pieces, "total_seconds": round(total_length(tl), 2), "shape": tl.get("aspect", "9:16"),
            "size": tl.get("resolution", 1080), "fps": tl.get("fps", 30),
            "texts": [{"text": t["text"], "start": t.get("start", 0), "end": t.get("end")} for t in tl["texts"]],
            "overlays": len(tl["overlays"]), "music": bool(tl.get("music")),
            "extra_outputs": [f"{o.get('aspect')} {o.get('resolution') or 'original'}" for o in tl.get("outputs") or []],
            "transition": (tl.get("transition") or {}).get("type", "none"),
            "rows": [{"id": t.get("id"), "name": t.get("name"), "locked": bool(t.get("locked")),
                      "hidden": bool(t.get("hidden")), "muted": bool(t.get("muted"))} for t in tl.get("tracks") or []],
            "sounds": len(tl.get("audio") or [])}


# ---------------------------------------------------------------------------------------------
# Pieces: add, cut, split, delete, move, change
# ---------------------------------------------------------------------------------------------
def add_video(tl: dict, source: str, start=None, end=None, position=None) -> dict:
    """Put a video (or a part of it) on the timeline: at the end, or as piece number `position`."""
    tl = _copy(tl)
    source = str(source or "").strip().strip('"')
    if not Path(source).is_file():
        raise ValueError(f"Video not found: {source or '(empty)'}")
    length = ingest.probe(Path(source))["duration"]
    start = 0.0 if start is None else max(0.0, float(start))
    end = length if end is None else min(float(end), length)
    if end - start < MIN_PIECE:
        raise ValueError(f"That range is empty. The video is {length:.1f} seconds long.")
    seg = {"source": source, "start": round(start, 3), "end": round(end, 3)}
    if position:
        tl["segments"].insert(max(0, min(len(tl["segments"]), int(position) - 1)), seg)
    else:
        tl["segments"].append(seg)
    return tl


def _cut_at(tl: dict, at: float) -> bool:
    """Split the piece that contains timeline second `at`. False if `at` is already a boundary."""
    starts = _starts(tl)
    for i, (seg, begin) in enumerate(zip(tl["segments"], starts)):
        if seg.get("disabled"):
            continue
        end = begin + piece_length(seg)
        if begin + 1e-6 < at < end - 1e-6:
            _plain(seg)
            speed = max(0.25, float(seg.get("speed") or 1))
            cut = float(seg["start"]) + (at - begin) * speed
            if cut - seg["start"] < MIN_PIECE or seg["end"] - cut < MIN_PIECE:
                raise ValueError("That would leave a piece shorter than 0.2 seconds.")
            first, second = copy.deepcopy(seg), copy.deepcopy(seg)
            first["end"], second["start"] = round(cut, 3), round(cut, 3)
            second["fade_in"], first["fade_out"] = 0.0, 0.0
            tl["segments"][i:i + 1] = [first, second]
            return True
    return False


def split(tl: dict, at: float) -> dict:
    """Cut the timeline in two at timeline second `at`."""
    tl = _copy(tl)
    at = float(at)
    if not 0 < at < total_length(tl):
        raise ValueError(f"Pick a time between 0 and {total_length(tl):.1f} seconds.")
    if not _cut_at(tl, at):
        raise ValueError("There is already a cut at that time.")
    return tl


def keep_range(tl: dict, from_s: float, to_s: float) -> dict:
    """Keep only the part between two timeline seconds; everything else is cut away."""
    tl = _copy(tl)
    a, b = float(from_s), float(to_s)
    total = total_length(tl)
    if a < 0 or b <= a:
        raise ValueError("The end must be after the start.")
    if a >= total:
        raise ValueError(f"The timeline is only {total:.1f} seconds long.")
    b = min(b, total)
    _cut_at(tl, a)
    _cut_at(tl, b)
    kept, starts = [], _starts(tl)
    for seg, begin in zip(tl["segments"], starts):
        if seg.get("disabled") or (begin >= a - 1e-6 and begin + piece_length(seg) <= b + 1e-6):
            kept.append(seg)
    tl["segments"] = kept
    for item in tl["texts"]:                             # texts move with the new start
        item["start"] = max(0.0, item.get("start", 0) - a)
        item["end"] = max(item["start"] + 0.2, item.get("end", 3) - a)
    tl["texts"] = [t for t in tl["texts"] if t["start"] < b - a]
    return tl


def remove_range(tl: dict, from_s: float, to_s: float) -> dict:
    """Cut a part out and close the gap."""
    tl = _copy(tl)
    a, b = float(from_s), float(to_s)
    if a < 0 or b <= a:
        raise ValueError("The end must be after the start.")
    _cut_at(tl, a)
    _cut_at(tl, min(b, total_length(tl)))
    kept, starts = [], _starts(tl)
    for seg, begin in zip(tl["segments"], starts):
        inside = begin >= a - 1e-6 and begin + piece_length(seg) <= b + 1e-6
        if seg.get("disabled") or not inside:
            kept.append(seg)
    if not kept:
        raise ValueError("That would remove everything.")
    tl["segments"] = kept
    gap = b - a
    for item in tl["texts"]:                             # later texts move earlier
        if item.get("start", 0) >= b:
            item["start"] -= gap
            item["end"] = item.get("end", item["start"] + 3) - gap
    return tl


def delete_piece(tl: dict, number) -> dict:
    tl = _copy(tl)
    del tl["segments"][_index(tl, number)]
    return tl


def move_piece(tl: dict, number, to) -> dict:
    tl = _copy(tl)
    i = _index(tl, number)
    seg = tl["segments"].pop(i)
    tl["segments"].insert(max(0, min(len(tl["segments"]), int(to) - 1)), seg)
    return tl


def change_piece(tl: dict, number=None, **changes) -> dict:
    """Set speed, filter, effect, zoom ... on one piece (number) or on ALL pieces (number=None)."""
    tl = _copy(tl)
    wanted = {k: v for k, v in changes.items() if k in PIECE_FIELDS and v is not None}
    if not wanted:
        raise ValueError("Say what to change (speed, filter, effect, zoom, volume ...).")
    if "filter" in wanted and wanted["filter"] not in editor.FILTERS:
        raise ValueError("Unknown filter. Choose from: " + ", ".join(editor.FILTERS))
    if "effect" in wanted and wanted["effect"] not in editor.EFFECTS:
        raise ValueError("Unknown effect. Choose from: " + ", ".join(editor.EFFECTS))
    targets = range(len(tl["segments"])) if number in (None, 0, "all") else [_index(tl, number)]
    if not tl["segments"]:
        raise ValueError("The timeline is empty. Add a video first.")
    for i in targets:
        tl["segments"][i].update(wanted)
    return tl


# ---------------------------------------------------------------------------------------------
# Text, overlays, music, look of the whole video
# ---------------------------------------------------------------------------------------------
def add_text(tl: dict, text: str, start=0.0, end=None, y=0.2, size=80, color="#ffffff",
             style="outline", anim="pop") -> dict:
    tl = _copy(tl)
    text = str(text or "").strip()
    if not text:
        raise ValueError("Say which words to show.")
    start = max(0.0, float(start or 0))
    end = float(end) if end else min(start + 3.0, max(start + 0.5, total_length(tl)))
    if len(tl["texts"]) >= editor.MAX_TEXTS:
        raise ValueError("There are already too many texts.")
    tl["texts"].append({"text": text[:200], "start": start, "end": max(end, start + 0.2),
                        "x": 0.5, "y": float(y), "size": float(size), "color": color,
                        "style": style if style in editor.TEXT_STYLES else "outline",
                        "anim": anim if anim in editor.TEXT_ANIMATIONS else "pop", "pop": anim != "none"})
    return tl


def clear_texts(tl: dict) -> dict:
    tl = _copy(tl)
    tl["texts"] = []
    return tl


def set_captions(tl: dict, captions: list) -> dict:
    """Replace the texts with caption lines [{"text","start","end"}] (made from speech)."""
    tl = _copy(tl)
    tl["texts"] = [{"text": c["text"], "start": c["start"], "end": c["end"], "x": 0.5, "y": 0.72,
                    "size": 70, "color": "#ffffff", "style": "outline", "anim": "none", "pop": False}
                   for c in captions]
    return tl


def add_overlay(tl: dict, source: str, start=0.0, end=None, x=0.5, y=0.5, scale=0.4,
                opacity=1.0, kind=None) -> dict:
    """Lay another video, a picture or a sticker over the timeline (picture-in-picture)."""
    tl = _copy(tl)
    source = str(source or "").strip().strip('"')
    suffix = Path(source).suffix.lower()
    if kind is None:
        kind = "sticker" if (source in editor.layers.STICKERS or source.startswith("emoji:")) else \
            ("image" if suffix in editor.layers.IMAGE_TYPES else "video")
    start = max(0.0, float(start or 0))
    if end is None:
        end = start + (ingest.probe(Path(source))["duration"] if kind == "video" and Path(source).is_file() else 3.0)
    tl["overlays"].append({"kind": kind, "source": source, "start": start, "end": float(end),
                           "x": float(x), "y": float(y), "scale": float(scale), "opacity": float(opacity)})
    editor.layers.clean_overlays(tl["overlays"])          # raises a clear message if the file is wrong
    return tl


def add_music(tl: dict, path: str, volume=0.35) -> dict:
    tl = _copy(tl)
    if not Path(str(path)).is_file():
        raise ValueError("The music file was not found.")
    tl["music"] = {"path": str(path), "volume": float(volume), "start": 0.0}
    return tl


def set_transition(tl: dict, kind: str, seconds=0.5) -> dict:
    tl = _copy(tl)
    if kind not in editor.TRANSITIONS:
        raise ValueError("Unknown transition. Choose from: " + ", ".join(editor.TRANSITIONS))
    tl["transition"] = {"type": kind, "seconds": float(seconds)}
    return tl


def set_format(tl: dict, aspect=None, resolution=None, fps=None, fit=None) -> dict:
    """Shape (9:16 ...), size (720, 1080, 1440, 2160), frame rate and how the picture fits."""
    tl = _copy(tl)
    if aspect is not None:
        if aspect not in editor.SIZES and not editor.parse_custom(aspect):
            raise ValueError("Unknown shape. Choose from: " + ", ".join(editor.SIZES) + " or type a size like 1280x720.")
        tl["aspect"] = aspect if aspect in editor.SIZES else "%dx%d" % editor.parse_custom(aspect)
    if resolution is not None:
        if int(resolution) not in editor.RESOLUTIONS:
            raise ValueError("Unknown size. Choose from: " + ", ".join(map(str, editor.RESOLUTIONS)))
        tl["resolution"] = int(resolution)
    if fps is not None:
        if int(fps) not in editor.FRAME_RATES:
            raise ValueError("Unknown frame rate. Choose from: " + ", ".join(map(str, editor.FRAME_RATES)))
        tl["fps"] = int(fps)
    if fit is not None:
        if fit not in editor.FITS:
            raise ValueError("Unknown fit. Choose from: " + ", ".join(editor.FITS))
        tl["fit"] = fit
    return tl


# ---------------------------------------------------------------------------------------------
# Draft on disk with undo / redo
# ---------------------------------------------------------------------------------------------
class Draft:
    """The saved draft of the editor plus its undo history. `folder` is the app output folder."""

    def __init__(self, out_dir):
        self.dir = Path(out_dir) / "_editor"
        self.draft_file = self.dir / "draft.json"
        self.history_file = self.dir / "history.json"

    def _read(self, path, default):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    def load(self) -> dict:
        return _copy(self._read(self.draft_file, empty()))

    def _save(self, tl: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.draft_file.write_text(json.dumps(tl), encoding="utf-8")

    def apply(self, action, *args, **kwargs) -> dict:
        """Run one operation (a function of this file) on the draft; save; remember for undo."""
        before = self.load()
        after = action(before, *args, **kwargs)
        editor.clean(after) if after["segments"] else None     # reject a broken result now
        history = self._read(self.history_file, {"undo": [], "redo": []})
        history["undo"] = (history["undo"] + [before])[-MAX_HISTORY:]
        history["redo"] = []
        self.dir.mkdir(parents=True, exist_ok=True)
        self.history_file.write_text(json.dumps(history), encoding="utf-8")
        self._save(after)
        return after

    def undo(self) -> dict:
        history = self._read(self.history_file, {"undo": [], "redo": []})
        if not history["undo"]:
            raise ValueError("There is nothing to undo.")
        history["redo"].append(self.load())
        previous = history["undo"].pop()
        self.history_file.write_text(json.dumps(history), encoding="utf-8")
        self._save(previous)
        return previous

    def redo(self) -> dict:
        history = self._read(self.history_file, {"undo": [], "redo": []})
        if not history["redo"]:
            raise ValueError("There is nothing to redo.")
        history["undo"].append(self.load())
        following = history["redo"].pop()
        self.history_file.write_text(json.dumps(history), encoding="utf-8")
        self._save(following)
        return following


# ---------------------------------------------------------------------------------------------
# Rows (tracks), flip, enhance, remove background  (v0.20: everything the editor buttons do is also here,
# so the Ask Forge assistant can do it by talking).
# HOW TO IMPROVE: let rows be reordered, and let "remove background" also work on the main video row.
# ---------------------------------------------------------------------------------------------
KINDS = {"video": "overlays", "image": "overlays", "sticker": "overlays", "overlay": "overlays",
         "text": "texts", "sound": "audio", "audio": "audio", "piece": "segments", "main": "segments"}


def _row(tl: dict, row) -> dict:
    """Find a row by its name or id (not case sensitive)."""
    wanted = str(row or "").strip().lower()
    for t in tl.get("tracks") or []:
        if wanted in (str(t.get("id")).lower(), str(t.get("name", "")).lower()):
            return t
    raise ValueError("No row with that name. Rows now: " + ", ".join(str(t.get("name")) for t in tl.get("tracks") or []))


def add_row(tl: dict, name="New row") -> dict:
    tl = _copy(tl)
    rows = tl.setdefault("tracks", [])
    if len(rows) >= 200:
        raise ValueError("That is the most rows (200).")
    used = {str(t.get("id")) for t in rows}
    n = len(rows) + 1
    while "r%d" % n in used:
        n += 1
    rows.append({"id": "r%d" % n, "name": str(name or "New row")[:40], "locked": False, "hidden": False,
                 "muted": False, "volume": 1.0, "layer": float(max([t.get("layer", 0) for t in rows] + [0]) + 1)})
    return tl


def set_row(tl: dict, row, locked=None, hidden=None, muted=None, name=None) -> dict:
    tl = _copy(tl)
    t = _row(tl, row)
    for key, value in (("locked", locked), ("hidden", hidden), ("muted", muted)):
        if value is not None:
            t[key] = bool(value)
    if name:
        t["name"] = str(name)[:40]
    return tl


def _item(tl: dict, kind: str, number):
    lst = KINDS.get(str(kind or "").lower())
    if not lst:
        raise ValueError("Say what to change: " + ", ".join(sorted(KINDS)))
    items = tl.get(lst) or []
    if not items:
        raise ValueError("There is nothing of that kind on the timeline yet.")
    if number in (None, 0, "all"):
        return items
    i = int(number) - 1
    if not 0 <= i < len(items):
        raise ValueError("Number %s does not exist (1 to %d)." % (number, len(items)))
    return [items[i]]


def flip(tl: dict, kind: str, number=None, reverse=None, mirror=None, rotate=None) -> dict:
    """Reverse / mirror / rotate pieces, overlays, texts or sounds (reverse: video pieces, video overlays, sounds)."""
    tl = _copy(tl)
    for it in _item(tl, kind, number):
        if reverse is not None and KINDS[str(kind).lower()] != "texts":
            it["reverse"] = bool(reverse)
        if mirror is not None and KINDS[str(kind).lower()] != "audio":
            it["mirror"] = bool(mirror)
        if rotate is not None and KINDS[str(kind).lower()] not in ("audio",):
            it["rotate"] = float(rotate) if KINDS[str(kind).lower()] != "segments" else int(rotate) % 360
    return tl


def enhance(tl: dict, kind: str, number=None, stabilize=None, quality=None, voice=None, denoise=None) -> dict:
    tl = _copy(tl)
    for it in _item(tl, kind, number):
        for key, value in (("stabilize", stabilize), ("enhance", quality), ("voice", voice), ("denoise", denoise)):
            if value is not None:
                it[key] = bool(value)
    return tl


def remove_background(tl: dict, number=None, on=True) -> dict:
    """Cut the main subject (person, animal, bird ...) out of a video or picture overlay."""
    tl = _copy(tl)
    for it in _item(tl, "overlay", number):
        if it.get("kind") == "sticker":
            continue
        it["remove_bg"] = bool(on)
    return tl
