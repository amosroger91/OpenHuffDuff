// ================================================================ world-map layers of the "geochron" kind
// Grid squares, CQ / ITU zones, the moon, DX cluster spots, satellites, earthquakes / storms / fires,
// rain radar and world clocks; plus a right-click card for any spot on the map (grid, zones, sunrise and
// sunset, distance and heading). Data comes from geolayers.py; the moon and the grid are computed here.
(function () {
  const R = Math.PI / 180;
  const addLayer = (name, lyr) => { PROP[name] = lyr; layersCtl.addOverlay(lyr, name); if (shown.has(name)) map.addLayer(lyr); };

  // ---- Maidenhead grid: fields (20°×10°) always, squares (2°×1°) from zoom 4, subsquares from zoom 8
  const Grid = L.GridLayer.extend({ createTile(c) {
    const t = document.createElement('canvas'), sz = this.getTileSize(); t.width = sz.x; t.height = sz.y;
    const g = t.getContext('2d'), z = c.z;
    const nw = map.unproject([c.x * sz.x, c.y * sz.y], z), se = map.unproject([(c.x + 1) * sz.x, (c.y + 1) * sz.y], z);
    const levels = [[20, 10, 'rgba(255,214,140,.32)', 1, 0]];
    if (z >= 4) levels.push([2, 1, 'rgba(255,214,140,.13)', 1, 1]);
    if (z >= 8) levels.push([2 / 24, 1 / 24, 'rgba(255,214,140,.08)', 1, 2]);
    const px = (lat, lon) => { const p = map.project([lat, lon], z); return [p.x - c.x * sz.x, p.y - c.y * sz.y]; };
    for (const [dl, dt, col, w] of levels) {
      g.strokeStyle = col; g.lineWidth = w; g.beginPath();
      for (let lon = Math.floor(nw.lng / dl) * dl; lon <= se.lng; lon += dl) { const [x] = px(0, lon); g.moveTo(Math.round(x) + .5, 0); g.lineTo(Math.round(x) + .5, sz.y); }
      for (let lat = Math.floor(se.lat / dt) * dt; lat <= nw.lat; lat += dt) { const [, y] = px(lat, 0); g.moveTo(0, Math.round(y) + .5); g.lineTo(sz.x, Math.round(y) + .5); }
      g.stroke();
    }
    // labels at the finest level drawn, if the cells are big enough to hold one
    const [dl, dt] = levels[levels.length - 1], [x0] = px(0, 0), [x1] = px(0, dl);
    if (Math.abs(x1 - x0) > 60) {
      g.font = `${z >= 8 ? 9 : 10}px ui-monospace,Consolas,monospace`; g.fillStyle = 'rgba(255,224,170,.42)'; g.textAlign = 'center'; g.textBaseline = 'middle';
      for (let lon = Math.floor(nw.lng / dl) * dl; lon < se.lng; lon += dl)
        for (let lat = Math.floor(se.lat / dt) * dt; lat < nw.lat; lat += dt) {
          const [x, y] = px(lat + dt / 2, lon + dl / 2);
          if (x > -20 && x < sz.x + 20 && y > -10 && y < sz.y + 10) g.fillText(locator(lat + dt / 2, lon + dl / 2, levels.length), x, y);
        }
    }
    return t;
  } });
  addLayer('# Maidenhead grid squares', new Grid({zIndex: 260, updateWhenZooming: false}));

  // ---- CQ and ITU zones
  function zoneLayer(kind, colour) {
    const grp = L.layerGroup();
    grp._load = async () => {
      if (grp._done) return; grp._done = true;
      const g = await fetch('/api/geo/' + kind).then(r => r.json()).catch(() => null);
      if (!g) { grp._done = false; propNote(kind.toUpperCase() + ' zones: could not load', true); return; }
      zoneData[kind] = g;
      L.geoJSON(g, {style: {color: colour, weight: 1.3, opacity: .75, fill: false, dashArray: kind === 'itu' ? '5 4' : null}, interactive: false}).addTo(grp);
      for (const f of g.features) {
        const b = L.geoJSON(f).getBounds(), c = b.getCenter(), at = f.properties.lat != null ? L.latLng(f.properties.lat, c.lng) : c;
        L.tooltip({permanent: true, direction: 'center', className: 'zonel ' + kind}).setLatLng(at).setContent(String(f.properties.zone)).addTo(grp);
      }
      propNote(`${kind.toUpperCase()} zones (${g.features.length}), from HB9HIL/hamradio-zones-geojson.`);
    };
    return grp;
  }
  const zoneData = {};
  addLayer('CQ zones', zoneLayer('cq', '#ff7eb6'));
  addLayer('ITU zones', zoneLayer('itu', '#9ad0ff'));

  // ---- the moon: position (low precision, ~0.3°) and phase
  function moon(d = new Date()) {
    const n = d.getTime() / 86400000 + 2440587.5 - 2451545.0;
    const Lm = 218.316 + 13.176396 * n, M = (134.963 + 13.064993 * n) * R, F = (93.272 + 13.229350 * n) * R;
    const lam = (Lm + 6.289 * Math.sin(M)) * R, bet = 5.128 * Math.sin(F) * R, eps = 23.439 * R;
    const dec = Math.asin(Math.sin(bet) * Math.cos(eps) + Math.cos(bet) * Math.sin(eps) * Math.sin(lam));
    const ra = Math.atan2(Math.sin(lam) * Math.cos(eps) - Math.tan(bet) * Math.sin(eps), Math.cos(lam));
    const gmst = (280.46061837 + 360.98564736629 * n) % 360;
    const lon = ((ra / R - gmst) % 360 + 540) % 360 - 180;
    const Ls = (280.460 + 0.9856474 * n) % 360, gs = (357.528 + 0.9856003 * n) * R, lamS = Ls + 1.915 * Math.sin(gs) + 0.02 * Math.sin(2 * gs);
    const el = ((lam / R - lamS) % 360 + 360) % 360;                     // 0 new, 180 full
    return {lat: dec / R, lon, illum: (1 - Math.cos(el * R)) / 2, waxing: el < 180, age: el / 360 * 29.53};
  }
  const phaseName = m => { const a = m.age; return a < 1.8 ? 'New moon' : a < 5.5 ? 'Waxing crescent' : a < 9.2 ? 'First quarter' : a < 12.9 ? 'Waxing gibbous'
    : a < 16.6 ? 'Full moon' : a < 20.3 ? 'Waning gibbous' : a < 24 ? 'Last quarter' : a < 27.7 ? 'Waning crescent' : 'New moon'; };
  function moonSvg(m, s = 26) {        // lit part drawn as two half-ellipses
    const r = s / 2 - 1, k = Math.cos(m.illum * Math.PI) * r, lit = '#f4f1e6', dark = '#2a2e38';
    const side = m.waxing ? 1 : 0;
    return `<svg width="${s}" height="${s}" viewBox="${-s / 2} ${-s / 2} ${s} ${s}"><circle r="${r}" fill="${dark}" stroke="#9aa3b2" stroke-width=".8"/>
      <path d="M0 ${-r} A${r} ${r} 0 0 ${side} 0 ${r} A${Math.abs(k)} ${r} 0 0 ${(k > 0) === !!side ? 1 - side : side} 0 ${-r}" fill="${lit}"/></svg>`;
  }
  const moonMk = L.marker([0, 0], {interactive: true, zIndexOffset: 880, icon: L.divIcon({className: 'moonicon', html: '', iconSize: [26, 26], iconAnchor: [13, 13]})});
  const moonLyr = L.layerGroup([moonMk]);
  moonLyr._load = () => {
    const m = moon(); moonMk.setLatLng([m.lat, m.lon]);
    moonMk.setIcon(L.divIcon({className: 'moonicon', html: moonSvg(m), iconSize: [26, 26], iconAnchor: [13, 13]}));
    moonMk.bindTooltip(`<b>${phaseName(m)}</b>, ${Math.round(m.illum * 100)}% lit · ${m.age.toFixed(1)} days old<br>Overhead at ${m.lat.toFixed(1)}°, ${m.lon.toFixed(1)}°<br><span class="hint">Moon bounce (EME) works when both ends can see it.</span>`);
  };
  addLayer('🌙 Moon (position & phase)', moonLyr);
  setInterval(() => map.hasLayer(moonLyr) && moonLyr._load(), 120000);

  // ---- DX cluster spots
  const BANDCOL = {'160m': '#8e7dff', '80m': '#5b6ee1', '60m': '#3b9eff', '40m': '#22c1c3', '30m': '#4cc38a', '20m': '#a6e22e',
                   '17m': '#ffd166', '15m': '#f8961e', '12m': '#ff7b54', '10m': '#ff5d5d', '6m': '#ff4dc4'};
  const dxLyr = L.layerGroup();
  dxLyr._load = async () => {
    const d = await fetch('/api/geo/dx').then(r => r.json()).catch(() => null); dxLyr.clearLayers();
    if (!d || d.error) { propNote('DX cluster: could not load', true); return; }
    const mine = (typeof wsprBandFor === 'function' && st.freq) ? (wsprBandFor(st.freq) + 'm').replace(/^-1m$/, '') : '';
    for (const s of d.spots.slice().reverse()) {
      const col = BANDCOL[s.band] || '#c9d3db', on = !mine || s.band === mine || mine === 'nullm';
      L.polyline(greatCircle(s.sp_ll, s.dx_ll), {color: col, weight: on ? 1.6 : 0.8, opacity: on ? .75 : .25, renderer: canvasR, interactive: false}).addTo(dxLyr);
      L.circleMarker(s.dx_ll, {radius: on ? 4 : 2.5, color: '#0b0f14', weight: 1, fillColor: col, fillOpacity: on ? .95 : .4, renderer: canvasR})
        .bindTooltip(`<b>${esc(s.dx)}</b> (${esc(s.dx_country)}) on <b>${s.khz.toFixed(1)} kHz</b> ${esc(s.band)}<br>spotted by ${esc(s.spotter)} (${esc(s.sp_country)}) · ${esc(s.utc.slice(0, 2) + ':' + s.utc.slice(2, 4))} UTC${s.comment ? '<br><i>' + esc(s.comment) + '</i>' : ''}<br><span class="hint">click to tune</span>`)
        .on('click', () => { setMode(s.khz < 10000 ? 'lsb' : 'usb'); if (/\bCW\b/i.test(s.comment) || (s.khz % 1000) < 60) setMode('cw'); setFreq(s.khz); })
        .addTo(dxLyr);
    }
    propNote(`DX cluster: the last ${d.spots.length} spots (${esc(d.source)}), from each spotter's country to the station spotted, coloured by band${mine && mine !== 'nullm' ? '; ' + mine + ' (the band you are on) is highlighted' : ''}. Click a dot to tune there.`);
  };
  addLayer('📣 DX cluster spots', dxLyr);
  setInterval(() => map.hasLayer(dxLyr) && dxLyr._load(), 90000);

  // ---- satellites
  const satLyr = L.layerGroup();
  let satSel = null;
  satLyr._load = async () => {
    const d = await fetch('/api/geo/sats').then(r => r.json()).catch(() => null); satLyr.clearLayers();
    if (!d || d.error) { propNote('Satellites: could not load', true); return; }
    for (const s of d.sats) {
      const big = s.iss || s.name === satSel;
      if (big) {
        L.polyline(splitDateline(s.track), {color: s.iss ? '#ffd166' : '#9ad0ff', weight: 1.5, opacity: .8, dashArray: '6 5', renderer: canvasR, interactive: false}).addTo(satLyr);
        L.circle([s.lat, s.lon], {radius: s.footprint_km * 1000, color: s.iss ? '#ffd166' : '#9ad0ff', weight: 1, fillOpacity: .06, interactive: false}).addTo(satLyr);
      }
      L.marker([s.lat, s.lon], {zIndexOffset: s.iss ? 870 : 860, icon: L.divIcon({className: 'saticon' + (s.iss ? ' iss' : ''), html: s.iss ? '🛰' : '•', iconSize: [18, 18], iconAnchor: [9, 9]})})
        .bindTooltip(`<b>${esc(s.name)}</b><br>${s.alt_km} km up · seen within ${s.footprint_km} km of the point below it<br><span class="hint">${s.iss ? 'ISS: ham radio voice 145.800 MHz FM, APRS 145.825 · ' : ''}click to show its track</span>`)
        .on('click', () => { satSel = satSel === s.name ? null : s.name; satLyr._load(); })
        .addTo(satLyr);
    }
    propNote(`Satellites: ${d.sats.length} amateur satellites plus the space stations (${esc(d.source)}). Dashed: the next 90 minutes of ground track; the circle is the area that can hear it now. Click one to track it.`);
  };
  addLayer('🛰 Satellites & ISS', satLyr);
  setInterval(() => map.hasLayer(satLyr) && satLyr._load(), 30000);

  // ---- earthquakes, storms, wildfires, volcanoes
  const evLyr = L.layerGroup();
  evLyr._load = async () => {
    const d = await fetch('/api/geo/events').then(r => r.json()).catch(() => null); evLyr.clearLayers();
    if (!d) { propNote('Events: could not load', true); return; }
    const ICON = {quake: '◉', storm: '🌀', fire: '🔥', volcano: '🌋'}, n = {};
    for (const e of d.events) {
      n[e.kind] = (n[e.kind] || 0) + 1;
      const when = typeof e.when === 'number' ? new Date(e.when * 1000).toISOString().slice(0, 16).replace('T', ' ') + ' UTC' : (e.when || '').slice(0, 16).replace('T', ' ');
      if (e.track && e.track.length > 1) L.polyline(splitDateline(e.track), {color: '#c9a7ff', weight: 1.5, opacity: .8, renderer: canvasR, interactive: false}).addTo(evLyr);
      const mk = e.kind === 'quake'
        ? L.circleMarker([e.lat, e.lon], {radius: 3 + (e.mag - 4) * 3, color: '#ff9f43', weight: 1.5, fillColor: '#ff5d5d', fillOpacity: .45, renderer: canvasR})
        : L.marker([e.lat, e.lon], {icon: L.divIcon({className: 'evicon', html: ICON[e.kind], iconSize: [20, 20], iconAnchor: [10, 10]})});
      mk.bindPopup(`<b>${esc(e.title)}</b><br>${esc(when)}${e.url ? `<br><a href="${esc(e.url)}" target="_blank" rel="noopener">details ↗</a>` : ''}`).addTo(evLyr);
    }
    propNote(`Natural events: ${n.quake || 0} earthquakes M4.5+ in the last day, ${n.storm || 0} storms, ${n.fire || 0} wildfires, ${n.volcano || 0} volcanoes (${esc(d.source)}). Storms and fires can take out power and stations; thunderstorms add static (QRN).`);
  };
  addLayer('🌋 Earthquakes, storms & fires', evLyr);
  setInterval(() => map.hasLayer(evLyr) && evLyr._load(), 15 * 60000);

  // ---- rain radar (RainViewer tiles)
  const rainLyr = L.layerGroup();
  rainLyr._load = async () => {
    const d = await fetch('/api/geo/weather').then(r => r.json()).catch(() => null); rainLyr.clearLayers();
    if (!d || !d.radar) { propNote('Rain radar: not available right now', true); return; }
    L.tileLayer(d.radar, {opacity: .7, maxNativeZoom: 7, maxZoom: 18, zIndex: 240, attribution: 'Radar: <a href="https://www.rainviewer.com" target="_blank">RainViewer</a>'}).addTo(rainLyr);
    propNote(`Rain radar from ${new Date(d.radar_time * 1000).toISOString().slice(11, 16)} UTC (RainViewer). Heavy rain cells usually mean thunderstorms: static crashes (QRN) on the low bands.`);
  };
  addLayer('🌧 Rain radar', rainLyr);
  setInterval(() => map.hasLayer(rainLyr) && rainLyr._load(), 10 * 60000);

  // ---- world clocks
  const clockBox = L.control({position: 'bottomleft'});
  clockBox.onAdd = () => { const d = L.DomUtil.create('div'); d.id = 'clocks'; L.DomEvent.disableClickPropagation(d); return d; };
  const CITIES = [['UTC', 'UTC'], ['Local', undefined], ['Los Angeles', 'America/Los_Angeles'], ['New York', 'America/New_York'], ['London', 'Europe/London'],
                  ['Moscow', 'Europe/Moscow'], ['Delhi', 'Asia/Kolkata'], ['Tokyo', 'Asia/Tokyo'], ['Sydney', 'Australia/Sydney']];
  function tickClocks() {
    const el = $('#clocks'); if (!el) return;
    const now = new Date();
    el.innerHTML = CITIES.map(([n, tz]) => `<div><span>${n}</span><b>${now.toLocaleTimeString('en-GB', {timeZone: tz, hour: '2-digit', minute: '2-digit'})}</b><i>${now.toLocaleDateString('en-GB', {timeZone: tz, weekday: 'short'})}</i></div>`).join('');
  }
  const clockLyr = L.layerGroup();
  clockLyr.onAdd = function (m) { clockBox.addTo(m); tickClocks(); this._t = setInterval(tickClocks, 15000); };
  clockLyr.onRemove = function () { clockBox.remove(); clearInterval(this._t); };
  addLayer('🕓 World clocks', clockLyr);

  // ---- helpers
  function splitDateline(pts) {                 // break a track where it jumps across ±180°
    const out = [[]];
    for (let i = 0; i < pts.length; i++) { if (i && Math.abs(pts[i][1] - pts[i - 1][1]) > 180) out.push([]); out[out.length - 1].push(pts[i]); }
    return out;
  }
  function greatCircle(a, b, n = 32) {
    const [la1, lo1, la2, lo2] = [a[0] * R, a[1] * R, b[0] * R, b[1] * R];
    const d = 2 * Math.asin(Math.sqrt(Math.sin((la2 - la1) / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin((lo2 - lo1) / 2) ** 2));
    if (d < 1e-6) return [a, b];
    const pts = [];
    for (let i = 0; i <= n; i++) {
      const f = i / n, A = Math.sin((1 - f) * d) / Math.sin(d), B = Math.sin(f * d) / Math.sin(d);
      const x = A * Math.cos(la1) * Math.cos(lo1) + B * Math.cos(la2) * Math.cos(lo2), y = A * Math.cos(la1) * Math.sin(lo1) + B * Math.cos(la2) * Math.sin(lo2), z = A * Math.sin(la1) + B * Math.sin(la2);
      pts.push([Math.atan2(z, Math.hypot(x, y)) / R, Math.atan2(y, x) / R]);
    }
    for (let i = 1; i < pts.length; i++) while (pts[i][1] - pts[i - 1][1] > 180) pts[i][1] -= 360, 0; // keep it continuous
    for (let i = 1; i < pts.length; i++) while (pts[i][1] - pts[i - 1][1] < -180) pts[i][1] += 360;
    return pts;
  }
  function locator(lat, lon, n = 3) {
    lon = ((lon + 180) % 360 + 360) % 360; lat = Math.min(179.999, Math.max(0, lat + 90));
    const A = 'ABCDEFGHIJKLMNOPQRSTUVWX';
    let s = A[Math.floor(lon / 20)] + A[Math.floor(lat / 10)];
    if (n > 1) s += Math.floor(lon % 20 / 2) + '' + Math.floor(lat % 10);
    if (n > 2) s += A[Math.floor(lon % 2 * 12)].toLowerCase() + A[Math.floor(lat % 1 * 24)].toLowerCase();
    return s;
  }
  window.maidenhead = locator;
  function inPoly(pt, ring) {               // ray casting, [lon, lat]
    let c = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if ((yi > pt[1]) !== (yj > pt[1]) && pt[0] < (xj - xi) * (pt[1] - yi) / (yj - yi) + xi) c = !c;
    }
    return c;
  }
  function zoneAt(kind, lat, lon) {
    const g = zoneData[kind]; if (!g) return null;
    for (const f of g.features) {
      const polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
      for (const p of polys) for (const dx of [0, -360, 360]) if (inPoly([lon + dx, lat], p[0])) return f.properties.zone;
    }
    return null;
  }
  function sunTimes(lat, lon) {             // today's sunrise / sunset (UTC) by stepping the sun's height
    const d0 = new Date(); d0.setUTCHours(0, 0, 0, 0);
    let prev = null, rise = null, set = null;
    for (let m = 0; m <= 1440; m += 4) {
      const t = new Date(d0.getTime() + m * 60000), h = sunElev(lat, lon, sunPos(t)) + 0.833;
      if (prev != null && prev < 0 && h >= 0) rise = rise || t;
      if (prev != null && prev >= 0 && h < 0) set = set || t;
      prev = h;
    }
    return {rise, set, up: prev >= 0};
  }
  const hm = t => t ? t.toISOString().slice(11, 16) : '—';
  function bearing(a, b) {
    const [la1, lo1, la2, lo2] = [a[0] * R, a[1] * R, b[0] * R, b[1] * R];
    const y = Math.sin(lo2 - lo1) * Math.cos(la2), x = Math.cos(la1) * Math.sin(la2) - Math.sin(la1) * Math.cos(la2) * Math.cos(lo2 - lo1);
    const km = 6371 * 2 * Math.asin(Math.sqrt(Math.sin((la2 - la1) / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin((lo2 - lo1) / 2) ** 2));
    return [(Math.atan2(y, x) / R + 360) % 360, km];
  }
  // right-click anywhere: what's here
  map.on('contextmenu', async e => {
    const {lat} = e.latlng, lon = ((e.latlng.lng + 540) % 360) - 180;
    for (const k of ['cq', 'itu']) if (!zoneData[k]) { const g = await fetch('/api/geo/' + k).then(r => r.json()).catch(() => null); if (g) zoneData[k] = g; }
    const s = sunTimes(lat, lon), el = sunElev(lat, lon, sunPos()), sol = new Date(Date.now() + lon / 15 * 3600000).toISOString().slice(11, 16);
    let from = '';
    const ref = st.rx ? [st.rx.lat, st.rx.lon] : null;
    if (myStation.lat != null) { const [brg, km] = bearing([myStation.lat, myStation.lon], [lat, lon]); from += `<br>From you${myStation.call ? ' (' + esc(myStation.call) + ')' : ''}: <b>${Math.round(km).toLocaleString()} km</b> at <b>${Math.round(brg)}°</b> (long path ${Math.round((brg + 180) % 360)}°)`; }
    if (ref) { const [brg, km] = bearing(ref, [lat, lon]); from += `<br>From ${esc((st.rx.name || st.rx.host).split(',')[0])}: <b>${Math.round(km).toLocaleString()} km</b> at <b>${Math.round(brg)}°</b> (long path ${Math.round((brg + 180) % 360)}°)`; }
    L.popup().setLatLng(e.latlng).setContent(
      `<b>${lat.toFixed(3)}°, ${lon.toFixed(3)}°</b> · grid <b>${locator(lat, lon)}</b><br>` +
      `CQ zone <b>${zoneAt('cq', lat, lon) ?? '?'}</b> · ITU zone <b>${zoneAt('itu', lat, lon) ?? '?'}</b><br>` +
      `Sun ${el >= 0 ? 'up' : 'down'} (${el.toFixed(0)}°) · rise ${hm(s.rise)} · set ${hm(s.set)} UTC · local solar time ${sol}` + from).openOn(map);
  });
})();
