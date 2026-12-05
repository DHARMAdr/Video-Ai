"""
sequences.py - several small timelines ("sequences") in the same editor, like CapCut's multiple timelines.

WHY it exists:
    You want to cut a few minutes from one long video, cut a few from another, put each result on its
    own small timeline, and export each one as its own short. Before, the editor had ONE timeline only.

HOW it works:
    - The editor's normal draft (_editor/draft.json) is always the ACTIVE sequence. Nothing else in the
      app had to change: every editor tool keeps working on the active one.
    - _editor/sequences.json keeps the other sequences and a clipboard:
          {"active": "s1", "items": [{"id", "name", "timeline"}], "clipboard": {"segments": [...]}}
    - new / switch save the active timeline back into its slot first, so nothing is lost.
    - copy_range / cut_range put the pieces between two times on the clipboard (cut also removes them);
      paste_here adds the clipboard to the end of the active sequence (or at a time).
    - The ORIGINAL video is always the source, so pasted pieces keep full quality.

HOW TO IMPROVE:
    - Paste at the playhead with a ripple; copy overlays and texts too; drag a range between tabs.
"""

import json
from pathlib import Path

from . import editor, timeline_ops

MAX_SEQUENCES = 12


def _paths(out_dir):
    folder = Path(out_dir) / "_editor"
    return folder, folder / "sequences.json"


def _read(out_dir) -> dict:
    """The saved store, always in a clean shape (a default one when there is none yet)."""
    _, file = _paths(out_dir)
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    items = [i for i in data.get("items", []) if isinstance(i, dict) and i.get("id")]
    if not items:
        items = [{"id": "s1", "name": "Sequence 1", "timeline": None}]
    active = data.get("active") if data.get("active") in {i["id"] for i in items} else items[0]["id"]
    clip = data.get("clipboard") if isinstance(data.get("clipboard"), dict) else None
    return {"active": active, "items": items, "clipboard": clip}


def _write(out_dir, data: dict) -> None:
    folder, file = _paths(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(data), encoding="utf-8")


def _park_active(out_dir, data: dict) -> None:
    """Copy the editor's current draft into the active sequence's slot (and its active timeline tab)."""
    draft = timeline_ops.Draft(out_dir)
    for item in data["items"]:
        if item["id"] == data["active"]:
            item["timeline"] = draft.load()
            tabs = item.get("tabs")
            if tabs:                                         # keep the active timeline tab in step
                item["tab"] = min(max(int(item.get("tab", 0)), 0), len(tabs) - 1)
                tabs[item["tab"]]["timeline"] = item["timeline"]


def listing(out_dir) -> dict:
    """What the tab bar shows: names, which is active, how long each is, and whether the clipboard is full."""
    data = _read(out_dir)
    _park_active(out_dir, data)
    rows = []
    for item in data["items"]:
        tl = item["timeline"] or timeline_ops.empty()
        rows.append({"id": item["id"], "name": item["name"], "active": item["id"] == data["active"],
                     "pieces": len(tl.get("segments", [])), "seconds": round(timeline_ops.total_length(tl), 1)})
    clip = data["clipboard"]
    active = next(i for i in data["items"] if i["id"] == data["active"])
    return {"timelines": _tab_rows(active), "sequences": rows, "clipboard": len(clip["segments"]) if clip else 0,
            "clipboard_seconds": round(sum(timeline_ops.piece_length(s) for s in clip["segments"]), 1) if clip else 0}


def new(out_dir, name: str = "") -> dict:
    data = _read(out_dir)
    if len(data["items"]) >= MAX_SEQUENCES:
        raise ValueError(f"You can have up to {MAX_SEQUENCES} sequences. Delete one first.")
    _park_active(out_dir, data)
    numbers = [int(i["id"][1:]) for i in data["items"] if i["id"][1:].isdigit()]
    ident = f"s{max(numbers or [0]) + 1}"
    data["items"].append({"id": ident, "name": str(name).strip()[:40] or f"Sequence {len(data['items']) + 1}",
                          "timeline": timeline_ops.empty()})
    data["active"] = ident
    timeline_ops.Draft(out_dir)._save(timeline_ops.empty())
    _write(out_dir, data)
    return listing(out_dir)


def _unique(names, base: str) -> str:
    """A name nobody uses yet: "Shot 3", then "Shot 3 (2)", "Shot 3 (3)" ... (case does not matter)."""
    taken = {n.lower() for n in names}
    base = (str(base).strip() or "Sequence")[:34]
    name, n = base, 2
    while name.lower() in taken:
        name, n = f"{base} ({n})", n + 1
    return name


def add_sequence(out_dir, name: str, timeline: dict, activate: bool = True) -> dict:
    """Put a ready-made timeline into a NEW sequence, leaving every other sequence untouched.

    WHY: "Edit in editor" on a shot, the combined video, or a second upload must never change the
         timeline you were working on (sequence 1 keeps the original video). Each gets its own tab.
    HOW: the active draft is parked first; the new sequence gets its own copy of the timeline
         (deep copy through JSON, so later edits in one never reach another); an empty first
         sequence is reused instead of leaving an empty tab behind.
    HOW TO IMPROVE: drag a sequence to reorder the tabs.
    """
    data = _read(out_dir)
    _park_active(out_dir, data)
    timeline = json.loads(json.dumps(timeline))
    editor.clean(timeline)                                   # refuse a broken timeline before saving it
    empty_first = [i for i in data["items"] if not (i["timeline"] or {}).get("segments")]
    if empty_first and len(data["items"]) == 1:
        item = empty_first[0]
        item["name"] = _unique([], name)
        item["timeline"] = timeline
    else:
        if len(data["items"]) >= MAX_SEQUENCES:
            raise ValueError(f"You can have up to {MAX_SEQUENCES} sequences. Delete one first.")
        numbers = [int(i["id"][1:]) for i in data["items"] if i["id"][1:].isdigit()]
        item = {"id": f"s{max(numbers or [0]) + 1}", "name": _unique([i["name"] for i in data["items"]], name),
                "timeline": timeline}
        data["items"].append(item)
    if activate or data["active"] == item["id"]:
        data["active"] = item["id"]
        timeline_ops.Draft(out_dir)._save(timeline)
    _write(out_dir, data)
    out = listing(out_dir)
    out["added"] = item["name"]
    return out


def register_original(out_dir, project_name: str, video, duration: float) -> dict:
    """Make sure the uploaded (original) video of a project sits in its OWN sequence of the editor.

    WHY: you asked that the uploaded video is always in sequence 1, and that a second upload becomes
         sequence 2 - while shots and combined videos open in NEW sequences without touching these.
    HOW: if some sequence already uses this video it does nothing; an empty first sequence is filled
         (the first project becomes sequence 1); otherwise a new, uniquely named sequence is added
         WITHOUT switching to it (you may be editing something else).
    """
    video = str(video)
    data = _read(out_dir)
    for item in data["items"]:
        if any(s.get("source") == video for s in (item["timeline"] or {}).get("segments", [])):
            return listing(out_dir)
    if duration < 0.5:
        return listing(out_dir)
    timeline = {"aspect": "original", "resolution": 0, "fit": "crop",
                "segments": [{"source": video, "start": 0.0, "end": round(float(duration), 3)}]}
    return add_sequence(out_dir, str(project_name).replace("_", " "), timeline, activate=False)


def switch(out_dir, ident: str) -> dict:
    data = _read(out_dir)
    target = next((i for i in data["items"] if i["id"] == ident or i["name"].lower() == str(ident).lower()), None)
    if not target:
        raise ValueError("There is no such sequence.")
    _park_active(out_dir, data)
    data["active"] = target["id"]
    timeline_ops.Draft(out_dir)._save(target["timeline"] or timeline_ops.empty())
    _write(out_dir, data)
    return listing(out_dir)


def rename(out_dir, ident: str, name: str) -> dict:
    data = _read(out_dir)
    for item in data["items"]:
        if item["id"] == ident:
            item["name"] = str(name).strip()[:40] or item["name"]
    _write(out_dir, data)
    return listing(out_dir)


def delete(out_dir, ident: str) -> dict:
    data = _read(out_dir)
    if len(data["items"]) <= 1:
        raise ValueError("You need at least one sequence. Use Clear all to empty it.")
    _park_active(out_dir, data)
    data["items"] = [i for i in data["items"] if i["id"] != ident]
    if data["active"] == ident:
        data["active"] = data["items"][0]["id"]
        timeline_ops.Draft(out_dir)._save(data["items"][0]["timeline"] or timeline_ops.empty())
    _write(out_dir, data)
    return listing(out_dir)


def copy_range(out_dir, start: float, end: float, cut: bool = False) -> dict:
    """Put the pieces between two timeline times on the clipboard (cut=True also removes them)."""
    draft = timeline_ops.Draft(out_dir)
    tl = draft.load()
    if not tl["segments"]:
        raise ValueError("The timeline is empty. There is nothing to copy.")
    if not end > start >= 0:
        raise ValueError("The end must be after the start.")
    kept = timeline_ops.keep_range(tl, float(start), float(end))
    if not kept["segments"]:
        raise ValueError("Nothing is inside that range.")
    data = _read(out_dir)
    data["clipboard"] = {"segments": json.loads(json.dumps(kept["segments"]))}
    _write(out_dir, data)
    if cut:
        draft.apply(timeline_ops.remove_range, float(start), float(end))
    return listing(out_dir)


def paste_here(out_dir, at=None) -> dict:
    """Add the clipboard to the active sequence: at the end, or before the piece that starts after `at`."""
    data = _read(out_dir)
    clip = data["clipboard"]
    if not clip or not clip["segments"]:
        raise ValueError("The clipboard is empty. Copy a range first.")
    pieces = json.loads(json.dumps(clip["segments"]))

    def add(tl):
        tl = timeline_ops._copy(tl)
        index = len(tl["segments"])
        if at is not None:
            for i, start in enumerate(timeline_ops._starts(tl)):
                if start >= float(at) - 0.001:
                    index = i
                    break
        tl["segments"][index:index] = pieces
        return tl
    timeline_ops.Draft(out_dir).apply(add)
    return listing(out_dir)


def export_all(out_dir, log=print) -> dict:
    """Export EVERY sequence that has video as its own short (each with its own title and outputs)."""
    from .app import edits
    data = _read(out_dir)
    _park_active(out_dir, data)
    done = []
    for item in data["items"]:
        tl = item["timeline"]
        if not tl or not tl.get("segments"):
            continue
        log(f"Exporting {item['name']} ...")
        result = edits.export(Path(out_dir), tl, item["name"], log=log)
        done.extend(result["files"])
    if not done:
        raise ValueError("None of the sequences has a video on it yet.")
    return {"files": done, "project_name": edits.EDITS}


# ---------------------------------------------------------------------------------------------------
# Extra timelines INSIDE one sequence ("Timeline 1", "Timeline 2" ... like CapCut's timeline tabs)
# WHY: you may want two different cuts of the same material in one sequence and flip between them.
# HOW: the sequence keeps a "tabs" list. The editor draft is always the ACTIVE tab, so every editor
#      tool keeps working unchanged. A copy is a deep copy through JSON, so editing one never changes
#      the other. Switching parks the draft first, so nothing is lost.
# HOW TO IMPROVE: show all timelines stacked in one view; drag clips between them.
# ---------------------------------------------------------------------------------------------------
MAX_TIMELINES = 20


def _active_item(data: dict) -> dict:
    return next(i for i in data["items"] if i["id"] == data["active"])


def _ensure_tabs(item: dict) -> list:
    """Give a sequence its tabs list (the old single timeline becomes "Timeline 1")."""
    if not item.get("tabs"):
        item["tabs"] = [{"name": "Timeline 1", "timeline": item.get("timeline") or timeline_ops.empty()}]
        item["tab"] = 0
    return item["tabs"]


def _tab_rows(item: dict) -> list:
    tabs = item.get("tabs") or [{"name": "Timeline 1", "timeline": item.get("timeline")}]
    cur = min(int(item.get("tab", 0)), len(tabs) - 1)
    rows = []
    for n, tab in enumerate(tabs):
        tl = tab.get("timeline") or timeline_ops.empty()
        starts = timeline_ops._starts(tl) if tl.get("segments") else []
        bars = [[round(a, 2), round(timeline_ops.piece_length(g), 2)] for a, g in zip(starts, tl.get("segments", []))]
        rows.append({"index": n, "name": tab["name"], "active": n == cur, "bars": bars[:200],
                     "pieces": len(tl.get("segments", [])), "seconds": round(timeline_ops.total_length(tl), 1)})
    return rows


def _find_tab(tabs: list, ident) -> int:
    s = str(ident).strip().lower()
    for n, tab in enumerate(tabs):
        if s in (str(n + 1), tab["name"].lower(), f"timeline {n + 1}"):
            return n
    raise ValueError("There is no such timeline in this sequence.")


def timeline_new(out_dir, name: str = "", copy: bool = False) -> dict:
    """Add a timeline tab to the active sequence: empty, or an independent copy of the current one."""
    data = _read(out_dir)
    _park_active(out_dir, data)
    item = _active_item(data)
    tabs = _ensure_tabs(item)
    if len(tabs) >= MAX_TIMELINES:
        raise ValueError(f"You can have up to {MAX_TIMELINES} timelines in one sequence. Delete one first.")
    base = json.loads(json.dumps(item["timeline"])) if copy else timeline_ops.empty()
    label = str(name).strip()[:40] or (f"Timeline {len(tabs) + 1}" + (" copy" if copy else ""))
    tabs.append({"name": _unique([t["name"] for t in tabs], label), "timeline": base})
    item["tab"] = len(tabs) - 1
    item["timeline"] = base
    timeline_ops.Draft(out_dir)._save(base)
    _write(out_dir, data)
    return listing(out_dir)


def move_to_timeline(out_dir, target, start: float, end: float, at=None, cut: bool = False) -> dict:
    """Copy (or cut) the pieces between two times of the ACTIVE timeline into ANOTHER timeline of the same sequence.

    WHY: you asked to take a few minutes of a long video from Timeline 1 and put them in Timeline 2.
    HOW: the range is cut out with keep_range (pieces are split at the edges, so a few minutes of one
         long clip works); the copy is inserted in the target at time `at` (or at its end). cut=True
         also removes the range from the source and closes the gap.
    """
    data = _read(out_dir)
    _park_active(out_dir, data)
    item = _active_item(data)
    tabs = _ensure_tabs(item)
    src = item["tab"] = min(max(int(item.get("tab", 0)), 0), len(tabs) - 1)
    dst = _find_tab(tabs, target)
    if dst == src:
        raise ValueError("Pick a different timeline to move the pieces to.")
    if not float(end) > float(start) >= 0:
        raise ValueError("The end must be after the start.")
    source = tabs[src]["timeline"] or timeline_ops.empty()
    kept = timeline_ops.keep_range(source, float(start), float(end))
    if not kept["segments"]:
        raise ValueError("Nothing is inside that range.")
    pieces = json.loads(json.dumps(kept["segments"]))
    goal = timeline_ops._copy(tabs[dst]["timeline"] or timeline_ops.empty())
    index = len(goal["segments"])
    if at is not None:
        for i, begin in enumerate(timeline_ops._starts(goal)):
            if begin >= float(at) - 0.001:
                index = i
                break
    goal["segments"][index:index] = pieces
    tabs[dst]["timeline"] = goal
    if cut:
        try:
            source = timeline_ops.remove_range(source, float(start), float(end))
        except ValueError:                       # the range was the whole timeline: leave it empty (moving everything out is fine)
            source = dict(source, segments=[])
        tabs[src]["timeline"] = source
        item["timeline"] = source
        timeline_ops.Draft(out_dir)._save(source)
    _write(out_dir, data)
    return listing(out_dir)


def timeline_switch(out_dir, ident) -> dict:
    data = _read(out_dir)
    _park_active(out_dir, data)
    item = _active_item(data)
    tabs = _ensure_tabs(item)
    item["tab"] = _find_tab(tabs, ident)
    item["timeline"] = tabs[item["tab"]]["timeline"] or timeline_ops.empty()
    timeline_ops.Draft(out_dir)._save(item["timeline"])
    _write(out_dir, data)
    return listing(out_dir)


def timeline_rename(out_dir, ident, name: str) -> dict:
    data = _read(out_dir)
    item = _active_item(data)
    tabs = _ensure_tabs(item)
    n = _find_tab(tabs, ident)
    tabs[n]["name"] = _unique([t["name"] for k, t in enumerate(tabs) if k != n], str(name).strip()[:40] or tabs[n]["name"])
    _write(out_dir, data)
    return listing(out_dir)


def timeline_delete(out_dir, ident) -> dict:
    data = _read(out_dir)
    _park_active(out_dir, data)
    item = _active_item(data)
    tabs = _ensure_tabs(item)
    if len(tabs) <= 1:
        raise ValueError("A sequence needs at least one timeline. Use Clear all to empty it.")
    n = _find_tab(tabs, ident)
    tabs.pop(n)
    item["tab"] = min(int(item.get("tab", 0)), len(tabs) - 1)
    item["timeline"] = tabs[item["tab"]]["timeline"] or timeline_ops.empty()
    timeline_ops.Draft(out_dir)._save(item["timeline"])
    _write(out_dir, data)
    return listing(out_dir)


def used_media(out_dir) -> list:
    """The videos used in your sequences (active sequence first), skipping files that no longer exist.

    WHY: the Media tab used to list every video found on the PC, including old and deleted ones.
         You asked to see only media that belongs to the sequences / projects you are working on.
    HOW: look at every timeline tab of every sequence and collect the `source` of each piece once.
    HOW TO IMPROVE: also include the original video of the most recent projects.
    """
    data = _read(out_dir)
    _park_active(out_dir, data)
    ordered = sorted(data["items"], key=lambda i: i["id"] != data["active"])
    seen, found = set(), []
    for item in ordered:
        timelines = [t.get("timeline") for t in (item.get("tabs") or [])] or [item.get("timeline")]
        for tl in timelines:
            for seg in (tl or {}).get("segments", []):
                path = str(seg.get("source") or "")
                if not path or path in seen or not Path(path).is_file():
                    continue
                seen.add(path)
                found.append({"path": path, "name": Path(path).name, "sequence": item["name"]})
    return found
