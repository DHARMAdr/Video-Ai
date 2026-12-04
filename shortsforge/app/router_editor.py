"""
router_editor.py - understands editor and settings commands WITHOUT any AI model.

WHY it exists:
    "cut 2 to 6 minutes", "split at 1:30", "add text WOW at 5 seconds", "make it square",
    "undo", "export" should work even when no AI is set up, and instantly. router.py calls
    parse() here for every message; if a rule fits, it returns an intent, else None and the
    normal AI route continues.

HOW it works:
    - parse(raw, low) -> {"intent": "editor", "tool": <assistant tool name>, "args": {...}} or None.
    - execute(intent, run) runs that tool (the same tools the AI uses) and words the answer.
    - Rules only fire when the message talks about the editor / timeline / video as a whole, and
      does NOT name a finished clip ("clip 2" is handled by the older rules in router.py).

HOW TO IMPROVE:
    - Add more phrases (see TESTS in tests/test_forge_control.py) and other languages.
    - Let one sentence hold two actions ("cut 2 to 6 minutes and add captions").
"""

import re

from .. import editor

NUM = r"\d+(?::\d+)*(?:\.\d+)?"
UNIT = r"(?:minutes?|mins?|min|m|seconds?|secs?|sec|s)"
SPAN = re.compile(rf"(?:from\s+|between\s+)?\b({NUM})\s*({UNIT})?\s*(?:to|-|–|until|till|and|through)\s*({NUM})\s*({UNIT})?\b")
SCOPE = re.compile(r"\b(?:editor|timeline|the edit|my edit|whole video|entire video|the video|this video|"
                   r"the whole thing|everything|piece \d+|part \d+)\b")
CLIPWORDS = re.compile(r"\b(?:clips?|shorts?|reels?)\b")


def _seconds(number: str, unit) -> float:
    """'2' + 'minutes' -> 120. '1:05' -> 65. A unit-less number is seconds."""
    if ":" in number:
        total = 0.0
        for part in number.split(":"):
            total = total * 60 + float(part)
        return total
    value = float(number)
    return value * 60 if unit and unit.lower().startswith("m") else value


def span(low: str):
    """(start, end) in seconds from '2 to 6 minutes' / '0:30-1:10' / 'from 10 to 20 seconds'."""
    m = SPAN.search(low)
    if not m:
        return None
    a_num, a_unit, b_num, b_unit = m.groups()
    a_unit = a_unit or b_unit                      # "2 to 6 minutes": the unit belongs to both
    a, b = _seconds(a_num, a_unit), _seconds(b_num, b_unit)
    return (a, b) if b > a else None


def _at(low: str):
    m = re.search(rf"\b(?:at|on|after|from)\s+({NUM})\s*({UNIT})?\b", low)
    return _seconds(m.group(1), m.group(2)) if m else None


def _quoted(raw: str):
    m = re.search(r"[\"“'`]([^\"”'`]{1,200})[\"”'`]", raw)
    return m.group(1).strip() if m else None


def _piece(low: str):
    m = re.search(r"\b(?:piece|part|segment|section)\s+(\d{1,2})\b", low)
    return int(m.group(1)) if m else None


def _intent(tool: str, **args) -> dict:
    return {"intent": "editor", "tool": tool, "args": {k: v for k, v in args.items() if v is not None}}


def _format_args(low: str) -> dict:
    """Shape, size and frame rate named in the text: 'square', '4k', '60 fps'."""
    args = {}
    for word, shape in (("square", "1:1"), ("vertical", "9:16"), ("portrait", "4:5"), ("wide", "16:9"),
                        ("landscape", "16:9"), ("9:16", "9:16"), ("16:9", "16:9"), ("1:1", "1:1"), ("4:5", "4:5")):
        if re.search(rf"(?<![\w:]){re.escape(word)}(?![\w:])", low):
            args["shape"] = shape
            break
    size = re.search(r"\b(480|720|1080|1440|2160)\s*p?\b|\b(4k|2k|full hd)\b", low)
    if size:
        args["size"] = int(size.group(1)) if size.group(1) else {"4k": 2160, "2k": 1440, "full hd": 1080}[size.group(2)]
    fps = re.search(r"\b(24|25|30|50|60)\s*(?:fps|frames)\b", low)
    if fps:
        args["fps"] = int(fps.group(1))
    return args


def parse(raw: str, low: str):
    """An editor/settings intent, or None."""
    scoped = bool(SCOPE.search(low))
    clips = bool(CLIPWORDS.search(low)) and not scoped      # a finished clip: older rules handle it

    # ----- app settings (no scope needed) -----
    m = re.search(r"\b(?:call you|rename (?:yourself|you)(?: to)?|your name (?:is|should be)|change your name to)\s+[\"“']?([A-Za-z0-9 _-]{1,30})[\"”']?\s*$", raw, re.I)
    if m:
        return _intent("set_settings", name=m.group(1).strip())
    m = re.search(r"\b(?:turn|switch|set)\s+(?:the\s+)?(?:web|internet) search\s+(on|off)\b|\b(enable|disable) (?:the\s+)?(?:web|internet) search\b", low)
    if m:
        return _intent("set_settings", web_search=(m.group(1) == "on" or m.group(2) == "enable"))
    m = re.search(r"\badd (?:the )?folder\s+[\"“']?([A-Za-z]:\\[^\"”']+?|/[^\"”']+?)[\"”']?(?:\s+to (?:my )?(?:video )?folders)?\s*$", raw, re.I)
    if m:
        return _intent("set_settings", video_folders=[m.group(1).strip()], _append=True)

    if clips and not re.search(r"\b(?:undo|redo|shortcut|shortcuts|hotkey|error report|sequences?|timelines?)\b", low):
        return None

    # ----- activity / error report -----
    if re.search(r"\b(?:copy|get|give me|show me|send me)\b.*\b(?:error|bug|crash) (?:report|log)\b", low):
        return _intent("get_error_report", copy=True)
    if re.fullmatch(r"(?:please )?(?:open|show|go to)(?: the| my)? (?:activity|errors?|error log|error report|logs?)(?: screen| tab| page)?", low):
        return _intent("open_screen", screen="activity")

    # ----- keyboard shortcuts -----
    if re.search(r"\breset\b.*\b(?:shortcuts?|keys|keyboard)\b", low):
        return _intent("reset_shortcuts")
    m = re.search(r"\b(?:change|set|make|bind|assign|remap)\b.*?\b(?:the )?(?:shortcut|key|hotkey)(?: for| of)?\s+(.+?)\s+(?:to|as|=)\s+([A-Za-z0-9+.,=\[\]\-]+|arrow ?(?:left|right|up|down))\s*$", raw, re.I)
    if m:
        key = re.sub(r"(?i)arrow ?(left|right|up|down)", lambda x: "Arrow" + x.group(1).capitalize(), m.group(2))
        return _intent("set_shortcut", action=m.group(1).strip(" \"'"), key=key)
    if re.search(r"\b(?:list|show|what (?:are|is)|tell me)\b.*\b(?:shortcuts?|hotkeys?|keyboard keys)\b", low):
        words = re.sub(r"(?i)^.*?\b(?:shortcuts?|hotkeys?)\b(?: for| of)?", "", raw).strip(" ?.")
        return _intent("list_shortcuts", query=words or None)
    m = re.fullmatch(r"(?:please )?(?:press|hit|use|do|run)(?: the)?(?: shortcut| key| action)?(?: for)? (.+?)(?: in the editor)?", low)
    if m and not re.search(r"\b(?:clip|short|reel)s?\b", m.group(1)):
        return _intent("press_editor_action", action=m.group(1))
    for pattern, action in ((r"(?:please )?(?:play|pause)(?: the)?(?: video| preview| playback| timeline)?", "play / pause"),
                            (r"(?:please )?zoom (?:the )?timeline in|zoom in (?:the )?timeline", "zoom timeline in"),
                            (r"(?:please )?zoom (?:the )?timeline out|zoom out (?:the )?timeline", "zoom timeline out"),
                            (r"(?:please )?(?:fit|show all of) (?:the )?timeline", "fit timeline"),
                            (r"(?:please )?(?:turn )?(?:snapping|snap)(?: on| off)?", "snapping on / off"),
                            (r"(?:please )?(?:go|jump) to (?:the )?start", "go to start"),
                            (r"(?:please )?(?:go|jump) to (?:the )?end", "go to end"),
                            (r"(?:please )?(?:full ?screen|preview full ?screen)(?: preview)?", "full screen preview")):
        if re.fullmatch(pattern, low):
            return _intent("press_editor_action", action=action)

    # ----- extra timelines inside the same sequence: "new timeline", "copy this timeline", "go to timeline 3" -----
    tnum = re.search(r"\btimeline\s*(?:no\.?\s*)?(\d+)\b", low)
    if re.search(r"\b(?:copy|duplicate|clone)\b.*\b(?:this|current|the)?\s*timeline\b", low) and not span(low):
        return _intent("editor_sequence", action="timeline_copy")
    if re.search(r"\b(?:new|add|create|make|another|extra)\s+(?:a\s+)?timeline\b", low):
        return _intent("editor_sequence", action="timeline_new")
    if tnum and re.search(r"\b(?:switch|go|open|change|use|select|show)\b", low):
        return _intent("editor_sequence", action="timeline_switch", name=f"timeline {tnum.group(1)}")
    if tnum and re.search(r"\b(?:delete|remove|close)\b", low):
        return _intent("editor_sequence", action="timeline_delete", name=f"timeline {tnum.group(1)}")

    # ----- several timelines (sequences) -----
    if re.search(r"\bsequences?\b|\b(?:new|another|separate|second|extra)\s+timeline\b|"
                 r"\b(?:switch|go|change)\b.*\btimeline\s*\d+\b", low):
        num = re.search(r"\b(?:sequence|timeline)\s*(?:no\.?\s*)?(\d+)\b", low)
        if re.search(r"\b(?:export|render|save)\b.*\b(?:all|every|each)\b", low):
            return _intent("editor_sequence", action="export_all")
        if re.search(r"\b(?:new|add|create|make|another)\b", low):
            nm = re.search(r"(?:called|named)\s+['\"]?([\w ]{1,30})", raw)
            return _intent("editor_sequence", action="new", name=nm.group(1).strip() if nm else "")
        if re.search(r"\b(?:switch|go|open|change|use|select|show)\b", low) and num:
            return _intent("editor_sequence", action="switch", name=f"sequence {num.group(1)}")
        if re.search(r"\b(?:delete|remove|close)\b", low):
            return _intent("editor_sequence", action="delete", name=f"sequence {num.group(1)}" if num else "")
        if re.search(r"\b(?:list|show|what)\b", low):
            return _intent("editor_sequence", action="list")
    times = span(low)
    # "copy 0:10 to 0:20" always means the clipboard. A plain "cut 2 to 6 seconds" keeps its old meaning
    # (trim the video), so "cut" only goes to the clipboard when it says so.
    if times and (re.search(r"\bcopy\b", low) or
                  re.search(r"\bcut\b.*\b(?:clipboard|paste|another sequence|other sequence|new sequence)\b", low)):
        return _intent("editor_sequence", action="cut" if re.search(r"\bcut\b", low) else "copy",
                       start_seconds=times[0], end_seconds=times[1])
    if re.search(r"\bpaste\b", low):
        return _intent("editor_sequence", action="paste")

    # ----- several outputs at once: "export both desktop and mobile", "export 16:9 and 9:16 and 1280x720" -----
    shapes = []
    for word, shape in (("desktop", "16:9"), ("computer", "16:9"), ("youtube", "16:9"), ("mobile", "9:16"),
                        ("phone", "9:16"), ("reels", "9:16"), ("tiktok", "9:16"), ("instagram post", "4:5")):
        if re.search(rf"\b{word}\b", low) and shape not in shapes:
            shapes.append(shape)
    for m in re.finditer(r"(?<![\w:])(9:16|16:9|1:1|4:5)(?![\w:])|\b(\d{3,4}\s*[x×]\s*\d{3,4})\b", low):
        shape = m.group(1) or "%dx%d" % __import__("shortsforge.editor", fromlist=["x"]).parse_custom(m.group(2))
        if shape not in shapes:
            shapes.append(shape)
    if len(shapes) >= 2 and re.search(r"\b(?:export|render|save|make|output|both)\b", low) and \
            re.search(r"\b(?:and|both|also|plus|\+|,)\b", low):
        intent = _intent("editor_set_outputs", shapes=shapes[:editor.MAX_OUTPUTS + 1],
                         size=_format_args(low).get("size"))
        intent["then_export"] = bool(re.search(r"\b(?:export|render|save|make)\b", low))
        return intent

    # ----- undo / redo / clear / state / export -----
    if re.fullmatch(r"(?:please )?undo(?: (?:that|the last (?:change|edit|action)|it|last))?", low):
        return _intent("editor_undo")
    if re.fullmatch(r"(?:please )?redo(?: (?:that|it))?", low):
        return _intent("editor_redo")
    if scoped and re.search(r"\b(?:clear|empty|reset|start over)\b", low) and not re.search(r"\btexts?\b|captions?", low):
        return _intent("editor_clear")
    if re.search(r"\b(?:what(?:'s| is) (?:on|in)|show|describe|list)\b.*\b(?:timeline|editor|the edit)\b", low):
        return _intent("editor_state")
    if re.search(r"\b(?:export|render|save|finish)\b", low) and re.search(r"\b(?:timeline|editor|the edit|my edit)\b", low):
        intent = _intent("editor_export")
        intent["before"] = _format_args(low)             # "export in 4k at 60 fps": set the format first
        return intent

    # ----- "send the selected part to the editor" (range marked on screen in Teach) -----
    if re.search(r"\b(?:crop|cut|use|send|take|add|put|move|export|open)\b.*\b(?:this|the|my)\s+(?:selected|marked|chosen|highlighted)?\s*"
                 r"(?:part|range|selection|section|time ?frame|portion)\b", low) and not span(low):
        return {"intent": "editor_add", "text": raw, "range": "selected"}

    # ----- cut / keep / remove a time range -----
    times = span(low)
    if times and not re.search(r"\b(?:find|search|where|make|create|generate|shorts?)\b", low):
        if re.search(r"\b(?:remove|delete|cut out|take out|drop|erase)\b", low):
            return _intent("editor_remove_range", from_seconds=times[0], to_seconds=times[1])
        if re.search(r"\b(?:cut|keep|trim|only|crop)\b", low):
            return _intent("editor_keep_range", from_seconds=times[0], to_seconds=times[1])

    # ----- split / delete / move a piece -----
    if re.search(r"\b(?:split|cut|divide)\b", low) and _at(low) is not None and not times:
        return _intent("editor_split", at_seconds=_at(low))
    piece = _piece(low)
    if piece and re.search(r"\b(?:delete|remove)\b", low):
        return _intent("editor_delete_piece", piece=piece)
    m = re.search(r"\bmove\b.*\b(?:piece|part|segment|section)\s+(\d{1,2})\b.*\bto\b.*?\b(?:position\s+|place\s+)?(\d{1,2})\b", low)
    if m:
        return _intent("editor_move_piece", piece=int(m.group(1)), to_position=int(m.group(2)))

    # ----- format: shape, size, frame rate, fit -----
    if scoped or re.search(r"\b(?:make|set|change|export)\b.*\b(?:it|the video|the edit)\b", low):
        args = _format_args(low)
        if args and re.search(r"\b(?:make|set|change|use|export|render|switch)\b", low):
            return _intent("editor_set_format", **args)

    # ----- captions / text -----
    if scoped and re.search(r"\b(?:captions?|subtitles?)\b", low) and re.search(r"\b(?:add|make|write|generate|create|put)\b", low):
        return _intent("editor_captions")
    if scoped and re.search(r"\b(?:remove|clear|delete)\b.*\b(?:texts?|captions?|subtitles?)\b", low):
        return _intent("editor_clear_texts")
    quoted = _quoted(raw)
    if re.search(r"\b(?:add|put|write|show)\b.*\b(?:text|title|words?)\b", low) and (quoted or scoped):
        words = quoted or re.sub(r"^.*?\b(?:text|title|words?)\b\s*[:=]?\s*", "", raw, flags=re.I)
        words = re.sub(r"\s+\b(?:at|on|from|to|for)\b\s+\d.*$", "", words).strip(" .\"'")
        if words:
            start = _at(low)
            return _intent("editor_add_text", text=words, start_seconds=start if start is not None else 0.0)

    # ----- transition -----
    m = re.search(r"\b(" + "|".join(t for t in editor.TRANSITIONS if t != "none") + r")\b.*\btransitions?\b|\btransitions?\b.*\b(?:to|use|=)\s*(" +
                  "|".join(t for t in editor.TRANSITIONS if t != "none") + r")\b", low)
    if m and (scoped or "transition" in low):
        return _intent("editor_transition", kind=m.group(1) or m.group(2))
    if re.search(r"\b(?:no|remove|without)\b.*\btransitions?\b", low):
        return _intent("editor_transition", kind="none")

    # ----- looks and speed of the whole video / a piece -----
    if scoped:
        from .router import EDIT_WORDS
        changes = {}
        for pattern, key, value in EDIT_WORDS:
            if re.search(pattern, low):
                changes[key] = value
        speed = re.search(r"\b(\d(?:\.\d+)?)\s*x\b", low)
        if speed:
            changes["speed"] = float(speed.group(1))
        zoom = re.search(r"\bzoom(?: in)?(?: to| by)?\s*(\d(?:\.\d+)?)\s*x\b", low)
        if zoom:
            changes["zoom"] = float(zoom.group(1))
        if re.search(r"\breverse\b", low):
            changes["reverse"] = True
        if changes:
            return _intent("editor_change", piece=piece, **changes)

    # ----- put a video on the timeline -----
    if re.search(r"\b(?:add|put|load|open|drop|place|import)\b", low) and re.search(r"\b(?:to|on|in|into)\s+(?:the\s+)?(?:editor|timeline)\b", low):
        return {"intent": "editor_add", "text": raw, "range": span(low)}
    return None


def summary(data: dict) -> str:
    """One readable line about the timeline."""
    t = data.get("timeline") or data
    if "pieces" not in t:
        return ""
    return (f"The timeline now has {len(t['pieces'])} piece(s), {t['total_seconds']:.1f} seconds, "
            f"{t['shape']} at {t['size']}p.")


def execute(intent: dict, run, find_video, context=None):
    """Run an editor intent. `run(tool, **args)` calls a toolbox tool; find_video(text) -> path or None."""
    if intent["intent"] == "editor_add":
        video = find_video(intent["text"])
        if not video:
            return "I could not find that video. Say its name, or press Browse in the Create tab."
        start, end = (None, None) if intent.get("range") == "selected" else (intent.get("range") or (None, None))
        if intent.get("range") == "selected":          # "use the selected part": the range marked on screen
            context = context or {}
            if "start" not in context:
                return "No time range is marked. Mark a start and end in Teach (or the editor) first."
            start, end = context["start"], context["end"]
        data = run("editor_add_video", video=video, start_seconds=start, end_seconds=end)
        return data.get("error") or f"Added it to the editor. {summary(data)}"
    tool, args = intent["tool"], dict(intent["args"])
    if tool in ("editor_keep_range", "editor_remove_range"):
        # "crop 2 to 6 minutes of the video" on an EMPTY timeline: put the video on it first.
        state = run("editor_state")
        if not (state.get("timeline") or state).get("pieces"):
            video = find_video(intent.get("text", ""))
            if not video:
                return "The editor is empty and I could not tell which video you mean. Open one in Teach or Create first, or say its name."
            a, b = args.get("from_seconds"), args.get("to_seconds")
            keep = tool == "editor_keep_range"
            data = run("editor_add_video", video=video, start_seconds=a if keep else None,
                       end_seconds=b if keep else None)
            if "error" in data:
                return data["error"]
            if not keep:
                data = run(tool, **args)
            return data.get("error") or f"Put the video on the editor and cut it. {summary(data)}"
    if intent.get("before"):
        first = run("editor_set_format", **intent["before"])
        if "error" in first:
            return first["error"]
    if args.pop("_append", False):                                   # add a folder to the existing list
        current = run("app_state").get("settings", {}).get("video_folders", [])
        args["video_folders"] = list(current) + [f for f in args["video_folders"] if f not in current]
    data = run(tool, **args)
    if "error" in data:
        return data["error"]
    if tool == "editor_sequence":
        rows = ", ".join(("**" + r["name"] + "**" if r["active"] else r["name"]) + f" ({r['seconds']}s)" for r in data.get("sequences", []))
        if data.get("started"):
            return "Exporting every sequence as its own short. Watch the progress strip."
        return f"Done ({args['action']}). Sequences: {rows}." + (f" Clipboard: {data['clipboard']} piece(s)." if data.get("clipboard") else "")
    if tool == "editor_set_outputs":
        names = ", ".join(args["shapes"])
        if intent.get("then_export"):
            done = run("editor_export")
            return done.get("error") or f"Exporting {len(args['shapes'])} outputs at once: {names}. Watch the progress strip."
        return f"The editor will export {len(args['shapes'])} outputs at once: {names}."
    if tool == "list_shortcuts":
        rows = [f"{k['label']}: {k['key']}" for k in data["shortcuts"]]
        return "Editor shortcuts:\n" + "\n".join(rows) if rows else "Open the editor once, then ask again."
    if tool == "set_shortcut":
        return f"The shortcut for **{data['action']}** is now **{data['key']}**."
    if tool == "reset_shortcuts":
        return "All shortcuts are back to the CapCut keys."
    if tool == "press_editor_action":
        return "Done."
    if tool == "get_error_report":
        return "I copied the error report. Paste it to Claude. It is also on the Activity screen."
    if tool == "open_screen":
        return "Opened the Activity screen."
    if tool == "editor_state":
        t = data
        if not t["pieces"]:
            return "The timeline is empty."
        lines = [f"{p['piece']}. {p['file']} ({p['seconds']} s)" for p in t["pieces"]]
        return summary(data) + "\n" + "\n".join(lines)
    if data.get("started"):
        return {"editor_export": "Exporting the edit. It will appear in the project **Edits**.",
                "editor_captions": "Writing captions from the speech. They will appear on the timeline."}.get(tool, "Started.")
    if tool == "set_settings":
        return "Done. Changed: " + ", ".join(data.get("changed", [])) + "."
    return ("Done. " + summary(data)).strip()
