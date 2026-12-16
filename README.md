# kiwitdoa

Locate an HF (0–30 MHz) transmitter by **time difference of arrival** (TDoA), using public KiwiSDR
receivers. KiwiSDRs stamp their IQ samples with GPS time. `kiwitdoa` records the same frequency from
several of them at once, cross-correlates each pair of recordings to get the arrival-time
differences, and searches the globe for the position that best explains them.

Needs Python 3 with `numpy`, `scipy` and `matplotlib`. Recording uses the bundled copy of
[kiwiclient](https://github.com/jks-prv/kiwiclient) in `vendor/kiwiclient`.

## Web UI

```
python webui_server.py            # then open http://127.0.0.1:8090/
```

A dark map of every public KiwiSDR:
- **Green:** TDoA-capable with a free slot.
- **Blue:** listen-only.
- **Grey:** full, or doesn't cover the frequency.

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

**Triangulate.**
1. Add receivers from their popups (**+ Add to TDoA**), or zoom the map around the area of interest
   and press **Auto-pick in view**. That picks N TDoA-capable receivers spread across the view, one
   per site.
2. Choose the recording length, propagation model and how much bandwidth to keep.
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
- Once the dial has been still for 2 s, **speech** (AM/SSB/FM modes) is written out by OpenAI Whisper
  running locally (GPU if present, `small` model; CPU falls back to `base`), and **Morse** (CW mode) by a
  built-in decoder that finds the tone and learns the speed (5–50 WPM). Nothing is sent online.
- **Other languages are translated to English**: Whisper detects the language of each stretch of speech,
  then gives the English translation with the original underneath (tested on Radio Martí's Spanish).
- **Callsigns** are picked out of both, including spoken phonetics ("whiskey one alpha whiskey" → W1AW),
  checked against the DXCC prefix list (cty.dat), and looked up: US licences give the FCC licence location
  (callook.info), otherwise the station's grid square from PSK Reporter data if spotted, otherwise the
  country's reference point. They're listed in the side panel and drawn on the map from your receiver.
  A callsign on air is either the station talking or the one it's calling.
- Tested live: 40 m SSB voice transcribed; 40 m CW decoded "CQ DE WE6M WE6M WE6M K" at 14 WPM, WE6M placed
  in San Mateo, CA.

### Side panel and start-up
- A loading screen shows while the page connects to the nearest receiver and closes once audio streams
  (or with the reason, if no receiver can be reached).
- The side panel is hidden until you press ◎ Locate (which also clears it of the previous run). ☰ Panel
  opens it any time; ✕ closes it. Tuning away from the frequency being located stops the Locate.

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

The waterfall has a **band strip** under the frequency scale: coloured allocation bars, ◆ service channels,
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

## Robustness built in (from testing on real KiwiSDR data)

- The first IQ block of a recording carries a zero timestamp; it is dropped.
- Receivers can lose GPS mid-recording and then **jump their clock** when the fix returns (seen live:
  a 10 s jump). Each file's stamps are checked against the PC clock at the time the file was written.
  Stretches that disagree by more than `--clock-tol` seconds are dropped. Keep the PC clock synced
  (NTP), and run `solve` on files whose modification times are intact.
- Dropped packets split the time base into runs, each fitted separately.
- Receivers running 20.25 kHz IQ are low-pass filtered before resampling to the common rate.
- Late-connecting receivers are fine: only the time window common to all receivers is used.

## Etiquette

Public KiwiSDRs are run by volunteers and allow only a few simultaneous users. Keep recordings short
(the 30 s default is plenty), don't loop or automate mass recording, and respect owners who disable
TDoA. `list`/`--pick` already skip those receivers and full ones. Connections identify themselves
as `kiwitdoa`.

The receiver list comes from `rx.linkfanel.net`, a public mirror of the kiwisdr.com list.
