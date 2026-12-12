"""
titlegen.py - catchy, DIFFERENT titles + descriptions + hashtags for every short (works offline).

WHY it exists:
    All 10 shots of one video were named "kill, double kill". A title must be unique, numbered,
    catchy, and come with a description and tags that can be pasted into YouTube or Instagram.

HOW it works (no AI model needed):
    1. number: every shot gets a code "<project number>.<shot number>", for example 1.07, so shots of
       different projects never look alike (project 2, shot 7 = 2.07).
    2. the words: a small bank of openers, kill words and endings per game event (1 kill, double,
       triple, quad, ace, clutch ...). A fixed "seed" (project + shot + variant) picks from the bank,
       so the same shot always gets the same text until you press "Regenerate" (variant + 1).
    3. trending words: optional list of tags found on the internet (trends.py). If the list is
       empty (offline) the built-in tags are used. Nothing is ever invented about the video:
       only the kill count and label are used.
    4. result: {"code", "title", "description", "hashtags", "variant"} - the same shape the
       Clips screen already shows (post.title / post.description / hashtags).

HOW TO IMPROVE:
    - Add more word banks (other games, other languages); let the AI polish the title when it is on;
      learn which titles you keep (learned.jsonl) and prefer similar words.
"""

import hashlib
import re

OPENERS = ["Insane", "Unreal", "Clean", "Cracked", "Nasty", "Absolutely Cooked", "No Way", "Pure Aim",
           "Sweaty", "Crazy", "Disrespectful", "Wild", "Filthy", "Smooth", "Cold"]
BY_COUNT = {
    1: ["opening pick", "one-tap", "quick pick", "clean peek", "sharp shot"],
    2: ["double kill", "back-to-back kills", "2 in a flash", "double trouble"],
    3: ["triple kill", "3 down fast", "triple threat", "three in a row"],
    4: ["quad kill", "4 kills in one go", "almost an ace"],
    5: ["ACE", "full team wipe", "5K ace", "whole team deleted"],
}
ENDINGS = ["you have to see this", "watch till the end", "the team had no answer", "that was too clean",
           "how did that happen", "one more time", "chat, did you see that", "pure muscle memory", "ice cold"]
NEUTRAL = ["Moment", "Highlight", "Play", "Clip"]
BASE_TAGS = {"valorant": ["#valorant", "#valorantclips", "#valorantmoments", "#gaming", "#fps"],
             "": ["#gaming", "#gameplay", "#clips"]}
EXTRA = ["#shorts", "#reels", "#youtubeshorts", "#instagramreels", "#fyp", "#viral"]


def _pick(seed: str, items: list, salt: str = ""):
    """The same seed always gives the same item (so a shot keeps its title until you regenerate)."""
    digest = hashlib.sha256((seed + "|" + salt).encode("utf-8")).digest()
    return items[int.from_bytes(digest[:4], "big") % len(items)]


def shot_code(project_number: int, shot_number: int) -> str:
    """"1.07" = project 1, shot 7. Project 2 gives "2.07" so two projects never share a number."""
    return f"{int(project_number)}.{int(shot_number):02d}"


def kill_count(entry: dict) -> int:
    kills = entry.get("kills")
    if isinstance(kills, list):
        return len(kills)
    return int(kills) if isinstance(kills, int) else 0


def make_post(entry: dict, project_number: int, shot_number: int, project_name: str = "",
              game: str = "valorant", variant: int = 0, trend_words=None) -> dict:
    """One unique title + description + hashtags for one shot."""
    seed = f"{project_name}|{shot_number}|{variant}"
    count = min(5, kill_count(entry))
    label = str(entry.get("label") or "").lower()
    if "ace" in label:
        count = 5
    opener = _pick(seed, OPENERS, "open")
    if count:
        word = _pick(seed, BY_COUNT[count], "kill")
        ending = _pick(seed, ENDINGS, "end")
        core = f"{opener} {word}"
        title = f"{core} - {ending}"[:90]
        about = (f"{count} kill{'s' if count > 1 else ''} in one play" if count > 1 else "A clean kill")
        desc = f"{about}. {ending[:1].upper() + ending[1:]}. Like and follow for more {game or 'gaming'} clips."
    else:
        title = f"{opener} {_pick(seed, NEUTRAL, 'n')} - {_pick(seed, ENDINGS, 'end')}"[:90]
        desc = f"A {game or 'gaming'} moment worth a replay. Like and follow for more."
    code = shot_code(project_number, shot_number)
    tags = list(BASE_TAGS.get(game, BASE_TAGS[""]))
    if count >= 2:
        tags.insert(2, "#" + re.sub(r"[^a-z0-9]", "", BY_COUNT[count][0].lower()))
    for word in (trend_words or []):                         # words found on the internet come first
        tag = "#" + re.sub(r"[^\w]", "", str(word).lstrip("#"))
        if len(tag) > 2 and tag.lower() not in {t.lower() for t in tags}:
            tags.insert(0, tag)
    for tag in EXTRA:
        if tag not in tags:
            tags.append(tag)
    return {"code": code, "title": f"{code} {title}", "description": desc, "hashtags": tags[:12],
            "variant": int(variant)}


def export_title(seed: str = "", number: int = 1) -> str:
    """A random game-style title for an editor export (v0.24), for when you leave the title empty.

    WHY: the editor export used to be named "Edit 7". A catchy game title is more useful when you upload it.
    HOW: the same word banks as the clip titles (OPENERS + kill words + ENDINGS). With no seed the pick is random
    each time; with a seed (for tests) it is repeatable.
    HOW TO IMPROVE: pick words from the game found in the video's name, or let the AI polish it.
    """
    import random
    seed = str(seed or random.random())
    count = 1 + int.from_bytes(hashlib.sha256((seed + "|count").encode()).digest()[:2], "big") % 5
    return f"{_pick(seed, OPENERS, 'open')} {_pick(seed, BY_COUNT[count], 'kill')} - {_pick(seed, ENDINGS, 'end')}"[:90]


def project_number(out_dir, name: str) -> int:
    """The position of a project among the project folders (oldest = 1). Stable once made."""
    from pathlib import Path
    root = Path(out_dir)
    folders = sorted((p for p in root.iterdir() if p.is_dir() and (p / "shorts.json").exists()
                      and not p.name.startswith("_") and p.name != "Edits"),
                     key=lambda p: (p.stat().st_ctime, p.name)) if root.is_dir() else []
    names = [p.name for p in folders]
    return names.index(name) + 1 if name in names else len(names) + 1


def regenerate(project_dir, out_dir, number=None, trend_words=None, game: str = "valorant") -> int:
    """New titles for ONE shot (number from 1) or ALL (None). Returns how many were changed.

    The text burned into the video is not touched; only the upload text (post) changes.
    """
    import json
    from pathlib import Path
    project = Path(project_dir)
    file = project / "shorts.json"
    entries = json.loads(file.read_text(encoding="utf-8"))
    p_no = project_number(out_dir, project.name)
    changed = 0
    for n, entry in enumerate(entries, start=1):
        if number is not None and n != int(number):
            continue
        variant = int((entry.get("post") or {}).get("variant", 0)) + 1
        post = make_post(entry, p_no, n, project.name, game, variant, trend_words)
        entry["post"] = post
        entry["hashtags"] = post["hashtags"]
        if is_generic(entry.get("title", "")):               # plain "Kill 1" names get a real headline
            entry["title"] = headline(entry, p_no, n)        # (burned into the video at the next Export)
            entry["title_stale"] = True
        changed += 1
    if number is not None and not changed:
        raise ValueError(f"There is no shot {number}. This project has {len(entries)}.")
    file.write_text(json.dumps(entries, indent=1), encoding="utf-8")
    return changed


# ---------------------------------------------------------------------------------------------------
# The short HEADLINE (the title shown on top of the video and on the clip card in the Clips tab)
# WHY: old shots were called "Kill 1", "Double Kill" ... so ten shots looked the same in the list.
# HOW: headline() = gaming word for the kill count + the shot code (project.shot, e.g. 1.07) + today's date.
#      is_generic() recognises the old plain names so "Regenerate" can replace them (and never overwrites
#      a title you typed yourself).
# HOW TO IMPROVE: let the user choose the headline pattern in Settings (for example without the date).
# ---------------------------------------------------------------------------------------------------
HEAD_WORD = {0: "Moment", 1: "Opening Pick", 2: "Double Kill", 3: "Triple Kill", 4: "Quad Kill", 5: "ACE"}
_GENERIC = re.compile(r"^\s*((kill|clip|shot|moment|highlight)\s*\d*|(single|double|triple|quad|penta)\s*kill|ace|"
                      r"opening\s*pick|one[- ]tap)\s*!?\s*$", re.I)


def is_generic(title: str) -> bool:
    """True for the plain old names ("Kill 1", "Double Kill!", "Clip 3") that make shots look the same."""
    return not str(title or "").strip() or bool(_GENERIC.match(str(title)))


def headline(entry: dict, project_number: int, shot_number: int, today=None) -> str:
    """"Triple Kill 1.07 - 3 Dec" : easy to tell apart, short enough to read on the video."""
    import datetime
    day = today or datetime.date.today()
    count = min(5, kill_count(entry))
    if "ace" in str(entry.get("label") or "").lower():
        count = 5
    return f"{HEAD_WORD[count]} {shot_code(project_number, shot_number)} - {day.day} {day.strftime('%b')}"[:48]


def set_title(project_dir, number: int, title: str) -> str:
    """Save a headline typed by the user (shot number from 1). The upload title keeps its code but follows it.

    WHY: the pop-up title saved but the card in the Clips tab kept the old text. Now ONE place
    (shorts.json) changes, and every screen reads it from there.
    """
    import json
    from pathlib import Path
    file = Path(project_dir) / "shorts.json"
    entries = json.loads(file.read_text(encoding="utf-8"))
    if not 1 <= int(number) <= len(entries):
        raise ValueError(f"There is no shot {number}. This project has {len(entries)}.")
    clean = " ".join(str(title).split())[:80] or entries[int(number) - 1].get("title", "")
    entry = entries[int(number) - 1]
    entry["title"] = clean
    entry["title_stale"] = True                       # the video still shows the old text until Export again
    post = entry.get("post")
    if isinstance(post, dict) and post.get("code"):
        post["title"] = f"{post['code']} {clean}"[:96]
    file.write_text(json.dumps(entries, indent=1), encoding="utf-8")
    return clean
