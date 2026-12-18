// ================================================================ e-logbook and QSL card pop-ups
// The server keeps the log (logbook.py): every callsign the decoders hear, with frequency, mode, time
// and receiver. 📖 Log opens it over the map as a book; entries are hand-written on lined paper. You can
// write in what the decoder missed and strike out what it got wrong (with Undo). New stations pop up as QSL cards.
const lb = {open: false, busy: false, view: 'heard', q: '', seen: new Set(), primed: false, t0: Date.now() / 1000, cards: 0, undo: null};
const lbWrap = document.createElement('div'); lbWrap.id = 'lbWrap';
lbWrap.innerHTML = `<div id="logbook" class="book">
    <div class="bookCover"><div class="coverFront"><div class="coverFrame">
      <div class="coverTitle">STATION<br>LOG</div><div class="coverRule"></div>
      <div class="coverSub">OpenHuffDuff &middot; stations heard</div><div class="coverNo">VOL. I</div></div></div>
      <div class="coverBack"></div></div>
    <div class="bookPages">
      <div class="pageHead">
        <div class="pageTitle">Station Log<small>stations heard &middot; SWL</small></div>
        <div class="lbTabs"><button class="ink on" data-v="heard">Heard</button><button class="ink" data-v="stations">Stations</button></div>
        <input id="lbQ" placeholder="search call, country, band, receiver, words heard…">
        <button class="ink" id="lbAdd" title="Write in a station the decoder missed (n)">✎ Write entry</button>
        <a class="ink" id="lbCsv" title="Download the log as a spreadsheet (CSV)">CSV ↓</a>
        <a class="ink" id="lbAdif" title="Download the log as ADIF, for logging programs (marked as SWL: heard, not worked)">ADIF ↓</a>
        <button class="ink warn" id="lbReset" title="Erase every entry in the log (asks first; a backup is kept)">Reset log</button>
        <button class="ink x" id="lbClose" title="Close the book (Esc)">✕</button></div>
      <div id="lbConfirm"></div>
      <div id="lbBody"></div>
      <div id="lbFoot"></div>
      <div id="lbUndo"></div>
    </div>
  </div>
`;
$('main').appendChild(lbWrap);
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
const rxShort = e => (e.rx_name || e.rx_host || '—').replace(/\s*\(.*$/, '').slice(0, 34);

// the book: opening swings the cover open on its spine; closing swings it shut and slides the book away
function lbToggle(open = !lb.open) {
  if (lb.busy || open === lb.open) return;
  const b = $('#logbook'); lb.open = open; lb.busy = true; $('#logBtn').classList.toggle('on', open);
  if (open) {
    lbPlace(); lbLoad(); b.className = 'book shown';
    setTimeout(() => b.classList.add('opened'), 480);                // lands closed, then the cover opens
    setTimeout(() => { lb.busy = false; $('#lbQ').focus(); }, 1600);
  } else {
    lbForm(false); b.classList.remove('opened');                     // cover swings shut, book slides back
    setTimeout(() => { b.classList.add('leaving'); }, 1150);         // then the closed book is put away
    setTimeout(() => { b.className = 'book'; lb.busy = false; }, 1600);
  }
}
$('#logBtn').onclick = () => lbToggle();
$('#lbClose').onclick = () => lbToggle(false);
document.addEventListener('keydown', e => {
  if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) { if (e.key === 'Escape' && lb.open) { document.activeElement.blur(); if ($('#lbForm')) lbForm(false); else lbToggle(false); } return; }
  if (e.key === 'Escape' && lb.open) lbToggle(false);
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
  $('#lbBody').prepend(f);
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

async function lbLoad() {
  lbLinks();
  const d = await fetch(`/api/logbook?view=${lb.view}&q=${encodeURIComponent(lb.q)}`).then(r => r.json()).catch(() => null);
  const form = $('#lbForm');
  if (!d) { $('#lbBody').innerHTML = '<p class="hand dim">Couldn\'t open the log.</p>'; return; }
  let html;
  if (lb.view === 'stations') {
    const S = d.stations || [];
    html = S.length ? `<table class="lbT"><thead><tr><th>Call</th><th>Location</th><th>Heard</th><th>Bands</th><th>Modes</th><th>First</th><th>Last</th><th>Receivers</th></tr></thead><tbody>${S.map(s => `
      <tr data-call="${esc(s.call)}"><td class="c">${esc(s.call)}</td><td>${esc([s.city, s.country].filter(Boolean).join(', ') || '—')}${s.grid ? ` <span class="dim">${esc(s.grid)}</span>` : ''}</td>
      <td>${s.count}×</td><td>${esc(s.bands.join(' '))}</td><td>${esc(s.modes.join(', '))}</td><td>${utc(s.first, 1)}</td><td>${ago(s.last)}</td><td class="r">${esc(s.receivers.map(r => r.replace(/\s*\(.*$/, '').slice(0, 26)).join(', '))}</td></tr>
      <tr class="more" hidden><td colspan="8"><div class="clinks">${callLinks({call: s.call, loc: {uls: s.uls, lic: s.lic}})}${s.lat != null ? `<button class="ink" data-fly="${s.lat},${s.lon}">Show on map</button>` : ''}</div></td></tr>`).join('')}</tbody></table>`
      : lbEmpty();
    $('#lbFoot').textContent = `${S.length} station${S.length === 1 ? '' : 's'} in the book`;
  } else {
    const E = d.entries || [];
    html = E.length ? `<table class="lbT"><thead><tr><th>Date · UTC</th><th>Call</th><th>Freq</th><th>Band</th><th>Mode</th><th>×</th><th>Location</th><th>Receiver</th><th></th></tr></thead><tbody>${E.map(e => `
      <tr data-call="${esc(e.call)}" data-id="${esc(e.id)}" class="${e.id === lb.fresh ? 'fresh' : ''}${e.manual ? ' manual' : ''}"><td class="t">${utc(e.first, 1)}${e.last - e.first > 60 ? `<span class="dim">–${utc(e.last)}</span>` : ''}</td><td class="c">${esc(e.call)}</td>
      <td><a class="tune" data-f="${e.freq}" data-m="${esc(e.mode || '')}" title="Tune here">${fmtF(e.freq)}</a></td><td>${esc(e.band || '')}</td>
      <td>${esc(e.op_mode || (e.mode || '').toUpperCase())}${e.kind === 'manual' ? ' <span class="dim">✎</span>' : ''}</td><td>${e.count}</td>
      <td>${esc([e.city, e.country].filter(Boolean).join(', ') || '—')}</td><td class="r" title="${esc(e.rx_name || e.rx_host || '')}">${esc(rxShort(e))}</td>
      <td class="del"><button title="Strike out this entry (the decoder got it wrong)" data-del="${esc(e.id)}">✕</button></td></tr>
      <tr class="more" hidden><td colspan="9">${(e.heard || []).map(h => `<div class="heard">“${esc(h)}”</div>`).join('')}
        <div class="clinks">${callLinks({call: e.call, loc: {uls: e.uls, lic: e.lic}})}${e.lat != null ? `<button class="ink" data-fly="${e.lat},${e.lon}">Show on map</button>` : ''}</div></td></tr>`).join('')}</tbody></table>`
      : lbEmpty();
    $('#lbFoot').textContent = `${E.length} entr${E.length === 1 ? 'y' : 'ies'} · one line per station per channel per receiver; hearing it again within 10 min adds to the count · ✎ = written in by hand`;
  }
  $('#lbBody').innerHTML = html;
  if (form) $('#lbBody').prepend(form);
  lb.fresh = null;
}
const lbEmpty = () => `<p class="hand dim" style="padding:10px 0 0 6px">${lb.q ? 'Nothing matches.' : 'Nothing written in yet. Every callsign the decoders pick out (speech, Morse, RTTY, FT8) lands here with its frequency, mode, time and the receiver that heard it. Use ✎ Write entry for anything they missed.'}</p>`;
$('#lbBody').addEventListener('click', e => {
  const del = e.target.closest('[data-del]');
  if (del) { lbRemove(del.dataset.del, del.closest('tr')); return; }
  const t = e.target.closest('a.tune');
  if (t) { if (t.dataset.m && MODE_STEP[t.dataset.m] != null) setMode(t.dataset.m); setFreq(+t.dataset.f); return; }
  const f = e.target.closest('[data-fly]');
  if (f) { const [a, b] = f.dataset.fly.split(','); lbToggle(false); map.flyTo([+a, +b], 6); return; }
  if (e.target.closest('a,input,select,button,#lbForm')) return;
  const tr = e.target.closest('tr[data-call]');
  if (tr && tr.nextElementSibling) tr.nextElementSibling.hidden = !tr.nextElementSibling.hidden;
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
  if (fresh.length && lb.open) lbLoad();
}
setInterval(lbWatch, 4000); lbWatch();

const QSL_INK = ['#b3262d', '#1f4e8c', '#1d6b4a', '#7a2f8f', '#b5561c'];
function qsl(e) {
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
    <div class="qslTo">Radio <b>OPENHUFFDUFF</b> confirms reception of your signal</div>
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
lbWrap.addEventListener('click', ev => { if (ev.target === lbWrap && $('#logbook').classList.contains('opened')) lbToggle(false); });
