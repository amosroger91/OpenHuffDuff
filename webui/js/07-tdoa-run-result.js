// ================================================================ TDoA run + result
let jobRunning = false, curJob = null;
function cancelJob(why) {            // tuning away stops a Locate: its result would be for the old frequency
  if (!curJob || curJob.stopping) return;
  curJob.stopping = true;
  fetch(`/api/tdoa/${curJob.id}/cancel`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({why})}).catch(() => {});
}
function clearLeftPane() {        // a new Locate starts from a clean slate: no old result, log, banner or search
  if (resultLayer) { map.removeLayer(resultLayer); resultLayer = null; }
  $('#resBody').innerHTML = `<p class="hint" style="margin:0">Locating ${st.freq.toFixed(2)} kHz… the result will appear here.</p>`;
  $('#result').style.display = ''; $('#pastRuns').selectedIndex = -1;
  const why = $('#tdoaWhy'); why.style.display = 'none'; why.textContent = '';
  $('#log').textContent = ''; $('#log').style.display = 'none';
  $('#stSearch').value = ''; $('#stResults').innerHTML = ''; searchRes = [];
  $('#fiSchedD').open = false;
  const man = document.querySelector('details.manual:not(#fiSchedD)'); if (man) man.open = false;
  $('aside').scrollTop = 0;
}
async function startTdoa(body) {
  const res = await fetch('/api/tdoa', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  const j = await res.json(); if (!res.ok) { status(j.error, true); return; }
  watchJob(j.id);
}
$('#runBtn').onclick = () => {
  const body = {freq: st.freq, rx: [...selected.keys()], seconds: parseInt($('#secs').value), lp: parseFloat($('#lp').value), model: $('#model').value};
  if ($('#within').checked) { const b = map.getBounds(), c = b.getCenter();
    body.within = `${c.lat},${c.lng},${Math.round(gc({lat: c.lat, lon: c.lng}, {lat: b.getNorth(), lon: b.getEast()}))}`; }
  startTdoa(body);
};
async function watchJob(id) {
  let recT0 = null;
  setSide(true);
  jobRunning = true; renderSel(); $('#tdoaWhy').style.display = 'none';
  const loc = $('#locate'); loc.disabled = true; loc.classList.add('busy');
  const log = $('#log'); log.style.display = ''; log.textContent = ''; const btn = $('#runBtn');
  while (true) {
    let j; try { j = await (await fetch('/api/tdoa/' + id)).json(); } catch (e) { await sleep(1500); continue; }
    if (!curJob && j.params && j.params.freq != null) curJob = {id, freq: +j.params.freq};
    log.textContent = j.log.join('\n'); log.scrollTop = log.scrollHeight;
    btn.firstChild.textContent = j.status === 'recording' ? `Recording… ${Math.round(j.elapsed)} s ` : j.status === 'solving' ? 'Solving… ' : 'Triangulate on ';
    if (j.status === 'recording' && recT0 == null) recT0 = j.elapsed;
    const recEl = recT0 == null ? 0 : j.elapsed - recT0, wmm = /waiting (\d+)/.exec(j.progress || '');
    const secs = (j.params && j.params.seconds) || 30;
    const pr = j.status === 'probing' ? 0.08 : j.status === 'waiting' ? 0.12 + 0.18 * (60 - (wmm ? +wmm[1] : 60)) / 60
      : j.status === 'recording' ? 0.3 + Math.min(0.45, recEl / (secs + 8) * 0.45) : j.status === 'calibrating' ? 0.77 : j.status === 'solving' ? 0.8 : 0.04;
    loc.style.setProperty('--p', Math.round(pr * 100) + '%');
    const pm = /(\d+)\/(\d+)/.exec(j.progress || '');
    const wm = /waiting (\d+)/.exec(j.progress || '');
    if (j.params && j.params.rx && j.params.rx.length && !selected.size) setSelection(j.params.rx.map(k => byKey.get(k)).filter(Boolean));
    loc.textContent = j.status === 'probing' ? '◎ Finding receivers that hear it…'
      : j.status === 'waiting' && /calibration/.test(j.progress || '') ? `◎ Calibrating next: ${esc((j.params.reference || {}).station || 'reference')} in ${wm ? wm[1] : ''} s…`
      : j.status === 'calibrating' ? `◎ Recording the reference, ${esc((j.params.reference || {}).station || '')}…`
      : j.status === 'waiting' ? `◎ Got ${j.params.rx.length} receivers, starting in ${wm ? wm[1] : ''} s…`
      : j.status === 'recording'
      ? `◎ Recording: ${pm ? pm[1] + ' of ' + pm[2] : (j.params ? j.params.rx.length : '')} receivers… ${Math.round(recEl)} s`
      : j.status === 'solving' ? (pm ? `◎ Comparing receivers ${pm[1]}/${pm[2]}…` : '◎ Working it out…') : '◎ Starting…';
    if (j.status === 'solving' && pm) loc.style.setProperty('--p', Math.round(80 + 18 * pm[1] / pm[2]) + '%');
    if (j.status === 'cancelled') {
      btn.firstChild.textContent = 'Triangulate on '; jobRunning = false; curJob = null; renderSel();
      loc.disabled = false; loc.classList.remove('busy'); loc.textContent = '◎ Locate'; loc.style.setProperty('--p', '0%');
      const why = $('#tdoaWhy'); why.innerHTML = '<b>Locate stopped:</b> ' + esc(((j.log.slice(-1)[0]) || '').replace(/^stopped: /, '')) + '. Press ◎ Locate again to locate this frequency.';
      why.style.display = ''; $('#resBody').innerHTML = '<p class="hint" style="margin:0">Locate stopped.</p>';
      status('Locate stopped: you changed frequency'); return;
    }
    if (j.status === 'done' || j.status === 'failed') {
      btn.firstChild.textContent = 'Triangulate on '; jobRunning = false; curJob = null; renderSel();
      loc.disabled = false; loc.classList.remove('busy'); loc.textContent = '◎ Locate';
      const why = $('#tdoaWhy');
      if (j.status === 'done') { why.style.display = 'none'; showResult(j); loadRuns(id);
        const b = j.result.best, ll = `${Math.abs(b.lat).toFixed(2)}° ${b.lat >= 0 ? 'N' : 'S'}, ${Math.abs(b.lon).toFixed(2)}° ${b.lon >= 0 ? 'E' : 'W'}`;
        const kc = j.known_check || {}, n = kc.nearest;
        if (kc.verdict === 'mismatch') status(`⚠ Probably not ${n.station}: the fix (${ll}) is ${n.dist_km.toLocaleString()} km from its transmitter. The receivers likely timed a different signal on this frequency`, true);
        else if (b.cost > 10) status(`Rough guess only, near ${ll}: the receivers disagree, so this may be hundreds of km off`, true);
        else if (kc.verdict === 'match') status(`Located near ${ll}: ${n.dist_km} km from ${n.station} (${n.site})`);
        else status(`Located near ${ll}: see map`); }
      else {
        const deaf = j.log.find(l => l.includes('probably not hearing'));
        const fails = j.log.filter(l => /^\s*FAIL\s/.test(l)).map(l => l.trim().split(/\s+/)[1]);
        const last = [...j.log].reverse().find(l => l.trim()) || 'unknown error';
        let h = '<b>Triangulation failed.</b> ' + esc(last.replace(/^\s+/, ''));
        if (fails.length) h += '<br>No recording from: ' + esc(fails.join(', '));
        if (deaf) h += '<br>' + esc(deaf.trim().replace(/^no common/, 'No common').replace(/rx_|_8073/g, '').replace(/_proxy_kiwisdr_com/g, ''));
        why.innerHTML = h; why.style.display = '';
        const noShared = j.log.some(l => l.startsWith('NO SHARED SIGNAL'));
        if (!noShared && j.log.some(l => l.startsWith('NO CROSS-CHECK'))) why.innerHTML = '<b>Not verified, so no position shown.</b> A few receivers matched, '
          + 'but not enough of them to cross-check each other, and an unchecked fix is often hundreds of km off. Try a stronger signal or another time of day.';
        if (noShared) why.innerHTML = '<b>Nothing to line up.</b> The receivers picked up the carrier, but no modulation common to them stood out from the noise. '
          + 'This happens with a bare or very weak carrier, or a frequency several stations share at once (10 MHz: WWV, WWVH, BPM…). Try a stronger station or another time of day.'
          + (fails.length ? '<br>No recording from: ' + esc(fails.join(', ')) : '');
        status(noShared ? 'Could not locate: no shared signal between receivers' : deaf || fails.length ? 'Could not locate: too few receivers heard it. Try again, or tune to a stronger signal.' : 'Could not locate this signal: see the left panel', true);
      }
      break;
    }
    await sleep(1200);
  }
}
function knownHtml(kc) {
  if (!kc || kc.verdict === 'error') return '';
  if (kc.verdict === 'unlisted') return `<p class="hint" style="margin:6px 0">No transmitter with a known site is scheduled on this frequency at this time, so this fix can't be checked against the schedule.</p>`;
  const n = kc.nearest, others = kc.stations.slice(1, 4).map(o => `${esc(o.station)} (${o.dist_km.toLocaleString()} km)`).join(', ');
  const line = `${esc(n.station)}, ${esc(n.site)}${n.approx ? ' (site approximate)' : ''}: <b>${n.dist_km.toLocaleString()} km</b> from the fix`;
  if (kc.verdict === 'match') return `<p style="margin:6px 0;color:#3fb950">✓ Matches the schedule: ${line}.${others ? ` <span class="hint">Also listed: ${others}.</span>` : ''}</p>`;
  return `<div style="margin:8px 0;padding:8px 10px;border:1px solid #e5484d;border-radius:6px;background:rgba(229,72,77,.1)">
    <b style="color:#e5484d">⚠ Doesn't match any scheduled transmitter</b><br>Nearest listed on this frequency: ${line}.
    ${others ? `Others: ${others}.<br>` : ''}
    The receivers probably timed a different, stronger signal: interference, a jammer, an unlisted station or a radar. Treat this position as <b>that</b> signal's, not the scheduled station's.</div>`;
}
function showResult(j) {
  const R = j.result; if (!R) return;
  if (resultLayer) map.removeLayer(resultLayer);
  resultLayer = L.layerGroup().addTo(map);
  const col = {0.01: '#fde725', 0.1: '#f98e09', 0.5: '#e5484d'};
  if (j.contours) L.geoJSON(j.contours, {style: f => ({color: col[f.properties.level], weight: 1.5, fillOpacity: 0.12})}).addTo(resultLayer);
  const pts = [];
  R.receivers.forEach(r => { pts.push([r.lat, r.lon]); L.circleMarker([r.lat, r.lon], {radius: 9, color: '#f0a43a', weight: 2, fill: false}).bindTooltip(esc(r.name)).addTo(resultLayer); });
  R.candidates.filter((c, i) => i === 0 || c.cost - R.best.cost < 10).forEach((c, i) => { pts.push([c.lat, c.lon]);
    L.marker([c.lat, c.lon], {opacity: i ? 0.55 : 1}).bindPopup(`<b>${i ? 'Alternative' : 'Best estimate'}</b><br>${c.lat.toFixed(3)}, ${c.lon.toFixed(3)}<br>cost ${c.cost.toFixed(2)}`).addTo(resultLayer); });
  const kc = j.known_check;
  if (kc && kc.stations) kc.stations.forEach((o, i) => {
    const bad = kc.verdict === 'mismatch';
    L.circleMarker([o.lat, o.lon], {radius: 7, color: bad ? '#e5484d' : '#3fb950', weight: 2, fillOpacity: 0.5})
      .bindTooltip(`${esc(o.station)} · ${esc(o.site)}${o.approx ? ' (approximate)' : ''} · ${o.dist_km} km from the fix`).addTo(resultLayer);
    if (i === 0) { L.polyline([[R.best.lat, R.best.lon], [o.lat, o.lon]], {color: bad ? '#e5484d' : '#3fb950', weight: 2, dashArray: '6 6'}).addTo(resultLayer);
      if (o.dist_km < 4000) pts.push([o.lat, o.lon]); }
  });
  map.fitBounds(pts, {padding: [40, 40], maxZoom: 7});
  const b = R.best, amb = R.candidates.slice(1).filter(c => c.cost - b.cost < 4), used = R.pairs.filter(p => p.ok).length;
  let h = `<div class="big">${b.lat.toFixed(3)}, ${b.lon.toFixed(3)}</div><div class="hint">model ${R.model} · ${used}/${R.pairs.length} pairs used · rms residual ${R.rms_residual_ms.toFixed(3)} ms · cost ${b.cost.toFixed(2)}</div>`;
  if (amb.length) h += `<p style="color:var(--warn);margin:6px 0">Ambiguous: ${amb.map(c => c.lat.toFixed(2) + ', ' + c.lon.toFixed(2)).join('; ')} fits about as well. Add receivers, or tick "Only accept a solution inside the current map view".</p>`;
  if (b.cost > 10) h += `<p style="color:var(--warn);margin:6px 0">Poor fit: some receivers may not hear the signal, or paths are mixed ground/sky wave.</p>`;
  h += knownHtml(j.known_check);
  if (R.calibration) {
    const rf = (j.params && j.params.reference) || {};
    h += `<p class="hint" style="margin:6px 0;color:#8ff0bd">⚖ Calibrated on ${esc(rf.station || 'a known transmitter')}${rf.khz ? ' (' + rf.khz + ' kHz, ' + esc(rf.site || '') + ')' : ''}: it fit its own known site to ${R.calibration.ref_rms_ms.toFixed(3)} ms.</p>`;
  } else if (j.params && j.params.calibrate) {
    const why = (j.log || []).filter(l => /^calibration:|^! reference/.test(l)).slice(-1)[0] || 'no usable reference';
    h += `<p class="hint" style="margin:6px 0">⚖ Not calibrated: ${esc(why.replace(/^calibration: |^! reference:? ?/, ''))}</p>`;
  }
  h += '<table><tr><th>pair</th><th class="num">Δt ms</th><th class="num">ρ</th><th class="num">resid</th><th></th></tr>';
  const nm = s => esc(s.replace(/^rx_/, '').replace(/_proxy_kiwisdr_com/, '').replace(/_\d+$/, '').slice(0, 12));
  for (const p of R.pairs) h += `<tr><td>${nm(p.a)} – ${nm(p.b)}</td><td class="num">${(p.tdoa_s * 1e3).toFixed(3)}</td><td class="num">${p.rho.toFixed(2)}</td>
      <td class="num">${p.resid_ms != null ? p.resid_ms.toFixed(2) : ''}</td><td class="${p.ok ? 'ok' : 'no'}">${p.ok ? '✓' : '✗'}</td></tr>`;
  h += `</table><p class="hint" style="margin-top:8px"><a style="color:var(--accent2)" target="_blank" href="/runs/${esc(j.id)}/heatmap.png">heatmap</a> ·
        <a style="color:var(--accent2)" target="_blank" href="/runs/${esc(j.id)}/map.html">standalone map</a> · <a href="#" id="clearRes" style="color:var(--muted)">clear from map</a></p>`;
  $('#resBody').innerHTML = h; $('#result').style.display = '';
  $('#clearRes').onclick = e => { e.preventDefault(); if (resultLayer) map.removeLayer(resultLayer); resultLayer = null; };
}
async function loadRuns(current) {
  const r = await (await fetch('/api/tdoa')).json(), s = $('#pastRuns'); s.innerHTML = '';
  for (const id of r.runs) { const o = document.createElement('option'); o.value = o.textContent = id; s.appendChild(o); }
  if (current) s.value = current; if (r.runs.length) $('#result').style.display = '';
  return r;
}
$('#pastRuns').onchange = async e => showResult(await (await fetch('/api/tdoa/' + e.target.value)).json());

