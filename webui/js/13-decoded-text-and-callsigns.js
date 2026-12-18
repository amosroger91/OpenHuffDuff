const DIGI = /^(ft8|ft4|wspr|psk31|js8|sstv)\b/, DATA_KINDS = ['ft8', 'ft4', 'wspr', 'psk31', 'rtty'];
// ================================================================ decoded text and callsigns
const dec = {seq: 0, calls: [], gen: 0, recent: []};
const callsLayer = L.layerGroup().addTo(map);
function hiCalls(text, calls) {
  let h = esc(text);
  for (const c of calls || []) h = h.replace(new RegExp(c.replace(/[/]/g, '\\/'), 'g'), `<span class="call" data-call="${esc(c)}">${esc(c)}</span>`);
  return h;
}
// ---------------- health: one glance at what works
let lastMon = {};
async function pollHealth() {
  let h, up = true;
  try { h = await fetch('/api/health?sid=' + SID, {cache: 'no-store'}).then(x => x.json()); } catch (e) { up = false; h = {}; }
  const lis = !!st.rx, osm = h.osm || {}, s = lastMon;
  const dot = (c, label, tip) => `<span title="${esc(tip)}"><i class="${c}"></i>${label}</span>`;
  const items = [
    dot(up ? 'g' : 'r', 'server', up ? 'Local server answering' : 'Local server not answering: the page reconnects when it is back'),
    dot(!lis ? '' : audio.live ? 'g' : 'y', 'audio', !lis ? 'Not listening' : audio.live ? 'Audio streaming from ' + st.rx.name : 'Audio connecting / reconnecting'),
    dot(!lis ? '' : wf.live ? 'g' : 'y', 'waterfall', !lis ? 'Not listening' : wf.live ? 'Waterfall streaming' : 'Waterfall connecting / reconnecting'),
    dot(!audio.live ? '' : s.locked ? 'g' : 'y', 'decoder', !audio.live ? 'Decoder idle' : s.locked ? (st.mode === 'cw' ? 'Morse decoder running' : 'Speech to text running' + (s.engine ? ` (Whisper ${s.engine}, ${s.device})` : '')) : 'Decoder waiting for the dial to settle'),
    dot(osm.error ? 'r' : osm.fetching || osm.pending ? 'y' : 'g', 'map data', osm.error ? 'OpenStreetMap: ' + osm.error : osm.fetching || osm.pending ? `Loading map data in the background (${osm.pending || 0} tiles queued)` : 'Map data up to date for this area'),
  ];
  if ((h.jobs || []).length) items.push(dot('y', 'locating', 'A Locate is running'));
  $('#health').innerHTML = items.join('');
}
setInterval(pollHealth, 3000); setTimeout(pollHealth, 1500);
function renderLcdText(s) {
  lastMon = s || {};
  const el = $('#lcdText'); if (!el) return;
  if (!audio.live) { el.innerHTML = '<div class="st">decoder idle · not listening</div>'; return; }
  const cw = st.mode === 'cw';
  let live = '';
  if (cw) live = !s.locked ? 'settling…' : s.cw_tone ? `morse ${s.cw_tone} Hz${s.cw_wpm ? ' · ' + s.cw_wpm + ' wpm' : ''}` : 'morse · no keyed tone';
  else if (s.digi && DIGI.test(s.digi)) live = s.digi + (s.cw_partial && /^psk31/.test(s.digi) ? '' : '');
  else live = !s.locked ? 'settling…' : (s.digi ? s.digi + ' · ' : '') + 'speech · ' + (s.voice_status || 'listening');
  const rows = dec.recent.slice(-2).map((l, i, a) => `<div class="ln${i < a.length - 1 ? ' old' : ''}">${DATA_KINDS.includes(l.kind) ? `<span class="tr">${l.kind}${l.snr != null ? ' ' + l.snr + ' dB' : ''}</span> ` : ''}${hiCalls(l.text, l.calls)}${l.original ? ` <span class="tr">(${esc(l.lang_name)})</span>` : ''}</div>`).join('');
  const pt = cw ? s.cw_partial : (s.voice_partial || s.cw_partial);
  const partial = pt ? `<div class="cur">${esc(pt.slice(-80))}▌</div>` : '';
  el.innerHTML = `<div class="st">${esc(live)}</div>` + (rows || partial ? rows + partial : '<div class="ln old">…</div>');
}
async function pollMonitor() {
  if (!st.rx) { $('#decChip').textContent = 'off'; renderLcdText({}); return; }
  let r; try { r = await fetch(`/api/monitor?sid=${SID}&since=${dec.seq}`).then(x => x.json()); } catch (e) { return; }
  if (r.seq < dec.seq) { dec.seq = 0; $('#decLines').innerHTML = ''; return; }        // server restarted
  const box = $('#decLines'), atEnd = box.scrollTop + box.clientHeight >= box.scrollHeight - 20;
  if (r.lines.length && dec.seq === 0) box.innerHTML = '';
  for (const l of r.lines) {
    const t = new Date(l.t * 1000).toISOString().slice(11, 19);
    const d = document.createElement('div');
    if (l.kind === 'tune') { d.className = 'tune'; d.textContent = l.text; }
    else { d.className = 'ln'; d.innerHTML = `<span class="tm">${t}${DATA_KINDS.includes(l.kind) ? ' · ' + l.kind.toUpperCase() : ''}${l.snr != null ? ' ' + l.snr + ' dB' : ''}${l.hz ? ' @' + l.hz + ' Hz' : ''}${l.tone ? ' · ' + l.tone + ' Hz' : ''}${l.wpm ? ' · ' + l.wpm + ' wpm' : ''}${l.original ? ' · ' + esc(l.lang_name) + ' → English' : ''}</span><span class="${l.kind}">${hiCalls(l.text, l.calls)}</span>`
      + (l.original ? `<div class="orig">${hiCalls(l.original, l.calls)}</div>` : ''); }
    box.appendChild(d);
  }
  while (box.children.length > 300) box.removeChild(box.firstChild);
  if (r.lines.length && atEnd) box.scrollTop = box.scrollHeight;
  dec.seq = r.seq;
  const s = r.state || {};
  let stt = '';
  if (st.mode === 'cw') stt = !s.locked ? 'Morse: waiting for the dial to settle…' : s.cw_tone ? `Morse: tone ${s.cw_tone} Hz${s.cw_wpm ? ', ~' + s.cw_wpm + ' WPM' : ''}${s.cw_partial ? ' · <span class="cw">' + esc(s.cw_partial.slice(-60)) + '</span>' : ''}` : 'Morse: no keyed tone found in the passband';
  else if (s.digi && DIGI.test(s.digi)) stt = 'Digital: ' + esc(s.digi) + ' <span class="hint">(speech-to-text off on this channel)</span>';
  else stt = !s.locked ? 'Speech: waiting for the dial to settle…' : 'Speech: ' + esc(s.voice_status || 'listening') + (s.engine ? ` <span class="hint">(Whisper ${s.engine}, ${s.device})</span>` : '');
  $('#decState').innerHTML = stt;
  for (const l of r.lines) if (l.kind !== 'tune') { dec.recent.push(l); if (dec.recent.length > 3) dec.recent.shift(); }
    else dec.recent = [];
  renderLcdText(s);
  $('#decChip').textContent = st.mode === 'cw' ? 'Morse' : (s.digi && DIGI.test(s.digi)) ? s.digi.split(' ')[0].toUpperCase() : (s.digi ? 'RTTY + speech' : 'speech');
  recOn = !!r.recording; recUi(r.recording);
  if (JSON.stringify(r.calls.map(c => [c.call, c.count, !!c.loc])) !== JSON.stringify(dec.calls.map(c => [c.call, c.count, !!c.loc]))) { dec.calls = r.calls; renderCalls(); }
}
setInterval(pollMonitor, 500);
// where to read more about a callsign: QRZ (where most hams have a page), the FCC licence for US calls,
// HamQTH (free, no login), and PSK Reporter (where it has been heard or spotted in the last day)
function callLinks(c) {
  const base = c.call.split('/').sort((a, b) => b.length - a.length)[0], l = c.loc || {}, q = encodeURIComponent(base);
  const ln = [[`https://www.qrz.com/db/${q}`, 'QRZ', 'QRZ.com: the station\'s profile, if it has one (free login shows more)']];
  if (l.uls) ln.push([l.uls, 'FCC', `FCC licence record${l.lic ? ' · ' + l.lic : ''}${l.expires ? ' · expires ' + l.expires : ''}`]);
  ln.push([`https://www.hamqth.com/${q}`, 'HamQTH', 'HamQTH: free callsign lookup']);
  ln.push([`https://pskreporter.info/pskmap.html?preset&callsign=${q}&timerange=86400`, 'PSK map', 'PSK Reporter: where this station was heard or spotted in the last 24 h']);
  return ln.map(([u, t, ti]) => `<a class="clink" href="${esc(u)}" target="_blank" rel="noopener noreferrer" title="${esc(ti)}">${t}</a>`).join('');
}
function renderCalls() {
  $('#callN').textContent = dec.calls.length ? `(${dec.calls.length})` : '';
  $('#calls').innerHTML = dec.calls.length ? dec.calls.map((c, i) => {
    const l = c.loc || {};
    const where = l.error ? 'lookup failed' : !c.loc ? 'looking up…' : [l.name, l.city, l.country].filter(Boolean).join(', ');
    const km = l.lat != null && st.rx ? ` · ${Math.round(gc(st.rx, l)).toLocaleString()} km` : '';
    return `<div class="c"><span class="call" data-call="${esc(c.call)}">${esc(c.call)}</span><span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(l.precision || '')}">${esc(where)}<span class="hint">${km}</span></span>
      <span class="hint">${c.count}× · ${c.freq ? c.freq.toFixed(1) : ''}</span><div class="clinks">${callLinks(c)}${l.lic ? `<span class="hint">${esc(l.lic)} licence</span>` : ''}</div></div>`;
  }).join('') : '<p class="hint" style="margin:0">None yet. A callsign in the text is looked up and put on the map.</p>';
  drawRecentCalls();
}
// On the map, a heard station shows for 2 minutes after it was last heard (the log keeps it for good);
// pinned stations (📌, or Show on map in the log book) stay until you remove them.
const CALL_SHOW_S = 120;
function drawRecentCalls() {
  callsLayer.clearLayers();
  const now = Date.now() / 1000;
  for (const c of dec.calls) {
    const l = c.loc; if (!l || l.lat == null) continue;
    if (pins.has(c.call) || now - (c.last || now) > CALL_SHOW_S) continue;
    const col = l.how === 'country' ? '#9aa7b2' : '#7fd1ff';
    const path = st.rx ? gcPath(st.rx, l) : null, end = path ? path[path.length - 1] : [l.lat, l.lon];
    L.circleMarker(end, {radius: l.how === 'country' ? 5 : 7, color: '#0b0f13', weight: 1.5, fillColor: col, fillOpacity: 0.95})
      .bindPopup(`<b>${esc(c.call)}</b> · ${esc([l.name, l.city, l.country].filter(Boolean).join(', '))}<br><span class="hint">${esc(l.precision)} · heard ${c.count}× on ${c.freq.toFixed(2)} kHz · fades 2 min after last heard</span><div class="clinks">${callLinks(c)}<a class="clink" data-pincall="${esc(c.call)}">📌 Keep on map</a></div>`).addTo(callsLayer);
    L.marker(end, {icon: L.divIcon({className: '', html: `<div style="color:${col};font:700 11px system-ui;text-shadow:0 0 3px #000;white-space:nowrap;transform:translate(8px,-6px)">${esc(c.call)}</div>`, iconSize: [0, 0]}), interactive: false}).addTo(callsLayer);
    if (path) L.polyline(path, {color: col, weight: 1.2, opacity: 0.6, dashArray: '2 5', interactive: false}).addTo(callsLayer);
  }
}
setInterval(drawRecentCalls, 10000);

// ---- pinned stations: a permanent line from the receiver that heard them, until removed
const pinLayer = L.layerGroup().addTo(map);
const pins = new Map(JSON.parse(localStorage.getItem('callPins') || '[]'));
function pinsSave() { localStorage.setItem('callPins', JSON.stringify([...pins])); }
function pinCall(p) {             // p: {call, lat, lon, where, freq, rx: {lat, lon, name} | null}
  pins.set(p.call, p); pinsSave(); drawPins(); drawRecentCalls();
}
function unpinCall(call) { pins.delete(call); pinsSave(); drawPins(); drawRecentCalls(); map.closePopup(); }
function drawPins() {
  pinLayer.clearLayers();
  for (const p of pins.values()) {
    const path = p.rx && p.rx.lat != null ? gcPath(p.rx, p) : null, end = path ? path[path.length - 1] : [p.lat, p.lon];
    if (path) L.polyline(path, {color: '#7fd1ff', weight: 1.6, opacity: 0.8, dashArray: '2 5', interactive: false}).addTo(pinLayer);
    L.circleMarker(end, {radius: 7, color: '#0b0f13', weight: 1.5, fillColor: '#7fd1ff', fillOpacity: 0.95})
      .bindPopup(`<b>📌 ${esc(p.call)}</b> · ${esc(p.where || '')}<br><span class="hint">${p.freq ? (+p.freq).toFixed(1) + ' kHz' : ''}${p.rx && p.rx.name ? ' · heard via ' + esc(p.rx.name) : ''}</span>
        <div class="clinks">${callLinks({call: p.call, loc: {}})}<a class="clink" data-unpin="${esc(p.call)}">✕ Remove from map</a></div>`).addTo(pinLayer);
    L.marker(end, {icon: L.divIcon({className: 'pinLbl', html: `<span>📌 ${esc(p.call)}</span><b data-unpin="${esc(p.call)}" title="Remove from map">✕</b>`, iconSize: [0, 0]})}).addTo(pinLayer);
  }
}
drawPins();
document.addEventListener('click', e => {
  const u = e.target.closest && e.target.closest('[data-unpin]');
  if (u) { e.preventDefault(); e.stopPropagation(); unpinCall(u.dataset.unpin); return; }
  const k = e.target.closest && e.target.closest('[data-pincall]');
  if (k) {
    e.preventDefault(); const c = dec.calls.find(x => x.call === k.dataset.pincall); if (!c || !c.loc) return;
    pinCall({call: c.call, lat: c.loc.lat, lon: c.loc.lon, where: [c.loc.city, c.loc.country].filter(Boolean).join(', '), freq: c.freq,
             rx: st.rx ? {lat: st.rx.lat, lon: st.rx.lon, name: (st.rx.name || '').replace(/\s*\(.*$/, '').slice(0, 40)} : null});
    map.closePopup();
  }
}, true);
document.addEventListener('click', e => {
  const c = e.target.closest && e.target.closest('.call'); if (!c) return;
  const x = dec.calls.find(k => k.call === c.dataset.call);
  if (x && x.loc && x.loc.lat != null) map.flyTo([x.loc.lat, x.loc.lon], Math.max(map.getZoom(), 5));
});
$('#lcdText').onclick = () => { if ($('#sideOpen')) $('#sideOpen').click(); setTimeout(() => $('#decSec') && $('#decSec').scrollIntoView({behavior: 'smooth'}), 250); };
const monCfg = body => fetch('/api/monitor/config?sid=' + SID, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
$('#decVoice').onchange = e => monCfg({voice: e.target.checked});
$('#decCw').onchange = e => monCfg({cw: e.target.checked});
function decClearAll() {
  monCfg({clear: true}); dec.calls = []; dec.recent = []; renderCalls(); $('#decLines').innerHTML = '';
  renderLcdText(Object.assign({}, lastMon, {voice_partial: '', cw_partial: ''}));
}
$('#decClear').onclick = decClearAll;
$('#lcdClr').onclick = e => { e.stopPropagation(); decClearAll(); };

