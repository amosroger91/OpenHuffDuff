"""The public receiver list, choosing receivers around a target, and the short test-listen. Part of kiwitdoa (split out of kiwitdoa.py; kiwitdoa re-exports everything here)."""
import argparse
import glob
import json
import math
import os
import re
import struct
import subprocess
import sys
import time
import urllib.request

import numpy as np

C_KM_S = 299792.458          # speed of light, km/s
R_EARTH = 6371.0             # km
HERE = os.path.dirname(os.path.abspath(__file__))
KIWICLIENT = os.path.join(HERE, 'vendor', 'kiwiclient')
LIST_URL = 'http://rx.linkfanel.net/kiwisdr_com.js'   # mirror of the kiwisdr.com/public list
USER_NAME = 'OpenHuffDuff'


from tdoa_geo import *  # noqa: F401,F403
from tdoa_io import read_kiwi_wav  # noqa: F401  (probe reads the test recordings)

# ----------------------------------------------------------------------------- receiver list

def fetch_receivers(url=LIST_URL, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': 'OpenHuffDuff/1.0 (local SDR tool)'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        s = r.read().decode('utf-8', 'replace')
    s = s[s.index('['):s.rindex(']') + 1]
    s = re.sub(r',\s*([\]}])', r'\1', s)          # trailing commas
    out = []
    for r in json.loads(s):
        try:
            lat, lon = [float(x) for x in r.get('gps', '').strip('()').split(',')]
            lo, hi = [float(x) for x in r.get('bands', '0-30000000').split('-')[:2]]
            m = re.match(r'https?://([^:/]+)(?::(\d+))?', r.get('url', ''))
            out.append(dict(
                name=r.get('name', ''), host=m.group(1), port=int(m.group(2) or 8073),
                lat=lat, lon=lon, band_lo_khz=lo / 1e3, band_hi_khz=hi / 1e3,
                users=int(r.get('users', 0) or 0), users_max=int(r.get('users_max', 0) or 0),
                fixes_min=int(r.get('fixes_min', 0) or 0),
                # connections allowed from non-browser clients like this one; 0 = browser listeners only
                ext_api=int(r.get('ext_api', 4) or 0),
                tdoa_ok=r.get('tdoa_ch', '-1') != '-1',
                offline=r.get('offline', 'no') != 'no', snr=r.get('snr', ''),
                antenna=r.get('antenna', '')))
        except Exception:
            continue
    return out


def usable(receivers, freq_khz=None):
    """Receivers with live GPS timestamps, TDoA and app connections allowed by owner, online, a free slot."""
    res = []
    for r in receivers:
        if r['offline'] or not r['tdoa_ok'] or r['fixes_min'] <= 0 or r.get('ext_api', 1) <= 0:
            continue
        if r['users_max'] and r['users'] >= r['users_max']:
            continue
        if freq_khz is not None and not (r['band_lo_khz'] <= freq_khz <= r['band_hi_khz']):
            continue
        res.append(r)
    return res


def pick_spread(cands, n, near=None, radius=None):
    """Farthest-point sampling: n receivers spread as widely as possible (within radius of near)."""
    if near is not None and radius is not None:
        cands = [r for r in cands if ground_km(near[0], near[1], r['lat'], r['lon']) <= radius]
    if len(cands) <= n:
        return cands
    lat = np.array([r['lat'] for r in cands]); lon = np.array([r['lon'] for r in cands])
    if near is not None:
        first = int(np.argmin(ground_km(near[0], near[1], lat, lon)))
    else:
        first = int(np.argmax([r['fixes_min'] for r in cands]))
    chosen = [first]
    dmin = ground_km(lat[first], lon[first], lat, lon)
    while len(chosen) < n:
        k = int(np.argmax(dmin))
        chosen.append(k)
        dmin = np.minimum(dmin, ground_km(lat[k], lon[k], lat, lon))
    return [cands[k] for k in chosen]


def bearing_deg(lat1, lon1, lat2, lon2):
    p1, p2, dl = np.radians(lat1), np.radians(lat2), np.radians(np.asarray(lon2) - lon1)
    return np.degrees(np.arctan2(np.sin(dl) * np.cos(p2),
                                 np.cos(p1) * np.sin(p2) - np.sin(p1) * np.cos(p2) * np.cos(dl))) % 360


def pick_ring(cands, n, center, rmin=400.0, rmax=2600.0, avoid=()):
    """n receivers surrounding `center` (a rough or known transmitter area).

    Only receivers rmin..rmax km away: closer ones hear ground wave or near-vertical skywave whose
    path the solver can't model well, farther ones multi-hop paths. Within the ring, one receiver per
    direction sector (good GPS first, around 1200 km preferred), so the target is surrounded rather
    than looked at from one side. Empty sectors are filled by farthest-point spreading."""
    ring = [r for r in cands if rmin <= ground_km(center[0], center[1], r['lat'], r['lon']) <= rmax
            and '%s:%d' % (r['host'], r['port']) not in avoid]
    if len(ring) <= n:
        return ring
    az = {id(r): float(bearing_deg(center[0], center[1], r['lat'], r['lon'])) for r in ring}
    dist = {id(r): float(ground_km(center[0], center[1], r['lat'], r['lon'])) for r in ring}
    score = lambda r: (-min(r['fixes_min'], 30), abs(dist[id(r)] - 1200))
    chosen = []
    for k in range(n):
        lo, hi = k * 360.0 / n, (k + 1) * 360.0 / n
        sec = sorted([r for r in ring if lo <= az[id(r)] < hi], key=score)
        if sec:
            chosen.append(sec[0])
    rest = [r for r in ring if r not in chosen]
    while len(chosen) < n and rest:
        lat = np.array([r['lat'] for r in chosen]); lon = np.array([r['lon'] for r in chosen])
        far = max(rest, key=lambda r: float(np.min(ground_km(r['lat'], r['lon'], lat, lon))))
        chosen.append(far)
        rest.remove(far)
    return chosen


def modulation_snr_db(z, fs):
    """How clearly a recording carries a signal's modulation, in dB.

    The signal within +-3.2 kHz of the strongest carrier is demodulated (envelope); its audio band
    (300-2500 Hz) is compared with the envelope's own noise above the audio band (3.3-4.5 kHz).
    Checked on past runs: receivers whose recordings later correlated scored about 15-48 dB, those
    that didn't mostly 3-12 dB. A bare carrier or pure noise scores near 0."""
    from scipy.signal import welch
    z = np.asarray(z)[int(fs):]
    if len(z) < 2 * fs:
        return -99.0
    f = np.fft.fftfreq(len(z), 1 / fs)
    Z = np.fft.fft(z)
    fc = f[int(np.argmax(np.abs(Z)))]
    Z[np.abs(f - fc) > 3200] = 0
    e = np.abs(np.fft.ifft(Z))
    ff, E = welch(e - e.mean(), fs, nperseg=4096)
    aud = E[(ff > 300) & (ff < 2500)].mean()
    hi = np.median(E[(ff > 3300) & (ff < 4500)])
    return float(10 * np.log10(aud / hi)) if hi > 0 and aud > 0 else -99.0


def probe(cands, freq, out, seconds=6):
    """Record a few seconds from each candidate at once; returns {host:port: modulation SNR dB}."""
    os.makedirs(out, exist_ok=True)
    hosts = ','.join('%s:%d' % (r['host'], r['port']) for r in cands)
    subprocess.run([sys.executable, os.path.join(HERE, 'kiwitdoa.py'), 'record', '--freq', str(freq), '--rx', hosts,
                    '--seconds', str(seconds), '--out', out, '--no-fetch'],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    res = {}
    for r in cands:
        key = '%s:%d' % (r['host'], r['port'])
        w = os.path.join(out, 'rx_%s.wav' % station_id(r['host'], r['port']))
        try:
            z, blocks = read_kiwi_wav(w)
            b1, b2 = blocks[1], blocks[-1]
            fs = (b2[0] - b1[0]) / (b2[1] - b1[1]) if len(blocks) > 2 and b2[1] > b1[1] else 12000.0
            if not 5000 < fs < 30000:
                fs = 12000.0
            res[key] = modulation_snr_db(z, fs)
        except Exception:
            res[key] = None
    return res


def pick_heard(cands, snr, n, center, min_db=14.0):
    """Among probed candidates that hear the modulation (>= min_db), n that surround center:
    best-hearing receiver per direction sector, then fill by hearing quality."""
    ok = [r for r in cands if (snr.get('%s:%d' % (r['host'], r['port'])) or -99) >= min_db]
    if len(ok) <= n:
        return ok
    az = {id(r): float(bearing_deg(center[0], center[1], r['lat'], r['lon'])) for r in ok}
    q = lambda r: snr['%s:%d' % (r['host'], r['port'])]
    chosen = []
    for k in range(n):
        lo, hi = k * 360.0 / n, (k + 1) * 360.0 / n
        sec = [r for r in ok if lo <= az[id(r)] < hi and r not in chosen]
        if sec:
            chosen.append(max(sec, key=q))
    for r in sorted(ok, key=q, reverse=True):
        if len(chosen) >= n:
            break
        if r not in chosen:
            chosen.append(r)
    return chosen


def station_id(host, port):
    return 'rx_' + re.sub(r'[^A-Za-z0-9]', '_', host)[:28] + '_%d' % port
