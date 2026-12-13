# ShortsForge - Complete Project File

> One file with everything: plan, guide, how it works, tests and history.
> To continue later, give this file and the repo https://github.com/DHARMAdr/Video-Ai to Claude (see Part 7).

Current version: **0.19.0** (many tracks in one timeline, frame by frame, YouTube / VLC-style player, one shared Forge chat) | Last updated: **2026-12-07**

**Contents:** 1 Overview - 2 Project plan - 3 User guide - 4 How it is built - 5 Test status - 6 History - 7 Resume prompt

---

## Part 1. Overview

ShortsForge is an **independent, offline tool that runs on your own PC**. You give it a long video
(a file, or a link to a video you have rights to). It:

1. listens to the video (speech -> text with word timing),
2. measures loudness and scene cuts,
3. finds every sentence-aligned clip between 20 and 59 seconds,
4. scores each clip 0-100 with a "viral profile" (hook, energy, pace, emotion, completeness, visuals),
5. picks the best non-overlapping clips,
6. renders vertical 1080x1920 MP4 shorts with bold word-by-word captions and a hook title,
7. writes a report explaining WHY each clip was chosen, plus title and hashtag ideas.

No paid API, no cloud, no subscription needed. The assistant has a built-in offline AI (v0.6.0); an optional
local LLM (Ollama) can give a second opinion on clips.

### Honest limits (read this once)
- **It cannot scrape Instagram/YouTube to see "what is viral right now".** Their rules forbid it and the
  data is not public. Instead we encode known viral patterns (strong hook in 3 seconds, fast pace,
  captions, 20-45 s length) in `viral_profile.json`, and the `learn` command measures reference shorts
  that **you** collect and tunes the numbers.
- **No tool can guarantee virality.** The score is a smart heuristic. Real results depend on topic,
  audience, thumbnail/title and luck. Improve it over time with your own analytics.
- **Copyright:** only use videos you own or have permission to reuse. Re-uploading other people's
  videos can get your channel struck.
- It works best on **speech-driven videos** (podcasts, interviews, tutorials, vlogs, talks).
  For games use Valorant mode or Find.

---

## Part 2. Project plan (beginning to end)

### Goal
A free, private Windows app that turns your long videos into good vertical shorts, finds the moment you ask for,
lets you finish the edit by hand, and has an assistant that can do the same by chat or voice.

### How we know it works (targets; first real Valorant measurements are in Part 5)
| Area | Target |
|---|---|
| Kill finding | at least 9 of 10 of your kills found, at most 1 wrong in 10 |
| "Find a kill of agent X" | the right clip is among the first 3 results |
| Talking videos | the speaker stays in frame; clips start and end on one topic |
| Editor | a 60-second short can be finished without opening another program |
| Stability | no crash or silent failure in a week of use |

### Phases
| Phase | What | State |
|---|---|---|
| 0 | Plan and design | Done |
| 1 | Core: speech to text, scoring, cut, 9:16, captions, report | Done (v0.1.0) |
| 2 | Valorant kill highlights; teach your name and kills | Done (v0.2.0, v0.8.0) |
| 3 | Standalone Windows app built by GitHub; window; phone access | Done (v0.3.0, v0.4.0) |
| 4 | Assistant: commands, memory, offline AI, post texts, web search, voice | Done (v0.4.0 - v0.8.0) |
| 5 | Manual editor, then timeline with layers, keyframes, shortcuts | Done (v0.8.0, v0.9.0) |
| 6 | Find a described moment | Done (v0.9.0) |
| 7 | Topic-aware clips, speaker-following crop, film strips, waveforms, multi-select | Done (v0.10.0) |
| **8** | **Try on your real videos and tune** (started: one PUBG feed, two Valorant videos) | **Next, most important** |
| 9 | Speed: graphics card for speech and video export; progress bar; cancel button | Planned |
| 10 | Editor depth: groups, compound clips, curve speed, match cut, masks, blend modes, ready-made looks | Done (v0.11.0); music ducking still planned |
| 11 | Smarter vision: better face detector, two-person split screen, headshot/clutch/ace detection, more games | Planned |
| 12 | Background removal, motion tracking, text to speech, search without a key | Done (v0.11.0), basic quality |
| 13 | Release: icon, code signing, auto-update, upload through official YouTube/Instagram APIs, learning from your analytics | Planned |

**Done when:** phase 8: the targets above are measured on your videos and the misses fixed. Phase 9: a 1-hour match
is processed measurably faster on your RTX 5060 Ti. Phase 10: no editing step forces you into another editor.
Phases 11-13: chosen by what you miss most after using phases 8-10.

### Still not like CapCut, and what each needs
| Missing or weaker than CapCut | What it needs |
|---|---|
| The live preview does not show masks, removed backgrounds, curve ramps or exact blends (Quick preview does) | A new preview engine: large rewrite |
| Background removal knows only people near the camera; hair edges are rough | A larger matting model, graphics card support |
| Tracking can lose a target that turns, hides or leaves | A learned tracker |
| Text to speech sounds like a computer (Windows' own voices) | A neural voice whose licence allows your use |
| Masks cannot move; speed curves are chosen from a list | Only more programming |
| Music ducking, noise removal, auto beat marks | Only more programming |
| CapCut's templates, effects, stickers and music | Content you have the rights to. Theirs cannot be copied |
| No Windows warning on install | A paid code-signing certificate |

### What is needed from you (no extra access to your accounts or PC is needed)
1. **A recording of YOUR OWN game at full quality (1080p)**, a few minutes with some kills, shared through a GitHub
   release as before. Say your in-game name. This limits accuracy the most.
2. **A short talking video with two people**, to check the speaker-following crop.
3. **Run the app and report:** Settings > Troubleshoot > Make a report, plus screenshots of anything wrong.
4. Optional: a free Tavily key (below). Type it only into the app, never into a chat.
5. Optional: your own fonts, music, stickers; later a signing certificate.

### Web search: built in, and Tavily (optional)
**Built in (v0.11.0, no key):** asks Bing and Wikipedia (also DuckDuckGo, Yahoo, Mojeek, news, Stack Overflow, GitHub
and game wikis when they suit and answer), mixes the lists, opens the best pages and keeps the paragraphs that
answer. Code: `shortsforge/app/localsearch/`.
**Measured** with `packaging/test_search.py` on GitHub's computers: the answer was in the results for **18 of 20**
easy fixed questions in the latest run (earlier runs while it was being fixed: 15 and 12). DuckDuckGo, Yahoo and
Mojeek refused those computers, so it mostly relied on Bing and Wikipedia. This is **not** a comparison with Tavily,
and it has not been run from your home connection. These services can change their pages or refuse programs at any
time (their terms may also limit automated use), so keep it to normal personal use.
**Tavily (optional, free plan):** usually steadier. If it fails, the built-in search takes over.
1. Open https://app.tavily.com and sign up: 1,000 credits a month, no card, a basic search costs 1 credit
   (Tavily's docs, checked 2026-11-27). Nothing needs to be bought.
2. Copy your API key.
3. ShortsForge > **Settings** > tick **Let the assistant search the internet** > paste into **Tavily key** > **Save**.

Search does not make the AI think better; for that choose a stronger model (Settings > Claude, paid by use).

### What came from ClipsAI
From https://github.com/DHARMAdr/clipsai (MIT licence): finding topic changes, and cropping by camera cuts, faces
and mouth movement. ShortsForge uses **its own lighter code** for both: ClipsAI's PyTorch models would add
gigabytes, and its speaker separation needs a Hugging Face token. See `THIRD_PARTY_NOTICES.md`.

### Risks
| Risk | What we do |
|---|---|
| Detection tuned on drawn test videos fails on real footage | Phase 8 before adding more features |
| A downloaded tool changes and breaks the app (happened with FFmpeg and OpenCV) | Versions held (FFmpeg 8.1, OpenCV 4); real face-detector test added |
| Small offline AI states wrong things | Actions are listed under answers; invented links are removed |
| Copyright | Only use videos and music you have the rights to |

### Working rules
Simple-English WHY / HOW / HOW TO IMPROVE comments in every code file; test before pushing; tests for new things;
keep this file current; push to main, build the Windows app, report honestly what was not tested.

---

## Part 2b. Plan v0.13 to v0.16 (from the user's note of 2026-11-29)

Facts found in the code at v0.12.0 (checked before planning, so nothing is rebuilt that already exists):
the editor already has multi-track timeline, "Add video on top" overlay, text, captions, sound, text to speech,
keyframes, masks, blend modes, speed curves, tracking, aspect / fit / resolution / fps boxes, ~60 shortcuts;
the assistant has 25+ tools (clips, find scene, web search, read page, options, teach kills). The built-in
model in the app is **Qwen3.5 (9B / 4B)**, not Gemma. So the real gaps are below.

### A. What was asked, what is wrong, how it is fixed

| # | Your request | Cause / current state | Fix (release) | If it cannot be done fully |
|---|---|---|---|---|
| 1 | Download button does nothing | The button is a plain web link (`<a download>`). The Windows window (WebView2) ignores it for local files | **Save to your PC**: server copies the clip(s) to `Videos\ShortsForge\` (unique names), shows "Saved to ..." and opens Explorer on it. "Save all" button. "Save as..." uses a real Windows save dialog. Phone/browser keeps normal download (v0.13) | none |
| 2 | Combine all shorts into one, editable | Only the editor can join pieces; no one-click compilation | **Combine all** button in Clips + chat command "combine all my shorts". Options: order (made / best first), transition (none, fade, crossfade), gap. Result is an **editable editor project** (each short is a piece; split, trim, add overlays, export) and can be exported at once (v0.13) | Very long compilations (>10 min) render slowly on CPU; progress shown |
| 3 | Shorts quality too low, zoomed-in, cannot change resolution | A 16:9 picture cropped to 9:16 keeps only 32% of the pixels (1080p source gives 608x1080), then is enlarged to 1080x1920 = soft. Size is fixed at 1080x1920, no manual zoom | See section B (v0.13) | AI upscaling is optional and slower; a low-quality source cannot be made truly sharp |
| 4 | Assistant must control everything, also by voice | Assistant edits clips/options but cannot drive the editor timeline | **Editor control tools** + shared timeline operations (v0.14). Voice: existing local Whisper mic becomes push-to-talk with a "hands-free" toggle | Browser speech recognition may not exist in the Windows window, so Whisper (on this PC) is used. It needs ~2 s per phrase |
| 5 | Studio like CapCut: icons, tooltips, shortcuts, overlay video | Text buttons instead of icons, 1 tooltip, shortcut keys differ from CapCut. Overlay exists but is hard to find / not obvious | **CapCut-style studio** (v0.15), see section D | 100% identical is not possible: CapCut's effects, templates, music, stickers and cloud AI are theirs. We match layout, workflow, icons style and shortcuts, and supply our own effects |
| 6 | Self-improving algorithm | Nothing like it exists yet | **Forge Skills + gap loop** (v0.16), see section E | A compiled app cannot safely rewrite its own code. Alternatives in E |
| 7 | Use the internet when it cannot do something | web_search / read_page exist | Add a "how-to research" step that reads docs (for example ffmpeg filters), proposes a recipe, tests it on a copy (v0.16) | Needs internet and a search key (you handle Tavily); local search is the fallback |

### B. Quality and resolution (v0.13)

1. **Output shape** per project and per clip: 9:16, 1:1, 4:5, 16:9, or Original.
2. **Resolution** (long side): 720, 1080, 1440, 2160 (4K), or **Native** (never enlarge). Frame rate 24/30/60.
3. **Fit modes**: *Fill* (crop, current), *Fit* (whole picture, blurred background), *Fit, black bars*, *Fit, own colour*.
   Default: Fit for gameplay and wide scenes, Fill + face follow for one speaker, with a warning
   "this enlarges the picture 1.8x, choose Fit for a sharper result" when the enlargement is above 1.3x.
4. **Manual zoom and position** per clip (sliders in Clips and in the editor): zoom 100-300%, move left/right/up/down,
   live preview, then Export again.
5. **Encoding**: CRF 16, preset slow, Lanczos scaling, high bitrate floor, original frame rate kept, no double
   re-encode when only cutting.
6. **Optional AI upscale** (Real-ESRGAN, runs on your RTX 5060 Ti via Vulkan): later alternative (v0.13b). Needs a
   ~100 MB model downloaded by the build.

### C. Assistant editor control (v0.14): one tool set, same data the screen uses

New Python module `timeline_ops.py` (the same timeline data as `editor.js`) so the assistant, the chat rules and
the screen all edit one thing. Tools: `editor_new(from_clips | video)`, `editor_cut_range(start,end)` (for example
"crop from 2:00 to 6:00"), `editor_split(at)`, `editor_delete(piece | range)`, `editor_move`, `editor_speed`,
`editor_add_text(text,start,end,style,position)`, `editor_add_captions`, `editor_add_effect(name,amount)`,
`editor_add_overlay(video|picture,start,end,position,size)`, `editor_add_music`, `editor_transition`,
`editor_set_format(shape,resolution,fit,fps)`, `editor_zoom(clip,zoom,x,y)`, `editor_undo/redo`, `editor_state`
(reads the project back so the AI never guesses), `editor_export`, `save_clip_to_pc`, `combine_all`.
Rules in `router.py` for the common spoken phrases (works offline, no AI): "cut from 2 minutes to 6 minutes",
"add the title X at the top", "put captions on", "zoom clip 3 to 150%", "make it 1080p", "combine all shorts",
"save all to my PC". The AI model handles unusual phrasing through the same tools. Every command is shown as a
chip, can be undone with Ctrl+Z, and destructive ones (delete, overwrite) ask first.

### D. CapCut-style studio (v0.15)

Research (CapCut's own pages and third-party shortcut lists, 2026-11-29): panels Media, Audio, Text, Stickers,
Effects, Transitions, Captions, Filters, Adjustment; player; right-hand Video / Audio / Speed / Animation /
Adjust tabs; multi-track timeline with lock / hide / mute per track; keyframes; masks; chroma key; auto reframe;
background removal; speed curves; voice changer; text to speech; export with resolution, frame rate, codec, bitrate.
What we build: left tabbed media / effects panels with previews, centre player, right inspector tabs, track headers
with icons, timeline zoom slider, many overlay tracks, drag a file onto the timeline to add it.
**Icons**: one inline icon set (Lucide, ISC licence, free to bundle), 16-18 px, no word-only buttons.
**Tooltips**: every button shows name + shortcut after 0.4 s (and works on keyboard focus).
**Shortcuts**: a "CapCut" preset and our current preset, switchable in Settings. Third-party lists disagree on some
keys, so the preset follows the ones that agree: Space, J/K/L, Ctrl+B split, Ctrl+D duplicate, Ctrl+T text,
Ctrl+Shift+E export, Ctrl+S save, Ctrl+0 fit, Alt+Left/Right nudge, Ctrl+Up/Down move track, Alt+K/J/L keyframes,
M mute. Do not copy CapCut's logo, name, stock effects or music.

### E. Self-improving assistant (v0.16): what is real and safe

Request: "when it cannot do something, it should understand the intent and improve itself".
A compiled Windows app cannot rewrite its own program, and running code that a model wrote on the fly is a
security risk. So the loop works at three safe levels:
1. **Plan, try, check.** The AI plans steps with the tools it has, runs them, then checks the result with
   `editor_state` (did the cut really happen?). If a step fails it retries with different tools or settings.
2. **Skills (recipes).** If no tool does the job, the AI composes a *recipe* from existing safe operations
   (cut, overlay, effect, speed, text, ffmpeg filters from an allow-list), runs it on a **copy**, shows a preview
   and, when you approve, saves it as `Documents\ShortsForge\skills\<name>.json`. Next time the rule router can
   use it instantly. Also stores new phrasings you confirm ("learned phrases").
3. **Gap report.** If even a recipe is impossible, it writes `_gaps.jsonl` and a ready-to-paste improvement request
   (what you asked, what failed, the log). You paste it to Claude, who adds the real code in the next version.
Alternatives if you want more: (B) sandboxed Python plugins in a `plugins` folder that you approve one by one;
(C) automatic GitHub issue with your token. Not planned: letting the app rewrite itself.

### F. Order of work and how tokens are saved

v0.13 (download, combine, quality) then v0.14 (assistant editor control + voice) then v0.15 (studio look)
then v0.16 (skills + gap loop + how-to research). One Windows build per version (about 17 minutes).
Saving effort: read code with grep and small ranges (not whole files), one shared operations module, tests added
with each feature, screenshots only for screens that changed, one PROJECT.md update per version.

### G. What is needed from you (decide once, so there is no waiting)

1. Approve the order, or move an item first.
2. Upload one **sample** to a GitHub release (tag `Sample2`): the original long video, the low-quality short made
   from it, and one or two screenshots of the CapCut layout you like (your own screen).
3. OK to bundle the Lucide icons and (later) the Real-ESRGAN model (about 100 MB, downloaded by the build).
4. Self-improvement level: A (recipes + gap report, recommended), plus B (approved plugins) if you want it.
5. Default for gameplay: Fit with blurred background (recommended) or Fill.
6. Shortcut preset default: CapCut (recommended) or current.
7. Tavily: you handle it (noted). Without a key the built-in search still runs.

## Part 2c. Plan v0.17 (from the user's long note of 2026-12-02)

### A. Root causes found (reproduced on a fake project, not guessed)
1. **Different save folders.** Clips "Save to PC" copies into `Videos/ShortsForge/<project>`; the editor exports into `<output folder>/Edits/clips` only. Fix: ONE function `savepc.save_export()` that every export uses, and the finished message always shows the path + an "Open folder" button.
2. **"Edit in editor" on a shot opened the wrong file.** It added the FINISHED 9:16 clip to the current sequence. A finished short is already cropped, so "original / 16:9" could only add blurry bars (this is also the cause of the "original export is just blurry bars" report). Fix: build the timeline from the ORIGINAL video using the shot's start/end and put it in a NEW sequence (sequence 1 is never touched). Fall back to the finished file only when the original is gone, and say so.
3. **Combined video "does not export" and the shots "disappear".** The old `combine()` joins the finished 9:16 clips and writes the result into the separate project "Edits"; the Clips screen then shows that project, so the 10 shots look gone. The export itself works (reproduced), but opened as "original" it is 9:16 again. Fix: "Combine" always uses the strip inside the same project (cut from the original, shown as its own player under the shots), the shots stay in place, and "Edit in editor" for the strip opens it in a new sequence.
4. **Preview always 9:16.** The editor stage was sized from the first segment's finished clip. Fix: the stage shape follows the chosen output (original = shape of the source in the timeline).
5. **Progress hits 100% while rendering goes on.** Progress was counted per step, not per rendered second. Fix: progress = rendered seconds / total seconds from ffmpeg `-progress`, never above 99% until the file is checked.

### B. Items and algorithms (all 23 points of the note)
| # | Item | How |
|---|------|-----|
| 1 | Same save folder | `save_export()`; editor export auto-copies; message shows path |
| 2 | Edit shot in new sequence | `combine.shot_to_sequence()` + `/api/clip_editor`; sequences keep names "Shot 3 - title" |
| 3 | Removable kill pop-ups | Kill text is already a separate layer in `shorts.json` (`layers`); Clips shows a checkbox per pop-up; "Apply" re-renders that shot from the original without those texts |
| 4 | Original resolution in Create | new Picture option "Original (no crop)"; later any shape from the same original |
| 5 | Titles | `titlegen.py`: number + catchy title + description + tags per shot (offline templates by game/kill type; optional web trend words); regenerate one / all |
| 6 | Combined video | own player card under the shots, export / editor buttons, never hides shots |
| 7 | Full frame | fit `full` = whole 16:9 in the middle of 9:16, top/bottom: black / gray / blur / colour; in Create and Clips |
| 8,12 | Progress UI | header chip with % and time left; click opens details; finished state shows saved path + Open folder; mirrored in Activity |
| 9 | Original shape really renders from source | follows from 2 and 4 |
| 10 | Player controls | custom bar: play, seek, time, speed, mute, volume, fullscreen; "sync both previews" box |
| 11 | Look | BUILT: new looks Midnight, Graphite, OLED, High Contrast; Settings: accent colour, spacing, interface size, big scroll bars; Lucide icons; blueprint shortcuts added where free (Ctrl+D, F, Ctrl+0, Ctrl+Shift+A, F1, Ctrl+Shift+N) |
| 13 | Outside click closes pop-ups | one document handler for all floating panels |
| 14 | Export safety | one render at a time per target; button shows "Rendering..."; Cancel and Pause; job state saved in `_jobs/state.json`; on restart an unfinished job is offered "Resume" (re-render from the start of the unfinished file; finished files are kept) |
| 15 | Panels | editor panels (Preview, Settings, Library, Edit tools, Timelines, Sequences) get a grip: drag, resize, close; "Lock panels" checkbox; "Closed panels..." list brings one back; Reset layout; layout saved in the browser |
| 16 | Extra timelines | BUILT AS tabs: a sequence keeps a `tabs` list (Timeline 1..20), the editor draft is always the active tab (`sequences.timeline_new/switch/rename/delete`); copy = deep copy of the pieces, so deleting one never touches the other; Forge commands |
| 17 | Forge safety | destructive commands (delete shots) need a yes unless "undo" is possible; crop-by-voice never calls delete; works offline for plain commands |
| 18 | Dock collapse | arrow collapses to a mic-only button, mic keeps working |
| 19 | Learning + report | BUILT: saved shots are recorded in `_approved.jsonl` (`approved.py`: length, score, kills, title) and summarised (usual length); it does NOT yet change the scoring automatically; report download as .txt/.json with the context an AI needs |
| 20 | Clear cache | removes `_work`, proxies, previews; never `clips`, `Edits`, saved exports |
| 21 | Concurrency | job queue with 2 workers (render + analysis); second upload = new project and new sequence; unique names from the title generator |
| 22 | Icon | drawn by code (SVG to PNG/ICO), no Gemini mark; Settings can replace it with your own image |

### C. Order of work
A bugs (1,2,6,9) -> B shots (3,4,5,7) -> C jobs (8,12,14,20,21) -> D editor (10,13,15,16,18) -> E look, icon, learning, report (11,19,22) -> tests, mock browser run, build.

### D. Honest limits for this version
Real multi-row drag between tracks is built as numbered timelines with copy/move buttons (drag is a later step); Real-ESRGAN and plugins stay pending; resume after power-off restarts the unfinished file, it cannot continue in the middle of one ffmpeg run.

## Part 2d. Plan v0.18 (from the user's note of 2026-12-04, with the NovaCut mockup and icon atlas)

### A. Items, how each was done
1. **Clip titles**: `titlegen.headline()` makes "Triple Kill 1.07 - 3 Dec" (kill words + project number.shot number + date, max 48 chars) for new shots and for old generic ones ("Kill 1", "Double Kill") on "Regenerate". ONE save path: `/api/clip_title` -> `titlegen.set_title()` (cleans spaces, max 80, updates `post.title`, marks `title_stale`) and the page shows the server's answer in the card heading, the clip bar tooltip and the post box. "Export again" burns the new title into the video.
2. **Tick shots**: each card has a checkbox (and a number badge); the bar offers "1-5, 8" range ticking, Tick all/Clear, shape, **Combine ticked** (`/api/strip_build` with `numbers`, stored in `_combined/<id>/` so the "All shots" video is untouched), **Send ticked to editor** (`/api/shots_editor`, new sequence), **Save ticked to PC** (`/api/save` with `numbers`). Page has two sections: *Created shots* (collapsible with a fold button) and *Combined shots* (each combined video: Send to editor, Save/Download, Delete).
3. **Previews side by side**: `.stages` flex row (scrolls sideways when narrow); the second preview is as tall as the main one; checkbox "Show only one preview" hides the second picture only (export still makes both), remembered.
4. **Panels**: a vertical/horizontal button on every panel grip (saved with the layout); "Soft / Normal / No borders" selector (soft is default).
5. **Icons/alignment**: root causes found by measuring in a real browser: voice.js drew a mic AND icons.js added a second one; icon buttons were not flex-centred; the accent token used by the tabs did not exist. Sidebar icons now all come from the one Lucide set.
6. **Timelines in a sequence**: all timelines are shown as stacked rows (click a row to edit it) under the tab row; "Take a part ... put it in [timeline]" copies or moves a from-to range (`sequences.move_to_timeline`, splits pieces at the edges). Since v0.18.1 you can also drag a piece with the mouse onto another row (`tl_move`; hold Ctrl/Cmd to copy instead of move); the range boxes and "Use selected piece" still work. If you drag the only piece out, the source timeline is left empty.
7. **Whole-app look**: new default look **Nova** (tokens from the NovaCut mockup) and a shared flat frame for every look except the old Studio: app bar (name, screen, project, status, Export in the editor, Settings, dark/light), sidebar with icons, Settings -> Look gets Sidebar (icons and names / icons only) and Top bar (show / hide). Since v0.18.1: a NovaCut-style menu bar (File/Edit/View/... in the app bar, each item is a shortcut to an existing button) and an inspector whose controls are grouped into collapsible sections (`groupInspector` in editor.js). Not copied: the 60-icon atlas shortcuts (we kept our own shortcut list).
8. **Media tab**: after Transitions; Looks opens first; lists only videos used in your sequences that still exist (`sequences.used_media`), with a thumbnail (`/api/thumb`, cached in `_thumbs`) and a name of at most 15 characters, full name on hover.
9. **Ask AI / spelling**: `app/fuzzy.py` - only when the original message is not understood, polite words are stripped and misspelled command words fixed ("opn the editr" -> "open the editor"); the reply says how it was read. Right-click in any text box gives spelling suggestions (`/api/spell`, `pyspellchecker`), plus cut/copy/paste/select all.
10. **Portable zip error** (`Failed to resolve Python.Runtime.Loader.Initialize`): files of an unzipped download carry Windows' "from the internet" tag. Fixes: the app removes the tag from its own DLLs at start (`app/winfix.py`), `Start-ShortsForge.bat` unblocks everything first, the window failing falls back to the browser, and the build now tags a copy of the portable folder and checks both ways. **Unconfirmed on a real PC until you try it.**

### B. Honest limits for this version
Windows window, microphone and real portable run are untested by me; the NovaCut inspector is a grouped restyle of our existing inspector (not a copy), and menu items are shortcuts to existing buttons. Red wavy underlines (v0.18.1) are drawn by a transparent copy of the text behind each box (`wavy()` in index.html); checked in a browser mock only.

## Part 3. User guide

### Install or update
1. Close ShortsForge. Open https://github.com/DHARMAdr/Video-Ai/actions and click the newest green **Build Windows app**.
2. Under **Artifacts** download **ShortsForge-Setup**, unzip, run it. It installs over the old version; videos,
   settings and the downloaded AI model stay. The top left shows the version number.
3. If Windows says "Windows protected your PC": **More info** > **Run anyway** (the app is not signed).

### First 5 minutes
- Create tab: Browse (choose a video) or paste a link > pick "Someone talking" or "Valorant gameplay" > **Make shorts**.
  A yellow progress strip shows the work. Long videos take minutes (it is all done on your PC).
- Clips tab: watch each short, change Start/End and press **Export again**, **Download**, or **Add clip** for a new
  time range. **Show in folder** opens `Documents\ShortsForge\<project>\clips\`.
- Ask Forge tab: the AI assistant (see below). It needs one setup step first.
- Errors are written to `Documents\ShortsForge\app.log`.
- Talking videos with **auto** or **face** framing move the crop to the person whose mouth is moving.

### Make Valorant kills work
**Normally nothing to set up (v0.12.0):** the app looks for the thin pale frame with a yellow start that Valorant
puts around YOUR kill line. This needs a reasonably sharp video. Low-quality streams (about 480p) are too faint for
it: teach your name instead (below). While you watch a teammate after dying, their kills can be framed the same way
and counted.

**If it says no kills, or the video is low quality (do this once)**
1. **Teach** tab > Browse your gameplay video > Load.
2. Pause where YOUR kill is in the kill feed > **Draw my name box** around your name only.
3. Go to 4 or more of your kills and press **Mark a kill here** each time.
4. **Learn from my kills**. Read the answer: it says how many of your marks it found.
5. Create tab > Valorant gameplay > Make shorts.
Without teaching, you still get "ACTION MOMENT" clips (picked by sound and movement, not confirmed kills).

**Forge cannot find a video?** It searches Videos, Desktop, Downloads, Documents and Pictures (also OneDrive).
Add other drives or folders in Settings > Video folders. Try: "find my valorant video".

**Voice:** Ask Forge tab > 🎤 > press Allow the first time > speak. It stops after a short silence.
**Commands:** "open the editor", "dark mode", "make clip 2 black and white", "join clips 1 and 3",
"add text \"WOW\" to clip 1", "delete clip 2", "restore the clip". With the AI connected you can say it in your own words.

### Find a moment, and the Editor
**Find a moment (Find tab)**
1. Choose the video.
2. Do this once per character: **Load the video above**, pause where that character's icon shows in the kill feed,
   type the name (for example Jett), pick **kill-feed icon**, press **Draw box** and box the icon tightly.
   Also teach your own name on the **Teach** tab if you have not.
3. Type what you want and press **Search**. Examples: `find where I kill Jett`, `when Raze kills me`,
   `top 3 triple kills in the last 10 minutes`, `where I say "nice shot"`, `my first kill, 20 second clip`.
4. Check each picture (Play), untick wrong ones, press the button to make clips.
- Other things on screen ("victory"): teach a picture of kind **on screen**, then search its name.
- Describe in your own words ("the spike being planted"): Settings > Built-in AI > download a model, then
  **Download picture reader**. Frames never leave your PC. This is slow and can be wrong.
- You can also ask Forge: "find when Raze kills me".

**Editor (Editor tab)**
Add video, then work on the timeline: drag a piece to move it, drag its ends to trim. Add pictures, videos on top,
stickers, text, sounds and **Auto captions**. Click an item to change it (filters, speed, green screen, fades,
animation). **Add keyframe**: save zoom/position at one time, move, change, save again. Quick preview shows the
real result; the small window above the timeline is only a close guess. Export > Clips > **Edits**.

| Keys | Does |
|---|---|
| Space; Left/Right; Shift+Left/Right | play; one frame; ten frames |
| Up/Down; Home/End | previous/next cut; start/end |
| Ctrl+B; Ctrl+Shift+B | split; split every track |
| Q; W; Delete | cut left of the red line; cut right; delete |
| V; A; B | switch a piece off/on; select mode; split mode |
| Ctrl+click; Ctrl+A; [ / ]; Esc | select several; all; left/right of the red line; none |
| I; O; Alt+X | mark in; mark out (only that part is exported); clear |
| Ctrl+C/X/V; Ctrl+Z; Ctrl+Shift+Z | copy/cut/paste; undo; redo |
| Ctrl+Shift+S; Ctrl+R; Ctrl+. / Ctrl+, | extract/restore sound; speed box; volume up/down |
| Alt+K; N | add keyframe; snapping |
| Ctrl+= / Ctrl+-; Shift+Z; Ctrl+scroll | zoom timeline; fit; zoom |
| Ctrl+Shift+F; Ctrl+I; Ctrl+N; Ctrl+E | full screen; add video; clear; export |
| Ctrl+G; Ctrl+Shift+G; Alt+G; Alt+Shift+G | group; ungroup; compound clip; break it apart |

The keys follow CapCut's usual Windows keys, from a public list (CapCut's can differ per install).
Ctrl+E for export is this app's own.

The editor timeline shows film strips and sound waves.

**Newer tools (v0.11.0).** Click an item to find them. Use **Quick preview** to see the real result.
- **Background behind people** (video piece): blur, black, white or green. **Remove the background** (picture or video
  on top) keeps only the people. Best with one person close to the camera. Pieces up to 3 minutes.
- **Motion tracking:** add a sticker or picture, drag it over the thing to follow, press **Follow what is under it**.
  Put the box on a detailed spot. The piece under it must be plain (no reverse, curve, rotate, mirror or keyframes).
- **Text to speech:** button at the top. Uses Windows' voices; for more, Windows Settings > Time & language >
  Speech > Add voices.
- **Curve speed, masks, blend modes, ready-made looks and text styles:** in the settings of the selected item.
- **Match cut:** moves the cut between this piece and the next to the two most alike moments.
- **Group / Compound clip:** select several with Ctrl+click first.

### What is new in v0.17 (how to use it)
- **Header chip** shows the running task, percent and time left. Click it for details, Cancel or Pause. After a restart an unfinished task offers **Resume** (also in Activity).
- **Clips -> Picture shape of all shots**: crop, original shape or full frame (black / gray / blurred / colour bars) for every shot, from the original video.
- **Each shot**: Edit in editor opens a NEW sequence; "Text on the video" lets you hide kill pop-ups, kill text or the headline and re-render only that shot; Regenerate titles writes new numbered title, description and hashtags.
- **Editor**: Timelines row (New timeline, Copy timeline, Rename, Delete); panels have a small grip when you hover (drag, resize, close); **Lock panels** freezes them; F1 shows shortcuts; click outside any pop-up to close it.
- **Command bar / Ask box**: the arrow at the end collapses them to a round microphone that still works.
- **Settings**: Look (Midnight, Graphite, OLED, High Contrast and the older ones), accent colour, spacing, interface size, big scroll bars, **App icon** (your own picture), **Storage** (clear temporary files; exported videos are never touched).
- **Forge** (works offline for these): "new timeline", "copy this timeline", "go to timeline 2", "regenerate titles", "clear cache", "what have you learned". Deleting all shots needs a clear yes.

### What is new in v0.18 (how to use it)
- **Clips**: tick shots with the box on each card (or type 1-5, 8 and press Tick). Then Combine ticked / Send ticked to editor / Save ticked to PC. Combined videos appear under "Combined shots"; fold "Created shots" with its arrow to focus on them. Edit a title and press Tab: it updates everywhere.
- **Editor**: two outputs show side by side (tick "Show only one preview" to hide the second); each panel has a up-down arrow button for horizontal / vertical; choose Soft / Normal / No borders; Timelines are listed as rows, and "Take a part ... put it in" copies or moves a from-to range.
- **Media tab**: Looks opens first; Media (after Transitions) shows only videos from your sequences.
- **Look**: Settings -> Look: Nova is the default (the old raised look is "Studio"); Sidebar = icons only, Top bar = hide.
- **Ask Forge**: write normally ("could you please trim clip 2 from 2 to 6"); typos are fixed when possible. Right-click a word in a text box for spelling.
- **Portable zip**: unzip everything, double-click `Start-ShortsForge.bat`. The installer is the easy way.

### What is new in v0.19 (how to use it)
- **Tracks**: click "Add track" (Video / Sound / Text). The new row appears above the chosen one. Click a row's name to choose it: new videos, texts and sounds go there. Each row has lock, eye (hide), speaker (mute) and a menu (rename, move, volume, draw on top, delete).
- **Put a part of your video on another row**: drag a piece onto another row (V1 stays whole), or mark a range with I and O and press "Extract range".
- **Frame by frame**: the frame button (Alt+F) in the edit tools. Use the arrows, the wheel over the picture or the step buttons; "Split here" cuts exactly.
- **Player**: click the picture to play / pause, double click for full screen, then use the arrow keys like in VLC.
- **Ask Forge** shows everything you said to Forge in the editor, and the other way round.

### What is new in v0.20 (how to use it)
- **Rows**: the timeline starts with one row named after your video. Add a picture, text, sticker or video and it gets its own row above; sounds go below. Use the lock / eye / speaker buttons on each row; drag a row's grip to reorder; click a row name then press Ctrl+V to paste there.
- **Panels**: hover a panel to see its name; the square button cycles small / big / normal. Use "Panels..." at the top to restore the default, bring back closed panels, pick a saved layout or "Create manually...".
- **Flip / Remove background / Enhance / Voiceover** are in the edit tools. Fit shrinks the whole timeline to the width; Ctrl+mouse wheel or Ctrl +/- zooms.
- **Your settings are saved** in the output folder (`_prefs.json`), so they stay after you close or reinstall the app.
- **Reusable algorithms**: see the `algorithm_core` folder and its `ALGORITHMS.txt`.

### Assistant
**Setting up the assistant (Settings, bottom-left on PC, gear icon on phone)**
- **Option 0, built in (new in v0.6.0), free and offline:** choose **Built-in**, keep **Qwen3.5 9B** (for an
  8 GB graphics card like an RTX 5060 Ti with 16 GB RAM), press **Download** (5.7 GB, once; it can be cancelled
  and resumed), wait for "Ready", press **Save and test**. The first answer is slower while the model loads.
  After 10 minutes without a question it is unloaded to free graphics memory. Close games while chatting.
  If it is slow or fails, pick **Qwen3.5 4B** (2.7 GB). Models are kept in `%LOCALAPPDATA%\ShortsForge\ai`
  (paste that into Explorer); **Delete model** frees the space (uninstalling the app does not).
  Engine messages are in `engine.log` in that folder.
- **Titles and hashtags (v0.7.0):** open a project in **Clips**, press **Write titles & hashtags (AI)**, then
  **Copy post text** on a clip. Or ask in chat: "write titles and hashtags for my last project, in Hindi".
  Saved to `post_texts.txt` in the project. The title written on the video is not changed. The AI only knows
  what was said (talking videos) or the kill label (game videos); it cannot see the video.
- **Web search (v0.7.0), off by default:** Settings > tick **Let the assistant search the internet** > Save.
  Works without a key (built-in search); with a free Tavily key it asks Tavily first (Part 2).
  Search words leave your PC, and opened websites see your internet address. After searching, the assistant will not change clips or memory in that message.
- Option A, closest to Claude: choose **Claude**, paste an API key from console.anthropic.com (you add a few
  dollars of credit there; it is billed by use and is separate from a claude.ai subscription). Press **Save and test**.
- Option B, free and offline: install **Ollama** (ollama.com) on the PC, run `ollama pull llama3.1` once, then in
  Settings choose **Other AI > Ollama**, model `llama3.1`. Smaller local models are less clever than Claude.
- Option C: **LM Studio** or **OpenRouter** work the same way through "Other AI".
- Then in Ask Forge you can chat about anything, and say things like "make 5 shorts from my last video",
  "find where I talk about pricing and make a short from it", "trim clip 2 to 0:40-1:10".
- **Voice:** Ask Forge > microphone button > Allow > speak.

**Commands, search and memory**
- Commands work with NO AI and no internet: "make 5 shorts from my last video", "make valorant shorts with at
  least 2 kills", "trim clip 2 to 0:40-1:10", "add a clip from 1:05 to 1:40 called Big moment", "find where I
  talk about pricing", "search all my videos for budget", "show my projects", "status", "help". Answers marked
  "Instant, no AI used". Anything else goes to the connected AI.
- Better search (BM25) across one or all projects. Memory ("remember that I prefer blur"), view/clear in Settings.
- Thumbs up/down under answers are saved to `Documents\ShortsForge\_feedback.jsonl`: this is your future
  training / test data (see roadmap "fine-tuning"). Do not share that file if chats are private.
- Drag a video file onto the window to add it (it is copied into `_uploads`). Quick-action buttons in the chat.
- How to teach it a new phrasing: add a row to `CASES` in `tests/test_router.py`, then fix `router.py` until the
  test passes. Real phrases that failed are in the thumbs-down feedback file.

**Honest limits**
- The assistant is only as smart as the AI you choose. The built-in 9B/4B models are much less capable than
  Claude: they can misunderstand requests, pick the wrong tool or state wrong facts. Check what they did
  (the actions are listed under each answer). It has no internet unless you switch on web search. With a Claude API key it is Claude, with tools to operate this app.
- Chat is not streamed word by word yet; you see a typing indicator, then the answer.
- Not verified here: the real Windows window (pywebview), the Browse dialog, a real Anthropic API call (tested
  against a fake server only), real Valorant colours (use Check kill detection once).

### Phone (same Wi-Fi)
Settings > **Turn on phone access** > scan the QR code with the phone camera. The phone page is the same app:
tabs at the bottom, **Upload** to send a video from the phone, then Make shorts; the PC does the work.
Windows asks about the firewall once: choose **Private networks**. Turn it off when done. The phone cannot change
settings, open folders, or read PC files outside what it uploaded. Traffic is not encrypted: trusted Wi-Fi only.
The PC must stay on, awake and running ShortsForge.

### Problems
Settings > Troubleshoot > Make a report > Copy. Send it with a screenshot. Errors are also in `Documents\ShortsForge\app.log`.

### Tuning (no coding needed)
Open `shortsforge/viral_profile.json`:
- `weights` - how much hook / energy / pace / emotion / completeness / visual matter.
- `hook_patterns` - phrases that make a strong opening. Add the ones common in YOUR niche.
- `emotion_words` - words that raise emotion score.
- `min_seconds`, `max_seconds`, `ideal_seconds` - clip length rules.
- `caption` - font, size, highlight colour (BGR hex), position, uppercase on/off.

### Command-line use (developers)
Easiest: **drag a video onto `make_shorts.bat`**.

Or in a terminal inside the project folder (after `.venv\Scripts\activate`):

```
python -m shortsforge make "C:\videos\podcast.mp4" --count 5
python -m shortsforge make "https://youtube.com/watch?v=..." --count 3 --reframe blur
python -m shortsforge make video.mp4 --dry-run          (analyse only, no rendering: fast preview)
python -m shortsforge make video.mp4 --llm llama3.1:8b  (use the local LLM second opinion)
python -m shortsforge make video.mp4 --model medium     (more accurate speech recognition)
python -m shortsforge make video.mp4 --language hi      (force a language, e.g. Hindi)
python -m shortsforge learn "C:\reference_shorts"       (tune the profile from 3+ reference shorts)
python -m shortsforge doctor
```

Results appear in `output\<video-name>\`:
`clips\short_01.mp4 ...`, `report.md` (why each was chosen + title/hashtags), `shorts.json`.

Tip: run with `--dry-run` first, read `report.md`, then render. The first run downloads the Whisper
model once. Re-running on the same video reuses the cached transcript.

### Valorant mode from the command line
Like paid tools (Opus Clip etc.) but local and free: it watches the **kill feed** (top-right) of your
gameplay recording, finds every kill, groups fast kills into plays (double / triple / quadra / ace),
ranks them and renders vertical shorts with **DOUBLE KILL / TRIPLE KILL popups**.

Quick start: drag a recording onto **`make_valorant.bat`**. Results: `output\<name>\clips\`, and
`report.md` lists every kill time found.

**Check it on your own footage (2 minutes).** The kill feed's look depends on video quality, HUD and colour
settings. The built-in rule has been tried on only two real videos (Part 5).
1. Find a moment just after you got a kill (kill feed showing your row). Note the second, e.g. 123.
2. `python -m shortsforge calibrate "game.mp4" --time 123`
3. Open `output\_calibrate\full_frame.png` (red box must sit on the kill feed), `mask.png` (white = what the
   detector thinks is a "my kill" row) and read the printed "rows detected" number.
4. Red box wrong? add `--roi x0,y0,x1,y1` (fractions, e.g. `0.60,0.03,1.0,0.45`) and repeat.
   Mask empty/wrong? copy the printed suggested JSON into `my_valorant.json` and add
   `--game-profile my_valorant.json` to all commands.
5. Check the whole video: `python -m shortsforge kills "game.mp4" --debug` lists every kill and saves a
   picture per kill in `output\<name>\debug\` (green lines = rows found). Compare with what really happened.

Commands:
```
python -m shortsforge valorant game.mp4                         (5 best plays, center layout)
python -m shortsforge valorant game.mp4 --count 10 --min-kills 2   (only doubles or better)
python -m shortsforge valorant game.mp4 --layout stack --facecam 0,0.7,0.25,0.3
        (gameplay on top + facecam below; facecam area = x,y,width,height as fractions of the frame)
python -m shortsforge valorant game.mp4 --layout blur           (whole picture, nothing cropped)
python -m shortsforge valorant game.mp4 --speech-captions       (also caption your voice comms)
python -m shortsforge valorant game.mp4 --pre 5 --post 3 --chain-gap 10   (longer lead-in/out)
python -m shortsforge valorant game.mp4 --dry-run               (detect + plan only)
```
Layouts: `center` zooms on the crosshair area (loses the sides/kill feed), `blur` shows everything,
`stack` = gameplay + facecam. Settings live in `shortsforge/games/valorant.json` (area, colours,
timings, score table). Scoring: base by kills (1K=30, 2K=55, 3K=72, 4K=88, ACE=100) + up to +10 for a fast
chain + up to +10 for loud audio.

How detection works: ffmpeg samples only the kill-feed area 8x per second (inside the game picture, ignoring black
borders); a thin pale frame with a yellow start, on a team-coloured line reaching the right edge, = one of your
kill lines; every time the number of lines goes up = one kill. Flashes, enemy and teammate lines are rejected
(covered by drawn tests).

Known limits of game mode: colours/area are best guesses until calibrated; a feed row vanishing in the same
1/8 s that another appears can hide one kill; deaths/assists may be highlighted too in some HUD settings
(check `--debug` pictures); scanning an hour of 1080p60 takes roughly 5-20 minutes (ffmpeg decoding).

---

## Part 4. How it is built

### How a video flows through it
```
video file / link
      |
  ingest.py ------> download (yt-dlp) + probe size/length (ffprobe)
      |
  transcribe.py --> faster-whisper -> words with timestamps   (cached: work/transcript.json)
      |
  analyze.py -----> loudness per 0.5 s + scene cuts           (cached: work/signals.json)
      |
  segments.py ----> sentences -> candidate clips (20-59 s, cut on sentence ends)
      |
  scoring.py -----> 6 sub-scores -> total 0-100 (uses viral_profile.json)
      |
  llm.py (optional) -> local Ollama re-rates the best candidates
      |
  segments.pick_top -> best N clips that do not overlap
      |
  reframe.py -----> 9:16 plan: face-crop / center / blurred background
  captions.py ----> .ass subtitles (word highlight + hook title)
  render.py ------> ffmpeg: cut + reframe + captions + loudness -> short_XX.mp4
      |
  metadata.py ----> title + hashtags;   pipeline.py writes report.md + shorts.json
```

`pipeline.py` is the conductor. `cli.py` is the command-line front door.

Newer parts: `topics.py` (topic changes), `follow.py` (moving crop), `find/` (find a moment), `editor.py` +
`editor_layers.py` (timeline rendering), `app/` (window, server, assistant, built-in AI).

### File map
| File | Job |
|---|---|
| `shortsforge/cli.py` | Commands: `make`, `learn`, `doctor` |
| `shortsforge/pipeline.py` | Runs all steps in order |
| `shortsforge/ingest.py` | Download + read video info |
| `shortsforge/transcribe.py` | Speech to text with word times |
| `shortsforge/analyze.py` | Loudness + scene-cut measurements |
| `shortsforge/segments.py` | Sentences, candidates, picking |
| `shortsforge/scoring.py` | The virality score |
| `shortsforge/viral_profile.json` | The tunable rulebook (weights, hook phrases, ideal ranges) |
| `shortsforge/config.py` | Loads/merges profiles |
| `shortsforge/reframe.py` | 16:9 -> 9:16 |
| `shortsforge/captions.py` | Styled captions |
| `shortsforge/render.py` | Final ffmpeg render |
| `shortsforge/metadata.py` | Title + hashtags |
| `shortsforge/llm.py` | Optional Ollama judge |
| `shortsforge/learn_profile.py` | Learn the profile from reference shorts |
| `shortsforge/killfeed.py` | NEW: finds kills by reading the kill-feed rows |
| `shortsforge/highlights.py` | NEW: groups kills into plays, scores and picks them |
| `shortsforge/calibrate.py` | NEW: tune kill detection on one frame of your footage |
| `shortsforge/imgio.py` | NEW: saves debug PNG pictures (no extra library) |
| `shortsforge/games/valorant.json` | NEW: Valorant settings (area, colours, timings, scores) |
| `tests/test_game.py` | NEW: fake-gameplay tests for detection + rendering |
| `make_valorant.bat` | drag-and-drop for gameplay videos |
| `shortsforge_app.py` | NEW v0.3.0: start button of the standalone app |
| `shortsforge/app/desktop.py` | NEW: opens the window (or browser), self-test |
| `shortsforge/app/server.py` | NEW: local server behind the buttons (secure, localhost only) |
| `shortsforge/app/jobs.py` | REWRITTEN v0.17: job queue (2 at a time), percent/ETA, Cancel/Pause/Resume, state in `_jobs.json` |
| `shortsforge/progress.py` | NEW v0.17: progress spans, checkpoints, `run_ffmpeg` with real percent, cancel/pause |
| `shortsforge/titlegen.py`, `trends.py` | NEW v0.17: numbered titles + description + hashtags; trending words (cached, offline-safe) |
| `shortsforge/cache.py` | NEW v0.17: list and clear temporary files only |
| `shortsforge/approved.py` | NEW v0.17: log of saved shots (`_approved.jsonl`) and what it learned |
| `shortsforge/app/appicon.py` | NEW v0.17: built-in or custom app icon, desktop shortcut |
| `packaging/make_icon.py`, `icon.svg/png/ico` | NEW v0.17: the app icon drawn by code (no watermark) |
| `shortsforge/sequences.py` | v0.17: sequences + timeline tabs inside a sequence |
| `shortsforge/app/static/index.html` | v0.4.0 REWRITTEN: Create / Clips / Ask Forge screens, phone layout, dark mode, settings |
| `shortsforge/app/assistant.py` | NEW v0.4.0: the AI assistant (Claude API + OpenAI-compatible AIs, tool loop, 9 tools) |
| `shortsforge/app/settings.py` | NEW v0.4.0: saves which AI to use + API key (key hidden from the page) |
| `shortsforge/app/lan.py` | NEW v0.4.0: phone access helpers (PC address, private-network check, QR code) |
| `shortsforge/app/localai.py` | NEW v0.6.0: built-in offline AI: model list, checked + resumable download, starts/stops llama-server |
| `packaging/test_engine.py` | NEW v0.6.0: real test of the engine with a real model (run by the build) |
| `.github/workflows/test-ai-model.yml` | NEW v0.6.0: run by hand to try the real 9B / 4B model |
| `tests/test_localai.py` | NEW v0.6.0: download, engine lifecycle (pretend engine), routes, speech CPU fallback |
| `shortsforge/app/posttext.py` | NEW v0.7.0: AI writes title, description, hashtags per clip |
| `shortsforge/app/websearch.py` | Opt-in search (built in, or Tavily with a key) and safe page reading |
| `tests/test_post_and_web.py` | NEW v0.7.0: tests for the two files above |
| `shortsforge/app/router.py` | NEW v0.5.0: understands everyday commands with rules, NO AI needed (make, trim, add clip, find, show, status, remember) |
| `shortsforge/app/retrieval.py` | NEW v0.5.0: BM25 search over transcripts (rare words count more, light stemming) |
| `shortsforge/app/memory.py` | NEW v0.5.0: assistant notebook ("remember that ...") saved in `_memory.json` |
| `tests/test_router.py` | NEW v0.5.0: the "exam": ~30 command sentences + 8 must-go-to-AI sentences + end-to-end chat tests |
| `tests/test_assistant.py` | NEW v0.4.0: fake-AI tests (both providers, tools, security, upload, phone door) |
| `shortsforge/teach.py` | NEW v0.8.0: learns from your example video (area, your name, marked kills) and reports how many it finds |
| `shortsforge/namefeed.py` | NEW v0.8.0: finds your kills by your name in the feed (ignores lines where you are the victim) |
| `shortsforge/smart.py` | NEW v0.8.0: "action moments" from sound and movement when no kill is confirmed |
| `shortsforge/editor.py` | NEW v0.8.0: manual editor engine (cut, join, speed, filters, effects, transitions, text, music) |
| `shortsforge/app/library.py` | NEW v0.8.0: finds your videos (Videos, Desktop, Downloads, Documents, Pictures + your folders) |
| `shortsforge/app/edits.py` | NEW v0.8.0: editor drafts and export, delete/restore clips |
| `shortsforge/app/voice.py` | NEW v0.8.0: microphone recording to text, on your PC |
| `shortsforge/app/report.py` | NEW v0.8.0: troubleshooting report |
| `shortsforge/app/static/teach.js`, `editor.js`, `voice.js` | NEW v0.8.0: the Teach screen, Editor screen and microphone |
| `tests/test_teach.py`, `tests/test_editor.py` | NEW v0.8.0 |
| `shortsforge/find/query.py` | NEW v0.9.0: turns your sentence into a search plan (who killed whom, time range, how many, words said) |
| `shortsforge/find/feed.py` | NEW v0.9.0: reads kill-feed lines and character icons: killer or victim |
| `shortsforge/find/pictures.py` | NEW v0.9.0: example pictures you teach (icons, on-screen things) and where they appear |
| `shortsforge/find/speech.py`, `video.py`, `vision.py` | NEW v0.9.0: fuzzy word search; frames and shot changes; asking the local picture AI |
| `shortsforge/find/moments.py`, `engine.py` | NEW v0.9.0: combines clues into moments, picks start/end, makes the clips |
| `shortsforge/games/valorant_agents.json` | NEW v0.9.0: agent names and spellings |
| `shortsforge/app/findapi.py`, `app/static/find.js` | NEW v0.9.0: the Find screen |
| `shortsforge/timeline_ops.py` | NEW v0.14.0: every editing action as a plain function (keep/remove range, split, move, change, text, overlay, music, format) plus the `Draft` with undo/redo. Used by Forge and tested alone |
| `shortsforge/combine.py`, `savepc.py` | NEW v0.13.0: all shorts to one editable timeline; copy clips to Videos\\ShortsForge |
| `shortsforge/sequences.py` | NEW v0.16.0: several small timelines (tabs), range copy/cut/paste, export all |
| `shortsforge/report.py` | NEW v0.15.0: error log, Activity data, the copyable error report (secrets hidden) |
| `shortsforge/app/static/icons.js` | NEW v0.15.0: Lucide icons (ISC licence) + tooltip box with shortcut keys; `data-icon`, `data-tip`, `data-key`, class `ico` |
| `shortsforge/app/router_editor.py` | NEW v0.14.0: editor/settings commands understood without any AI ("cut 2 to 6 minutes") |
| `shortsforge/editor_layers.py` | NEW v0.9.0: overlays, stickers, green screen, keyframes, extra sounds (v0.19: per-clip look) |
| `shortsforge/app/prefs.py` | NEW v0.20.0: saves the `sf*` settings in `_prefs.json` so they survive restarts / reinstalls |
| `algorithm_core/` | NEW v0.20.0: flat reusable copy of the kill / play / speech / tracking algorithms + ALGORITHMS.txt + selftest.py |
| `shortsforge/tracks.py` | NEW v0.19.0: what a track's hide / mute / volume / layer mean when the video is made |
| `tests/test_find.py` | NEW v0.9.0: finder tests on a drawn game video, safety tests |
| `shortsforge/picture.py` | NEW v0.12.0: finds the game picture inside black borders; all kill-feed measures use it |
| `tests/test_picture.py` | NEW v0.12.0: borders, and kills in a drawn vertical video |
| `shortsforge/matting.py`, `tracking.py`, `tts.py` | NEW v0.11.0: background removal, motion tracking, text to speech |
| `shortsforge/editor_extras.py`, `app/editortools.py` | NEW v0.11.0: curve speed, masks, blend modes, match cut, compound clips |
| `shortsforge/app/localsearch/` | NEW v0.11.0: built-in web search (query, sources, rank, engine) |
| `tests/test_extras.py`, `test_localsearch.py`, `test_feedlines.py` | NEW v0.11.0: tests for the above |
| `packaging/test_search.py`, `.github/workflows/test-search.yml` | NEW v0.11.0: measures search on the real internet (run by hand) |
| `shortsforge/topics.py`, `follow.py` | NEW v0.10.0: topic changes in speech; crop that follows the speaker |
| `shortsforge/app/strips.py` | NEW v0.10.0: film strips and sound waves for the timeline |
| `tests/test_clipping.py`, `THIRD_PARTY_NOTICES.md` | NEW v0.10.0: tests for the two above and the face detector; ClipsAI credit |
| `shortsforge/paths.py` | NEW: finds bundled ffmpeg / speech model, output folder |
| `packaging/ShortsForge.spec` | NEW: PyInstaller recipe for the app folder |
| `packaging/fetch_assets.py` | NEW: downloads ffmpeg + speech model for the bundle |
| `packaging/build_windows.bat` | NEW: build the app on your own PC |
| `packaging/installer.iss` | NEW: Inno Setup script for Setup.exe |
| `.github/workflows/build-windows.yml` | NEW: GitHub builds the Windows app for you |
| `shortsforge/app/fuzzy.py` | NEW v0.18: typo / polite-wording help for commands, spell check words |
| `shortsforge/app/winfix.py` | NEW v0.18: removes the Windows "downloaded" tag so the portable zip starts |
| `packaging/Start-ShortsForge.bat`, `PORTABLE-README.txt` | NEW v0.18: launcher for the portable zip |
| `tests/test_v018_clips.py`, `_editor.py`, `_winfix.py` | NEW v0.18 tests |
| `requirements-app.txt`, `requirements-build.txt` | NEW: packages inside / tools for building |
| `tests/test_app.py` | NEW: tests for the window's server |
| `tests/test_core.py` | Automatic tests |
| `install_windows.bat`, `install_mac_linux.sh` | One-time setup |
| `make_shorts.bat` | Drag-and-drop a video to make shorts |

Every code file starts with a comment block in simple English: **WHY** it exists, **HOW** it works,
**HOW TO IMPROVE** it.

### Building the app
**How you get the app (you do not need to install anything to build it):** GitHub builds it for you.
1. Create a new repository on github.com (private is fine), e.g. `ShortsForge`.
2. Upload the whole project folder to it (including the hidden `.github` folder). Easiest with the free
   **GitHub Desktop** app: File > Add local repository > Publish. Or in a terminal inside the folder:
   `git init`, `git add .`, `git commit -m "ShortsForge"`, `git branch -M main`,
   `git remote add origin https://github.com/YOURNAME/ShortsForge.git`, `git push -u origin main`.
3. On GitHub open the **Actions** tab > **Build Windows app** > **Run workflow**. Wait ~20-30 minutes.
4. Open the finished run and download **ShortsForge-Windows** (a zip, ~1 GB). Unzip, double-click
   `ShortsForge.exe`. (If **ShortsForge-Setup** also appears, that is a normal installer.)
5. Windows may show a blue "Windows protected your PC" screen because the app is not signed:
   click **More info > Run anyway**. (Signing needs a paid certificate; see roadmap.)
Alternative: build on your own PC with `packaging\build_windows.bat` (needs Python 3.11 on that PC only).
Each new version: upload the new files, run the workflow again. Tag `v0.3.1` to publish on "Releases".

Where things live inside the app folder: `ShortsForge.exe`, `bin\` (ffmpeg), `models\small\` (speech
model), `llama\` (AI engine), `_internal\` (libraries). Errors are logged to `Documents\ShortsForge\app.log`.
To use another speech model, put its folder in `models\<name>\`.

Developer way (no packaging): `pip install -r requirements-app.txt`, then `python shortsforge_app.py`
(add `--browser` to use your browser instead of the window). The old command-line tool still works.

Safety design of the window: it talks to a tiny server on 127.0.0.1 only, protected by a secret token that
changes at every start; it only serves files from the output folder.

### Command-line version (developers only; the app needs none of this)
1. Install **Python 3.11** from python.org. Tick **"Add Python to PATH"**. (3.10-3.12 are safest.)
2. Install **ffmpeg**: open PowerShell and run `winget install Gyan.FFmpeg`. Close and reopen the terminal.
3. Unzip `ShortsForge.zip` somewhere, e.g. `C:\ShortsForge`.
4. Double-click **`install_windows.bat`**. Wait a few minutes. At the end the "doctor" check should
   show `[OK]` for everything (yt_dlp / cv2 may show optional).
5. (Optional) install **Ollama** from ollama.com, then run `ollama pull llama3.1:8b` for the LLM judge.

macOS/Linux: `bash install_mac_linux.sh` (install ffmpeg with brew / apt first).

---

## Part 5. Test status

**v0.17.0:** every test file passes here when run file by file (about 12 minutes in total; the OpenCV 5 face-detector test is deselected, an environment issue). New: `test_v017_a/_b/_jobs/_cache/_server/_safety.py` (48 tests) and `tests/conftest.py` (tests never write into the real Videos folder). A real Chromium run of every new feature (`run3.py`: two projects, shortcuts, panels, timelines, looks, icon, Forge safety) passes with no JavaScript errors. NOT covered: the Windows window and installer, window icon, Windows Pause, a real microphone.

v0.13.0: 10 new tests (tests/test_v013.py) pass; older suites: 150 of 151 pass here; the one error is the OpenCV 5 face-detector file missing in this sandbox (the app pins OpenCV below 5). The 2 size failures it showed were a real bug (fixed: size = short side).

v0.12.0 (Linux): all 141 automatic tests pass. **First real Valorant footage** (two videos you shared, kills labelled by eye, not stored in the project):
| Video | Method | Before | Now |
|---|---|---|---|
| 10.7 s vertical Short (an ACE, 5 kills) | built-in rule, nothing taught | 0 found (old red rule, same cause as on the stream) | 5 of 5, no false ones |
| 28 min stream, 768x480 with black borders (7 kills) | built-in rule | 0 of 7 | 0 of 7: the frame is too faint |
| same stream | name taught from the video | 7 of 7, 9 deaths counted as kills | 7 of 7, 2 deaths counted |

Read this with care: the new rule was **designed on these two videos**, so it is not an independent test. The Short is
very short. The name box and 4 marks came from the stream being scored. Nothing is measured on your own recordings or
on 1080p. The two remaining false ones happen because 7-pixel-high text lets another name look like yours.
The built-in rule raised no false kill anywhere in the 28 minutes, and took about 90 seconds on that video here
(processor only).

Windows build run 46190137668 is green: 141 tests ran, OK with 3 skipped; the packed app passed its self-test.

v0.11.0 (Linux, FFmpeg 8.1, OpenCV 4.14): all 136 automatic tests pass; a simulated browser session passed 68 checks including the new
editor tools, with no script errors. Background removal was checked on one sample photo and in render tests; tracking
on drawn moving squares; text to speech with a Linux voice. **Kill finding on a real PUBG feed** (41 s from the
public repo JNDWI/pubg-killfeed, labelled by eye, not stored here): the new line-following method found 13 of 13
kills of two players with no false ones; the old counting method found 12 of 13. One short clip, with the name box
cut from that same clip: **not** proof of general accuracy, and no real Valorant footage yet.
**Not tested:** your PC, graphics card and microphone, the real Windows window, Windows voices by ear, background
removal and tracking on your videos, Tavily, search from your connection.
Windows build run 46112215047 is green: 136 tests ran, OK with 3 skipped; the packed app passed its self-test (including the background-removal model and Windows voices), voice typing test and AI engine test.

v0.10.0 (Linux, FFmpeg 8.1, OpenCV 4.14): all 106 automatic tests pass; a simulated browser session passed 51 checks (editor including film strips
and multi-select, Find, teaching, Forge commands, phone width) with no script errors; the clipping pipeline ran end
to end on a 2-minute generated video with a made-up transcript. **Not tested:** real faces (so speaker following is
unproven), real speech topics, real Valorant footage, your graphics card and microphone, the real Windows window,
the Tavily service.
Windows build run 45998204226 is green: 106 tests ran, OK with 3 skipped; the packed app passed its self-test (now
including the face detector), voice test and engine test.

v0.9.0 (Linux): the finder is tested on a DRAWN game video with made-up icons; every new editor render path uses
real ffmpeg; a headless browser session used every screen (editor keys and dragging, Find, teaching a picture,
Forge commands, phone width) with no script errors. NOT tested: real Valorant footage (finder accuracy is
unknown), your microphone, your graphics card, the Windows window (including whether it passes every shortcut
through), auto captions with the real speech model inside the editor.

The first v0.9.0 build (run 45952037052) had 1 failing test: the app's Windows FFmpeg is a newer "latest" build, and
it stopped exports that mixed an animated (keyframed) layer with later filters. Fixed by changing a layer's size
last; all 98 tests then passed on Linux with that same FFmpeg version. In that first build the packed app passed
its self-test, voice test, and a real engine test where the tiny picture model saw a red square and saw none in a
blank picture. The rebuilt Windows app (run 45956682204) is green: 98 tests ran on Windows, OK with 3 skipped, and the self-test,
voice test and engine test (including the picture check) passed.
Improve later: pin one FFmpeg version in `packaging/fetch_assets.py` so builds cannot change under you.

v0.8.0 Windows build run 45813526675: 78 tests ran, OK with 3 skipped; the packed app passed its self-test (including the editor filters); the packed app wrote down a computer-spoken sentence correctly ("Please make five shorts from my last video." - a robot voice, not yours); the real AI engine with a tiny test model loaded, answered, used a tool and searched the web. That tiny model also misspelled a web address in one answer, so check links the assistant gives you.

v0.8.0: automatic tests on Linux cover name-based kill finding on a DRAWN kill feed, the fallback, video search, every editor filter/effect/transition (real ffmpeg renders), delete/restore, command words, Forge's tools and the new routes; screens were clicked in a headless browser. NOT tested: your real Valorant footage (so kill accuracy is unknown), your microphone, the Windows window's microphone permission, your graphics card.

v0.7.0: 64 automatic tests pass on Linux (9 new, with a pretend AI and pretend internet). The new buttons and settings were clicked through in a headless browser at phone width. Windows build run 45574933324: 64 tests ran, OK with 3 skipped. Real Qwen3.5 9B (run 45574937232, processor only): wrote usable post text for a made-up transcript (37 s) and answered a web question with a Wikipedia link (177 s). NOT tested: your PC, the Tavily service (no key here), quality of the written texts on your videos.

v0.6.0: 55 automatic tests pass on Linux (13 new: checked and resumable download, bad checksum rejected, engine start/reuse/idle stop/crash message with a PRETEND engine, phone cannot manage models, speech CPU fallback). The Settings screen was rendered in a headless browser at desktop and narrow widths with no script errors. On GitHub's Windows machine (build run 45536052159): 55 tests ran, OK with 3 skipped (the pretend-engine tests); the packed app passed its self-test; the real llama.cpp engine ran a 0.8B test model and used a tool. Run 45537572806: the real Qwen3.5 9B downloaded, passed its checksum, loaded, answered and used a tool correctly (on the processor, 81 s for the tool question; there is no graphics card there). NOT tested: your RTX 5060 Ti, graphics-card speed or memory use, the download button against the real site from the window.

v0.5.0: 27 new tests (router exam, search, chat without AI, memory, feedback, privacy) pass together with the v0.4.0 set. v0.4.0: 31 automatic tests pass (core 5, game 5, app 15 incl. window server, assistant 16 incl. fake Claude + fake OpenAI servers, tool safety, upload, phone-door rules). The new page was rendered in a headless browser at desktop and phone sizes with no script errors and no sideways scrolling.

Run `python -m unittest discover tests -v` (about 2 minutes, mostly the end-to-end render).
Verified in the build environment (15 tests: `python -m unittest discover tests -v`): scoring logic, candidate cutting, caption generation, and a full
end-to-end run on a synthetic video (output verified as 1080x1920 MP4 with captions).
Game mode was verified only on a FAKE kill feed (4 real kills found, 3 look-alike distractors rejected, all 3 layouts render 1080x1920 with popups). Window/server (v0.3.0): security rules, job progress, clip streaming with seeking, trim + export again, kill check, and the real page driven in a headless browser (no script errors). Packaged bundle: built and self-tested on Linux, and a full game job ran inside the packed program. **Not verified here (needs your PC):** the Windows build/installer/native window (pywebview), file-picker dialog, GitHub workflow run, real Valorant colours/position (use `calibrate`), real speech recognition with faster-whisper (the model must be
downloaded), yt-dlp downloads, the Ollama LLM step, and face-crop on real faces. If any of these fail
on your PC, send the error text to Claude together with this file.

---

## Part 6. History (oldest to latest)

- **2026-11-22, v0.1.0** - Project planned and built from scratch in chat.
  - Chose a fully local stack: ffmpeg + faster-whisper + numpy + OpenCV (+ optional Ollama).
  - Chose sentence-aligned candidate clips so shorts never start/end mid-sentence.
  - Built the 6-part heuristic virality score driven by an editable JSON profile.
  - Decided NOT to scrape Instagram/YouTube; added `learn` to tune from reference videos instead.
  - Built reframing (auto/face/center/blur), word-highlight captions with hook title, loudness
    normalisation, report.md with reasons, title and hashtag ideas.
  - Added Windows installer, drag-and-drop launcher, and tests (5 passing).

- **2026-11-22, v0.2.0** - Valorant kill-highlight mode.
  - New: `killfeed.py` (kill-feed row detection with ffmpeg + numpy, no AI model needed),
    `highlights.py` (multi-kill grouping, scoring, selection), `calibrate.py` + `kills --debug`
    (tuning tools), `games/valorant.json`, kill popups (captions.py), gameplay layouts center / blur /
    stack-with-facecam (reframe.py), `valorant`, `kills`, `calibrate` commands, `make_valorant.bat`.
  - Refactor: pipeline `_open_source()` shared by both modes. Added 6 tests (`tests/test_game.py`).
  - Decision: detect kills visually from the feed (works offline, no GPU); defaults are best guesses,
    so calibration is part of the workflow instead of pretending they are exact.

- **2026-11-23, v0.3.0** - Standalone app.
  - New: desktop window (local server + web page, pywebview shell with browser fallback), background
    jobs with live log, clip preview, trim + "Export again" (project.json remembers settings),
    timeline strip with clips and kills, kill-detection check with pictures.
  - Bundle-ready code: `paths.py` (bundled ffmpeg/model lookup, hides console windows on Windows),
    yt-dlp used as a library (the old `python -m yt_dlp` cannot work inside an .exe), speech model loaded
    from the app folder, shared `_render_short()` used by first render and re-export.
  - Packaging: PyInstaller spec, asset fetcher, local build script, Inno Setup installer, GitHub Actions
    workflow that builds + self-tests the Windows app. `--selftest` and `--no-open` options added.
  - Decision: offline-first. An online AI chat mode is planned as optional (needs API key + internet).

- **2026-11-24, v0.4.0** - AI assistant + phone access + new interface.
  - New: `assistant.py` (chat with Claude via Anthropic Messages API tool use, or any OpenAI-compatible server;
    falls back to chat-only when a model has no tools; 9 tools: list/get projects, list videos, make shorts,
    job status, trim clip, add clip, search/read transcript), `settings.py` (key hidden from the page),
    `lan.py` + second "phone door" server (private-network Host check, token, upload, restricted actions),
    `add_clip` in pipeline, upload endpoint, chat history file, rewritten `index.html` (3 tabs, bottom tab bar
    on phones, dark mode, settings dialog, QR code, progress strip, voice typing where supported).
  - Safety decisions: AI may only use videos the app knows or links; no delete/shell/web tools; transcript text
    is treated as data; settings and chat files cannot be downloaded through /files.
  - Decision: the assistant uses an external AI (honest: no built-in chat model); offline built-in model is a
    possible later download-on-demand.

- **2026-11-25, v0.5.0** - Assistant improvements that do not depend on model size.
  - New: `router.py` (rule-based command understanding, works offline with no AI), `retrieval.py` (BM25),
    `memory.py`, tools `search_all_transcripts` + `remember_note` for the AI, memory notes in the AI prompt as data,
    `/api/feedback` thumbs log, `/api/memory`, quick-action buttons, drag-and-drop upload, instant-answer badge.
  - Chat flow now: command rules first, then the AI (if connected), else a friendly "connect an AI" note.
  - Decision: the quality of free chat still comes from the connected AI model; code cannot replace model
    training. Fine-tuning and a built-in offline model are the next roadmap items.

- **2026-11-25, v0.6.0** - Built-in offline AI (roadmap 2f). Target PC: 16 GB RAM, RTX 5060 Ti 8 GB.
  - New: `app/localai.py`, provider `builtin` in settings/assistant, Settings screen "Built-in" with download,
    cancel, delete; `/api/localai` (PC only); engine llama.cpp b12600 (Vulkan) added to the build with a pinned
    checksum; models Qwen3.5 9B and 4B (Q4_K_M, Apache-2.0) pinned by revision and SHA-256.
  - Fix: speech recognition now falls back to the processor if the graphics card cannot be used (the app does
    not carry NVIDIA's CUDA libraries, so NVIDIA PCs were at risk of failing; found by reading the code, not
    reported from your PC).
  - Decisions: model is downloaded on request, not bundled (keeps the app about the same size); Vulkan engine
    because it is small and works on any maker's card; engine listens on 127.0.0.1 with a random password,
    stops after 10 idle minutes and closes with the app.

- **2026-11-25, v0.7.0** - Requested after v0.6.0: upload title/description/hashtags for every clip (button,
  chat tool, `post_texts.txt`) and web search for the assistant (off by default; Wikipedia without a key,
  Tavily with a key; at most 3 searches per message; changing tools blocked after a search).

- **2026-11-26, v0.8.0** - User report after installing: "no kills found", Forge could not find the video,
  no voice typing; asked for learning from an example video, full control by the assistant, a CapCut-like
  editor and ideas from their ClipCutter site. Root causes: (1) detection relied on one guessed red-colour rule;
  (2) Forge only knew uploads and finished projects, so a failed first video was forgotten; (3) voice used a
  browser service the Windows window lacks. Fixed with the Teach screen, action-moment fallback, video search,
  offline voice, 8 new assistant tools, the editor, a troubleshooting report. Engine flag updated to
  `--reasoning off`; Settings shows which graphics card the AI engine sees. Taken from ClipCutter: teach my
  name, draw the kill-feed box, "never empty" fallback, montage (join), troubleshoot report. Not taken:
  Cloudflare cloud storage and profiles (not needed in a desktop app).
  Also fixed a security hole present before: the settings file (API key) could be read through a differently
  spelled file address.

- **2026-11-27, v0.9.0** - Requested: CapCut-like editor and shortcuts, better assistant with internet answers,
  and an algorithm of 1,000+ lines that locates a described scene (a kill of a given character) and crops it.
  New: `find/` package and Find screen; editor timeline with layers, keyframes, green screen, stickers, auto
  captions, freeze, marks, shortcuts, 720p/1080p, 30/60 fps; picture reader download for the built-in AI;
  Forge tools `find_scene` and `read_page` (only searched pages, public addresses), invented links removed.
  Fixed during the simulated session: overlapping timeline items hid each other, the timeline was below the
  screen edge, overlay videos previewed with black bars, endless sounds stretched the timeline, the teaching
  video on Find was tiny.

- **2026-11-27, v0.10.0** - Requested: use the ClipsAI repo, get closer to CapCut, a full project plan, debugging.
  New: topic-change scoring; crop that follows the speaker and camera cuts; editor film strips, sound waves,
  multi-select, [ and ] keys; this file restructured around a project plan. Fixed: OpenCV 5 (which the Windows
  build installed) has no face detector, so **auto** and **face** framing of talking videos would fail; OpenCV is
  now held below 5. FFmpeg held at the 8.1 release branch.
- **2026-11-28, v0.11.0** - Requested: more of CapCut, real PUBG/Valorant shots, background removal, tracking, text to
  speech, and our own search in place of Tavily. New: those tools; curve speed, masks, blend modes, match cut, groups,
  compound clips, new effects, ready-made looks; built-in web search; kill-feed lines followed by their contents.
  Fixed: a kill was missed when one feed line replaced another; Wikipedia refused searches that posed as a browser.

- **2026-11-29, v0.12.0** - Requested: use real Valorant videos to improve finding kills. Causes found: (1) the built-in
  rule looked for red rows, but red lines are the ENEMY's kills; yours have a thin pale frame with a yellow start;
  (2) black borders threw off the feed area, row size and "is this name the victim" test. New: frame reader (style
  "outline"), `picture.py`, a "valorant frame" choice in Teach. Custom game profiles that only set `highlight` should
  now also set `"style": "fill"`.

- **2026-11-29, v0.13.0** - Requested: Download button did nothing; one editable video from all shorts; sharper shorts
  with manual zoom, other sizes and shapes. Causes: WebView2 ignores `<a download>`; a 16:9 to 9:16 crop keeps about a
  third of the pixels and was then enlarged to a fixed 1080x1920. New: `savepc.py` (copies to Videos\\ShortsForge and
  opens it; routes `/api/save`), `combine.py` (editable timeline + render; `/api/combine`), output model in
  `reframe.py` (shape 9:16/1:1/4:5/16:9, size 480-2160 or Native, fit auto/face/center/blur/black/colour, quality,
  fps), per-clip zoom 1-4x, pan and fit with a "enlarged Nx, may look soft" warning, `/api/reexport_all`, editor
  sizes up to 4K and 24/25/50 fps, captions follow the picture shape, Forge commands "save clip 2 to my PC" and
  "combine all my shorts". Tests: `tests/test_v013.py` (10, includes real ffmpeg renders). Not tested by me: the
  Windows window (save button, Explorer opening) until the build is run on your PC.

- **2026-11-30, v0.14.0** - Requested: Forge must control the whole app (every tab, settings, finding videos, editing)
  by text or voice; voice must appear as text in Forge's box first. New: `timeline_ops.py` (shared editing engine with
  undo/redo), 20 `editor_*` tools plus `app_state` and `set_settings` for the AI, `router_editor.py` (the same
  commands with no AI), a **command bar on every screen** (type or microphone; spoken words show in the bar for a moment,
  then run), the editor window reloads when Forge changes the timeline, editor sizes/frame rates match the new options.
  Fixed (found by the mock run): "find my video ..." crashed with a server error since v0.12 (a tool argument called
  `name` clashed inside the router). Tests: `tests/test_timeline_ops.py` (9), `tests/test_forge_control.py` (4, a full
  mock session through the real server: settings, find, add, cut, text, undo, export, voice, phone limits) and a real
  browser run (Chromium) with no page errors. Full older suite: 165 tests, only the OpenCV-5 sandbox error remained after fixing one label test. Not tested by me: a real microphone, the Windows window.

- **2026-11-30, v0.15.0** - Requested: symbols instead of word buttons, tips with shortcuts, CapCut-like studio, 3D
  look, every process visible, a copyable error report, Forge controlling shortcuts too. New: icons.js (71 Lucide
  icons) and tooltips (name + key) on the whole editor toolbar, raised/bevelled "3D" look with light and dark
  support, a one-row icon toolbar, round play button, monitor-style preview frame; **Activity screen** (live tasks
  with log tails, error list, red/yellow status dot on the tab) and **Copy error report** (version, computer,
  settings without keys, errors with full traceback, task logs, editor summary, and a ready sentence for Claude);
  page (JavaScript) errors are logged too (`/api/clienterror`); shortcuts: CapCut preset, **Change** button per
  action in the Shortcuts dialog, saved in settings, **Back to the CapCut keys**; Forge tools `press_editor_action`,
  `list_shortcuts`, `set_shortcut`, `reset_shortcuts`, `get_error_report`, and typed/spoken phrases for them
  ("change the shortcut for split to S", "zoom the timeline in", "copy the error report", "show errors").
  Fixed: Forge no longer jumps to the editor for non-editing commands. Tests: `tests/test_ui_assets.py` (icons,
  element ids, script syntax), 4 more in `test_forge_control.py`, a real Chromium run (tips, shortcut change by
  chat, Activity, clipboard). Also a **Library panel** under the preview (Media, Looks, Text styles,
  Stickers, Filters, Effects, Transitions: one click applies to the selected piece or to all). Not done yet: live
  thumbnails inside the library and a templates tab. Full suite: 173 tests, only the OpenCV-5 sandbox error. Not tested by me: the Windows window.

- **2026-12-01/02, v0.16.0** - Requested (after installing v0.15): multiple videos stacked in the studio, several small
  timelines you can copy/paste between and export separately, desktop AND mobile output in one click (with a second
  preview space), Forge that really finds uploaded/Teach videos and controls every screen, chat pop-ups that go away,
  copyable text everywhere, smaller icons, several application looks, Teach range -> editor, better automatic shots,
  deleting shots, a combined strip below the shots, re-framing from the original without quality loss, and why uploads
  look softer. Findings: (1) **Forge could not find "the video"** because the chat sent only the typed words. Now every
  message carries the screen context (`SF.ctx`: screen, open video, marked time range, open project) and the server
  keeps it in `state.context`; "crop from 2 to 6 minutes of the video" puts that video on an empty editor first;
  "send the selected part to the editor" uses the range marked in Teach (new Teach "Time range" row). A video that is
  on screen is always allowed (the slow folder scan could time out on a big disk). The editor also used to cap an added
  video at its first 10 minutes: removed. (2) **Quality**: uploads were never converted. The softness comes from cropping
  a wide video to tall (one third of the picture, enlarged) and from the old 1/3-size "Quick preview" (now a half-size
  draft, honestly named). New: shape **Same as the original** and size **Original size** (a 4K video stays 4K); typed
  sizes like 1280x720. (3) **Several outputs in one click**: `outputs` in the timeline (up to 4 extra shapes/sizes), each
  rendered again from the original videos; editor "Also export as" checkboxes + typed size + a second preview space;
  chat: "export both desktop and mobile". (4) **Sequences** (`sequences.py`): tabs of small timelines, copy/cut a range,
  paste into another, export every sequence as its own short; chat commands for all of it. (5) **Clips screen**: Delete
  per shot, Delete all, Undo delete, Delete project (whole project, the original video is never touched), and an "All
  shots, one after another" card built FROM THE ORIGINAL VIDEO (`combine.make_strip`) in any shape/size with Download /
  Save to PC / Send to editor; Forge tools `delete_clips`, `delete_project` (needs a yes), `make_strip`,
  `strip_to_editor`, `editor_sequence`, `editor_set_outputs`, `set_look`. (6) **Automatic shots**: `smart.pick_moments`
  now scores sustained action (average over the window plus repeated sharp sounds) and skips windows with no gunfire-like
  sound and no kill-feed activity, so you may get fewer than 5 shots but none are random. Checked on the Sample1 stream:
  all 5 picks were real fights. (7) **Chat**: the command bar shows only the text box; a new reply appears, turns gray
  after 4 s and disappears after 7 s; earlier messages show only while the box is focused; the Ask page has Hide
  history; toasts fade by themselves and no longer cover the bar; all text is selectable (long-press too). (8) **Looks**:
  Settings -> Look of the app: studio, editor (flat, dark, CapCut-like), glass, terminal, paper; icons are smaller.
  (9) **Gap loop (level A)**: commands Forge did not understand are saved in `_gaps.jsonl` and listed in the copyable
  error report. Tests: `test_v016_context.py`, `_outputs.py`, `_clips.py`, `_sequences.py`, `_smart.py`,
  `_look_gaps.py` plus a real Chromium run (`/tmp/claude-0/ui/run2.py`: delete/undo, strip, sequences, outputs, fade).
  NOT done / honest limits: real multi-row video tracks with drag between tracks (overlays still auto-stack in rows;
  the strip and sequences cover the "several shorts from several videos" need), Real-ESRGAN, approved plugins, web
  how-to research; the Windows window and a real microphone are untested by me.

**v0.17.0 (2026-12-04) - the 23-point note.** (1) One save folder: editor exports are copied to the same
`Videos/ShortsForge/<project>` as Clips "Save to PC", and the done message shows the path, an Open folder button and
the error count. (2) "Edit in editor" on a shot or the combined video opens a NEW sequence cut from the ORIGINAL video;
sequence 1 keeps the first upload; a second upload becomes a second project and a new sequence. (3) Kill pop-ups,
headline and kill text are a separate layer per shot (`text_layer`): hide any and re-render that shot without them; a
hidden kill is renumbered away. (4,7) "Original shape" and "Full frame" (black / gray / blurred / colour bars) in Create
and in Clips ("Picture shape of all shots"), changeable later from the original with no quality loss. (5) `titlegen.py`:
unique numbered titles ("1.07 ..."), catchy title, description and hashtags side by side with Regenerate (one or all);
`trends.py` adds trending words from the web when web search is on, offline otherwise. (6) Combine keeps the shots and
makes its own player with export / send to editor. (8,12,14) New job system (`progress.py`, `jobs.py`): header chip with
percent and time left, never 100% while rendering, details on click, Cancel and Pause, a second export is refused with
"Already rendering", interrupted jobs are saved in `_jobs.json` and offered for Resume after a restart; Activity mirrors
errors, stuck jobs and offline problems. Renders write `*.part.mp4` first so a crash never damages a good clip. (9,10)
Editor preview follows the output shape; full player bar (play, seek, time, jump to a time, speed, mute, volume, full
screen) and a "sync both previews" box. (11) Four new looks plus appearance options and extra shortcuts. (13) Click
outside any pop-up closes it. (15) Movable / resizable / closable / lockable editor panels. (16) Timelines 1..20 inside a
sequence; "copy timeline" is an independent deep copy; Forge commands: new timeline, copy timeline, go to timeline N,
delete timeline N. (17) Forge safety: the cause of "crop deleted every shot" was `delete_clips` treating an empty list as
ALL. Now empty means error, deleting all needs `all` + a clear yes, deleting a sequence/timeline needs a name; Forge also
got tools: regenerate titles, clear cache, shot to editor, what-I-learned, and works offline for these. (18) The command
bar and the Ask box collapse to a round SVG mic (pulses red while listening) with an arrow to expand; remembered. (19)
`approved.py` records saved shots; the report is written for an AI to read with copy and download buttons. (20) Settings
-> Storage: clear temporary files (never exported videos, clips, originals, Edits); the chosen video is shown at the end
of Create. (22) New app icon drawn by code (`packaging/make_icon.py` -> icon.svg/png/ico, no watermark), used for the
exe, installer, window and page; Settings -> App icon lets you choose your own picture and make a desktop shortcut with
it. Tests: `test_v017_a/_b/_jobs/_cache/_server/_safety.py` plus a real Chromium run of every new feature
(`/tmp/claude-0/ui/run3.py`, two projects, shortcuts).
NOT done / honest limits: the Windows window, window icon (`WM_SETICON`), Pause (`NtSuspendProcess`) and a real
microphone are untested by me; the installed .exe icon can only change by rebuilding (Settings changes the window and a
shortcut); the "approved shots" log does not yet change scoring; panels move with a grip rather than docking to a grid;
Real-ESRGAN, approved plugins, web how-to research stay pending.

**v0.17.1 (2026-12-04)**: build fixes - Pillow packaged, ffmpeg pipe decoding made safe, slow-runner test timeout raised to 600 s; first green build.

**v0.18.0 (2026-12-05)** - the 9-item note plus the portable fix, see Part 2d for each item and its honest limits. New files: `app/fuzzy.py`, `app/winfix.py`, `packaging/Start-ShortsForge.bat`, `packaging/PORTABLE-README.txt`, three `test_v018_*` files. New routes: `/api/clip_title`, `/api/shots_editor`, `/api/combined_delete`, `/api/save_combined`, `/api/media_used`, `/api/thumb`, `/api/spell`, seq action `tl_move`. Bugs found while testing: `voice.js` had a syntax error (a comment swallowed the rest of a line) so the mic buttons never worked; a second mic icon was drawn; undefined accent colour made selected tabs unreadable. Browser mock `mock18.py` (35 checks) passes.

**v0.18.1 (2026-12-05)** - drag a piece onto another timeline row (Ctrl/Cmd = copy); red wavy spelling underlines while typing (right-click still offers fixes); NovaCut-style menu bar; inspector grouped into collapsible sections; fix: moving the only piece to another timeline no longer errors.

**v0.19.0 (2026-12-07)** - the "multi-track" note. What changed and where:
- **Many tracks in ONE timeline** (not a second timeline). `line.tracks` = rows top to bottom `{id, name, locked, hidden, muted, volume, layer}`; `main` is V1 (the joined pieces). Overlays, texts and sounds carry `track`. Any row can hold any mix. Rows: add (Video / Sound / Text, new row goes above the chosen one), rename (double click), lock, hide, mute, volume, move up/down, draw on top / underneath (`layer`, separate from the row order), delete (undo brings it back). New files: `shortsforge/tracks.py` (what hidden / muted / volume / layer mean when exporting; `editor.clean` calls `tracks.apply` first). Window code: `ensureTracks`, `laneItems`, `headHtml`, `trackMenu`, `newTrack` in `editor.js`.
- **Drag a clip to another row** with a dashed drop box and a highlighted row; a main piece dropped on another row becomes a clip there (a silent copy, V1 stays whole; Shift = take it out of V1) and is sized to cover the picture. **Extract range** (button, Alt+E, Edit menu) does the same for the I/O range or the selected piece. Alt+Up / Alt+Down moves the selected clip one row.
- **Per-clip look**: overlays now have brightness, contrast, colour and clarity (preview: CSS filter; export: `editor_layers.look_chain`, which keeps see-through pixels); main pieces got clarity (`unsharp`).
- **Frame by frame** mode (button, Alt+F): step buttons (hold to scrub), `,` `.` keys, mouse wheel on the picture, frame counter, split / mark in / mark out buttons.
- **Player like YouTube / VLC**: click = play / pause, double click = full screen; after a click the picture has the keyboard: Left/Right 5 s (Shift 1 s, Alt 10 s, Ctrl 1 min), Up/Down volume, Space/K, F, M, `[` `]` speed.
- **Chat unified**: the saved chat on the server is the only truth. Every screen re-syncs (`syncChat`) when opened, on focus and every 4 s; a failed AI turn is now saved too (`server.py`), so the editor bar and the Ask Forge tab always show the same conversation.
- **Look**: Settings -> Look -> Icon size (Small is the new default, like CapCut); toolbars shrink and wrap by themselves when a panel is narrow (container queries); the timeline is resizable from its bottom corner.
- Tests: `tests/test_v019_tracks.py` (+1 in `test_assistant.py`); browser mocks mock18/19/20 and chat1 (kept outside the repo).
- **Honest limits**: the main row (V1) can be locked and muted but not hidden; texts are always drawn above pictures (a text track's layer does nothing); overlays play at normal speed (a sped-up piece dropped on a track loses its speed); "clarity" shows only in the export, not in the live preview; the share link to the ChatGPT chat could not be read (only the page title came back), so the design follows the written description and the CapCut screenshots. Windows window, microphone and the portable run are untested by me. Kill detection, `pipeline.py` and the game files were not touched.

- **2026-12-10, v0.20.0** - Big editor round from the user's long voice note of 2026-12-08.
  - **Window**: borderless by default (own thin strip with minimise / maximise / close, drag area, double click = maximise). Settings > Look > Window frame can switch back to the normal Windows title bar (`desktop.py`, `window_ctl`; page calls `POST /api/window`). Not yet tried on a real Windows PC (see limits).
  - **Settings that survive**: `shortsforge/app/prefs.py` stores every `sf*` setting in `<output folder>/_prefs.json`; `server.py` injects a localStorage shim (`PREF_SHIM`) so panel layouts, look, menus and shortcuts come back after restarts, new WebView profiles and reinstalls. Routes `GET/POST /api/prefs`.
  - **Timeline**: starts with ONE row named after the video. New video / image / text / sticker go to their own new row above, sounds below; no row limit (`MAX_TRACKS` 200), no 10-minute / 60-piece limits. Overlays, texts and sounds may be longer than the video (black background, silence) and can run "until the end" (`END` sentinel). The main row can be hidden. Hidden rows are left out of the export and the preview. Lock / hide / mute per row; rows can be reordered by dragging; paste goes to the chosen row (Ctrl+C copies, move removes from the old row); marquee selection (mouse drag, long press on touch); Linkage and Track magnet buttons (Alt+L / Alt+N); Fit button (shrinks the whole timeline to the screen), Ctrl+wheel and Ctrl +/- zoom, zoom slider.
  - **Clip tools**: Flip (reverse / mirror / rotate 360 for video, image, text, sound), Remove background (general subject, uses `matting.py`), Enhance popup (stabilise, quality, voice, noise; selected or all), Voiceover mic button (records on a new row, `POST /api/voiceover`).
  - **Panels**: 3 sizes on every panel (small titles-only line, normal ~7 cm with scroll, big), names shown on hover, Timeline panel is movable too, one "Panels..." dropdown (default layout, closed panels, saved layouts, "Create manually..." blueprint dialog to drag / rename / hide panels and save the layout under `sf.layouts`). The reload and shortcut buttons next to it were removed; the duplicate sticker select above the player is hidden.
  - **Library**: more text styles (10), emoji stickers (famous: fire, heart, skull ...), your own PNG stickers from `<output>/stickers`, thin scroll bars.
  - **Menu bar audit**: every item clicked in a browser mock; File/Edit/View/Clip/Sequence/Effects/Window/Help all work; new items (Flip, Remove background, Enhance, Voiceover, Linkage, Track magnet); "Show / hide top bar" now really toggles (Ctrl+Shift+M).
  - **Ask Forge**: new tools `editor_add_row`, `editor_row`, `editor_flip`, `editor_enhance`, `editor_remove_background`; emoji stickers; `describe()` lists rows.
  - **Live dictation**: `voice.js` uses the browser's SpeechRecognition to type words into the box while you speak; falls back to the old local recording (Whisper) when it is missing or blocked.
  - **Algorithm core**: folder `algorithm_core/` = flat copy of the kill-detection, play grouping, speech scoring and tracking code + `ALGORITHMS.txt` (plain-English steps) + `selftest.py`. A test keeps the kill code identical to the app's.
  - Bugs found by the browser mock and fixed: two "used before defined" crashes in the keyboard table; Fit left 5 seconds of padding out of its maths.
  - Tests: `tests/test_v020_timeline.py`, `tests/test_v020_forge.py`, `tests/test_algorithm_core.py`; browser mocks (kept outside the repo) mock21 (16 checks), smoke21, menu21, voice21, pref21.
  - **Honest limits**: not tried on a real Windows frameless window (drag / resize edges); microphone recording and SpeechRecognition need WebView2 + internet (live typing) and a real mic; touch long-press and the live background-removal preview were not run on a real touch screen; `test_clipping` face-detector test fails in the sandbox on the last commit too (environment).
  - **2026-12-11 follow-up (same v0.20.0 line)**: real bug found by the browser mock and fixed - the Voiceover route used `ingest.probe` (needs a picture), so every recording failed; it now uses `ingest.length_of`. Remove background now uses a general subject network (U2-Net small, `u2netp.onnx`, 4.6 MB, downloaded by `packaging/fetch_assets.py` with a checksum) for animals, birds, products and logos, with the old plain-colour / GrabCut way as the fallback when the file is missing (`matting.salient_matte`, `subject_matte`). Library has scroll arrows; the editor header is a movable panel in layouts (it cannot be closed because it holds the Panels list). Browser mocks now also cover: row drag reorder, Linkage on / off, Tab between clips, touch long-press multi-select, voiceover with a fake microphone, preview handles. New tests: `test_v020_salient.py`, `test_v020_routes.py`.

- **2026-12-11, v0.21.0** - NovaCut-style editor, two window modes, public site and risk report.
  - **Window**: new `shortsforge/app/winmodes.py`. The Maximise button now fills the screen EXCEPT the Windows taskbar (it asks Windows for the monitor "work area"). A second button (and Window menu > "Borderless <-> normal title bar") switches the Windows title bar on and off while the app runs. The logic is tested with a fake window (`tests/test_v023_window.py`); the real Windows calls are untested here.
  - **Timeline**: new timelines start with the NovaCut rows V2 Overlay, T1 Titles, V1 (main), A1 Music, A2 SFX (Window menu > "Starter rows" switches back to one row). Empty starter rows take the right kind of clip by themselves; paste into a chosen row works for videos too. Rows have icons, roles and colours (video blue, overlay green, text orange, sound purple). `tracks.py` keeps the new row fields `kind`, `role`, `keep`, `seeded`.
  - **Look**: PROGRAM MONITOR header, footer with aspect / quality / fps and "All changes saved", Safe margins and centre guide (preview only), gradient Export button, inspector headings. The inspector is restyled, NOT yet split into the mockup's Video / Audio / Speed / Animation tabs (to do).
  - **Site and legal**: `site/` (home, privacy, terms, cookies, refunds, accessibility; no cookies, no trackers; `site/build_site.py` holds the details to fill in) and `LEGAL-RISK-REPORT.md`. Tests: `tests/test_v023_site.py`, `tests/test_v023_tracks.py`.
  - The dnd-kit text you attached is for React; ShortsForge is plain JavaScript, so it was not used (the app keeps its own drag code).
  - **Honest limits**: window buttons not tried on real Windows; the legal pages are templates with `[[placeholders]]` and need your details and a lawyer's read.

- **2026-12-12, v0.22.0** - Concat-style timeline, working preview tools, packs, tabs, legal pop-ups, versioned downloads.
  - **Downloads (Chrome "dangerous file")**: files are now `ShortsForge-v<version>-Setup.exe` / `-Windows.zip` with `SHA256SUMS.txt`; every build also makes a GitHub Release; the installer carries publisher/version info; signing runs only if the secrets `SIGN_PFX_BASE64` / `SIGN_PFX_PASSWORD` exist. `packaging/SIGNING.md` explains the honest cause (new unsigned file) and the real fix (a code-signing certificate, e.g. SignPath Foundation for open source). Not provable from the sandbox.
  - **Licence note**: the Concat repo you linked is AGPL-3.0. Its code was NOT copied (ShortsForge would have to become AGPL). Its behaviours were studied and written fresh. No Rust needed (the app is Python + JS).
  - **Timeline**: no pre-made rows (Window menu > Starter rows to turn them on). Drag a clip under the last row and a drop strip makes a new row; Add text/picture/overlay makes its own row. Copies/moves keep their sound. The panel grows with its rows (no inner scroll). Dragging no longer selects title text. When the main row is hidden the export stops at the last visible content (editor.py `hide_main`) and the timeline shows "Export ends here" without changing times.
  - **Preview**: the resize corners had NO styling (invisible), which is why pictures could only be moved. Fixed (CSS), clamped inside the frame, plus mouse wheel and two-finger pinch zoom. Double-click text in the preview (or on its timeline item) to type; Enter saves, Esc cancels. Dragging keeps the spot you grabbed. Remove background now shows a real cut-out in the preview for pictures (`/api/cutout`, cached in `_cutouts`). Every effect has a CSS look-alike in the preview.
  - **Panels**: no titles; small borderless icons at the END of each panel (hidden when panels are locked); the whole panel is outlined while dragging; tab strips fit themselves (normal / tight / icons only) via `autoFit`.
  - **Settings panel**: fixed borderless tabs (Transform, Compose, Video effects, Audio effects, Speed, Clip properties) and a last always-there "Whole video and export" tab (the default). Clicking a clip jumps to its first tab. No expanding or scrolling.
  - **Edit tools**: small Add picture / Video on top / Text / Music / Voice-over buttons that press the matching top-bar buttons.
  - **Export title**: empty title = random game title (`titlegen.export_title`).
  - **Dialogs / mic / legal**: browser confirm bars replaced by `SF.ask` (centred, borderless, 3D Yes/No). Folded command bar = floating 3D mic. Settings has small links (Privacy, Terms, Cookies, Refunds, Accessibility) opening a small pop-up (`/api/legal`, files in `static/legal/`).
  - **Teach**: (1) kill pictures as references plus a frame-by-frame scan (`teach_refs.py`) - advisory only, kill detection and the profile are NOT changed. (2) Effect packs (`packs.py`): paste a github.com link, the zip is fetched, only pictures/videos/sounds/fonts/colour tables are kept (code is never extracted or run), sorted by tab with the LICENSE shown; "Send to editor" adds pictures to Stickers, videos to Effects, sounds to Media. Fonts, .cube and Lottie are listed but not usable yet.
  - **Forge**: "make the library panel small / close / open / normal / upright" now works (router `panel` intent -> page `SF.panelAction`). Layout only; no code is rewritten (the safer alternative to self-editing).
  - **Tests**: `test_v024_release`, `test_v024_timeline`, `test_v024_packs`; browser mocks mock25-31.
  - **Honest limits**: Library looks/effects still change the main clips (not their own row; that needs export-engine work). Effect previews are CSS look-alikes. Window buttons, signing and the Chrome flag are untested on real Windows. Pack files need their own licence to allow reuse.

- **2026-12-13, v0.23.0** - Export crash fix, end-marker arrow, scroll/collapse/expand, Library clips on their own row, compact inspector with a centre guide, new panel chrome, draggable mic, centred tabs, own effect files, legal pages without personal data.
  - **Export crash (KeyError 'duration')**: `ingest.probe` assumed every file has a duration; a PNG used with "Remove background" has none. It now falls back to the stream duration or 0. Test: `PictureProbeTests`.
  - **End marker**: the yellow line stays, the words are gone. A small arrow in the ruler drags `line.end_at` (0 = automatic, follows the clips; double-click the arrow to go back to automatic). The export trims or pads (`tpad`/`apad`) to it. Tests: `test_end_at_shortens_and_lengthens`.
  - **Second output (9:16 etc.)**: the second preview now paints what the main one shows (visible tracks, pictures, text) with `paintSecond`; a hidden main row is no longer drawn. Export already used the same timeline for each output.
  - **Timeline**: scrollbar hidden; drag the empty space, wheel, touch swipe, or arrow keys after clicking the ruler scroll sideways. Ruler is named "Timeline". Clicking a row title selects all its clips (Ctrl/Shift+click adds rows). New Collapse / Expand buttons beside Fit: Collapse closes the gaps, Expand opens a 3 minute gap before each clip (5 minutes when more than 20 clips); one undo step each. The main row has no gaps, so it is skipped. Zoom bar is centred.
  - **Library**: a click now creates its OWN clip on an "Effects" row at the red line (3 seconds; drag the edges to change). It is stored as a text item with an empty text and an `fx` dict, so move/cut/copy/delete/undo work. The preview shows it (`fxPreview`). The export applies it only while it is on (`editor.fx_chain` / `fx_graph`: overlay with `enable=between(t,..)`). Transitions (fade, dissolve, slide...) are a dip to black/white in the middle of the clip: honest simplification. Items are small black-and-white pictures (`libicons.js`), no labels, name on hover. Text styles show "Aa" in their real style.
  - **Inspector**: tabs Transform, Compose, Video, Audio, Speed, Properties, Export; compact fields. A full-width guide line sits under the player; player and properties are above it (height 40vh), Library / tools / timelines below. The settings panel scrolls inside itself with a hidden scrollbar.
  - **Panels**: Size and Lay flat/Stand up removed. One floating bar (drag, Collapse/Expand, Close) sits just above the hovered panel, outside it. Collapse = a thin line with the titles; Expand restores your last size. All four borders of every panel resize it (off when panels are locked).
  - **Mic + arrow**: one unit; drag it anywhere; the opened bar grows from where the mic is. Voice/Forge code untouched.
  - **Other tabs**: headings, text and buttons centred; Your clips lists Projects first ("No projects" when empty); smaller buttons; dropdown arrows centred.
  - **Own files**: Teach > "Add my own" takes a .zip, picture, gif, video or sound from your PC (`packs.add_local`, same safe sorting; rule-based, not AI vision).
  - **Legal**: pages no longer need your name, email or address: they name the open-source project and point to the public GitHub issues page. Not legal advice; a lawyer should still read them if you start selling.
  - **Tests**: `tests/test_v025_timeline.py`; browser mocks mock32-36.
  - **Honest limits**: real Windows window buttons and code signing untested; effect previews are CSS look-alikes of the ffmpeg filters; transitions are dips, not true cross-fades; the "AI analysis" of uploads is rule-based.

- **2026-12-13, v0.24.0** - Follow-up: the "not done" items of v0.23.0.
  - **Effect length**: looks / filters / effects now last 2 minutes by default (shortened to the end of the video, never under 3 seconds); a transition clip is 3 seconds. Drag the edges to change.
  - **Real transitions**: a transition clip that covers a cut between two pieces now makes a REAL xfade there (dissolve, fade, slide, wipe, circle, pixelize, zoom) with a matching audio cross-fade; other cuts keep the global setting. The overlap shortens the result by the overlap (same as the global transition). A transition clip that covers no cut still dips to black/white. The live preview still shows the dip (the preview plays pieces one after another). Test: `RealCrossFadeTests`.
  - **Own files read by the picture AI**: `packs.analyse_items` asks the LOCAL picture AI (`assistant.looker`: built-in or a local Ollama only, nothing is sent over the internet) for a name and Library tab for each picture / gif / video frame (first 12 items). No picture AI = rule-based sorting as before; a failing AI never blocks the upload. Tests: `PictureAiPackTests`.
  - **Windows checks in the build**: `packaging/test_window.py` opens a real Windows window (tkinter) and drives the SAME `winmodes` code (big/normal, title bar on/off, minimise); a "Signing dry run" step signs a COPY of the exe with a throw-away certificate. Both are information-only (`continue-on-error`) and show up in the build log. They prove the commands work on Windows; real signing still needs your certificate (`packaging/SIGNING.md`).
  - **Still for a human**: a lawyer should read the legal pages before you sell anything; the real signing certificate.

*(Add a new line here every time something changes.)*

---

## Part 7. Prompt to resume with Claude

> I'm continuing the ShortsForge project (repo https://github.com/DHARMAdr/Video-Ai). Read PROJECT.md first.
> Then implement: **[phase / bug + error text]**. Keep the simple-English WHY / HOW / HOW TO IMPROVE comments,
> run the tests and add tests for new things, update PROJECT.md, push to main, run "Build Windows app", tell me
> when it is green and where to download it, and say honestly what was not tested.
