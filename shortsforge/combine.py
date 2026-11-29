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
