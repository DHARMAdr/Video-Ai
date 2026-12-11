"""
tracks.py - the track rows of one timeline (V1, V2, V3, sound tracks, text tracks ...).

WHY it exists:
    The editor used to have four fixed rows (Text, Overlay, Video, Sound). Now the person can add as many
    rows ("tracks") as they like to the SAME timeline and put any kind of clip on any of them, like CapCut.
    This file knows what the track settings MEAN when the video is made:
        hidden  -> the clips on that track are left out of the picture / sound
        muted   -> the clips on that track make no sound (picture stays)
        volume  -> how loud the whole track is (1 = as it is, 0.5 = half, 2 = double), on top of each clip's own volume
        layer   -> which track is drawn on top of which (higher number = closer to the viewer)
    "locked" only matters inside the window (it stops dragging), so it needs nothing here.

HOW it works:
    - The window saves a list  timeline["tracks"] = [{id, name, locked, hidden, muted, layer}, ...]
      The ORDER of the list is the order of the rows on screen. "layer" is separate on purpose: you can
      place a track visually below another one and still decide which one covers which in the result.
    - Every overlay / text / sound has  item["track"] = the id of its track.
    - The special id "main" is the first video row (the pieces joined one after another).
    - apply() returns a COPY of the timeline with the settings already applied, so the render code in
      editor.py does not need to know about tracks at all.

HOW TO IMPROVE:
    - Let the main row be hidden too (today it can only be locked and muted).
    - Let a text track also decide the order of text layers (texts are always drawn above the picture).
"""

MAIN = "main"
MAX_TRACKS = 200


def _volume(value) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 1.0
    return 1.0 if value != value else min(2.0, max(0.0, value))


def clean_tracks(raw) -> list:
    """A safe list of tracks. Bad entries are skipped; the id "main" is always allowed."""
    out, seen = [], set()
    for position, item in enumerate((raw or [])[:MAX_TRACKS]):
        if not isinstance(item, dict):
            continue
        ident = str(item.get("id") or "").strip()[:24]
        if not ident or ident in seen:
            continue
        seen.add(ident)
        try:
            layer = float(item.get("layer"))
        except (TypeError, ValueError):
            layer = float(position)
        out.append({"id": ident, "name": str(item.get("name") or ident).strip()[:40] or ident,
                    "locked": bool(item.get("locked")), "hidden": bool(item.get("hidden")),
                    "muted": bool(item.get("muted")), "volume": _volume(item.get("volume")),
                    "layer": layer if layer == layer else float(position),
                    # v0.23: what a starter row is for (v/t/a), its short role name, and flags that keep it
                    **{key: item[key] for key in ("kind", "role") if isinstance(item.get(key), str) and item[key][:20]},
                    **({"keep": True} if item.get("keep") else {}), **({"seeded": True} if item.get("seeded") else {})})
    return out


def apply(timeline: dict) -> dict:
    """Copy of the timeline with hidden / muted / layer settings already applied."""
    info = {t["id"]: t for t in clean_tracks(timeline.get("tracks"))}
    if not info:
        return timeline
    out = dict(timeline)

    def track_of(item):
        return info.get(str(item.get("track") or "")) if isinstance(item, dict) else None

    def loudness(t):                                  # muted = silent, else the track's own volume
        return 0.0 if t["muted"] else t["volume"]

    main = info.get(MAIN)
    if main and main["hidden"]:                        # v0.20: the main video may be hidden; the result then has a black background
        out["hide_main"] = True
    if main and (main["muted"] or main["volume"] != 1.0):
        out["segments"] = [dict(s, volume=float(s.get("volume", 1.0) or 0.0) * loudness(main))
                           for s in timeline.get("segments") or []]

    overlays = []
    for item in timeline.get("overlays") or []:
        t = track_of(item)
        if t and t["hidden"]:
            continue
        if t and (t["muted"] or t["volume"] != 1.0):
            item = dict(item, volume=float(item.get("volume", 0.0) or 0.0) * loudness(t))
        overlays.append((t["layer"] if t else 1.0, item))
    overlays.sort(key=lambda pair: pair[0])          # stable: same layer keeps its order
    out["overlays"] = [item for _, item in overlays]

    out["texts"] = [x for x in timeline.get("texts") or [] if not (track_of(x) or {}).get("hidden")]
    audio = []
    for item in timeline.get("audio") or []:
        t = track_of(item)
        if t and (t["hidden"] or t["muted"]):
            continue
        if t and t["volume"] != 1.0:
            item = dict(item, volume=float(item.get("volume", 1.0) or 0.0) * t["volume"])
        audio.append(item)
    out["audio"] = audio
    return out
