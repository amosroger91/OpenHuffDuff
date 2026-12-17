// ================================================================ TDoA selection
function toggleSel(r, on) {
  const k = key(r); if (on === undefined) on = !selected.has(k);
  if (on) { if (r.tdoa_ready) selected.set(k, r); } else selected.delete(k);
  restyle(k); renderSel();
}
function renderSel() {
  const ul = $('#sel'); ul.innerHTML = '';
  for (const [k, r] of selected) {
    const li = document.createElement('li');
    li.innerHTML = `<span title="${esc(k)}" style="cursor:pointer">${esc(r.name)}</span>`;
    li.firstChild.onclick = () => map.panTo([r.lat, r.lon]);
    const lb = document.createElement('button'); lb.textContent = '▶'; lb.title = 'Listen'; lb.onclick = () => listen(r);
    const xb = document.createElement('button'); xb.textContent = '✕'; xb.title = 'Remove'; xb.onclick = () => toggleSel(r, false);
    const sp = document.createElement('span'); sp.style.flex = 'none'; sp.append(lb, xb); li.append(sp); ul.appendChild(li);
  }
  $('#selCount').textContent = selected.size + ' selected';
  $('#runBtn').disabled = selected.size < 3 || jobRunning;
}
$('#clearSel').onclick = () => { for (const r of [...selected.values()]) toggleSel(r, false); };
function gc(a, b) { const R = 6371, t = Math.PI / 180, dl = (b.lat - a.lat) * t, dn = (b.lon - a.lon) * t;
  const h = Math.sin(dl / 2) ** 2 + Math.cos(a.lat * t) * Math.cos(b.lat * t) * Math.sin(dn / 2) ** 2; return 2 * R * Math.asin(Math.min(1, Math.sqrt(h))); }
function pickSpread(cands, n, first) {
  const seen = new Set();
  cands = cands.filter(r => { const s = r.lat.toFixed(1) + ',' + r.lon.toFixed(1); if (seen.has(s)) return false; seen.add(s); return true; });
  const chosen = [first && cands.includes(first) ? first : cands[0]];
  while (chosen.length < Math.min(n, cands.length)) { let best = null, bd = -1;
    for (const r of cands) { const d = Math.min(...chosen.map(x => gc(x, r))); if (d > bd) { bd = d; best = r; } } chosen.push(best); }
  return chosen;
}
function setSelection(list) { for (const r of [...selected.values()]) toggleSel(r, false); list.forEach(r => toggleSel(r, true)); }
$('#autoPick').onclick = () => {
  const bounds = map.getBounds(), n = parseInt($('#pickN').value), c = map.getCenter(), ctr = {lat: c.lat, lon: c.lng};
  const cands = RX.filter(r => usable(r) && bounds.contains([r.lat, r.lon])).sort((a, b) => gc(a, ctr) - gc(b, ctr));
  if (cands.length < 3) { status('Fewer than 3 TDoA-capable receivers in view on this frequency: zoom out', true); return; }
  setSelection(pickSpread(cands, n));
};

// One-press locate. Centre: the receiver you're listening on (it hears the signal), else the map centre.
// Take 8 receivers spread out within HF skywave range of it; the solver ignores the ones that don't hear it.
$('#locate').onclick = async () => {
  if (jobRunning) return;
  // The server picks the receivers: a ring 400-2600 km around a known transmitter for this frequency
  // (or around where you're listening / the map centre), test-listens to ~14, keeps the 6 that hear it.
  const c = map.getCenter(), ctr = st.rx ? [st.rx.lat, st.rx.lon] : [c.lat, c.lng];
  setSelection([]); clearLeftPane(); setSide(true);
  startTdoa({freq: st.freq, center: ctr, calibrate: calibOn});
};
let calibOn = localStorage.getItem('calibrate') === '1';
function showCalib() { $('#calib').setAttribute('aria-pressed', String(calibOn)); $('#calib').textContent = calibOn ? '⚖ Calibrate: on' : '⚖ Calibrate'; }
$('#calib').onclick = () => { calibOn = !calibOn; localStorage.setItem('calibrate', calibOn ? '1' : '0'); showCalib(); };
showCalib();

