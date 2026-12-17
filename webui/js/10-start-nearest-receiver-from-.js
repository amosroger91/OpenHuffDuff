// ================================================================ start nearest receiver from the browser's location
$('#autoNearest').checked = localStorage.getItem('autoNearest') !== '0';
$('#autoNearest').onchange = e => localStorage.setItem('autoNearest', e.target.checked ? '1' : '0');
var youMarker = null;
function autoMsg(t) { const m = $('#autoMsg'); m.style.display = t ? '' : 'none'; m.textContent = t || ''; if (t && !boot.done) $('#bootMsg').textContent = t.replace(/\s*\(.*?\)/g, '').replace(/ \| [^,]*/, '').replace(/^Listening on the nearest receiver that would take us/, 'Listening').replace(/…$/, '') + (t.endsWith('…') ? '…' : ''); }
// ---------------- loading screen: stays until the radio is streaming (or start-up gives up)
const boot = {done: false, t0: performance.now()};
// the boot display shows the real start-up state: receiver list, space weather, chosen receiver, tuning, audio buffer
(function bootPanel() {
  const cv = $('#bootSpec'); if (!cv) return;
  const g = cv.getContext('2d'), t0 = performance.now(), hist = [];
  const set = (k, cls, txt) => { const el = document.querySelector(`#boot .chk[data-k="${k}"]`); if (!el) return;
    el.className = 'chk ' + cls; if (txt != null) el.querySelector('em').textContent = txt; };
  const hav = (a, b, c, d) => { const r = Math.PI / 180, x = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2; return 12742 * Math.asin(Math.sqrt(x)); };
  let lastScale = '';
  function scale(lo, hi, step, fmt) {
    const key = lo + ':' + hi; if (key === lastScale) return; lastScale = key;
    let h = ''; for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
      const p = (v - lo) / (hi - lo) * 100, tx = p < 3 ? '0' : p > 97 ? '-100%' : '-50%';
      h += `<span style="left:${p.toFixed(2)}%;transform:translateX(${tx})">${fmt(v)}</span>`; }
    $('#bootScale').innerHTML = h;
  }
  // fixed pseudo-random "stations" so the trace looks like a band, not noise
  const peaks = Array.from({length: 26}, (_, i) => ({x: ((i * 0.6180339) % 1), h: 0.15 + ((i * 7919) % 97) / 97 * 0.55, w: 0.002 + ((i * 31) % 7) / 1400}));
  function frame(now) {
    if (!document.getElementById('bootSpec')) return;
    const el = (now - t0) / 1000, W = cv.clientWidth, H = cv.clientHeight, dpr = devicePixelRatio || 1;
    if (cv.width !== W * dpr) { cv.width = W * dpr; cv.height = H * dpr; }
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    // phosphor persistence
    g.fillStyle = 'rgba(2,14,6,.34)'; g.fillRect(0, 0, W, H);
    g.strokeStyle = 'rgba(141,255,174,.08)'; g.lineWidth = 1; g.beginPath();
    for (let i = 1; i < 10; i++) { g.moveTo(i * W / 10 + .5, 0); g.lineTo(i * W / 10 + .5, H); }
    for (let i = 1; i < 5; i++) { g.moveTo(0, i * H / 5 + .5); g.lineTo(W, i * H / 5 + .5); }
    g.stroke();
    const warm = Math.min(1, el / 1.8), tuned = !!(st.rx && st.freq), live = typeof audio !== 'undefined' && audio.live;
    const zoom = tuned ? 1 : 0;                       // full band while searching, ±20 kHz around the station once tuned
    let cursor;
    if (tuned) { cursor = 0.5; scale(st.freq - 20, st.freq + 20, 10, v => v.toFixed(0)); }
    else { cursor = 0.5 + 0.45 * Math.sin(el * 0.9); scale(0, 30, 3, v => v + ' MHz'); }
    g.beginPath();
    for (let x = 0; x <= W; x += 2) {
      const u = x / W; let y = 0.08 + 0.05 * Math.random();
      if (!zoom) for (const p of peaks) y += p.h * Math.exp(-((u - p.x) ** 2) / (2 * p.w * p.w)) * (0.8 + 0.2 * Math.sin(el * 3 + p.x * 40));
      else {
        const carrier = live ? 0.85 : 0.55;
        y += carrier * Math.exp(-((u - 0.5) ** 2) / (2 * 0.0025 ** 2));
        y += (live ? 0.32 : 0.2) * Math.exp(-((u - 0.5) ** 2) / (2 * 0.06 ** 2)) * (0.75 + 0.25 * Math.random());
        y += 0.18 * Math.exp(-((u - 0.18) ** 2) / (2 * 0.003 ** 2)) + 0.12 * Math.exp(-((u - 0.83) ** 2) / (2 * 0.004 ** 2));
      }
      y = H - 6 - y * warm * (H - 16);
      x ? g.lineTo(x, y) : g.moveTo(x, y);
    }
    g.strokeStyle = '#8dffae'; g.shadowColor = '#4dff7c'; g.shadowBlur = 6; g.lineWidth = 1.3; g.stroke(); g.shadowBlur = 0;
    const cx = cursor * W;
    g.strokeStyle = tuned ? 'rgba(255,170,90,.9)' : 'rgba(255,170,90,.55)'; g.setLineDash(tuned ? [] : [3, 3]);
    g.beginPath(); g.moveTo(cx + .5, 0); g.lineTo(cx + .5, H); g.stroke(); g.setLineDash([]);
    g.fillStyle = '#ffb36b'; g.font = '11px ui-monospace,Consolas,monospace'; g.textAlign = cx > W - 120 ? 'right' : 'left';
    g.fillText(tuned ? `${(st.freq / 1000).toFixed(3)} MHz ${st.mode.toUpperCase()}` : `${(cursor * 30).toFixed(2)} MHz`, cx + (g.textAlign === 'left' ? 6 : -6), 14);

    // check list
    set('tube', warm < 1 ? 'busy' : 'ok', warm < 1 ? `warming up ${Math.round(warm * 100)}%` : 'ready');
    if (RX.length) { const t = RX.filter(r => r.tdoa_ready).length; set('net', 'ok', `${RX.length} KiwiSDRs online · ${t} can locate`); }
    else set('net', 'busy');
    if (swx) set('wx', 'ok', `SFI ${swx.sfi ?? '?'} · Kp ${swx.kp != null ? swx.kp.toFixed(1) : '?'}${swx.xray && !/Normal/i.test(swx.xray) ? ' · ' + swx.xray : ''}`); else set('wx', 'busy');
    if (st.rx) {
      const me = youMarker && youMarker.getLatLng(), d = me ? ` · ${Math.round(hav(me.lat, me.lng, st.rx.lat, st.rx.lon))} km away` : '';
      set('rx', 'ok', st.rx.name.replace(/\s*\(.*?\)/g, '').slice(0, 46) + d);
    } else set('rx', 'busy');
    if (tuned) set('tune', 'ok', `${(st.freq).toFixed(3)} kHz ${st.mode.toUpperCase()} · step ${st.step} kHz`); else set('tune', '', '—');
    const buf = typeof ts !== 'undefined' && ts.sr ? Math.min(1, ts.total / (ts.sr * 0.5)) : 0;
    $('#bootBuf').style.width = (live ? Math.max(8, buf * 100) : 0) + '%';
    set('audio', live && buf >= 1 ? 'ok' : st.rx ? 'busy' : '', live ? (buf >= 1 ? 'streaming' : 'buffering') : st.rx ? 'connecting' : 'waiting');
    const d = new Date(); $('#bootUtc').textContent = d.toISOString().slice(11, 19);
    if (!boot.done || el < 30) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
function bootDone(delay = 0) {
  if (boot.done) return; boot.done = true;
  setTimeout(() => { $('#boot').classList.add('gone'); setTimeout(() => $('#boot').remove(), 900); }, delay);
}
setInterval(() => { if (!boot.done && audio.live && ts.total > ts.sr * 0.5) { $('#bootMsg').textContent = 'Streaming'; bootDone(300); } }, 250);
setTimeout(() => bootDone(0), 60000);                    // never keep it up forever
// ---------------- side panel: hidden until a Locate starts; ☰ opens it, ✕ closes it
function setSide(open) { $('#app').classList.toggle('noside', !open); setTimeout(() => map.invalidateSize(), 300); }
$('#sideOpen').onclick = () => setSide(true);
$('#sideClose').onclick = () => setSide(false);
// ---- pick up where you left off: receiver, frequency, mode, step and waterfall view survive a reload
const RESUME_KEY = 'lastTuned';
var resumePending = true;                 // until start-up has settled, don't overwrite the saved receiver
function saveTuned() {
  if (resumePending !== false && !st.rx) return;
  try {
    const v = wf.view, prev = lastTuned() || {};          // not listening right now: keep the last receiver
    localStorage.setItem(RESUME_KEY, JSON.stringify({freq: st.freq, mode: st.mode, step: st.step,
      host: st.rx ? st.rx.host : prev.host || null, port: st.rx ? st.rx.port : prev.port || null,
      cf: v ? v.start + v.span / 2 : null, zoom: v ? v.zoom : null, t: Date.now()}));
  } catch (e) { }
}
function lastTuned() { try { return JSON.parse(localStorage.getItem(RESUME_KEY) || 'null'); } catch (e) { return null; } }
setInterval(saveTuned, 2000);
window.addEventListener('pagehide', saveTuned);
async function resumeLast(last) {
  try { return await resumeTry(last, 0); } finally { resumePending = false; }
}
async function resumeTry(last, attempt) {
  if (!last || !last.host) return false;
  for (let i = 0; i < 40 && !RX.length; i++) await sleep(250);          // receiver list still loading
  const r = RX.find(x => x.host === last.host && (!last.port || +x.port === +last.port));
  if (!r || !canListen(r)) { autoMsg(`Your last receiver (${last.host}) ${r ? 'is full or doesn\'t cover this frequency' : 'is offline'}: finding another…`); return false; }
  if (st.rx) return true;                                               // the user picked one meanwhile
  autoMsg(`Back where you left off: ${r.name.slice(0, 50)}, ${st.freq.toFixed(3)} kHz ${st.mode.toUpperCase()}…`);
  map.setView([r.lat, r.lon], Math.max(map.getZoom(), 4));
  if (last.zoom != null) wf.req = {cf: last.cf || st.freq, zoom: last.zoom};
  listen(r);
  for (let t = 0; t < 50; t++) { await sleep(500); if (audio.live || st.rx !== r) break; }
  if (st.rx !== r) return true;
  if (audio.live) {
    if (last.zoom != null && last.cf != null) setTimeout(() => { try { wfSet(last.cf, last.zoom); } catch (e) { } }, 1500);
    autoMsg(`Back where you left off: ${r.name.slice(0, 60)}, ${st.freq.toFixed(3)} kHz ${st.mode.toUpperCase()}.`);
    return true;
  }
  stopStreams(true);
  if (attempt === 0) {                    // the page we just left may still hold its slot for a few seconds
    autoMsg(`${r.name.slice(0, 50)} is busy: trying again…`);
    await sleep(4000);
    if (!st.rx) return resumeTry(last, 1);
    return true;
  }
  autoMsg(`${r.name.slice(0, 50)} didn't answer: finding the nearest receiver instead…`);
  return false;
}
async function startNearest() {
  if (!st.rx && await resumeLast(lastTuned())) return;
  if (!$('#autoNearest').checked || st.rx) { $('#bootMsg').textContent = 'Pick a receiver on the map.'; bootDone(1200); return; }
  autoMsg('Finding your location…');
  // an unanswered permission prompt never calls back (the browser's timeout only starts once allowed),
  // so give up after 6 s and use the time zone; a later "Allow" is still used if no receiver is playing yet
  const pos = await new Promise(res => {
    const t = setTimeout(() => res({error: {message: 'no answer to the location prompt'}}), 6000);
    if (!navigator.geolocation) { clearTimeout(t); res({error: {message: 'not supported'}}); return; }
    navigator.geolocation.getCurrentPosition(p => { clearTimeout(t); res(p); }, e => { clearTimeout(t); res({error: e}); },
      {timeout: 10000, maximumAge: 3600000});
  });
  let me, how = '';
  if (!pos.error) me = {lat: pos.coords.latitude, lon: pos.coords.longitude};   // stays on this computer: only used to sort receivers
  else {                     // fall back to the time zone's main city (looked up by the local server, not online)
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    const r = await fetch('/api/tzloc?tz=' + encodeURIComponent(tz || '')).then(x => x.json()).catch(() => ({}));
    if (r.lat == null) { autoMsg(`Location not available (${pos.error.message || 'denied'}): pick a receiver on the map.`); bootDone(2500); return; }
    me = r; how = ` (approximate: your browser didn't share a location, so this is from your time zone, ${tz})`;
  }
  if (youMarker) youMarker.remove();
  youMarker = L.circleMarker([me.lat, me.lon], {radius: 6, color: '#fff', weight: 2, fillColor: '#3b9eff', fillOpacity: 1}).bindTooltip(how ? 'You (approximate, from time zone)' : 'You').addTo(map);
  drawSites();
  map.setView([me.lat, me.lon], 5);
  for (let i = 0; i < 40 && !RX.length; i++) await sleep(250);          // receiver list still loading
  const cands = RX.filter(r => canListen(r) && r.api_ok !== false && !r.full && !(r.health && r.health.bad)).sort((a, b) => gc(me, a) + rxPenalty(a) - gc(me, b) - rxPenalty(b)).slice(0, 5);
  for (const r of cands) {
    if (st.rx && st.rx !== r) return;                                    // the user picked one meanwhile
    autoMsg(`Connecting to the nearest receiver: ${r.name.slice(0, 50)} (${Math.round(gc(me, r))} km away)…`);
    listen(r);
    for (let t = 0; t < 60; t++) { await sleep(500); if (audio.live || !st.rx) break; }
    if (audio.live) { autoMsg(`Listening on the nearest receiver that would take us: ${r.name.slice(0, 60)}, ${Math.round(gc(me, r))} km away${how}.`); return; }
    if (st.rx && st.rx !== r) return;
  }
  autoMsg('None of the 5 nearest receivers would take a listener right now: pick one on the map.');
  bootDone(2500);
}
// browsers keep sound off until the page has been clicked once
function needClickForSound() { return audio.ac && audio.ac.state !== 'running' && !(typeof ts !== 'undefined' && ts.paused); }
setInterval(() => { $('#hearBanner').style.display = audio.live && needClickForSound() ? 'block' : 'none'; }, 500);
const unlock = () => { if (audio.ac && audio.ac.state !== 'running' && !(typeof ts !== 'undefined' && ts.paused)) audio.ac.resume(); };
document.addEventListener('pointerdown', unlock, true); document.addEventListener('keydown', unlock, true);

