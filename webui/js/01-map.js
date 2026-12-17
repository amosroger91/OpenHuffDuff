// ================================================================ map
const map = L.map('map', {worldCopyJump: true}).setView([38, -30], 3);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 12, className: 'dark-tiles',
  attribution: '&copy; OpenStreetMap contributors'}).addTo(map);
const legend = L.control({position: 'bottomright'});
legend.onAdd = () => { const d = L.DomUtil.create('div', 'legend');
  d.innerHTML = '<span class="dot" style="background:#4cc38a"></span>TDoA-capable, free<br><span class="dot" style="background:#3b9eff"></span>listen only<br>' +
    '<span class="dot" style="background:#8a6bb8"></span>browser only (open on Kiwi)<br><span class="dot" style="background:#55616b"></span>full / doesn\'t cover freq<br><span class="dot" style="border:2px solid #f0a43a"></span>selected for TDoA';
  return d; };
legend.addTo(map);

function styleFor(r) {
  const k = key(r), sel = selected.has(k), on = st.rx && key(st.rx) === k;
  let fill = '#55616b', op = 0.55;
  if (!r.full && covers(r)) { fill = r.api_ok === false ? '#8a6bb8' : r.tdoa_ready ? '#4cc38a' : '#3b9eff'; op = r.api_ok === false ? 0.6 : 0.9; }
  return {radius: on ? 8 : sel ? 7 : 5, fillColor: on ? '#e5484d' : fill, fillOpacity: op,
          color: sel ? '#f0a43a' : on ? '#ff8f92' : '#0b0f12', weight: sel || on ? 3 : 1, className: on ? 'pulse' : ''};
}
function popupHtml(r) {
  const k = key(r), f = st.freq.toFixed(2);
  return `<b>${esc(r.name)}</b><br>
    <span class="hint">${r.lat.toFixed(3)}, ${r.lon.toFixed(3)} · ${r.users}/${r.users_max} users · ${r.band_lo_khz/1000}-${r.band_hi_khz/1000} MHz</span><br>
    ${r.antenna ? '<span class="hint">Antenna: ' + esc(r.antenna).slice(0, 90) + '</span><br>' : ''}
    ${r.tdoa_ready ? '<span class="ok">GPS time stamps on (' + r.fixes_min + ' fixes/min), TDoA allowed</span>'
                   : '<span class="no">Not usable for TDoA' + (r.tdoa_ok ? ' (no live GPS)' : ' (disabled by owner)') + '</span>'}
    ${r.api_ok === false ? '<br><span style="color:#c5a8f0">The owner allows browser listeners only: use Open Kiwi.</span>' : ''}
    ${r.full ? '<br><span style="color:#ff9a9d">All slots in use</span>' : ''}
    ${r.health ? `<br><span class="hint" style="color:${r.health.bad ? '#ff9a9d' : r.health.rate >= 0.8 ? '#8ff0bd' : '#ffd166'}">Worked for us ${r.health.ok} of ${r.health.ok + r.health.fail} times${r.health.bad ? ` · skipped for ${r.health.bad_min} min (${esc(r.health.why).slice(0, 70)})` : ''}</span>` : ''}
    ${!covers(r) ? '<br><span style="color:#ff9a9d">Does not cover ' + f + ' kHz</span>' : ''}
    <div class="pop-actions">
      <button data-act="listen" data-k="${esc(k)}" ${canListen(r) ? '' : 'disabled'}>▶ Listen</button>
      <button data-act="sel" data-k="${esc(k)}" ${!r.tdoa_ready ? 'disabled' : ''}>${selected.has(k) ? '− Remove from' : '+ Add to'} TDoA</button>
      <a href="http://${esc(r.host)}:${r.port}/?f=${f}${st.mode}" target="_blank" rel="noopener">Open Kiwi ↗</a>
    </div>`;
}
async function loadReceivers() {
  try { RX = await (await fetch('/api/receivers')).json(); } catch (e) { $('#rxCount').textContent = 'list failed'; return; }
  for (const r of RX) {
    const k = key(r); if (byKey.has(k)) continue; byKey.set(k, r);
    const m = L.circleMarker([r.lat, r.lon], styleFor(r)).addTo(map);
    m.bindPopup(() => popupHtml(r));
    m.bindTooltip(() => esc(r.name.slice(0, 60)), {direction: 'top', offset: [0, -4]});
    markers.set(k, m);
  }
  refreshMarkers();
}
function refreshMarkers() {
  let n = 0, t = 0;
  for (const [k, m] of markers) { const r = byKey.get(k); m.setStyle(styleFor(r)); if (!r.full && covers(r)) { n++; if (r.tdoa_ready) t++; } }
  $('#rxCount').textContent = `${n} on freq · ${t} TDoA`;
}
let markerTimer = null;
function refreshMarkersSoon() { clearTimeout(markerTimer); markerTimer = setTimeout(refreshMarkers, 300); }
function restyle(k) { const m = markers.get(k); if (m) m.setStyle(styleFor(byKey.get(k))); }
map.on('popupopen', e => {
  e.popup.getElement().querySelectorAll('button[data-act]').forEach(b => b.onclick = () => {
    const r = byKey.get(b.dataset.k);
    if (b.dataset.act === 'listen') { listen(r); map.closePopup(); }
    else { toggleSel(r); e.popup.setContent(popupHtml(r)); }
  });
});

