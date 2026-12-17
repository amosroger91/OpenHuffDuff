// ================================================================ sun & propagation layers
function sunPos(d = new Date()) {         // subsolar point (deg), low-precision solar ephemeris (~0.1 deg)
  const n = d.getTime() / 86400000 + 2440587.5 - 2451545.0, r = Math.PI / 180;
  const L = (280.460 + 0.9856474 * n) % 360, g = (357.528 + 0.9856003 * n) % 360 * r;
  const lam = (L + 1.915 * Math.sin(g) + 0.020 * Math.sin(2 * g)) * r, eps = (23.439 - 0.0000004 * n) * r;
  const dec = Math.asin(Math.sin(eps) * Math.sin(lam)), ra = Math.atan2(Math.cos(eps) * Math.sin(lam), Math.cos(lam));
  const gmst = (18.697374558 + 24.06570982441908 * n) % 24;
  let lon = (ra / r / 15 - gmst) * 15; lon = ((lon + 540) % 360) - 180;
  return {lat: dec / r, lon};
}
function sunElev(lat, lon, s) {
  const r = Math.PI / 180;
  return Math.asin(Math.sin(lat * r) * Math.sin(s.lat * r) + Math.cos(lat * r) * Math.cos(s.lat * r) * Math.cos((lon - s.lon) * r)) / r;
}
// day/night and greyline are drawn per pixel block, so they're exact in the map's projection
function shadeLayer(paint) {
  const Lyr = L.GridLayer.extend({ createTile(c) {
    const t = document.createElement('canvas'), sz = this.getTileSize(); t.width = sz.x; t.height = sz.y;
    const g = t.getContext('2d'), s = sunPos(), B = 4;
    for (let y = 0; y < sz.y; y += B) for (let x = 0; x < sz.x; x += B) {
      const ll = map.unproject([c.x * sz.x + x + B / 2, c.y * sz.y + y + B / 2], c.z), col = paint(sunElev(ll.lat, ll.lng, s));
      if (col) { g.fillStyle = col; g.fillRect(x, y, B, B); }
    }
    return t; } });
  return new Lyr({opacity: 1, zIndex: 250, updateWhenZooming: false});
}
const nightLayer = shadeLayer(h => h >= 0 ? `rgba(255,214,120,${Math.min(0.13, 0.05 + h / 300).toFixed(3)})`
                                          : `rgba(0,3,18,${Math.min(0.62, 0.22 + (-h / 18) * 0.4).toFixed(3)})`);
const greyLayer = shadeLayer(h => h < 3 && h > -8 ? `rgba(255,190,90,${(0.26 * (1 - Math.abs(h + 2.5) / 5.5)).toFixed(3)})` : null);
const sunMarker = L.marker([0, 0], {icon: L.divIcon({className: '', html: '<div class="sunicon">☀</div>', iconSize: [24, 24], iconAnchor: [12, 12]}), interactive: true, zIndexOffset: 900});
const sunGroup = L.layerGroup([nightLayer, sunMarker]);
function updateSun() {
  const s = sunPos(); sunMarker.setLatLng([s.lat, s.lon]);
  sunMarker.bindTooltip(`Sun overhead: ${s.lat.toFixed(1)}°, ${s.lon.toFixed(1)}° · ${new Date().toISOString().slice(11, 16)} UTC<br>Shaded = night (darker = sun further below the horizon)`);
  if (map.hasLayer(nightLayer)) nightLayer.redraw(); if (map.hasLayer(greyLayer)) greyLayer.redraw();
}
setInterval(updateSun, 120000);

const canvasR = L.canvas({padding: 0.2});
const mufColour = v => v < 7 ? '#5b6ee1' : v < 10 ? '#3b9eff' : v < 14 ? '#22c1c3' : v < 18 ? '#4cc38a' : v < 21 ? '#a6e22e' : v < 25 ? '#ffd166' : v < 28 ? '#f8961e' : '#ff5d5d';
function contourLayer(kind, label) {
  const grp = L.layerGroup(); grp._load = async () => {
    const d = await (await fetch('/api/prop/' + kind)).json(); grp.clearLayers();
    if (d.error) { propNote(label + ': ' + d.error, true); return; }
    for (const ln of d.lines) {
      const pl = L.polyline(ln.pts, {color: mufColour(ln.mhz), weight: 2.2, opacity: 0.9, renderer: canvasR}).addTo(grp);
      if (ln.pts.length > 12) L.tooltip({permanent: true, direction: 'center', className: 'mufl'}).setLatLng(ln.pts[Math.floor(ln.pts.length / 2)]).setContent(ln.mhz + '').addTo(grp);
    }
    for (const st_ of d.stations) L.circleMarker([st_.lat, st_.lon], {radius: 5, color: '#000', weight: 1, fillColor: mufColour(st_.value), fillOpacity: 1, renderer: canvasR})
      .bindTooltip(`<b>${esc(st_.name)}</b> ionosonde<br>MUF(3000 km) ${st_.mufd ?? '—'} MHz · foF2 ${st_.fof2 ?? '—'} MHz<br><span class="hint">${st_.age_min} min ago · confidence ${st_.conf ?? '—'}%</span>`).addTo(grp);
    propNote(`${label}: contours in MHz from ${d.stations.length} ionosondes (${esc(d.source)}).` + (kind === 'muf' ? ' Bands below the MUF can reach ~3000 km from that area.' : ''));
  }; return grp;
}
const mufLayer = contourLayer('muf', 'MUF'), fof2Layer = contourLayer('fof2', 'foF2');
const auroraLayer = L.layerGroup(); auroraLayer._load = async () => {
  const d = await (await fetch('/api/prop/aurora')).json(); auroraLayer.clearLayers();
  if (d.error) { propNote('Aurora: ' + d.error, true); return; }
  for (const [lat, lon, v] of d.points) L.rectangle([[lat - 0.5, lon - 0.5], [lat + 0.5, lon + 0.5]], {stroke: false, fillColor: v > 50 ? '#ff4d6d' : v > 20 ? '#ffd166' : '#39ff88', fillOpacity: Math.min(0.75, 0.15 + v / 100), renderer: canvasR, interactive: false}).addTo(auroraLayer);
  propNote(`Aurora oval (${esc(d.source)}, forecast for ${esc((d.forecast || '').slice(11, 16))} UTC). HF paths crossing it suffer absorption and flutter.`);
};
const drapLayer = L.layerGroup(); drapLayer._load = async () => {
  const d = await (await fetch('/api/prop/drap')).json(); drapLayer.clearLayers();
  if (d.error) { propNote('D-RAP: ' + d.error, true); return; }
  for (const [lat, lon, v] of d.cells) L.rectangle([[lat - 1, lon - 2], [lat + 1, lon + 2]], {stroke: false, fillColor: v > 15 ? '#ff2d55' : v > 8 ? '#ff9f0a' : '#ffd60a', fillOpacity: 0.45, renderer: canvasR})
    .bindTooltip(`Absorption up to ${v} MHz`).addTo(drapLayer);
  propNote(d.cells.length ? `D-layer absorption (${esc(d.source)}): coloured where frequencies up to the shown MHz lose ≥1 dB. ${esc(d.xray || '')}.`
                          : `D-layer absorption: none significant right now (${esc(d.xray || 'quiet')}, ${esc(d.proton || '')}). Solar flares and proton events light this up.`);
};
const wsprLayer = L.layerGroup(); let wsprBand = null;
wsprLayer._load = async () => {
  const d = await (await fetch('/api/prop/wspr?f=' + st.freq)).json(); wsprLayer.clearLayers();
  if (d.error) { propNote('WSPR: ' + d.error, true); return; }
  wsprBand = d.band;
  for (const [tla, tlo, rla, rlo, snr, km, tx, rx, t] of d.spots) {
    const c = snr > 0 ? '#ff5d5d' : snr > -10 ? '#ffd166' : snr > -20 ? '#4cc38a' : '#3b9eff';
    L.polyline(gcPath({lat: tla, lon: tlo}, {lat: rla, lon: rlo}), {color: c, weight: 1, opacity: 0.45, renderer: canvasR, interactive: false}).addTo(wsprLayer);
  }
  const ends = new Map();
  for (const [tla, tlo, rla, rlo, snr, km, tx, rx, t] of d.spots) { ends.set(tx, [tla, tlo, 'tx']); if (!ends.has(rx)) ends.set(rx, [rla, rlo, 'rx']); }
  for (const [call, [la, lo, kind]] of ends) L.circleMarker([la, lo], {radius: 2.5, stroke: false, fillColor: kind === 'tx' ? '#ff9f43' : '#7fd1ff', fillOpacity: 0.9, renderer: canvasR}).bindTooltip(call + (kind === 'tx' ? ' (transmitting)' : ' (receiving)')).addTo(wsprLayer);
  propNote(`WSPR on ${d.band_name}${d.inside ? '' : ' (nearest amateur band to ' + st.freq.toFixed(0) + ' kHz)'}: ${d.spots.length} paths heard in the last ${d.minutes} min. Colour = SNR: red > 0 dB, yellow > −10, green > −20, blue weaker.`);
};
const MODE_COL = {FT8: '#4cc38a', FT4: '#22c1c3', CW: '#ffd166', WSPR: '#3b9eff', JS8: '#c084fc', PSK31: '#ff9f43', VARAC: '#ff6b9a'};
const pskLayer = L.layerGroup(); let pskBand = null, pskRetry = null, pskWant = null;
pskLayer._load = async () => {
  clearTimeout(pskRetry); pskWant = wsprBandFor(st.freq);
  const d = await (await fetch('/api/prop/psk?f=' + st.freq)).json(); 
  if (d.error) { propNote('PSK Reporter: ' + d.error, true); return; }
  if (d.wait_s && !d.reports.length) {          // PSK Reporter allows one query per 5 minutes: come back then
    const still = pskLayer.getLayers().length && pskBand !== d.band ? ` Still showing the band you had before until then.` : '';
    propNote(`PSK Reporter: ${d.band_name} will load in ${Math.ceil(d.wait_s / 60)} min (PSK Reporter asks for at most one query every 5 minutes).${still}`);
    pskRetry = setTimeout(() => map.hasLayer(pskLayer) && pskLayer._load(), (d.wait_s + 3) * 1000); return;
  }
  pskLayer.clearLayers(); pskBand = d.band;
  for (const [sla, slo, rla, rlo, snr, mode] of d.reports)
    L.polyline(gcPath({lat: sla, lon: slo}, {lat: rla, lon: rlo}), {color: MODE_COL[mode] || '#9aa7b2', weight: 1, opacity: 0.4, renderer: canvasR, interactive: false}).addTo(pskLayer);
  const ends = new Map();
  for (const [sla, slo, rla, rlo, snr, mode, sc, rc_, kf, age] of d.reports) {
    if (!ends.has(sc)) ends.set(sc, [sla, slo, `<b>${esc(sc)}</b> transmitting ${esc(mode)} on ${kf} kHz`]);
    const e = ends.get(rc_); const line = `heard ${esc(sc)} at ${snr ?? '?'} dB`;
    if (!e) ends.set(rc_, [rla, rlo, `<b>${esc(rc_)}</b> receiving<br>${line}`, 1]); else if (e[3] && e[3] < 6) { e[2] += '<br>' + line; e[3]++; }
  }
  for (const [call, [la, lo, tip, rx]] of ends) L.circleMarker([la, lo], {radius: 2.5, stroke: false, fillColor: rx ? '#7fd1ff' : '#ff9f43', fillOpacity: 0.9, renderer: canvasR}).bindTooltip(tip).addTo(pskLayer);
  const modes = Object.entries(d.modes).slice(0, 6).map(([m, n]) => `<span style="color:${MODE_COL[m] || '#9aa7b2'}">${esc(m)}</span> ${n}`).join(' · ');
  propNote(`PSK Reporter on ${d.band_name}${d.inside ? '' : ' (nearest amateur band)'}: ${d.reports.length} paths in the last ${d.minutes} min${d.age_s > 60 ? `, fetched ${Math.round(d.age_s / 60)} min ago` : ''}. ${modes}. Line colour = mode.`);
  if (d.wait_s) pskRetry = setTimeout(() => map.hasLayer(pskLayer) && pskLayer._load(), (d.wait_s + 3) * 1000);
};
const PROP = {'☀ Sun & night': sunGroup, 'Greyline (twilight)': greyLayer, 'MUF map (KC2G)': mufLayer, 'foF2 map (KC2G)': fof2Layer,
              'Aurora oval (NOAA)': auroraLayer, 'D-layer absorption (NOAA)': drapLayer, 'WSPR paths on this band': wsprLayer,
              'PSK Reporter on this band': pskLayer};
// Transmitting infrastructure from OpenStreetMap, for the area in view
const INFRA = [['broadcast', '📡 Broadcast & comms towers (OSM)', '#ff9f43'], ['cell', '📶 Cell sites (OSM)', '#c084fc'],
               ['military', '🎖 Military sites, public (OSM)', '#ff5d5d'], ['public', '🚓 Police, fire, municipal (OSM)', '#3b9eff'],
               ['air', '✈ Airports & navaids (OSM)', '#22c1c3'], ['ham', '📻 Ham clubs & repeaters (OSM)', '#4cc38a']];
for (const [kind, name, col] of INFRA) {
  const lyr = L.layerGroup(); lyr._kind = kind; lyr._name = name.replace(' (OSM)', '');
  lyr._load = async () => {
    const b = map.getBounds(), bb = [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()].map(x => x.toFixed(3)).join(',');
    if (lyr._bb === bb) return; lyr._bb = bb;
    infraNote(`⏳ Loading towers, sites and services for this area from OpenStreetMap… its servers are slow today, this can take 1-3 minutes the first time; after that it's instant.`);
    // Never hold a connection open while OpenStreetMap is slow: browsers allow only 6 per site, and the
    // audio and waterfall streams need theirs. One layer request at a time, given up after 6 s; the server
    // keeps loading the area in the background, and we ask again shortly (cached areas answer at once).
    while (infraBusy) await new Promise(r => setTimeout(r, 300));
    if (lyr._bb !== bb || !map.hasLayer(lyr)) return;
    infraBusy = true;
    const ctl = new AbortController(), to = setTimeout(() => ctl.abort(), 6000);
    let d;
    try { d = await (await fetch(`/api/infra?kind=${kind}&bbox=${bb}`, {signal: ctl.signal})).json(); }
    catch (e) { d = ctl.signal.aborted ? {loading: true} : {error: String(e)}; }
    finally { clearTimeout(to); infraBusy = false; }
    if (d.loading) {
      lyr._bb = null;
      infraNote('⏳ Loading this area from OpenStreetMap in the background (its servers are slow today); the layers fill in by themselves.');
      clearTimeout(lyr._retry); lyr._retry = setTimeout(() => map.hasLayer(lyr) && lyr._load(), 20000); return;
    }
    if (lyr._bb !== bb || !map.hasLayer(lyr)) return;
    if (d.zoom_in) { lyr.clearLayers(); propNote(`${esc(name)}: zoom in to about a 150 km wide area to load it.`); return; }
    if (d.error) { lyr._bb = null; propNote(`${esc(name)}: OpenStreetMap is busy, retrying in 30 s…`, true);
      clearTimeout(lyr._retry); lyr._retry = setTimeout(() => map.hasLayer(lyr) && lyr._load(), 30000); return; }
    lyr.clearLayers();
    for (const [la, lo, nm, desc, id] of d.points)
      L.circleMarker([la, lo], {radius: 4, color: '#0b0f14', weight: 1, fillColor: col, fillOpacity: 0.9, renderer: canvasR})
        .bindPopup(`<b>${esc(nm || d.label)}</b><br>${desc.map(esc).join('<br>')}<br><a href="https://www.openstreetmap.org/${id}" target="_blank" rel="noopener">OpenStreetMap ↗</a>`)
        .addTo(lyr);
    infraNote(Object.values(PROP).filter(l => l._kind && map.hasLayer(l)).map(l => `${l._name}: ${l.getLayers().length}`).join(' · ') + ' in view (as mapped in OpenStreetMap)');
  };
  PROP[name] = lyr;
}
let infraTimer = null, infraBusy = false;
function infraNote(m) { propNote(m); }
map.on('moveend', () => { clearTimeout(infraTimer); infraTimer = setTimeout(() => {
  // always load the area in view (and around it) in the background, so ticking a layer is instant
  const b = map.getBounds();
  fetch('/api/infra/prefetch?bbox=' + [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()].map(x => x.toFixed(3)).join(',')).catch(() => {});
  for (const l of Object.values(PROP)) if (l._kind && map.hasLayer(l)) l._load(); }, 700); });
const layersCtl = L.control.layers(null, PROP, {collapsed: true, position: 'topright'}).addTo(map);
const propBox = L.control({position: 'topright'});
propBox.onAdd = () => { const d = L.DomUtil.create('div'); d.id = 'spacewx'; d.innerHTML = 'space weather…'; L.DomEvent.disableClickPropagation(d); return d; };
propBox.addTo(map);
let propNoteTimer = null;
function propNote(msg, err) { const el = $('#spacewx'); el.dataset.note = msg; renderSpaceWx(); }
let swx = null;
function renderSpaceWx() {
  const el = $('#spacewx'); if (!el) return;
  let h = swx ? `SFI <b>${swx.sfi ?? '?'}</b> · Kp <b>${swx.kp != null ? swx.kp.toFixed(1) : '?'}</b>${swx.xray && !/Normal/i.test(swx.xray) ? ` · <span style="color:#ff9a9d">${esc(swx.xray)}</span>` : ''}` : 'space weather…';
  if (el.dataset.note) h += `<div class="lyr-note" style="margin:3px 0 0">${el.dataset.note}</div>`;
  el.innerHTML = h;
  el.title = swx ? `Solar flux index (10.7 cm) ${swx.sfi}: higher = higher MUF, upper bands open.\nPlanetary Kp ${swx.kp}: 0-2 quiet, 4+ disturbed (worse HF, aurora).\nX-ray: ${swx.xray || '?'} · Protons: ${swx.proton || '?'}\nSource: NOAA SWPC` : '';
}
async function loadSpaceWx() { try { swx = await (await fetch('/api/prop/spacewx')).json(); renderSpaceWx(); } catch (e) {} }
loadSpaceWx(); setInterval(loadSpaceWx, 15 * 60000);
// load on show, refresh while shown, remember choice
const shown = new Set(JSON.parse(localStorage.getItem('propLayers') || '[]'));
map.on('overlayadd', e => { shown.add(e.name); localStorage.setItem('propLayers', JSON.stringify([...shown]));
  if (e.layer === sunGroup || e.layer === greyLayer) updateSun(); if (e.layer._load) e.layer._load(); });
map.on('overlayremove', e => { shown.delete(e.name); localStorage.setItem('propLayers', JSON.stringify([...shown]));
  if (![...shown].length) { $('#spacewx').dataset.note = ''; renderSpaceWx(); } });
setInterval(() => { for (const l of [mufLayer, fof2Layer, auroraLayer, drapLayer, wsprLayer, pskLayer]) if (map.hasLayer(l)) l._load(); }, 10 * 60000);
// the WSPR layer follows the band you tune to
let wsprTimer = null;
const WSPR_BANDS = [[-1, 135.7, 137.8], [0, 472, 479], [1, 1800, 2000], [3, 3500, 4000], [5, 5250, 5450], [7, 7000, 7300], [10, 10100, 10150],
                    [14, 14000, 14350], [18, 18068, 18168], [21, 21000, 21450], [24, 24890, 24990], [28, 28000, 29700]];
const wsprBandFor = f => WSPR_BANDS.reduce((b, x) => { const d = f >= x[1] && f <= x[2] ? 0 : Math.min(Math.abs(f - x[1]), Math.abs(f - x[2])); return d < b[1] ? [x[0], d] : b; }, [null, 1e9])[0];
function wsprFollow() { pskFollow(); if (!map.hasLayer(wsprLayer)) return; clearTimeout(wsprTimer);
  wsprTimer = setTimeout(() => { if (wsprBandFor(st.freq) !== wsprBand) wsprLayer._load(); }, 800); }
function pskFollow() { if (!map.hasLayer(pskLayer)) return; clearTimeout(pskTimer);
  pskTimer = setTimeout(() => { const b = wsprBandFor(st.freq); if (b !== pskWant) pskLayer._load(); }, 1500); }
let pskTimer = null;
for (const [name, l] of Object.entries(PROP)) if (shown.has(name)) map.addLayer(l);
updateSun();

