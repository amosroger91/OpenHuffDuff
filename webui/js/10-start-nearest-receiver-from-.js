// ================================================================ start nearest receiver from the browser's location
$('#autoNearest').checked = localStorage.getItem('autoNearest') !== '0';
$('#autoNearest').onchange = e => localStorage.setItem('autoNearest', e.target.checked ? '1' : '0');
var youMarker = null;
function autoMsg(t) { const m = $('#autoMsg'); m.style.display = t ? '' : 'none'; m.textContent = t || ''; if (t && !boot.done) $('#bootMsg').textContent = t.replace(/\s*\(.*?\)/g, '').replace(/ \| [^,]*/, '').replace(/^Listening on the nearest receiver that would take us/, 'Listening').replace(/…$/, '') + (t.endsWith('…') ? '…' : ''); }
// ---------------- loading screen: stays until the radio is streaming (or start-up gives up)
const boot = {done: false, t0: performance.now()};
// start-up, like a radio powering on: the black logo screen, then one loading figure that follows the real
// start-up (receiver list, receiver chosen, connected, audio buffered), then straight to the radio
(function bootPanel() {
  if (!$('#boot')) return;
  const t0 = performance.now();
  let shown = 0;
  function frame(now) {
    const b = document.getElementById('boot'); if (!b) return;
    const el = (now - t0) / 1000;
    if (el > 1.8 && b.classList.contains('logo')) { b.classList.remove('logo'); b.classList.add('load'); }
    const live = typeof audio !== 'undefined' && audio.live;
    const buf = live && typeof ts !== 'undefined' && ts.sr ? Math.min(1, ts.total / (ts.sr * 0.5)) : 0;
    // each stage has a floor and a ceiling; time creeps the figure up toward the ceiling while we wait
    const [lo, hi] = boot.done ? [100, 100] : live ? [75 + 24 * buf, 99] : st.rx ? [50, 74] : RX.length ? [25, 49] : [1, 24];
    const target = Math.max(lo, Math.min(hi, lo + (hi - lo) * (1 - Math.exp(-el / 6))));
    if (shown < target) shown = Math.min(target, shown + (boot.done ? 6 : 1.2));
    $('#bootPct').textContent = Math.max(1, Math.floor(shown)) + '%';
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
function bootDone(delay = 0) {
  if (boot.done) return; boot.done = true;
  // show the loading screen at 100% for a moment (and the logo for its full time), then cut straight to the radio
  const wait = Math.max(delay, 2100 - (performance.now() - boot.t0)) + 350;
  setTimeout(() => { const el = $('#boot'); if (el) { el.classList.add('gone'); el.remove(); } }, wait);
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
  await stationP;
  if (myStation.lat != null) { placeYou(); return pickNearest({lat: myStation.lat, lon: myStation.lon}, ''); }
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
  youMarker = L.circleMarker([me.lat, me.lon], {radius: 6, color: '#fff', weight: 2, fillColor: '#3b9eff', fillOpacity: 1}).bindTooltip(how ? 'You (approximate, from time zone; set your location under ⚙ My station)' : 'You').addTo(map);
  return pickNearest(me, how);
}
// the "you" marker at your station's set location
function placeYou() {
  if (youMarker) youMarker.remove();
  youMarker = null;
  if (myStation.lat == null) return;
  youMarker = L.circleMarker([myStation.lat, myStation.lon], {radius: 6, color: '#fff', weight: 2, fillColor: '#3b9eff', fillOpacity: 1})
    .bindTooltip(`${myStation.call ? '<b>' + esc(myStation.call) + '</b> · ' : 'You · '}${esc(myStation.grid || '')}`).addTo(map);
}
async function pickNearest(me, how) {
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

