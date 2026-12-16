"""What a frequency is for: HF (and LF/MF) allocations and well-known service channels.

Allocations follow the ITU Radio Regulations, Article 5 (international table), simplified to the
service that dominates each segment, with Region 2 (the Americas) noted where it differs. Between
the listed segments HF is mostly allocated to the FIXED service (point-to-point links: government,
military, diplomatic and utility networks, often encrypted or digital) shared with MOBILE.

Channels are long-published, stable assignments (distress, time signals, military aviation, coast
guard). They are reference information, not a live schedule; the EiBi list says what is on air.
"""

# service key -> label, colour (for the waterfall strip), who uses it
SERVICES = {
    'broadcast':  ('Broadcasting', '#4cc38a',
                   'International and domestic radio broadcasting: state broadcasters (VOA, BBC, CRI...), '
                   'religious and private stations.'),
    'tropical':   ('Tropical broadcasting', '#6fcf97',
                   'Broadcasting for domestic audiences in the tropics, where static makes MW unusable.'),
    'aero_r':     ('Aeronautical mobile (R)', '#3b9eff',
                   'Civil aviation on major air routes: oceanic air traffic control (e.g. New York, Gander, '
                   'Shannon, Santa Maria), VOLMET weather, airline company and HFDL data links. "(R)" = route.'),
    'aero_or':    ('Aeronautical mobile (OR)', '#8f7cff',
                   'Military and government aviation, "off-route": air forces, coast guard aircraft, '
                   'e.g. the US Air Force HFGCS network (8992, 11175 kHz).'),
    'maritime':   ('Maritime mobile', '#22b8cf',
                   'Ships and coast stations: coast guard and navy broadcasts, distress and safety (GMDSS, DSC), '
                   'weather fax, NAVTEX/SITOR, ship-to-shore voice.'),
    'amateur':    ('Amateur', '#f0a43a',
                   'Licensed radio amateurs (hams); also emergency communications groups such as ARES/RACES.'),
    'time':       ('Standard frequency and time signal', '#ffd166',
                   'National time laboratories: WWV/WWVH (USA, NIST), CHU (Canada), BPM (China), RWM (Russia)...'),
    'fixed':      ('Fixed', '#9aa7b2',
                   'Point-to-point links: government, military, embassy and utility networks, mostly digital or '
                   'encrypted; also numbers stations.'),
    'cb':         ('Citizens band / ISM', '#e07a5f',
                   'Licence-free CB radio (USA: 26.965-27.405 MHz) and industrial/scientific/medical use.'),
    'radioastro': ('Radio astronomy', '#c084fc', 'Protected for radio astronomy observation: no transmissions.'),
    'radiolocation': ('Radiolocation (ocean radar)', '#d4a373',
                      'Oceanographic radars that map sea currents (WRC-12 allocations).'),
    'navigation': ('Radionavigation / NDB', '#b5838d',
                   'Non-directional beacons for aircraft and ships, NAVTEX (518, 490 kHz), DGPS.'),
    'lw_mw':      ('LF/MF broadcasting', '#4cc38a', 'Long-wave and medium-wave (AM) broadcasting.'),
    'datamode':   ('Amateur digital mode', '#ffb86b',
                   'Conventional "watering holes" where radio amateurs run a given digital mode. Dial frequency, '
                   'upper sideband; the signals sit in the 0-3 kHz above it.'),
    'radar':      ('Radar', '#ff6b9a',
                   'Over-the-horizon military radars, ocean-current radars and ionospheric sounders. Most OTH radars '
                   'hop frequency, so they turn up anywhere in their range rather than on fixed channels.'),
}

# (lo_kHz, hi_kHz, service, name, note)
ALLOC = [
    (148.5, 283.5, 'lw_mw', 'Long wave broadcasting', 'Regions 1 and 3 (Europe, Africa, Asia).'),
    (283.5, 525, 'navigation', 'Aeronautical/maritime radionavigation', 'NDBs; NAVTEX on 490 and 518 kHz.'),
    (525, 1705, 'lw_mw', 'Medium wave (AM) broadcasting', 'Region 2: 525-1705 kHz; Regions 1/3: 526.5-1606.5 kHz.'),
    (1800, 2000, 'amateur', '160 m amateur band', ''),
    (2045, 2160, 'maritime', 'Maritime mobile', ''),
    (2173.5, 2190.5, 'maritime', 'Maritime distress and calling', '2182 kHz voice distress; 2187.5 kHz DSC distress.'),
    (2300, 2495, 'tropical', '120 m tropical broadcasting band', ''),
    (2495, 2505, 'time', 'Standard frequency and time signal', '2500 kHz: WWV, WWVH, BPM...'),
    (2850, 3025, 'aero_r', 'Aeronautical mobile (R)', ''),
    (3025, 3155, 'aero_or', 'Aeronautical mobile (OR)', ''),
    (3200, 3400, 'tropical', '90 m tropical broadcasting band', ''),
    (3400, 3500, 'aero_r', 'Aeronautical mobile (R)', ''),
    (3500, 4000, 'amateur', '80/75 m amateur band', 'Region 2: 3500-4000 kHz; Region 1: 3500-3800 kHz.'),
    (3900, 4000, 'broadcast', '75 m broadcasting band', 'Regions 1 and 3 only; amateur in Region 2.'),
    (4063, 4438, 'maritime', 'Maritime mobile', '4125 kHz voice distress; 4207.5 kHz DSC.'),
    (4438, 4488, 'radiolocation', 'Ocean radar', ''),
    (4650, 4700, 'aero_r', 'Aeronautical mobile (R)', ''),
    (4700, 4750, 'aero_or', 'Aeronautical mobile (OR)', ''),
    (4750, 4995, 'tropical', '60 m tropical broadcasting band', '4750-5060 kHz.'),
    (4995, 5005, 'time', 'Standard frequency and time signal', '5000 kHz: WWV, WWVH, BPM...'),
    (5005, 5060, 'tropical', '60 m tropical broadcasting band', ''),
    (5250, 5275, 'radiolocation', 'Ocean radar', ''),
    (5351.5, 5366.5, 'amateur', '60 m amateur band', 'WRC-15 band; the USA uses channels 5330.5-5405 kHz shared with federal users.'),
    (5450, 5480, 'aero_or', 'Aeronautical mobile (OR)', 'Region 2: aeronautical (R); e.g. RAF VOLMET 5450 kHz.'),
    (5480, 5680, 'aero_r', 'Aeronautical mobile (R)', ''),
    (5680, 5730, 'aero_or', 'Aeronautical mobile (OR)', '5680 kHz: international search-and-rescue on-scene.'),
    (5900, 6200, 'broadcast', '49 m broadcasting band', ''),
    (6200, 6525, 'maritime', 'Maritime mobile', '6215 kHz voice distress; 6312 kHz DSC.'),
    (6525, 6685, 'aero_r', 'Aeronautical mobile (R)', ''),
    (6685, 6765, 'aero_or', 'Aeronautical mobile (OR)', '6739 kHz: USAF HFGCS.'),
    (6765, 6795, 'cb', 'ISM', ''),
    (7000, 7300, 'amateur', '40 m amateur band', 'Region 2: 7000-7300 kHz; Regions 1/3: 7000-7200 kHz.'),
    (7200, 7450, 'broadcast', '41 m broadcasting band', 'Regions 1/3 from 7200 kHz; Region 2 from 7300 kHz.'),
    (8195, 8815, 'maritime', 'Maritime mobile', '8291 kHz voice distress; 8414.5 kHz DSC.'),
    (8815, 8965, 'aero_r', 'Aeronautical mobile (R)', ''),
    (8965, 9040, 'aero_or', 'Aeronautical mobile (OR)', '8992 kHz: USAF HFGCS primary.'),
    (9305, 9355, 'radiolocation', 'Ocean radar', ''),
    (9400, 9900, 'broadcast', '31 m broadcasting band', ''),
    (9995, 10005, 'time', 'Standard frequency and time signal', '10000 kHz: WWV, WWVH, BPM.'),
    (10005, 10100, 'aero_r', 'Aeronautical mobile (R)', ''),
    (10100, 10150, 'amateur', '30 m amateur band', 'Secondary; CW and data only.'),
    (11175, 11275, 'aero_or', 'Aeronautical mobile (OR)', '11175 kHz: USAF HFGCS primary.'),
    (11275, 11400, 'aero_r', 'Aeronautical mobile (R)', ''),
    (11600, 12100, 'broadcast', '25 m broadcasting band', ''),
    (12230, 13200, 'maritime', 'Maritime mobile', '12290 kHz voice distress; 12577 kHz DSC.'),
    (13200, 13260, 'aero_or', 'Aeronautical mobile (OR)', '13200 kHz: USAF HFGCS.'),
    (13260, 13360, 'aero_r', 'Aeronautical mobile (R)', ''),
    (13360, 13410, 'radioastro', 'Radio astronomy', ''),
    (13450, 13550, 'radiolocation', 'Ocean radar', ''),
    (13553, 13567, 'cb', 'ISM (13.56 MHz)', 'RFID and industrial heating.'),
    (13570, 13870, 'broadcast', '22 m broadcasting band', ''),
    (14000, 14350, 'amateur', '20 m amateur band', ''),
    (14990, 15010, 'time', 'Standard frequency and time signal', '15000 kHz: WWV, WWVH, BPM.'),
    (15010, 15100, 'aero_or', 'Aeronautical mobile (OR)', '15016 kHz: USAF HFGCS.'),
    (15100, 15800, 'broadcast', '19 m broadcasting band', ''),
    (16100, 16200, 'radiolocation', 'Ocean radar', ''),
    (16360, 17410, 'maritime', 'Maritime mobile', '16420 kHz voice distress; 16804.5 kHz DSC.'),
    (17480, 17900, 'broadcast', '16 m broadcasting band', ''),
    (17900, 17970, 'aero_r', 'Aeronautical mobile (R)', ''),
    (17970, 18030, 'aero_or', 'Aeronautical mobile (OR)', ''),
    (18068, 18168, 'amateur', '17 m amateur band', ''),
    (18780, 18900, 'maritime', 'Maritime mobile', ''),
    (18900, 19020, 'broadcast', '15 m broadcasting band', ''),
    (19680, 19800, 'maritime', 'Maritime mobile', ''),
    (19990, 20010, 'time', 'Standard frequency and time signal', '20000 kHz: WWV.'),
    (21000, 21450, 'amateur', '15 m amateur band', ''),
    (21450, 21850, 'broadcast', '13 m broadcasting band', ''),
    (21924, 22000, 'aero_r', 'Aeronautical mobile (R)', ''),
    (22000, 22855, 'maritime', 'Maritime mobile', ''),
    (23200, 23350, 'aero_or', 'Aeronautical mobile (OR)', ''),
    (24450, 24600, 'radiolocation', 'Ocean radar', ''),
    (24890, 24990, 'amateur', '12 m amateur band', ''),
    (24990, 25010, 'time', 'Standard frequency and time signal', '25000 kHz: WWV.'),
    (25070, 25210, 'maritime', 'Maritime mobile', ''),
    (25550, 25670, 'radioastro', 'Radio astronomy', ''),
    (25670, 26100, 'broadcast', '11 m broadcasting band', ''),
    (26100, 26175, 'maritime', 'Maritime mobile', ''),
    (26200, 26350, 'radiolocation', 'Ocean radar', ''),
    (26957, 27283, 'cb', 'ISM (27.12 MHz)', ''),
    (26965, 27405, 'cb', 'Citizens band (USA: 40 channels)', 'Channel 9 (27.065 MHz): emergency; channel 19 (27.185 MHz): highway.'),
    (28000, 29700, 'amateur', '10 m amateur band', ''),
]

# Well-known channels: (kHz, mode, operator, service, note). Kept to long-standing, published assignments.
CHANNELS = [
    # distress and safety (ITU)
    (500.0, 'CW', 'Maritime (historic)', 'maritime', 'Former international CW distress frequency, now silent.'),
    (518.0, 'NAVTEX', 'Coast stations worldwide', 'maritime', 'International NAVTEX: navigation and weather warnings to ships, in English.'),
    (490.0, 'NAVTEX', 'Coast stations', 'maritime', 'National-language NAVTEX.'),
    (2182.0, 'USB voice', 'Maritime distress (all nations)', 'maritime', 'International voice distress and calling frequency.'),
    (2187.5, 'DSC', 'GMDSS', 'maritime', 'Digital selective calling, distress.'),
    (3023.0, 'USB voice', 'Search and rescue', 'aero_or', 'International aeronautical search-and-rescue on-scene frequency.'),
    (4125.0, 'USB voice', 'Maritime distress (GMDSS)', 'maritime', 'Voice distress and safety.'),
    (4207.5, 'DSC', 'GMDSS', 'maritime', 'Digital selective calling, distress.'),
    (5680.0, 'USB voice', 'Search and rescue', 'aero_or', 'International aeronautical search-and-rescue on-scene frequency.'),
    (6215.0, 'USB voice', 'Maritime distress (GMDSS)', 'maritime', 'Voice distress and safety.'),
    (6312.0, 'DSC', 'GMDSS', 'maritime', 'Digital selective calling, distress.'),
    (8291.0, 'USB voice', 'Maritime distress (GMDSS)', 'maritime', 'Voice distress and safety.'),
    (8414.5, 'DSC', 'GMDSS', 'maritime', 'Digital selective calling, distress.'),
    (12290.0, 'USB voice', 'Maritime distress (GMDSS)', 'maritime', 'Voice distress and safety.'),
    (12577.0, 'DSC', 'GMDSS', 'maritime', 'Digital selective calling, distress.'),
    (16420.0, 'USB voice', 'Maritime distress (GMDSS)', 'maritime', 'Voice distress and safety.'),
    (16804.5, 'DSC', 'GMDSS', 'maritime', 'Digital selective calling, distress.'),
    # US military aviation
    (4724.0, 'USB voice', 'US Air Force HFGCS', 'aero_or', 'High Frequency Global Communications System: military aircraft phone patches, Emergency Action Messages.'),
    (6739.0, 'USB voice', 'US Air Force HFGCS', 'aero_or', 'High Frequency Global Communications System.'),
    (8992.0, 'USB voice', 'US Air Force HFGCS', 'aero_or', 'HFGCS primary (night): Emergency Action Messages ("Skyking" broadcasts), phone patches.'),
    (11175.0, 'USB voice', 'US Air Force HFGCS', 'aero_or', 'HFGCS primary (day): Emergency Action Messages, phone patches.'),
    (13200.0, 'USB voice', 'US Air Force HFGCS', 'aero_or', 'High Frequency Global Communications System.'),
    (15016.0, 'USB voice', 'US Air Force HFGCS', 'aero_or', 'High Frequency Global Communications System.'),
    # time signals
    (2500.0, 'AM', 'WWV / WWVH / BPM', 'time', 'Time signals: WWV Fort Collins CO, WWVH Kauai HI (NIST); BPM China.'),
    (3330.0, 'USB+carrier', 'CHU Ottawa', 'time', 'National Research Council Canada time signal.'),
    (4996.0, 'CW', 'RWM Moscow', 'time', 'Russian time signal.'),
    (5000.0, 'AM', 'WWV / WWVH / BPM', 'time', 'Time signals (several stations share this frequency).'),
    (7850.0, 'USB+carrier', 'CHU Ottawa', 'time', 'National Research Council Canada time signal.'),
    (9996.0, 'CW', 'RWM Moscow', 'time', 'Russian time signal.'),
    (10000.0, 'AM', 'WWV / WWVH / BPM', 'time', 'Time signals: WWV (Colorado), WWVH (Hawaii), BPM (China) all on one frequency.'),
    (14670.0, 'USB+carrier', 'CHU Ottawa', 'time', 'National Research Council Canada time signal.'),
    (14996.0, 'CW', 'RWM Moscow', 'time', 'Russian time signal.'),
    (15000.0, 'AM', 'WWV / WWVH / BPM', 'time', 'Time signals.'),
    (20000.0, 'AM', 'WWV', 'time', 'WWV only (Fort Collins, CO).'),
    (25000.0, 'AM', 'WWV', 'time', 'WWV only; experimental, daytime.'),
    # US 60 m amateur channels (shared with federal government)
    (5330.5, 'USB', 'US amateur 60 m channel 1', 'amateur', 'Shared with US federal users (secondary for amateurs).'),
    (5346.5, 'USB', 'US amateur 60 m channel 2', 'amateur', 'Shared with US federal users.'),
    (5357.0, 'USB', 'US amateur 60 m channel 3', 'amateur', 'Shared with US federal users.'),
    (5371.5, 'USB', 'US amateur 60 m channel 4', 'amateur', 'Shared with US federal users.'),
    (5403.5, 'USB', 'US amateur 60 m channel 5', 'amateur', 'Shared with US federal users.'),
    (1840.0, 'USB data', 'FT8', 'datamode', 'FT8: weak-signal digital mode, 15-second transmit cycles; the busiest activity on HF amateur bands. Decode with WSJT-X.'),
    (3573.0, 'USB data', 'FT8', 'datamode', 'FT8: weak-signal digital mode, 15-second transmit cycles; the busiest activity on HF amateur bands. Decode with WSJT-X.'),
    (5357.0, 'USB data', 'FT8', 'datamode', 'FT8: weak-signal digital mode, 15-second transmit cycles; the busiest activity on HF amateur bands. Decode with WSJT-X.'),
    (7074.0, 'USB data', 'FT8', 'datamode', 'FT8: weak-signal digital mode, 15-second transmit cycles; the busiest activity on HF amateur bands. Decode with WSJT-X.'),
    (10136.0, 'USB data', 'FT8', 'datamode', 'FT8: weak-signal digital mode, 15-second transmit cycles; the busiest activity on HF amateur bands. Decode with WSJT-X.'),
    (14074.0, 'USB data', 'FT8', 'datamode', 'FT8: weak-signal digital mode, 15-second transmit cycles; the busiest activity on HF amateur bands. Decode with WSJT-X.'),
    (18100.0, 'USB data', 'FT8', 'datamode', 'FT8: weak-signal digital mode, 15-second transmit cycles; the busiest activity on HF amateur bands. Decode with WSJT-X.'),
    (21074.0, 'USB data', 'FT8', 'datamode', 'FT8: weak-signal digital mode, 15-second transmit cycles; the busiest activity on HF amateur bands. Decode with WSJT-X.'),
    (24915.0, 'USB data', 'FT8', 'datamode', 'FT8: weak-signal digital mode, 15-second transmit cycles; the busiest activity on HF amateur bands. Decode with WSJT-X.'),
    (28074.0, 'USB data', 'FT8', 'datamode', 'FT8: weak-signal digital mode, 15-second transmit cycles; the busiest activity on HF amateur bands. Decode with WSJT-X.'),
    (3575.5, 'USB data', 'FT4', 'datamode', 'FT4: faster cousin of FT8 (7.5-second cycles), popular for contests. Decode with WSJT-X.'),
    (7047.5, 'USB data', 'FT4', 'datamode', 'FT4: faster cousin of FT8 (7.5-second cycles), popular for contests. Decode with WSJT-X.'),
    (10140.0, 'USB data', 'FT4', 'datamode', 'FT4: faster cousin of FT8 (7.5-second cycles), popular for contests. Decode with WSJT-X.'),
    (14080.0, 'USB data', 'FT4', 'datamode', 'FT4: faster cousin of FT8 (7.5-second cycles), popular for contests. Decode with WSJT-X.'),
    (18104.0, 'USB data', 'FT4', 'datamode', 'FT4: faster cousin of FT8 (7.5-second cycles), popular for contests. Decode with WSJT-X.'),
    (21140.0, 'USB data', 'FT4', 'datamode', 'FT4: faster cousin of FT8 (7.5-second cycles), popular for contests. Decode with WSJT-X.'),
    (24919.0, 'USB data', 'FT4', 'datamode', 'FT4: faster cousin of FT8 (7.5-second cycles), popular for contests. Decode with WSJT-X.'),
    (28180.0, 'USB data', 'FT4', 'datamode', 'FT4: faster cousin of FT8 (7.5-second cycles), popular for contests. Decode with WSJT-X.'),
    (474.2, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (1836.6, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (3568.6, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (5287.2, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (7038.6, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (10138.7, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (14095.6, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (18104.6, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (21094.6, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (24924.6, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (28124.6, 'USB data', 'WSPR', 'datamode', 'WSPR beacons: very low-power propagation beacons in a 200 Hz window 1400-1600 Hz above the dial (2-minute cycles). Spots are public at wsprnet.org.'),
    (1842.0, 'USB data', 'JS8Call', 'datamode', 'JS8Call: keyboard-to-keyboard messaging built on FT8 modulation.'),
    (3578.0, 'USB data', 'JS8Call', 'datamode', 'JS8Call: keyboard-to-keyboard messaging built on FT8 modulation.'),
    (7078.0, 'USB data', 'JS8Call', 'datamode', 'JS8Call: keyboard-to-keyboard messaging built on FT8 modulation.'),
    (10130.0, 'USB data', 'JS8Call', 'datamode', 'JS8Call: keyboard-to-keyboard messaging built on FT8 modulation.'),
    (14078.0, 'USB data', 'JS8Call', 'datamode', 'JS8Call: keyboard-to-keyboard messaging built on FT8 modulation.'),
    (21078.0, 'USB data', 'JS8Call', 'datamode', 'JS8Call: keyboard-to-keyboard messaging built on FT8 modulation.'),
    (24922.0, 'USB data', 'JS8Call', 'datamode', 'JS8Call: keyboard-to-keyboard messaging built on FT8 modulation.'),
    (28078.0, 'USB data', 'JS8Call', 'datamode', 'JS8Call: keyboard-to-keyboard messaging built on FT8 modulation.'),
    (3580.0, 'USB data', 'PSK31', 'datamode', 'PSK31: narrow keyboard chat mode, many signals side by side above the dial (fldigi decodes it).'),
    (7070.0, 'USB data', 'PSK31', 'datamode', 'PSK31: narrow keyboard chat mode, many signals side by side above the dial (fldigi decodes it).'),
    (10142.0, 'USB data', 'PSK31', 'datamode', 'PSK31: narrow keyboard chat mode, many signals side by side above the dial (fldigi decodes it).'),
    (14070.0, 'USB data', 'PSK31', 'datamode', 'PSK31: narrow keyboard chat mode, many signals side by side above the dial (fldigi decodes it).'),
    (18100.0, 'USB data', 'PSK31', 'datamode', 'PSK31: narrow keyboard chat mode, many signals side by side above the dial (fldigi decodes it).'),
    (21070.0, 'USB data', 'PSK31', 'datamode', 'PSK31: narrow keyboard chat mode, many signals side by side above the dial (fldigi decodes it).'),
    (24920.0, 'USB data', 'PSK31', 'datamode', 'PSK31: narrow keyboard chat mode, many signals side by side above the dial (fldigi decodes it).'),
    (28120.0, 'USB data', 'PSK31', 'datamode', 'PSK31: narrow keyboard chat mode, many signals side by side above the dial (fldigi decodes it).'),
    (3845.0, 'USB/LSB', 'SSTV', 'datamode', 'Slow-scan TV: amateurs sending pictures (decode with QSSTV, MMSSTV). LSB below 10 MHz.'),
    (7171.0, 'USB/LSB', 'SSTV', 'datamode', 'Slow-scan TV: amateurs sending pictures (decode with QSSTV, MMSSTV). LSB below 10 MHz.'),
    (14230.0, 'USB/LSB', 'SSTV', 'datamode', 'Slow-scan TV: amateurs sending pictures (decode with QSSTV, MMSSTV). LSB below 10 MHz.'),
    (21340.0, 'USB/LSB', 'SSTV', 'datamode', 'Slow-scan TV: amateurs sending pictures (decode with QSSTV, MMSSTV). LSB below 10 MHz.'),
    (28680.0, 'USB/LSB', 'SSTV', 'datamode', 'Slow-scan TV: amateurs sending pictures (decode with QSSTV, MMSSTV). LSB below 10 MHz.'),
    (14100.0, 'CW', 'NCDXF/IARU beacons', 'datamode', 'International Beacon Project: 18 beacons worldwide take turns every 10 s on 14100, 18110, 21150, 24930, 28200 kHz.'),
    (18110.0, 'CW', 'NCDXF/IARU beacons', 'datamode', 'International Beacon Project (see 14100 kHz).'),
    (21150.0, 'CW', 'NCDXF/IARU beacons', 'datamode', 'International Beacon Project (see 14100 kHz).'),
    (24930.0, 'CW', 'NCDXF/IARU beacons', 'datamode', 'International Beacon Project (see 14100 kHz).'),
    (28200.0, 'CW', 'NCDXF/IARU beacons', 'datamode', 'International Beacon Project (see 14100 kHz).'),
    (7200.0, 'LSB', 'Amateur emergency / nets', 'amateur', 'Busy SSB area; regional emergency and traffic nets meet near here.'),
    (14300.0, 'USB', 'Maritime Mobile Service Net', 'amateur', 'Amateur net for boats at sea; also used for emergency traffic.'),
    (4235.0, 'USB fax', 'NMF Boston (US Coast Guard)', 'maritime', 'Weather fax charts for the North Atlantic (NOAA). Tune 1.9 kHz below for a fax decoder.'),
    (6340.5, 'USB fax', 'NMF Boston (US Coast Guard)', 'maritime', 'Weather fax charts for the North Atlantic (NOAA).'),
    (9110.0, 'USB fax', 'NMF Boston (US Coast Guard)', 'maritime', 'Weather fax charts for the North Atlantic (NOAA).'),
    (12750.0, 'USB fax', 'NMF Boston (US Coast Guard)', 'maritime', 'Weather fax charts for the North Atlantic (NOAA).'),
    (4346.0, 'USB fax', 'NMC Point Reyes (US Coast Guard)', 'maritime', 'Weather fax charts for the Pacific (NOAA).'),
    (8682.0, 'USB fax', 'NMC Point Reyes (US Coast Guard)', 'maritime', 'Weather fax charts for the Pacific (NOAA).'),
    (12786.0, 'USB fax', 'NMC Point Reyes (US Coast Guard)', 'maritime', 'Weather fax charts for the Pacific (NOAA).'),
    (17151.2, 'USB fax', 'NMC Point Reyes (US Coast Guard)', 'maritime', 'Weather fax charts for the Pacific (NOAA).'),
    (22527.0, 'USB fax', 'NMC Point Reyes (US Coast Guard)', 'maritime', 'Weather fax charts for the Pacific (NOAA).'),
    (4317.9, 'USB fax', 'NMG New Orleans (US Coast Guard)', 'maritime', 'Weather fax charts for the Gulf of Mexico and tropics (NOAA).'),
    (8503.9, 'USB fax', 'NMG New Orleans (US Coast Guard)', 'maritime', 'Weather fax charts for the Gulf of Mexico and tropics (NOAA).'),
    (12789.9, 'USB fax', 'NMG New Orleans (US Coast Guard)', 'maritime', 'Weather fax charts for the Gulf of Mexico and tropics (NOAA).'),
    (17146.4, 'USB fax', 'NMG New Orleans (US Coast Guard)', 'maritime', 'Weather fax charts for the Gulf of Mexico and tropics (NOAA).'),
    (3855.0, 'USB fax', 'DDH3 Hamburg (DWD)', 'maritime', 'German Weather Service weather fax.'),
    (7880.0, 'USB fax', 'DDK3 Hamburg (DWD)', 'maritime', 'German Weather Service weather fax.'),
    (13882.5, 'USB fax', 'DDK6 Hamburg (DWD)', 'maritime', 'German Weather Service weather fax.'),
    (3485.0, 'USB voice', 'New York / Gander VOLMET', 'aero_r', 'Continuous recorded aviation weather (airport reports and forecasts) for North Atlantic flights.'),
    (6604.0, 'USB voice', 'New York / Gander VOLMET', 'aero_r', 'Continuous aviation weather for North Atlantic flights.'),
    (10051.0, 'USB voice', 'New York / Gander VOLMET', 'aero_r', 'Continuous aviation weather for North Atlantic flights.'),
    (13270.0, 'USB voice', 'New York / Gander VOLMET', 'aero_r', 'Continuous aviation weather for North Atlantic flights.'),
    (3413.0, 'USB voice', 'Shannon VOLMET', 'aero_r', 'Aviation weather for Europe (Ireland), night frequency.'),
    (5505.0, 'USB voice', 'Shannon VOLMET', 'aero_r', 'Aviation weather for Europe (Ireland).'),
    (8957.0, 'USB voice', 'Shannon VOLMET', 'aero_r', 'Aviation weather for Europe (Ireland).'),
    (13264.0, 'USB voice', 'Shannon VOLMET', 'aero_r', 'Aviation weather for Europe (Ireland), day frequency.'),
    (5450.0, 'USB voice', 'RAF VOLMET', 'aero_or', 'Royal Air Force aviation weather broadcast.'),
    (11253.0, 'USB voice', 'RAF VOLMET', 'aero_or', 'Royal Air Force aviation weather broadcast.'),
    (5598.0, 'USB voice', 'North Atlantic ATC (NAT-A)', 'aero_r', 'Oceanic air traffic control: Gander, Shannon, New York, Santa Maria, Reykjavik talking to transatlantic flights.'),
    (8906.0, 'USB voice', 'North Atlantic ATC (NAT-A)', 'aero_r', 'Oceanic air traffic control for transatlantic flights.'),
    (13306.0, 'USB voice', 'North Atlantic ATC (NAT-A/C)', 'aero_r', 'Oceanic air traffic control for transatlantic flights.'),
    (5616.0, 'USB voice', 'North Atlantic ATC (NAT-B)', 'aero_r', 'Oceanic air traffic control for transatlantic flights.'),
    (8864.0, 'USB voice', 'North Atlantic ATC (NAT-B)', 'aero_r', 'Oceanic air traffic control for transatlantic flights.'),
    (13291.0, 'USB voice', 'North Atlantic ATC (NAT-B)', 'aero_r', 'Oceanic air traffic control for transatlantic flights.'),
    (5649.0, 'USB voice', 'North Atlantic ATC (NAT-C)', 'aero_r', 'Oceanic air traffic control for transatlantic flights.'),
    (8879.0, 'USB voice', 'North Atlantic ATC (NAT-C)', 'aero_r', 'Oceanic air traffic control for transatlantic flights.'),
    (11336.0, 'USB voice', 'North Atlantic ATC (NAT-C)', 'aero_r', 'Oceanic air traffic control for transatlantic flights.'),
    (17946.0, 'USB voice', 'North Atlantic ATC (NAT)', 'aero_r', 'Oceanic air traffic control, daytime long-range frequency.'),
    (4426.0, 'USB voice', 'US Coast Guard marine weather', 'maritime', 'USCG voice broadcasts of offshore and high-seas forecasts (also 6501, 8764, 13089, 17314 kHz).'),
    (6501.0, 'USB voice', 'US Coast Guard marine weather', 'maritime', 'USCG offshore and high-seas forecasts.'),
    (8764.0, 'USB voice', 'US Coast Guard marine weather', 'maritime', 'USCG offshore and high-seas forecasts.'),
    (13089.0, 'USB voice', 'US Coast Guard marine weather', 'maritime', 'USCG offshore and high-seas forecasts.'),
    (17314.0, 'USB voice', 'US Coast Guard marine weather', 'maritime', 'USCG offshore and high-seas forecasts.'),
    (5696.0, 'USB voice', 'US Coast Guard aircraft', 'aero_or', 'Common USCG air-ground frequency (Camslant / Cammsta and search-and-rescue aircraft).'),
    (8983.0, 'USB voice', 'US Coast Guard aircraft', 'aero_or', 'Common USCG air-ground frequency.'),
    # CB
    (27065.0, 'AM', 'CB channel 9', 'cb', 'US CB emergency channel.'),
    (27185.0, 'AM', 'CB channel 19', 'cb', 'US CB highway/trucker channel.'),
]


# Radars on HF. Over-the-horizon (OTH) radars are not tied to channels: they pick clear frequencies
# as propagation changes, so these are the ranges they operate across, with how they look and sound.
RADARS = [
    (3000, 30000, 'Over-the-horizon radar (general)',
     'Military OTH radars (USA, Russia, China, Australia, Iran and others) bounce HF off the ionosphere to '
     'watch aircraft and ships thousands of km away. They hop frequency, often 10-100 kHz wide, and show on '
     'the waterfall as wide blocks of regular pulses or sweeps; they sound like a buzz, rapid clicking or a '
     '"woodpecker". The IARU monitoring system logs them intruding into amateur bands.'),
    (5000, 28000, 'ROTHR (US Navy, Relocatable OTH Radar)',
     'US Navy radars in Virginia, Texas and Puerto Rico watching the Caribbean and Central America for drug '
     'flights; FMCW sweeps tens of kHz wide.'),
    (5000, 32000, 'JORN (Australia, Jindalee Operational Radar Network)',
     'Three Australian OTH radars watching the northern approaches; heard worldwide as wide FMCW signals.'),
    (3000, 30000, 'Russian OTH radar (29B6 "Kontayner")',
     'Russian over-the-horizon radar watching Europe; a frequent intruder logged by the IARU monitoring system.'),
    (3000, 30000, 'Chinese OTH radars',
     'Several Chinese OTH radars; wide pulsed signals often reported in the 40, 30 and 20 m amateur bands.'),
    (4438, 4488, 'Ocean-current radar (CODAR SeaSonde / WERA)',
     'Coastal radars that map surface currents. A soft repeating "swish": one to a few frequency sweeps a second, '
     '25-100 kHz wide, running around the clock.'),
    (5250, 5275, 'Ocean-current radar (CODAR SeaSonde / WERA)', 'Coastal current-mapping radars (see 4.4 MHz).'),
    (9305, 9355, 'Ocean-current radar (CODAR SeaSonde / WERA)', 'Coastal current-mapping radars (see 4.4 MHz).'),
    (13450, 13550, 'Ocean-current radar (CODAR SeaSonde / WERA)', 'Coastal current-mapping radars; very common in this band.'),
    (16100, 16200, 'Ocean-current radar (CODAR SeaSonde / WERA)', 'Coastal current-mapping radars (see 4.4 MHz).'),
    (24450, 24600, 'Ocean-current radar (CODAR SeaSonde / WERA)', 'Coastal current-mapping radars; very common.'),
    (26200, 26350, 'Ocean-current radar (CODAR SeaSonde / WERA)', 'Coastal current-mapping radars (see 4.4 MHz).'),
    (8000, 20000, 'SuperDARN research radars',
     'International network of ionospheric research radars (polar regions); pulse sequences on a few clear channels.'),
    (2000, 30000, 'Ionosondes and chirp sounders',
     'Instruments that sweep the whole HF range (typically 100 kHz per second) to measure the ionosphere; on the '
     'waterfall a thin slanted line racing across, heard as a brief "chirp".'),
]


def radars_at(khz):
    out = [dict(lo=a, hi=b, name=n, note=t) for a, b, n, t in RADARS if a <= khz <= b]
    out.sort(key=lambda r: r['hi'] - r['lo'])          # specific (ocean radar bands) first
    return out


def allocations_at(khz):
    """Allocation segments containing khz (several can overlap), most specific first."""
    hits = [a for a in ALLOC if a[0] <= khz <= a[1]]
    hits.sort(key=lambda a: a[1] - a[0])
    return [_seg(a) for a in hits]


def _seg(a):
    lo, hi, svc, name, note = a
    label, colour, who = SERVICES[svc]
    return dict(lo=lo, hi=hi, service=svc, service_label=label, colour=colour, name=name, note=note, who=who)


def describe(khz):
    """Everything known about what khz is for."""
    segs = allocations_at(khz)
    if not segs:
        label, colour, who = SERVICES['fixed']
        segs = [dict(lo=None, hi=None, service='fixed', service_label=label, colour=colour,
                     name='Fixed / mobile (no specific band)', note='', who=who)]
    chans = [dict(khz=c[0], mode=c[1], operator=c[2], service=c[3], note=c[4], df=round(c[0] - khz, 3),
                  service_label=SERVICES[c[3]][0], colour=SERVICES[c[3]][1])
             for c in CHANNELS if abs(c[0] - khz) <= 3.0]
    chans.sort(key=lambda c: abs(c['df']))
    return dict(khz=khz, allocations=segs, channels=chans, radars=radars_at(khz))


def range_(lo, hi):
    """Allocation segments and channels overlapping lo..hi kHz (for drawing the waterfall strip)."""
    return dict(allocations=[_seg(a) for a in ALLOC if a[1] >= lo and a[0] <= hi],
                channels=[dict(khz=c[0], mode=c[1], operator=c[2], service=c[3], note=c[4],
                               colour=SERVICES[c[3]][1]) for c in CHANNELS if lo <= c[0] <= hi],
                radars=[dict(lo=a, hi=b, name=n) for a, b, n, t in RADARS if b >= lo and a <= hi and b - a < 1000],
                services={k: dict(label=v[0], colour=v[1], who=v[2]) for k, v in SERVICES.items()})


def classify(khz, station, lang, kind):
    """Service category for a schedule entry: by its own codes and name first, else by the band."""
    s = station.lower()
    if lang == '-TS' or 'time signal' in kind or any(k in s for k in ('wwv', 'chu ', 'rwm', 'bpm ')):
        return 'time'
    if lang == '-HF' or 'hfdl' in s or 'volmet' in s or ' radio ldoc' in s or ' radio cep' in s:
        return 'aero_r'
    if 'hfgcs' in s or 'air force' in s or 'usaf' in s or 'raf ' in s:
        return 'aero_or'
    if 'fax' in s or 'coast guard' in s or 'navtex' in s or ' radio' in s and lang in ('-TY', '-CW'):
        return 'maritime'
    if 'navy' in s or 'military' in s or 'marker' in s or 'numbers' in s or kind == 'military':
        return 'fixed'
    if kind == 'broadcast' or kind.endswith('broadcast'):
        band = allocations_at(khz)
        svc = band[0]['service'] if band else 'fixed'
        if svc in ('aero_r', 'aero_or', 'maritime'):
            return svc                     # e.g. "New York Radio": aviation ATC voice, listed with a language
        return 'tropical' if svc == 'tropical' else 'lw_mw' if khz < 1800 else 'broadcast'
    band = allocations_at(khz)
    return band[0]['service'] if band else 'fixed'


# State-run or government-funded international broadcasters (name fragments as EiBi writes them).
GOVERNMENT_BROADCASTERS = [
    ('voice of america', 'USA: US Agency for Global Media'), ('voa ', 'USA: US Agency for Global Media'),
    ('radio marti', 'USA: US Agency for Global Media (to Cuba)'), ('radio free asia', 'USA: US Agency for Global Media'),
    ('radio free europe', 'USA: US Agency for Global Media'), ('radio liberty', 'USA: US Agency for Global Media'),
    ('china radio int', 'China: state broadcaster'), ('china national radio', 'China: state broadcaster'),
    ('cnr', 'China: state broadcaster'), ('bbc', 'UK: BBC World Service (public broadcaster)'),
    ('voice of korea', 'North Korea: state broadcaster'), ('kcbs', 'North Korea: state broadcaster'),
    ('kbs world', 'South Korea: public broadcaster'), ('nhk', 'Japan: public broadcaster'),
    ('radio japan', 'Japan: public broadcaster'), ('all india radio', 'India: public broadcaster'),
    ('radio taiwan int', 'Taiwan: public international broadcaster'), ('radio romania', 'Romania: public broadcaster'),
    ('radio habana', 'Cuba: state broadcaster'), ('rhc', 'Cuba: state broadcaster'),
    ('voice of vietnam', 'Vietnam: state broadcaster'), ('voice of turkey', 'Turkey: TRT (state broadcaster)'),
    ('trt ', 'Turkey: state broadcaster'), ('vo islamic rep', 'Iran: IRIB (state broadcaster)'),
    ('irib', 'Iran: state broadcaster'), ('pars today', 'Iran: IRIB (state broadcaster)'),
    ('radio france int', 'France: public broadcaster'), ('rfi', 'France: public broadcaster'),
    ('deutsche welle', 'Germany: public broadcaster'), ('radio exterior', 'Spain: RTVE (public broadcaster)'),
    ('vatican radio', 'Vatican City State'), ('radio vaticana', 'Vatican City State'),
    ('voice of nigeria', 'Nigeria: state broadcaster'), ('radio thailand', 'Thailand: state broadcaster'),
    ('rnz pacific', 'New Zealand: public broadcaster'), ('radio kuwait', 'Kuwait: state broadcaster'),
    ('radio saudi', 'Saudi Arabia: state broadcaster'), ('voice of mongolia', 'Mongolia: public broadcaster'),
    ('radio slovakia', 'Slovakia: public broadcaster'), ('radio prague', 'Czechia: public broadcaster'),
    ('radio tirana', 'Albania: public broadcaster'), ('voice of indonesia', 'Indonesia: RRI (public broadcaster)'),
    ('rri ', 'Indonesia: public broadcaster'), ('radio educacion', 'Mexico: Secretaria de Cultura'),
    ('radio educaci', 'Mexico: Secretaria de Cultura'), ('afn', 'USA: American Forces Network (Department of Defense)'),
    ('radio nacional', 'national public broadcaster'), ('cfrx', ''), ('xizang', 'China: regional state broadcaster'),
    ('sichuan', 'China: regional state broadcaster'), ('pbs ', 'China: regional state broadcaster'),
    ('echo of hope', 'South Korea: National Intelligence Service (to North Korea)'),
    ('voice of the people', ''),
]


def operator_note(station):
    s = station.lower()
    for frag, note in GOVERNMENT_BROADCASTERS:
        if frag in s and note:
            return note
    return ''
