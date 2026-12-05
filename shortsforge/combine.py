"""
combine.py - joins all the shorts of a project into ONE video that you can still edit.

WHY it exists:
    You asked for "all shorts in one video, but I can still cut, move or combine them by hand".
    So this does not just glue files: it builds an editor TIMELINE (the same JSON the editor
    uses) with one segment per clip. Open it in the editor to reorder, trim, add text, etc.

HOW it works:
    1. build_timeline(): one segment per clip (in made order or best-score first),
       with an optional transition (none / fade / dissolve ...).
    2. combine(): saves that timeline as a draft and, if render=True, renders the final MP4
       into the project called "Edits" so it shows in the Clips tab.

HOW TO IMPROVE:
    - Add a title card between clips and a progress bar; remember the order the user dragged.
"""

import json
import re
from pathlib import Path

from . import editor, ingest

ORDERS = ("made", "best")


def _pick(entries: list, numbers) -> list:
    """Keep only the shots whose 1-based numbers are in `numbers` (None = keep every shot).

    WHY: the Clips tab lets you tick some shots (for example 1 to 5 of 20) and combine just those.
    HOW: numbers are the same 1-based numbers shown on the cards; unknown numbers are ignored."""
    if not numbers:
        return list(entries)
    wanted = {int(n) for n in numbers if str(n).lstrip("-").isdigit()}
    return [e for i, e in enumerate(entries, 1) if i in wanted]


def build_timeline(project_dir: Path, order: str = "made", transition: str = "none",
                   aspect: str = "9:16", resolution: int = 1080, numbers=None) -> dict:
    """An editor timeline made of every finished clip of the project."""
    project_dir = Path(project_dir)
    try:
        entries = json.loads((project_dir / "shorts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        entries = []
    items = [(e, project_dir / "clips" / e["file"]) for e in _pick(entries, numbers)]
    items = [(e, p) for e, p in items if p.is_file()]
    if not items:
        raise ValueError("This project has no clips to combine.")
    if order == "best":
        items.sort(key=lambda it: -float((it[0].get("score") or {}).get("total", 0)))
    segments = []
    for entry, path in items:
        length = ingest.probe(path)["duration"]
        segments.append({"source": str(path), "start": 0.0, "end": round(length, 3)})
    transition = transition if transition in editor.TRANSITIONS else "none"
    try:                                        # keep the picture shape the shorts were made in
        made = json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
        aspect = (made.get("output") or {}).get("aspect", aspect)
    except (OSError, ValueError):
        pass
    return {"aspect": aspect if aspect in editor.SIZES else "9:16", "fit": "crop",
            "resolution": resolution, "segments": segments, "texts": [],
            "transition": {"type": transition, "seconds": 0.5}}


STRIP = "_strip"


def build_source_timeline(project_dir: Path, aspect: str = "9:16", resolution: int = 1080, fit: str = "crop",
                          transition: str = "none", numbers=None) -> dict:
    """A timeline that cuts every short straight from the ORIGINAL video (not from the finished clips).

    WHY: a finished short is already cropped to one shape. Re-framing THAT file again would throw away
         picture. Cutting from the original every time lets you switch 9:16 / 16:9 / 1:1 / original
         as often as you like without losing quality.
    HOW: one segment per short using its start and end in the original video.
    """
    project_dir = Path(project_dir)
    entries = json.loads((project_dir / "shorts.json").read_text(encoding="utf-8"))
    meta = json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
    source = Path(str(meta.get("video") or ""))
    if not source.is_file():
        raise ValueError("The original video is not on this PC any more, so the shorts cannot be "
                         "cut again from it. Use 'keep captions' (it joins the finished shorts).")
    segments = [{"source": str(source), "start": float(e["start"]), "end": float(e["end"])}
                for e in _pick(entries, numbers) if float(e.get("end", 0)) > float(e.get("start", 0))]
    if not segments:
        raise ValueError("This project has no clips to combine.")
    transition = transition if transition in editor.TRANSITIONS else "none"
    return {"aspect": aspect if aspect in editor.SIZES or editor.parse_custom(aspect) else "9:16",
            "fit": fit if fit in editor.FITS else "crop", "resolution": resolution, "segments": segments,
            "texts": [], "transition": {"type": transition, "seconds": 0.5}}


def make_strip(project_dir: Path, aspect: str = "9:16", resolution: int = 1080, fit: str = "crop",
               transition: str = "none", from_source: bool = True, log=print, numbers=None,
               name: str = "") -> dict:
    """Join all shorts of a project into one video INSIDE the project (below the shorts in the window).

    The timeline is saved next to it, so 'Send to editor' can open it for more editing.
    """
    project_dir = Path(project_dir)
    if from_source:
        timeline = build_source_timeline(project_dir, aspect, resolution, fit, transition, numbers)
    else:
        timeline = build_timeline(project_dir, "made", transition, aspect, resolution, numbers)
        timeline["fit"] = fit if fit in editor.FITS else "crop"
    if numbers:                                  # a chosen group: its own folder, so "All shots" stays as it is
        cid = "c" + str(int(__import__("time").time() * 1000))
        folder = project_dir / COMBINED / cid
        folder.mkdir(parents=True, exist_ok=True)
    else:
        cid = ""
        folder = project_dir / STRIP
        folder.mkdir(exist_ok=True)
    seconds = editor.render(timeline, folder / "strip.mp4", log=log)
    info = {"aspect": timeline["aspect"], "resolution": resolution, "fit": timeline["fit"],
            "from_source": from_source, "seconds": round(seconds, 2), "pieces": len(timeline["segments"]),
            "made": __import__("time").time()}
    if cid:
        info.update({"id": cid, "numbers": sorted({int(n) for n in numbers}),
                     "name": (name or "").strip()[:60] or "Shots " + _range_text(numbers)})
    (folder / "timeline.json").write_text(json.dumps(timeline, indent=1), encoding="utf-8")
    (folder / "info.json").write_text(json.dumps(info), encoding="utf-8")
    return info


COMBINED = "_combined"


def _range_text(numbers) -> str:
    """[1,2,3,5] -> '1-3, 5' (short, readable name for a chosen group)."""
    nums = sorted({int(n) for n in numbers})
    parts, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        parts.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ", ".join(parts)


def _combined_folder(project_dir: Path, cid: str) -> Path:
    if not re.fullmatch(r"c\d{6,16}", str(cid or "")):
        raise ValueError("Unknown combined video.")
    return Path(project_dir) / COMBINED / cid


def list_combined(project_dir: Path) -> list:
    """Every combined video made from a chosen group of shots (newest first)."""
    base, found = Path(project_dir) / COMBINED, []
    for folder in (base.iterdir() if base.is_dir() else []):
        try:
            info = json.loads((folder / "info.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (folder / "strip.mp4").is_file():
            info["id"] = folder.name
            found.append(info)
    return sorted(found, key=lambda i: -float(i.get("made", 0)))


def delete_combined(project_dir: Path, cid: str) -> None:
    """Remove one combined video (the shots themselves are never touched)."""
    import shutil
    folder = _combined_folder(project_dir, cid)
    if folder.is_dir():
        shutil.rmtree(folder, ignore_errors=True)


def read_strip(project_dir: Path):
    """What the combined strip of a project is, or None when it was not made yet."""
    folder = Path(project_dir) / STRIP
    try:
        info = json.loads((folder / "info.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info if (folder / "strip.mp4").is_file() else None


def strip_to_editor(project_dir: Path, out_dir: Path, cid: str = "") -> dict:
    """Put the strip's timeline in the editor in a NEW sequence (your other sequences stay as they are)."""
    from . import sequences
    try:
        folder = _combined_folder(project_dir, cid) if cid else Path(project_dir) / STRIP
        timeline = json.loads((folder / "timeline.json").read_text(encoding="utf-8"))
        label = json.loads((folder / "info.json").read_text(encoding="utf-8")).get("name") if cid else ""
    except (OSError, ValueError):
        raise ValueError("Make the combined video first.")
    sequences.add_sequence(out_dir, (f"{label} - " if label else "All shots - ")
                           + Path(project_dir).name.replace('_', ' '), timeline)
    return timeline


def shot_timeline(project_dir: Path, number: int):
    """The timeline for ONE shot, cut from the ORIGINAL video. Returns (timeline, title, note).

    WHY (the bug you found): "Edit in editor" used to add the finished 9:16 file. That file is already
         cropped, so choosing "original" or 16:9 could only add blurry bars. Cutting from the original
         video keeps all of the picture, so any shape can be made later without losing quality.
    FALLBACK: when the original video is gone, the finished file is used and the note says so.
    """
    project_dir = Path(project_dir)
    entries = json.loads((project_dir / "shorts.json").read_text(encoding="utf-8"))
    if not 1 <= number <= len(entries):
        raise ValueError(f"There is no shot {number}. This project has {len(entries)}.")
    entry = entries[number - 1]
    try:
        meta = json.loads((project_dir / "project.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        meta = {}
    source = Path(str(meta.get("video") or ""))
    aspect = (meta.get("output") or {}).get("aspect", "9:16")
    aspect = aspect if aspect in editor.SIZES or editor.parse_custom(aspect) else "9:16"
    title = str(entry.get("title") or "").strip() or f"Shot {number}"
    if source.is_file() and float(entry.get("end", 0)) > float(entry.get("start", 0)):
        seg = {"source": str(source), "start": float(entry["start"]), "end": float(entry["end"])}
        return ({"aspect": aspect, "fit": "crop", "resolution": 1080, "segments": [seg], "texts": []},
                title, "")
    clip = project_dir / "clips" / str(entry.get("file", ""))
    if not clip.is_file():
        raise ValueError("Neither the original video nor this shot's file is on this PC.")
    length = ingest.probe(clip)["duration"]
    return ({"aspect": aspect, "fit": "crop", "resolution": 1080,
             "segments": [{"source": str(clip), "start": 0.0, "end": round(length, 3)}], "texts": []},
            title, "The original video is missing, so the finished shot was used (it keeps its shape).")


def shot_to_sequence(project_dir: Path, out_dir: Path, number: int) -> dict:
    """"Edit in editor" for one shot: a NEW sequence named "Shot N - title" holding that shot."""
    from . import sequences
    timeline, title, note = shot_timeline(project_dir, number)
    result = sequences.add_sequence(out_dir, f"Shot {number} - {title}", timeline)
    result["note"] = note
    return result


def combine(project_dir: Path, out_dir: Path, order: str = "made", transition: str = "none",
            render: bool = True, log=print) -> dict:
    """Make the combined timeline; optionally render it. Returns {'timeline', 'file'?, 'seconds'?}."""
    from .app import edits
    timeline = build_timeline(project_dir, order, transition)
    edits.save_draft(out_dir, timeline)             # opens in the editor, ready to change
    result = {"timeline": timeline, "clips": len(timeline["segments"])}
    if render:
        done = edits.export(out_dir, timeline, title=f"All shorts of {Path(project_dir).name}", log=log)
        result.update(done)
    return result
