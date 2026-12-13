/* teach.js - the "Teach" screen: show the app an example video of yours.
   WHY: one fixed rule cannot fit every recording; your own marks and name make detection fit yours.
   HOW: you play the video, mark moments where you got a kill, drag a box around the kill feed and
        around your name; the PC tries several methods and reports how many marks it found.
   HOW TO IMPROVE: show the found kills on a timeline so you can correct them. */
(() => {
  const SF = window.SF, $ = s => document.querySelector(s);
  const video = $('#tVideo'), canvas = $('#tDraw'), ctx = canvas.getContext('2d');
  let source = '', marks = [], drawing = '', startPoint = null, box = null, area = null;

  function load() {
    const path = $('#tSource').value.trim();
    if (!path) return SF.toast('Choose your example video first.');
    source = path; marks = []; renderMarks(); $('#tWork').hidden = false; $('#tMsg').textContent = '';
    SF.ctx.video = path; delete SF.ctx.start; delete SF.ctx.end; $('#tRangeA').value = $('#tRangeB').value = '';
    video.src = '/api/video?path=' + encodeURIComponent(path) + '&t=' + encodeURIComponent(SF.token);
  }
  video.addEventListener('error', () => {
    if (source) $('#tMsg').textContent = 'This window cannot play that file (or it was not found). MP4 (H.264) works best.';
  });
  function renderMarks() {
    $('#tMarks').innerHTML = marks.map((t, i) =>
      `<li><button type="button" class="quiet" data-go="${t}">${SF.tc(t)}</button> <button type="button" class="quiet" data-del="${i}" aria-label="Remove mark">✕</button></li>`).join('');
    $('#tCount').textContent = marks.length + ' kill' + (marks.length === 1 ? '' : 's') + ' marked';
  }
  async function status() {
    try {
      const s = await SF.api('/api/teach');
      area = s.area;
      $('#tState').textContent = !s.taught ? 'Nothing taught yet. The built-in rule is used.'
        : `Method: ${s.method}. ${s.name ? 'Your name is saved. ' : ''}${s.report ? s.report.message : ''}`;
    } catch (e) { $('#tState').textContent = e.message; }
  }
  // ---- drawing a box on the paused picture ----
  function startDraw(kind) {
    if (!video.videoWidth) return SF.toast('Load the video first.');
    video.pause(); drawing = kind; box = null;
    video.scrollIntoView({ block: 'center' });
    canvas.width = video.clientWidth; canvas.height = video.clientHeight; canvas.hidden = false;
    canvas.style.left = video.offsetLeft + 'px'; canvas.style.top = video.offsetTop + 'px';
    $('#tMsg').textContent = kind === 'area' ? 'Drag a box around the whole kill feed.'
      : 'Drag a tight box around YOUR NAME in one kill-feed line where you are the killer.';
  }
  const point = e => {
    const r = canvas.getBoundingClientRect();
    return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))];
  };
  canvas.addEventListener('pointerdown', e => { startPoint = point(e); canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', e => {
    if (!startPoint) return;
    const p = point(e);
    box = [Math.min(p[0], startPoint[0]), Math.min(p[1], startPoint[1]), Math.max(p[0], startPoint[0]), Math.max(p[1], startPoint[1])];
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = '#f2c230'; ctx.lineWidth = 2;
    ctx.strokeRect(box[0] * canvas.width, box[1] * canvas.height, (box[2] - box[0]) * canvas.width, (box[3] - box[1]) * canvas.height);
  });
  canvas.addEventListener('pointerup', async () => {
    startPoint = null;
    if (!box) return;
    try {
      await SF.api('/api/teach', { action: drawing, box, source, time: video.currentTime });
      $('#tMsg').textContent = drawing === 'area' ? 'Kill-feed area saved.' : 'Your name is saved.';
      status();
    } catch (e) { $('#tMsg').textContent = e.message; }
    canvas.hidden = true; ctx.clearRect(0, 0, canvas.width, canvas.height); drawing = '';
  });

  $('#tLoad').addEventListener('click', load);
  $('#tBrowse').addEventListener('click', async () => {
    try {
      const r = await SF.api('/api/pick', {});
      if (r.path) { $('#tSource').value = r.path; load(); }
      else if (r.unsupported) SF.toast('Paste the file path into the box.');
    } catch (e) { SF.toast(e.message); }
  });
  $('#tKnown').addEventListener('change', () => { if ($('#tKnown').value) { $('#tSource').value = $('#tKnown').value; load(); } });
  document.querySelectorAll('[data-seek]').forEach(b => b.addEventListener('click', () => {
    video.pause(); video.currentTime = Math.max(0, video.currentTime + +b.dataset.seek);
  }));
  $('#tMark').addEventListener('click', () => {
    if (!video.videoWidth) return SF.toast('Load the video first.');
    marks.push(Math.round(video.currentTime * 10) / 10); marks.sort((a, b) => a - b); renderMarks();
  });
  $('#tMarks').addEventListener('click', e => {
    const go = e.target.closest('[data-go]'), del = e.target.closest('[data-del]');
    if (go) { video.currentTime = +go.dataset.go; video.pause(); }
    if (del) { marks.splice(+del.dataset.del, 1); renderMarks(); }
  });
  $('#tArea').addEventListener('click', () => startDraw('area'));
  $('#tName').addEventListener('click', () => startDraw('name'));
  $('#tLearn').addEventListener('click', () => {
    if (!marks.length) return SF.toast('Mark at least one kill first. Four or more is best.');
    $('#tMsg').textContent = 'Learning... watch the progress strip.';
    SF.startTask('/api/teach', { action: 'learn', source, marks }, r => { $('#tMsg').textContent = r.teach.message; status(); }, 'Learning from your kills');
  });
  $('#tReset').addEventListener('click', async () => {
    if (!(await SF.ask('Forget what was taught (name, area, method)?'))) return;
    await SF.api('/api/teach', { action: 'reset' }); $('#tMsg').textContent = ''; status();
  });

  // ---- time range: typed (1:30, 90, 2m) or taken from the playing position ----
  const parseT = text => {
    text = String(text).trim().toLowerCase();
    if (!text) return null;
    if (text.includes(':')) return text.split(':').reduce((t, p) => t * 60 + (parseFloat(p) || 0), 0);
    const m = text.match(/^([\d.]+)\s*(m|min|minutes?)?$/);
    return m ? parseFloat(m[1]) * (m[2] ? 60 : 1) : null;
  };
  function syncRange() {
    const a = parseT($('#tRangeA').value), b = parseT($('#tRangeB').value);
    if (a !== null && b !== null && b > a) { SF.ctx.start = a; SF.ctx.end = b; } else { delete SF.ctx.start; delete SF.ctx.end; }
  }
  $('#tFrom').addEventListener('click', () => { $('#tRangeA').value = SF.tc(video.currentTime); syncRange(); });
  $('#tTo').addEventListener('click', () => { $('#tRangeB').value = SF.tc(video.currentTime); syncRange(); });
  ['#tRangeA', '#tRangeB'].forEach(id => $(id).addEventListener('input', syncRange));
  $('#tSend').addEventListener('click', async () => {
    syncRange();
    if (!source) return SF.toast('Load the video first.');
    if (SF.ctx.start === undefined) return SF.toast('Set a start and an end first (the end must be after the start).');
    try {
      const r = await SF.api('/api/chat', { text: 'send the selected part to the editor', context: SF.context() });
      (r.ui || []).forEach(u => { if (u.do === 'open') SF.setView(u.screen); });
      SF.toast(r.reply);
      if (SF.editorReload) SF.editorReload();
    } catch (e) { SF.toast(e.message); }
  });

  addEventListener('sf:view', async e => {
    if (e.detail !== 'teach') { video.pause(); return; }
    status();
    try {
      const { videos } = await SF.api('/api/videos');
      $('#tKnown').innerHTML = '<option value="">Choose a video found on this PC...</option>' +
        videos.map(v => `<option value="${SF.esc(v.path)}">${SF.esc(v.name)}</option>`).join('');
    } catch (err) { /* not important */ }
  });
  // ---- v0.24: kill pictures as references + frame-by-frame scan (see teach_refs.py; advisory only) ----
  async function refs() {
    try {
      const r = await SF.api('/api/teach_refs', { action: 'list' });
      $('#refList').innerHTML = r.refs.map(x => `<span>${SF.esc(x.file)} <button type="button" class="quiet" data-rd="${SF.esc(x.file)}" aria-label="Remove ${SF.esc(x.file)}">x</button></span>`).join('') || '<span>No pictures yet.</span>';
    } catch (e) { $('#refMsg').textContent = e.message; }
  }
  $('#refBrowse').addEventListener('click', async () => { try { const r = await SF.api('/api/pick', { kind: 'image' }); if (r.path) $('#refPath').value = r.path; else if (r.unsupported) SF.toast('Type or paste the picture path in the box.'); } catch (e) { SF.toast(e.message); } });
  $('#refAdd').addEventListener('click', async () => {
    const p = $('#refPath').value.trim(); if (!p) return SF.toast('Choose a picture first.');
    try { await SF.api('/api/teach_refs', { action: 'add', source: p, label: 'kill' }); $('#refPath').value = ''; SF.toast('Picture added.'); await refs(); } catch (e) { SF.toast(e.message); }
  });
  $('#refList').addEventListener('click', async e => { const b = e.target.closest('[data-rd]'); if (!b) return; try { await SF.api('/api/teach_refs', { action: 'remove', file: b.dataset.rd }); await refs(); } catch (err) { SF.toast(err.message); } });
  $('#refScan').addEventListener('click', async () => {
    if (!source) return SF.toast('Choose your example video above first.');
    const b = $('#refScan'); b.disabled = true; $('#refMsg').textContent = 'Scanning frame by frame...';
    try {
      const r = await SF.api('/api/teach_refs', { action: 'scan', source, start: $('#tRangeA').value || 0, end: $('#tRangeB').value || 0, step: 0.5 });
      $('#refMsg').textContent = r.frames.length + ' moments look like your pictures. Click a time to go there, then mark it if it is a kill.';
      $('#refFrames').innerHTML = r.frames.map(f => `<li><button type="button" class="quiet" data-go="${f.time}">${SF.tc(f.time)}</button> match ${Math.round(f.score * 100)}%</li>`).join('');
    } catch (e) { $('#refMsg').textContent = e.message; } finally { b.disabled = false; }
  });
  $('#refFrames').addEventListener('click', e => { const b = e.target.closest('[data-go]'); if (b) { video.currentTime = +b.dataset.go; video.pause(); } });
  addEventListener('sf:view', e => { if (e.detail === 'teach') refs(); });

  // ---- v0.24: effect packs from GitHub (see packs.py) ----
  // WHY: add open-source flames, stickers and sounds without copying files by hand.
  // HOW: "Look inside" downloads the repo zip on the PC, keeps only pictures / videos / sounds / fonts / colour tables,
  //      sorts them by name into Library tabs and lists them here. "Send to editor" makes the usable ones show up there.
  // HOW TO IMPROVE: thumbnails per item, and use fonts / colour tables / Lottie when the export can.
  const TAB = { looks: 'Looks', text: 'Text', effects: 'Effects', transitions: 'Transitions', stickers: 'Stickers', media: 'Media' };
  async function packs() {
    try {
      const { packs: list } = await SF.api('/api/packs', { action: 'list' });
      $('#packList').innerHTML = list.length ? list.map(p => `<div class="pack" data-id="${SF.esc(p.id)}"><b>${SF.esc(p.source.replace('https://github.com/', ''))}</b>
        <div class="packitems">${Object.entries(p.counts || {}).map(([k, n]) => `<span>${TAB[k] || k}: ${n}</span>`).join('') || '<span>No usable files found</span>'}</div>
        ${p.license ? `<details><summary>Licence (read it before you publish a video that uses these files)</summary><pre>${SF.esc(p.license)}</pre></details>` : '<p class="hint" style="margin:0">No LICENSE file found: you may not be allowed to reuse these files.</p>'}
        <div class="wrap"><button type="button" data-pk="send">${p.sent ? 'Remove from editor' : 'Send to editor'}</button><button type="button" class="quiet" data-pk="remove">Delete pack</button></div></div>`).join('')
        : '<p class="hint" style="margin:0">No packs yet.</p>';
    } catch (e) { $('#packMsg').textContent = e.message; }
  }
  $('#packScan').addEventListener('click', async () => {
    const url = $('#packUrl').value.trim(); if (!url) return SF.toast('Paste a GitHub link first.');
    const b = $('#packScan'); b.disabled = true; $('#packMsg').textContent = 'Downloading and looking inside...';
    try { const r = await SF.api('/api/packs', { action: 'scan', url }); $('#packMsg').textContent = 'Found ' + r.pack.items.length + ' files you can use or look at. Press "Send to editor" to add them to the Library.'; await packs(); }
    catch (e) { $('#packMsg').textContent = e.message; } finally { b.disabled = false; }
  });
  // v0.25: add your own file or zip (same safe sorting as a repo; nothing is run).
  $('#packLocal').addEventListener('click', async () => {
    const path = $('#packFile').value.trim(); if (!path) return SF.toast('Type or paste the path of your file first.');
    const b = $('#packLocal'); b.disabled = true; $('#packMsg').textContent = 'Looking at your file...';
    try { const r = await SF.api('/api/packs', { action: 'local', path }); $('#packMsg').textContent = 'Found ' + r.pack.items.length + ' item(s)' + (r.pack.analysed ? ', ' + r.pack.analysed + ' read by the picture AI.' : '. The picture AI is off (it needs the built-in or a local AI), so they were sorted by file type and name.') + ' Press "Send to editor" to add them to the Library.'; await packs(); }
    catch (e) { $('#packMsg').textContent = e.message; } finally { b.disabled = false; }
  });
  $('#packList').addEventListener('click', async e => {
    const b = e.target.closest('[data-pk]'); if (!b) return; const id = b.closest('.pack').dataset.id;
    try {
      if (b.dataset.pk === 'remove') { if (!(await SF.ask('Delete this pack and its files?'))) return; await SF.api('/api/packs', { action: 'remove', id }); }
      else { const on = b.textContent.startsWith('Send'); await SF.api('/api/packs', { action: 'send', id, on }); SF.toast(on ? 'Sent. Open the editor Library: stickers, effects and sounds from the pack are there.' : 'Removed from the editor.'); }
      if (SF.editorReload) SF.editorReload();
      await packs();
    } catch (err) { SF.toast(err.message); }
  });
  addEventListener('sf:view', e => { if (e.detail === 'teach') packs(); });
  SF.teachLoad = path => { $('#tSource').value = path; load(); };
})();
