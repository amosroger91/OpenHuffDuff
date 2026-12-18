<p align="center"><img src="webui/tesla.webp" width="120" alt=""></p>

<h1 align="center">OpenHuffDuff</h1>

<p align="center"><i>"If you want to find the secrets of the universe, think in terms of energy, frequency and vibration."</i><br>Nikola Tesla</p>

Listen to shortwave radio through hundreds of public KiwiSDR receivers around the world, see what's on
any frequency and who's broadcasting it, and **find where a transmitter is** by time difference of
arrival (TDoA): the same signal recorded on several GPS-timed receivers at once, its arrival-time
differences measured, and the one place on Earth that explains them all worked out.

Everything runs locally: a small Python server on your PC and a page in your browser at
http://localhost:8090/.

![Listening on 15770 kHz through a receiver in Korea, with the MUF map and day/night shading repeating across the zoomed-out world](docs/main.jpg)

*Listening on 15770 kHz through a receiver in Daegu, Korea. Zoomed out, the MUF contours and day/night shading
repeat across every copy of the world; the band strip under the waterfall labels every scheduled station, and
the radio panel below works like the front of a real receiver.*

## Why "Huff-Duff"

<img align="right" width="300" src="https://upload.wikimedia.org/wikipedia/commons/thumb/a/a7/HMS_Belfast_-_Huff_Duff.jpg/500px-HMS_Belfast_-_Huff_Duff.jpg" alt="Wartime HF/DF receiver aboard HMS Belfast, with its round cathode-ray bearing display">

**HF/DF** stands for *high-frequency direction finding*, and sailors pronounced it "Huff-Duff". It was the
craft of working out where a shortwave transmitter is from its signal alone.

The technique began with weather research. In the 1920s Robert Watson-Watt, later famous for radar, and his
colleagues at Britain's Radio Research Station built direction finders that showed the bearing of a signal
instantly on a cathode-ray tube. They used them to track the radio crackle of distant thunderstorms. Older
direction finders needed an operator to swing a loop antenna slowly until the signal faded. A tube display
could catch a signal lasting only a second or two.

That mattered in the Second World War. In the Battle of the Atlantic, German U-boats hunted convoys in groups
and coordinated by short radio reports to their headquarters. The German navy assumed the messages were too
brief to be located. Britain and the United States built chains of shore listening stations whose crossed
bearings fixed a U-boat's position across an ocean. They also put Huff-Duff sets on convoy escorts. Their
characteristic antenna sat at the top of the mast, and they gave an instant bearing on any U-boat
transmitting nearby, so an escort could steam straight down the bearing. Huff-Duff is counted, alongside
codebreaking, radar and long-range aircraft, among the tools that turned that battle. The receiver pictured
is preserved aboard the cruiser HMS Belfast in London.

After the war, direction finding grew into huge circular antenna arrays and worldwide networks. It became
part of signals intelligence, search and rescue, and spectrum monitoring, mostly in the hands of
governments. **OpenHuffDuff** does the same job with open tools and volunteer receivers. It doesn't take
bearings from one place. It uses the *time difference of arrival* between GPS-timed receivers scattered
around the world, and anyone with a browser can use it.

<sub>Photo: Rémi Kaupp, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), via
[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:HMS_Belfast_-_Huff_Duff.jpg).</sub>
<br clear="right">

## What it does

- **A world map of public receivers.** Every KiwiSDR that's online, coloured by whether you can listen,
  locate with it, or it's full. On start-up it connects to the receiver nearest you.
- **A full radio.** Live RF waterfall you can click to tune, drag and zoom, with a Yaesu-style 3D spectrum
  above it; an amber VFO dial with ▲/▼ on every digit; raised hardware keys for AM / SSB / CW / NBFM; a
  backlit S-meter with SNR and AF bar meters; a green-phosphor audio scope, a mixing-desk volume fader and
  status LEDs; band presets, next / previous signal, **Scan** with automatic mode
  detection, and bookmarks with labels.
- **Rewind and record.** The last 5 minutes of audio and waterfall are kept on a tape-deck style TIME SHIFT
  strip: pause, scrub back, jump forward, return to live. **⏺ Rec** saves to MP3, starting from wherever you're listening, even in the past.
- **What's on this frequency.** The ITU band plan (who the frequency belongs to: broadcasting, aviation,
  maritime, military, amateur, time signals...), well-known channels (distress, HFGCS, VOLMET, weather fax,
  FT8 / FT4 / WSPR / JS8...), over-the-horizon and ocean radars, and every station the
  [EiBi](http://www.eibispace.de/) shortwave schedule lists on air right now, with the transmitter site
  drawn on the map. State and government broadcasters are labelled.
- **Live decoding, all the time.** Whatever you're listening to is decoded on your own machine and shown
  right in the frequency display: speech written out **as it's spoken** (Whisper, under a second behind
  on a GPU) and **translated to English** when it's another language; Morse from up to three stations at
  once; RTTY teletype; PSK31; and FT8, FT4 and WSPR through WSJT-X's decoders. On a digital-mode channel
  speech-to-text switches off by itself and the right decoder runs instead. Callsigns are picked out of all of it (including
  spoken phonetics like "whiskey one alpha whiskey"), looked up, linked to QRZ / FCC / HamQTH / PSK Reporter,
  and put on the map.
- **E-logbook and QSL cards.** Every callsign heard is logged with time, frequency, band, mode and the
  receiver that heard it, searchable under **Log** and exportable as CSV or ADIF. Each new station pops
  up as a vintage QSL card, stacking down the right side of the window.
- **? What is it.** A small local AI (Ollama) looks at everything the app knows about the signal: the band
  plan, the schedule, the decoded text and callsigns, the signal's shape and any Locate result, searches the
  web if it needs to, and tells you what you're hearing, with the station's details beside it.
- **Propagation layers.** Sun position and night shading, greyline, MUF and foF2 maps from live
  ionosondes, the aurora oval, D-layer absorption, and live WSPR and PSK Reporter paths on the band you're
  tuned to. Every overlay repeats across the world when you zoom out.
- **Who transmits around here.** Central Tokyo with the OpenStreetMap layers on: 813 broadcast and
communication towers (blue), 7,473 police, fire and municipal sites (orange), 63 airports and navaids and 69
publicly mapped military sites, loaded in the background and cached on disk.

## Screenshots

**The panel up close.** Backlit S-meter with SNR and AF bar meters and the receiver's name plate; the amber
frequency display where decoded speech and Morse appear as they're heard; raised mode keys; the TIME SHIFT
strip; the green-phosphor audio scope, volume fader, Locate / Calibrate / What is it keys and status LEDs.

![The radio panel: backlit S-meter and SNR/AF bars, frequency display with decoded text, mode keys, time-shift strip, CRT audio scope, fader and status LEDs](docs/radio.jpg)

**The side panel.** Listening on 15770 kHz in Korea. On this frequency: the 19 m broadcasting band, WRMI
Radio Miami International on air with its transmitter in Okeechobee, Florida 12,322 km away (the dashed line
on the map), the radars that may show up here, the full schedule, a station search, the decoder, callsigns
heard, bookmarks, recordings and Locate.

![Side panel: band, station on air with its transmitter, schedule, decoder, bookmarks, recordings](docs/panel.jpg)

**Locate.** WWCR on 5935 kHz, solved from 5 receivers. The fix (blue pin, with likelihood contours) is
40 km from WWCR's real transmitter in Nashville, Tennessee; the result panel shows that it matches the
schedule and the time difference measured for each pair of receivers.

![Locate result for WWCR, 40 km from the transmitter](docs/locate.jpg)

**Propagation.** On 20 m FT8 (14.074 MHz): MUF contours from live ionosondes, day/night shading and the
sun's position, and every PSK Reporter path heard in the last 15 minutes (3,000 of them, coloured by mode).

![MUF map, day/night shading and 3,000 PSK Reporter paths on 20 m](docs/propagation.jpg)

**Who transmits around here.** Tokyo with the OpenStreetMap layers on: about 1,200 broadcast and
communication towers (blue), 5,450 police, fire and municipal sites (orange), 227 airports and navaids and
112 publicly mapped military sites, loaded in the background and cached on disk.

![OpenStreetMap transmitter and services layers over central Tokyo](docs/layers.jpg)

**E-logbook.** The log book open over the map: every callsign the decoders picked out, hand-written on ruled
paper with frequency, band, mode and receiver; a newly heard station (here W5SC in Texas) arrives as a QSL card.

![The log book open, entries hand-written on ruled paper, with a QSL card arriving](docs/logbook.jpg)

**Start-up.** The radio's own phosphor display warms up: a spectrum trace scans the band and locks onto the
station, and status lights report what's really happening (receivers online, space weather, the receiver
chosen, the tuned frequency, the audio buffer). It switches off when audio is playing, and a reload comes
back to the receiver and frequency you left.

![Loading screen: the radio powering on, the Tesla portrait beside the OpenHuffDuff name and model on black](docs/loading.jpg)

## Install and run

You need Python 3.10 or newer.

**One click:** on Windows double-click `OpenHuffDuff.bat`; on macOS/Linux run `./start.sh`. The first run
sets up a private Python environment (`.venv`) and installs what's needed; every run starts the server and
opens the page. `tools/make-shortcut.ps1` puts a desktop shortcut with the Tesla icon on Windows.

**Scope and Waterfall keys** (next to QSL cards): LED keys that show or hide the spectrum scope and the waterfall separately; with both off the whole strip folds away and the map gets the room. Remembered across reloads.

**When a receiver won't connect:** the page tries it once more after 3 seconds; if that fails too, it greys the receiver out on the map for 24 hours (its pop-up says when and why) and moves to the nearest other receiver that covers your frequency, nearest to you if your location is known. Greyed-out receivers are skipped by every automatic pick but can still be chosen by hand, and one good connection clears the mark. A stream that drops after it was playing still reconnects to the same receiver first.

**Tests:** `python -m unittest discover -s tests -t .` runs everything: the server, the security checks, the database, the decoders, the solver, and the page itself in a headless Edge or Chrome (`pip install -r requirements-dev.txt`). The tests use their own throwaway database and never connect to a volunteer receiver. `git config core.hooksPath .githooks` makes them run before every push; set `OHD_KNOWN_RUNS=1` to also re-solve the saved known-site recordings and fail if Locate got less accurate.

**Your data:** everything you build up (the logbook, every transcript, your station, receiver health, the Locate accuracy record) is in **one portable SQLite file, `data/openhuffduff.db`**. Copy that file to back up or move it all. Resets never delete: what they remove goes to the database's archive table. Older versions' files are imported automatically the first time and renamed `*.imported`.

**Your station:** the **⚙** button on the map (under the zoom buttons) sets your callsign and location: a grid square (EN52, EN52wd), latitude/longitude, your browser's location, or a click on the map. It's kept only on your computer, in the local database. With it set, the page starts on the receiver nearest *you* without asking the browser for a location, the blue "you" dot shows your call and grid, right-clicking the map gives distance and heading from you, QSL cards are signed with your call, and the ADIF export carries `STATION_CALLSIGN`, `OPERATOR` and `MY_GRIDSQUARE`.

**Always on (Windows):** `powershell -File tools\keep-running.ps1` runs the server with a watchdog that starts it again within a few seconds if it ever stops; output goes to `data\server.log`, and `tools\stop-server.ps1` stops both. Run it hidden or from Task Scheduler at log-on to keep the server up without a window.

**By hand:**

```
pip install -r requirements.txt
python webui_server.py --open
```

The page is at http://localhost:8090/ (the next free port if 8090 is taken). The server only accepts
connections from your own computer. Changes to the helper modules load into the running server without a
restart, so streams keep playing.

Optional extras. **The launchers install all of these by themselves on first start** (WSJT-X and FFmpeg
with winget on Windows, brew/apt on macOS/Linux; speech with pip; the local AI with Ollama). To add
whatever is missing later, run `tools\install-deps.ps1` (Windows) or `tools/install-deps.sh`:

| For | Install |
|---|---|
| MP3 recording | [ffmpeg](https://ffmpeg.org/) on your PATH |
| Speech-to-text and translation | `pip install -r requirements-speech.txt` (openai-whisper plus faster-whisper, about 2× quicker; a CUDA build of PyTorch makes it fast; it falls back to a smaller model on CPU) |
| FT8, FT4 and WSPR decoding | [WSJT-X](https://wsjt.sourceforge.io/) installed (its `jt9` and `wsprd` decoders are found on the PATH or in the usual install folders) |
| **What is it?** AI verdict | [Ollama](https://ollama.com) and a small model: run `tools\install-ai.ps1` (Windows) or `tools/install-ai.sh` (macOS/Linux); it installs Ollama and picks a model for your graphics card |

Everything optional, what it's for, sizes, and the online services used: [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md).

The first start downloads the EiBi schedule, the callsign prefix list and the KiwiSDR reference sites
into `data/`. Recording to the receivers uses the bundled copy of
[kiwiclient](https://github.com/jks-prv/kiwiclient) in `vendor/kiwiclient` (GPL-2.0).

## How Locate works

KiwiSDRs stamp their samples with GPS time to within about a microsecond. A radio signal reaches
receivers at different distances at different moments, so every pair of receivers that hears the same
transmission gives a time difference, and each time difference puts the transmitter somewhere on a curve
on the globe. With four to six receivers around it, the curves cross in one place.

1. **Choose receivers.** If the schedule lists a station on air on your frequency, Locate centres on its
   transmitter site; otherwise on the receiver you're listening to. It takes up to 14 candidates
   400–2,600 km away, spread around that point.
2. **Test listen.** Each candidate is heard for 6 seconds and scored on how clearly it carries the
   signal's modulation. The six best that surround the target are kept.
3. **Record.** 30 seconds of GPS-timed IQ from all six at the same moment.
4. **Correlate.** Every pair of recordings is cross-correlated on the raw IQ signal, limited to the tuned
   channel, to find the delay (the AM envelope is the fallback). Pairs that disagree with the rest are thrown
   out (for any three receivers, two delays must add up to the third), and a receiver that is off on every
   pair is left out if the fit gets clearly better without it.
5. **Solve.** A search over the whole globe, trying both straight ground-wave paths and paths bouncing off
   the ionosphere, for the place that best explains the delays.
6. **Check.** The answer is compared with the transmitters the schedule lists on that frequency, and you're
   warned if it's far from all of them.
7. **Learn.** A result that matches a scheduled station at a known site is added to the accuracy record in the local database
   with its error. `python knownlog.py` prints the running accuracy; once three time-station runs are
   logged, WWV's extra-delay figure is taken from the log instead of the two hand-measured runs.

With **⚖ Calibrate** switched on, Locate also records a second, known broadcaster on the same receivers right
after the target and uses its timing errors to correct the target's (details under *Reference-transmitter
calibration* below). Receivers that refused or failed recently are skipped when choosing, and every probe
and recording updates their record.

It takes about 2½ minutes. On real broadcasters with known sites it has come within **30–40 km**
(details below). It needs a signal with plenty of modulation: speech, music or data.

**Time stations (WWV and WWVH on 2.5, 5, 10, 15, 20, 25 MHz)** are mostly a bare carrier, which carries
no timing. On those frequencies Locate times each receiver on the station's **second ticks** instead: a
5 ms burst of 1000 Hz (WWVH: 1200 Hz, `--tick-hz 1200`) that starts exactly on each UTC second. The
demodulated audio is matched-filtered for the tick and folded over one second on the GPS time grid, so
the ~30 ticks in a recording pile up into one sharp arrival time per receiver. Live tests (16 Dec 2026,
daytime): **WWV 15 MHz located 88 km** from Fort Collins (5 receivers, all 10 pairs agreeing), **WWV
10 MHz 174 km** (4 receivers, all west of the station). Earlier night-time 10 MHz recordings still fail:
most receivers there hear only noise.

Because each tick leaves the station exactly on the second, a receiver's tick arrival is also its
**distance** to the station: path delay plus a fixed extra delay (KiwiSDR processing plus what the path
model leaves out). Measured on the two live runs that extra delay is steady, 1.69 / 1.77 ms with the
ground model and 1.18 / 1.23 ms with the sky model. The solver adds it as one more constraint (on by
default with ticks, `--toa off` to disable). Cross-checked, each run calibrated from the *other* run:
10 MHz improved **174 -> 107 km** (receivers all on one side, where the range helps most), 15 MHz
unchanged at 88 km. Two runs only, so the extra-delay values will firm up with more.


### E-logbook and QSL cards

![The log book open, entries hand-written on ruled paper, with a QSL card arriving](docs/logbook.jpg)

**Layout.** ⛶ (top left of the map) makes the whole app full screen. Drag the thin handles between the map and the waterfall, and between the waterfall and the radio panel, to give each the height you want; the sizes are remembered. Double-click a handle to go back to the default.

Every callsign the decoders pick out (speech, Morse, RTTY, PSK31, FT8, FT4, WSPR) is written to the logbook in the local database, with the time (UTC), frequency, band, mode (what was on the air: "FT8 (digital)", "SSB voice (LSB)", "CW"…), decoder, the receiver that heard it, the words around it, and where the callsign is licensed. Hearing the same station on the same channel and receiver within 10 minutes adds to its count instead of making a new line.

- **Log** (or the `l` key) opens the logbook across the whole window as a leather-bound book. It lands closed, then the hard cover flips open; the entries are hand-written on ruled pages, and you **turn the pages** like a real book: drag a page corner, click the brass ‹ › studs, or use ← → (Page Up / Page Down). Each page's header gives the dates it covers. Closing turns back to the cover and puts the book away. **Heard** lists every observation; **Stations** groups them by callsign with bands, modes and receivers. Click a line for a slip with the words heard, lookup links (QRZ, FCC, HamQTH, PSK Reporter) and *Show on map*; click a frequency to tune there. The page turning is [StPageFlip](https://github.com/Nodlik/StPageFlip) (MIT), included in `webui/js/000-vendor-page-flip.js`.
- **✎ Write entry** (or `n` with the book open) writes in a station the decoders missed: call, frequency, mode, UTC time, receiver and notes, filled in from what you're tuned to. Hand-written entries are marked ✎.
- **Strike out** a line the decoder got wrong with the ✕ at its end: it's crossed through in red pencil and removed, with **Undo** for a few seconds.
- **CSV ↓ / ADIF ↓** download the log (filtered by the search box). ADIF entries are marked `SWL=Y`: heard, not worked.
- **Reset log** (in the book's header) erases every entry after you confirm on the page; the old entries are first kept in the database's archive table.
- **Transcript** (the key next to Log, or `c`) opens a second book: every conversation heard, written out line by line with the time and who said it, each speaker in their own ink. Pick a conversation from the list (by frequency, date and time), or **On my frequency**; a conversation still going on fills in as it's heard. Speakers are told apart mainly by **voice recognition**: each spoken line gets a voice fingerprint from a small speaker-recognition model running on your computer ([Resemblyzer](https://github.com/resemble-ai/Resemblyzer)), and lines whose voices match are the same person, even when two stations arrive at the same strength or one fades. The receiver's signal strength while they talk and their voice pitch help too, and are used alone for lines without a fingerprint. Speakers are named by the callsign they give as their own ("this is K1ABC", "K1ABC here", or the call they sign off with); or by the callsign another station calls them by ("W1ABC, this is K2XYZ" names the other speaker W1ABC); otherwise they're Person 1, 2… As soon as a speaker is named, all their earlier lines show the name too, and the first page says when and how each was named. It's a best guess: a very short line (under about a second) gets no fingerprint, and very noisy audio makes fingerprints less reliable. Lines saved before this was added show as "Unknown speaker". The first page lists who was on the air with their signal level. **Copy to clipboard** copies the conversation you're looking at as plain text (time, speaker, words). **Reset transcript** clears every saved conversation after asking; the old lines are kept in the database's archive table, not deleted.
- **On the map:** a station you've just heard shows as a blue dot with a dotted line from the receiver for 2 minutes after it was last heard, then fades (the log keeps it). To keep one on the map, use **📌 Show on map** in the log book (or **📌 Keep on map** in a station's map pop-up): it stays, across reloads, until you click its ✕.
- **QSL cards** (the key next to Log, on by default; its LED shows whether it's on, and the choice is remembered): each new station logged pops up as a vintage-style QSL card on the right side of the window, newest on top, as many as fit down the screen. ✕ dismisses one, **✕ dismiss all** clears them, hovering keeps a card up, and clicking one opens the logbook. Cards leave by themselves after 20 seconds.

## The web UI in detail

**Listen.** Click a receiver, then **▶ Listen**. The radio panel under the map shows:

- **Waterfall and spectrum** from the receiver itself, covering the RF around you, not just the audio.
  The orange band is your passband.
  - **Click** the waterfall to tune there (AM snaps to the tuning step; SSB/CW to 100 Hz).
  - **Drag** to pan, **scroll** to zoom around the pointer, **Shift+scroll** to tune.
  - **− / +** zoom (from 30 MHz down to about 2 kHz), **⌖** re-centres. **range** and **floor** set the colours;
    the floor follows the noise automatically.
- **VFO display:** scroll any digit to change it, or click it to type a frequency (`9955`, `7.074 MHz`).
  The arrow keys step (←/→ one step, ↑/↓ ten steps), and +/− zoom.
- **Mode keys** (AM, AM-N, USB, LSB, CW, NBFM), a **Band** menu (broadcast, amateur, time/utility
  stations) and a tuning **Step**.
- **Analog S-meter** with peak hold and a dBm readout, the **audio spectrum**, volume, mute and power.

Retuning, mode changes and zoom are sent over the open connection, so they're instant. The audio and
waterfall share one receiver channel, as on the Kiwi's own page. At most 2 receivers are open at once,
and ⏻ or closing the tab releases the slot. `kiwi_stream.py` is the small wrapper around kiwiclient
that does the streaming and live retuning.

**Manual mode** (folded at the bottom of the side panel) is for choosing the receivers yourself:
1. Add receivers from their popups (**+ Add to TDoA**), or zoom the map around the area of interest
   and press **Auto-pick in view** (4–7 receivers). That picks TDoA-capable receivers spread across the
   view, one per site.
2. Choose the recording length (20–45 s), propagation model (auto, ground, sky) and how much bandwidth to
   keep (the tuned channel by default).
3. Optionally tick *Only accept a solution inside the current map view* (helps with 3-receiver
   ambiguity).
4. Press **Triangulate**.

The panel shows live progress and the solver log. The result is the best estimate, ambiguity
warnings and the pair table, drawn on the map as likelihood contours with the receivers ringed. Past
runs stay in the **Result** dropdown, and each run is saved under `runs/ui-<timestamp>/`.

Verified live from the UI (15 Dec 2026): 9955 kHz with 6 auto-picked receivers (NC, Bermuda, New
Brunswick, Wisconsin, Colorado, Mexico) gave 27.21 N, 81.41 W. That is about 55 km from WRMI's
transmitter site at Okeechobee, Florida.

### Starting up

With **Start the nearest receiver when the page opens** ticked (the default), the page asks the browser
for your location and connects to the nearest receiver that accepts listeners, trying the next nearest
if one refuses. If the browser won't share a location, it uses your time zone's main city instead
(looked up locally from Python's time-zone database; nothing is sent anywhere). The location is only
used inside the page to sort receivers. Browsers keep sound off until you click the page once; a
"Click anywhere to hear the audio" banner appears when that's needed.

### Map layers

The layers button (top right of the map) has optional overlays; your choice is remembered:
- **Sun & night:** where the sun is overhead (☀), the day side lightly tinted, night darker the further
  the sun is below the horizon.
- **Greyline:** the twilight band along the day/night line, where low bands often open over long paths.
- **MUF map / foF2 map (KC2G):** contours (MHz) of the maximum usable frequency for 3000 km hops and of
  the F2 critical frequency, assimilated from ionosondes, plus the ionosondes' latest readings.
- **Aurora oval (NOAA SWPC OVATION):** HF paths through it suffer absorption and flutter.
- **D-layer absorption (NOAA D-RAP):** where solar flares/proton events are absorbing HF, and up to what MHz.
- **WSPR paths on this band (wspr.live):** every WSPR path heard in the last 30 minutes on the amateur band
  you're tuned to (or the nearest one), coloured by SNR: a live picture of where the band is open.
- **PSK Reporter on this band (pskreporter.info):** the last 15 minutes of reception reports (FT8, FT4,
  CW, JS8, VarAC and more, up to 3000 paths) on the band you're tuned to, coloured by mode; hover a dot for
  the station and what it heard. PSK Reporter asks automated clients for at most one query every 5 minutes,
  so while the page is open the server makes exactly that: one band per 5 minutes, your tuned band first,
  then the busiest bands in turn. Every band's last result is kept, so the layer shows at once.
- **# Maidenhead grid squares:** fields everywhere, squares from zoom 4, subsquares from zoom 8, labelled.
- **CQ zones / ITU zones:** zone boundaries and numbers (from [HB9HIL/hamradio-zones-geojson](https://github.com/HB9HIL/hamradio-zones-geojson), MIT).
- **🌙 Moon:** where it's overhead, with its phase and age; hover for details (useful for moon-bounce).
- **📣 DX cluster spots:** the last 200 spots from HamQTH's public cluster feed, drawn from the spotter's country
  to the station spotted and coloured by band; your band is highlighted. Click a spot to tune there.
- **🛰 Satellites & ISS:** every amateur satellite and the space stations, positions computed from CelesTrak's
  orbital elements (with `sgp4`), updated every 30 s. The ISS shows its next 90 minutes of ground track and the
  area that can hear it; click any satellite to show its track.
- **🌋 Earthquakes, storms & fires:** M4.5+ earthquakes in the last day (USGS) and open storms (with tracks),
  wildfires and volcanoes (NASA EONET).
- **🌧 Rain radar (RainViewer):** the latest radar picture; heavy cells usually mean thunderstorm static.
- **🕓 World clocks:** UTC, local time and seven cities in the bottom-left corner.

Each layer in the menu has a **?** mark: hover or click it for what the layer shows, why it matters on the air, and a link to its data source.

**Right-click anywhere on the map** for that spot's grid square, CQ and ITU zone, whether the sun is up,
sunrise and sunset (UTC), local solar time, and the distance and short/long-path headings from the receiver
you're on.

**Who transmits around here** (OpenStreetMap, via the free Overpass API): six more layers for the area in
view, once you're zoomed in to roughly 150 km across. Click a dot for its name, operator, tower type,
frequency or callsign where mapped, and a link to the OpenStreetMap object.

| Layer | What it shows |
|---|---|
| 📡 Broadcast & comms towers | masts and towers tagged communication / broadcast / radar, radio and TV transmitters, antennas, radio monitoring stations |
| 📶 Cell sites | towers tagged for mobile phones, telecom antennas, towers run by carriers and tower companies |
| 🎖 Military sites | military land and bases, airfields, ranges, offices, as publicly mapped |
| 🚓 Police, fire, municipal | police, fire and ambulance stations, town halls, public-safety government offices |
| ✈ Airports & navaids | airports, heliports, navigation aids (VOR, NDB) and beacons |
| 📻 Ham clubs & repeaters | amateur radio clubs, repeaters, and masts tagged for amateur radio |

Only what volunteers have mapped appears: big masts, airports and public services are well covered, cell
sites patchily. Ham radio stays at clubs and repeaters on purpose; individual licensees' home addresses
aren't plotted (the PSK Reporter and WSPR layers show active stations by grid square instead). Each area
is saved on disk in `data/osm/` as half-degree tiles for 30 days, so it survives restarts. The server
also loads the area you're looking at, and the tiles around it, in the background whether or not the layers
are on, so ticking a layer is usually instant (a cached area loads in about 0.1 s). A brand-new area can
still take a minute or two when OpenStreetMap's public servers are busy; the page retries on its own.

**Live decoder readout.** The frequency display shows what the decoder hears as it hears it: speech
written out (and translated to English) in AM, SSB and FM, decoded Morse with a live cursor in CW, the last
two lines with callsigns highlighted. It runs the whole time you're listening; click it for the full log.

**Streams never give up.** A dropped or stalled stream reconnects to the same receiver, frequency, mode
and waterfall view. After 3 failed tries it moves to the nearest other receiver that covers the frequency
(the failing one is skipped for 10 minutes). If the local server itself is down, for example while it
restarts, the page waits for it and reconnects as soon as it's back.

**Health row.** Under the Locate button, five lights: *server* (the local Python server answers), *audio*
and *waterfall* (data arriving from the receiver), *decoder* (running, waiting for the dial to settle, or
idle) and *map data* (OpenStreetMap tiles up to date, loading, or failing). Hover a light for details; a
sixth, *locating*, appears while a Locate runs.

**Receiver reliability.** Every connection the app makes (listening, Locate's test listens and recordings)
is recorded in the local database. A receiver that fails twice in a row is skipped for 30 minutes,
doubling up to 12 hours if it keeps failing; "all channels in use" only skips it for 10 minutes. One success
clears it. Auto-start, failover and Locate avoid skipped receivers and prefer ones that have worked, and the
receiver's popup shows its record ("Worked for us 7 of 8 times").

### CW
In CW mode the dial shows the frequency of the carrier you hear. The receiver itself is tuned 500 Hz below
the dial, so a carrier on the dial comes out as a 500 Hz tone in the 300-700 Hz CW filter. Clicking a trace
on the waterfall in CW mode snaps to 10 Hz and puts that trace in the middle of the passband.

### Radio controls
- **⏮ / ⏭ (or [ and ])** step to the previous/next frequency in the scan list: *signals on the waterfall*,
  *stations & channels* (on-air schedule entries and service channels in view) or *bookmarks*.
- **Scan** steps through the list on its own, staying on each signal for the dwell time (5 s to 1 min);
  listed stations that turn out to be silent are skipped after 2.5 s. Any manual tuning stops it.
- **Auto mode** looks at the signal on the waterfall and picks the mode: carrier with both sidebands → AM,
  narrow and keyed → CW, one-sided ~3 kHz without carrier → SSB (LSB below 10 MHz on ham bands, USB
  elsewhere and on data channels), wide without carrier → NBFM. Next/previous/scan apply it automatically.
  It needs the waterfall zoomed in enough to resolve the signal (a few kHz across a few dozen pixels).
- **☆ (or b)** bookmarks the frequency and mode; label it in the side panel. Bookmarks show as ★ on the band
  strip and are kept in the browser.

### Rewind and recording
- The last **5 minutes** of audio and waterfall are kept in the page. ⏸ (space) pauses, ⏪/⏩ jump 10 s,
  the slider scrubs, LIVE returns to now. If you stay paused longer than 5 minutes, playback starts by itself
  from the oldest audio kept, and you stay that far behind until you press LIVE.
- **⏺ Rec** records to MP3 (ffmpeg, 64 kb/s) from the point you're listening at, even if that's in the
  past: the server keeps its own 5-minute copy. Retunes and reconnects carry on in the same file; ⏻ Off
  ends it. Files are in `recordings/` and listed in the side panel.

### Decoded text and callsigns
- Once the dial has been still for 1 s, **speech** (AM/SSB/FM modes) is written out by Whisper running
  locally (faster-whisper if installed, else OpenAI Whisper; GPU if present, `small` model; CPU falls back
  to `base`), and **Morse** (CW mode) by a built-in decoder that finds the tone and learns the speed
  (5–50 WPM). Nothing is sent online.
- **Speech shows as it's spoken**: the words so far are re-transcribed every 0.5 s and shown with a cursor
  in the frequency display; when the speaker pauses, the full line replaces them. With faster-whisper on a
  GPU, the first words appear under a second after speech starts and the final line about 0.3 s after it
  ends.
- **Other languages are translated to English**: Whisper detects the language of each stretch of speech,
  then gives the English translation with the original underneath (tested on Radio Martí's Spanish).
- **Callsigns** are picked out of both, including spoken phonetics ("whiskey one alpha whiskey" → W1AW),
  checked against the DXCC prefix list (cty.dat), and looked up: US licences give the FCC licence location
  (callook.info), otherwise the station's grid square from PSK Reporter data if spotted, otherwise the
  country's reference point. They're listed in the side panel and drawn on the map from your receiver.
  A callsign on air is either the station talking or the one it's calling. Each one links to its **QRZ.com**
  page (where most hams keep a profile), its **FCC licence record** for US calls (with licence class and
  expiry), **HamQTH**, and the **PSK Reporter** map of where it's been heard in the last day; the same links
  are in its popup on the map.
- **Morse follows up to three stations at once** in the CW passband: the strongest, plus two more locked to
  their own tones.
- **RTTY** is decoded in USB/LSB alongside speech: amateur 170 Hz / 45.45 baud and the 450 Hz / 50 baud used
  by weather services (DWD), found automatically from the tone pair.
- **Digital-mode channels are recognised from where you're tuned**, not only the exact dial: if the
  receiver's passband sits on a published FT8, FT4, WSPR, JS8Call, PSK31 or SSTV channel, speech-to-text is
  switched off there (it only turned data tones into "Oooooo…") and the matching decoder runs. LSB audio is
  mirrored back to USB first, so digital signals decode on either sideband.
  - **FT8** (15 s slots) and **FT4** (7.5 s) are decoded with WSJT-X's `jt9`, **WSPR** (2-minute cycles)
    with `wsprd`. Tested with WSJT-X's own `ft8sim` signal at −12 dB, through USB and through LSB.
  - **PSK31** is decoded by OpenHuffDuff itself: it finds up to three narrow carriers, follows each one's
    frequency and timing, and turns phase reversals into Varicode text. On test signals it decodes
    cleanly at 15 dB and with the odd wrong letter at 8 dB, and stays silent on noise.
  - **JS8Call** and **SSTV** aren't decoded (they need their own programs); the display says so and leaves
    speech-to-text off.
- Speech-to-text also drops output that is just one letter repeated, which is what data tones produce.
- Tested live: 40 m SSB voice transcribed; 40 m CW decoded "CQ DE WE6M WE6M WE6M K" at 14 WPM, WE6M placed
  in San Mateo, CA.

### What is it?

Press **? What is it** (or `w`) and a panel opens on the right with a verdict on the signal you're tuned to.
It gathers everything the app already knows about the frequency:

- the band plan and service channels, and the radars that work there;
- the stations the EiBi schedule has on air now, with their transmitter sites and distance;
- the **decoded text kept for that channel** (every transmission decoded on a frequency is saved to
  the local database, so it builds up the longer you listen);
- callsigns heard, with their licence details;
- the signal's shape on the waterfall (carrier and sidebands, one-sided, narrow and keyed, wide);
- the latest Locate result on that frequency;
- a short description of the likely station from Wikipedia and DuckDuckGo.

A small local AI (run by [Ollama](https://ollama.com) on your computer; set it up with `tools/install-ai`)
weighs the evidence, can run a web search of its own, and writes the verdict, a confidence, its reasons and
what's uncertain. What's actually heard counts for more than what's scheduled. The facts below the verdict
(schedule, transmitter, band, transcript, sources) come straight from the data, never from the model.
Without Ollama you still get all of that with a rule-based verdict. A typical answer takes 20–30 s on a
6 GB graphics card. **↻ Again** looks again with everything heard since.

### Side panel and start-up
- Start-up looks like a transceiver powering on: a black screen with the Tesla portrait beside the OpenHuffDuff name, model and version, then a plain "Loading NN%" that follows the real start-up (receiver list, receiver chosen, connected, audio buffered), then it cuts straight to the radio once audio streams.
- Map overlays (MUF contours, aurora, transmitter lines, spots) repeat on every copy of the world when you zoom out
  (or with the reason, if no receiver can be reached).
- The side panel is hidden until you press ◎ Locate (which also clears it of the previous run). ☰ Panel
  opens it any time; ✕ closes it. Tuning away from the frequency being located stops the Locate.

Reloading the page picks up where you left off: the same receiver, frequency, mode, step and waterfall
zoom. If that receiver doesn't answer, it falls back to the nearest one.

### What's on this frequency

The **On this frequency** panel updates as you tune:
- **Band:** which service the ITU allocates the frequency to (broadcasting, civil or military aviation,
  maritime, amateur, time signals, fixed government/military links, CB...) and who uses it.
  Out-of-band broadcasters are flagged.
- **Service channels:** well-known assignments near the dial, such as maritime distress (2182, 4125, 6215,
  8291 kHz...), GMDSS DSC, US Air Force HFGCS (4724, 6739, 8992, 11175, 13200, 15016 kHz), search and rescue
  (3023, 5680 kHz), time signals (WWV/WWVH/BPM, CHU, RWM) and US 60 m channels.
  Also amateur digital-mode frequencies (FT8, FT4, WSPR, JS8Call, PSK31, SSTV, the NCDXF beacons),
  weather fax (US Coast Guard Boston, Point Reyes, New Orleans; DWD Hamburg), VOLMET aviation weather,
  North Atlantic oceanic ATC and US Coast Guard voice weather. Each has a **tune** button that also
  switches to the right mode (USB, LSB, CW or AM).
- **Radars:** ocean-current radar bands (CODAR/WERA) are shown when you're in one, and a fold-out lists the
  over-the-horizon radars (ROTHR, JORN, Russian and Chinese OTH), SuperDARN and ionospheric sounders that
  operate across that range, with how to recognise them. OTH radars hop frequency, so these are ranges,
  not channels.
- **On air now:** stations the EiBi schedule lists here at this UTC time, with language, target area,
  transmitter site, and distance and direction from the receiver you're listening on. State-run or
  government-funded broadcasters are labelled (VOA, CRI, BBC, Radio Habana Cuba, Voice of Korea...).
  Click a station to fly the map to its transmitter.
- **Full schedule** for the frequency through the day, and stations on air within ±2.5 kHz.
- **Map:** transmitter sites of the stations on air (▲, coloured by service), with a great-circle line
  from your receiver.
- **Find a station:** search by name, country or site; click a result to tune to it.

The waterfall has a **band strip** under the frequency scale, with a **Jump to band** menu at its left end (broadcast, amateur and time-station bands: picking one tunes there in the usual mode and fits the band on the waterfall): coloured allocation bars, ◆ service channels,
and ticks for stations on air (named when zoomed in to about 1 MHz). Hover for details; click a tick to
tune exactly to that station.

Data: [EiBi](http://www.eibispace.de/) shortwave schedule (downloaded at startup, cached in `data/`),
KiwiSDR TDoA reference sites, and a simplified ITU Article 5 table in `bandplan.py`. EiBi is
mostly broadcasters plus some utility stations; military, government and amateur traffic is
usually unlisted, so for those only the band and channel information appears.

## Quick start (command line)

```
# 1. find receivers (GPS timestamps live, TDoA allowed by the owner, a free slot, covers the frequency)
python kiwitdoa.py list --freq 9955 --near 27.5,-80.9 --radius 2000 --pick 7

# 2. record 30 s from them at the same time
python kiwitdoa.py record --freq 9955 --pick 7 --near 27.5,-80.9 --radius 2000 --out runs/test
#    or name them yourself:  --rx host1:8073,host2:8073,host3:8073,host4:8073

# 3. solve
python kiwitdoa.py solve runs/test
```

`solve` prints a table of pairs (time difference, normalised correlation `rho`, peak-to-sidelobe
ratio `psr`, relative frequency offset) and the best position plus any alternatives. It writes to the
recording folder:

- `result.json`: everything, including per-pair residuals.
- `heatmap.png`: relative likelihood map.
- `map.html`: OpenStreetMap with likelihood contours (50 / 10 / 1 % of peak), receivers and candidates. Open it in a browser.

## Testing without receivers

```
python kiwitdoa.py simulate --out runs/sim          # 5 US receivers, transmitter at WWV, 0 dB SNR
python kiwitdoa.py solve runs/sim --truth 40.68,-105.04
```

`simulate` writes files in exactly the format kiwirecorder produces. Each simulated receiver has its
own sample rate, start time, frequency offset and noise. Results from this build:

| scenario | error |
|---|---|
| 5 receivers, 0 dB SNR, 6 kHz signal | 0.1 km |
| 5 receivers, −10 dB SNR, 2.5 kHz signal | 7 km |
| 6 European receivers, skywave propagation, `--model auto` | 0.1 km (the ground model alone fails completely) |
| 3 receivers + `--within 40,-95,3000` | 0.2 km (without `--within`, a mirror solution fits equally well) |

These are ideal conditions. Real HF adds ionospheric multipath, so expect tens to hundreds of km.

## Accuracy: tested against known transmitters

`validate.py` runs Locate's method against stations whose sites are known (the true position is used
only to score the result): `python validate.py WWCR 5935 36.21,-86.89`, then `python validate.py --table`.

How Locate chooses receivers (the step that mattered most):
1. Centre: a transmitter listed on the air on this frequency now (EiBi schedule), otherwise where you
   are listening / the map centre. This only picks receivers; the solver never sees it.
2. Up to 14 candidates 400–2600 km from the centre, spread around it.
3. A 6-second test listen on each; each is scored on how clearly it carries the signal's modulation
   (demodulated audio vs. noise; receivers that later correlated scored ~15–48 dB, others ~3–12 dB).
4. The 6 best that surround the centre (KiwiSDR etiquette: at most 6), after a 60 s pause so the
   receivers release the test connections.

Results on 16 Dec 2026, with this method:

| Station | Site | Result |
|---|---|---|
| WWCR 5935 kHz | Nashville, TN | **32 km**, **40 km** (two runs, different receivers) |
| WWCR 4840 kHz | Nashville, TN | **31 km** (web UI Locate, only 3 receivers delivered) |
| WWCR 4840 kHz | Nashville, TN | no fix: 3 of 6 receivers refused to connect |
| WRMI 9395 kHz | Okeechobee, FL | no fix ×2 (receivers dropped out); Florida has no receivers to its south |
| Radio Martí 7355 kHz | Greenville, NC | wrong: the receivers timed a different, noise-like emitter (fix in W Mexico) |
| CHU 7850 / 3330 kHz | Ottawa | no fix: not propagating at dawn |

**Schedule check.** Every result is compared with the transmitters EiBi lists on air on that frequency
(±1 kHz) at recording time. Within 500 km of one: "matches the schedule" (green). Stations listed but all
farther away: a red warning that the receivers probably timed a different signal (interference, jammer,
unlisted station, radar), as happened with Radio Martí above. Nothing listed: the result can't be checked.
On past runs this flagged exactly the two wrong fixes (2977 km and 773 km) and passed the rest.

Before receiver probing, quality weighting and the channel filter, the same kind of runs were 55–770 km off.
Where it works it is now tens of km; the main failures are receivers that don't deliver, and frequencies
where something else is stronger than the listed station.

## Choosing a target and receivers (what matters in practice)

- **The receivers must all hear the same signal clearly.** Correlation needs modulation, not just a
  carrier. Good targets have wide, non-repetitive modulation: digital modes, broadcast AM with
  programme audio, radar pulses. Pure carriers, steady tones and CW give broad or periodic peaks with
  no timing information.
- **Use 4–6 receivers that surround the transmitter.** With only 3 there are always two solutions;
  use `--within lat,lon,km` to pick the right one. Receivers in a line give a long, smeared ellipse.
- **Mind the skip zone.** A receiver too close to a skywave transmitter may hear nothing at all, or a
  ground-wave/skywave mix. `--model auto` (the default) tries a straight ground path and an n-hop
  ionospheric path (`--height`, default 300 km), and keeps the sky model only if it fits clearly
  better.
- **Read the pair table.** Pairs with `rho` below about 0.05 or `psr` below 1.5 are dropped. If one
  receiver fails against everyone, it probably isn't hearing the target; `--exclude` it.
- **Useful knobs:**
  - `--lp HZ`: keep only the signal's bandwidth.
  - `--notch HZ`: carrier removal (default 20).
  - `--sigma-ms`: assumed per-pair error (default 0.5 ms, about 150 km). It only scales the map.
  - `--seg`: correlation segment length.
  - `--fmax`: relative frequency-offset search (default ±1 Hz).

### Raw IQ correlation (default since December 2026)

Pairs are now timed on the raw IQ signal, as the KiwiSDR TDoA extension does, rather than on the
demodulated AM envelope. Re-solving 10 saved recordings of stations at known sites: same 7 of 10
located, median error **74 km -> 41 km** (one 8-receiver WWCR run went from 162 km to 18 km). Use
`--corr env` or `--corr auto` for the old behaviour.

### Reference-transmitter calibration (experimental)

`solve DIR --ref REFDIR --ref-site lat,lon` takes a second recording of a transmitter at a known site,
made on the same receivers just before or after, measures how far each receiver's delay is off the
model, and subtracts that from the target's delays. It corrects ionospheric path error common to both
signals. First live test (16 Dec 2026): WWCR 13845 kHz and WRMI 15770 kHz recorded back to back on
the same receivers, each used to calibrate the other. Only 3 receivers delivered full recordings (too
few for a good fix), but calibration helped both ways:

| Target | Without | Calibrated by the other station |
|---|---|---|
| WWCR, Nashville | 411 km | **141 km** |
| WRMI, Okeechobee | 12,349 km (mirror solution) | **532 km** |

Second test, 5 working receivers: WRMI located to **44 km** without calibration, but the WWCR recording
was bad (one receiver ~500 km from Nashville heard it poorly, and the fix landed on the far side of the
globe). Used as a reference it fit its own known site to only 1.8 ms and pushed WRMI to 793 km. So a
reference is now refused when it fits its own site worse than `--ref-max-rms` (0.3 ms by default).

**In the web UI: ⚖ Calibrate**, next to ◎ Locate (remembered between visits, off by default). After the
target recording it picks a known broadcaster on air now from the schedule (exact site, alone within
5 kHz, not at a site listed on the target frequency, not SSB, 300+ km from every receiver, close to the
search area and frequency), waits 60 s, records it on the same receivers, and solves with it. The result
says which station calibrated it, or why it didn't. It adds about 1.5 minutes.

Calibration is skipped, with the reason shown, when no suitable station is on air, the reference
recording fails, the reference fits its own site worse than 0.3 ms, or it covers fewer than 4 of the
receivers (mixing corrected and uncorrected pairs did more harm than good).

Third live test, from the page (WWCR 13845 kHz, reference WTWW 9930 kHz): 3 of 6 receivers (all on the
proxy.kiwisdr.com relay) refused the second connection. Calibrating the remaining few made the fix
worse (21 km -> 41 km), which is why that case now falls back to the uncalibrated 21 km.

Tally so far: helped twice (one 3-receiver test), hurt twice before the guards existed, which the guards
now catch. Not enough evidence to turn it on by default.
Weighting pairs by the scatter of their per-window delays (`--weights chunk`) was tested and made
results worse, so it stays off.

## Robustness built in (from testing on real KiwiSDR data)

- **Receivers hearing a different path are left out.** A receiver that is consistently late on every pair
  (a longer hop, scatter from a skip-zone receiver) still passes the triangle checks, because its delays
  add up around every triangle. When the fit is very poor or lands far from every receiver, each receiver
  is left out in turn and the clearly better fit is kept. On a live WWCR recording this removed a receiver
  ~500 km from Nashville running ~6 ms late and moved the fix from the far side of the globe to 385 km
  (with only 4 receivers left). It doesn't fire on ordinary imperfect fits, so the 10 saved validation
  recordings are unchanged.

- The first IQ block of a recording carries a zero timestamp; it is dropped.
- Receivers can lose GPS mid-recording and then **jump their clock** when the fix returns (seen live:
  a 10 s jump). Each file's stamps are checked against the PC clock at the time the file was written.
  Stretches that disagree by more than `--clock-tol` seconds are dropped. Keep the PC clock synced
  (NTP), and run `solve` on files whose modification times are intact.
- Dropped packets split the time base into runs, each fitted separately.
- Receivers running 20.25 kHz IQ are low-pass filtered before resampling to the common rate.
- Late-connecting receivers are fine: only the time window common to all receivers is used.

## Tests

```
python -m unittest discover -s tests -t . -v
```

About 30 seconds: RTTY on synthetic signals (two shifts, both sidebands, a 3 dB signal and plain noise),
two Morse stations at once, the FT8 output parser, the solver on a simulated transmitter, and the web
server (page, joined script checked with node if installed, health and frequency APIs).
`OHD_KNOWN_RUNS=1` also re-solves every logged known-site recording in `runs/` and fails if the median
error is more than 20 % worse than `tests/known_baseline.json` (`OHD_KNOWN_RUNS=update` records a new one).

## Code layout

| File | What |
|---|---|
| `webui_server.py` | the local web server: streams, Locate jobs, APIs, hot reload |
| `webui/index.html`, `webui/app.css`, `webui/js/*.js` | the page; the server joins the script files in order |
| `kiwitdoa.py` | solver and command line (`list`, `record`, `solve`, `simulate`) |
| `tdoa_geo.py`, `tdoa_receivers.py`, `tdoa_io.py`, `tdoa_corr.py` | geometry, receiver choice, KiwiSDR WAV/timing, correlation and WWV ticks |
| `ionosphere.py` | ionosonde snapshots (KC2G/GIRO) for the skywave model |
| `monitor.py`, `digimodes.py`, `callsigns.py` | speech/Morse/RTTY/PSK31/FT8/FT4/WSPR decoding, callsign lookup |
| `rxhealth.py`, `knownlog.py` | which receivers work, the known-site accuracy log |
| `stations.py`, `bandplan.py`, `propagation.py`, `infra.py` | schedules, band plan, propagation and map layers |
| `geolayers.py` | zones, DX cluster, satellites, natural events and weather for the map |
| `logbook.py` | the e-logbook (CSV / ADIF export, write-in, strike-out, reset) |

## Etiquette

Public KiwiSDRs are run by volunteers and allow only a few simultaneous users. Keep recordings short
(the 30 s default is plenty), don't loop or automate mass recording, and respect owners who disable
TDoA. `list`/`--pick` already skip those receivers and full ones. Connections identify themselves
as `OpenHuffDuff`.

The receiver list comes from `rx.linkfanel.net`, a public mirror of the kiwisdr.com list.
