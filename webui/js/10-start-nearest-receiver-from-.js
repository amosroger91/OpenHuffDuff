// ================================================================ start nearest receiver from the browser's location
$('#autoNearest').checked = localStorage.getItem('autoNearest') !== '0';
$('#autoNearest').onchange = e => localStorage.setItem('autoNearest', e.target.checked ? '1' : '0');
var youMarker = null;
function autoMsg(t) { const m = $('#autoMsg'); m.style.display = t ? '' : 'none'; m.textContent = t || ''; if (t && !boot.done) $('#bootMsg').textContent = t.replace(/\s*\(.*?\)/g, '').replace(/ \| [^,]*/, '').replace(/^Listening on the nearest receiver that would take us/, 'Listening').replace(/…$/, '') + (t.endsWith('…') ? '…' : ''); }
// ---------------- loading screen: stays until the radio is streaming (or start-up gives up)
const boot = {done: false, t0: performance.now()};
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
async function startNearest() {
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

