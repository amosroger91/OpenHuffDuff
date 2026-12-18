// ================================================================ "what is this?" for every map layer
// A small ⓘ after each layer name in the layers menu; hover or click it for what the layer shows, why it
// matters for radio, and where the data comes from (with a link).
(function () {
  const OSM = ['OpenStreetMap, via the Overpass API', 'https://wiki.openstreetmap.org/wiki/Overpass_API'];
  const INFO = {
    '☀ Sun & night': ['Where the sun is overhead right now, the day side lightly tinted and the night side darker the further the sun is below the horizon. HF works differently by day and night: the low bands open at night, the high bands by day.', null],
    'Greyline (twilight)': ['The band of twilight along the day/night line. Long-distance contacts on the low bands are often best along it, because the absorbing D layer has faded on the dark side while the F layer is still strong.', ['Greyline propagation (Wikipedia)', 'https://en.wikipedia.org/wiki/Grey-line_propagation']],
    'MUF map (KC2G)': ['Contours of the maximum usable frequency (MHz) for a 3000 km hop, made from live ionosonde readings. Frequencies below the MUF bounce back to Earth; above it, they escape to space.', ['prop.kc2g.com', 'https://prop.kc2g.com/']],
    'foF2 map (KC2G)': ['The F2 critical frequency (MHz): the highest frequency that reflects straight down. Below it, signals reach nearby stations (NVIS); the dots are the ionosondes and their latest readings.', ['prop.kc2g.com', 'https://prop.kc2g.com/']],
    'Aurora oval (NOAA)': ['Where the aurora is now (NOAA OVATION model). HF paths that cross it are absorbed and flutter, especially during geomagnetic storms.', ['NOAA SWPC aurora forecast', 'https://www.swpc.noaa.gov/products/aurora-30-minute-forecast']],
    'D-layer absorption (NOAA)': ['Where solar flares or proton events are absorbing HF on the day side, and up to what frequency. Inside the shaded area, the lower bands can go silent.', ['NOAA D-RAP', 'https://www.swpc.noaa.gov/products/d-region-absorption-predictions-d-rap']],
    'WSPR paths on this band': ['Every WSPR beacon path heard in the last 30 minutes on the band you are tuned to, coloured by signal strength: a live picture of where the band is open right now.', ['wspr.live', 'https://wspr.live/']],
    'PSK Reporter on this band': ['Reception reports from the last 15 minutes on your band (FT8, FT4, CW, JS8 and more), coloured by mode. Shows which paths are open and who is on the air.', ['pskreporter.info', 'https://pskreporter.info/']],
    '📡 Broadcast & comms towers (OSM)': ['Broadcast, TV and communication masts mapped by volunteers in the area you are looking at. Load by zooming in to about 150 km across.', OSM],
    '📶 Cell sites (OSM)': ['Mobile phone masts mapped by volunteers. Coverage is patchy: only what has been mapped appears.', OSM],
    '🎖 Military sites, public (OSM)': ['Military areas and installations as they appear on the public map.', OSM],
    '🚓 Police, fire, municipal (OSM)': ['Police, fire and ambulance stations, town halls and public-safety offices: the places that run their own radio networks.', OSM],
    '✈ Airports & navaids (OSM)': ['Airports, heliports and navigation beacons (VOR, NDB). Aviation HF and the NDB band are often heard from these.', OSM],
    '📻 Ham clubs & repeaters (OSM)': ['Amateur radio clubs, repeaters and masts tagged for amateur radio. Individual hams\' homes are never shown.', OSM],
    '# Maidenhead grid squares': ['The locator grid hams use to say where they are (e.g. EN52). Fields are 20°×10°, squares 2°×1° (zoom 4+), subsquares 5′×2.5′ (zoom 8+). Contests and awards count grid squares.', ['Maidenhead Locator System (Wikipedia)', 'https://en.wikipedia.org/wiki/Maidenhead_Locator_System']],
    'CQ zones': ['The 40 zones of CQ magazine, used for contests and the Worked All Zones award.', ['HB9HIL hamradio-zones-geojson', 'https://github.com/HB9HIL/hamradio-zones-geojson']],
    'ITU zones': ['The 90 zones of the International Telecommunication Union, used in some contests (e.g. the IARU HF Championship).', ['HB9HIL hamradio-zones-geojson', 'https://github.com/HB9HIL/hamradio-zones-geojson']],
    '🌙 Moon (position & phase)': ['Where the moon is overhead, with its phase and age, computed in the page. Moon-bounce (EME) works when both stations can see it.', ['Earth–Moon–Earth (Wikipedia)', 'https://en.wikipedia.org/wiki/Earth%E2%80%93Moon%E2%80%93Earth_communication']],
    '📣 DX cluster spots': ['The latest spots hams posted to the DX cluster: who was heard where, on what frequency. Lines run from the spotter\'s country to the station spotted; click a dot to tune there.', ['HamQTH DX cluster', 'https://www.hamqth.com/dxc.php']],
    '🛰 Satellites & ISS': ['Amateur radio satellites and the space stations, positioned from their published orbits. The ISS shows its next 90 minutes of track and the area that can hear it now (voice 145.800 MHz FM).', ['CelesTrak', 'https://celestrak.org/']],
    '🌋 Earthquakes, storms & fires': ['Earthquakes of magnitude 4.5+ in the last day, and open storms, wildfires and volcanoes. They can knock stations off the air; storms bring static.', ['USGS earthquakes', 'https://earthquake.usgs.gov/earthquakes/map/'], ['NASA EONET', 'https://eonet.gsfc.nasa.gov/']],
    '🌧 Rain radar': ['The latest weather radar. Heavy cells usually mean thunderstorms, and lightning is the static crashes you hear on the low bands.', ['RainViewer', 'https://www.rainviewer.com/']],
    '🕓 World clocks': ['UTC, your local time and seven cities, in the bottom-left corner. Radio logs and schedules use UTC.', null],
  };
  const pop = document.createElement('div'); pop.id = 'lyrInfo'; document.body.appendChild(pop);
  let hideT;
  function show(ic, name) {
    const [d, ...links] = INFO[name];
    pop.innerHTML = `<b>${esc(name)}</b><p>${esc(d)}</p>` + links.filter(Boolean).map(([t, u]) => `<a href="${u}" target="_blank" rel="noopener">Source: ${esc(t)} ↗</a>`).join('');
    pop.classList.add('on');
    const r = ic.getBoundingClientRect();
    pop.style.top = Math.max(8, Math.min(innerHeight - pop.offsetHeight - 8, r.top - 10)) + 'px';
    pop.style.left = Math.max(8, r.left - pop.offsetWidth - 14) + 'px';
  }
  pop.onmouseenter = () => clearTimeout(hideT);
  pop.onmouseleave = () => { hideT = setTimeout(() => pop.classList.remove('on'), 250); };
  function decorate() {
    layersCtl._overlaysList && layersCtl._overlaysList.querySelectorAll('label').forEach(lab => {
      const sp = lab.querySelector('span > span') || lab.querySelector('span'); if (!sp || lab.querySelector('.lyrQ')) return;
      const name = sp.textContent.trim(); if (!INFO[name]) return;
      const ic = document.createElement('i'); ic.className = 'lyrQ'; ic.textContent = '?'; ic.title = '';
      ic.setAttribute('aria-label', 'What is this?');
      ic.onmouseenter = () => { clearTimeout(hideT); show(ic, name); };
      ic.onmouseleave = () => { hideT = setTimeout(() => pop.classList.remove('on'), 250); };
      ic.onclick = e => { e.preventDefault(); e.stopPropagation(); clearTimeout(hideT); pop.classList.contains('on') ? pop.classList.remove('on') : show(ic, name); };
      lab.appendChild(ic);
    });
  }
  const upd = layersCtl._update;
  layersCtl._update = function () { const r = upd.apply(this, arguments); decorate(); return r; };
  decorate();
  // hide the popover when the menu folds away
  layersCtl.getContainer().addEventListener('mouseleave', () => { hideT = setTimeout(() => pop.classList.remove('on'), 400); });
})();
