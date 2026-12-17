// ================================================================ e-logbook and QSL card pop-ups
// The server keeps the log (logbook.py): every callsign the decoders hear, with frequency, mode, time
// and receiver. 📖 Log opens it over the map; each new station logged pops up as a vintage QSL card.
const lb = {open: false, view: 'heard', q: '', seen: new Set(), primed: false, t0: Date.now() / 1000, cards: 0};
const lbWrap = document.createElement('div'); lbWrap.id = 'lbWrap';
lbWrap.innerHTML = `<div id="logbook" class="lbBox"><div class="lbHead">
    <div class="lbTitle">E-LOGBOOK<small>stations heard · SWL log</small></div>
    <div class="lbTabs"><button class="tbtn on" data-v="heard">Heard</button><button class="tbtn" data-v="stations">Stations</button></div>
    <input id="lbQ" placeholder="Search call, country, band, receiver, words heard…">
    <a class="hw sm" id="lbCsv" title="Download the log as a spreadsheet (CSV)">CSV ↓</a>
    <a class="hw sm" id="lbAdif" title="Download the log as ADIF, for logging programs (marked as SWL: heard, not worked)">ADIF ↓</a>
    <button class="hw sm" id="lbClose" title="Close (Esc)">✕</button></div>
  <div id="lbBody"></div><div id="lbFoot"></div></div>
  <div id="qslStack"></div>`;
$('main').appendChild(lbWrap);
function lbPlace() {                       // cover the map only, not the radio
  const m = $('#map').getBoundingClientRect(), p = $('main').getBoundingClientRect();
  Object.assign(lbWrap.style, {top: (m.top - p.top) + 'px', left: (m.left - p.left) + 'px', width: m.width + 'px', height: m.height + 'px'});
}
window.addEventListener('resize', lbPlace); setInterval(lbPlace, 1500); lbPlace();

const utc = (t, date) => { const d = new Date(t * 1000).toISOString(); return date ? d.slice(0, 10) + ' ' + d.slice(11, 16) : d.slice(11, 16); };
const ago = t => { const s = Date.now() / 1000 - t; return s < 90 ? 'just now' : s < 5400 ? Math.round(s / 60) + ' min ago' : s < 129600 ? Math.round(s / 3600) + ' h ago' : Math.round(s / 86400) + ' d ago'; };
const fmtF = f => (f / 1000).toFixed(f % 1 ? 4 : 3) + ' MHz';
const rxShort = e => (e.rx_name || e.rx_host || '—').replace(/\s*\(.*$/, '').slice(0, 34);

function lbToggle(open = !lb.open) {
  lb.open = open; $('#logbook').classList.toggle('open', open); $('#logBtn').classList.toggle('on', open);
  if (open) { lbPlace(); lbLoad(); setTimeout(() => $('#lbQ').focus(), 50); }
}
$('#logBtn').onclick = () => lbToggle();
$('#lbClose').onclick = () => lbToggle(false);
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && lb.open) lbToggle(false);
  if (e.key === 'l' && !e.ctrlKey && !e.metaKey && !e.altKey && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) lbToggle();
});
document.querySelectorAll('.lbTabs .tbtn').forEach(b => b.onclick = () => {
  lb.view = b.dataset.v; document.querySelectorAll('.lbTabs .tbtn').forEach(x => x.classList.toggle('on', x === b)); lbLoad();
});
let lbT; $('#lbQ').oninput = e => { lb.q = e.target.value; clearTimeout(lbT); lbT = setTimeout(lbLoad, 250); };
function lbLinks() {
  const q = encodeURIComponent(lb.q);
  $('#lbCsv').href = `/api/logbook/export?fmt=csv&q=${q}`; $('#lbAdif').href = `/api/logbook/export?fmt=adif&q=${q}`;
}

async function lbLoad() {
  lbLinks();
  const d = await fetch(`/api/logbook?view=${lb.view}&q=${encodeURIComponent(lb.q)}`).then(r => r.json()).catch(() => null);
  if (!d) { $('#lbBody').innerHTML = '<p class="hint">Couldn\'t load the log.</p>'; return; }
  if (lb.view === 'stations') {
    const S = d.stations || [];
    $('#lbBody').innerHTML = S.length ? `<table class="lbT"><thead><tr><th>Call</th><th>Location</th><th>Heard</th><th>Bands</th><th>Modes</th><th>First</th><th>Last</th><th>Receivers</th></tr></thead><tbody>${S.map(s => `
      <tr data-call="${esc(s.call)}"><td class="c">${esc(s.call)}</td><td>${esc([s.city, s.country].filter(Boolean).join(', ') || '—')}${s.grid ? ` <span class="hint">${esc(s.grid)}</span>` : ''}</td>
      <td>${s.count}×</td><td>${esc(s.bands.join(' '))}</td><td>${esc(s.modes.join(' '))}</td><td>${utc(s.first, 1)}</td><td>${ago(s.last)}</td><td class="r">${esc(s.receivers.map(r => r.replace(/\s*\(.*$/, '').slice(0, 26)).join(', '))}</td></tr>
      <tr class="more" hidden><td colspan="8"><div class="clinks">${callLinks({call: s.call, loc: {uls: s.uls, lic: s.lic}})}${s.lat != null ? `<button class="hw sm" data-fly="${s.lat},${s.lon}">Show on map</button>` : ''}</div></td></tr>`).join('')}</tbody></table>`
      : lbEmpty();
    $('#lbFoot').textContent = `${S.length} station${S.length === 1 ? '' : 's'}`;
  } else {
    const E = d.entries || [];
    $('#lbBody').innerHTML = E.length ? `<table class="lbT"><thead><tr><th>UTC</th><th>Call</th><th>Freq</th><th>Band</th><th>Mode</th><th>×</th><th>Location</th><th>Receiver</th></tr></thead><tbody>${E.map(e => `
      <tr data-call="${esc(e.call)}"><td class="t">${utc(e.first, 1)}${e.last - e.first > 60 ? `<span class="hint">–${utc(e.last)}</span>` : ''}</td><td class="c">${esc(e.call)}</td>
      <td><a class="tune" data-f="${e.freq}" data-m="${esc(e.mode || '')}" title="Tune here">${fmtF(e.freq)}</a></td><td>${esc(e.band || '')}</td>
      <td>${esc((e.mode || '').toUpperCase())}${e.kind && !['voice'].includes(e.kind) ? ` <span class="hint">${esc(e.kind)}</span>` : ''}</td><td>${e.count}</td>
      <td>${esc([e.city, e.country].filter(Boolean).join(', ') || '—')}</td><td class="r" title="${esc(e.rx_name || e.rx_host || '')}">${esc(rxShort(e))}</td></tr>
      <tr class="more" hidden><td colspan="8">${(e.heard || []).map(h => `<div class="heard">“${esc(h)}”</div>`).join('')}
        <div class="clinks">${callLinks({call: e.call, loc: {uls: e.uls, lic: e.lic}})}${e.lat != null ? `<button class="hw sm" data-fly="${e.lat},${e.lon}">Show on map</button>` : ''}</div></td></tr>`).join('')}</tbody></table>`
      : lbEmpty();
    $('#lbFoot').textContent = `${E.length} entr${E.length === 1 ? 'y' : 'ies'} · one per station per channel per receiver; hearing it again within 10 min adds to the count`;
  }
}
const lbEmpty = () => `<p class="hint" style="padding:20px">${lb.q ? 'Nothing matches.' : 'Nothing logged yet. Every callsign the decoders pick out (speech, Morse, RTTY, FT8) lands here with its frequency, mode, time and the receiver that heard it.'}</p>`;
$('#lbBody').addEventListener('click', e => {
  const t = e.target.closest('a.tune');
  if (t) { if (t.dataset.m && MODE_STEP[t.dataset.m] != null) setMode(t.dataset.m); setFreq(+t.dataset.f); return; }
  const f = e.target.closest('[data-fly]');
  if (f) { const [a, b] = f.dataset.fly.split(','); lbToggle(false); map.flyTo([+a, +b], 6); return; }
  if (e.target.closest('a')) return;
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
      <tr><td>${day}</td><td>${hm}</td><td>${(e.freq / 1000).toFixed(3)}</td><td>${esc((e.kind === 'ft8' || e.kind === 'rtty' ? e.kind : e.mode || '').toUpperCase())}</td><td>${e.kind === 'cw' ? '5x9' : '5x'}</td></tr></table>
    <div class="qslVia">Heard via ${esc(rxShort(e))}${e.band ? ` · ${esc(e.band)}` : ''}</div>
    ${(e.heard || [])[0] ? `<div class="qslHeard">“${esc(e.heard[0].slice(0, 90))}”</div>` : ''}
    <div class="qslStamp">LOGGED<small>${esc(day)}</small></div>
    <div class="qslFoot">PSE QSL · TNX · 73</div>`;
  c.onclick = () => { lbToggle(true); c.classList.add('out'); setTimeout(() => c.remove(), 500); };
  const st = $('#qslStack'); st.appendChild(c);
  while (st.children.length > 3) st.firstChild.remove();
  setTimeout(() => { c.classList.add('out'); setTimeout(() => c.remove(), 600); }, 11000);
}
