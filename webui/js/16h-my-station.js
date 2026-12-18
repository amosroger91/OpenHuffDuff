// ================================================================ ⚙ My station
// Your callsign and location (grid square, latitude/longitude, the browser's location, or a click on the
// map). Saved on this computer only (the local database, via the local server). Used for the "you" marker and
// the nearest receiver at start-up, distances in the map's right-click, the QSL cards and the ADIF export.
const msCard = document.createElement('div'); msCard.id = 'msCard';
msCard.innerHTML = `<div class="msHead">My station <button class="msX" title="Close">✕</button></div>
  <label>Callsign <input id="msCall" maxlength="14" placeholder="e.g. K1ABC" autocomplete="off" spellcheck="false"></label>
  <label>Name <span class="dim">(optional)</span> <input id="msName" maxlength="60" placeholder="e.g. Pat"></label>
  <label>Grid square <input id="msGrid" maxlength="8" placeholder="e.g. EN52wd" autocomplete="off" spellcheck="false"></label>
  <div class="msOr">or latitude / longitude</div>
  <div class="msLL"><input id="msLat" placeholder="lat" inputmode="decimal"><input id="msLon" placeholder="lon" inputmode="decimal"></div>
  <div class="msRow"><button id="msGeo" class="msB">Use browser location</button><button id="msPick" class="msB">Pick on map</button></div>
  <div id="msErr"></div>
  <div class="msRow"><button id="msSave" class="msB pri">Save</button><button id="msClear" class="msB">Clear</button></div>
  <div class="msNote">Kept on this computer only. Used for the "you" marker, choosing the nearest receiver, distances on the map, your QSL cards and the ADIF export.</div>`;
document.body.appendChild(msCard);
function msFill() {
  $('#msCall').value = myStation.call || ''; $('#msName').value = myStation.name || '';
  $('#msGrid').value = myStation.grid || ''; $('#msLat').value = myStation.lat ?? ''; $('#msLon').value = myStation.lon ?? '';
  $('#msErr').textContent = '';
  $('#stationBtn').classList.toggle('set', !!(myStation.call || myStation.lat != null));
  $('#stationBtn').title = myStation.call || myStation.grid ? `My station: ${[myStation.call, myStation.grid].filter(Boolean).join(' · ')}` : 'My station: set your callsign and location';
}
function msToggle(open = !msCard.classList.contains('on')) { msCard.classList.toggle('on', open); if (open) { msFill(); $('#msCall').focus(); } }
$('#stationBtn').onclick = () => msToggle();
msCard.querySelector('.msX').onclick = () => msToggle(false);
// typing a grid clears lat/lon and the other way round, so it's clear which one is used
$('#msGrid').oninput = () => { $('#msLat').value = ''; $('#msLon').value = ''; };
['#msLat', '#msLon'].forEach(s => $(s).oninput = () => { $('#msGrid').value = ''; });
$('#msGeo').onclick = () => {
  if (!navigator.geolocation) { $('#msErr').textContent = 'This browser has no location service.'; return; }
  $('#msErr').textContent = 'Asking the browser…';
  navigator.geolocation.getCurrentPosition(p => {
    $('#msLat').value = p.coords.latitude.toFixed(4); $('#msLon').value = p.coords.longitude.toFixed(4); $('#msGrid').value = '';
    $('#msErr').textContent = '';
  }, e => { $('#msErr').textContent = 'No location: ' + (e.message || 'denied'); }, {timeout: 10000});
};
$('#msPick').onclick = () => {
  msCard.classList.add('picking'); $('#map').style.cursor = 'crosshair';
  $('#msErr').textContent = 'Click your location on the map…';
  map.once('click', e => {
    const ll = e.latlng.wrap();
    $('#msLat').value = ll.lat.toFixed(4); $('#msLon').value = ll.lng.toFixed(4); $('#msGrid').value = '';
    msCard.classList.remove('picking'); $('#map').style.cursor = ''; $('#msErr').textContent = '';
  });
};
async function msSend(body) {
  const r = await fetch('/api/station', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}).then(x => x.json()).catch(() => ({error: 'The server did not answer.'}));
  if (r.error) { $('#msErr').textContent = r.error; return false; }
  myStation = r; msFill(); placeYou();
  return true;
}
$('#msSave').onclick = async () => {
  const ok = await msSend({call: $('#msCall').value, name: $('#msName').value, grid: $('#msGrid').value, lat: $('#msLat').value, lon: $('#msLon').value});
  if (ok) { msToggle(false); if (myStation.lat != null) map.panTo([myStation.lat, myStation.lon]); }
};
$('#msClear').onclick = async () => { if (await msSend({})) msToggle(false); };
msCard.addEventListener('keydown', e => { if (e.key === 'Enter') $('#msSave').click(); if (e.key === 'Escape') msToggle(false); e.stopPropagation(); });
stationP.then(() => { msFill(); if (myStation.lat != null && !youMarker) placeYou(); });
