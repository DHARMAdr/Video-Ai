/* editor.js - the "Editor" screen: a timeline editor with layers, keyframes and shortcuts.
   WHY: you asked for editing that works like CapCut.
   HOW: the screen only keeps a "timeline" (plain data). Tracks:
          Video   - main pieces, one after another (drag to reorder, drag edges to trim)
          Overlay - pictures, stickers and videos on top
          Text    - words and captions
          Sound   - extra sounds
        The preview is an approximation made in the window; the PC renders the real file
        (shortsforge/editor.py). "Quick preview" shows the real result.
   The timeline shows film strips and sound waves (app/strips.py). Ctrl+click or Shift+click
   selects several items; [ and ] select everything left or right of the red line.
   Groups (Ctrl+G) choose several items as one. A compound clip (Alt+G) renders neighbouring
   pieces into one piece that can be broken apart again.
   HOW TO IMPROVE: show masks and removed backgrounds in the live preview. */
(() => {
  const SF = window.SF, $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)], esc = SF.esc;
  const video = $('#eVideo'), layers = $('#eLayers'), tracks = $('#eTracks'), scroller = $('#eScroll');
  const EMPTY = () => ({ aspect: '9:16', fit: 'crop', resolution: 1080, fps: 30, transition: { type: 'none', seconds: 0.5 }, segments: [], outputs: [], overlays: [], texts: [], audio: [], tracks: [], music: null, range: null });
  const SEG = { speed: 1, volume: 1, filter: 'none', effect: 'none', brightness: 0, contrast: 1, saturation: 1, clarity: 0, zoom: 1, pan_x: 0, pan_y: 0, rotate: 0, mirror: false, reverse: false, fade_in: 0, fade_out: 0, freeze: 0, disabled: false, keyframes: [], curve: '', bg: '', mask: null };
  const CSS = { 'black and white': 'grayscale(1)', warm: 'sepia(.25) saturate(1.2)', cool: 'hue-rotate(10deg) saturate(.95)', vivid: 'saturate(1.55) contrast(1.1)',
    cinematic: 'contrast(1.12) saturate(.92)', vintage: 'sepia(.45) contrast(.95)', faded: 'contrast(.85) saturate(.75) brightness(1.06)', sepia: 'sepia(1)', negative: 'invert(1)' };
  const BLEND_CSS = { screen: 'screen', add: 'plus-lighter', lighten: 'lighten', difference: 'difference', multiply: 'multiply', darken: 'darken', overlay: 'overlay', 'soft light': 'soft-light' };
  // Ready-made looks of our own: each is just a set of the normal settings.
  const LOOKS = { 'gaming punch': { filter: 'vivid', effect: 'zoom punch', contrast: 1.15 }, 'film night': { filter: 'cinematic', effect: 'vignette', brightness: -0.05 },
    'old tape': { filter: 'vintage', effect: 'vhs' }, 'dream': { filter: 'warm', effect: 'none', brightness: 0.06, contrast: 0.9 }, 'comic edge': { filter: 'vivid', effect: 'edge glow' }, 'plain': { filter: 'none', effect: 'none', brightness: 0, contrast: 1, saturation: 1 } };
  const TITLES = { 'big hook': { size: 130, color: '#ffe14d', style: 'outline', anim: 'pop', y: 0.18 }, 'subtitle': { size: 70, color: '#ffffff', style: 'box', anim: 'fade', y: 0.8 },
    'side note': { size: 60, color: '#7df9ff', style: 'plain', anim: 'slide left', y: 0.3 }, 'rising': { size: 100, color: '#ff5c8a', style: 'outline', anim: 'slide up', y: 0.65 },
    'neon': { size: 90, color: '#39ff14', style: 'outline', anim: 'pop', y: 0.5 }, 'caption box': { size: 56, color: '#ffffff', style: 'box', anim: 'fade', y: 0.88 },
    'gold title': { size: 120, color: '#ffd700', style: 'outline', anim: 'fade', y: 0.4 }, 'small tag': { size: 40, color: '#ffffff', style: 'box', anim: 'none', y: 0.08 },
    'red alert': { size: 110, color: '#ff2d2d', style: 'outline', anim: 'pop', y: 0.25 }, 'soft white': { size: 80, color: '#f5f5f5', style: 'plain', anim: 'fade', y: 0.55 } };
  const LIST = { v: 'segments', o: 'overlays', t: 'texts', a: 'audio' };
  const FRAME = 1 / 30;
  let line = EMPTY(), sel = null, undo = [], redo = [], choices = null, saveTimer = 0;
  let extra = new Set();                    // other selected items (Ctrl+click), besides "sel"
  const strips = new Map();                 // film strips and waves already fetched
  let now = 0, playing = false, last = 0, pps = 40, snap = true, mode = 'select', clipboard = null, showingResult = false;
  const media = new Map();                  // preview elements of overlays and sounds

  const round = n => Math.round(n * 100) / 100;
  const name = p => String(p).split(/[\\/]/).pop();
  const fileUrl = p => '/api/video?path=' + encodeURIComponent(p) + '&t=' + encodeURIComponent(SF.token);
  const lenOf = s => s.freeze ? s.freeze : s.curve ? (s.end - s.start) * ((choices && choices.curves[s.curve]) || 1) : (s.end - s.start) / s.speed;
  const fade = () => line.transition.type === 'none' ? 0 : line.transition.seconds;
  // Where each main piece starts on the timeline.
  function layout() {
    let t = 0;
    return line.segments.map(s => { const o = { s, at: t, len: lenOf(s) }; if (!s.disabled) t += o.len - fade(); return o; });
  }
  const mainLength = () => { const used = layout().filter(o => !o.s.disabled); return used.length ? used[used.length - 1].at + used[used.length - 1].len : 0; };
  const span = (kind, item) => kind === 'v' ? (() => { const o = layout().find(x => x.s === item); return [o.at, o.at + o.len]; })() : [item.start, item.end];
  const current = () => sel && line[LIST[sel.k]][sel.i];
  const everyItem = () => ['v', 'o', 't', 'a'].flatMap(k => line[LIST[k]].map((item, i) => ({ k, i, item })));
  const chosen = () => {
    const picked = everyItem().filter(x => x.item === current() || extra.has(x.item));
    const groups = new Set(picked.map(x => x.item.group).filter(Boolean));
    return groups.size ? everyItem().filter(x => picked.some(p => p.item === x.item) || groups.has(x.item.group)) : picked;
  };
  const withGroup = item => item.group ? everyItem().filter(x => x.item.group === item.group).forEach(x => extra.add(x.item)) : null;

  // ---- tracks (v0.19) ----------------------------------------------------------------------
  // One timeline = many rows ("tracks"), like CapCut. line.tracks is the list of rows from top to bottom:
  //   { id, name, locked, hidden, muted, volume, layer }
  // "main" is the first video row (the pieces joined one after another). Any other row can hold ANY mix of
  // overlays (pictures, videos, stickers), texts and sounds: every such item has item.track = the row id.
  // "layer" decides which row is drawn on top of which in the result. It is separate from the ORDER of the
  // rows on screen, so a row can sit low on screen and still cover the others.
  // To improve: let the main row be hidden too; drag rows to reorder them (today: menu, Move up / down).
  const KIND_DEFAULT = { o: 'ov', t: 'tx', a: 'snd' };
  const trackBase = (id, name, layer) => ({ id, name, layer, locked: false, hidden: false, muted: false, volume: 1 });
  let activeTrack = 'main';                   // new things are added to this row
  let frameMode = false;                      // frame by frame mode (see setFrameMode)
  const trk = id => (line.tracks || []).find(t => t.id === id);
  const trkOf = (k, item) => k === 'v' ? trk('main') : (trk(item && item.track) || trk(KIND_DEFAULT[k]));
  const lockedItem = (k, item) => !!(trkOf(k, item) || {}).locked;
  // v0.20: a new timeline starts with ONE row only (the main video, named after the video). Rows for pictures,
  // texts, sounds and extra videos appear by themselves the moment you add one (see dest below), and empty
  // rows that were only the old pre-made V2 / T1 / A1 are removed. Rows you made yourself stay.
  const AUTO_ROWS = { tx: 'T1', ov: 'V2', snd: 'A1' };
  const STARTERS = [{ id: 'ov', name: 'V2', kind: 'v', role: 'Overlay' }, { id: 'tx', name: 'T1', kind: 't', role: 'Titles' }, { id: 'snd', name: 'A1', kind: 'a', role: 'Music' }, { id: 'sfx', name: 'A2', kind: 'a', role: 'SFX' }];
  const starterRows = () => {   // v0.24: OFF by default. Rows are made when you drag a clip below, or add a picture, text, sound or effect.
    try { return localStorage.getItem('sf-starter') === 'set'; } catch (e) { return true; } };   // Window menu: Starter rows
  const END = 14400;                          // 'until the video ends' marker and the longest timeline (4 hours); same as the server
  const MAX_TRACKS = 200;                     // "no limit": 200 rows is far more than a screen can show
  function ensureTracks() {                   // runs on every draw: older drafts and new timelines get their rows here
    if (!Array.isArray(line.tracks)) line.tracks = [];
    if (!trk('main')) line.tracks.push(trackBase('main', 'V1', 0));
    const used = new Set(['t', 'o', 'a'].flatMap(k => line[LIST[k]].map(x => x.track)));
    line.tracks = line.tracks.filter(t => t.keep || !(AUTO_ROWS[t.id] === t.name && !used.has(t.id) && t.id !== activeTrack));   // old empty pre-made rows go
    line.tracks.forEach((t, n) => {
      t.name = String(t.name || t.id).slice(0, 40); t.layer = Number.isFinite(+t.layer) ? +t.layer : n;
      t.volume = Number.isFinite(+t.volume) ? +t.volume : 1; t.locked = !!t.locked; t.hidden = !!t.hidden; t.muted = !!t.muted;
    });
    const main0 = trk('main');                 // v0.23: a new timeline gets the NovaCut starter rows once (setting: Window > Starter rows)
    if (!main0.seeded) {
      main0.seeded = true; main0.role = 'Main video'; main0.kind = 'v';
      if (!line.overlays.length && !line.texts.length && !line.audio.length && line.tracks.length === 1 && starterRows()) {
        const rows = STARTERS.map((r, n) => Object.assign(trackBase(r.id, r.name, n < 2 ? 2 + n : 1), { kind: r.kind, role: r.role, keep: true }));
        line.tracks = [rows[0], rows[1], main0, rows[2], rows[3]];        // V2, T1, V1 (main), A1, A2 - like the NovaCut timeline
      }
    }
    const main = trk('main');                  // the main row carries the video's own name until you rename it
    if ((main.name === 'V1' || main.auto) && line.segments.length) { main.name = name(line.segments[0].source).replace(/\.[^.]+$/, '').slice(0, 40) || 'V1'; main.auto = true; }
    for (const k of ['t', 'o', 'a']) for (const item of line[LIST[k]]) {
      if (trk(item.track)) continue;
      const id = KIND_DEFAULT[k];              // an old draft whose row is missing: bring the usual row back
      if (!trk(id)) {
        const m = line.tracks.findIndex(t => t.id === 'main');
        line.tracks.splice(k === 't' ? 0 : k === 'o' ? Math.max(0, m) : line.tracks.length, 0, trackBase(id, AUTO_ROWS[id], k === 't' ? 3 : k === 'o' ? 2 : 1));
      }
      item.track = id;
    }
    if (!trk(activeTrack)) activeTrack = 'main';
  }
  // What kind of things does a row hold? 'a' sounds, 't' texts, 'v' pictures / videos, '' empty (takes anything).
  function rowKind(T) {
    const kinds = new Set();
    for (const k of ['t', 'o', 'a']) line[LIST[k]].forEach(x => { if (x.track === T.id) kinds.add(k === 'o' ? 'v' : k); });
    return kinds.size === 1 ? [...kinds][0] : kinds.size ? 'mixed' : '';
  }
  const spanOf = (k, x) => [x.start, k === 'a' && x.end >= END ? Math.max(total(), x.start + 1) : x.end];
  function rowFree(T, a, b) {                  // true when nothing on this row overlaps a..b
    return ['t', 'o', 'a'].every(k => line[LIST[k]].every(x => { if (x.track !== T.id) return true; const [p, q] = spanOf(k, x); return q <= a + 0.001 || p >= b - 0.001; }));
  }
  // The row a NEW item goes to (v0.20):
  //   1. the row you chose (click its name) if it is free for that time,
  //   2. else a row of the same kind that is free at that time (so pictures one after another share a row),
  //   3. else a brand-new row: sounds go BELOW the main video, everything else ABOVE it (newest on top).
  function dest(k, at = now, len = 3) {
    const want = k === 'o' ? 'v' : k, b = at + len;
    const T = trk(activeTrack);
    if (T && T.id !== 'main' && !T.locked && ['', want].includes(rowKind(T)) && rowFree(T, at, b)) return T.id;
    const same = line.tracks.find(t => t.id !== 'main' && !t.locked && (rowKind(t) === want || (rowKind(t) === '' && t.kind === want)) && rowFree(t, at, b));
    if (same) return same.id;
    return newTrack(want === 'v' ? 'v' : want).id;
  }

  // ---- history and saving ------------------------------------------------------------------
  function remember() { undo.push(JSON.stringify(line)); if (undo.length > 100) undo.shift(); redo = []; }
  function changed() {
    clearTimeout(saveTimer);
    const sv = $('#eMSave'); if (sv) sv.textContent = 'Saving...';
    saveTimer = setTimeout(() => SF.api('/api/editor', { action: 'save', timeline: line }).then(() => { if (sv) sv.textContent = 'All changes saved'; }).catch(() => { if (sv) sv.textContent = 'Could not save'; }), 600);
    if (showingResult) { showingResult = false; video.dataset.path = ''; }
    if (sel && !current()) sel = null;
    now = Math.min(now, mainLength());
    draw(); seek(now);
  }
  function step(from, to) {
    if (!from.length) return SF.toast('Nothing more to ' + (from === undo ? 'undo.' : 'redo.'));
    to.push(JSON.stringify(line)); line = JSON.parse(from.pop()); sel = null; extra.clear(); changed();
  }
  const edit = fn => { remember(); fn(); changed(); };

  // ---- preview -------------------------------------------------------------------------------
  // ---- v0.24: quick CSS look-alikes of the export effects, so the preview matches what you will get ----
  // WHY: the export uses ffmpeg; the preview cannot run ffmpeg every frame, so each effect has a cheap stand-in.
  // HOW: effectLook(name, seconds into the piece) gives a CSS filter plus a small move/zoom/turn for that moment.
  // HOW TO IMPROVE: draw glitch / pixelate on a canvas for a closer match.
  function effectLook(name, t) {
    const o = { filter: '', zoom: 1, rotate: 0, dx: 0, dy: 0 };
    switch (name) {
      case 'blur': o.filter = 'blur(4px)'; break;
      case 'sharpen': o.filter = 'contrast(1.25) saturate(1.1)'; break;
      case 'shake': o.dx = Math.sin(t * 47) * 5; o.dy = Math.cos(t * 53) * 5; o.zoom = 1.04; break;
      case 'zoom in': o.zoom = 1 + Math.min(0.25, t * 0.05); break;
      case 'zoom out': o.zoom = 1.25 - Math.min(0.25, t * 0.05); break;
      case 'zoom punch': o.zoom = 1 + 0.12 * Math.max(0, 1 - (t % 1) * 4); break;
      case 'pulse': o.zoom = 1 + 0.05 * Math.sin(t * 8); break;
      case 'spin in': o.rotate = Math.max(0, 1 - t * 2) * 90; o.zoom = Math.min(1, 0.4 + t * 1.2); break;
      case 'glitch': if (Math.sin(t * 31) > 0.7) { o.filter = 'hue-rotate(90deg) saturate(2)'; o.dx = Math.sin(t * 90) * 10; } break;
      case 'vhs': o.filter = 'saturate(1.4) contrast(1.1) blur(0.6px)'; o.dx = Math.sin(t * 20) * 1.5; break;
      case 'flash': o.filter = `brightness(${1 + 0.8 * Math.max(0, 1 - (t % 2) * 3)})`; break;
      case 'pixelate': o.filter = 'contrast(1.2) saturate(1.2)'; break;
      case 'edge glow': o.filter = 'contrast(1.3) brightness(1.1) drop-shadow(0 0 6px #fff)'; break;
      case 'mirror split': o.zoom = 1.0; break;
    }
    return o;
  }
  // A soft dark rim (vignette), film grain or scan lines over the preview. One reusable element.
  function paintVignette(kind) {
    let v = document.getElementById('eFxOver');
    if (!v) { v = document.createElement('div'); v.id = 'eFxOver'; v.style.cssText = 'position:absolute;inset:0;pointer-events:none;z-index:5'; layers.parentNode.insertBefore(v, layers); }
    v.style.background = kind === 'vignette' ? 'radial-gradient(ellipse at center, transparent 55%, rgba(0,0,0,.65) 100%)'
      : kind === 'film grain' ? 'repeating-radial-gradient(circle at 17% 32%, rgba(255,255,255,.07) 0 1px, transparent 1px 3px)'
      : kind === 'vhs' ? 'repeating-linear-gradient(0deg, rgba(0,0,0,.18) 0 1px, transparent 1px 3px)' : 'none';
  }
  const activeAt = t => { const all = layout().filter(o => !o.s.disabled); return all.filter(o => t >= o.at - 0.001).pop() || all[0]; };
  // player extras: speed of the whole preview, volume / mute (applied on top of each clip's own volume)
  let speed = 1, vol = 1, muted = false;
  function seek(t) {
    now = Math.max(0, Math.min(t, mainLength()));
    if (!showingResult) {
      const o = activeAt(now);
      if (!o) { video.removeAttribute('src'); video.load(); video.dataset.path = ''; }
      else {
        const s = o.s, into = Math.min(o.len, Math.max(0, now - o.at));
        const rate = s.curve ? (s.end - s.start) / o.len : s.speed;        // curve: average speed
        const want = s.freeze ? s.start : s.reverse ? s.end - into * rate : s.start + into * rate;
        if (video.dataset.path !== s.source) {
          video.dataset.path = s.source; video.src = fileUrl(s.source);
          video.addEventListener('loadedmetadata', () => { video.currentTime = want; }, { once: true });
        } else if (!playing || s.freeze || s.reverse || Math.abs(video.currentTime - want) > 0.3) video.currentTime = want;
        const k = valueAt(s, into, { zoom: s.zoom, pan_x: s.pan_x, pan_y: s.pan_y });
        const fx = effectLook(s.effect, into);                         // v0.24: every effect now shows in the preview, not only after export
        const fp = fxPreview(now);                                     // v0.25: Library clips on their own rows
        video.style.filter = `${CSS[s.filter] || ''} brightness(${1 + s.brightness}) contrast(${s.contrast}) saturate(${s.saturation}) ${fx.filter} ${fp.filter}`;
        video.style.transform = `scale(${(s.mirror ? -1 : 1) * k.zoom * fx.zoom * fp.zoom}, ${k.zoom * fx.zoom * fp.zoom}) rotate(${s.rotate + fx.rotate + fp.rotate}deg) translate(${fx.dx + fp.dx}px, ${fx.dy + fp.dy}px)`;
        paintVignette(s.effect === 'vignette' || s.effect === 'film grain' || s.effect === 'vhs' ? s.effect : '');
        video.style.objectFit = line.fit === 'crop' ? 'cover' : 'contain';
        video.style.objectPosition = `${50 + 50 * k.pan_x}% ${50 + 50 * k.pan_y}%`;
        video.playbackRate = Math.min(16, Math.max(0.1, (s.curve ? (s.end - s.start) / o.len : s.speed) * speed));
        const M = trk('main') || {}; video.volume = Math.min(1, s.volume * (M.volume === undefined ? 1 : M.volume)) * vol; video.muted = muted || !!M.muted;
        if (playing && !s.freeze && !s.reverse) video.play().catch(() => {}); else video.pause();
      }
    }
    drawLayers(); drawHead();
  }
  function valueAt(item, t, base) {            // keyframes: slide between the saved values
    const keys = item.keyframes || [];
    if (!keys.length) return base;
    if (t <= keys[0].t) return keys[0];
    for (let i = 1; i < keys.length; i++) if (t <= keys[i].t) {
      const a = keys[i - 1], b = keys[i], f = (t - a.t) / Math.max(0.001, b.t - a.t), out = {};
      for (const k in base) out[k] = a[k] + (b[k] - a[k]) * f;
      return out;
    }
    return keys[keys.length - 1];
  }
  function tick(time) {
    if (!playing) return;
    now += (time - last) / 1000 * (showingResult ? 1 : speed); last = time;
    if (showingResult) now = video.currentTime;
    const end = showingResult ? (video.duration || 0) : mainLength();
    if (now >= end - 0.01) { now = end; play(false); } else if (!showingResult) seek(now); else drawHead();
    if (playing) requestAnimationFrame(tick);
  }
  function play(on = !playing) {
    playing = on && (mainLength() > 0 || showingResult);
    $('#ePlay').innerHTML = SF.icons.svg(playing ? 'pause' : 'play'); $('#ePlay').setAttribute('aria-label', playing ? 'Pause' : 'Play');
    if (playing) {
      if (now >= mainLength() - 0.05) now = 0;
      last = performance.now(); requestAnimationFrame(tick);
      if (showingResult) { video.playbackRate = speed; video.volume = vol; video.muted = muted; video.play().catch(() => {}); }
    } else { video.pause(); media.forEach(el => el.pause && el.pause()); }
    if (!showingResult) seek(now);
  }
  const STICKER = { arrow: '<path d="M5 38h53V18l37 32-37 32V62H5z"/>', circle: '<circle cx="50" cy="50" r="42" fill="none" stroke-width="9"/>', box: '<path d="M8 8h84v84H8z" fill="none" stroke-width="9"/>', star: '<path d="M50 3l12 33h36L69 57l11 36-30-21-30 21 11-36L2 36h36z"/>', cross: '<path d="M10 10l80 80M90 10L10 90" fill="none" stroke-width="10"/>' };
  function element(key, make) { if (!media.has(key)) media.set(key, make()); return media.get(key); }
  function drawLayers() {
    const shown = [];
    const mainHidden = !!(trk('main') || {}).hidden && !showingResult;          // a hidden main row: its picture and sound are not shown
    video.style.opacity = mainHidden ? '0' : '';
    if (mainHidden) video.muted = true; else if (video.dataset.wasHidden) video.muted = muted;
    video.dataset.wasHidden = mainHidden ? '1' : '';
    if (!showingResult) {
      line.overlays.forEach((o, i) => {
        if (now < o.start || now > o.end) return;
        const T = trkOf('o', o) || {};
        if (T.hidden) return;                                       // a hidden track is not shown (or exported)
        const el = element(o.kind + o.source + i + o.color + (o.remove_bg ? 'cut' : ''), () => {
          if (o.kind === 'sticker') { const d = document.createElement('div'); if (String(o.source).startsWith('emoji:')) { d.innerHTML = `<div style="font-size:${Math.max(20, Math.round(Math.min(video.clientWidth, video.clientHeight) * (o.scale || 0.25) * 0.9))}px;line-height:1;text-align:center">${esc(o.source.slice(6))}</div>`; } else d.innerHTML = `<svg viewBox="0 0 100 100" width="100%" style="display:block;fill:#${esc(o.color)};stroke:#${esc(o.color)}">${STICKER[o.source] || ''}</svg>`; return d; }
          const m = document.createElement(o.kind === 'image' ? 'img' : 'video'); m.src = (o.kind === 'image' && o.remove_bg) ? '/api/cutout?path=' + encodeURIComponent(o.source) + '&t=' + encodeURIComponent(SF.token) : fileUrl(o.source); if (o.kind === 'video') m.playsInline = true; return m;
        });
        const k = valueAt(o, now - o.start, { x: o.x, y: o.y, scale: o.scale });
        Object.assign(el.style, { left: k.x * 100 + '%', top: k.y * 100 + '%', width: k.scale * 100 + '%', opacity: o.opacity, mixBlendMode: BLEND_CSS[o.blend] || 'normal', transform: `translate(-50%,-50%) rotate(${o.rotate}deg) scaleX(${o.mirror ? -1 : 1})`,
          filter: `brightness(${1 + (o.brightness || 0)}) contrast(${o.contrast === undefined ? 1 : o.contrast}) saturate(${o.saturation === undefined ? 1 : o.saturation})`,
          zIndex: String(10 + Math.round((T.layer || 0) * 10)) });                 // the track's layer decides who covers whom
        if (o.kind === 'video') {
          const want = o.src_start + now - o.start;
          if (Math.abs(el.currentTime - want) > 0.3) el.currentTime = want;
          el.muted = !o.volume || muted || !!T.muted; el.volume = Math.min(1, o.volume * (T.volume === undefined ? 1 : T.volume)) * vol;
          if (playing) el.play().catch(() => {}); else el.pause();
        }
        el.dataset.k = 'o'; el.dataset.i = i; shown.push(el);
      });
      line.texts.forEach((t, i) => {
        if (t.fx || now < t.start || now > t.end) return;
        if ((trkOf('t', t) || {}).hidden) return;
        const el = element('text' + i, () => document.createElement('div'));
        el.className = 'etext'; if (el.contentEditable !== 'true') el.textContent = t.text;
        Object.assign(el.style, { left: t.x * 100 + '%', top: t.y * 100 + '%', color: t.color, fontSize: t.size / 19.2 + 'cqh', transform: `translate(-50%,-50%) rotate(${t.rotate || 0}deg) scaleX(${t.mirror ? -1 : 1})`, background: t.style === 'box' ? 'rgba(0,0,0,.7)' : 'transparent', zIndex: '1000' });
        el.dataset.k = 't'; el.dataset.i = i; shown.push(el);
      });
    }
    shown.forEach(el => el.classList.toggle('sel', !!sel && sel.k === el.dataset.k && sel.i === +el.dataset.i));
    [...layers.children].forEach(el => { if (!shown.includes(el)) { el.pause && el.pause(); el.remove(); } });
    shown.forEach(el => { if (el.parentNode !== layers) layers.appendChild(el); });
    drawHandles();
    line.audio.forEach((a, i) => {
      const el = element('audio' + a.path + i, () => new Audio(fileUrl(a.path)));
      const T = trkOf('a', a) || {};
      const on = playing && !showingResult && now >= a.start && now <= a.end && !T.hidden;
      if (!on) return el.pause();
      const want = a.src_start + now - a.start;
      if (Math.abs(el.currentTime - want) > 0.4) el.currentTime = want;
      el.volume = Math.min(1, a.volume * (T.volume === undefined ? 1 : T.volume)) * vol; el.muted = muted || !!T.muted; el.play().catch(() => {});
    });
  }
  // drag text and overlays on the picture
  layers.addEventListener('pointerdown', e => {
    const el = e.target.closest('[data-k]'); if (!el) return;
    if (el.contentEditable === 'true') return;                       // typing inside the text: do not drag it
    sel = { k: el.dataset.k, i: +el.dataset.i }; draw();
    const item = current(), box = layers.getBoundingClientRect();
    if (item && lockedItem(sel.k, item)) return SF.toast('This track is locked. Click its lock to unlock it.');
    let moved = false;
    const grab = item ? { x: item.x - (e.clientX - box.left) / box.width, y: item.y - (e.clientY - box.top) / box.height } : { x: 0, y: 0 };   // keep the spot you grabbed (no jump to the centre)
    const move = ev => {
      if (!moved) { remember(); moved = true; }
      item.x = round(Math.min(1, Math.max(0, (ev.clientX - box.left) / box.width + grab.x)));
      item.y = round(Math.min(1, Math.max(0, (ev.clientY - box.top) / box.height + grab.y)));
      const k = (item.keyframes || []).find(k => Math.abs(k.t - (now - item.start)) < 0.05);
      if (k) { k.x = item.x; k.y = item.y; }
      drawLayers();
    };
    const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); if (moved) changed(); };
    addEventListener('pointermove', move); addEventListener('pointerup', up);
  });

  // ---- timeline ------------------------------------------------------------------------------
  // A sound with end 600 means "until the video ends", so it does not make the timeline longer.
  const total = () => Math.max(mainLength(), ...['o', 't', 'a'].flatMap(k => line[LIST[k]].map(x => x.end < END ? x.end : x.start + 1)), 0);
  function strip(path, kind) {              // null until it has arrived, then draw again
    const key = kind + path;
    if (!strips.has(key)) {
      strips.set(key, null);
      SF.api(`/api/strip?kind=${kind}&path=${encodeURIComponent(path)}`)
        .then(got => { strips.set(key, got); draw(); }).catch(() => {});
    }
    return strips.get(key);
  }
  function film(s, width) {                 // small frames inside a video piece
    const got = strip(s.source, 'film');
    if (!got) return '';
    let html = '';
    for (let x = 0; x < Math.min(width, 6000); x += 50) {
      const t = s.freeze ? s.start : s.start + (x + 25) / pps * s.speed;
      const frame = Math.max(0, Math.min(got.count - 1, Math.floor(t / got.duration * got.count)));
      html += `<span style="left:${x}px;background-position:${-frame * 50}px 0"></span>`;
    }
    return `<b class="film" style="--film:url(${got.image});--filmw:${got.count * 50}px">${html}</b>`;
  }
  function wave(a, width) {                 // the loudness shape behind a sound
    const got = strip(a.path, 'wave');
    if (!got) return '';
    return `<b class="film" style="width:${width}px;background:url(${got.image}) ${-a.src_start * pps}px 0 / ${got.duration * pps}px 100% no-repeat"></b>`;
  }
  function bar(k, i, a, b, label, cls = '', row = 0) {
    const item = line[LIST[k]][i], width = Math.max(18, (b - a) * pps);
    const on = (sel && sel.k === k && sel.i === i) || extra.has(item);
    const inside = k === 'v' ? film(item, width) : k === 'a' ? wave(item, width) : '';
    return `<div class="item${on ? ' sel' : ''}${cls}${lockedItem(k, item) ? ' lock' : ''}" data-k="${k}" data-i="${i}" tabindex="0" style="left:${a * pps}px;width:${width}px;top:${3 + row * 30}px" title="${esc(label)}">${inside}<i class="l"></i>${esc(label)}<i class="r"></i></div>`;
  }
  // Everything that sits on one track (texts, overlays and sounds mixed). Items that overlap in time get their
  // own sub-row, so none of them hides another.
  function laneItems(T) {
    const list = [];
    for (const k of ['t', 'o', 'a']) line[LIST[k]].forEach((item, i) => { if (item.track === T.id) list.push({ k, i, item }); });
    list.sort((p, q) => p.item.start - q.item.start);
    const until = x => x.k === 'a' ? Math.min(x.item.end, Math.max(total(), x.item.start + 1)) : x.item.end;
    const label = x => x.k === 't' ? (x.item.fx ? x.item.fx.label : x.item.text) : x.k === 'o' ? (x.item.kind === 'sticker' ? x.item.source : name(x.item.source)) : name(x.item.path);
    const ends = [];
    const html = list.map(x => {
      let row = ends.findIndex(end => end <= x.item.start + 0.001);
      if (row < 0) row = ends.length;
      ends[row] = until(x);
      return bar(x.k, x.i, x.item.start, until(x), label(x), '', row);
    }).join('');
    return { html, rows: ends.length };
  }
  const ic = n => SF.icons.svg(n);
  const kindOf = T => T.id === 'main' ? 'v' : (({ v: 'v', t: 't', a: 'a', mixed: 'v' })[rowKind(T)] || T.kind || 'v');   // icon and colour of a row
  function headHtml(T, h) {
    const main = T.id === 'main', nm = esc(T.name);
    return `<div class="thead${T.hidden ? ' off' : ''}" data-tr="${esc(T.id)}" aria-current="${activeTrack === T.id}" style="height:${h}px" title="${nm}: click to choose this row (new things are added to the chosen row). Double-click the name to rename.">` +
      `<span class="hgrip" title="Drag up or down to change the order of the rows" aria-hidden="true">${ic('grip-vertical')}</span><span class="tico k-${kindOf(T)}" aria-hidden="true">${ic({ v: 'film', t: 'type', a: 'music' }[kindOf(T)] || 'film')}</span><span class="tn">${nm}${T.role && !main ? `<small>${esc(T.role)}</small>` : ''}</span>` +
      `<button type="button" data-ta="lock" aria-pressed="${T.locked}" aria-label="Lock ${nm}" title="${T.locked ? 'Unlock this track' : 'Lock this track: nothing on it can be moved or cut'}">${ic(T.locked ? 'lock' : 'lock-open')}</button>` +
      (`<button type="button" data-ta="hide" aria-pressed="${T.hidden}" aria-label="Hide ${nm}" title="${T.hidden ? 'Show this track again' : 'Hide this track (it is also left out of the result)'}">${ic(T.hidden ? 'eye-off' : 'eye')}</button>`) +
      `<button type="button" data-ta="mute" aria-pressed="${T.muted}" aria-label="Mute ${nm}" title="${T.muted ? 'Unmute this track' : 'Mute this track'}">${ic(T.muted ? 'volume-x' : 'volume-2')}</button>` +
      `<button type="button" data-ta="menu" aria-label="More for ${nm}" title="Rename, move, volume, delete">${ic('ellipsis')}</button></div>`;
  }
  { const on = $('#eSafeOn'); if (on) on.addEventListener('change', () => { $('#eStage').dataset.safe = on.checked ? '1' : ''; }); }   // safe margins guide (preview only, never exported)
  // When the main row is hidden, the result ends where the last VISIBLE picture, text or sound ends (not at the end of the hidden video).
  function contentEnd() {
    const m = line.tracks.find(t => t.id === 'main'); if (!m || !m.hidden) return null;
    const seen = k => line[LIST[k]].filter(x => { const T = trk(x.track || ''); return !(T && T.hidden); });
    const ends = [...seen('o'), ...seen('t')].map(x => x.end).concat(seen('a').filter(x => x.end < END).map(x => x.end));
    return ends.length ? Math.max(...ends) : null;
  }
  function draw() {
    const width = Math.max(scroller.clientWidth - 2, (total() + 5) * pps);
    const every = [0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600].find(s => s * pps >= 60) || 7200;
    let ruler = '';
    for (let t = 0; t * pps < width; t += every) ruler += `<span style="left:${t * pps}px">${SF.tc(t)}</span>`;
    const mark = line.range ? `<div class="mark" style="left:${line.range.in * pps}px;width:${Math.max(0, line.range.out - line.range.in) * pps}px"></div>` : '';
    ensureTracks();
    tracks.style.width = width + 'px';
    const rows = [], heads = [];
    line.tracks.forEach(T => {
      let html, n = 1;
      if (T.id === 'main') html = layout().map((o, i) => bar('v', i, o.at, o.at + o.len, (o.s.freeze ? '❄ ' : '') + name(o.s.source), o.s.disabled ? ' off' : '')).join('');
      else { const r = laneItems(T); html = r.html; n = r.rows; }
      const h = Math.max(1, n) * 30 + 4;
      rows.push(`<div class="track k-${kindOf(T)}${T.locked ? ' locked' : ''}${T.hidden ? ' hid' : ''}" data-tr="${esc(T.id)}" style="height:${h}px">${html}</div>`);
      heads.push(headHtml(T, h));
    });
    const zone = '<div class="track newzone" data-tr="__new__" style="height:34px"><span>Drop here to make a new row</span></div>';
    // v0.25: the end marker. The yellow line stays; the words are gone. A small arrow in the ruler can be dragged to
    // make the result longer (empty space is added) or shorter. line.end_at = 0 means "automatic" (follow the content).
    const cEnd = contentEnd(), autoEnd = cEnd === null ? total() : cEnd, endAt = line.end_at > 0 ? line.end_at : autoEnd;
    const endMark = endAt > 0 ? `<div class="endmark${line.end_at > 0 ? ' manual' : ''}" style="left:${endAt * pps}px"><b class="endarrow" title="Drag left or right to shorten or lengthen the result. Double-click to follow the clips again."></b></div>` : '';
    tracks.innerHTML = `<div class="ruler"><em class="rlabel">Timeline</em>${ruler}</div>${mark}${endMark}` + rows.join('') + zone + '<div class="playhead"></div>';
    $('#eHeads').innerHTML = '<div class="thspace"></div>' + heads.join('') + '<div class="thead newzone" style="height:34px" aria-hidden="true"></div>';
    { const set = (id, t) => { const el = $(id); if (el) el.textContent = t; };
      set('#eMInfo', `${line.aspect} · ${line.resolution || 1080}p · ${line.fps || 30} fps`); }
    $('#eTotal').textContent = line.segments.length ? `${round(mainLength())} s` : 'The timeline is empty. Add a video.';
    $('#eAspect').value = line.aspect; $('#eFit').value = line.fit; $('#eBar').value = line.bar_color || 'black'; $('#eBarBox').hidden = line.fit !== 'bars'; $('#eTrans').value = line.transition.type; $('#eTransSec').value = line.transition.seconds;
    $('#eRes').value = line.resolution; $('#eFps').value = line.fps;
    $('#eMusicName').textContent = line.music ? name(line.music.path) : 'No music';
    $('#eMusicVol').value = line.music ? line.music.volume : 0.35;
    stageShape();
    inspector(); drawHead(); drawLayers(); drawOutputs(); paintZoom();
  }
  // The preview frame follows the chosen output shape. Before, only names like "9:16" were understood, so
  // "original" and typed sizes such as 1280x720 silently kept the tall phone frame.
  // "original" = the shape of the video in the timeline (read from the loaded video, 16:9 until it is known).
  function ratioOf(aspect) {
    const dims = /^(\d+)x(\d+)$/i.exec(aspect), pair = /^(\d+):(\d+)$/.exec(aspect);
    if (dims) return +dims[1] / +dims[2];
    if (pair) return +pair[1] / +pair[2];
    return video.videoWidth && video.videoHeight ? video.videoWidth / video.videoHeight : 16 / 9;
  }
  function stageShape() {
    const r = Math.max(0.2, Math.min(5, ratioOf(line.aspect)));
    const st = $('#eStage');
    st.style.setProperty('--ar', String(r));
    // a wide picture must not use the tall frame's height; this keeps the frame inside the same box
    st.dataset.shape = r >= 1 ? 'wide' : 'tall';
    // preview of "whole picture" fits: show all of the picture with the chosen bar colour (blur is approximated)
    st.dataset.fit = line.fit;
    const COL = { black: '#000', darkgray: '#2a2a2a', gray: '#808080', white: '#fff' };
    st.style.setProperty('--bars', line.fit === 'bars' ? (COL[line.bar_color] || '#000') : '#05080a');
  }
  video.addEventListener('loadedmetadata', () => { if (line.aspect === 'original') stageShape(); });
  function drawHead() {
    const head = tracks.querySelector('.playhead');
    if (head) head.style.left = now * pps + 'px';
    const total = showingResult ? video.duration || 0 : mainLength();
    $('#eTime').textContent = SF.tc(now) + ' / ' + SF.tc(total);
    if (document.activeElement !== $('#eSeek')) $('#eSeek').value = total ? Math.round(1000 * now / total) : 0;
    if (frameMode) {                                   // frame by frame: show which frame this is
      const n = Math.round(now / frameLen());
      $('#eFrameNo').textContent = 'Frame ' + n + '  ' + SF.tc(now); $('#eFNo').textContent = 'Frame ' + n;
    }
  }
  function snapTo(t, skip) {
    if (!snap && !magnet) return t;
    const points = [0, now, ...layout().flatMap(o => o.s === skip ? [] : [o.at, o.at + o.len]), ...['o', 't', 'a'].flatMap(k => line[LIST[k]].flatMap(x => x === skip ? [] : [x.start, x.end]))];
    const near = points.reduce((a, b) => Math.abs(b - t) < Math.abs(a - t) ? b : a, 1e9);
    return Math.abs(near - t) * pps < (magnet ? 22 : 8) ? near : t;
  }
  const timeAt = e => Math.max(0, (e.clientX - tracks.getBoundingClientRect().left) / pps);

  // Dragging the end arrow: writes line.end_at (seconds). Near the automatic end it snaps back to 0 = automatic.
  function endDrag(e) {
    e.preventDefault(); e.stopPropagation();
    const mark = tracks.querySelector('.endmark'); let started = false;
    const autoEnd = () => { const c = contentEnd(); return c === null ? total() : c; };
    const move = ev => {
      if (!started) { remember(); started = true; }
      const t = Math.max(0.5, snapTo(timeAt(ev)));
      line.end_at = Math.abs(t - autoEnd()) < 0.15 ? 0 : round(t);
      if (mark) { mark.style.left = (line.end_at > 0 ? line.end_at : autoEnd()) * pps + 'px'; mark.classList.toggle('manual', line.end_at > 0); }
    };
    const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); if (started) changed(); };
    addEventListener('pointermove', move); addEventListener('pointerup', up);
  }
  tracks.addEventListener('dblclick', e => { if (e.target.closest('.endarrow') && line.end_at > 0) edit(() => { line.end_at = 0; }); });
  tracks.addEventListener('pointerdown', e => {
    const el = e.target.closest('.item');
    if (e.button === 2) return;                  // right-click opens the menu (see "right-click menu" below)
    if (e.target.closest('.endarrow')) { endDrag(e); return; }
    if (!el) { emptyDown(e); return; }           // ruler: move the playhead. Empty space: click clears, drag draws a selection box.
    e.preventDefault();
    const k = el.dataset.k, i = +el.dataset.i, item = line[LIST[k]][i], edge = e.target.closest('i');
    if (e.ctrlKey || e.metaKey || e.shiftKey) {        // add to (or take out of) the selection
      e.preventDefault();
      if (extra.has(item)) { extra.delete(item); if (current() === item) sel = null; }
      else if (current() !== item) { if (current()) extra.add(current()); extra.add(item); withGroup(item); sel = { k, i }; }
      return draw();
    }
    if (!extra.has(item)) extra.clear();
    sel = { k, i }; withGroup(item);
    activeTrack = k === 'v' ? 'main' : (item.track || activeTrack);      // clicking a clip chooses its row
    const locked = lockedItem(k, item);
    if (mode === 'split') { seek(timeAt(e)); return split(); }
    const x0 = e.clientX, y0 = e.clientY, before = JSON.stringify(line), orig = { ...item }, [from] = span(k, item);
    let target = null, ghost = null;               // the row under the pointer while dragging (null = none / not allowed)
    const dropOn = ev => {                         // which row would the clip land on? Shows a dashed box there.
      el.style.pointerEvents = 'none';
      const under = document.elementFromPoint(ev.clientX, ev.clientY), row = under && under.closest ? under.closest('.track') : null;
      el.style.pointerEvents = '';
      const T = row && trk(row.dataset.tr);
      target = row && row.dataset.tr === '__new__' && !edge && !locked ? row : (row && T && !T.locked && !edge && (k === 'v' || T.id !== 'main') ? row : null);
      $$('.track').forEach(r => r.classList.toggle('drop', r === target));
      if (target && (k !== 'v' ? target.dataset.tr !== item.track : target.dataset.tr !== 'main')) {
        if (!ghost) { ghost = document.createElement('div'); ghost.className = 'ghost'; }
        const at = Math.max(0, snapTo(k === 'v' ? from + (ev.clientX - x0) / pps : item.start, item)), len = k === 'v' ? Math.max(0.2, item.end - item.start) : item.end - item.start;
        Object.assign(ghost.style, { left: at * pps + 'px', width: Math.max(18, len * pps) + 'px' });
        if (ghost.parentNode !== target) target.appendChild(ghost);
      } else if (ghost && ghost.parentNode) ghost.remove();
    };
    // Moving one of several chosen items moves them all (video pieces keep their order).
    const group = !locked && !edge && k !== 'v' && extra.has(item)
      ? chosen().filter(x => x.k !== 'v' && x.item !== item).map(x => ({ item: x.item, start: x.item.start, end: x.item.end })) : [];
    let moved = false;
    const move = ev => {
      const d = (ev.clientX - x0) / pps;
      if (!moved && Math.abs(ev.clientX - x0) < 4 && Math.abs(ev.clientY - y0) < 4) return;
      moved = true; const wrap = document.querySelector('.tlwrap'); if (wrap) wrap.classList.add('dragging');
      if (k === 'v') {
        if (edge) {                              // trim a main piece
          if (item.freeze) item.freeze = round(Math.min(30, Math.max(0.2, orig.freeze + (edge.className === 'r' ? d : -d))));
          else if (edge.className === 'l') item.start = round(Math.min(orig.end - 0.2, Math.max(0, orig.start + d * item.speed)));
          else item.end = round(Math.max(orig.start + 0.2, Math.min(orig.duration || 1e6, orig.end + d * item.speed)));
        } else {
          el.style.transform = `translate(${ev.clientX - x0}px, ${ev.clientY - y0}px)`;
          dropOn(ev);
          const row = rowAt(ev);                 // dragging onto another timeline row: light it up
          $$('.tlrow2').forEach(r => r.classList.toggle('drop', r === row && row.getAttribute('aria-current') !== 'true'));
        }
        if (edge) el.style.width = Math.max(18, lenOf(item) * pps) + 'px';
      } else {
        const length = orig.end - orig.start;
        if (!edge) {
          item.start = round(Math.max(0, snapTo(orig.start + d, item))); item.end = round(item.start + length);
          group.forEach(g => { g.item.start = round(Math.max(0, g.start + item.start - orig.start)); g.item.end = round(g.item.start + g.end - g.start); });
        }
        else if (edge.className === 'l') item.start = round(Math.min(orig.end - 0.2, Math.max(0, snapTo(orig.start + d, item))));
        else item.end = round(Math.max(orig.start + 0.2, snapTo(orig.end + d, item)));
        el.style.left = item.start * pps + 'px'; el.style.width = Math.max(18, (Math.min(item.end, END) - item.start) * pps) + 'px';
        if (!edge) { el.style.transform = `translateY(${ev.clientY - y0}px)`; dropOn(ev); }
      }
    };
    const up = ev => {
      removeEventListener('pointermove', move); removeEventListener('pointerup', up);
      $$('.tlrow2, .track').forEach(r => r.classList.remove('drop')); if (ghost) ghost.remove();
      { const wrap = document.querySelector('.tlwrap'); if (wrap) wrap.classList.remove('dragging'); }
      el.style.transform = '';
      if (!moved) return;
      const rowTo = k === 'v' && !edge ? rowAt(ev) : null;
      if (rowTo && rowTo.getAttribute('aria-current') !== 'true') {      // dropped on another timeline: move it there (Ctrl = copy)
        el.style.transform = '';
        const a = from, b = from + lenOf(item), copy = ev.ctrlKey || ev.metaKey;
        return seqDo({ do: 'tl_move', to: rowTo.dataset.tl, start: a, end: b, cut: !copy }, copy ? 'Copied to the other timeline.' : 'Moved to the other timeline (hold Ctrl while dropping to copy instead).');
      }
      if (target && target.dataset.tr === '__new__') {                   // dropped on the empty strip: a NEW row is made for it
        if (k === 'v' && (item.freeze || item.reverse)) { SF.toast('Freeze frames and reversed pieces stay on the main video.'); draw(); return; }
        if (line.tracks.length >= MAX_TRACKS) { SF.toast('That is a lot of tracks (200). Delete one you do not use.'); draw(); return; }
        const T = newTrack(k === 't' ? 't' : k === 'a' ? 'a' : 'v', 'end'); activeTrack = T.id; target = { dataset: { tr: T.id } };
      }
      if (target && k !== 'v' && target.dataset.tr !== item.track) {      // dropped on another track: it moves there
        item.track = target.dataset.tr; group.forEach(g => { g.item.track = item.track; });
        if (linkage) { const base = item.start; [item, ...group.map(g => g.item)].forEach(it => { const len = it.end - it.start; it.start = round(it.start - base); it.end = round(it.start + len); }); }   // Linkage: lands at the start of the row
      }
      if (target && k === 'v' && target.dataset.tr !== 'main') {          // a main piece dropped on another track becomes a clip there
        if (!pieceToTrack(item, Math.max(0, round(snapTo(from + (ev.clientX - x0) / pps, null))), target.dataset.tr, ev.shiftKey)) draw();
        return;
      }
      if (k === 'v' && !edge) {                  // drop = new position among the pieces
        const middle = from + lenOf(item) / 2 + (ev.clientX - x0) / pps;
        const others = layout().filter(o => o.s !== item);
        const at = others.filter(o => o.at + o.len / 2 < middle).length;
        line.segments.splice(i, 1); line.segments.splice(at, 0, item); sel = { k, i: at };
      }
      undo.push(before); redo = []; changed();
    };
    if (!locked) { addEventListener('pointermove', move); addEventListener('pointerup', up); }
    else SF.toast('This track is locked. Click its lock to unlock it.');
    // Only mark it as chosen: redrawing here would throw away the bar being dragged.
    if (document.activeElement) document.activeElement.blur();
    tracks.querySelectorAll('.item').forEach(x => x.classList.toggle('sel', x === el || extra.has(line[LIST[x.dataset.k]][+x.dataset.i])));
    inspector(); drawLayers();
  });

  // The stacked timeline row under the mouse (or null).
  function rowAt(ev) { const t = document.elementFromPoint(ev.clientX, ev.clientY); return t && t.closest ? t.closest('.tlrow2') : null; }

  // ---- editing commands ------------------------------------------------------------------------
  // Cut one item at timeline time t. Returns false when t is not inside it.
  function cut(k, i, t) {
    const list = line[LIST[k]], item = list[i], [a, b] = span(k, item);
    if (t <= a + 0.1 || t >= b - 0.1) return false;
    const left = JSON.parse(JSON.stringify(item)), right = JSON.parse(JSON.stringify(item));
    if (k === 'v') {
      if (item.freeze) { left.freeze = round(t - a); right.freeze = round(b - t); }
      else {
        const into = (t - a) * item.speed;
        if (item.reverse) { left.start = round(item.end - into); right.end = round(item.end - into); }
        else { left.end = round(item.start + into); right.start = round(item.start + into); }
      }
    } else {
      left.end = round(t); right.start = round(t);
      if ('src_start' in item) right.src_start = round(item.src_start + t - a);
    }
    const shift = t - a;
    if (item.keyframes) { left.keyframes = left.keyframes.filter(x => x.t <= shift); right.keyframes = right.keyframes.filter(x => x.t > shift).map(x => ({ ...x, t: round(x.t - shift) })); }
    list.splice(i, 1, left, right);
    return true;
  }
  function target() {                            // the selected item, else the main piece under the playhead
    if (sel) return sel;
    const o = activeAt(now);
    return o ? { k: 'v', i: line.segments.indexOf(o.s) } : null;
  }
  function split() {
    const t = target(); if (!t) return;
    if (lockedItem(t.k, line[LIST[t.k]][t.i])) return SF.toast('This track is locked. Click its lock to unlock it.');
    remember(); if (!cut(t.k, t.i, now)) { undo.pop(); return SF.toast('Move the red line inside the item first.'); }
    sel = { k: t.k, i: t.i + 1 }; changed();
  }
  function splitAll() {
    remember(); let any = false;
    for (const k of ['v', 'o', 't', 'a']) for (let i = line[LIST[k]].length - 1; i >= 0; i--) if (!lockedItem(k, line[LIST[k]][i])) any = cut(k, i, now) || any;
    if (!any) { undo.pop(); return; }
    sel = null; changed();
  }
  function cutSide(left) {                       // Q and W: remove what is left / right of the playhead
    const t = target(); if (!t) return;
    const item = line[LIST[t.k]][t.i], [a] = span(t.k, item);
    if (lockedItem(t.k, item)) return SF.toast('This track is locked. Click its lock to unlock it.');
    remember(); if (!cut(t.k, t.i, now)) { undo.pop(); return; }
    line[LIST[t.k]].splice(left ? t.i : t.i + 1, 1);
    if (left && t.k === 'v') now = a;
    sel = null; changed();
  }
  function remove() {
    const all = chosen(), gone = new Set(all.filter(x => !lockedItem(x.k, x.item)).map(x => x.item));
    if (!all.length) return SF.toast('Click something on the timeline first.');
    if (!gone.size) return SF.toast('That track is locked. Click its lock to unlock it.');
    edit(() => { const removed = all.filter(x => gone.has(x.item)); for (const name of Object.values(LIST)) line[name] = line[name].filter(x => !gone.has(x)); if (magnet) closeGaps(removed); sel = null; extra.clear(); });
  }
  function copy() { const all = chosen(); if (all.length) clipboard = all.map(x => ({ k: x.k, item: JSON.stringify(x.item) })); }
  function choose(list) {                        // select this list of items
    extra = new Set(list.map(x => x.item)); sel = list.length ? { k: list[0].k, i: list[0].i } : null; draw();
  }
  const side = left => choose(everyItem().filter(x => { const [a, b] = span(x.k, x.item); return left ? b <= now + 0.05 : a >= now - 0.05; }));
  function paste() {
    if (!clipboard) return;
    edit(() => {
      const items = clipboard.map(c => ({ k: c.k, item: JSON.parse(c.item) }));
      // Layers keep their distance from each other; the earliest one lands on the red line.
      const first = Math.min(...items.filter(x => x.k !== 'v').map(x => x.item.start));
      let at = sel && sel.k === 'v' ? sel.i + 1 : line.segments.length;
      for (const { k, item } of items) {
        if (k === 'v') line.segments.splice(at++, 0, item);
        else { const length = item.end - item.start; item.start = round(now + item.start - first); item.end = round(item.start + length); line[LIST[k]].push(item); }
      }
      extra = new Set(items.map(x => x.item));
      sel = { k: items[0].k, i: line[LIST[items[0].k]].indexOf(items[0].item) };
    });
  }
  function duplicate() { if (!chosen().length) return; copy(); paste(); }
  function freeze() {
    const o = activeAt(now); if (!o) return;
    const i = line.segments.indexOf(o.s);
    edit(() => {
      const s = o.s, into = (now - o.at) * s.speed, at = round(s.freeze ? s.start : s.reverse ? s.end - into : s.start + into);
      const still = { ...JSON.parse(JSON.stringify(s)), start: at, end: round(at + 2), freeze: 2, speed: 1, reverse: false, keyframes: [] };
      const did = cut('v', i, now);
      line.segments.splice(did ? i + 1 : now <= o.at + 0.1 ? i : i + 1, 0, still);
    });
  }
  function extractAudio() {                      // move a piece's sound to its own track, or back
    const o = sel && sel.k === 'v' ? layout()[sel.i] : null;
    if (!o) return SF.toast('Select a video piece first.');
    edit(() => {
      const s = o.s, at = line.audio.findIndex(a => a.from === s.source && Math.abs(a.start - o.at) < 0.05);
      if (at >= 0) { line.audio.splice(at, 1); s.volume = 1; return; }
      line.audio.push({ path: s.source, from: s.source, start: round(o.at), end: round(o.at + o.len), src_start: s.start, volume: s.volume || 1, fade_in: 0, fade_out: 0, track: dest('a', now, Math.max(1, total() - now)) });
      s.volume = 0;
    });
  }
  function keyframe() {
    const item = current(); if (!item || (sel.k !== 'v' && sel.k !== 'o')) return SF.toast('Select a video piece or an overlay first.');
    const [a, b] = span(sel.k, item); if (now < a || now > b) return SF.toast('Move the red line inside it first.');
    edit(() => {
      const t = round(now - a), values = sel.k === 'v' ? { zoom: item.zoom, pan_x: item.pan_x, pan_y: item.pan_y } : { x: item.x, y: item.y, scale: item.scale };
      item.keyframes = (item.keyframes || []).filter(k => Math.abs(k.t - t) > 0.05);
      item.keyframes.push({ t, ...values }); item.keyframes.sort((p, q) => p.t - q.t);
    });
    SF.toast('Keyframe saved. Move the red line, change zoom or position, and save another.');
  }
  function jumpCut(direction) {
    const points = [...new Set([0, mainLength(), ...layout().map(o => o.at)])].sort((a, b) => a - b);
    const next = direction > 0 ? points.find(p => p > now + 0.02) : points.filter(p => p < now - 0.02).pop();
    if (next !== undefined) seek(next);
  }
  function zoom(factor) { pps = Math.min(400, Math.max(0.02, pps * factor)); draw(); }
  const fit = () => { pps = Math.min(400, Math.max(0.02, (scroller.clientWidth - 40) / (Math.max(1, total()) + 5))); scroller.scrollLeft = 0; draw(); };     // the WHOLE timeline fits the screen, however long it is
  function nudgeVolume(d) { const item = current(); if (!item || item.volume === undefined) return; edit(() => { item.volume = round(Math.min(3, Math.max(0, item.volume + d))); }); }
  function mark(which) {
    edit(() => {
      const r = line.range || { in: 0, out: mainLength() };
      r[which] = round(now);
      if (r.out <= r.in) { if (which === 'in') r.out = mainLength(); else r.in = 0; }
      line.range = r;
    });
  }
  function setMode(m) { mode = m; tracks.style.cursor = m === 'split' ? 'crosshair' : ''; SF.toast(m === 'split' ? 'Split mode: click a piece to cut it. Press A to stop.' : 'Select mode.'); }

  // ---- groups, compound clips and the PC's helpers ---------------------------------------------
  function group() {
    const all = chosen(); if (all.length < 2) return SF.toast('Select two or more items first (Ctrl+click).');
    const id = 'g' + Date.now().toString(36);
    edit(() => all.forEach(x => { x.item.group = id; })); SF.toast('Grouped. Clicking one now selects all of them.');
  }
  function ungroup() { const all = chosen(); edit(() => all.forEach(x => { delete x.item.group; })); extra.clear(); draw(); }
  function compound() {
    const pieces = chosen().filter(x => x.k === 'v').map(x => x.i).sort((a, b) => a - b);
    if (pieces.length < 2) return SF.toast('Select two or more video pieces next to each other.');
    const before = JSON.stringify(line.segments);
    SF.startTask('/api/editor', { action: 'compound', timeline: line, pieces }, r => {
      if (before !== JSON.stringify(line.segments)) return SF.toast('The pieces changed meanwhile, so nothing was replaced.');
      edit(() => {
        const inside = line.segments.slice(r.pieces[0], r.pieces[r.pieces.length - 1] + 1);
        line.segments.splice(r.pieces[0], inside.length, { ...SEG, keyframes: [], source: r.path, start: 0, end: r.duration, duration: r.duration, compound: inside });
        sel = { k: 'v', i: r.pieces[0] }; extra.clear();
      });
    }, 'Making a compound clip');
  }
  function breakApart() {
    const s = sel && sel.k === 'v' && current();
    if (!s || !s.compound) return SF.toast('Select a compound clip first.');
    edit(() => { line.segments.splice(sel.i, 1, ...s.compound); sel = null; extra.clear(); });
  }
  function matchCut() {
    if (!sel || sel.k !== 'v' || sel.i >= line.segments.length - 1) return SF.toast('Select a video piece that has another one after it.');
    SF.startTask('/api/editor', { action: 'matchcut', timeline: line, piece: sel.i }, r => {
      const a = line.segments[r.piece], b = line.segments[r.piece + 1]; if (!a || !b) return;
      edit(() => { a.end = r.end; b.start = r.start; });
      SF.toast(r.likeness < 0.35 ? 'Cut moved, but the two pieces have no very similar moment (Ctrl+Z undoes it).' : `Cut moved to the most similar moment (${Math.round(r.likeness * 100)}% alike).`);
    }, 'Looking for a match cut');
  }
  function follow() {
    if (!sel || sel.k !== 'o') return SF.toast('Select a sticker or picture first.');
    const item = current();
    SF.startTask('/api/editor', { action: 'track', timeline: line, overlay: sel.i }, r => {
      if (!line.overlays.includes(item)) return;
      edit(() => { item.keyframes = r.keyframes; });
      SF.toast(r.found > 0.9 ? 'It now follows the target. Check with Quick preview.' : `The target was lost for part of the time (found ${Math.round(r.found * 100)}%).`);
    }, 'Tracking');
  }
  function say() {
    const text = $('#eSayText').value.trim(); if (!text) return SF.toast('Type the words first.');
    $('#eSay').close();
    SF.startTask('/api/editor', { action: 'speak', text, voice: $('#eSayVoice').value, rate: +$('#eSayRate').value }, r => {
      edit(() => { line.audio.push({ path: r.path, start: round(now), end: round(now + r.duration), src_start: 0, volume: 1, fade_in: 0, fade_out: 0 }); sel = { k: 'a', i: line.audio.length - 1 }; });
    }, 'Making the voice');
  }

  // ---- keyboard ------------------------------------------------------------------------------------
  const KEYS = [
    ['Space', 'Play / pause', () => play()], ['ArrowLeft', 'Back one frame', () => seek(now - FRAME)], ['ArrowRight', 'Forward one frame', () => seek(now + FRAME)],
    ['Shift+ArrowLeft', 'Back 10 frames', () => seek(now - 10 * FRAME)], ['Shift+ArrowRight', 'Forward 10 frames', () => seek(now + 10 * FRAME)],
    ['ArrowUp', 'Previous cut', () => jumpCut(-1)], ['ArrowDown', 'Next cut', () => jumpCut(1)], ['Home', 'Go to start', () => seek(0)], ['End', 'Go to end', () => seek(mainLength())],
    ['Ctrl+B', 'Split at red line', split], ['Ctrl+Shift+B', 'Split all tracks', splitAll], ['Q', 'Delete left of red line', () => cutSide(true)], ['W', 'Delete right of red line', () => cutSide(false)],
    ['Delete', 'Delete selected', remove], ['Backspace', 'Delete selected', remove], ['V', 'Switch piece off / on', () => { if (sel && sel.k === 'v') edit(() => { current().disabled = !current().disabled; }); }],
    ['[', 'Select everything left of the red line', () => side(true)], [']', 'Select everything right of it', () => side(false)],
    ['Ctrl+A', 'Select everything', () => choose(everyItem())], ['Escape', 'Select nothing', () => choose([])],
    ['A', 'Select mode', () => setMode('select')], ['B', 'Split mode', () => setMode('split')], ['I', 'Mark in', () => mark('in')], ['O', 'Mark out', () => mark('out')], ['Alt+X', 'Clear marks', () => edit(() => { line.range = null; })],
    ['Ctrl+C', 'Copy', copy], ['Ctrl+X', 'Cut', () => { copy(); remove(); }], ['Ctrl+V', 'Paste (into the chosen row)', () => pasteSmart()], ['Alt+M', 'Flip: reverse, mirror, rotate', () => $('#eFlip').click()], ['Alt+R', 'Record a voiceover', () => voiceover()], ['Alt+L', 'Linkage on / off', () => toggleLink()], ['Alt+N', 'Track magnet on / off', () => toggleMagnet()], ['Ctrl+Z', 'Undo', () => step(undo, redo)], ['Ctrl+Shift+Z', 'Redo', () => step(redo, undo)],
    ['Ctrl+Shift+S', 'Extract / restore sound', () => extractAudio()], ['Ctrl+G', 'Group', () => group()], ['Ctrl+Shift+G', 'Ungroup', () => ungroup()], ['Alt+G', 'Make a compound clip', () => compound()], ['Alt+Shift+G', 'Break a compound clip apart', () => breakApart()], ['Ctrl+R', 'Speed box', () => { const el = document.querySelector('[data-f="speed"]'); if (el) el.focus(); }],
    ['Ctrl+.', 'Volume up', () => nudgeVolume(0.1)], ['Ctrl+,', 'Volume down', () => nudgeVolume(-0.1)], ['Alt+K', 'Add keyframe', () => keyframe()], ['N', 'Snapping on / off', () => $('#eSnap').click()],
    ['Ctrl+=', 'Zoom timeline in', () => zoom(1.4)], ['Ctrl+-', 'Zoom timeline out', () => zoom(1 / 1.4)], ['Shift+Z', 'Fit timeline', fit], ['Ctrl+Shift+F', 'Full screen preview', () => $('#eFull').click()], ['M', 'Mute / unmute', () => $('#eMute').click()],
    // v0.17: shortcuts from the NovaCut blueprint that were missing (we kept ours where a key clashes, e.g. M = mute)
    ['Ctrl+D', 'Duplicate selected', () => $('#eCopy').click()], ['F', 'Freeze frame', () => $('#eFreeze').click()], ['Ctrl+0', 'Fit timeline', fit],
    ['Ctrl+Shift+A', 'Select nothing', () => choose([])], ['F1', 'Show the shortcuts', () => $('#eKeysHelp').click()],
    ['Ctrl+Shift+N', 'New timeline in this sequence', () => $('#eTlNew').click()],
    // v0.19: tracks, frame by frame
    ['Alt+F', 'Frame by frame mode on / off', () => setFrameMode()], ['Alt+E', 'Extract range to a track', () => extractRange(false)],
    ['Alt+T', 'Add a video track', () => addTrack('v')], ['Alt+ArrowUp', 'Move the selected clip up one track', () => moveTrack(-1)], ['Alt+ArrowDown', 'Move the selected clip down one track', () => moveTrack(1)], [',', 'Back one frame (any time)', () => stepFrames(-1)], ['.', 'Forward one frame (any time)', () => stepFrames(1)],
    ['Ctrl+I', 'Add video', () => $('#eAdd').click()], ['Ctrl+N', 'New project', () => $('#eNew').click()], ['Ctrl+E', 'Export', () => $('#eExport').click()],
  ];
  const keyName = e => {
    let key = e.code === 'Space' ? 'Space' : e.key.length === 1 ? e.key.toUpperCase() : e.key;
    if (key === '+') key = '=';
    if (key === '_') key = '-';
    return (e.ctrlKey || e.metaKey ? 'Ctrl+' : '') + (e.altKey ? 'Alt+' : '') + (e.shiftKey && !['=', '-'].includes(key) ? 'Shift+' : '') + key;
  };
  addEventListener('keydown', e => {
    if ($('#view-editor').hidden || $('#eHelp').open || document.querySelector('dialog[open]')) return;
    const typing = e.target.closest('input, textarea, select');
    if (typing && !(e.ctrlKey && /^[bse]$/i.test(e.key))) return;
    const found = KEYS.find(k => k[0] === keyName(e));
    if (!found) return;
    if (e.target.tagName === 'BUTTON' && found[0] === 'Space') e.target.blur();
    e.preventDefault(); found[2]();
  });
  scroller.addEventListener('wheel', e => {
    if (e.ctrlKey) { e.preventDefault(); zoom(e.deltaY < 0 ? 1.2 : 1 / 1.2); }
    else { e.preventDefault(); scroller.scrollLeft += (e.deltaX || e.deltaY); }   // v0.25: plain wheel scrolls sideways (the bar is hidden)
  }, { passive: false });
  // Arrow keys scroll after you click the ruler (the ruler keeps focus-like state in `rulerKeys`).
  let rulerKeys = false;
  tracks.addEventListener('pointerdown', e => { rulerKeys = !!e.target.closest('.ruler'); }, true);
  addEventListener('keydown', e => {
    if (!rulerKeys || !['ArrowLeft', 'ArrowRight'].includes(e.key) || /^(INPUT|TEXTAREA|SELECT)$/.test((e.target.tagName || ''))) return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    e.preventDefault(); e.stopImmediatePropagation(); scroller.scrollLeft += (e.key === 'ArrowRight' ? 1 : -1) * (e.shiftKey ? 600 : 120);
  }, true);
  // Drag the empty space right-to-left (or touch-swipe) to scroll. A click without moving still clears the selection (handled by emptyDown).
  scroller.addEventListener('pointerdown', e => {
    if (e.button !== 0 || e.target.closest('.item, .ruler, .endarrow, button, input')) return;
    const x0 = e.clientX, s0 = scroller.scrollLeft; let moved = false;
    const mv = ev => { if (Math.abs(ev.clientX - x0) > 4) moved = true; if (moved) scroller.scrollLeft = s0 - (ev.clientX - x0); };
    const up = () => { removeEventListener('pointermove', mv); removeEventListener('pointerup', up); };
    addEventListener('pointermove', mv); addEventListener('pointerup', up);
  });

  // ---- Library panel (like CapCut's left panel): click an item to use it ------------------------------------
  // WHY: choosing from small drop-downs is slow. Here every look, filter, effect, text style, sticker and
  // transition is one click. HOW: each tab builds a row of buttons; clicking applies it to the selected piece
  // (or to every piece when nothing is selected). HOW TO IMPROVE: show a live thumbnail of each look.
  const EMOJI = ['🔥','❤️','💀','🏆','👑','💯','😂','😎','🤯','😱','👍','👏','🎯','⚡','💥','✨','🎉','🚀','⭐','👀','🙌','💪','🥇','➡️','⬆️','⬇️','⬅️','❓','❗','💬','🎮','⚔️','🛡️','💣','🩸','☠️'];
  // Arrow buttons next to the library: scroll it left / right by most of its width (also works for people without a wheel).
  $$('#eLib .libarrow').forEach(b => b.addEventListener('click', () => { const g = $('#eLibGrid'); g.scrollBy({ left: +b.dataset.dir * g.clientWidth * 0.8, behavior: 'smooth' }); }));
  let libTab = 'looks', knownVideos = [];
  const piecesToChange = () => (sel && sel.k === 'v') ? [line.segments[sel.i]] : line.segments;
  // Items sent from an effects pack (Teach tab). kind image -> a sticker picture, video -> an overlay video (flames, smoke), audio -> a sound.
  const packOf = (kind, tab) => ((choices && choices.pack_items) || []).filter(p => p.kind === kind).map(p => kind === 'image'
    ? { label: shortName(p.name), thumb: fileUrl(p.path), tip: 'From pack ' + p.pack + ': ' + p.name, run: () => addLayer('image', p.path, { scale: 0.3 }) }
    : kind === 'video' ? { label: shortName(p.name), icon: 'sparkles', tip: 'From pack ' + p.pack + ': ' + p.name + ' (added on top at the red line)', run: async () => { try { const info = await probe(p.path); addLayer('video', info.path, { end: round(now + Math.min(info.duration, 6)), scale: 1 }); } catch (e) { SF.toast(e.message); } } }
    : { label: shortName(p.name), icon: 'music', tip: 'From pack ' + p.pack + ': ' + p.name + ' (added as a sound)', run: () => edit(() => { line.audio.push({ path: p.path, start: round(now), end: END, src_start: 0, volume: 1, fade_in: 0, fade_out: 0, track: dest('a', now, Math.max(1, total() - now)) }); sel = { k: 'a', i: line.audio.length - 1 }; }) });
  // v0.25: a Library look / filter / effect / transition becomes its OWN clip on its OWN row at the red line.
  // It lasts 2 minutes, or less near the end of the video (drag its edges to change that), acts on the picture while it is on, and shows in the preview.
  // It is stored as a text item with an empty text and an `fx` dict, so move / cut / copy / delete / undo all just work.
  // Length: looks / filters / effects last 2 minutes (but not past the end of the video, and never under 3 seconds);
  // a transition is short (3 seconds, it works at a cut). Drag the edges to change it.
  const FX_TRANSITION_SECONDS = 3, FX_LONG_SECONDS = 120;
  function addFx(label, props) {
    edit(() => {
      const at = round(now), room = mainLength() - at;
      const b = at + (props.transition ? FX_TRANSITION_SECONDS : Math.max(3, Math.min(FX_LONG_SECONDS, room)));
      let row = line.tracks.find(t => t.id !== 'main' && !t.locked && line.texts.some(x => x.track === t.id) &&
        line.texts.every(x => x.track !== t.id || x.fx) && rowFree(t, at, b));
      if (!row) { row = newTrack('t', 'end'); row.name = 'Effects'; }
      line.texts.push({ text: '', start: at, end: round(b), x: 0.5, y: 0.5, size: 20, color: '#ffffff', style: 'plain', anim: 'none', track: row.id,
        fx: { label, filter: 'none', effect: 'none', transition: 'none', brightness: 0, contrast: 1, saturation: 1, ...props } });
      sel = { k: 't', i: line.texts.length - 1 }; extra.clear();
    });
    SF.toast(label + ' added on its own row at the red line. Drag its edges to make it longer or shorter.');
  }
  // What the active fx clips do to the preview picture right now (the CSS stand-ins of the export filters).
  function fxPreview(t) {
    const out = { filter: '', zoom: 1, rotate: 0, dx: 0, dy: 0 };
    line.texts.forEach(x => {
      if (!x.fx || t < x.start || t > x.end || (trkOf('t', x) || {}).hidden) return;
      const f = x.fx, into = t - x.start;
      if (f.transition && f.transition !== 'none') {
        const mid = (x.start + x.end) / 2, half = Math.max((x.end - x.start) / 2, 0.05), a = Math.max(0, 1 - Math.abs(t - mid) / half);
        out.filter += f.transition === 'fadewhite' ? ` brightness(${1 + 3 * a})` : ` brightness(${1 - a})`;
      }
      out.filter += ` ${CSS[f.filter] || ''} brightness(${1 + (f.brightness || 0)}) contrast(${f.contrast || 1}) saturate(${f.saturation || 1})`;
      const e = effectLook(f.effect || 'none', into);
      out.filter += ' ' + e.filter; out.zoom *= e.zoom; out.rotate += e.rotate; out.dx += e.dx; out.dy += e.dy;
    });
    return out;
  }
  const LIB = {
    // Media: only videos used in your sequences (they still exist). A small picture + a short name (15 letters);
    // the full name shows when you hover.
    media: () => [...packOf('audio'), ...knownVideos.map(v => ({ label: shortName(v.name), thumb: '/api/thumb?path=' + encodeURIComponent(v.path) + '&t=' + encodeURIComponent(SF.token),
      tip: v.name + (v.sequence ? ' (in ' + v.sequence + ')' : '') + ' - click to add to the timeline', icon: 'film', run: () => add(v.path) }))],
    looks: () => Object.keys(LOOKS).map(n => ({ label: n, icon: 'wand-sparkles', tip: n + ' (look)', kind: 'looks', extra: LOOKS[n], run: () => addFx(n, LOOKS[n]) })),
    text: () => Object.keys(TITLES).map(n => ({ label: n, icon: 'type', tip: n + ' (text style)', kind: 'text', extra: TITLES[n],
      run: () => edit(() => { line.texts.push({ text: 'Your text', start: round(now), end: round(now + 3), x: 0.5, ...TITLES[n], y: TITLES[n].y, track: dest('t') }); sel = { k: 't', i: line.texts.length - 1 }; }) })),
    stickers: () => [...packOf('image', 'stickers'), ...(choices ? choices.stickers : []).map(n => ({ label: n, icon: 'smile', tip: 'Add this shape', run: () => addLayer('sticker', n, { scale: 0.25 }) })),
      ...EMOJI.map(ch => ({ label: ch, emoji: true, tip: 'Add this sticker', run: () => addLayer('sticker', 'emoji:' + ch, { scale: 0.25 }) })),
      ...(choices && choices.my_stickers || []).map(p => ({ label: shortName(name(p)), thumb: fileUrl(p), tip: 'Your own sticker: ' + name(p), run: () => addLayer('image', p, { scale: 0.25 }) }))],
    filters: () => (choices ? choices.filters : []).map(n => ({ label: n, icon: 'palette', tip: n + ' (filter)', kind: 'filters', run: () => addFx(n, { filter: n }) })),
    effects: () => [...packOf('video'), ...(choices ? choices.effects : []).map(n => ({ label: n, icon: 'sparkles', tip: n + ' (effect)', kind: 'effects', run: () => addFx(n, { effect: n }) }))],
    transitions: () => (choices ? choices.transitions : []).map(n => ({ label: n, icon: 'blend', tip: n + ' (transition)', kind: 'transitions', run: () => addFx(n, { transition: n }) })),
  };
  // 15 characters at most, spaces included; longer names end with "..." (still 15 in total)
  const shortName = n => { const t = String(n || ''); return t.length > 15 ? t.slice(0, 12) + '...' : t; };
  let libItems = [];
  function drawLib() {
    document.querySelectorAll('#eLib [data-lib]').forEach(b => b.setAttribute('aria-selected', b.dataset.lib === libTab ? 'true' : 'false'));
    libItems = LIB[libTab]();
    $('#eLibGrid').innerHTML = libItems.length ? libItems.map((it, i) => it.emoji ? `<button type="button" class="chip emojichip" data-i="${i}" title="${esc(it.tip)}" aria-label="Sticker ${esc(it.label)}">${esc(it.label)}</button>` : it.thumb
        ? `<button type="button" class="chip thumbchip" data-i="${i}" title="${esc(it.tip)}"><img src="${it.thumb}" alt="" loading="lazy" width="64" height="36"><span>${esc(it.label)}</span></button>`
        : it.kind && SF.libIcon ? `<button type="button" class="chip picchip" data-i="${i}" title="${esc(it.tip)}" aria-label="${esc(it.tip)}">${SF.libIcon(it.kind, it.label, it.extra)}</button>`
        : `<button type="button" class="chip" data-i="${i}" data-icon="${it.icon}" data-tip="${esc(it.tip)}">${esc(it.label)}</button>`).join('')
      : '<span class="hint">Nothing here yet. Add a video to a sequence and it shows up here.</span>';
  }
  $('#eLib').addEventListener('click', e => {
    const tab = e.target.closest('[data-lib]'); if (tab) { libTab = tab.dataset.lib; drawLib(); return; }
    const chip = e.target.closest('.chip'); if (chip && libItems[+chip.dataset.i]) libItems[+chip.dataset.i].run();
  });
  SF.editorLibrary = (tab, videos) => { if (videos) knownVideos = videos; if (tab) libTab = tab; drawLib(); };

  // ---- track rows: buttons, menu, adding, moving clips onto a track ---------------------------------------
  // WHY: you asked for CapCut-like rows inside ONE sequence: add as many video / sound / text rows as you like,
  // put anything on any row, lock / hide / mute each row, rename and reorder them.
  // HOW: the heads column (left of the timeline) holds the buttons. Everything is stored in line.tracks (see top).
  // To improve: drag the heads to reorder rows; per-track colour; a volume line drawn on sound clips.
  const heads = $('#eHeads');
  // v0.25: rows picked by clicking their titles. selectRows() turns them into a normal clip selection, so Delete, Copy, Ctrl+G etc. just work.
  const pickedRows = new Set();
  function selectRows() {
    const all = everyItem().filter(x => pickedRows.has(x.k === 'v' ? 'main' : (x.item.track || '')));
    extra.clear(); sel = null;
    all.forEach((x, n) => { if (n === 0) sel = { k: x.k, i: x.i }; else extra.add(x.item); });
    draw();
  }
  // Collapse = close every gap on the chosen rows (clips follow each other). Expand = open a gap before each clip
  // (3 minutes, or 5 minutes when the row holds more than 20 clips). Both are ONE undo step. The main row is already gap-free.
  function rowsToShape() { const ids = pickedRows.size ? [...pickedRows] : [activeTrack]; return ids.filter(id => id !== 'main' && trk(id) && !trk(id).locked); }
  function reshape(mode) {
    const ids = rowsToShape();
    if (!ids.length) return SF.toast('Click a row title first (Ctrl+click for more rows). The main row has no gaps to change.');
    edit(() => ids.forEach(id => {
      const items = ['o', 't', 'a'].flatMap(k => line[LIST[k]]).filter(x => (x.track || '') === id).sort((a, b) => a.start - b.start);
      const gap = items.length > 20 ? 300 : 180;
      let at = 0;
      items.forEach(x => {
        const len = x.end < END ? x.end - x.start : null;
        x.start = round(mode === 'collapse' ? at : at + gap);
        if (len !== null) x.end = round(x.start + len);
        at = len !== null ? x.end : x.start + 1;
      });
    }));
    SF.toast(mode === 'collapse' ? 'Gaps closed. Undo (Ctrl+Z) brings them back.' : 'Gaps added. Undo (Ctrl+Z) brings them back.');
  }
  { const c = $('#eCollapse'), x = $('#eExpand'); if (c) c.addEventListener('click', () => reshape('collapse')); if (x) x.addEventListener('click', () => reshape('expand')); }
  heads.addEventListener('click', e => {
    const head = e.target.closest('.thead'); if (!head || e.target.closest('input')) return;
    const T = trk(head.dataset.tr), b = e.target.closest('[data-ta]');
    if (!T) return;
    if (!b) {                                                        // v0.25: a click on the name picks the whole row; Ctrl/Shift+click adds more rows
      activeTrack = T.id;
      if (e.ctrlKey || e.metaKey || e.shiftKey) { if (pickedRows.has(T.id)) pickedRows.delete(T.id); else pickedRows.add(T.id); } else { pickedRows.clear(); pickedRows.add(T.id); }
      selectRows(); return paintHeads();
    }
    // (old note) only repaint the highlight: rebuilding would swallow a double click
    const what = b.dataset.ta;
    if (what === 'menu') { activeTrack = T.id; return trackMenu(T, b); }
    activeTrack = T.id;
    edit(() => { if (what === 'lock') T.locked = !T.locked; if (what === 'hide') T.hidden = !T.hidden; if (what === 'mute') T.muted = !T.muted; });
    SF.toast(what === 'lock' ? (T.locked ? T.name + ' is locked.' : T.name + ' is unlocked.') : what === 'hide' ? (T.hidden ? T.name + ' is hidden (also left out of the result).' : T.name + ' is shown.') : (T.muted ? T.name + ' is muted.' : T.name + ' is not muted.'));
  });
  const paintHeads = () => heads.querySelectorAll('.thead').forEach(h => h.setAttribute('aria-current', String(h.dataset.tr === activeTrack)));
  heads.addEventListener('dblclick', e => { const n = e.target.closest('.tn'); if (n) renameTrack(trk(n.closest('.thead').dataset.tr)); });
  function renameTrack(T) {
    const head = T && [...heads.querySelectorAll('.thead')].find(h => h.dataset.tr === T.id), label = head && head.querySelector('.tn'); if (!label) return;   // (CSS is the filter table in this file)
    const input = document.createElement('input'); input.className = 'tnin'; input.value = T.name; input.maxLength = 40; input.setAttribute('aria-label', 'Track name');
    label.replaceWith(input); input.focus(); input.select();
    let done = false;
    const finish = ok => { if (done) return; done = true; const v = input.value.trim(); if (ok && v && v !== T.name) edit(() => { T.name = v.slice(0, 40); }); else draw(); };
    input.addEventListener('keydown', ev => { ev.stopPropagation(); if (ev.key === 'Enter') finish(true); if (ev.key === 'Escape') finish(false); });
    input.addEventListener('blur', () => finish(true));
  }
  let tmenu = null;
  const closeMenu = () => { if (tmenu) { tmenu.remove(); tmenu = null; } };
  addEventListener('pointerdown', e => { if (tmenu && !tmenu.contains(e.target)) closeMenu(); }, true);
  addEventListener('keydown', e => { if (e.key === 'Escape') closeMenu(); }, true);
  scroller.addEventListener('scroll', closeMenu);
  function popup(anchor, html) {                       // a small menu under a button
    closeMenu();
    const m = document.createElement('div'); m.className = 'tmenu'; m.setAttribute('role', 'menu'); m.innerHTML = html;
    document.body.appendChild(m);
    const r = anchor.getBoundingClientRect();
    m.style.left = Math.max(6, Math.min(innerWidth - m.offsetWidth - 6, r.left)) + 'px';
    m.style.top = Math.max(6, Math.min(innerHeight - m.offsetHeight - 6, r.bottom + 4)) + 'px';
    tmenu = m; const first = m.querySelector('button:not([disabled])'); if (first) first.focus();
    return m;
  }
  function trackMenu(T, anchor) {
    const idx = line.tracks.indexOf(T), main = T.id === 'main', n = [...line.overlays, ...line.texts, ...line.audio].filter(x => x.track === T.id).length;
    const m = popup(anchor,
      `<button type="button" data-m="rename" role="menuitem">${ic('pencil')} Rename</button>` +
      `<button type="button" data-m="up" role="menuitem" ${idx === 0 ? 'disabled' : ''}>${ic('chevron-up')} Move row up</button>` +
      `<button type="button" data-m="down" role="menuitem" ${idx === line.tracks.length - 1 ? 'disabled' : ''}>${ic('chevron-down')} Move row down</button>` +
      (main ? '' : `<button type="button" data-m="front" role="menuitem">${ic('arrow-up-to-line')} Draw on top of the others</button><button type="button" data-m="back" role="menuitem">${ic('arrow-down-to-line')} Draw underneath the others</button>`) +
      `<label>${ic('volume-2')} Volume <input type="range" data-m="vol" min="0" max="2" step="0.05" value="${T.volume}" aria-label="Track volume"> <span>${Math.round(T.volume * 100)}%</span></label>` +
      (main ? '' : `<hr><button type="button" data-m="del" role="menuitem">${ic('trash-2')} Delete this track${n ? ' and its ' + n + ' clip(s)' : ''}</button>`));
    let first = true;
    m.addEventListener('input', e => {
      if (e.target.dataset.m !== 'vol') return;
      if (first) { remember(); first = false; }
      T.volume = +e.target.value; e.target.nextElementSibling.textContent = Math.round(T.volume * 100) + '%'; seek(now);
    });
    m.addEventListener('change', e => { if (e.target.dataset.m === 'vol') changed(); });
    m.addEventListener('click', async e => {
      const b = e.target.closest('button[data-m]'); if (!b || b.disabled) return;
      const what = b.dataset.m; closeMenu();
      if (what === 'rename') return renameTrack(T);
      if (what === 'del' && n && !(await SF.ask('Delete the track "' + T.name + '" and the ' + n + ' clip(s) on it? Ctrl+Z brings them back.'))) return;
      edit(() => {
        const i = line.tracks.indexOf(T), swap = j => { [line.tracks[i], line.tracks[j]] = [line.tracks[j], line.tracks[i]]; };
        if (what === 'up' && i > 0) swap(i - 1);
        if (what === 'down' && i < line.tracks.length - 1) swap(i + 1);
        if (what === 'front') T.layer = Math.max(...line.tracks.map(t => t.layer)) + 1;
        if (what === 'back') T.layer = Math.min(...line.tracks.filter(t => t.id !== 'main').map(t => t.layer)) - 1;
        if (what === 'del') { for (const name of ['overlays', 'texts', 'audio']) line[name] = line[name].filter(x => x.track !== T.id); line.tracks.splice(i, 1); sel = null; extra.clear(); }
      });
    });
  }
  // A new empty row above the chosen one. Returns it (call inside edit()).
  function newTrack(kind, where) {
    const letter = { v: 'V', a: 'A', t: 'T' }[kind] || 'V';
    const used = line.tracks.map(t => new RegExp('^' + letter + '(\\d+)$').exec(t.name)).filter(Boolean).map(m => +m[1]);
    const idNum = Math.max(0, ...line.tracks.map(t => +String(t.id).replace(/\D/g, '') || 0)) + 1;
    const first = letter === 'V' ? 2 : 1;      // V1 is the main row, so extra video rows start at V2
    const T = trackBase('x' + idNum, letter + Math.max(first, Math.max(0, ...used) + 1), Math.max(0, ...line.tracks.map(t => t.layer)) + 1);
    let at;
    if (where === 'chosen') at = Math.max(0, line.tracks.findIndex(t => t.id === activeTrack));      // the "Add track" button: above the chosen row
    else if (where === 'end' || kind === 'a') at = line.tracks.length;                                                  // sounds go to the bottom, under the main video
    else at = 0;                                                                                      // pictures / texts / videos: newest on top
    T.kind = kind; line.tracks.splice(at, 0, T);
    return T;
  }
  function addTrack(kind) {
    if (line.tracks.length >= MAX_TRACKS) return SF.toast('That is a lot of tracks (200). Delete one you do not use.');
    edit(() => { activeTrack = newTrack(kind, 'chosen').id; });
    SF.toast('New track added above the chosen one. Pick a track (click its name), then add things: they go to the chosen track.');
  }
  $('#eAddTrack').addEventListener('click', e => {
    const m = popup(e.currentTarget, `<button type="button" data-m="v" role="menuitem">${ic('video')} Video track (V2, V3 ...)</button><button type="button" data-m="a" role="menuitem">${ic('music')} Sound track (A2, A3 ...)</button><button type="button" data-m="t" role="menuitem">${ic('type')} Text track (T2, T3 ...)</button><p class="hint" style="margin:4px 8px;max-width:210px">Any track can hold videos, pictures, text and sound. The name is only a hint.</p>`);
    m.addEventListener('click', ev => { const b = ev.target.closest('button[data-m]'); if (b) { closeMenu(); addTrack(b.dataset.m); } });
  });
  // A copy of a main piece as an overlay clip (it plays the same part of the same video).
  const overlayFrom = (s, at, len, track, takeOut) => ({ kind: 'video', source: s.source, start: round(at), end: round(at + len), src_start: round(s.start), x: 0.5, y: 0.5, scale: 1, opacity: 1, rotate: 0,
    mirror: !!s.mirror, chroma: '', similarity: 0.18, color: 'ffe14d', volume: s.volume === undefined ? 1 : s.volume,   // v0.24: a copy or a moved piece keeps its own sound (the video and its audio travel together)
    brightness: s.brightness || 0, contrast: s.contrast === undefined ? 1 : s.contrast, saturation: s.saturation === undefined ? 1 : s.saturation, clarity: s.clarity || 0,
    fade_in: 0, fade_out: 0, keyframes: [], track });
  async function fitOverlay(ov) {                      // make it cover the picture the same way the main video does
    try {
      const info = await probe(ov.source), src = info.width / info.height, frame = ratioOf(line.aspect);
      ov.scale = round(Math.min(3, Math.max(0.03, line.fit === 'crop' ? Math.max(1, src / frame) : Math.min(1, src / frame))));
      changed();
    } catch (e) { /* keep the first size */ }
  }
  function pieceToTrack(s, at, trackId, takeOut) {
    const T = trk(trackId);
    if (!T || T.id === 'main') return false;
    if (s.freeze || s.reverse) { SF.toast('Freeze frames and reversed pieces stay on the main video.'); return false; }
    const i = line.segments.indexOf(s), len = round(s.end - s.start), ov = overlayFrom(s, linkage ? 0 : at, len, trackId, takeOut);
    edit(() => {
      line.overlays.push(ov); if (takeOut) line.segments.splice(i, 1);
      sel = { k: 'o', i: line.overlays.length - 1 }; extra.clear(); activeTrack = trackId;
    });
    fitOverlay(ov);
    SF.toast(takeOut ? 'Moved onto the track. The main video closed up the gap.' : 'Copied onto the track. Your main video is unchanged (hold Shift while dropping to take it out of the main video).');
    return true;
  }
  // Extract range: the marked range (I and O keys) or the selected main piece becomes clip(s) on a track of its own.
  function extractRange(takeOut) {
    let a, b;
    if (line.range && line.range.out - line.range.in >= 0.2) { a = line.range.in; b = line.range.out; }
    else if (sel && sel.k === 'v' && layout()[sel.i]) { const o = layout()[sel.i]; a = o.at; b = o.at + o.len; }
    if (a === undefined) return SF.toast('Mark a range first (I and O keys), or click a video piece.');
    const picks = layout().filter(o => !o.s.disabled && !o.s.freeze && !o.s.reverse && o.at < b - 0.05 && o.at + o.len > a + 0.05);
    if (!picks.length) return SF.toast('There is no normal video in that range.');
    const T0 = trk(activeTrack);
    let made = [];
    edit(() => {
      let T = trk(activeTrack);
      if (!T || T.id === 'main' || T.locked) T = newTrack('v');
      made = picks.map(o => {
        const t1 = Math.max(a, o.at), t2 = Math.min(b, o.at + o.len), ov = overlayFrom(o.s, t1 - (linkage ? a : 0), t2 - t1, T.id, takeOut);
        ov.src_start = round(o.s.start + (t1 - o.at) * o.s.speed); return ov;
      });
      if (takeOut) {
        for (const t of [b, a]) { const o = layout().find(x => !x.s.disabled && t > x.at + 0.1 && t < x.at + x.len - 0.1); if (o) cut('v', line.segments.indexOf(o.s), t); }
        line.segments = line.segments.filter(s => { const o = layout().find(x => x.s === s); return !(o && o.at >= a - 0.05 && o.at + o.len <= b + 0.05); });
      }
      line.overlays.push(...made); extra = new Set(made); sel = { k: 'o', i: line.overlays.length - 1 };
    });
    made.forEach(fitOverlay);
    SF.toast(takeOut ? 'Taken out of the main video and put on its own track.' : 'Copied onto its own track. The main video is unchanged. Drag the clip, or hold Shift while pressing the button to take it out of the main video.');
  }
  $('#eExtract').addEventListener('click', e => extractRange(e.shiftKey));
  // Keyboard way to change a clip's track (Alt+Up / Alt+Down): the next unlocked row above / below.
  // A main piece is copied there (like dragging it), so the main video stays whole.
  function moveTrack(dir) {
    const t = sel, item = current();
    if (!t || !item) return SF.toast('Click a clip first.');
    const from = t.k === 'v' ? line.tracks.findIndex(x => x.id === 'main') : line.tracks.findIndex(x => x.id === item.track);
    let i = from + dir;
    while (i >= 0 && i < line.tracks.length && (line.tracks[i].locked || (t.k !== 'v' && line.tracks[i].id === 'main') || (t.k === 'v' && line.tracks[i].id === 'main'))) i += dir;
    if (i < 0 || i >= line.tracks.length) return SF.toast(dir < 0 ? 'There is no unlocked track above.' : 'There is no unlocked track below.');
    if (lockedItem(t.k, item)) return SF.toast('This track is locked. Click its lock to unlock it.');
    const to = line.tracks[i];
    if (t.k === 'v') { const o = layout()[t.i]; return pieceToTrack(item, o ? o.at : now, to.id, false); }
    edit(() => { item.track = to.id; activeTrack = to.id; });
  }

  // ---- frame by frame (like CapCut's frame view): the preview moves one frame at a time, for exact cuts ------
  const frameLen = () => 1 / Math.max(1, +line.fps || 30);
  function stepFrames(n) { play(false); const f = frameLen(); goTo((Math.round(now / f) + n) * f + 0.0001); }
  function setFrameMode(on = !frameMode) {
    frameMode = on; play(false);
    $('#eFrame').setAttribute('aria-pressed', String(on));
    $('#eFrameBar').hidden = !on; $('#eFNo').hidden = !on;
    if (on) { goTo(Math.round(now / frameLen()) * frameLen() + 0.0001); SF.toast('Frame by frame: ← → (or , .), the mouse wheel over the picture, or the step buttons move one frame. Shift = 10 frames. Ctrl+B cuts exactly here.'); }
    drawHead();
  }
  $('#eFrame').addEventListener('click', () => setFrameMode());
  function holdStep(id, n) {                           // hold the button to scrub
    const b = $(id); let t1 = 0, t2 = 0;
    const stop = () => { clearTimeout(t1); clearInterval(t2); };
    b.addEventListener('pointerdown', e => { e.preventDefault(); stepFrames(n); t1 = setTimeout(() => { t2 = setInterval(() => stepFrames(n), 60); }, 350); });
    ['pointerup', 'pointerleave', 'pointercancel', 'blur'].forEach(ev => b.addEventListener(ev, stop));
    b.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); stepFrames(n); } });
  }
  holdStep('#eFm1', -1); holdStep('#eFp1', 1); holdStep('#eFm10', -10); holdStep('#eFp10', 10);
  $('#eFCut').addEventListener('click', split); $('#eFIn').addEventListener('click', () => mark('in')); $('#eFOut').addEventListener('click', () => mark('out'));

  // ---- the preview picture works like YouTube / VLC ---------------------------------------------------
  // Click = play / pause. Double click = full screen. After a click the picture has the keyboard:
  //   ← → jump 5 s (Shift 1 s, Alt 10 s, Ctrl 1 min), ↑ ↓ volume, Space or K play / pause, F full screen,
  //   M mute, , . one frame, [ ] slower / faster, Home / End. In frame by frame mode ← → move one frame.
  // To improve: show the jump (+5 s) on the picture; touch gestures (double tap left / right).
  const stage = $('#eStage');
  let clickTimer = 0;
  function flash(icon) { const f = $('#ePFlash'); f.innerHTML = ic(icon); f.classList.remove('go'); void f.offsetWidth; f.classList.add('go'); }
  stage.addEventListener('click', e => {
    if (e.target.closest('[data-k]')) return;          // clicking a text / overlay selects it instead
    stage.focus({ preventScroll: true });
    clearTimeout(clickTimer);
    if (e.detail >= 2) return $('#eFull').click();
    clickTimer = setTimeout(() => { play(); flash(playing ? 'play' : 'pause'); }, 220);
  });
  function volumeTo(v) { vol = Math.min(1, Math.max(0, v)); if (vol > 0) muted = false; $('#eVol').value = vol; paintVolume(); if (!showingResult) seek(now); flash(vol === 0 ? 'volume-x' : 'volume-2'); }
  stage.addEventListener('keydown', e => {
    if (e.target !== stage) return;
    const jump = e.shiftKey ? 1 : e.altKey ? 10 : e.ctrlKey || e.metaKey ? 60 : 5, step = e.shiftKey ? 10 : 1;
    const acts = {
      ArrowLeft: () => frameMode ? stepFrames(-step) : goTo(now - jump), ArrowRight: () => frameMode ? stepFrames(step) : goTo(now + jump),
      ArrowUp: () => volumeTo(vol + 0.05), ArrowDown: () => volumeTo(vol - 0.05),
      ' ': () => { play(); flash(playing ? 'play' : 'pause'); }, k: () => { play(); flash(playing ? 'play' : 'pause'); },
      f: () => $('#eFull').click(), m: () => $('#eMute').click(), ',': () => stepFrames(-1), '.': () => stepFrames(1),
      Home: () => goTo(0), End: () => goTo(toTotal()),
      '[': () => { const sp = $('#eSpeed'); sp.selectedIndex = Math.max(0, sp.selectedIndex - 1); sp.dispatchEvent(new Event('change')); },
      ']': () => { const sp = $('#eSpeed'); sp.selectedIndex = Math.min(sp.options.length - 1, sp.selectedIndex + 1); sp.dispatchEvent(new Event('change')); } };
    const act = acts[e.key.length === 1 ? e.key.toLowerCase() : e.key];
    if (!act || (e.key.length === 1 && (e.ctrlKey || e.metaKey) )) return;
    e.preventDefault(); e.stopPropagation(); act();    // stopPropagation: the timeline shortcuts must not also run
  });
  stage.addEventListener('wheel', e => { if (!frameMode) return; e.preventDefault(); stepFrames((e.deltaY > 0 ? 1 : -1) * (e.shiftKey ? 10 : 1)); }, { passive: false });

  // ---- shortcut changes and Forge control ---------------------------------------------------------------
  // KEYS above is the CapCut preset. The user (or Forge) can change a key; changes are saved in the app
  // settings (/api/shortcuts) so they survive a restart. Forge can also press any action by its name.
  const DEFAULT_KEYS = KEYS.map(k => k[0]);
  const BUTTON_ACTION = { ePlay: 'Play / pause', eUndo: 'Undo', eRedo: 'Redo', eSplit: 'Split at red line', eDelLeft: 'Delete left of red line',
    eDelRight: 'Delete right of red line', eDelete: 'Delete selected', eGroup: 'Group', eCompound: 'Make a compound clip', eSnap: 'Snapping on / off',
    eZoomOut: 'Zoom timeline out', eZoomIn: 'Zoom timeline in', eZoomFit: 'Fit timeline', eFull: 'Full screen preview', eAdd: 'Add video',
    eNew: 'New project', eExport: 'Export' };
  const shown = k => k.replace('ArrowLeft', '←').replace('ArrowRight', '→').replace('ArrowUp', '↑').replace('ArrowDown', '↓');
  function drawKeyHelp() {
    $('#eHelpTable').innerHTML = KEYS.map((k, i) => `<tr><td><kbd>${esc(shown(k[0]))}</kbd></td><td>${esc(k[1])}</td><td><button type="button" class="quiet" data-rebind="${i}" data-tip="Press a new key for this action">Change</button></td></tr>`).join('') +
      '<tr><td colspan="3"><button type="button" id="eKeysReset">Back to the CapCut keys</button> <span class="hint" id="eKeysMsg" style="margin:0"></span></td></tr>';
    Object.entries(BUTTON_ACTION).forEach(([id, label]) => { const k = KEYS.find(x => x[1] === label); if (k && $('#' + id)) SF.icons.setKey($('#' + id), shown(k[0])); });
  }
  const labelOf = text => {                          // the action whose name fits the words best
    const words = String(text).toLowerCase().match(/[a-z0-9]+/g) || [];
    let best = null, top = 0;
    KEYS.forEach(k => { const hay = k[1].toLowerCase(); const hit = words.filter(w => w.length > 2 && hay.includes(w)).length + (hay === String(text).toLowerCase() ? 5 : 0); if (hit > top) { top = hit; best = k; } });
    return best;
  };
  SF.editorKeys = () => KEYS.map(k => ({ key: k[0], label: k[1] }));
  SF.editorRun = text => { const k = labelOf(text); if (!k) return null; k[2](); return k[1]; };
  async function loadKeys() {
    try {
      const got = await SF.api('/api/shortcuts');
      KEYS.forEach((k, i) => { k[0] = (got.overrides && got.overrides[k[1]]) || DEFAULT_KEYS[i]; });
      drawKeyHelp();
      await SF.api('/api/shortcuts', { keys: SF.editorKeys() });          // so Forge knows the current keys
    } catch (e) { drawKeyHelp(); }
  }
  SF.editorKeysReload = loadKeys;
  $('#eHelpTable').addEventListener('click', async e => {
    const bind = e.target.closest('[data-rebind]');
    if (bind) {
      const row = KEYS[+bind.dataset.rebind]; bind.textContent = 'press a key...';
      const grab = async ev => {
        if (['Control', 'Shift', 'Alt', 'Meta'].includes(ev.key)) return;
        ev.preventDefault(); ev.stopPropagation(); removeEventListener('keydown', grab, true);
        if (ev.key === 'Escape') { bind.textContent = 'Change'; return; }
        const name = keyName(ev), clash = KEYS.find(x => x !== row && x[0] === name);
        if (clash) { $('#eKeysMsg').textContent = `${name} is already used for "${clash[1]}".`; bind.textContent = 'Change'; return; }
        await SF.api('/api/shortcuts', { set: { label: row[1], key: name } }); loadKeys();
      };
      addEventListener('keydown', grab, true); return;
    }
    if (e.target.id === 'eKeysReset') { await SF.api('/api/shortcuts', { reset: true }); loadKeys(); }
  });
  loadKeys();

  // ---- the settings panel of the selected item -------------------------------------------------------
  const num = (f, label, min, max, st) => `<label class="field"><span>${label}</span><input type="number" data-f="${f}" min="${min}" max="${max}" step="${st}"></label>`;
  const pick = (f, label, list) => `<label class="field"><span>${label}</span><select data-f="${f}">${list.map(v => `<option>${esc(v)}</option>`).join('')}</select></label>`;
  const check = (f, label) => `<label class="check"><input type="checkbox" data-f="${f}">${label}</label>`;
  const fades = num('fade_in', 'Fade in (s)', 0, 5, 0.1) + num('fade_out', 'Fade out (s)', 0, 5, 0.1);
  const place = num('x', 'Across (0-1)', -0.5, 1.5, 0.01) + num('y', 'Down (0-1)', -0.5, 1.5, 0.01);
  const choose2 = (f, label, list, none) => `<label class="field"><span>${label}</span><select data-f="${f}">${none ? `<option value="">${none}</option>` : ''}${list.map(v => `<option>${esc(v)}</option>`).join('')}</select></label>`;
  function maskPanel(item) {
    const shape = choose2('mask.shape', 'Mask', choices.masks.slice(1), 'none');
    if (!item.mask) return shape;
    return shape + `<div class="grid4">${num('mask.x', 'Across', 0, 1, 0.05)}${num('mask.y', 'Down', 0, 1, 0.05)}${num('mask.size', 'Width', 0.05, 2, 0.05)}${num('mask.height', 'Height', 0.05, 2, 0.05)}${num('mask.feather', 'Soft edge', 0, 0.5, 0.01)}</div>${check('mask.invert', 'Turn the mask inside out')}`;
  }
  function panel() {
    const k = sel.k;
    if (k === 'v') return '<h2>Video piece</h2>' + (current().freeze ? num('freeze', 'Still for (s)', 0.2, 30, 0.5) : `<div class="grid4">${num('start', 'Start (s)', 0, 1e5, 0.1)}${num('end', 'End (s)', 0, 1e5, 0.1)}${num('speed', 'Speed', 0.25, 4, 0.25)}${num('volume', 'Volume', 0, 3, 0.1)}</div>`) +
      (current().freeze ? '' : choose2('curve', 'Curve speed (replaces Speed)', Object.keys(choices.curves), 'none')) +
      `<label class="field"><span>Ready-made look</span><select data-look><option value="">choose...</option>${Object.keys(LOOKS).map(v => `<option>${v}</option>`).join('')}</select></label>` +
      pick('filter', 'Filter', choices.filters) + pick('effect', 'Effect', choices.effects) +
      (choices.cutout && !current().freeze ? choose2('bg', 'Background behind people', choices.backgrounds, 'keep it') : '') + maskPanel(current()) +
      `<div class="grid4">${num('brightness', 'Brightness', -0.3, 0.3, 0.05)}${num('contrast', 'Contrast', 0.5, 2, 0.1)}${num('saturation', 'Colour', 0, 3, 0.1)}${num('clarity', 'Clarity', -1, 1, 0.1)}${num('zoom', 'Zoom', 1, 4, 0.1)}${num('pan_x', 'Pan across', -1, 1, 0.1)}${num('pan_y', 'Pan down', -1, 1, 0.1)}${fades}</div>` +
      pick('rotate', 'Rotate', ['0', '90', '180', '270']) + `<div class="wrap">${check('mirror', 'Mirror')}${check('reverse', 'Reverse')}<button type="button" data-do="key">Add keyframe</button><button type="button" data-do="audio">Extract / restore sound</button><button type="button" data-do="match">Match cut with next</button>${current().compound ? '<button type="button" data-do="break">Break apart</button>' : ''}<button type="button" class="quiet" data-do="all">Use on all pieces</button></div>`;
    if (k === 't') return '<h2>Text</h2>' + `<label class="field"><span>Ready-made style</span><select data-title><option value="">choose...</option>${Object.keys(TITLES).map(v => `<option>${v}</option>`).join('')}</select></label>` + '<label class="field"><span>Words</span><textarea data-f="text" rows="2" maxlength="200"></textarea></label>' +
      `<div class="grid4">${num('start', 'From (s)', 0, END, 0.1)}${num('end', 'To (s)', 0, END + 5, 0.1)}${place}${num('size', 'Size', 20, 300, 5)}</div>` +
      '<label class="field"><span>Colour</span><input type="color" data-f="color"></label>' + pick('style', 'Style', ['outline', 'box', 'plain']) + pick('anim', 'Animation', choices.animations);
    if (k === 'a') return `<h2>Sound</h2><div class="grid4">${num('start', 'From (s)', 0, END, 0.1)}${num('end', 'To (s)', 0, END + 5, 0.1)}${num('src_start', 'Skip first (s)', 0, 1e6, 0.5)}${num('volume', 'Volume', 0, 3, 0.1)}${fades}</div>`;
    const o = current();
    return `<h2>Overlay</h2><div class="grid4">${num('start', 'From (s)', 0, END, 0.1)}${num('end', 'To (s)', 0, END + 5, 0.1)}${place}${num('scale', 'Size (0-3)', 0.03, 3, 0.05)}${num('opacity', 'Opacity', 0.05, 1, 0.05)}${num('rotate', 'Rotate (°)', -360, 360, 5)}${fades}</div>` +
      `<div class="grid4">${num('brightness', 'Brightness', -0.5, 0.5, 0.05)}${num('contrast', 'Contrast', 0.5, 2, 0.1)}${num('saturation', 'Colour', 0, 3, 0.1)}${o.kind === 'video' ? num('clarity', 'Clarity', -1, 1, 0.1) : ''}</div>` +
      (o.kind === 'sticker' ? '<label class="field"><span>Colour</span><input type="color" data-f="color"></label>'
        : `<div class="wrap">${check('keyed', 'Green screen (make a colour see-through)')}</div><label class="field"><span>Colour to remove</span><input type="color" data-f="chroma"></label>${num('similarity', 'Strength', 0.01, 0.6, 0.01)}`) +
      (o.kind === 'video' ? `<div class="grid4">${num('src_start', 'Skip first (s)', 0, 1e6, 0.5)}${num('volume', 'Volume', 0, 2, 0.1)}</div>` : '') +
      choose2('blend', 'Blend mode', choices.blends) + maskPanel(o) +
      (o.kind !== 'sticker' && choices.cutout ? check('remove_bg', 'Remove the background (keep only people)') : '') +
      `<div class="wrap">${check('mirror', 'Mirror')}<button type="button" data-do="key">Add keyframe</button><button type="button" data-do="follow">Follow what is under it</button></div>`;
  }
  // v0.24 Inspector tabs (like CapCut): the same controls, sorted into fixed tabs along the top.
  // WHY: folding groups made the panel long and jumpy. Tabs show one group at a time, so nothing expands or scrolls.
  // HOW: every control is put in a group by its field name (GROUPS). A tab only shows when it has controls.
  //      "Whole video and export" is always the last tab and the one you see when nothing is selected.
  //      Clicking a clip switches to its first tab, so you land on Transform for a video straight away.
  // HOW TO IMPROVE: remember the last tab per kind of clip; add Animation and Tracking tabs.
  const GROUPS = [
    ['transform', 'Transform', /^(zoom|pan_x|pan_y|rotate|x|y|size|scale|width|height|crop\w*|flip\w*|mirror|start|end|from|to)$/],
    ['compose', 'Compose', /^(opacity|blend|mask\..*|keyed|chroma|bg|remove_bg)$/],
    ['effects', 'Video', /^(look|filter|effect|brightness|contrast|saturation|clarity|blur|sharpen|temp\w*|tint|vignette)$/],
    ['audio', 'Audio', /^(volume|fade\w*|denoise|voice|gain|pitch|vol\w*)$/],
    ['speed', 'Speed', /^(speed|curve|reverse|freeze)$/]];
  const PROPS = ['props', 'Properties'];
  let inspTab = 'whole';
  function groupOf(node) {
    const f = node.dataset && node.dataset.f ? node.dataset.f : (node.querySelector && node.querySelector('[data-f]') ? node.querySelector('[data-f]').dataset.f : '');
    if (!f && /ready-made (look|style)/i.test(node.textContent || '')) return 'effects';
    if (!f && node.querySelector && node.querySelector('[data-look]')) return 'effects';
    const g = GROUPS.find(([, , re]) => re.test(f)); return g ? g[0] : PROPS[0];
  }
  function groupInspector(box) {
    const head = box.firstElementChild && box.firstElementChild.tagName === 'H2' ? box.firstElementChild : null;
    const nodes = [...box.children].filter(n => n !== head && n.tagName !== 'P');
    const flat = [];
    nodes.forEach(n => { if (/\b(grid4|wrap)\b/.test(n.className) && n.children.length > 1) flat.push(...n.children); else flat.push(n); });
    const secs = new Map([...GROUPS.map(([id]) => [id, []]), [PROPS[0], []]]);
    flat.forEach(n => secs.get(groupOf(n)).push(n));
    nodes.forEach(n => n.remove());
    const made = [];
    secs.forEach((list, id) => {
      if (!list.length) return;
      const d = document.createElement('div'); d.className = 'isec'; d.dataset.tab = id;
      list.forEach(n => d.appendChild(n));
      box.appendChild(d); made.push(id);
    });
    return made;
  }
  const sideBox = () => document.querySelector("#view-editor .eside");
  function showTab(id) {
    const strip = $('#eTabs'), have = [...strip.querySelectorAll('[data-t]')].map(b => b.dataset.t);
    inspTab = have.includes(id) ? id : (have[0] || 'whole');
    sideBox().dataset.tab = inspTab;
    strip.querySelectorAll('[data-t]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.t === inspTab)));
  }
  function drawTabs(made) {
    const names = Object.fromEntries([...GROUPS, PROPS].map(g => [g[0], g[1]]));
    const ids = [...made, 'whole'];
    $('#eTabs').innerHTML = ids.map(id => `<button type="button" role="tab" data-t="${id}">${id === 'whole' ? 'Export' : names[id]}</button>`).join('');
  }
  $('#eTabs').addEventListener('click', e => { const b = e.target.closest('[data-t]'); if (b) showTab(b.dataset.t); });
  function inspector() {
    const box = $('#eInspector'), item = current();
    if (!item || !choices) { box.innerHTML = '<p class="hint">Click a piece, text, overlay or sound on the timeline to change it. The tab below holds the settings for the whole video.</p>'; box.dataset.for = ''; drawTabs([]); showTab('whole'); return; }
    if (box.contains(document.activeElement) && box.dataset.for === sel.k + sel.i) return;
    const changedClip = box.dataset.for !== sel.k + sel.i;           // a new clip was clicked: go to its first tab
    box.dataset.for = sel.k + sel.i;
    box.innerHTML = panel() + (item.keyframes && item.keyframes.length ? `<p class="hint">${item.keyframes.length} keyframe(s). <button type="button" class="quiet" data-do="nokeys">Remove them</button></p>` : '');
    const made = groupInspector(box); drawTabs(made); showTab(changedClip ? (sel.k === 'a' ? (made.includes('audio') ? 'audio' : made[0]) : made[0]) : inspTab);
    box.querySelectorAll('[data-f]').forEach(el => {
      const f = el.dataset.f;
      if (f.startsWith('mask.')) {
        const v = item.mask ? item.mask[f.slice(5)] : '';
        if (el.type === 'checkbox') el.checked = !!v; else el.value = v;
        return;
      }
      if (f === 'curve' || f === 'bg') { el.value = item[f] || ''; return; }
      if (f === 'blend') { el.value = item[f] || 'normal'; return; }
      if (f === 'keyed') el.checked = !!item.chroma;
      else if (el.type === 'checkbox') el.checked = !!item[f];
      else if (el.type === 'color') el.value = item[f] ? '#' + String(item[f]).replace('#', '') : f === 'chroma' ? '#00ff00' : '#ffffff';
      else el.value = item[f] === undefined ? (f === 'anim' ? 'pop' : f === 'contrast' || f === 'saturation' ? 1 : 0) : item[f];
    });
  }
  const box_reset = () => { const b = $('#eInspector'); b.dataset.for = ''; inspector(); };
  $('#eInspector').addEventListener('change', e => {
    const f = e.target.dataset.f, item = current(); if (!item) return;
    if (lockedItem(sel.k, item)) { SF.toast('This track is locked. Click its lock to unlock it.'); box_reset(); return; }
    const preset = 'look' in e.target.dataset ? LOOKS[e.target.value] : 'title' in e.target.dataset ? TITLES[e.target.value] : null;
    if (preset) { e.target.blur(); return edit(() => Object.assign(item, preset)); }
    if (!f) return;
    if (f.startsWith('mask.')) {
      const el = e.target, key = f.slice(5);
      el.blur();                                   // the panel changes shape with the mask
      return edit(() => {
        if (key === 'shape') item.mask = el.value ? { x: 0.5, y: 0.5, size: 0.6, height: 0.6, feather: 0.05, invert: false, ...item.mask, shape: el.value } : null;
        else item.mask = { ...item.mask, [key]: el.type === 'checkbox' ? el.checked : +el.value };
      });
    }
    edit(() => {
      const el = e.target;
      if (f === 'keyed') item.chroma = el.checked ? '00ff00' : '';
      else if (el.type === 'checkbox') item[f] = el.checked;
      else if (el.type === 'number' || f === 'rotate') item[f] = +el.value;
      else if (f === 'chroma' || (f === 'color' && sel.k === 'o')) item[f] = el.value.slice(1);
      else item[f] = el.value;
      // A value changed while the red line sits on a keyframe updates that keyframe.
      const [a] = span(sel.k, item), k = (item.keyframes || []).find(k => Math.abs(k.t - (now - a)) < 0.05);
      if (k && f in k) k[f] = item[f];
    });
  });
  $('#eInspector').addEventListener('click', e => {
    const b = e.target.closest('[data-do]'); if (!b) return;
    const what = b.dataset.do;
    if (what === 'key') keyframe();
    if (what === 'audio') extractAudio();
    if (what === 'match') matchCut();
    if (what === 'follow') follow();
    if (what === 'break') breakApart();
    if (what === 'nokeys') edit(() => { current().keyframes = []; });
    if (what === 'all') { const s = current(); edit(() => line.segments.forEach(p => { for (const k of Object.keys(SEG)) if (!['keyframes', 'freeze', 'disabled'].includes(k)) p[k] = s[k]; })); SF.toast('Settings copied to every piece.'); }
  });

  // ---- adding things -------------------------------------------------------------------------------
  async function probe(path) { return SF.api('/api/probe?path=' + encodeURIComponent(path)); }
  async function add(path) {
    if (!path) return;
    try {
      const info = await probe(path);
      SF.ctx.video = info.path;                                    // Forge: "the video" now means this one
      edit(() => { line.segments.push({ ...SEG, keyframes: [], source: info.path, start: 0, end: round(info.duration), duration: info.duration }); sel = { k: 'v', i: line.segments.length - 1 }; });
      if (line.segments.length === 1) fit();
    } catch (e) { SF.toast(e.message); }
  }
  async function browse(kind) {
    try {
      const r = await SF.api('/api/pick', { kind });
      if (r.path) return r.path;
      if (r.unsupported) return (prompt('Paste the full path of the file:') || '').trim().replace(/^"|"$/g, '');
    } catch (e) { SF.toast(e.message); }
    return '';
  }
  function addLayer(kind, source, extra = {}) {
    edit(() => {
      line.overlays.push({ kind, source, start: round(now), end: round(now + 3), src_start: 0, x: 0.5, y: 0.35, scale: 0.4, opacity: 1, rotate: 0, mirror: false, chroma: '', similarity: 0.18, color: 'ffe14d', volume: 0, brightness: 0, contrast: 1, saturation: 1, clarity: 0, fade_in: 0, fade_out: 0, keyframes: [], track: dest('o', now, (extra.end !== undefined ? extra.end - now : 3)), ...extra });
      sel = { k: 'o', i: line.overlays.length - 1 };
    });
  }
  $('#eAdd').addEventListener('click', async () => add(await browse('video')));
  $('#eKnown').addEventListener('change', e => { add(e.target.value); e.target.value = ''; });
  $('#eAddImage').addEventListener('click', async () => { const p = await browse('image'); if (p) addLayer('image', p); });
  $('#eAddOverlay').addEventListener('click', async () => {
    const p = await browse('video'); if (!p) return;
    try { const info = await probe(p); addLayer('video', info.path, { end: round(now + Math.min(info.duration, 10)) }); } catch (e) { SF.toast(e.message); }
  });
  $('#eSticker').addEventListener('change', e => { if (e.target.value) addLayer('sticker', e.target.value, { scale: 0.25 }); e.target.value = ''; e.target.blur(); });
  $('#eAddText').addEventListener('click', () => edit(() => { line.texts.push({ text: 'Your text', start: round(now), end: round(now + 3), x: 0.5, y: 0.2, size: 90, color: '#ffffff', style: 'outline', anim: 'pop', track: dest('t') }); sel = { k: 't', i: line.texts.length - 1 }; }));
  $('#eAddAudio').addEventListener('click', async () => {
    const p = await browse('audio'); if (!p) return;
    edit(() => { line.audio.push({ path: p, start: round(now), end: END, src_start: 0, volume: 1, fade_in: 0, fade_out: 0, track: dest('a', now, Math.max(1, total() - now)) }); sel = { k: 'a', i: line.audio.length - 1 }; });
  });
  $('#eAddVoice').addEventListener('click', () => {
    if (!choices.voices.length) return SF.toast('No speech voice was found on this PC.');
    $('#eSayVoice').innerHTML = choices.voices.map(v => `<option>${esc(v)}</option>`).join('');
    $('#eSay').showModal();
  });
  $('#eSayGo').addEventListener('click', say);
  $('#eGroup').addEventListener('click', group);
  $('#eCompound').addEventListener('click', compound);
  $('#eCaptions').addEventListener('click', () => {
    if (!line.segments.length) return SF.toast('Add a video first.');
    SF.startTask('/api/editor', { action: 'captions', timeline: line }, r => {
      edit(() => { line.texts = line.texts.filter(t => !t.caption).concat(r.captions.map(c => ({ ...c, caption: true, x: 0.5, y: 0.75, size: 80, color: '#ffffff', style: 'outline', anim: 'pop', track: dest('t') }))); sel = null; });
      SF.toast(`Added ${r.captions.length} caption lines. Click one to fix a word.`);
    }, 'Writing captions');
  });
  $('#eMusic').addEventListener('click', async () => { const p = await browse('audio'); if (p) edit(() => { line.music = { path: p, volume: +$('#eMusicVol').value, start: 0 }; }); });
  $('#eNoMusic').addEventListener('click', () => edit(() => { line.music = null; }));
  $('#eMusicVol').addEventListener('change', e => { if (line.music) edit(() => { line.music.volume = +e.target.value; }); });
  $('#eAspect').addEventListener('change', e => edit(() => { line.aspect = e.target.value; }));
  $('#eFit').addEventListener('change', e => edit(() => { line.fit = e.target.value; }));
  $('#eBar').addEventListener('change', e => edit(() => { line.bar_color = e.target.value; }));
  $('#eTrans').addEventListener('change', e => edit(() => { line.transition.type = e.target.value; }));
  $('#eTransSec').addEventListener('change', e => edit(() => { line.transition.seconds = +e.target.value; }));
  $('#eRes').addEventListener('change', e => edit(() => { line.resolution = +e.target.value; }));
  $('#eFps').addEventListener('change', e => edit(() => { line.fps = +e.target.value; }));

  // ---- several outputs at once (desktop AND mobile in one click) ----
  const OUT_CHOICES = [['9:16', 'Mobile 9:16'], ['16:9', 'Desktop 16:9'], ['1:1', 'Square 1:1'], ['4:5', 'Portrait 4:5'], ['original', 'Same as the video']];
  const outKey = o => o.aspect;
  function drawOutputs() {
    const have = new Set((line.outputs || []).map(outKey));
    const customs = [...have].filter(a => !OUT_CHOICES.some(([v]) => v === a));
    $('#eOutBoxes').innerHTML = [...OUT_CHOICES, ...customs.map(c => [c, c])].map(([v, t]) =>
      `<label><input type="checkbox" data-out="${esc(v)}" ${have.has(v) ? 'checked' : ''} ${v === line.aspect ? 'disabled title="This is the main output"' : ''}> ${esc(t)}</label>`).join('');
    const box = $('#eStage2Box'), first = (line.outputs || [])[0];
    box.hidden = !first || $('#eOnlyOne').checked;        // "Show only one preview" hides the second picture, not the second export
    $('#eStageBar').hidden = !first;
    if (first) {
      const dims = /^(\d+)x(\d+)$/.exec(first.aspect), ratio = dims ? +dims[1] / +dims[2] : first.aspect === 'original' ? (video.videoWidth || 16) / (video.videoHeight || 9) : first.aspect.split(':')[0] / first.aspect.split(':')[1];
      const c = $('#eStage2'); c.height = 300; c.width = Math.round(300 * ratio); c.dataset.ratio = ratio;   // drawn big, shown at the height of the main preview
      $('#eStage2Label').textContent = 'Output 2: ' + first.aspect + (line.outputs.length > 1 ? ' (+' + (line.outputs.length - 1) + ' more)' : '') + ' (preview is centred; the export follows "How the picture fits")';
      mirror();
    }
  }
  // v0.24: the second preview now draws EVERYTHING the main preview shows, not just the main video.
  // WHY: it only copied the main video picture, so overlays, pictures and text never appeared, and a hidden
  //      main row still showed the grey main video.
  // HOW: black background, then the main video (only when its row is not hidden), then every picture / video / text
  //      that the main preview is showing, placed by the same fractions (x, y, width, size) on the second frame.
  // HOW TO IMPROVE: copy text boxes, outlines and sticker emoji too.
  function paintSecond(c) {
    const ctx = c.getContext('2d'), r = +c.dataset.ratio || 1;
    ctx.globalAlpha = 1; ctx.fillStyle = '#000'; ctx.fillRect(0, 0, c.width, c.height);
    const vw = video.videoWidth, vh = video.videoHeight;
    if (vw && video.style.opacity !== '0') {
      let sw = vw, sh = vw / r; if (sh > vh) { sh = vh; sw = vh * r; }
      try { ctx.drawImage(video, (vw - sw) / 2, (vh - sh) / 2, sw, sh, 0, 0, c.width, c.height); } catch (e) { /* not ready */ }
    }
    [...layers.children].filter(el => el.dataset && el.dataset.k).sort((a, b) => (+a.style.zIndex || 0) - (+b.style.zIndex || 0)).forEach(el => {
      const px = v => parseFloat(v) / 100, x = px(el.style.left) * c.width, y = px(el.style.top) * c.height;
      const turn = /rotate\((-?[\d.]+)deg\)/.exec(el.style.transform), flip = /scaleX\(-1\)/.test(el.style.transform);
      ctx.save(); ctx.globalAlpha = el.style.opacity === '' ? 1 : +el.style.opacity;
      ctx.translate(x, y); if (turn) ctx.rotate(+turn[1] * Math.PI / 180); if (flip) ctx.scale(-1, 1);
      try {
        if (el.dataset.k === 't') {
          const size = parseFloat(el.style.fontSize) / 100 * c.height;            // cqh of the main stage = a share of the height
          ctx.font = `700 ${size}px sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.fillStyle = el.style.color || '#fff';
          ctx.shadowColor = 'rgba(0,0,0,.8)'; ctx.shadowBlur = size / 8; ctx.fillText(el.textContent, 0, 0);
        } else if ((el.tagName === 'IMG' && el.complete && el.naturalWidth) || (el.tagName === 'VIDEO' && el.videoWidth)) {
          const w = px(el.style.width) * c.width, nw = el.naturalWidth || el.videoWidth, nh = el.naturalHeight || el.videoHeight, h = w * nh / nw;
          ctx.drawImage(el, -w / 2, -h / 2, w, h);
        }
      } catch (e) { /* the picture is not ready yet */ }
      ctx.restore();
    });
  }
  // The second space follows the main preview (centre crop, like CapCut's second canvas).
  let mirroring = false;
  function mirror() {
    if (mirroring) return; mirroring = true;
    const loop = () => {
      const c = $('#eStage2'), box = $('#eStage2Box');
      if ($('#eStageBar').hidden || !$('#view-editor') || $('#view-editor').hidden) { mirroring = false; return; }
      if (box.hidden) { requestAnimationFrame(loop); return; }
      if ($('#eSync').checked) paintSecond(c);              // unticked: the second preview keeps its last picture
      requestAnimationFrame(loop);
    };
    loop();
  }
  $('#eOnlyOne').addEventListener('change', () => { drawOutputs(); try { localStorage.setItem('sf.onlyOne', $('#eOnlyOne').checked ? '1' : ''); } catch (e) { /* private window */ } });
  try { $('#eOnlyOne').checked = localStorage.getItem('sf.onlyOne') === '1'; } catch (e) { /* private window */ }
  // keep the second preview exactly as tall as the main one (so they line up side by side)
  if (window.ResizeObserver) new ResizeObserver(() => { $('#eStages').style.setProperty('--stageh', $('#eStage').clientHeight + 'px'); }).observe($('#eStage'));
  $('#eOutBoxes').addEventListener('change', e => {
    const v = e.target.dataset.out; if (!v) return;
    edit(() => {
      line.outputs = (line.outputs || []).filter(o => o.aspect !== v);
      if (e.target.checked && line.outputs.length < 4) line.outputs.push({ aspect: v, resolution: line.resolution });
    });
  });
  $('#eOutAdd').addEventListener('click', () => {
    const m = /^\s*(\d{3,4})\s*[x×*]\s*(\d{3,4})\s*$/i.exec($('#eOutCustom').value);
    if (!m) return SF.toast('Type a size like 1280x720.');
    if ((line.outputs || []).length >= 4) return SF.toast('Up to 4 extra outputs.');
    edit(() => { (line.outputs = line.outputs || []).push({ aspect: m[1] + 'x' + m[2], resolution: line.resolution }); });
    $('#eOutCustom').value = '';
  });

  // ---- sequences: several small timelines, copy / cut / paste between them ----
  async function seqCall(body) {
    await SF.api('/api/editor', { action: 'save', timeline: line });          // save what is on screen first
    return SF.api('/api/seq', body);
  }
  async function drawSeq(data) {
    try { data = data || await SF.api('/api/seq', { do: 'list' }); } catch (e) { return; }
    $('#eSeqTabs').innerHTML = data.sequences.map(r => `<button type="button" role="tab" data-seq="${r.id}" aria-selected="${r.active}" title="${r.pieces} pieces, ${r.seconds} s">${esc(r.name)}</button>`).join('');
    $('#eClip').textContent = data.clipboard ? `Clipboard: ${data.clipboard} piece(s), ${data.clipboard_seconds} s` : '';
    $('#eSeqDel').disabled = data.sequences.length < 2;
    const tls = data.timelines || [];                          // the extra timelines inside this sequence
    $('#eTlTabs').innerHTML = tls.map(r => `<button type="button" role="tab" data-tl="${r.index + 1}" aria-selected="${r.active}" title="${r.pieces} pieces, ${r.seconds} s">${esc(r.name)}</button>`).join('');
    $('#eTlDel').disabled = tls.length < 2;
    // stacked overview: every timeline of this sequence as a row, the active one highlighted
    const longest = Math.max(1, ...tls.map(r => r.seconds));
    $('#eTlStack').innerHTML = tls.length < 2 ? '' : tls.map(r => `<div class="tlrow2" data-tl="${r.index + 1}" aria-current="${r.active}" title="Click to edit ${esc(r.name)}">
      <span class="nm">${esc(r.name)} <small>${r.seconds}s</small></span>
      <span class="trk">${(r.bars || []).map(([a, l]) => `<i style="left:${(a / longest * 100).toFixed(2)}%;width:${Math.max(0.4, l / longest * 100).toFixed(2)}%"></i>`).join('')}</span></div>`).join('');
    $('#eTlMove').hidden = tls.length < 2;
    $('#eMvTarget').innerHTML = tls.filter(r => !r.active).map(r => `<option value="${r.index + 1}">${esc(r.name)}</option>`).join('');
  }
  async function seqDo(body, then) {
    try {
      const data = await seqCall(body);
      const got = await SF.api('/api/editor');
      edit(() => { line = upgrade(got.draft || EMPTY()); sel = null; extra.clear(); }); fit(); now = 0; showingResult = false; draw(); seek(0);
      await drawSeq(data); if (then) SF.toast(then);
    } catch (e) { SF.toast(e.message); }
  }
  $('#eSeqTabs').addEventListener('click', e => { const id = e.target.dataset.seq; if (id && e.target.getAttribute('aria-selected') !== 'true') seqDo({ do: 'switch', id }); });
  $('#eSeqNew').addEventListener('click', () => seqDo({ do: 'new', name: '' }, 'New empty sequence. Add a video, or paste a copied range.'));
  $('#eSeqRename').addEventListener('click', () => { const t = $('#eSeqTabs [aria-selected=true]'); const name = t && prompt('Name for this sequence:', t.textContent); if (name) seqDo({ do: 'rename', id: t.dataset.seq, name }); });
  $('#eSeqDel').addEventListener('click', async () => { const t = $('#eSeqTabs [aria-selected=true]'); if (t && await SF.ask('Delete the sequence "' + t.textContent + '"?')) seqDo({ do: 'delete', id: t.dataset.seq }); });
  // Timelines inside the same sequence (Timeline 1, 2, 3 ... up to 20). A copy is fully independent.
  $('#eTlTabs').addEventListener('click', e => { const id = e.target.dataset.tl; if (id && e.target.getAttribute('aria-selected') !== 'true') seqDo({ do: 'tl_switch', id }); });
  $('#eTlStack').addEventListener('click', e => { const row = e.target.closest('[data-tl]'); if (row && row.getAttribute('aria-current') !== 'true') seqDo({ do: 'tl_switch', id: row.dataset.tl }); });
  $('#eMvSel').addEventListener('click', () => {
    if (!sel || sel.k !== 'v') return SF.toast('Click a piece on the timeline first.');
    const [a, b] = span('v', line.segments[sel.i]); $('#eMvFrom').value = a.toFixed(1); $('#eMvEnd').value = b.toFixed(1);
  });
  const moveRange = cut => {
    const a = parseTime($('#eMvFrom').value), b = parseTime($('#eMvEnd').value), to = $('#eMvTarget').value;
    if (!(b > a)) return SF.toast('Type a "from" and a later "to" time, or use the selected piece.');
    seqDo({ do: 'tl_move', to, start: a, end: b, cut }, cut ? 'Moved to the other timeline.' : 'Copied to the other timeline.');
  };
  $('#eMvCopy').addEventListener('click', () => moveRange(false));
  $('#eMvCut').addEventListener('click', () => moveRange(true));
  $('#eTlNew').addEventListener('click', () => seqDo({ do: 'tl_new', name: '' }, 'New empty timeline in this sequence.'));
  $('#eTlCopy').addEventListener('click', () => seqDo({ do: 'tl_new', name: '', copy: true }, 'Copied. Changes to the copy never change the first one.'));
  $('#eTlRename').addEventListener('click', () => { const b = $('#eTlTabs [aria-selected=true]'); const name = b && prompt('Name for this timeline:', b.textContent); if (name) seqDo({ do: 'tl_rename', id: b.dataset.tl, name }); });
  $('#eTlDel').addEventListener('click', async () => { const b = $('#eTlTabs [aria-selected=true]'); if (b && await SF.ask('Delete the timeline "' + b.textContent + '"?')) seqDo({ do: 'tl_delete', id: b.dataset.tl }); });

  // ---- Movable panels -----------------------------------------------------------------------------
  // WHY: you asked to drag, resize, close and lock the editor panels.
  // HOW: each big block gets a small grip (drag, close). Dragging only moves the block with a CSS
  //      translate, so nothing else in the page breaks. The corner handle is the browser's own resize.
  //      "Lock panels" hides the grips. The layout is remembered in this browser (localStorage).
  // HOW TO IMPROVE: snap panels to a grid, or save layouts by name.
  (function panels() {
    // WHY: every block can be moved, closed and shown in 3 sizes (small line / normal ~7 cm with scroll / big).
    // HOW: state per panel lives in `saved` {x,y,w,h,vert,closed,size,label}; `size` is 'm' (min), 'n' (normal) or 'f' (full).
    // Layouts (a snapshot of `saved`) are stored by name under 'sf.layouts'. The blueprint dialog edits one visually.
    // HOW TO IMPROVE: snap boxes to a grid in the blueprint; drag panels in the real page by their name.
    const KEY = 'sf.panels', LKEY = 'sf.layouts';
    const list = [['.eleft', 'Preview'], ['.eside', 'Settings'], ['#eLib', 'Library'], ['.etools', 'Edit tools'],
                  ['#eTlBar', 'Timelines'], ['#eSeqBar', 'Sequences'], ['.tlwrap', 'Timeline'], ['.ebar', 'Header']];
    const rd = (k, d) => { try { return JSON.parse(localStorage.getItem(k) || d); } catch (e) { return JSON.parse(d); } };
    const wr = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* storage may be blocked */ } };
    let saved = rd(KEY, '{}'), layouts = rd(LKEY, '{}');
    const store = () => wr(KEY, saved);
    const els = [], SIZES = { m: 'Small (titles only)', n: 'Normal', f: 'Big' };
    const label = n => (saved[n] && saved[n].label) || n;
    const apply = (el, name) => {
      const s = saved[name] || {};
      el.style.transform = s.x || s.y ? `translate(${s.x || 0}px, ${s.y || 0}px)` : '';
      el.classList.toggle('moved', !!(s.x || s.y));
      el.style.width = s.w ? s.w + 'px' : ''; el.style.height = s.h && !s.collapsed ? s.h + 'px' : '';     // collapsed keeps w/h in memory so Expand can restore your last size
      el.classList.toggle('sized', !!(s.w || s.h) && !s.collapsed);
      el.classList.toggle('collapsed', !!s.collapsed);
      el.classList.toggle('vert', !!s.vert);
      el.dataset.psize = s.collapsed ? 'm' : (s.size === 'm' ? 'n' : (s.size || 'n'));
      const nm = el.querySelector('.pname'); if (nm) nm.textContent = label(name);
      el.style.resize = 'none';
      el.hidden = name === 'Header' ? false : !!s.closed;      // the header holds the Panels list itself, so it can never be closed
    };
    const applyAll = () => { els.forEach(([el, n]) => apply(el, n)); fillShow(); };
    // Forge (the assistant) changes the layout through this one door: SF.panelAction('Library', 'small').
    // WHY: it can do everything the panel icons can do, with the same saved layout, and cannot touch your project.
    SF.panelAction = (name, op) => {
      if (!list.some(([, n]) => n === name)) return false;
      if ($('#ePanelLock').checked) { SF.toast('Panels are locked. Unlock them in the Panels list first.'); return false; }
      const s = saved[name] = saved[name] || {};
      if (op === 'small' || op === 'collapse') s.collapsed = true;
      if (op === 'big' || op === 'normal' || op === 'expand') { s.collapsed = false; if (op === 'big') s.size = 'f'; }
      if (op === 'normal') { delete s.w; delete s.h; delete s.x; delete s.y; delete s.vert; s.size = 'n'; }
      if (op === 'close' && name !== 'Header') s.closed = true;
      if (op === 'open') s.closed = false;
      if (op === 'vertical') s.vert = true;
      if (op === 'horizontal') s.vert = false;
      store(); applyAll(); if (SF.fitTabs) SF.fitTabs(); return true;
    };
    const fillShow = () => {
      const closed = list.filter(([, n]) => n !== 'Header' && (saved[n] || {}).closed);
      $('#ePanelShow').innerHTML = '<option value="">Panels...</option><option value="d:default">Default layout</option>' +
        closed.map(([, n]) => `<option value="p:${esc(n)}">Show: ${esc(label(n))}</option>`).join('') +
        Object.keys(layouts).map(n => `<option value="l:${esc(n)}">Layout: ${esc(n)}</option>`).join('') +
        '<option value="c:new">Create manually...</option>';
    };
    // ---- v0.24: tab strips that always fit ----
    // WHY: at the smallest panel size the Library tab names were cut in half.
    // HOW: whenever the strip (or its panel) changes size, try three looks in order and keep the first that fits:
    //      0 = normal, 1 = tight spacing and a smaller font, 2 = icons only (the name stays in the tooltip).
    // HOW TO IMPROVE: add a stage 3 that moves the last tabs into a "..." menu.
    function autoFit(box) {
      const run = () => {
        const panel = box.closest('.dpanel'), standing = panel && panel.classList.contains('vert');
        for (const st of standing ? [0] : [0, 1, 2]) {
          box.dataset.fit = st;
          const edge = panel ? panel.getBoundingClientRect().right - 4 : Infinity;                    // the tabs may be wider than their own box, so also compare with the panel edge
          const last = box.lastElementChild;                                                         // the real end of the tabs (the box itself can be wider than its tabs)
          if (!(box.scrollWidth > box.clientWidth + 1 || (last && last.getBoundingClientRect().right > edge))) break;
        }
        box.querySelectorAll('button').forEach(b => { if (!b.title && b.dataset.tip) b.title = b.dataset.tip; });
      };
      const panel = box.closest('.dpanel');
      const ro = new ResizeObserver(run); ro.observe(box); if (panel) ro.observe(panel);
      if (panel) new MutationObserver(run).observe(panel, { attributes: true, attributeFilter: ['data-psize', 'class', 'style'] });
      run(); return run;
    }
    list.forEach(([sel, name]) => {
      const el = document.querySelector('#view-editor ' + sel); if (!el) return;
      el.classList.add('dpanel'); els.push([el, name]);
      // v0.25: no buttons inside the panel any more. ONE floating bar (#pbar, see below) sits just above the corner of
      // whichever panel the pointer is over, outside the panel, so it can never be clipped or hidden when a panel is
      // collapsed or messed up. Each panel gets four invisible edge strips to resize it by dragging its borders.
      el.dataset.pname = name;
      ['n', 'e', 's', 'w'].forEach(side => {
        const edge = document.createElement('i'); edge.className = 'pedge ' + side; edge.setAttribute('aria-hidden', 'true'); el.appendChild(edge);
        edge.addEventListener('pointerdown', e => {
          if ($('#ePanelLock').checked) return;
          const r = el.getBoundingClientRect(), s0 = saved[name] || {};
          const st = { px: e.clientX, py: e.clientY, w: r.width, h: r.height, x: s0.x || 0, y: s0.y || 0 };
          edge.setPointerCapture(e.pointerId); e.preventDefault(); el.classList.add('dragging');
          const move = ev => {
            const dx = ev.clientX - st.px, dy = ev.clientY - st.py, s = saved[name] = saved[name] || {};
            s.collapsed = false;
            if (side === 'e') s.w = Math.max(120, Math.round(st.w + dx));
            if (side === 'w') { s.w = Math.max(120, Math.round(st.w - dx)); s.x = Math.round(st.x + (st.w - s.w)); }
            if (side === 's') s.h = Math.max(34, Math.round(st.h + dy));
            if (side === 'n') { s.h = Math.max(34, Math.round(st.h - dy)); s.y = Math.round(st.y + (st.h - s.h)); }
            s.size = 'n'; apply(el, name); if (SF.fitTabs) SF.fitTabs(); placeBar();
          };
          const up = () => { edge.removeEventListener('pointermove', move); edge.removeEventListener('pointerup', up); edge.removeEventListener('pointercancel', up); el.classList.remove('dragging'); store(); };
          edge.addEventListener('pointermove', move); edge.addEventListener('pointerup', up); edge.addEventListener('pointercancel', up);
        });
      });
      apply(el, name);
    });
    // ---- the one floating bar: drag, collapse / expand, close. It lives on <body> (position: fixed) ----
    const pbar = document.createElement('div'); pbar.id = 'pbar'; pbar.hidden = true; pbar.setAttribute('role', 'toolbar');
    pbar.innerHTML = `<span class="pb drag" data-op="drag" title="Drag to move this panel" aria-label="Move panel"></span>` +
      `<button type="button" class="pb" data-op="fold" title="Collapse: a single thin line with only the titles" aria-label="Collapse panel"></button>` +
      `<button type="button" class="pb" data-op="close" title="Close this panel (bring it back from the Panels list)" aria-label="Close panel"></button>`;
    document.body.appendChild(pbar);
    let cur = null, hideTimer = 0, dragStart = null;
    function placeBar() {
      if (!cur || $('#ePanelLock').checked || $('#view-editor').hidden) { pbar.hidden = true; return; }
      const r = cur.el.getBoundingClientRect(), s = saved[cur.name] || {};
      pbar.hidden = false;
      const fold = pbar.querySelector('[data-op=fold]');
      // the icon pack loads after this file, so the icons are put in here, the first time the bar is shown
      pbar.querySelector('.drag').innerHTML = ic('move'); pbar.querySelector('[data-op=close]').innerHTML = ic('x');
      fold.innerHTML = ic(s.collapsed ? 'maximize-2' : 'minimize-2');
      fold.title = s.collapsed ? 'Expand: back to the size you had' : 'Collapse: a single thin line with only the titles';
      fold.setAttribute('aria-label', s.collapsed ? 'Expand panel' : 'Collapse panel');
      pbar.querySelector('[data-op=close]').style.display = cur.name === 'Header' ? 'none' : '';
      const w = pbar.offsetWidth || 80;
      pbar.style.left = Math.max(4, Math.min(innerWidth - w - 4, r.right - w)) + 'px';
      pbar.style.top = Math.max(2, r.top - 26) + 'px';              // just ABOVE the panel's top edge, outside it
    }
    const showFor = el => { clearTimeout(hideTimer); const n = el.dataset.pname; if (!cur || cur.el !== el) cur = { el, name: n }; placeBar(); };
    const hideSoon = () => { clearTimeout(hideTimer); hideTimer = setTimeout(() => { if (!dragStart) { cur = null; pbar.hidden = true; } }, 450); };
    els.forEach(([el]) => { el.addEventListener('pointerenter', () => showFor(el)); el.addEventListener('pointerleave', hideSoon); el.addEventListener('focusin', () => showFor(el)); });
    pbar.addEventListener('pointerenter', () => clearTimeout(hideTimer)); pbar.addEventListener('pointerleave', hideSoon);
    addEventListener('scroll', placeBar, true); addEventListener('resize', placeBar);
    pbar.addEventListener('click', e => {
      const b = e.target.closest('[data-op]'); if (!b || !cur || $('#ePanelLock').checked) return;
      const { el, name } = cur, s = saved[name] = saved[name] || {};
      if (b.dataset.op === 'fold') { s.collapsed = !s.collapsed; store(); apply(el, name); if (SF.fitTabs) SF.fitTabs(); placeBar(); SF.toast(label(name) + (s.collapsed ? ' collapsed.' : ' expanded.')); }
      if (b.dataset.op === 'close' && name !== 'Header') { s.closed = true; store(); apply(el, name); fillShow(); cur = null; pbar.hidden = true; SF.toast(label(name) + ' is closed. Pick it in the "Panels..." list to bring it back.'); }
    });
    pbar.querySelector('.drag').addEventListener('pointerdown', e => {
      if ($('#ePanelLock').checked || !cur) return;
      const s = saved[cur.name] || {}; dragStart = { px: e.clientX, py: e.clientY, x: s.x || 0, y: s.y || 0, el: cur.el, name: cur.name };
      e.target.closest('.drag').setPointerCapture(e.pointerId); e.preventDefault(); dragStart.el.classList.add('dragging');
    });
    pbar.querySelector('.drag').addEventListener('pointermove', e => {
      if (!dragStart) return;
      saved[dragStart.name] = Object.assign(saved[dragStart.name] || {}, { x: Math.round(dragStart.x + e.clientX - dragStart.px), y: Math.round(dragStart.y + e.clientY - dragStart.py) });
      apply(dragStart.el, dragStart.name); placeBar();
    });
    const dragEnd = () => { if (dragStart) { dragStart.el.classList.remove('dragging'); dragStart = null; store(); } };
    pbar.querySelector('.drag').addEventListener('pointerup', dragEnd); pbar.querySelector('.drag').addEventListener('pointercancel', dragEnd);
    SF.panelBarPlace = placeBar;
    fillShow();
    const fitters = [...document.querySelectorAll('#view-editor .libtabs, #view-editor .seqtabs')].map(autoFit);
    SF.fitTabs = () => fitters.forEach(f => f());
    const lock = () => { document.body.classList.toggle('panels-locked', $('#ePanelLock').checked); els.forEach(([el, n]) => apply(el, n)); };
    try { $('#ePanelLock').checked = localStorage.getItem('sf.panels.lock') === '1'; } catch (e) { /* ignore */ }
    $('#ePanelLock').addEventListener('change', () => { try { localStorage.setItem('sf.panels.lock', $('#ePanelLock').checked ? '1' : '0'); } catch (e) { /* ignore */ } lock(); });
    lock();
    const borders = v => { document.documentElement.dataset.borders = v; };
    let bv = 'subtle'; try { bv = localStorage.getItem('sf.borders') || 'subtle'; } catch (e) { /* ignore */ }
    $('#ePanelBorder').value = bv; borders(bv);
    $('#ePanelBorder').addEventListener('change', e => { borders(e.target.value); try { localStorage.setItem('sf.borders', e.target.value); } catch (er) { /* ignore */ } });

    // ---- blueprint dialog: small boxes you drag; names can be changed; "Save" adds it to the list ----
    const dlg = $('#eLayoutDlg'), board = $('#eLayoutBoard'); let draft = {};
    function drawBoard() {
      board.innerHTML = list.map(([, n]) => { const d = draft[n] || {};
        return `<div class="lbox" data-n="${esc(n)}" tabindex="0" style="left:${(d.x || 0) / 4 + 8}px;top:${(d.y || 0) / 4 + 8}px;opacity:${d.closed ? 0.4 : 1}">` +
          `<b>${esc(d.label || n)}</b><small>${esc(SIZES[d.size || 'n'])}</small></div>`; }).join('');
    }
    function openBlueprint() {
      draft = JSON.parse(JSON.stringify(saved)); $('#eLayoutName').value = ''; drawBoard();
      $('#eLayoutRows').innerHTML = list.map(([, n]) => `<label>${esc(n)} <input data-rn="${esc(n)}" value="${esc((draft[n] || {}).label || n)}" maxlength="24"></label>` +
        `<label class="chk"><input type="checkbox" data-shown="${esc(n)}" ${(draft[n] || {}).closed ? '' : 'checked'}> shown</label>`).join('');
      dlg.showModal();
    }
    let drag = null;
    board.addEventListener('pointerdown', e => { const b = e.target.closest('.lbox'); if (!b) return;
      const d = draft[b.dataset.n] = draft[b.dataset.n] || {}; drag = { b, px: e.clientX, py: e.clientY, x: d.x || 0, y: d.y || 0 }; b.setPointerCapture(e.pointerId); });
    board.addEventListener('pointermove', e => { if (!drag) return; const d = draft[drag.b.dataset.n];
      d.x = Math.round(drag.x + (e.clientX - drag.px) * 4); d.y = Math.round(drag.y + (e.clientY - drag.py) * 4);
      drag.b.style.left = d.x / 4 + 8 + 'px'; drag.b.style.top = d.y / 4 + 8 + 'px'; });
    board.addEventListener('pointerup', () => { drag = null; });
    $('#eLayoutRows').addEventListener('input', e => { const n = e.target.dataset.rn; if (n) { (draft[n] = draft[n] || {}).label = e.target.value.trim().slice(0, 24); drawBoard(); } });
    $('#eLayoutRows').addEventListener('change', e => { const n = e.target.dataset.shown; if (n) { (draft[n] = draft[n] || {}).closed = !e.target.checked; drawBoard(); } });
    $('#eLayoutSave').addEventListener('click', () => {
      const nm = $('#eLayoutName').value.trim().slice(0, 30); if (!nm) { SF.toast('Give the layout a name first.'); return; }
      layouts[nm] = JSON.parse(JSON.stringify(draft)); wr(LKEY, layouts); saved = JSON.parse(JSON.stringify(draft)); store();
      dlg.close(); applyAll(); SF.toast('Layout "' + nm + '" saved and shown. Pick it again any time in "Panels...".');
    });
    $('#eLayoutCancel').addEventListener('click', () => dlg.close());
    $('#eLayoutDel').addEventListener('click', () => { const nm = $('#eLayoutName').value.trim(); if (layouts[nm]) { delete layouts[nm]; wr(LKEY, layouts); fillShow(); SF.toast('Layout deleted.'); } else SF.toast('Type the name of a saved layout to delete it.'); });

    $('#ePanelShow').addEventListener('change', e => {
      const v = e.target.value; e.target.value = ''; if (!v) return;
      const [k, n] = [v[0], v.slice(2)];
      if (k === 'd') { saved = {}; store(); applyAll(); SF.toast('Default layout restored.'); }
      else if (k === 'p') { saved[n] = Object.assign(saved[n] || {}, { closed: false }); store(); applyAll(); }
      else if (k === 'l') { saved = JSON.parse(JSON.stringify(layouts[n] || {})); store(); applyAll(); SF.toast('Layout "' + n + '" applied.'); }
      else if (k === 'c') openBlueprint();
      fillShow();
    });
    SF.panelState = () => saved;
  })();

  function rangeNow() {
    if (line.range && line.range.out > line.range.in) return [line.range.in, line.range.out];
    const o = sel && sel.k === 'v' ? layout()[sel.i] : null;
    return o ? [o.at, o.at + o.len] : null;
  }
  const rangeDo = (kind, msg) => { const r = rangeNow(); if (!r) return SF.toast('Mark a range first (I and O keys) or select a piece.'); seqDo({ do: kind, start: r[0], end: r[1] }, msg); };
  $('#eRngCopy').addEventListener('click', () => rangeDo('copy', 'Copied. Switch to another sequence and press Paste.'));
  $('#eRngCut').addEventListener('click', () => rangeDo('cut', 'Cut. Switch to another sequence and press Paste.'));
  $('#eRngPaste').addEventListener('click', () => seqDo({ do: 'paste', at: line.segments.length && now < mainLength() - 0.05 ? now : null }, 'Pasted.'));
  $('#eSeqExport').addEventListener('click', async () => {
    await SF.api('/api/editor', { action: 'save', timeline: line });
    SF.startTask('/api/seq', { do: 'export_all' }, () => SF.toast('Every sequence is saved as its own short in the Clips tab (project "Edits").'), 'Exporting every sequence');
  });

  $('#ePlay').addEventListener('click', () => play());
  // ---- player bar: seek line, jump to a time, speed, volume ----
  const toTotal = () => showingResult ? video.duration || 0 : mainLength();
  function goTo(t) { t = Math.max(0, Math.min(t, toTotal())); if (showingResult) { video.currentTime = t; now = t; drawHead(); } else seek(t); }
  $('#eSeek').addEventListener('input', e => goTo(toTotal() * (+e.target.value) / 1000));
  function parseTime(text) {                         // "3:00" -> 180, "1:02:30" -> 3750, "95" -> 95, "1m30s" -> 90
    const s = String(text).trim().toLowerCase();
    let m = /^(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)$/.exec(s);
    if (m) return (+(m[1] || 0)) * 3600 + (+m[2]) * 60 + (+m[3]);
    m = /^(?:(\d+)h)?\s*(?:(\d+)m)?\s*(?:(\d+(?:\.\d+)?)s?)?$/.exec(s);
    if (m && (m[1] || m[2] || m[3])) return (+(m[1] || 0)) * 3600 + (+(m[2] || 0)) * 60 + (+(m[3] || 0));
    return NaN;
  }
  SF.parseTime = parseTime;
  $('#eJump').addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    e.preventDefault(); e.stopPropagation();
    const t = parseTime(e.target.value);
    if (Number.isNaN(t)) return SF.toast('Type a time like 3:00, 1:02:30 or 95.');
    if (t > toTotal() + 0.01) SF.toast('That is after the end (' + SF.tc(toTotal()) + '). Went to the end.');
    goTo(t); e.target.value = '';
  });
  $('#eSpeed').addEventListener('change', e => { speed = +e.target.value; video.playbackRate = showingResult ? speed : video.playbackRate; if (!showingResult) seek(now); });
  function paintVolume() {
    $('#eMute').innerHTML = SF.icons.svg(muted || vol === 0 ? 'volume-x' : 'volume-2'); $('#eMute').setAttribute('aria-pressed', String(muted));
    video.muted = muted; video.volume = showingResult ? vol : video.volume;
  }
  $('#eMute').addEventListener('click', () => { muted = !muted; paintVolume(); if (!showingResult) seek(now); });
  $('#eVol').addEventListener('input', e => { vol = +e.target.value; if (vol > 0) muted = false; paintVolume(); if (!showingResult) seek(now); });
  $('#eFull').addEventListener('click', () => { if (document.fullscreenElement) document.exitFullscreen(); else $('#eStage').requestFullscreen().catch(() => {}); });
  $('#eUndo').addEventListener('click', () => step(undo, redo));
  $('#eRedo').addEventListener('click', () => step(redo, undo));
  $('#eSplit').addEventListener('click', split);
  $('#eDelLeft').addEventListener('click', () => cutSide(true));
  $('#eDelRight').addEventListener('click', () => cutSide(false));
  $('#eCopy').addEventListener('click', duplicate);
  $('#eDelete').addEventListener('click', remove);
  $('#eFreeze').addEventListener('click', freeze);
  $('#eSnap').addEventListener('click', e => { snap = !snap; $('#eSnap').setAttribute('aria-label', snap ? 'Snap on' : 'Snap off'); $('#eSnap').setAttribute('aria-pressed', snap); });
  $('#eZoomIn').addEventListener('click', () => zoom(1.4));
  $('#eZoomOut').addEventListener('click', () => zoom(1 / 1.4));
  $('#eZoomFit').addEventListener('click', fit);
  $('#eKeysHelp').addEventListener('click', () => $('#eHelp').showModal());
  $('#eNew').addEventListener('click', async () => { if (await SF.ask('Clear the whole timeline?')) edit(() => { line = EMPTY(); sel = null; extra.clear(); }); });

  // One render per kind at a time. Pressing Export again (button or Ctrl+E) while it is rendering does NOT start a
  // second copy: the button itself says so. Cancel / Pause are in the progress bar at the top.
  const rendering = {};
  function render(action) {
    if (rendering[action]) return SF.toast('Already rendering. Use Cancel in the bar at the top if you want to stop it.');
    if (!line.segments.some(s => !s.disabled)) return SF.toast('Add a video first.');
    play(false); $('#eMsg').textContent = '';
    const button = $(action === 'preview' ? '#ePreview' : '#eExport'), label = button.textContent;
    rendering[action] = true; button.textContent = 'Already rendering...'; button.setAttribute('aria-disabled', 'true');
    SF.startTask('/api/editor', { action, timeline: line, title: $('#eTitle').value }, r => {
      showingResult = true; now = 0; video.dataset.path = ''; video.playbackRate = 1; video.volume = 1;
      video.style.cssText = '';
      video.src = '/files/' + r.file.split('/').map(encodeURIComponent).join('/') + '?t=' + encodeURIComponent(SF.token) + '&v=' + Date.now();
      drawLayers();
      $('#eMsg').textContent = action === 'preview' ? 'This is the real preview (small and fast). Press Export for full quality.'
        : (r.saved_to ? 'Finished. Saved to ' + r.saved_to + ' (also in the Clips tab, project "Edits").' : 'Finished. Saved in the Clips tab, project "Edits".');
    }, action === 'preview' ? 'Making a preview' : 'Exporting your video',
    () => { rendering[action] = false; button.textContent = label; button.removeAttribute('aria-disabled'); });
  }
  $('#ePreview').addEventListener('click', () => render('preview'));
  $('#eExport').addEventListener('click', () => render('export'));

  // Older drafts do not have the new lists: fill in what is missing.
  function upgrade(draft) {
    const out = { ...EMPTY(), ...draft };
    out.segments = (out.segments || []).map(s => ({ ...SEG, keyframes: [], ...s }));
    for (const k of ['overlays', 'texts', 'audio', 'outputs']) out[k] = out[k] || [];
    out.audio.forEach(a => { if (a.end === 600) a.end = END; });     // old drafts used 600 for 'until the video ends'
    return out;
  }
  // =====================================================================================================
  // v0.20 additions: Flip, Enhance, Remove background, Voiceover, Linkage, Track magnet, paste into a row,
  // rubber-band selection (mouse and long press on touch), right-click menu, row reordering, zoom slider,
  // handles on the picture to resize and rotate.
  // WHY: you asked for a CapCut-like timeline where every row can be arranged freely and every clip can be
  //      flipped, cleaned, enhanced and edited directly on the picture.
  // HOW: each feature is a small function below. They only change the timeline data through edit(), so Undo
  //      and the automatic saving keep working. The export code (editor.py / editor_layers.py) reads the same
  //      fields: reverse, mirror, rotate, stabilize, enhance, denoise, voice, remove_bg.
  // HOW TO IMPROVE: show the cut-out background live in the preview; add a "stabilise strength" slider.
  // =====================================================================================================
  const flag = k => { try { return localStorage.getItem(k) === '1'; } catch (e) { return false; } };
  const setFlag = (k, v) => { try { localStorage.setItem(k, v ? '1' : '0'); } catch (e) { /* ignore */ } };
  let linkage = flag('sf.link'), magnet = flag('sf.magnet');
  function paintToggles() {
    $('#eLink').setAttribute('aria-pressed', String(linkage)); $('#eMagnet').setAttribute('aria-pressed', String(magnet));
    $('#eLink').classList.toggle('on', linkage); $('#eMagnet').classList.toggle('on', magnet);
  }
  const toggleLink = () => { linkage = !linkage; setFlag('sf.link', linkage); paintToggles(); SF.toast(linkage ? 'Linkage ON: clips dropped, pasted or extracted onto a row start at 0:00.' : 'Linkage OFF: clips stay exactly where you put them.'); };
  const toggleMagnet = () => { magnet = !magnet; setFlag('sf.magnet', magnet); paintToggles(); SF.toast(magnet ? 'Track magnet ON: clips snap strongly, and deleting a clip closes the gap on its row.' : 'Track magnet OFF.'); };
  $('#eLink').addEventListener('click', toggleLink); $('#eMagnet').addEventListener('click', toggleMagnet); paintToggles();

  // ---- what the clip tools apply to: the chosen clips, or (Enhance only) everything when nothing is chosen ----
  const targets = () => chosen().filter(x => !(x.item.disabled));
  const needClips = () => { SF.toast('Click a clip on the timeline first (Ctrl+A selects everything).'); return false; };
  const allOn = (list, f) => list.length && list.every(x => !!x.item[f]);

  // ---- Flip menu: reverse / mirror / rotate ----
  function flipMenu() {
    const list = targets(); if (!list.length) return needClips();
    const can = { reverse: list.filter(x => x.k === 'v' ? !x.item.freeze : x.k === 'a' || (x.k === 'o' && x.item.kind === 'video')), mirror: list.filter(x => x.k !== 'a') };
    const rot = list.filter(x => x.k !== 'a');
    const m = popup($('#eFlip'),
      `<label class="tm-row"><input type="checkbox" data-f="reverse" ${allOn(can.reverse, 'reverse') ? 'checked' : ''} ${can.reverse.length ? '' : 'disabled'}> ${ic('repeat')} Reverse (play backwards)</label>` +
      `<label class="tm-row"><input type="checkbox" data-f="mirror" ${allOn(can.mirror, 'mirror') ? 'checked' : ''} ${can.mirror.length ? '' : 'disabled'}> ${ic('flip-horizontal-2')} Mirror (left to right)</label>` +
      `<div class="tm-row">${ic('rotate-cw')} Rotate <button type="button" data-rot="-90" title="Rotate 90 degrees left">-90</button><button type="button" data-rot="90" title="Rotate 90 degrees right">+90</button>` +
      `<input type="number" data-angle min="-360" max="360" step="1" value="${rot.length ? Math.round(rot[0].item.rotate || 0) : 0}" aria-label="Exact angle in degrees" ${rot.length ? '' : 'disabled'}><button type="button" data-rot="0">Reset</button></div>` +
      `<p class="hint" style="margin:4px 8px">Pieces of the main video turn in steps of 90 degrees. Pictures, texts and overlay videos turn to any angle.</p>`);
    m.addEventListener('change', e => {
      const f = e.target.dataset.f; if (!f) return;
      const to = e.target.checked, group = can[f];
      if (f === 'reverse' && to) {                      // very long pieces need too much memory to reverse
        const long = group.find(x => x.k === 'v' && x.item.end - x.item.start > 120);
        if (long) { e.target.checked = false; return SF.toast('Reverse works on pieces up to 2 minutes. Cut the piece shorter first.'); }
      }
      edit(() => group.forEach(x => { if (!lockedItem(x.k, x.item)) x.item[f] = to; }));
      SF.toast((f === 'reverse' ? 'Reverse' : 'Mirror') + (to ? ' on.' : ' off.'));
    });
    const turn = deg => {
      edit(() => rot.forEach(x => {
        if (lockedItem(x.k, x.item)) return;
        const cur = x.item.rotate || 0, next = deg === 0 ? 0 : cur + deg;
        x.item.rotate = x.k === 'v' ? (((Math.round(next / 90) * 90) % 360) + 360) % 360 : Math.max(-360, Math.min(360, next > 360 ? next - 720 : next < -360 ? next + 720 : next));
      }));
      const a = m.querySelector('[data-angle]'); if (a && rot[0]) a.value = Math.round(rot[0].item.rotate || 0);
    };
    m.addEventListener('click', e => { const b = e.target.closest('[data-rot]'); if (b) turn(+b.dataset.rot); });
    m.addEventListener('change', e => { if (e.target.dataset.angle === undefined) return; const v = +e.target.value; edit(() => rot.forEach(x => { if (!lockedItem(x.k, x.item)) x.item.rotate = x.k === 'v' ? ((Math.round(v / 90) * 90 % 360) + 360) % 360 : Math.max(-360, Math.min(360, v)); })); });
  }
  $('#eFlip').addEventListener('click', e => { if (tmenu && tmenu.dataset.for === 'flip') return closeMenu(); flipMenu(); if (tmenu) tmenu.dataset.for = 'flip'; });

  // ---- Enhance menu (opens on hover or click): tick what you want ----
  const ENH = [['stabilize', 'Stabilise shaky video', 'steady', ['v', 'o']], ['enhance', 'Enhance picture quality', 'sparkles', ['v', 'o']],
    ['voice', 'Enhance voice', 'mic', ['v', 'o', 'a']], ['denoise', 'Reduce noise (fans, hiss, hum)', 'volume-2', ['v', 'o', 'a']]];
  function enhanceMenu() {
    let list = targets(), everything = false;
    if (!list.length) { list = everyItem().filter(x => !x.item.disabled); everything = true; }
    if (!list.length) return SF.toast('Add a video first.');
    const hit = (kinds, x) => kinds.includes(x.k) && (x.k !== 'o' || x.item.kind === 'video');
    const rows = ENH.map(([f, label, , kinds]) => { const g = list.filter(x => hit(kinds, x)); return { f, label, g }; });
    const m = popup($('#eEnhance'), `<div class="tm-head">${everything ? 'Applies to everything on the timeline' : 'Applies to the selected clip(s)'}</div>` +
      rows.map(r => `<label class="tm-row"><input type="checkbox" data-e="${r.f}" ${allOn(r.g, r.f) ? 'checked' : ''} ${r.g.length ? '' : 'disabled'}> ${esc(r.label)}</label>`).join(''));
    m.dataset.for = 'enhance';
    m.addEventListener('change', e => {
      const f = e.target.dataset.e; if (!f) return;
      const r = rows.find(x => x.f === f), on = e.target.checked;
      edit(() => r.g.forEach(x => { if (!lockedItem(x.k, x.item)) x.item[f] = on; }));
      SF.toast(r.label + (on ? ' is on (shown in the exported video; Draft preview shows it too).' : ' is off.'));
    });
  }
  let enhTimer = 0;
  $('#eEnhance').addEventListener('click', () => { if (tmenu && tmenu.dataset.for === 'enhance') closeMenu(); else enhanceMenu(); });
  $('#eEnhance').addEventListener('pointerenter', () => { clearTimeout(enhTimer); enhTimer = setTimeout(() => { if (!tmenu) enhanceMenu(); }, 250); });
  $('#eEnhance').addEventListener('pointerleave', () => clearTimeout(enhTimer));
  addEventListener('pointermove', e => {               // the hover menu closes when the mouse is away from both the button and the menu
    if (!tmenu || tmenu.dataset.for !== 'enhance' || e.pointerType === 'touch') return;
    const b = $('#eEnhance').getBoundingClientRect(), m = tmenu.getBoundingClientRect(), pad = 40;
    const near = (r) => e.clientX > r.left - pad && e.clientX < r.right + pad && e.clientY > r.top - pad && e.clientY < r.bottom + pad;
    if (!near(b) && !near(m)) closeMenu();
  });

  // ---- Remove background ----
  function removeBackground() {
    const list = targets(); if (!list.length) return needClips();
    const ok = list.filter(x => (x.k === 'o' && x.item.kind !== 'sticker') || x.k === 'v');
    if (!ok.length) return SF.toast(list.every(x => x.k === 't') ? 'Text has no background. Pick a video or a picture.' : 'Pick a video or a picture.');
    const on = !ok.every(x => x.k === 'v' ? x.item.bg === 'black' : x.item.remove_bg);
    edit(() => ok.forEach(x => { if (lockedItem(x.k, x.item)) return; if (x.k === 'v') x.item.bg = on ? 'black' : ''; else x.item.remove_bg = on; }));
    SF.toast(on ? 'Background removal is on. Pictures show the cut-out right here; videos show it in the exported video and Draft preview (it takes a little longer to make). People, animals, products and logos are kept.' : 'Background removal is off.');
  }
  $('#eRmBg').addEventListener('click', removeBackground);

  // ---- Voiceover: record the microphone while the video plays, then put it on its own row ----
  let rec = null;
  async function voiceover() {
    if (rec) { rec.stop(); return; }
    if (!navigator.mediaDevices || !window.MediaRecorder) return SF.toast('This window cannot use the microphone. Use the desktop app, or check Windows Settings > Privacy > Microphone.');
    if (!line.segments.length) return SF.toast('Add a video first, then record your voice over it.');
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }); }
    catch (e) { return SF.toast(e.name === 'NotFoundError' ? 'No microphone was found.' : 'The microphone is blocked. Allow it when asked, and check Windows Settings > Privacy > Microphone.'); }
    const chunks = [], from = now, r = new MediaRecorder(stream);
    rec = r; $('#eRecord').setAttribute('aria-pressed', 'true'); $('#eRecord').classList.add('rec');
    r.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    r.onstop = async () => {
      stream.getTracks().forEach(t => t.stop()); rec = null; play(false);
      $('#eRecord').setAttribute('aria-pressed', 'false'); $('#eRecord').classList.remove('rec');
      if (!chunks.length) return SF.toast('Nothing was recorded.');
      SF.toast('Saving your voice...');
      try {
        const res = await fetch('/api/voiceover', { method: 'POST', headers: { 'X-Token': SF.token }, body: new Blob(chunks) });
        const got = await res.json(); if (!res.ok) throw new Error(got.error || res.statusText);
        edit(() => {
          const T = newTrack('a'); T.name = 'Voice ' + (line.tracks.filter(t => /^Voice/.test(t.name)).length + 1);
          line.audio.push({ path: got.path, start: round(from), end: round(from + got.duration), src_start: 0, volume: 1, fade_in: 0, fade_out: 0, voice: false, track: T.id });
          sel = { k: 'a', i: line.audio.length - 1 }; extra.clear(); activeTrack = T.id;
        });
        SF.toast('Voiceover added on its own row. Drag it, cut it, change its speed or volume like any other sound.');
      } catch (e) { SF.toast('Could not save the recording: ' + e.message); }
    };
    r.start(); seek(from); play(true);
    SF.toast('Recording... speak now. The video plays along. Press the microphone again (or Alt+R) to stop.');
  }
  $('#eRecord').addEventListener('click', voiceover);

  // ---- magnet / linkage hooks ----
  // After deleting clips from a row, later clips on that row move left to close the gap (Track magnet).
  function closeGaps(gone) {
    const rows = new Map();
    gone.forEach(g => { if (g.k !== 'v') rows.set(g.item.track, (rows.get(g.item.track) || []).concat([[g.item.start, g.item.end - g.item.start]])); });
    rows.forEach((spans, id) => {
      spans.sort((a, b) => b[0] - a[0]);               // from the right, so earlier cuts do not shift later ones
      spans.forEach(([at, len]) => ['t', 'o', 'a'].forEach(k => line[LIST[k]].forEach(x => { if (x.track === id && x.start >= at + 0.001) { x.start = round(x.start - len); x.end = round(x.end - len); } })));
    });
  }

  // ---- paste into a chosen row, at a chosen time ----
  function pasteAt(trackId, at) {
    if (!clipboard) return SF.toast('Nothing is copied yet. Click a clip, press Ctrl+C, then choose a row and press Ctrl+V.');
    const T = trk(trackId);
    if (!T) return paste();
    if (T.locked) return SF.toast('This row is locked. Click its lock to unlock it.');
    const first = Math.min(...clipboard.filter(c => c.k !== 'v').map(c => JSON.parse(c.item).start), Infinity);
    let made = [];
    edit(() => {
      let cursor = linkage ? 0 : round(Math.max(0, at));
      const items = clipboard.map(c => ({ k: c.k, item: JSON.parse(c.item) }));
      for (const { k, item } of items) {
        if (k === 'v') {
          if (T.id === 'main') {
            const place = layout().filter(o => o.at + o.len / 2 < at).length; line.segments.splice(place, 0, item); made.push({ k: 'v', item });
          } else {
            const len = round((item.end - item.start) / (item.speed || 1)), ov = overlayFrom(item, cursor, len, T.id, true);
            line.overlays.push(ov); made.push({ k: 'o', item: ov }); cursor = round(cursor + len); fitOverlay(ov);
          }
        } else {
          const len = item.end - item.start, base = Number.isFinite(first) ? first : item.start;
          item.start = round(Math.max(0, (linkage ? 0 : at) + item.start - base)); item.end = round(item.start + len);
          if (T.id !== 'main') item.track = T.id;
          line[LIST[k]].push(item); made.push({ k, item });
        }
      }
      extra = new Set(made.map(x => x.item)); const f = made[0]; sel = { k: f.k, i: line[LIST[f.k]].indexOf(f.item) };
      if (T.id !== 'main') activeTrack = T.id;
    });
    SF.toast('Pasted on ' + T.name + '.');
  }
  // Ctrl+V: into the chosen row (click its name on the left); the main row keeps the old behaviour.
  const pasteSmart = () => { const T = trk(activeTrack); if (T && T.id !== 'main' && !T.locked && clipboard) pasteAt(T.id, now); else paste(); };

  // ---- the rubber band, and long press on a touch screen ----
  let touchMulti = false, band = null, bandOn = false;
  tracks.addEventListener('selectstart', e => e.preventDefault()); $('#eHeads').addEventListener('selectstart', e => e.preventDefault());   // dragging a box must never select the words on the clips
  tracks.addEventListener('touchmove', e => { if (bandOn) e.preventDefault(); }, { passive: false });
  function emptyDown(e) {
    const ruler = e.target.closest('.ruler');
    const go = ev => { showingResult = false; seek(snapTo(timeAt(ev))); };
    if (ruler) {
      go(e); const up = () => { removeEventListener('pointermove', go); removeEventListener('pointerup', up); };
      addEventListener('pointermove', go); addEventListener('pointerup', up); return;
    }
    const x0 = e.clientX, y0 = e.clientY, touch = e.pointerType === 'touch', additive = e.ctrlKey || e.metaKey || e.shiftKey;
    let started = !touch, timer = 0, moved = false, hits = [];
    const base = additive ? chosen() : [];
    if (touch) timer = setTimeout(() => { started = true; bandOn = true; if (navigator.vibrate) navigator.vibrate(15); }, 380);
    const rects = () => [...tracks.querySelectorAll('.item')].map(el => ({ el, r: el.getBoundingClientRect() }));
    const move = ev => {
      if (!moved && Math.hypot(ev.clientX - x0, ev.clientY - y0) < 5) return;
      if (!started) { clearTimeout(timer); done(); return; }          // touch moved before the long press: let it scroll
      moved = true; bandOn = true;
      if (!band) { band = document.createElement('div'); band.className = 'marquee'; document.body.appendChild(band); }
      const l = Math.min(x0, ev.clientX), t = Math.min(y0, ev.clientY), w = Math.abs(ev.clientX - x0), h = Math.abs(ev.clientY - y0);
      Object.assign(band.style, { left: l + 'px', top: t + 'px', width: w + 'px', height: h + 'px' });
      hits = rects().filter(({ r }) => r.right > l && r.left < l + w && r.bottom > t && r.top < t + h).map(({ el }) => ({ el, k: el.dataset.k, i: +el.dataset.i, item: line[LIST[el.dataset.k]][+el.dataset.i] }));
      rects().forEach(({ el }) => el.classList.toggle('sel', hits.some(h2 => h2.el === el) || base.some(b => b.item === line[LIST[el.dataset.k]][+el.dataset.i])));
    };
    const done = () => { clearTimeout(timer); removeEventListener('pointermove', move); removeEventListener('pointerup', up); removeEventListener('pointercancel', done); if (band) { band.remove(); band = null; } bandOn = false; };
    const up = ev => {
      done();
      if (!moved) { go(ev); if (!additive) { sel = null; extra.clear(); touchMulti = false; draw(); } return; }
      const all = [...base, ...hits.filter(h2 => !base.some(b => b.item === h2.item))];
      choose(all.map(x => ({ k: x.k, i: line[LIST[x.k]].indexOf(x.item), item: x.item })));
      SF.toast(all.length ? all.length + ' selected. Drag any of them to move them together, or press Delete.' : 'Nothing inside the box.');
    };
    addEventListener('pointermove', move); addEventListener('pointerup', up); addEventListener('pointercancel', done);
  }
  // A long press on a clip (touch) starts "select several": every further tap adds or removes a clip.
  tracks.addEventListener('pointerdown', e => {
    if (e.pointerType !== 'touch') return;
    const el = e.target.closest('.item'); if (!el) return;
    const k = el.dataset.k, i = +el.dataset.i, x0 = e.clientX, y0 = e.clientY;
    if (touchMulti) { e.stopImmediatePropagation(); e.preventDefault(); const item = line[LIST[k]][i], list = chosen(); const has = list.some(x => x.item === item); choose((has ? list.filter(x => x.item !== item) : list.concat([{ k, i, item }])).map(x => ({ k: x.k, i: line[LIST[x.k]].indexOf(x.item), item: x.item }))); return; }
    const t = setTimeout(() => { touchMulti = true; if (navigator.vibrate) navigator.vibrate(20); const item = line[LIST[k]][i]; choose([{ k, i, item }]); SF.toast('Select several: tap more clips. Tap an empty place when you are done.'); }, 450);
    const cancel = ev => { if (ev && ev.type === 'pointermove' && Math.hypot(ev.clientX - x0, ev.clientY - y0) < 8) return; clearTimeout(t); removeEventListener('pointermove', cancel); removeEventListener('pointerup', cancel); removeEventListener('pointercancel', cancel); };
    addEventListener('pointermove', cancel); addEventListener('pointerup', cancel); addEventListener('pointercancel', cancel);
  }, true);

  // ---- right-click menu on the timeline: paste here, copy, cut, duplicate, delete, select row ----
  const fakeAnchor = e => ({ getBoundingClientRect: () => ({ left: e.clientX, right: e.clientX, top: e.clientY, bottom: e.clientY - 4, width: 0, height: 0 }) });
  function contextAt(e, rowId, t) {
    const el = e.target.closest && e.target.closest('.item'), R = trk(rowId);
    if (el) { const item = line[LIST[el.dataset.k]][+el.dataset.i]; if (!chosen().some(x => x.item === item)) { sel = { k: el.dataset.k, i: +el.dataset.i }; extra.clear(); withGroup(item); draw(); } }
    if (R) activeTrack = R.id;
    const has = chosen().length > 0;
    const m = popup(fakeAnchor(e),
      (has ? `<button type="button" role="menuitem" data-c="copy">${ic('copy')} Copy</button><button type="button" role="menuitem" data-c="cut">${ic('scissors')} Cut</button><button type="button" role="menuitem" data-c="dup">${ic('copy')} Duplicate</button><button type="button" role="menuitem" data-c="del">${ic('trash-2')} Delete</button><button type="button" role="menuitem" data-c="split">${ic('scissors')} Split at the red line</button><div class="tm-sep"></div>` : '') +
      `<button type="button" role="menuitem" data-c="paste" ${clipboard && R && !R.locked ? '' : 'disabled'}>${ic('clipboard-paste')} Paste here${R ? ' (' + esc(R.name) + ')' : ''}</button>` +
      (R ? `<button type="button" role="menuitem" data-c="row">${ic('list')} Select everything on this row</button><button type="button" role="menuitem" data-c="addv">${ic('plus')} New video row above</button>` : ''));
    m.addEventListener('click', ev => {
      const c = ev.target.closest('[data-c]'); if (!c) return; closeMenu();
      ({ copy: () => { copy(); SF.toast('Copied. Click a row and press Ctrl+V, or right-click a row and choose Paste here.'); }, cut: () => { copy(); remove(); }, dup: () => $('#eCopy').click(), del: remove, split: split,
        paste: () => pasteAt(rowId, t), row: () => choose(everyItem().filter(x => x.k === 'v' ? rowId === 'main' : x.item.track === rowId)), addv: () => { activeTrack = rowId; addTrack('v'); } })[c.dataset.c]();
    });
  }
  tracks.addEventListener('contextmenu', e => {
    const row = e.target.closest('.track'); if (!row) return;
    e.preventDefault(); contextAt(e, row.dataset.tr, snapTo(timeAt(e)));
  });
  heads.addEventListener('contextmenu', e => { const h = e.target.closest('.thead'); if (!h) return; e.preventDefault(); contextAt(e, h.dataset.tr, now); });

  // ---- drag a row's grip up or down to change the order ----
  heads.addEventListener('pointerdown', e => {
    const grip = e.target.closest('.hgrip'); if (!grip) return;
    e.preventDefault();
    const head = grip.closest('.thead'), T = trk(head.dataset.tr), all = [...heads.querySelectorAll('.thead')], from = all.indexOf(head);
    const mark = document.createElement('div'); mark.className = 'hdrop'; heads.appendChild(mark);
    let to = from; head.classList.add('dragging');
    const move = ev => {
      const others = all.filter(h => h !== head), mids = others.map(h => { const r = h.getBoundingClientRect(); return r.top + r.height / 2; });
      to = mids.filter(m => m < ev.clientY).length;
      const ref = others[to] || null, hr = heads.getBoundingClientRect(), top = ref ? ref.getBoundingClientRect().top : others[others.length - 1].getBoundingClientRect().bottom;
      mark.style.top = (top - hr.top + heads.scrollTop - 1) + 'px';
    };
    const up = () => {
      removeEventListener('pointermove', move); removeEventListener('pointerup', up); mark.remove(); head.classList.remove('dragging');
      if (to !== from && T) edit(() => { line.tracks.splice(from, 1); line.tracks.splice(to, 0, T); });
    };
    move(e); addEventListener('pointermove', move); addEventListener('pointerup', up);
  });

  // ---- zoom slider (log scale) ----
  const PPS_MIN = 0.02, PPS_MAX = 400, toSlider = v => Math.round(1000 * Math.log(v / PPS_MIN) / Math.log(PPS_MAX / PPS_MIN)), fromSlider = s => PPS_MIN * Math.pow(PPS_MAX / PPS_MIN, s / 1000);
  const paintZoom = () => { const z = $('#eZoomSlider'); if (z && document.activeElement !== z) z.value = toSlider(pps); };
  $('#eZoomSlider').addEventListener('input', e => { pps = fromSlider(+e.target.value); draw(); });

  // ---- handles on the picture: drag a corner to resize, the round knob to rotate ----
  const handlesHost = document.createElement('div'); handlesHost.id = 'eHandles'; layers.parentNode.insertBefore(handlesHost, layers.nextSibling);
  function drawHandles() {
    handlesHost.innerHTML = '';
    if (!sel || !['o', 't'].includes(sel.k) || showingResult) return;
    const el = layers.querySelector(`[data-k="${sel.k}"][data-i="${sel.i}"]`), item = current();
    if (!el || !item || lockedItem(sel.k, item)) return;
    const box = layers.getBoundingClientRect(), cx = item.x * box.width, cy = item.y * box.height, w = el.offsetWidth, h = el.offsetHeight;
    const th = ((item.rotate || 0) * Math.PI) / 180, rot = (px, py) => [cx + px * Math.cos(th) - py * Math.sin(th), cy + px * Math.sin(th) + py * Math.cos(th)];
    const frame = document.createElement('div'); frame.className = 'sframe';
    Object.assign(frame.style, { left: cx + 'px', top: cy + 'px', width: w + 'px', height: h + 'px', transform: `translate(-50%,-50%) rotate(${item.rotate || 0}deg)` });
    handlesHost.appendChild(frame);
    const dot = (px, py, cls, tip) => { let [x, y] = rot(px, py); x = Math.min(box.width - 9, Math.max(9, x)); y = Math.min(box.height - 9, Math.max(9, y)); const d = document.createElement('div'); d.className = 'hdl ' + cls; d.title = tip; d.style.left = x + 'px'; d.style.top = y + 'px'; handlesHost.appendChild(d); return d; };
    const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([sx, sy]) => dot(sx * w / 2, sy * h / 2, 'rs', 'Drag to make it bigger or smaller'));
    const knob = dot(0, -h / 2 - 26, 'rt', 'Drag to turn it (Shift = steps of 15 degrees)');
    const hostBox = () => handlesHost.getBoundingClientRect();
    corners.forEach(c => c.addEventListener('pointerdown', e => {
      e.preventDefault(); e.stopPropagation(); remember();
      const hb = hostBox(), d0 = Math.hypot(e.clientX - hb.left - cx, e.clientY - hb.top - cy) || 1, s0 = sel.k === 'o' ? item.scale : item.size;
      const move = ev => {
        const f = Math.hypot(ev.clientX - hb.left - cx, ev.clientY - hb.top - cy) / d0;
        if (sel.k === 'o') item.scale = round(Math.min(3, Math.max(0.03, s0 * f))); else item.size = Math.round(Math.min(300, Math.max(20, s0 * f)));
        const k = (item.keyframes || []).find(q => Math.abs(q.t - (now - item.start)) < 0.05); if (k && sel.k === 'o') k.scale = item.scale;
        drawLayers();
      };
      const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); changed(); };
      addEventListener('pointermove', move); addEventListener('pointerup', up);
    }));
    knob.addEventListener('pointerdown', e => {
      e.preventDefault(); e.stopPropagation(); remember();
      const hb = hostBox();
      const move = ev => {
        let a = Math.atan2(ev.clientY - hb.top - cy, ev.clientX - hb.left - cx) * 180 / Math.PI + 90;
        a = ((a + 540) % 360) - 180;
        if (ev.shiftKey) a = Math.round(a / 15) * 15; else if ([0, 90, -90, 180, -180].some(s => Math.abs(a - s) < 3)) a = [0, 90, -90, 180, -180].find(s => Math.abs(a - s) < 3);
        item.rotate = Math.round(a); drawLayers();
      };
      const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); changed(); };
      addEventListener('pointermove', move); addEventListener('pointerup', up);
    });
  }
  new ResizeObserver(() => drawHandles()).observe(layers);

  // ---- v0.24: the small "add" buttons in the Edit tools panel just press the matching top-bar button ----
  // WHY: one real button per job means one place to fix; these are only extra doors to it.
  $$('[data-mirror]').forEach(b => b.addEventListener('click', () => { const t = document.getElementById(b.dataset.mirror); if (t) t.click(); }));

  // ---- v0.24: type text right in the preview, and zoom a picture with the wheel or two fingers ----
  function editTextInline(i) {
    const t = line.texts[i]; if (!t) return;
    if (lockedItem('t', t)) return SF.toast('This track is locked. Click its lock to unlock it.');
    if (playing) togglePlay && togglePlay();
    if (now < t.start || now > t.end) seek(t.start);
    sel = { k: 't', i }; draw();
    requestAnimationFrame(() => {
      const el = layers.querySelector(`[data-k="t"][data-i="${i}"]`); if (!el) return;
      el.contentEditable = 'true'; el.style.cursor = 'text'; el.style.outline = '2px solid #f2c230'; el.focus();
      const r = document.createRange(); r.selectNodeContents(el); const g = getSelection(); g.removeAllRanges(); g.addRange(r);
      const stop = new AbortController();                       // one switch removes this session's listeners (the same element is reused next time)
      const done = keep => {
        stop.abort(); el.contentEditable = 'false'; el.style.cursor = ''; el.style.outline = '';
        const value = el.innerText.replace(/\n+$/, '');
        if (keep && value.trim() && value !== t.text) edit(() => { t.text = value; }); else { el.textContent = t.text; draw(); }
      };
      const onBlur = () => done(true);
      el.addEventListener('blur', onBlur, { signal: stop.signal });
      el.addEventListener('keydown', ev => { ev.stopPropagation(); if (ev.key === 'Escape') { ev.preventDefault(); done(false); } else if (ev.key === 'Enter' && !ev.shiftKey) { ev.preventDefault(); done(true); } }, { signal: stop.signal });
    });
  }
  SF.editText = editTextInline;
  layers.addEventListener('dblclick', e => { const el = e.target.closest('.etext'); if (el) editTextInline(+el.dataset.i); });
  tracks.addEventListener('dblclick', e => { const el = e.target.closest('.item'); if (el && el.dataset.k === 't') editTextInline(+el.dataset.i); });
  function zoomSelected(factor) {                                    // picture / video overlay or text: bigger or smaller
    const item = current(); if (!item || !['o', 't'].includes(sel.k) || lockedItem(sel.k, item)) return false;
    if (sel.k === 'o') item.scale = round(Math.min(3, Math.max(0.03, item.scale * factor))); else item.size = Math.round(Math.min(300, Math.max(20, item.size * factor)));
    drawLayers(); drawHandles(); return true;
  }
  let wheelTimer = 0;
  layers.addEventListener('wheel', e => {
    if (!e.target.closest('[data-k]')) return;
    if (!sel) return;
    e.preventDefault(); if (!wheelTimer) remember();
    zoomSelected(e.deltaY < 0 ? 1.06 : 1 / 1.06);
    clearTimeout(wheelTimer); wheelTimer = setTimeout(() => { wheelTimer = 0; changed(); }, 250);
  }, { passive: false });
  const fingers = new Map();                                          // pinch: two fingers on the preview
  layers.addEventListener('pointerdown', e => { if (e.pointerType === 'touch') fingers.set(e.pointerId, [e.clientX, e.clientY]); });
  addEventListener('pointermove', e => {
    if (!fingers.has(e.pointerId)) return;
    const before = [...fingers.values()]; fingers.set(e.pointerId, [e.clientX, e.clientY]);
    if (fingers.size === 2) { const now2 = [...fingers.values()], d0 = Math.hypot(before[0][0] - before[1][0], before[0][1] - before[1][1]), d1 = Math.hypot(now2[0][0] - now2[1][0], now2[0][1] - now2[1][1]); if (d0 > 8 && d1 > 8) zoomSelected(d1 / d0); }
  });
  const lift = e => { if (fingers.delete(e.pointerId) && fingers.size === 0) changed(); };
  addEventListener('pointerup', lift); addEventListener('pointercancel', lift);

  // ---- keyboard access: Tab reaches every clip and row; Enter / Space chooses a clip ----
  tracks.addEventListener('focusin', e => {
    const el = e.target.closest && e.target.closest('.item'); if (!el || e.target !== el) return;
    const k = el.dataset.k, i = +el.dataset.i; if (sel && sel.k === k && sel.i === i) return;
    sel = { k, i }; extra.clear(); activeTrack = k === 'v' ? 'main' : (line[LIST[k]][i].track || activeTrack);
    tracks.querySelectorAll('.item').forEach(x => x.classList.toggle('sel', x === el)); inspector(); drawLayers(); paintHeads();
  });
  tracks.addEventListener('keydown', e => {
    const el = e.target.closest && e.target.closest('.item'); if (!el || (e.key !== 'Enter' && e.key !== ' ')) return;
    e.preventDefault(); e.stopPropagation(); const k = el.dataset.k, i = +el.dataset.i; const item = line[LIST[k]][i], list = chosen(), has = list.some(x => x.item === item);
    if (e.shiftKey || e.ctrlKey) choose((has ? list.filter(x => x.item !== item) : list.concat([{ k, i, item }])).map(x => ({ k: x.k, i: line[LIST[x.k]].indexOf(x.item), item: x.item })));
    else { const [a] = span(k, item); seek(a); }
  });

  async function open() {
    if (!choices) {
      const got = await SF.api('/api/editor');
      const fill = (id, list) => { $(id).innerHTML = list.map(v => `<option>${esc(v)}</option>`).join(''); };
      fill('#eTrans', got.transitions); fill('#eAspect', got.aspects);
      $('#eSticker').innerHTML = '<option value="">Add sticker...</option>' + got.stickers.map(v => `<option>${esc(v)}</option>`).join('');
      choices = got; drawLib();
      if (got.draft && got.draft.segments && !line.segments.length) { line = upgrade(got.draft); fit(); }
    }
    draw(); seek(now); drawSeq();
    try {
      const { videos } = await SF.api('/api/videos');
      knownVideos = (await SF.api('/api/media_used')).videos; drawLib();     // Media tab = this work only
      $('#eKnown').innerHTML = '<option value="">Add a video found on this PC...</option>' + videos.map(v => `<option value="${esc(v.path)}">${esc(v.name)}</option>`).join('');
    } catch (e) { /* not important */ }
  }
  addEventListener('sf:view', e => { if (e.detail === 'editor') open().catch(err => SF.toast(err.message)); else play(false); });
  // Forge changed the saved draft (by text or voice): load it again and show the editor.
  SF.editorReload = async () => {
    try {
      const got = await SF.api('/api/editor');
      if (got.draft) { edit(() => { line = upgrade(got.draft); sel = null; extra.clear(); }); fit(); }
      showingResult = false; draw(); seek(Math.min(now, 0)); drawSeq();
    } catch (e) { SF.toast(e.message); }
  };
  // "Edit in editor" on a shot: the shot is cut from the ORIGINAL video into a NEW sequence, so sequence 1
  // (your uploaded video) is not touched. What is on screen is saved first because the server parks it.
  SF.editorShot = async (project, number) => {
    try {
      if (choices) await SF.api('/api/editor', { action: 'save', timeline: line });
      const r = await SF.api('/api/clip_editor', { project, number });
      choices = null; line = EMPTY(); sel = null; now = 0; showingResult = false;
      SF.setView('editor'); await open();
      SF.toast((r.note ? r.note + ' ' : '') + 'Opened in a new sequence: ' + r.added + '. Your other sequences are unchanged.');
    } catch (e) { SF.toast(e.message); }
  };
  SF.editorAdd = async path => { SF.setView('editor'); await open(); await add(path); };
})();
