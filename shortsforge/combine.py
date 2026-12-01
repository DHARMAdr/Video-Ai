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
from pathlib import Path

from . import editor, ingest

ORDERS = ("made", "best")


def build_timeline(project_dir: Path, order: str = "made", transition: str = "none",
                   aspect: str = "9:16", resolution: int = 1080) -> dict:
    """An editor timeline made of every finished clip of the project."""
    project_dir = Path(project_dir)
    try:
        entries = json.loads((project_dir / "shorts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        entries = []
    items = [(e, project_dir / "clips" / e["file"]) for e in entries]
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
                          transition: str = "none") -> dict:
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
                for e in entries if float(e.get("end", 0)) > float(e.get("start", 0))]
    if not segments:
        raise ValueError("This project has no clips to combine.")
    transition = transition if transition in editor.TRANSITIONS else "none"
    return {"aspect": aspect if aspect in editor.SIZES or editor.parse_custom(aspect) else "9:16",
            "fit": fit if fit in editor.FITS else "crop", "resolution": resolution, "segments": segments,
            "texts": [], "transition": {"type": transition, "seconds": 0.5}}


def make_strip(project_dir: Path, aspect: str = "9:16", resolution: int = 1080, fit: str = "crop",
               transition: str = "none", from_source: bool = True, log=print) -> dict:
    """Join all shorts of a project into one video INSIDE the project (below the shorts in the window).

    The timeline is saved next to it, so 'Send to editor' can open it for more editing.
    """
    project_dir = Path(project_dir)
    if from_source:
        timeline = build_source_timeline(project_dir, aspect, resolution, fit, transition)
    else:
        timeline = build_timeline(project_dir, "made", transition, aspect, resolution)
        timeline["fit"] = fit if fit in editor.FITS else "crop"
    folder = project_dir / STRIP
    folder.mkdir(exist_ok=True)
    seconds = editor.render(timeline, folder / "strip.mp4", log=log)
    info = {"aspect": timeline["aspect"], "resolution": resolution, "fit": timeline["fit"],
            "from_source": from_source, "seconds": round(seconds, 2), "pieces": len(timeline["segments"]),
            "made": __import__("time").time()}
    (folder / "timeline.json").write_text(json.dumps(timeline, indent=1), encoding="utf-8")
    (folder / "info.json").write_text(json.dumps(info), encoding="utf-8")
    return info


def read_strip(project_dir: Path):
    """What the combined strip of a project is, or None when it was not made yet."""
    folder = Path(project_dir) / STRIP
    try:
        info = json.loads((folder / "info.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info if (folder / "strip.mp4").is_file() else None


def strip_to_editor(project_dir: Path, out_dir: Path) -> dict:
    """Put the strip's timeline in the editor as the current draft (so it can be cropped, given effects ...)."""
    from .app import edits
    try:
        timeline = json.loads((Path(project_dir) / STRIP / "timeline.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("Make the combined video first.")
    edits.save_draft(out_dir, timeline)
    return timeline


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
