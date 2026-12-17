// ================================================================ what's on this frequency
const SVC = {};       // service key -> {label, colour, who}
let fiTimer = null, fiKey = '', fiData = null, siteLayer = L.layerGroup().addTo(map);
function freqInfoSoon(force) { clearTimeout(fiTimer); fiTimer = setTimeout(() => loadFreqInfo(force), force ? 0 : 350); }
setInterval(() => loadFreqInfo(true), 60000);          // schedules change on the hour and half hour
async function loadFreqInfo(force) {
  const f = st.freq, k = f.toFixed(2) + (st.rx ? key(st.rx) : '');
  if (!force && k === fiKey) return; fiKey = k;
  let q = '/api/freqinfo?f=' + f;
  if (st.rx) q += `&lat=${st.rx.lat}&lon=${st.rx.lon}`;
  let d; try { d = await (await fetch(q)).json(); } catch (e) { return; }
  if (Math.abs(d.khz - st.freq) > 1e-6) return;          // tuned elsewhere meanwhile
  fiData = d;
  try { renderFreqInfo(d); } catch (e) { console.error(e); }
  drawSites();                                              // the map always follows the frequency
}
function modeFor(m, khz) {          // radio mode to hear a listed channel
  m = (m || '').toUpperCase();
  if (m.includes('USB/LSB')) return khz < 10000 ? 'lsb' : 'usb';
  if (m.startsWith('USB') || m.includes('DSC') || m.includes('NAVTEX')) return 'usb';
  if (m.startsWith('LSB')) return 'lsb';
  if (m.startsWith('CW')) return 'cw';
  if (m.startsWith('AM')) return 'am';
  return null;
}
const svcChip = (svc, label, c) => `<span class="svc" style="--c:${c}">${esc(label)}</span>`;
const kmTxt = o => o.dist_km != null ? ` · ${o.dist_km.toLocaleString()} km ${compass(o.bearing)} of your receiver` : '';
function compass(b) { return ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.round(((b % 360) + 360) % 360 / 45) % 8]; }
function stnHtml(o, i, opts = {}) {
  const s = o.site || {}, site = s.name ? esc(s.name) + (s.approx ? ' <span title="Only the country is known: shown at its centre">(approx.)</span>' : '') : (s.country_name ? esc(s.country_name) + ' (site unknown)' : 'site unknown');
  const air = o.on_air ? '<span class="onair" title="On air now"></span>' : o.on_air === false ? '<span class="offair" title="Not on air now"></span>' : '';
  return `<div class="stn" data-i="${i}" data-list="${opts.list || 'now'}">
    <div>${air}<span class="nm">${esc(o.station)}</span> ${svcChip(o.service, o.service_label, o.colour)}
      ${opts.freq ? `<button class="fbtn" data-f="${o.khz}" title="Tune here">${o.khz.toFixed(o.khz % 1 ? 1 : 0)}</button>` : ''}</div>
    ${o.operator_note ? `<div class="gov">${esc(o.operator_note)}</div>` : ''}
    <div class="sub">${esc(o.country || '')}${o.lang_name ? ' · ' + esc(o.lang_name) : ''}${o.target_name ? ' → ' + esc(o.target_name) : ''}</div>
    <div class="sub">📡 ${site}${kmTxt(o)}</div>
    <div class="sub">${esc(o.time)} ${o.days_text && o.days_text !== 'daily' ? '· ' + esc(o.days_text) : '· daily'}${o.df ? ` · ${o.df > 0 ? '+' : ''}${o.df} kHz` : ''}</div>
  </div>`;
}
function renderFreqInfo(d) {
  $('#fiUtc').textContent = d.utc + ' UTC'; $('#fiF').textContent = d.khz.toFixed(2);
  $('#fiSeason').textContent = d.db.season ? 'season ' + d.db.season : 'loading';
  // band allocation and service channels
  let h = '';
  for (const a of d.band.allocations) {
    h += `<div class="bandbox" style="--c:${a.colour}"><b>${esc(a.name)}</b> ${svcChip(a.service, a.service_label, a.colour)}
      ${a.lo != null ? `<span class="hint"> ${a.lo}–${a.hi} kHz</span>` : ''}
      <div class="hint" style="margin-top:3px">${esc(a.who)}</div>${a.note ? `<div class="hint" style="color:#c9d4dc">${esc(a.note)}</div>` : ''}</div>`;
  }
  for (const c of d.band.channels) {
    const m = modeFor(c.mode, c.khz), here = !c.df && (!m || m === st.mode);
    h += `<div class="chan"><b>${c.khz} kHz</b> ${svcChip(c.service, c.service_label, c.colour)} <span class="hint">${esc(c.mode)}</span>
      ${here ? '' : `<button class="fbtn" data-f="${c.khz}" ${m ? `data-m="${m}"` : ''} title="Tune here${m ? ' in ' + m.toUpperCase() : ''}">tune${m ? ' ' + m.toUpperCase() : ''}</button>`}
      <div><b>${esc(c.operator)}</b></div><div class="hint">${esc(c.note)}</div></div>`;
  }
  const rs = d.band.radars || [], spec = rs.filter(r => r.hi - r.lo < 1000), gen = rs.filter(r => r.hi - r.lo >= 1000);
  for (const r of spec) h += `<div class="bandbox" style="--c:#ff6b9a"><b>${esc(r.name)}</b> ${svcChip('radar', 'Radar', '#ff6b9a')}
      <span class="hint"> ${r.lo}–${r.hi} kHz</span><div class="hint" style="margin-top:3px">${esc(r.note)}</div></div>`;
  if (gen.length) h += `<details class="manual" style="margin:4px 0 6px"><summary>Radars that may show up here (${gen.length})</summary>` +
    gen.map(r => `<div class="chan" style="border-color:#5a3346"><b style="color:#ff9cbc">${esc(r.name)}</b> <span class="hint">${r.lo / 1000}–${r.hi / 1000} MHz</span><div class="hint">${esc(r.note)}</div></div>`).join('') + '</details>';
  if (d.band.allocations.every(a => a.service === 'fixed') && d.on_now.some(o => o.service === 'broadcast'))
    h += `<p class="hint" style="margin:0 0 6px;color:#f0c674">Out-of-band broadcasting: this frequency isn't in a broadcasting band, but the schedule lists broadcasters here. Common on shortwave; it's licensed nationally.</p>`;
  $('#fiBand').innerHTML = h;
  // on air now
  h = `<div class="subhead">On air now on ${d.khz.toFixed(d.khz % 1 ? 2 : 0)} kHz (${d.on_now.length})</div>`;
  if (!d.db.loaded) h += '<p class="hint">Station schedule still loading…</p>';
  else if (!d.on_now.length) h += `<p class="hint" style="margin:0">Nothing scheduled here right now. ${d.schedule.length ? 'See the full schedule below for other times.' : 'No broadcaster lists this frequency: it may be a utility, military, amateur or unlisted signal.'}</p>`;
  h += d.on_now.map((o, i) => stnHtml(o, i)).join('');
  $('#fiNow').innerHTML = h;
  // nearby
  $('#fiNear').innerHTML = d.nearby.length ? `<div class="subhead">Also on air within ±2.5 kHz</div>` + d.nearby.slice(0, 8).map((o, i) => stnHtml(o, i, {list: 'near', freq: true})).join('') : '';
  // full schedule
  const rows = d.schedule.map(o => `<tr class="${o.on_air ? 'now' : ''}"><td>${o.on_air ? '<span class="onair"></span>' : ''}${esc(o.time.replace(' UTC', ''))}</td>
    <td>${esc(o.station)}${o.days_text && o.days_text !== 'daily' ? ` <span class="hint">(${esc(o.days_text)})</span>` : ''}</td><td>${esc(o.lang_name || '')}</td><td>${esc((o.site && o.site.name) || o.country || '')}</td></tr>`).join('');
  $('#fiSched').innerHTML = rows ? `<table><tr><th>UTC</th><th>station</th><th>language</th><th>site</th></tr>${rows}</table>` : '<p class="hint">No scheduled broadcasts on this exact frequency this season.</p>';
  $('#fiSchedD').style.display = d.schedule.length ? '' : 'none';
}
function drawSites() {
  siteLayer.clearLayers();
  if (!fiData || !$('#fiMap').checked) return;
  const seen = new Set();
  for (const o of fiData.on_now) {
    const s = o.site; if (!s || s.lat == null) continue;
    const k = s.lat.toFixed(2) + s.lon.toFixed(2); if (seen.has(k)) continue; seen.add(k);
    const icon = L.divIcon({className: '', html: `<div class="tower" style="color:${o.colour}">▲</div>`, iconSize: [16, 16], iconAnchor: [8, 12]});
    // line from the receiver you're listening on (or your location); the marker sits at the line's end,
    // so both are on the same copy of the world
    const from = st.rx || (youMarker && {lat: youMarker.getLatLng().lat, lon: youMarker.getLatLng().lng});
    const path = from ? gcPath(from, s) : null, end = path ? path[path.length - 1] : [s.lat, s.lon];
    const m = L.marker(end, {icon, zIndexOffset: 500}).addTo(siteLayer);
    m.bindTooltip(`${esc(o.station)} · ${esc(s.name)}${s.approx ? ' (approx.)' : ''}`, {direction: 'top', offset: [0, -10]});
    m.bindPopup(`<b>${esc(o.station)}</b><br>${svcChip(o.service, o.service_label, o.colour)}<br>
      <span class="hint">Transmitter site: ${esc(s.name)}${s.approx ? ' (only the country is known; marker at its centre)' : ''}<br>${s.lat.toFixed(3)}, ${s.lon.toFixed(3)}</span>
      ${o.operator_note ? `<br><span style="color:#ffd166">${esc(o.operator_note)}</span>` : ''}
      <br><span class="hint">${esc(o.lang_name || '')}${o.target_name ? ' → ' + esc(o.target_name) : ''} · ${esc(o.time)}</span>`);
    if (path) L.polyline(path, {color: o.colour, weight: 1.5, opacity: 0.7, dashArray: '4 6', interactive: false}).addTo(siteLayer);
  }
}
function gcPath(a, b) {        // great-circle path, so long lines look right on the map
  const t = Math.PI / 180, p1 = [a.lat * t, a.lon * t], p2 = [b.lat * t, b.lon * t];
  const d = 2 * Math.asin(Math.sqrt(Math.sin((p2[0] - p1[0]) / 2) ** 2 + Math.cos(p1[0]) * Math.cos(p2[0]) * Math.sin((p2[1] - p1[1]) / 2) ** 2));
  if (d < 1e-6) return [[a.lat, a.lon], [b.lat, b.lon]];
  const out = []; let prevLon = null;
  for (let i = 0; i <= 64; i++) { const f = i / 64, A = Math.sin((1 - f) * d) / Math.sin(d), B = Math.sin(f * d) / Math.sin(d);
    const x = A * Math.cos(p1[0]) * Math.cos(p1[1]) + B * Math.cos(p2[0]) * Math.cos(p2[1]), y = A * Math.cos(p1[0]) * Math.sin(p1[1]) + B * Math.cos(p2[0]) * Math.sin(p2[1]), z = A * Math.sin(p1[0]) + B * Math.sin(p2[0]);
    let lon = Math.atan2(y, x) / t; const lat = Math.atan2(z, Math.hypot(x, y)) / t;
    if (prevLon != null) while (lon - prevLon > 180) lon -= 360; if (prevLon != null) while (prevLon - lon > 180) lon += 360;
    prevLon = lon; out.push([lat, lon]); }
  return out;
}
$('#fiMap').onchange = drawSites;
// click a station card: show its site; click a frequency button: tune
$('aside').addEventListener('click', e => {
  const fb = e.target.closest('.fbtn'); if (fb) { e.stopPropagation(); if (fb.dataset.m) setMode(fb.dataset.m); setFreq(parseFloat(fb.dataset.f)); return; }
  const c = e.target.closest('.stn'); if (!c) return;
  const list = c.dataset.list, o = list === 'search' ? searchRes[+c.dataset.i] : list === 'near' ? fiData.nearby[+c.dataset.i] : fiData.on_now[+c.dataset.i];
  if (!o) return;
  if (list === 'search') setFreq(o.khz);
  if (o.site && o.site.lat != null) map.flyTo([o.site.lat, o.site.lon], Math.max(map.getZoom(), 5), {duration: 0.8});
});
// station search
let searchRes = [], searchTimer = null;
$('#stSearch').addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(doSearch, 300); });
async function doSearch() {
  const q = $('#stSearch').value.trim();
  if (q.length < 2) { $('#stResults').innerHTML = ''; searchRes = []; return; }
  const r = await (await fetch('/api/stations/search?q=' + encodeURIComponent(q))).json();
  if ($('#stSearch').value.trim() !== q) return;
  // group: one card per station+frequency, on-air first
  const seen = new Set(); searchRes = [];
  for (const o of r.results) { const k = o.station + '|' + o.khz; if (seen.has(k)) continue; seen.add(k); searchRes.push(o); }
  const nOn = searchRes.filter(o => o.on_air).length;
  $('#stResults').innerHTML = searchRes.length ? `<p class="hint" style="margin:0 0 4px">${searchRes.length} frequencies, ${nOn} on air now. Click one to tune to it.</p>` +
    searchRes.slice(0, 60).map((o, i) => stnHtml(o, i, {list: 'search', freq: true})).join('') : '<p class="hint">No matches.</p>';
}

// ---------------- band strip under the waterfall scale
let bm = {key: '', data: null, hits: []}, bmTimer = null;
function drawBands() {
  const v = curView(), k = Math.round(v.start) + ':' + Math.round(v.span);
  if (k !== bm.key) { clearTimeout(bmTimer); bmTimer = setTimeout(() => loadBandmap(v, k), 150); }
  paintBands();
}
async function loadBandmap(v, k) {
  try { const d = await (await fetch(`/api/bandmap?lo=${Math.max(0, v.start)}&hi=${v.start + v.span}`)).json();
    if (d.error) return; bm = {key: k, data: d, hits: []}; Object.assign(SVC, d.services); paintBands(); } catch (e) {}
}
function paintBands() {
  const c = $('#bands'), d = fitCanvas(c), g = c.getContext('2d'), W = c.width, H = c.height, v = curView();
  g.fillStyle = '#090d11'; g.fillRect(0, 0, W, H); bm.hits = [];
  if (!bm.data) { paintBookmarks(); return; }
  const X = f => (f - v.start) / v.span * W;
  g.font = `${10 * d}px system-ui`; g.textBaseline = 'middle';
  // allocation segments: coloured bar along the top, name in it when there's room
  for (const a of bm.data.allocations) {
    const x0 = Math.max(0, X(a.lo)), x1 = Math.min(W, X(a.hi)); if (x1 - x0 < 1) continue;
    g.globalAlpha = 0.85; g.fillStyle = a.colour; g.fillRect(x0, 0, x1 - x0, 4 * d); g.globalAlpha = 1;
    bm.hits.push({x0: x0 / d, x1: x1 / d, text: `${a.name} (${a.service_label})`, khz: null, prio: 0});
    const label = a.name.replace(' broadcasting band', ' BC').replace(' amateur band', ' ham').replace('Aeronautical mobile', 'Aero').replace('Maritime mobile', 'Maritime');
    const tw = g.measureText(label).width;
    const stationsShown = bm.data.stations.length > 0;
    if (!stationsShown && x1 - x0 > tw + 8 * d) { g.fillStyle = a.colour; g.fillText(label, x0 + 4 * d, 17 * d); }
  }
  // ocean-current radar bands: pink bar under the allocation bar
  for (const r of bm.data.radars || []) {
    const x0 = Math.max(0, X(r.lo)), x1 = Math.min(W, X(r.hi)); if (x1 - x0 < 1) continue;
    g.fillStyle = '#ff6b9a'; g.fillRect(x0, 4 * d, Math.max(2 * d, x1 - x0), 2 * d);
    bm.hits.push({x0: x0 / d, x1: Math.max(x0 + 2 * d, x1) / d, text: `${r.name} · ${r.lo}–${r.hi} kHz`, khz: null, prio: 0});
  }
  // service channels: diamonds
  for (const ch of bm.data.channels) {
    const x = X(ch.khz); if (x < 0 || x > W) continue;
    g.fillStyle = ch.colour; g.beginPath(); g.moveTo(x, 5 * d); g.lineTo(x + 4 * d, 9 * d); g.lineTo(x, 13 * d); g.lineTo(x - 4 * d, 9 * d); g.fill();
    bm.hits.push({x0: x / d - 5, x1: x / d + 5, text: `${ch.khz} kHz · ${ch.operator} (${ch.mode})`, khz: ch.khz, mode: modeFor(ch.mode, ch.khz), prio: 2});
  }
  // stations on air: ticks; names where they fit (span up to 2.5 MHz)
  let lastEnd = -1e9;
  const sts = bm.data.stations;
  for (const o of sts) {
    const x = X(o.khz); if (x < 0 || x > W) continue;
    const col = (SVC[o.service] || {}).colour || '#4cc38a';
    g.fillStyle = col; g.globalAlpha = o.on_air ? 1 : 0.45; g.fillRect(x - 0.5 * d, 5 * d, 1.5 * d, 7 * d); g.globalAlpha = 1;
    const more = o.n > 1 ? ` +${o.n - 1}` : '';
    bm.hits.push({x0: x / d - 4, x1: x / d + 4, text: `${o.khz} kHz · ${o.station}${more}${o.lang ? ' · ' + o.lang : ''}`, khz: o.khz, prio: 1});
    const name = o.station.length > 22 ? o.station.slice(0, 21) + '…' : o.station, tw = g.measureText(name).width;
    if (x - 2 * d > lastEnd + 6 * d && v.span <= 1200) {
      g.fillStyle = col; g.fillRect(x - 0.5 * d, 12 * d, 1 * d, 4 * d);
      g.fillStyle = '#d6dee5'; g.fillText(name, x - 2 * d, 22 * d); lastEnd = x - 2 * d + tw; }
  }
  paintBookmarks();
}
function paintBookmarks() {
  const c = $('#bands'), g = c.getContext('2d'), W = c.width, d = W / c.clientWidth || 1, v = curView();
  g.font = `${11 * d}px system-ui`; g.textBaseline = 'middle';
  for (const b of (typeof bms === 'function' ? bms() : [])) {
    const x = (b.f - v.start) / v.span * W; if (x < 0 || x > W) continue;
    g.fillStyle = '#ffd166'; g.fillText('★', x - 4 * d, 24 * d);
    bm.hits.push({x0: x / d - 6, x1: x / d + 6, text: `★ ${b.f.toFixed(2)} kHz ${b.mode.toUpperCase()}${b.label ? ' · ' + b.label : ''}`, khz: b.f, mode: b.mode, prio: 3});
  }
}
function bandHit(px) {             // nearest station/channel under the pointer, else the band
  let best = null, bd = 1e9;
  for (const h of bm.hits) {
    if (h.khz != null) { const dx = Math.abs((h.x0 + h.x1) / 2 - px); if (dx <= 7 && (dx < bd || (dx === bd && h.prio > best.prio))) { best = h; bd = dx; } }
  }
  return best || bm.hits.filter(h => h.khz == null && px >= h.x0 && px <= h.x1).sort((a, b) => (a.x1 - a.x0) - (b.x1 - b.x0))[0] || null;
}

