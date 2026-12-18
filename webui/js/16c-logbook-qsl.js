// ================================================================ e-logbook and QSL card pop-ups
// The server keeps the log (logbook.py): every callsign the decoders hear, with frequency, mode, time
// and receiver. 📖 Log opens it over the map as a book; entries are hand-written on lined paper. You can
// write in what the decoder missed and strike out what it got wrong (with Undo). New stations pop up as QSL cards.
const lb = {open: false, busy: false, view: 'heard', q: '', seen: new Set(), primed: false, t0: Date.now() / 1000, cards: 0, undo: null};
const lbWrap = document.createElement('div'); lbWrap.id = 'lbWrap';
lbWrap.innerHTML = `<div id="lbBar" class="book">
      <div class="pageHead">
        <div class="pageTitle">Station Log<small>stations heard &middot; SWL</small></div>
        <div class="lbTabs"><button class="ink on" data-v="heard">Heard</button><button class="ink" data-v="stations">Stations</button></div>
        <input id="lbQ" placeholder="search call, country, band, receiver, words heard…">
        <button class="ink" id="lbAdd" title="Write in a station the decoder missed (n)">✎ Write entry</button>
        <a class="ink" id="lbCsv" title="Download the log as a spreadsheet (CSV)">CSV ↓</a>
        <a class="ink" id="lbAdif" title="Download the log as ADIF, for logging programs (marked as SWL: heard, not worked)">ADIF ↓</a>
        <button class="ink warn" id="lbReset" title="Erase every entry in the log (asks first; a backup is kept)">Reset log</button>
        <span id="lbPageNo"></span>
        <button class="ink x" id="lbClose" title="Close the book (Esc)">✕</button></div>
      <div id="lbConfirm"></div>
      <div id="lbFormBox"></div>
    </div>
    <div id="lbStage" class="closed"><div id="lbFlip"></div>
      <button class="lbTurn prev" title="Previous page (←)">‹</button><button class="lbTurn next" title="Next page (→)">›</button></div>
    <div id="lbDetail" class="book"></div>
    <div id="lbUndo"></div>`;
document.body.appendChild(lbWrap);
// QSL cards stack down the right side of the whole window, newest on top; ✕ dismisses one, the chip all
const qslStack = document.createElement('div'); qslStack.id = 'qslStack';
qslStack.innerHTML = '<button id="qslClear" title="Dismiss all cards">✕ dismiss all</button>';
document.body.appendChild(qslStack);
$('#qslClear').onclick = () => { for (const c of [...qslStack.querySelectorAll('.qsl')]) qslGone(c); };
function qslGone(c) { if (c.classList.contains('out')) return; c.classList.add('out'); setTimeout(() => { c.remove(); qslCount(); }, 550); }
function qslCount() { qslStack.classList.toggle('many', qslStack.querySelectorAll('.qsl:not(.out)').length > 1); }
function lbPlace() {}                      // the book now covers the whole window (fixed in CSS)
document.body.appendChild(lbWrap);

const utc = (t, date) => { const d = new Date(t * 1000).toISOString(); return date ? d.slice(0, 10) + ' ' + d.slice(11, 16) : d.slice(11, 16); };
const ago = t => { const s = Date.now() / 1000 - t; return s < 90 ? 'just now' : s < 5400 ? Math.round(s / 60) + ' min ago' : s < 129600 ? Math.round(s / 3600) + ' h ago' : Math.round(s / 86400) + ' d ago'; };
const fmtF = f => (f / 1000).toFixed(f % 1 ? 4 : 3) + ' MHz';
const rxShort = e => (e.rx_name || e.rx_host || '—').replace(/\s*\(.*$/, '').replace(/^[\s\d.,\-–]*(k|M)Hz\b\s*(SDR|KiwiSDR|receiver)?[\s,:;\-–|]*/i, '').slice(0, 34) || '—';

// the book: StPageFlip (vendored) turns real HTML pages. Opening shows the closed cover, then flips it open;
// closing turns back to the cover and puts the book away.
function lbToggle(open = !lb.open) {
  if (lb.busy || open === lb.open) return;
  lb.open = open; lb.busy = true; $('#logBtn').classList.toggle('on', open);
  if (open) {
    lb.page = 0; lbWrap.classList.add('open');
    lbLoad(true).then(() => {
      setTimeout(() => { if (lb.pf && lb.open) { $('#lbStage').classList.remove('closed'); lb.pf.flipNext('bottom'); } }, 650);
      setTimeout(() => { lb.busy = false; }, 1700);
    });
  } else {
    lbForm(false); lbDetail(null);
    const away = () => { lbWrap.classList.add('leaving'); setTimeout(() => { lbWrap.classList.remove('open', 'leaving'); lb.busy = false; }, 450); };
    if (lb.pf && lb.pf.getCurrentPageIndex() > 0) {
      lb.pf.flip(0, 'bottom');
      setTimeout(() => $('#lbStage').classList.add('closed'), 500);
      setTimeout(away, 1250);
    } else away();
  }
}
$('#logBtn').onclick = () => lbToggle();
$('#lbClose').onclick = () => lbToggle(false);
document.addEventListener('keydown', e => {
  if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) { if (e.key === 'Escape' && lb.open) { document.activeElement.blur(); if ($('#lbForm')) lbForm(false); else lbToggle(false); } return; }
  if (e.key === 'Escape' && lb.open) lbToggle(false);
  if (lb.open && lb.pf && !lb.busy && (e.key === 'ArrowRight' || e.key === 'PageDown')) { e.preventDefault(); e.stopPropagation(); lbTurn(1); return; }
  if (lb.open && lb.pf && !lb.busy && (e.key === 'ArrowLeft' || e.key === 'PageUp')) { e.preventDefault(); e.stopPropagation(); lbTurn(-1); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === 'l') lbToggle();
  if (e.key === 'n' && lb.open) { e.preventDefault(); lbForm(true); }
});
document.querySelectorAll('.pageHead .lbTabs .ink').forEach(b => b.onclick = () => {
  lb.view = b.dataset.v; document.querySelectorAll('.pageHead .lbTabs .ink').forEach(x => x.classList.toggle('on', x === b)); lbLoad();
});
let lbT; $('#lbQ').oninput = e => { lb.q = e.target.value; clearTimeout(lbT); lbT = setTimeout(lbLoad, 250); };
function lbLinks() {
  const q = encodeURIComponent(lb.q);
  $('#lbCsv').href = `/api/logbook/export?fmt=csv&q=${q}`; $('#lbAdif').href = `/api/logbook/export?fmt=adif&q=${q}`;
}

// ---------------- writing an entry in by hand
$('#lbAdd').onclick = () => lbForm(!$('#lbForm'));
function lbForm(show) {
  const old = $('#lbForm'); if (old) old.remove(); $('#lbAdd').classList.toggle('on', !!show);
  if (!show) return;
  if (lb.view !== 'heard') { lb.view = 'heard'; document.querySelectorAll('.pageHead .lbTabs .ink').forEach(x => x.classList.toggle('on', x.dataset.v === 'heard')); lbLoad(); }
  const now = new Date(), iso = now.toISOString();
  const f = document.createElement('div'); f.id = 'lbForm';
  f.innerHTML = `<div class="fRow">
      <label>Date / UTC<input id="lfAt" type="datetime-local" step="60" value="${iso.slice(0, 16)}"></label>
      <label>Call<input id="lfCall" placeholder="W1AW" autocomplete="off" spellcheck="false"></label>
      <label>kHz<input id="lfFreq" type="number" step="0.01" value="${st.freq.toFixed(2)}"></label>
      <label>Mode<select id="lfMode">${['am', 'usb', 'lsb', 'cw', 'nbfm', 'ft8', 'ft4', 'wspr', 'rtty', 'psk31', 'js8', 'other'].map(m => `<option ${m === st.mode ? 'selected' : ''}>${m.toUpperCase()}</option>`).join('')}</select></label>
      <label class="wide">Receiver<input id="lfRx" value="${esc(st.rx ? st.rx.name.replace(/\s*\(.*?\)/g, '').slice(0, 60) : '')}" placeholder="(none)" data-host="${esc(st.rx ? st.rx.host : '')}"></label></div>
    <div class="fRow"><label class="wide">Notes<input id="lfNote" placeholder="what you heard: name, QTH, report, words…"></label>
      <button class="ink" id="lfSave">Write it in</button><button class="ink" id="lfCancel">Cancel</button><span id="lfErr"></span></div>`;
  $('#lbFormBox').append(f);
  $('#lfCall').focus();
  $('#lfCancel').onclick = () => lbForm(false);
  $('#lfRx').oninput = e => { e.target.dataset.host = ''; };
  const save = async () => {
    const call = $('#lfCall').value.trim().toUpperCase(), freq = parseFloat($('#lfFreq').value);
    if (!/^[A-Z0-9/]{3,}$/.test(call)) { $('#lfErr').textContent = 'Enter a callsign.'; $('#lfCall').focus(); return; }
    if (!(freq > 0)) { $('#lfErr').textContent = 'Enter the frequency in kHz.'; return; }
    const at = $('#lfAt').value ? Date.parse($('#lfAt').value + 'Z') / 1000 : null;
    const host = $('#lfRx').dataset.host || null, note = $('#lfNote').value;
    const r = await fetch('/api/logbook/add', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({call, freq, mode: $('#lfMode').value.toLowerCase(), host, note: host || !$('#lfRx').value ? note : (note ? note + ' · ' : '') + 'via ' + $('#lfRx').value, at})}).then(x => x.json()).catch(() => ({error: 'server not answering'}));
    if (r.error) { $('#lfErr').textContent = r.error; return; }
    lb.seen.add(r.entry.id); lb.fresh = r.entry.id;
    lbForm(false); lbLoad();
  };
  $('#lfSave').onclick = save;
  f.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); save(); } });
}

// ---------------- striking out an entry (with Undo)
async function lbRemove(id, tr) {
  tr.classList.add('struck');
  await new Promise(r => setTimeout(r, 650));
  const r = await fetch('/api/logbook/remove', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id})}).then(x => x.json()).catch(() => ({}));
  if (!r.removed) { tr.classList.remove('struck'); return; }
  lb.undo = r.removed; lbLoad();
  const u = $('#lbUndo');
  u.innerHTML = `Struck out <b>${esc(r.removed.call)}</b> &middot; <a id="lbUndoA">Undo</a>`; u.classList.add('show');
  clearTimeout(lb.undoT); lb.undoT = setTimeout(() => { u.classList.remove('show'); lb.undo = null; }, 8000);
  $('#lbUndoA').onclick = async () => {
    if (!lb.undo) return;
    await fetch('/api/logbook/restore', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({entry: lb.undo})});
    lb.fresh = lb.undo.id; lb.undo = null; u.classList.remove('show'); lbLoad();
  };
}

function lbGeom() {             // the spread fills the window below the toolbar, leaving room for the turn buttons
  const bar = $('#lbBar').offsetHeight || 56;
  const W = innerWidth - 56 - 100, H = innerHeight - 34 - 14 - bar;
  const pw = Math.max(300, Math.floor(W / 2)), ph = Math.max(320, Math.floor(H));
  return {pw, ph, rows: Math.max(4, Math.floor((ph - 112) / 28))};
}
const lbPaper = (cls, inner, n) => `<div class="lbPage paper ${cls}"><div class="pgIn">${inner}</div>${n ? `<div class="pgNo">— ${n} —</div>` : ''}</div>`;
async function lbLoad(rebuild) {
  lbLinks();
  const d = await fetch(`/api/logbook?view=${lb.view}&q=${encodeURIComponent(lb.q)}`).then(r => r.json()).catch(() => null);
  const g = lbGeom();
  lb.info = {}; lb.pinData = {};
  let head, rows, title;
  if (!d) { head = ''; rows = []; title = "Couldn't open the log."; }
  else if (lb.view === 'stations') {
    const S = d.stations || [];
    title = `${S.length} station${S.length === 1 ? '' : 's'} heard`;
    head = '<tr><th>Call</th><th>Location</th><th>Heard</th><th>Bands</th><th>Modes</th><th>First</th><th>Last</th><th>Receivers</th></tr>';
    lb.rowT = null;
    for (const s of S) if (s.lat != null) lb.pinData[s.call] = {call: s.call, lat: s.lat, lon: s.lon, where: [s.city, s.country].filter(Boolean).join(', '),
      rx: st.rx ? {lat: st.rx.lat, lon: st.rx.lon, name: (st.rx.name || '').replace(/\s*\(.*$/, '').slice(0, 40)} : null};
    rows = S.map(s => {
      lb.info[s.call] = `<div class="clinks">${callLinks({call: s.call, loc: {uls: s.uls, lic: s.lic}})}${s.lat != null ? `<button class="ink" data-pin="${esc(s.call)}">📌 Show on map</button>` : ''}</div>`;
      return `<tr data-call="${esc(s.call)}" data-k="${esc(s.call)}"><td class="c">${esc(s.call)}</td><td>${esc([s.city, s.country].filter(Boolean).join(', ') || '—')}${s.grid ? ` <span class="dim">${esc(s.grid)}</span>` : ''}</td>
        <td>${s.count}×</td><td>${esc(s.bands.join(' '))}</td><td>${esc(s.modes.join(', '))}</td><td>${utc(s.first, 1)}</td><td>${ago(s.last)}</td><td class="r">${esc(s.receivers.map(r => r.replace(/\s*\(.*$/, '').slice(0, 26)).join(', '))}</td></tr>`;
    });
  } else {
    const E = d.entries || [];
    title = `${E.length} entr${E.length === 1 ? 'y' : 'ies'}`;
    head = '<tr><th>UTC</th><th>Call</th><th>kHz</th><th>Band</th><th>Mode</th><th>×</th><th>Location</th><th>Receiver</th><th></th></tr>';
    lb.rowT = E.map(e => e.first);
    for (const e of E) if (e.lat != null) {
      const rx = RX.find(r => r.host === e.rx_host);
      lb.pinData[e.id] = {call: e.call, lat: e.lat, lon: e.lon, where: [e.city, e.country].filter(Boolean).join(', '), freq: e.freq,
                          rx: rx ? {lat: rx.lat, lon: rx.lon, name: (e.rx_name || rx.name || '').replace(/\s*\(.*$/, '').slice(0, 40)} : null};
    }
    rows = E.map(e => {
      lb.info[e.id] = `<div class="dHead"><b>${esc(e.call)}</b> · ${fmtF(e.freq)} · ${esc(e.op_mode || '')}</div>${(e.heard || []).map(h => `<div class="heard">“${esc(h)}”</div>`).join('')}
        <div class="clinks">${callLinks({call: e.call, loc: {uls: e.uls, lic: e.lic}})}${e.lat != null ? `<button class="ink" data-pin="${esc(e.id)}">📌 Show on map</button>` : ''}</div>`;
      return `<tr data-call="${esc(e.call)}" data-id="${esc(e.id)}" data-k="${esc(e.id)}" class="${e.id === lb.fresh ? 'fresh' : ''}${e.manual ? ' manual' : ''}"><td class="t" title="${utc(e.first, 1)}${e.last - e.first > 60 ? ' – ' + utc(e.last) : ''} UTC">${utc(e.first)}</td><td class="c">${esc(e.call)}</td>
        <td><a class="tune" data-f="${e.freq}" data-m="${esc(e.mode || '')}" title="${fmtF(e.freq)}: tune here">${(+e.freq).toFixed(1)}</a></td><td>${esc(e.band || '')}</td>
        <td>${esc(e.op_mode || (e.mode || '').toUpperCase())}${e.kind === 'manual' ? ' <span class="dim">✎</span>' : ''}</td><td>${e.count}</td>
        <td title="${esc([e.city, e.country].filter(Boolean).join(', '))}">${esc([e.city, e.country].filter(Boolean).join(', ') || '—')}</td><td class="r" title="${esc(e.rx_name || e.rx_host || '')}">${esc(rxShort(e))}</td>
        <td class="del"><button title="Strike out this entry (the decoder got it wrong)" data-del="${esc(e.id)}">✕</button></td></tr>`;
    });
  }
  // pages: front cover, the ruled pages (an even number, so the back cover closes the book), back cover
  const el = html => { const t = document.createElement('div'); t.innerHTML = html.trim(); return t.firstChild; };
  const pages = [el(`<div class="lbPage lbCoverF" data-density="hard"><div class="coverFront"><div class="coverFrame">
      <div class="coverTitle">STATION<br>LOG</div><div class="coverRule"></div>
      <div class="coverSub">OpenHuffDuff &middot; stations heard</div><div class="coverNo">VOL. I</div></div></div></div>`)];
  const chunks = [];
  for (let i = 0; i < rows.length; i += g.rows) chunks.push(rows.slice(i, i + g.rows));
  if (!chunks.length) chunks.push(null);
  if (chunks.length % 2) chunks.push(undefined);
  chunks.forEach((c, i) => {
    const side = i % 2 ? 'pR' : 'pL', n = i + 1;
    let when = '';
    if (lb.rowT && c) {             // the dates this page covers, in the header, so each line only needs the time
      const T = lb.rowT.slice(i * g.rows, i * g.rows + c.length), day = t => new Date(t * 1000).toLocaleDateString('en-GB', {timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric'});
      const a = day(Math.min(...T)), b = day(Math.max(...T)); when = a === b ? a : b + ' – ' + a;
    }
    const top = `<div class="pgHead"><span>${lb.view === 'stations' ? 'Stations heard' : 'Station log'}${when ? ' &middot; ' + esc(when) : ''}</span><span>${n === 1 ? esc(title) : ''}</span></div>`;
    const tc = lb.view === 'stations' ? 'lbT st' : 'lbT';
    const body = c === null ? `<table class="${tc}"><thead>${head}</thead></table>${lbEmpty()}` : c === undefined ? '' : `<table class="${tc}"><thead>${head}</thead><tbody>${c.join('')}</tbody></table>`;
    pages.push(el(lbPaper(side, top + body, c === undefined ? '' : n)));
  });
  pages.push(el(`<div class="lbPage lbCoverB" data-density="hard"><div class="coverBackOut"></div></div>`));
  // build or update the book
  const key = g.pw + 'x' + g.ph;
  if (rebuild || !lb.pf || lb.key !== key) {
    const keep = rebuild ? 0 : (lb.pf ? lb.pf.getCurrentPageIndex() : 0);
    if (lb.pf) { try { lb.pf.destroy(); } catch (x) {} }
    $('#lbStage').querySelectorAll('#lbFlip, .stf__parent').forEach(x => x.remove());
    const host = document.createElement('div'); host.id = 'lbFlip'; $('#lbStage').prepend(host);
    lb.key = key;
    lb.pf = new St.PageFlip(host, {width: g.pw, height: g.ph, size: 'fixed', showCover: true, usePortrait: false, autoSize: true,
      drawShadow: true, maxShadowOpacity: 0.55, flippingTime: 950, disableFlipByClick: true, mobileScrollSupport: false,
      startPage: Math.min(keep, pages.length - 1)});
    lb.pf.on('flip', e => { lb.page = e.data; lbPageNo(); $('#lbStage').classList.toggle('closed', e.data === 0); });
    lb.pf.loadFromHTML(pages);
    $('#lbStage').style.width = (g.pw * 2) + 'px'; $('#lbStage').style.height = g.ph + 'px';
  } else {
    const cur = lb.pf.getCurrentPageIndex();
    lb.pf.updateFromHtml(pages);
    if (cur && cur < pages.length) lb.pf.turnToPage(cur);
  }
  lb.pages = pages.length; lbPageNo();
  lb.fresh = null;
}
function lbPageNo() {
  const n = lb.pages - 2, p = lb.pf ? lb.pf.getCurrentPageIndex() : 0;
  $('#lbPageNo').textContent = !p ? '' : p >= lb.pages - 1 ? 'end of the book' : `pages ${p}–${Math.min(p + 1, n)} of ${n}`;
}
function lbTurn(dir) { if (!lb.pf) return; if (dir > 0) lb.pf.flipNext('bottom'); else lb.pf.flipPrev('bottom'); }
$('#lbStage').querySelector('.lbTurn.prev').onclick = () => lbTurn(-1);
$('#lbStage').querySelector('.lbTurn.next').onclick = () => lbTurn(1);
let lbRs; window.addEventListener('resize', () => { if (!lb.open) return; clearTimeout(lbRs); lbRs = setTimeout(() => lbLoad(false), 400); });
// details of an entry: a slip of paper beside the row
function lbDetail(tr, ev) {
  const box = $('#lbDetail');
  if (!tr || box.dataset.k === tr.dataset.k) { box.classList.remove('on'); box.dataset.k = ''; return; }
  box.dataset.k = tr.dataset.k; box.innerHTML = lb.info[tr.dataset.k] || ''; box.classList.add('on');
  const r = tr.getBoundingClientRect();
  box.style.left = Math.min(innerWidth - 440, Math.max(10, ev ? ev.clientX - 60 : r.left + 40)) + 'px';
  box.style.top = Math.min(innerHeight - box.offsetHeight - 10, r.bottom + 6) + 'px';
}
const lbEmpty = () => `<p class="hand dim" style="padding:10px 0 0 6px">${lb.q ? 'Nothing matches.' : 'Nothing written in yet. Every callsign the decoders pick out (speech, Morse, RTTY, FT8) lands here with its frequency, mode, time and the receiver that heard it. Use ✎ Write entry for anything they missed.'}</p>`;
$('#lbStage').addEventListener('click', e => {
  const del = e.target.closest('[data-del]');
  if (del) { lbRemove(del.dataset.del, del.closest('tr')); return; }
  const t = e.target.closest('a.tune');
  if (t) { if (t.dataset.m && MODE_STEP[t.dataset.m] != null) setMode(t.dataset.m); setFreq(+t.dataset.f); return; }
  if (e.target.closest('a,input,select,button')) return;
  const tr = e.target.closest('tr[data-k]');
  if (tr) lbDetail(tr, e);
});
$('#lbDetail').addEventListener('click', e => {
  const f = e.target.closest('[data-pin]');
  if (f && lb.pinData[f.dataset.pin]) { const p = lb.pinData[f.dataset.pin]; pinCall(p); lbToggle(false);
    if (p.rx) map.flyToBounds(L.latLngBounds([[p.lat, p.lon], [p.rx.lat, p.rx.lon]]).pad(0.3), {maxZoom: 6}); else map.flyTo([p.lat, p.lon], 6); }
});

// ---------------- new entries pop up as QSL cards
async function lbWatch() {
  const d = await fetch('/api/logbook?limit=30').then(r => r.json()).catch(() => null);
  if (!d) return;
  const fresh = [];
  for (const e of d.entries || []) {
    if (!lb.seen.has(e.id)) { lb.seen.add(e.id); if (lb.primed && e.first > lb.t0 - 120) fresh.push(e); }
  }
  lb.primed = true;
  fresh.reverse().slice(-3).forEach((e, i) => setTimeout(() => qsl(e), i * 900));
  if (fresh.length && lb.open && !lb.busy) lbLoad();
}
setInterval(lbWatch, 4000); lbWatch();

const QSL_INK = ['#b3262d', '#1f4e8c', '#1d6b4a', '#7a2f8f', '#b5561c'];
// QSL cards key: on by default, remembered
lb.qslOn = localStorage.getItem('qslCards') !== '0';
$('#qslBtn').classList.toggle('on', lb.qslOn);
$('#qslBtn').onclick = () => {
  lb.qslOn = !lb.qslOn; localStorage.setItem('qslCards', lb.qslOn ? '1' : '0'); $('#qslBtn').classList.toggle('on', lb.qslOn);
  if (!lb.qslOn) qslStack.querySelectorAll('.qsl:not(.out)').forEach(qslGone);
};
function qsl(e) {
  if (!lb.qslOn) return;
  // details (country, grid) arrive a moment after the entry: wait briefly for them
  if (!e.country && !e._waited) { e._waited = 1; setTimeout(async () => {
    const d = await fetch('/api/logbook?limit=30').then(r => r.json()).catch(() => null);
    qsl(Object.assign(e, ((d && d.entries) || []).find(x => x.id === e.id) || {}));
  }, 2500); return; }
  const ink = QSL_INK[[...e.call].reduce((a, c) => a + c.charCodeAt(0), 0) % QSL_INK.length];
  const c = document.createElement('div'); c.className = 'qsl';
  c.style.setProperty('--ink', ink); c.style.setProperty('--tilt', (Math.random() * 6 - 3).toFixed(1) + 'deg');
  const dt = new Date(e.first * 1000);
  const day = dt.toISOString().slice(0, 10), hm = dt.toISOString().slice(11, 16);
  const where = [e.city, e.country].filter(Boolean).join(' · ');
  c.innerHTML = `<div class="qslCorner">SWL REPORT</div>
    <div class="qslCall">${esc(e.call)}</div>
    <div class="qslWhere">${esc(where || 'Location unknown')}${e.grid ? ` · Grid ${esc(e.grid)}` : ''}</div>
    <div class="qslTo">${myStation.call ? `<b>${esc(myStation.call)}</b>${myStation.grid ? ' · ' + esc(myStation.grid) : ''}` : 'Radio <b>OPENHUFFDUFF</b>'} confirms reception of your signal</div>
    <table class="qslGrid"><tr><th>DATE</th><th>UTC</th><th>MHz</th><th>MODE</th><th>RST</th></tr>
      <tr><td>${day}</td><td>${hm}</td><td>${(e.freq / 1000).toFixed(3)}</td><td>${esc((e.op_mode || (e.mode || '').toUpperCase()).replace(' (digital)', '').replace(/^SSB voice \((\w+)\)$/, 'SSB'))}</td><td>${e.kind === 'cw' ? '5x9' : '5x'}</td></tr></table>
    <div class="qslVia">Heard via ${esc(rxShort(e))}${e.band ? ` · ${esc(e.band)}` : ''}</div>
    ${(e.heard || [])[0] ? `<div class="qslHeard">“${esc(e.heard[0].slice(0, 90))}”</div>` : ''}
    <div class="qslStamp">LOGGED<small>${esc(day)}</small></div>
    <div class="qslFoot">PSE QSL · TNX · 73</div>
    <button class="qslX" title="Dismiss">✕</button>`;
  c.onclick = ev => { if (ev.target.closest('.qslX')) { ev.stopPropagation(); qslGone(c); return; } lbToggle(true); qslGone(c); };
  c.onmouseenter = () => clearTimeout(c._t);                          // hovering keeps a card up
  c.onmouseleave = () => { c._t = setTimeout(() => qslGone(c), 6000); };
  $('#qslClear').after(c);                                             // newest at the top
  // as many as fit down the window; the oldest go first
  const cards = [...qslStack.querySelectorAll('.qsl:not(.out)')];
  let room = qslStack.clientHeight - 40;
  for (const k of cards) { room -= (k.offsetHeight || 260) + 10; if (room < 0 && k !== c) qslGone(k); }
  qslCount();
  c._t = setTimeout(() => qslGone(c), 20000);
}

// Reset the log: asks on the page first; the server keeps a backup file of the old log
$('#lbReset').onclick = async () => {
  const box = $('#lbConfirm');
  if (box.classList.contains('on')) { box.classList.remove('on'); return; }
  const d = await fetch('/api/logbook?limit=100000').then(r => r.json()).catch(() => null);
  const n = d && d.entries ? d.entries.length : 0;
  box.innerHTML = n ? `<b>Erase all ${n} entr${n === 1 ? 'y' : 'ies'} from the log?</b> This can't be undone here; a backup copy of the old log is kept in the data folder.
      <button class="ink warn" id="lbResetYes">Yes, erase the log</button><button class="ink" id="lbResetNo">Cancel</button>`
    : 'The log is already empty. <button class="ink" id="lbResetNo">OK</button>';
  box.classList.add('on');
  $('#lbResetNo').onclick = () => box.classList.remove('on');
  const yes = $('#lbResetYes');
  if (yes) yes.onclick = async () => {
    yes.disabled = true;
    const r = await fetch('/api/logbook/reset', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({confirm: 'erase'})}).then(r => r.json()).catch(() => null);
    box.innerHTML = r && !r.error ? `Log erased (${r.removed} entries).${r.backup ? ` Backup: <code>data/${esc(r.backup)}</code>` : ''}` : 'Could not erase the log.';
    setTimeout(() => box.classList.remove('on'), 6000);
    for (const c of [...document.querySelectorAll('#qslStack .qsl')]) qslGone(c);
    lbLoad();
  };
};
// clicking the dimmed window around the open book closes it
lbWrap.addEventListener('click', ev => { if ((ev.target === lbWrap || ev.target.id === 'lbStage') && lb.open && !lb.busy) lbToggle(false); });
