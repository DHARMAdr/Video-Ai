"""
fuzzy.py - understand messages with typos and everyday phrasing, and spell-check short texts.

WHY it exists:
    You wanted Ask AI to understand natural wording ("could you please trim the 2nd clip") and to
    forgive typos ("combinee all shotz"), and the Text tab to offer right-click spelling suggestions.

HOW it works:
    - `variants(text)` makes a few cleaned-up versions of what you typed: polite filler removed
      ("can you", "please", "i want to"), then misspelled command words fixed against Forge's own word
      list (VOCAB). The server tries the ORIGINAL first. Only when the original is not understood
      does it try these versions, so a message that already worked can never change meaning.
    - `check(text)` / `suggest(word)` use the `pyspellchecker` word list (English) for the Text tab.
      If that package is missing, spelling help is simply switched off (nothing crashes).

HOW TO IMPROVE:
    - Add other languages (SpellChecker(language="es")).
    - Learn the words in YOUR project names and titles so they are never flagged.
    - Use the AI to repair really unclear messages (only when an AI is connected).
"""

import difflib
import re

# Words Forge's commands use. A typo is only fixed when it is close to one of these.
VOCAB = """
make create cut trim split delete remove combine join merge export save download open show list
clip clips short shorts reel reels video videos project projects editor timeline timelines sequence sequences
title titles hashtag hashtags caption captions subtitle subtitles zoom speed slow fast mute unmute play pause
undo redo settings activity status help remember forget first second third fourth fifth last newest latest
vertical wide square portrait original resolution minutes minute seconds second second dark light mode theme
valorant gameplay talking podcast kills kill highlights highlight transition transitions filter filters effect effects
sticker stickers music audio sound volume text label crop frame freeze duplicate group compound snap
rename copy paste move replace regenerate learn teach find search scene where said mention about
""".split()
_VOCAB = sorted(set(VOCAB))
# Everyday words that must NEVER be "corrected" into a command word (forge -> forget would be wrong).
KNOWN = set("""forge the and for from with this that these those all one two any new you your please can could would will
 into onto over under then than them they what when where which while about after before again also each every just like
 make made more most much not now only other our out own same some such too very want need have has had are was were been
 been being does did done get got let may might must shall should its his her him she who whom whose why how yes""".split())

# Polite or chatty openings that carry no command ("could you please ...").
_FILLER = [
    r"^(?:hey|hi|hello|ok|okay|so|well|forge)[, ]+",
    r"^(?:please|pls|plz)[, ]+",
    r"^(?:can|could|would|will) you (?:please |pls )?(?:kindly )?(?:go ahead and )?",
    r"^(?:i(?: would|'d| want| need| wanna| would like|'d like)(?: you)? to |i want you to |i need you to |i wanna )",
    r"^(?:let's|lets|let us) ",
    r"^(?:try to|go ahead and|just) ",
    r"[, ]+(?:please|pls|plz|thanks|thank you|for me)$",
]


def strip_filler(text: str) -> str:
    """Remove polite filler at the start and end ("could you please ...", "... for me")."""
    out = " ".join(str(text or "").split())
    for _ in range(3):                                   # filler can be stacked: "hey, can you please ..."
        before = out
        for pattern in _FILLER:
            out = re.sub(pattern, "", out, flags=re.I).strip()
        if out == before:
            break
    return out


def fix_typos(text: str) -> str:
    """Replace words that are one or two letters away from a command word ("combinee" -> "combine").

    Words in quotes, numbers and short words (3 letters or fewer) are left alone."""
    parts = re.split(r'("[^"]*"|\'[^\']*\')', str(text or ""))   # keep anything in quotes exactly as typed
    for i, part in enumerate(parts):
        if i % 2:
            continue
        def word(match):
            w = match.group(0)
            low = w.lower()
            if len(low) < 3 or low in KNOWN or low in _VOCAB or any(ch.isdigit() for ch in low):
                return w
            near = difflib.get_close_matches(low, _VOCAB, n=1, cutoff=0.8 if len(low) > 3 else 0.84)
            return near[0] if near else w
        parts[i] = re.sub(r"[A-Za-z']+", word, part)
    return "".join(parts)


def variants(text: str) -> list:
    """Other ways to read a message the parser did not understand, best first, no duplicates."""
    base = " ".join(str(text or "").split())
    found = []
    for candidate in (strip_filler(base), fix_typos(base), fix_typos(strip_filler(base))):
        if candidate and candidate != base and candidate not in found:
            found.append(candidate)
    return found


# ---- spelling for the Text tab ---------------------------------------------------------------------------
_checker = None


def _spell():
    global _checker
    if _checker is None:
        try:
            from spellchecker import SpellChecker
            _checker = SpellChecker()
        except Exception:                                # noqa: BLE001  (package missing: no spell help)
            _checker = False
    return _checker or None


def available() -> bool:
    return _spell() is not None


def check(text: str) -> list:
    """Misspelled words in a text: [{word, start, end}] (positions are character offsets)."""
    spell = _spell()
    if not spell:
        return []
    found = []
    for match in re.finditer(r"[A-Za-z']{3,}", str(text or "")[:2000]):
        w = match.group(0).strip("'")
        if w and w.lower() not in spell and not w.isupper():     # ALL CAPS words are usually names / short forms
            found.append({"word": w, "start": match.start(), "end": match.end()})
    return found


def suggest(word: str, limit: int = 6) -> list:
    """Up to `limit` spellings for a word, most likely first, with the same capital letter as typed."""
    spell = _spell()
    w = str(word or "").strip()
    if not spell or not w:
        return []
    low = w.lower()
    best = spell.correction(low)
    options = [best] if best and best != low else []
    options += sorted((spell.candidates(low) or set()) - {low, best}, key=lambda c: -spell.word_usage_frequency(c) if hasattr(spell, "word_usage_frequency") else 0)
    out = []
    for o in options:
        if o and o not in out:
            out.append(o.capitalize() if w[:1].isupper() and not w.isupper() else o)
    return out[:limit]
