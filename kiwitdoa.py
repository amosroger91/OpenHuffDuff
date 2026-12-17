#!/usr/bin/env python3
"""kiwitdoa - locate HF transmitters by TDoA using public, GPS-timestamped KiwiSDRs.

Subcommands
  list      show public KiwiSDRs usable for TDoA (GPS timestamps on, TDoA allowed, free slots)
  record    record GPS-timestamped IQ from several KiwiSDRs at once (uses vendor/kiwiclient)
  solve     cross-correlate the recordings and estimate the transmitter position
  simulate  write synthetic recordings for a known transmitter (for testing `solve`)

Run `python kiwitdoa.py <subcommand> -h` for options.
"""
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


# ----------------------------------------------------------------------------- geometry

def central_angle(lat1, lon1, lat2, lon2):
    """Great-circle angle (radians) between points given in degrees. Broadcasts."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dl = np.radians(np.asarray(lon2) - np.asarray(lon1))
    h = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))


def normalize_latlon(lat, lon):
    """Fold a latitude past a pole back over it (lat 95 -> 85 on the other side), wrap longitude."""
    lat = (lat + 90) % 360 - 90
    if lat > 90:
        lat, lon = 180 - lat, lon + 180
    return float(lat), float((lon + 180) % 360 - 180)


def ground_km(lat1, lon1, lat2, lon2):
    return R_EARTH * central_angle(lat1, lon1, lat2, lon2)


GROUND_WAVE_KM = 250.0


def path_km(ground, model='ground', height=300.0, hop_max=4000.0):
    """Radio path length for a given great-circle ground distance.

    ground: straight along the Earth's surface (ground wave / first-order approximation).
    sky:    n equal ionospheric hops off a mirror at `height` km, n = ceil(ground/hop_max).
    mixed:  ground wave for receivers within GROUND_WAVE_KM of the transmitter, sky wave beyond:
            a receiver right next to a transmitter hears its ground wave, distant ones the skywave.
    """
    ground = np.asarray(ground, dtype=float)
    if model == 'ground':
        return ground
    if model == 'mixed':
        return np.where(ground < GROUND_WAVE_KM, ground, path_km(ground, 'sky', height, hop_max))
    n = np.maximum(1, np.ceil(ground / hop_max))
    theta = ground / (2 * n * R_EARTH)
    rh = R_EARTH + height
    half = np.sqrt(R_EARTH ** 2 + rh ** 2 - 2 * R_EARTH * rh * np.cos(theta))
    return 2 * n * half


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
    subprocess.run([sys.executable, os.path.abspath(__file__), 'record', '--freq', str(freq), '--rx', hosts,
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


# ----------------------------------------------------------------------------- kiwi wav I/O

def read_kiwi_wav(path):
    """Read a KiwiSDR IQ wav with 'kiwi' GPS chunks.

    Returns (z complex64, blocks) where blocks is a list of (sample_index, gps_time_s, last_gps_solution).
    """
    with open(path, 'rb') as f:
        data = f.read()
    if data[:4] != b'RIFF' or data[8:12] != b'WAVE':
        raise ValueError('%s: not a RIFF/WAVE file' % path)
    pos = 12
    chunks_z, blocks, nsamp, nch = [], [], 0, None
    pending = None
    while pos + 8 <= len(data):
        cid, size = struct.unpack('<4sI', data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + size]
        pos += 8 + size + (size & 1)
        if cid == b'fmt ':
            _, nch = struct.unpack('<HH', body[:4])
            if nch != 2:
                raise ValueError('%s: not a 2-channel IQ file' % path)
        elif cid == b'kiwi':
            last, _, sec, nsec = struct.unpack('<BBII', body[:10])
            pending = (sec + 1e-9 * nsec, last)
        elif cid == b'data':
            if pending is None:
                raise ValueError('%s: data chunk without GPS stamp (record with --kiwi-wav)' % path)
            s = np.frombuffer(body[:len(body) // 4 * 4], dtype='<i2').astype(np.float32)
            z = (s[0::2] + 1j * s[1::2]).astype(np.complex64)
            blocks.append((nsamp, pending[0], pending[1]))
            chunks_z.append(z)
            nsamp += len(z)
            pending = None
    if not chunks_z:
        raise ValueError('%s: no samples' % path)
    return np.concatenate(chunks_z), blocks


def write_kiwi_wav(path, z, block_times, block_len, fs_nominal, last_gps=1):
    """Write the same format kiwirecorder --kiwi-wav produces (used by `simulate`)."""
    iq = np.empty(2 * len(z), dtype='<i2')
    iq[0::2] = np.clip(np.round(z.real), -32768, 32767)
    iq[1::2] = np.clip(np.round(z.imag), -32768, 32767)
    with open(path, 'wb') as f:
        f.write(struct.pack('<4sI4s', b'RIFF', 0, b'WAVE'))
        sr = int(fs_nominal + 0.5)
        f.write(struct.pack('<4sIHHIIHH', b'fmt ', 16, 1, 2, sr, sr * 4, 4, 16))
        for k, t in enumerate(block_times):
            seg = iq[2 * k * block_len:2 * (k + 1) * block_len]
            if len(seg) == 0:
                break
            sec = int(math.floor(t)); nsec = int(round((t - sec) * 1e9))
            if nsec >= 1000000000:
                sec += 1; nsec -= 1000000000
            f.write(struct.pack('<4sIBBII', b'kiwi', 10, last_gps, 0, sec, nsec))
            f.write(struct.pack('<4sI', b'data', seg.nbytes))
            f.write(seg.tobytes())
        size = f.tell()
        f.seek(4); f.write(struct.pack('<I', size - 8))


def read_station_positions(directory):
    """Positions: kiwirecorder's <station>.txt files, then receivers.json as fallback."""
    pos = {}
    jf = os.path.join(directory, 'receivers.json')
    if os.path.exists(jf):
        for k, v in json.load(open(jf)).items():
            pos[k] = (float(v['lat']), float(v['lon']))
    for txt in glob.glob(os.path.join(directory, '*.txt')):
        m = re.search(r"'coord',\s*\[([-\d.]+),\s*([-\d.]+)\]", open(txt).read())
        if m:
            pos[os.path.splitext(os.path.basename(txt))[0]] = (float(m.group(1)), float(m.group(2)))
    return pos


# ----------------------------------------------------------------------------- timing

class Timing:
    """Maps GPS time -> fractional sample index for one recording, from its per-block stamps."""

    WEEK = 604800.0

    def __init__(self, blocks, nsamp, name=''):
        idx = np.array([b[0] for b in blocks], dtype=float)
        t = np.array([b[1] for b in blocks], dtype=float)
        last = np.array([b[2] for b in blocks])
        self.warnings = []
        bad = (last == 255) | (last == 254) | (t == 0)     # the first block is usually stamped 0
        if bad.all():
            raise ValueError('%s: receiver has no GPS time stamps' % name)
        if bad.any():
            self.warnings.append('%d blocks without GPS solution dropped' % bad.sum())
        if last[~bad].max() > 60:
            self.warnings.append('GPS solution up to %ds old' % last[~bad].max())
        # unwrap GPS week rollover
        t = t + self.WEEK * np.cumsum(np.r_[0, np.diff(t) < -self.WEEK / 2])
        idx, t = idx[~bad], t[~bad]
        fs_med = np.median(np.diff(idx) / np.diff(t))
        # split into runs where consecutive stamps agree with the sample count
        runs, start = [], 0
        for k in range(1, len(t)):
            if abs((t[k] - t[k - 1]) - (idx[k] - idx[k - 1]) / fs_med) > 1.5 / fs_med:
                runs.append((start, k)); start = k
        runs.append((start, len(t)))
        if len(runs) > 1:
            self.warnings.append('%d timing discontinuities (dropped packets?)' % (len(runs) - 1))
        self.runs = []      # (t_start, t_end, idx_start, fs)
        self.resid_us = 0.0
        next_idx = np.r_[idx[1:], nsamp]
        for a, b in runs:
            if b - a >= 2:
                p = np.polyfit(idx[a:b], t[a:b], 1)
                self.resid_us = max(self.resid_us, 1e6 * np.std(t[a:b] - np.polyval(p, idx[a:b])))
                fs = 1 / p[0]; t0 = np.polyval(p, idx[a])
            else:
                fs = fs_med; t0 = t[a]
            self.runs.append((t0, t0 + (next_idx[b - 1] - idx[a]) / fs, idx[a], fs))
        self.fs = fs_med
        self._update()

    def _update(self):
        self.t_start = min(r[0] for r in self.runs)
        self.t_end = max(r[1] for r in self.runs)

    def end_errors(self, nsamp, gps_at_end):
        """Per run: (time the file's last sample has by this run's time base) - gps_at_end, seconds.

        gps_at_end is the PC clock (as GPS seconds-of-week) when the file was last written; a run
        whose time base is off by more than network latency comes from a GPS time jump.
        """
        out = []
        for t0, t1, i0, fs in self.runs:
            e = (t0 + (nsamp - i0) / fs) - gps_at_end
            out.append((e + self.WEEK / 2) % self.WEEK - self.WEEK / 2)
        return out

    def keep_runs(self, keep_mask, why):
        keep = [r for r, k in zip(self.runs, keep_mask) if k]
        if len(keep) < len(self.runs):
            lost = sum(r[1] - r[0] for r, k in zip(self.runs, keep_mask) if not k)
            self.warnings.append('%d run(s), %.1f s, dropped: %s' % (len(self.runs) - len(keep), lost, why))
        self.runs = keep
        if keep:
            self._update()
        return bool(keep)

    def index_of(self, times):
        p = np.full(len(times), np.nan)
        for t0, t1, i0, fs in self.runs:
            m = (times >= t0) & (times < t1)
            p[m] = i0 + (times[m] - t0) * fs
        return p


def gps_sow(unix_time, leap=18):
    """GPS seconds-of-week for a unix time (GPS = UTC + 18 s since 2017)."""
    return (unix_time - 315964800 + leap) % Timing.WEEK


def sinc_resample(x, p, half=16, beta=8.0):
    """Band-limited (Kaiser-windowed sinc) interpolation of uniform samples x at fractional indices p."""
    from scipy.special import i0
    out = np.zeros(len(p), dtype=np.complex128)
    valid = np.isfinite(p) & (p >= half) & (p < len(x) - half - 1)
    pv = p[valid]
    base = np.floor(pv).astype(np.int64)
    frac = pv - base
    acc = np.zeros(len(pv), dtype=np.complex128)
    for m in range(-half + 1, half + 1):
        d = frac - m
        w = np.sinc(d) * i0(beta * np.sqrt(np.clip(1 - (d / half) ** 2, 0, 1))) / i0(beta)
        acc += w * x[base + m]
    out[valid] = acc
    return out, valid


# ----------------------------------------------------------------------------- correlation

def whiten(Y, fk, fs, half_bw, line_db=10.0, block_hz=8.0):
    """Remove spectral lines and flatten a spectrum; returns the time signal.

    The local noise level is the median power in ~block_hz blocks (in log, interpolated); bins
    more than line_db above it are lines and are zeroed; the rest are divided by the local level.
    Only |f| < half_bw is kept (outside it there's only the receiver's filter skirt)."""
    n = len(Y)
    order = np.argsort(fk)
    Ps = np.abs(Y[order]) ** 2 + 1e-30
    blk = max(16, int(block_hz * n / fs))
    nb = n // blk
    med = np.median(np.log(Ps[:nb * blk]).reshape(nb, blk), axis=1)
    centers = (np.arange(nb) + 0.5) * blk
    level = np.exp(np.interp(np.arange(n), centers, med))
    W = np.zeros(n, complex)
    keep = (Ps < level * 10 ** (line_db / 10)) & (np.abs(fk[order]) < half_bw)
    W[order[keep]] = Y[order[keep]] / np.sqrt(level[keep])
    return np.fft.ifft(W)


def json_clean(o):
    """NaN and infinities become null; numpy scalars become plain numbers."""
    if isinstance(o, dict):
        return {k: json_clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [json_clean(v) for v in o]
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (float, np.floating)):
        return float(o) if math.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    return o


def correlate_pair(a, b, fs, maxlag_s, seg_s=2.0, fmax=1.0, fstep=0.05):
    """Delay of a relative to b (seconds, + means the signal reached a later than b).

    Non-coherent sum of |xcorr|^2 over seg_s segments, searching a small relative
    frequency offset (receiver error + ionospheric Doppler), then sub-sample refinement.
    """
    L = int(round(seg_s * fs))
    nseg = len(a) // L
    if nseg < 1:
        raise ValueError('overlap shorter than one segment')
    maxlag = int(math.ceil(maxlag_s * fs)) + 2
    nfft = 1 << int(math.ceil(math.log2(L + maxlag + 1)))
    ar = a[:nseg * L].reshape(nseg, L)
    br = b[:nseg * L].reshape(nseg, L)
    tr = (np.arange(nseg * L) / fs).reshape(nseg, L)
    A = np.fft.fft(ar, nfft, axis=1)
    ea = np.sum(np.abs(ar) ** 2, axis=1); eb = np.sum(np.abs(br) ** 2, axis=1)
    best = None
    for df in np.arange(-fmax, fmax + fstep / 2, fstep) if fmax > 0 else [0.0]:
        B = np.fft.fft(br * np.exp(-2j * np.pi * df * tr), nfft, axis=1)
        S = A * np.conj(B)
        acc = np.sum(np.abs(np.fft.ifft(S, axis=1)) ** 2, axis=0)
        sel = np.r_[acc[nfft - maxlag:], acc[:maxlag + 1]]      # lags -maxlag..maxlag
        k = int(np.argmax(sel))
        if best is None or sel[k] > best[0]:
            best = (sel[k], df, k - maxlag, S, sel)
    peak, df, lag, S, sel = best
    # sub-sample: evaluate the correlation on a fine lag grid directly from the cross-spectra
    fk = np.fft.fftfreq(nfft)
    tau = lag + np.linspace(-1.5, 1.5, 121)
    E = np.exp(2j * np.pi * np.outer(fk, tau))
    r = (S @ E) / nfft                                           # (nseg, ntau)
    fine = np.sum(np.abs(r) ** 2, axis=0)
    k = int(np.argmax(fine))
    if 0 < k < len(fine) - 1:
        y0, y1, y2 = fine[k - 1], fine[k], fine[k + 1]
        den = y0 - 2 * y1 + y2
        off = 0.5 * (y0 - y2) / den if den != 0 else 0.0
    else:
        off = 0.0
    tau_hat = tau[k] + off * (tau[1] - tau[0])
    rho = float(np.sum(np.abs(r[:, k])) / np.sum(np.sqrt(ea * eb)))
    # peak width and peak-to-sidelobe ratio on the integer-lag curve
    c = lag + maxlag
    hw = 1
    while c - hw > 0 and c + hw < len(sel) - 1 and max(sel[c - hw], sel[c + hw]) > 0.5 * sel[c]:
        hw += 1
    excl = max(3, 2 * hw)
    rest = np.r_[sel[:max(0, c - excl)], sel[c + excl + 1:]]
    # no sidelobes left (the peak fills the whole window): a carrier or steady tone, no timing in it
    psr = float(sel[c] / rest.max()) if len(rest) > 4 and rest.max() > 0 else 1.0
    # Window consistency (as in the KiwiSDR TDoA code and Meridian): the delay measured in each
    # segment on its own. A real shared signal gives the same delay window after window; noise
    # puts each window's peak somewhere random in the search range.
    per = np.abs(np.fft.ifft(S, axis=1)) ** 2
    per = np.concatenate([per[:, nfft - maxlag:], per[:, :maxlag + 1]], axis=1)
    lags_w = np.argmax(per, axis=1) - maxlag
    tol = max(2, int(round(0.25e-3 * fs)))
    agree = np.abs(lags_w - lag) <= tol
    spread = float(np.std(lags_w[agree]) / fs * 1e3) if agree.sum() > 1 else None
    # Each agreeing window's own delay to a fraction of a sample, then a robust spread (MAD) of those:
    # how far the overall delay can be trusted. Windows that wander (fading, a second path taking over)
    # give a wide spread and the pair counts less in the fit.
    sigma = None
    if agree.sum() >= 3:
        # parabola through each window's integer-lag peak and its neighbours (cheap; plenty to
        # measure how much the windows scatter)
        pw = per[agree]
        kk = np.argmax(pw, axis=1)
        sub = (kk - maxlag).astype(float)
        inner = (kk > 0) & (kk < pw.shape[1] - 1)
        rows = np.flatnonzero(inner)
        y0, y1, y2 = pw[rows, kk[rows] - 1], pw[rows, kk[rows]], pw[rows, kk[rows] + 1]
        den = y0 - 2 * y1 + y2
        sub[rows] += np.where(den != 0, 0.5 * (y0 - y2) / np.where(den != 0, den, 1), 0)
        mad = float(np.median(np.abs(sub - np.median(sub))))
        sigma = max(1.4826 * mad, 0.25) / fs / math.sqrt(len(sub))   # floor: a quarter sample per window
    return dict(tdoa_s=tau_hat / fs, rho=rho, psr=psr, df_hz=float(df),
                halfwidth_ms=1e3 * hw / fs, at_edge=abs(lag) >= maxlag - 2,
                agree=float(agree.mean()), nwin=int(nseg), spread_ms=spread,
                sigma_ms=1e3 * sigma if sigma is not None else None)


TIME_STATIONS_KHZ = (2500, 5000, 10000, 15000, 20000, 25000)     # WWV / WWVH (and BPM, others)
TICK_NB = 24000                                                  # profile bins per second (~42 us)


def tick_profile(e, grid, fs, tone_hz=1000.0, tick_ms=5.0, ngroups=5):
    """Second-tick timing for WWV-style time stations.

    A bare carrier has no timing in it, but WWV marks every second with a 5 ms burst of 1000 Hz (WWVH:
    1200 Hz) that starts exactly on the UTC second. Matched-filter the demodulated audio for that burst,
    then fold the output over one second on the GPS time grid: the ~30 ticks of a recording pile up into
    one sharp peak whose position is the tick's arrival time (mod 1 s). Seconds 0 (minute tone), 29 and
    59 (no tick) are left out. Returns (ngroups, TICK_NB) profiles, one per group of seconds, so the pair
    code can check the groups agree."""
    n = len(e)
    E = np.fft.fft(e)
    f = np.fft.fftfreq(n, 1 / fs)
    E[(f < tone_hz * 0.88) | (f > tone_hz * 1.12)] = 0          # analytic, band around the tick tone
    L = int(round(tick_ms * 1e-3 * fs))
    tpl = np.zeros(n, complex)
    tpl[:L] = np.exp(2j * np.pi * tone_hz * np.arange(L) / fs)
    m = np.abs(np.fft.ifft(E * np.conj(np.fft.fft(tpl)))) ** 2   # peaks where a tick starts
    utc = grid - 18.0                                            # GPS -> UTC seconds
    sec = np.floor(utc).astype(np.int64)
    keep = ~np.isin(sec % 60, (0, 29, 59)) & (np.abs(e) > 0)
    secs = np.unique(sec[keep])
    if len(secs) < 5:
        return None
    grp = np.searchsorted(secs, sec) * ngroups // len(secs)
    b = np.clip(((utc - sec) * TICK_NB).astype(np.int64), 0, TICK_NB - 1)
    prof = np.zeros((ngroups, TICK_NB))
    cnt = np.zeros((ngroups, TICK_NB))
    np.add.at(prof, (grp[keep].clip(0, ngroups - 1), b[keep]), m[keep])
    np.add.at(cnt, (grp[keep].clip(0, ngroups - 1), b[keep]), 1)
    return prof / np.maximum(cnt, 1)


def tick_arrival(prof):
    """Absolute arrival of the tick after the UTC second (s), and how far its peak stands out of the
    rest of the second (peak / median of everything more than 20 ms away)."""
    x = prof.sum(0)
    k = int(np.argmax(x))
    n = len(x)
    y0, y1, y2 = x[(k - 1) % n], x[k], x[(k + 1) % n]
    den = y0 - 2 * y1 + y2
    off = 0.5 * (y0 - y2) / den if den else 0.0
    t = ((k + off) / n) % 1.0
    if t > 0.5:
        t -= 1.0
    idx = (np.arange(n) - k) % n
    far = (idx > 0.02 * n) & (idx < n - 0.02 * n)
    return t, float(y1 / max(np.median(x[far]), 1e-30))


def tick_pair(pa, pb, maxlag_s):
    """Delay of a relative to b from two tick profiles (circular cross-correlation over one second)."""
    def xc(x, y):
        x = x - x.mean(); y = y - y.mean()
        c = np.real(np.fft.ifft(np.fft.fft(x) * np.conj(np.fft.fft(y))))
        return c / max(np.linalg.norm(x) * np.linalg.norm(y), 1e-30)
    ml = int(math.ceil(maxlag_s * TICK_NB)) + 2
    c = xc(pa.sum(0), pb.sum(0))
    sel = np.r_[c[-ml:], c[:ml + 1]]
    k = int(np.argmax(sel))
    off = 0.0
    if 0 < k < len(sel) - 1:
        y0, y1, y2 = sel[k - 1], sel[k], sel[k + 1]
        den = y0 - 2 * y1 + y2
        off = 0.5 * (y0 - y2) / den if den else 0.0
    lag = k - ml + off
    # A tick is 5 ms long, so the peak is a few ms wide; sharpness compares it with the rest of the
    # second (lags more than 20 ms away), where a real tick leaves nothing.
    lag_all = np.arange(TICK_NB); lag_all = np.where(lag_all > TICK_NB // 2, lag_all - TICK_NB, lag_all)
    far = np.abs(lag_all - (k - ml)) > 0.02 * TICK_NB
    psr = float(sel[k] / max(np.abs(c[far]).max(), 1e-9))
    hw = 1
    while k - hw > 0 and k + hw < len(sel) - 1 and max(sel[k - hw], sel[k + hw]) > 0.5 * sel[k]:
        hw += 1
    lags = []
    for g in range(pa.shape[0]):                                # each group of seconds on its own
        cg = xc(pa[g], pb[g]); sg = np.r_[cg[-ml:], cg[:ml + 1]]
        lags.append(int(np.argmax(sg)) - ml)
    lags = np.array(lags)
    agree = np.abs(lags - lag) <= 0.25e-3 * TICK_NB
    spread = float(np.std(lags[agree]) / TICK_NB * 1e3) if agree.sum() > 1 else None
    return dict(tdoa_s=lag / TICK_NB, rho=float(sel[k]), psr=psr, df_hz=0.0,
                halfwidth_ms=0.0, tick_width_ms=1e3 * hw / TICK_NB, at_edge=k in (0, len(sel) - 1),
                agree=float(agree.mean()), nwin=int(len(lags)), spread_ms=spread,
                sigma_ms=(spread / math.sqrt(agree.sum())) if spread else None)


# ----------------------------------------------------------------------------- solver

def _h(height, la, lo, lat, lon):
    """Reflection height for the path receiver (la, lo) -> (lat, lon): a fixed number, or, with live
    ionosonde data (ionosphere.Field), the measured hmF2 near the path's midpoint."""
    return height.midpoint_height(la, lo, lat, lon) if hasattr(height, 'midpoint_height') else height


def predicted_delays(rx_lat, rx_lon, lat, lon, model, height):
    return np.stack([path_km(ground_km(la, lo, lat, lon), model,
                             _h(height, la, lo, lat, lon) if model != 'ground' else 300.0) / C_KM_S
                     for la, lo in zip(rx_lat, rx_lon)])


def pair_weight(p):
    """Trust in a pair's delay, 0.1..1, from how sharply its correlation peak stands out (as the
    KiwiSDR TDoA code weights by peak height and GRGN by quality). A barely-there peak (psr ~1.5)
    counts about a tenth of a clear one (psr >= 5): such pairs are where a receiver hears a different
    path or mode, and they used to drag the whole fit. With --weights chunk, set_chunk_weights() has
    stored a weight from the spread of the per-window delays instead."""
    if 'w' in p:
        return p['w']
    return float(np.clip((min(p.get('psr', 5.0), 50.0) - 1.0) / 4.0, 0.1, 1.0))


def tdoa_m(p, model):
    """A pair's measured delay, minus the reference-transmitter correction for this model (if any)."""
    return p['tdoa_s'] - p.get('corr', {}).get(model, 0.0)


def reference_biases(rrx, rallp, site, models, height):
    """Per-receiver delay offsets measured on a transmitter at a known site.

    For every accepted pair of the reference recording, measured minus predicted delay is b_i - b_j.
    Least squares (weighted, with the offsets summing to zero) gives one offset per receiver: what the
    model gets wrong on that receiver's path (ionospheric height, tilt, extra hop) plus any timing
    error. Only receivers linked by accepted pairs get an offset. Returns {model: ({name: s}, rms_s)}."""
    ok = [p for p in rallp if p['ok']]
    if len(ok) < 2:
        return {}
    # largest connected group of receivers
    adj = {}
    for p in ok:
        adj.setdefault(p['i'], set()).add(p['j']); adj.setdefault(p['j'], set()).add(p['i'])
    seen, best = set(), set()
    for n in adj:
        if n in seen:
            continue
        comp, todo = set(), [n]
        while todo:
            k = todo.pop()
            if k not in comp:
                comp.add(k); todo.extend(adj[k] - comp)
        seen |= comp
        if len(comp) > len(best):
            best = comp
    if len(best) < 3:
        return {}
    idx = sorted(best)
    col = {k: c for c, k in enumerate(idx)}
    ok = [p for p in ok if p['i'] in col and p['j'] in col]
    lat = np.array([rrx[k]['lat'] for k in idx]); lon = np.array([rrx[k]['lon'] for k in idx])
    out = {}
    for m in models:
        d = predicted_delays(lat, lon, np.array(site[0]), np.array(site[1]), m, height)
        A = np.zeros((len(ok) + 1, len(idx))); y = np.zeros(len(ok) + 1); w = np.ones(len(ok) + 1)
        for r, p in enumerate(ok):
            A[r, col[p['i']]], A[r, col[p['j']]] = 1.0, -1.0
            y[r] = p['tdoa_s'] - (d[col[p['i']]] - d[col[p['j']]])
            w[r] = math.sqrt(pair_weight(p))
        A[-1, :] = 1.0; w[-1] = 10.0                       # offsets sum to zero
        b = np.linalg.lstsq(A * w[:, None], y * w, rcond=None)[0]
        rms = float(np.sqrt(np.mean((A[:-1] @ b - y[:-1]) ** 2)))
        out[m] = ({rrx[k]['name']: float(b[col[k]]) for k in idx}, rms)
    return out


def set_chunk_weights(pairs, floor_ms):
    """Inverse-variance weights from each pair's per-window delay spread plus a floor for what the
    windows can't show (ionospheric path error common to the whole recording). Normalised to mean 1 so
    costs stay on the same scale as with uniform weights. Pairs without a spread get the median weight."""
    iv = [1.0 / (floor_ms ** 2 + p['sigma_ms'] ** 2) if p.get('sigma_ms') is not None else None for p in pairs]
    known = [v for v in iv if v is not None]
    if not known:
        return
    med = float(np.median(known))
    iv = [med if v is None else v for v in iv]
    mean = float(np.mean(iv))
    for p, v in zip(pairs, iv):
        p['w'] = v / mean


# Time stations send each tick exactly on the UTC second, so a receiver's tick arrival is its absolute
# path delay plus a fixed extra delay: the KiwiSDR's own processing plus what the path model leaves out.
# Measured on live WWV runs (15 MHz and 10 MHz, 16 Dec 2026, receivers 1000-2550 km away), averaged over
# the receivers: ground model 1.69 / 1.77 ms, sky model (300 km) 1.18 / 1.23 ms.
TOA_EXTRA_MS = {'ground': 1.73, 'sky': 1.21, 'mixed': 1.21}


def bias_matrix(pairs, n, sigma_s, bias_s):
    """Per-receiver path errors, marginalised. Each receiver i gets an unknown extra delay b_i (wrong
    reflection height, tilt, an extra hop, a late clock) with prior spread bias_s; a pair measures
    b_i - b_j on top of the geometry. Minimising over the b_i in closed form leaves a fixed quadratic
    form: cost = r' M r / sigma^2, r = measured - predicted pair delays. So a receiver whose pairs are
    all off by the same amount costs less than the same error spread over unrelated pairs."""
    w = np.array([pair_weight(p) for p in pairs])
    A = np.zeros((len(pairs), n))
    for k, p in enumerate(pairs):
        A[k, p['i']] += 1; A[k, p['j']] -= 1
    W = np.diag(w)
    G = A.T @ W @ A + (sigma_s / bias_s) ** 2 * np.eye(n)
    return W - W @ A @ np.linalg.solve(G, A.T @ W)


def cost_map(pairs, rx_lat, rx_lon, lat, lon, sigma_s, model, height, toa=None, bias_s=0.0):
    d = predicted_delays(rx_lat, rx_lon, lat, lon, model, height)
    if bias_s > 0:
        r = np.stack([tdoa_m(p, model) - (d[p['i']] - d[p['j']]) for p in pairs]) / sigma_s
        M = bias_matrix(pairs, len(d), sigma_s, bias_s)
        cost = np.einsum('p...,pq,q...->...', r, M, r)
    else:
        cost = np.zeros(np.broadcast(lat, lon).shape)
        for p in pairs:
            cost += pair_weight(p) * ((tdoa_m(p, model) - (d[p['i']] - d[p['j']])) / sigma_s) ** 2
    used = {p['i'] for p in pairs} | {p['j'] for p in pairs}
    cost = cost * (len(used) - 1) / len(pairs)  # all-pairs are redundant; scale to N-1 dof
    if toa:
        # Pairs only fix delay differences. The absolute tick arrivals add the one thing they lack:
        # how far the transmitter is overall. Their mean, less the known extra delay, must match the
        # mean predicted path delay. The spread around that mean is already in the pairs.
        ks = [k for k in toa['t'] if k in used]
        if len(ks) >= 2:
            resid = np.mean([toa['t'][k] - d[k] for k in ks], axis=0) - toa['extra'][model]
            cost = cost + (resid / toa['sigma']) ** 2
    return cost


def solve(args):
    from scipy.optimize import minimize
    d = args.dir
    wavs = sorted(glob.glob(os.path.join(d, '*.wav')))
    pos = read_station_positions(d)
    exclude = [x.strip() for x in args.exclude.split(',') if x.strip()] if args.exclude else []
    rx = []
    for w in wavs:
        name = re.sub(r'^rx_(?=rx_)', '', os.path.splitext(os.path.basename(w))[0])
        if any(x in name for x in exclude):
            continue
        if name not in pos:
            print('! %s: no position (missing %s.txt / receivers.json entry), skipped' % (name, name))
            continue
        try:
            z, blocks = read_kiwi_wav(w)
            tm = Timing(blocks, len(z), name)
        except Exception as e:
            print('! %s: %s, skipped' % (name, e)); continue
        if np.mean(np.abs(z)) == 0:
            print('! %s: all-zero samples, skipped' % name); continue
        rx.append(dict(name=name, z=z.astype(np.complex128), tm=tm, lat=pos[name][0], lon=pos[name][1],
                       errs=tm.end_errors(len(z), gps_sow(os.path.getmtime(w)))))
    # GPS time jumps: the file's last stamp must match the PC clock at the time the file was
    # written (to within network latency). Skipped if no file passes (e.g. copied files).
    if args.clock_tol > 0:
        if any(abs(e) <= args.clock_tol for r in rx for e in r['errs']):
            rx = [r for r in rx if r['tm'].keep_runs([abs(e) <= args.clock_tol for e in r['errs']],
                                                    'time stamps disagree with the PC clock')
                  or print('! %s: time stamps disagree with the PC clock by %s s, skipped'
                           % (r['name'], ', '.join('%.0f' % e for e in r['errs'])))]
        else:
            print('! no file agrees with the PC clock (copied files? wrong PC time?): clock check off')
    for r in rx:
        tm = r['tm']
        print('  %-36s %8.3f,%9.3f  fs=%.3f Hz  %.1f s  stamp fit %.2f us %s' % (
            r['name'], r['lat'], r['lon'], tm.fs, tm.t_end - tm.t_start, tm.resid_us,
            ('[' + '; '.join(tm.warnings) + ']') if tm.warnings else ''))
    if len(rx) < 3:
        sys.exit('need at least 3 usable receivers (have %d)' % len(rx))

    args.bw_used = 4800.0
    freq_khz = None
    rj = os.path.join(args.dir, 'run.json')
    if os.path.exists(rj):
        try:
            meta = json.load(open(rj))
            args.bw_used = max(500.0, meta.get('bw_hz', 10000) / 2 - 200)
            freq_khz = meta.get('freq_khz')
        except Exception:
            pass
    # live ionosonde heights for the skywave model (snapshot saved with the recording)
    H = args.height
    if getattr(args, 'iono', 'record') != 'off':
        try:
            import ionosphere
            rec_utc = None
            if os.path.exists(rj):
                rec_utc = json.load(open(rj)).get('recorded_utc')
            if rec_utc is None and wavs:
                rec_utc = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(os.path.getmtime(wavs[0])))
            fld = ionosphere.for_run(args.dir, rec_utc, args.iono, args.height)
            if fld is not None:
                H = fld
        except Exception as e:
            print('ionosonde heights unavailable (%s): fixed %g km' % (e, args.height))
    args.H = H
    if not isinstance(args.ticks, bool):
        args.ticks = args.ticks == 'on' or (args.ticks == 'auto' and freq_khz is not None
                                            and any(abs(float(freq_khz) - f) < 1.0 for f in TIME_STATIONS_KHZ))
    if args.ticks:
        print('time station frequency: timing each receiver on the %.0f Hz second ticks' % args.tick_hz)
    # A receiver that dropped out early would shrink the common window for everyone: leave it out
    # when it covers less than 60 % of what the others share.
    while len(rx) > 3:
        span = lambda rr: min(r['tm'].t_end for r in rr) - max(r['tm'].t_start for r in rr)
        full = span(rx)
        best_k, best_span = None, full
        for k in range(len(rx)):
            sp = span(rx[:k] + rx[k + 1:])
            if sp > best_span:
                best_k, best_span = k, sp
        if best_k is None or full >= 0.6 * best_span:
            break
        print('left out %s: its recording covers only %.1f s of the %.1f s the others share' % (
            rx[best_k]['name'], max(0.0, full), best_span))
        rx.pop(best_k)
    t0 = max(r['tm'].t_start for r in rx) + args.skip
    t1 = min(r['tm'].t_end for r in rx) - 0.1
    fs = float(min(r['tm'].fs for r in rx))     # Kiwis run at ~12 kHz or ~20.25 kHz IQ
    if t1 - t0 < args.seg:
        sys.exit('recordings overlap for only %.1f s' % (t1 - t0))
    grid = t0 + np.arange(int((t1 - t0) * fs)) / fs
    print('common window %.1f s at %.3f Hz' % (t1 - t0, fs))
    for r in rx:
        z = r['z']
        if r['tm'].fs > fs * 1.01:              # anti-alias before resampling to the lower rate
            Z = np.fft.fft(z)
            Z[np.abs(np.fft.fftfreq(len(z), 1 / r['tm'].fs)) > 0.45 * fs] = 0
            z = np.fft.ifft(Z)
        y, valid = sinc_resample(z, r['tm'].index_of(grid))
        y[~valid] = 0
        Y = np.fft.fft(y)
        fk = np.fft.fftfreq(len(y), 1 / fs)
        # The carrier: the strongest line within 500 Hz of the tuned frequency (the dial may be off
        # a little). Looking across the whole passband would lock onto whichever station next door is
        # strongest, and then the fix is that station's, not the one tuned in.
        P = np.abs(Y) ** 2
        near = np.abs(fk) < 500
        carrier = float(fk[near][int(np.argmax(P[near]))])
        r['carrier_hz'] = carrier
        if args.lp:                       # keep only the part of the passband the signal occupies
            Y[np.abs(fk - carrier) > args.lp] = 0
        # envelope (= the demodulated AM audio): immune to carrier phase, frequency offsets and
        # multipath phase, keeps sharp modulation edges such as time-signal ticks
        e = np.abs(np.fft.ifft(Y))
        e[~valid] = 0
        E = np.fft.fft(e)
        ef = np.abs(np.fft.fftfreq(len(e), 1 / fs))
        E[ef < 3] = 0                     # mean level and slow fading
        e = np.real(np.fft.ifft(E))
        e[~valid] = 0
        if args.notch > 0:
            Y[np.abs(fk - carrier) < args.notch] = 0
            Y[np.abs(fk) < args.notch] = 0
        # whitened: steady tones (carrier, time-station tones, subcarriers, heterodynes) removed and
        # the remaining spectrum flattened, so short events (ticks, keying, speech) carry the timing
        r['w'] = whiten(Y, fk, fs, args.bw_used)
        y = np.fft.ifft(Y)
        y[~valid] = 0
        y /= max(np.sqrt(np.mean(np.abs(y[valid]) ** 2)), 1e-12)
        e /= max(np.sqrt(np.mean(e[valid] ** 2)), 1e-12)
        r['y'] = y
        if os.environ.get('KTDOA_DUMP'):
            np.savez(os.path.join(os.environ['KTDOA_DUMP'], r['name'] + '.npz'), y=y, e=e, fs=fs)
        r['e'] = e.astype(complex)
        if args.ticks:
            r['tick'] = tick_profile(e, grid, fs, args.tick_hz)
            if r['tick'] is None:
                r['dead'] = True
            else:
                r['tick_abs_s'], r['tick_q'] = tick_arrival(r['tick'])
                print('  tick %-34s arrives %8.3f ms after the UTC second (peak %.0fx)' % (r['name'], 1e3 * r['tick_abs_s'], r['tick_q']))
        w = r['w']; w[~valid] = 0
        r['w'] = w / max(np.sqrt(np.mean(np.abs(w[valid]) ** 2)), 1e-12)
        if np.sqrt(np.mean(np.abs(z) ** 2)) < 1e-9 or not np.any(valid):
            r['dead'] = True

    allp, P = [], {}
    npairs, kpair = len(rx) * (len(rx) - 1) // 2, 0
    for i in range(len(rx)):
        for j in range(i + 1, len(rx)):
            kpair += 1
            print('comparing receivers %d/%d' % (kpair, npairs), flush=True)
            base = ground_km(rx[i]['lat'], rx[i]['lon'], rx[j]['lat'], rx[j]['lon'])
            maxlag = max(base, float(path_km(base, 'sky', args.height))) / C_KM_S + args.margin_ms / 1e3
            # Accept on a clear peak, or on windows that keep agreeing: at least half of >= 5 windows
            # within 0.25 ms of the overall delay. By chance that's essentially impossible, so it lets
            # weak but real signals through and keeps chance peaks out.
            def good(r):
                if r['at_edge'] or r['halfwidth_ms'] > args.max_width_ms or r['rho'] < args.min_rho:
                    return False
                consistent = r['nwin'] >= 5 and r['agree'] >= args.min_agree and r['psr'] >= args.min_psr_rescue
                if r['nwin'] >= 5 and r['agree'] < 0.2:
                    return False                      # sharp-looking peak, but windows disagree
                return r['psr'] >= args.min_psr or consistent
            # auto: cheapest first (envelope: no frequency search), escalate only when it isn't clearly good
            tries = []
            order = {'auto': ['env', 'iq', 'wht'], 'iqfirst': ['iq', 'env', 'wht'],
                     'iq': ['iq'], 'env': ['env'], 'wht': ['wht']}[args.corr]
            if args.ticks:
                order = ['tick']
            for m in order:
                if m == 'tick':
                    if rx[i].get('tick') is None or rx[j].get('tick') is None:
                        tries.append((m, dict(tdoa_s=0.0, rho=0.0, psr=1.0, df_hz=0.0, halfwidth_ms=99, at_edge=True,
                                              agree=0.0, nwin=0, spread_ms=None, sigma_ms=None)))
                    else:
                        tries.append((m, tick_pair(rx[i]['tick'], rx[j]['tick'], maxlag)))
                    continue
                sig, fm = {'iq': ('y', args.fmax), 'env': ('e', 0), 'wht': ('w', args.fmax)}[m]
                tries.append((m, correlate_pair(rx[i][sig], rx[j][sig], fs, maxlag, args.seg, fm)))
                if good(tries[-1][1]) and tries[-1][1]['psr'] >= 2 * args.min_psr:
                    break
            # prefer a valid result; among valid ones (or none), the sharper peak
            method, res = max(tries, key=lambda t: (good(t[1]), round(t[1]['agree'], 1), min(t[1]['psr'], 50) * t[1]['rho']))
            if len(tries) > 1:
                res['other'] = {m: dict(rho=round(r['rho'], 3), psr=round(min(r['psr'], 99), 2),
                                        tdoa_ms=round(1e3 * r['tdoa_s'], 3)) for m, r in tries}
            ok = good(res) and not rx[i].get('dead') and not rx[j].get('dead')
            res.update(i=i, j=j, ok=ok, why='', a=rx[i]['name'], b=rx[j]['name'], method=method)
            allp.append(res)
            P[i, j] = res

    # Triangle check. For three receivers the delays must add up: t_ij + t_jk = t_ik. A pair whose peak
    # was too weak to pass on its own is kept when it closes a triangle with accepted pairs to within
    # --closure-ms: a chance peak almost never lands that precisely.
    tol = args.closure_ms / 1e3
    weak = lambda p: not p['at_edge'] and p['rho'] >= args.min_rho and p['psr'] >= args.min_psr_rescue
    changed = True
    while changed:
        changed = False
        n = len(rx)
        for i in range(n):
            for j in range(i + 1, n):
                for k in range(j + 1, n):
                    tri = [P[i, j], P[j, k], P[i, k]]
                    closure = tri[0]['tdoa_s'] + tri[1]['tdoa_s'] - tri[2]['tdoa_s']
                    if abs(closure) > tol or not all(p['ok'] or weak(p) for p in tri):
                        continue
                    if sum(p['ok'] for p in tri) >= 1:
                        for p in tri:
                            if not p['ok']:
                                p['ok'], p['why'], changed = True, ' (triangle %.3f ms)' % (1e3 * closure), True

    print('\npair                                                                 tdoa_ms    rho   psr  agree   df_Hz  how  ok')
    for res in allp:
        print('%-32s - %-32s %9.3f %6.3f %5.2f %4.0f%% %+6.2f  %-3s  %s' % (
            res['a'][:32], res['b'][:32], 1e3 * res['tdoa_s'], res['rho'], res['psr'], 100 * res.get('agree', 0),
            res['df_hz'], res.get('method', 'iq'), ('yes' + res['why']) if res['ok'] else 'no' + (' (edge)' if res['at_edge'] else '')))
    pairs = [p for p in allp if p['ok']]
    if args.weights == 'chunk':
        set_chunk_weights(pairs, args.floor_ms)
    if getattr(args, 'measure_only', False):
        return rx, allp

    models = ['ground', 'sky', 'mixed'] if args.model == 'auto' else [args.model]
    calib = None
    if args.ref:
        import copy
        ra = copy.copy(args)
        ra.dir, ra.ref, ra.measure_only, ra.truth = args.ref, None, True, None
        print('\n--- reference recording %s' % args.ref)
        site = tuple(float(x) for x in args.ref_site.split(','))
        try:
            rrx, rallp = solve(ra)
            calib = reference_biases(rrx, rallp, site, models, args.H)
        except SystemExit as e:
            print('! reference recording unusable: %s' % e)
            calib = {}
        if calib and min(v[1] for v in calib.values()) * 1e3 > args.ref_max_rms:
            print('! reference does not fit its own known site (%.2f ms rms > %.2f ms): its delays are unreliable '
                  '(a receiver hearing another path or station), so it is not used' % (
                      1e3 * min(v[1] for v in calib.values()), args.ref_max_rms))
            calib = {}
        if not calib:
            print('! reference: no usable offsets; solving without calibration')
        else:
            print('--- reference offsets per receiver (ms; + = signal arrives later than the model says)')
            names = sorted(next(iter(calib.values()))[0])
            for n in names:
                print('  %-36s %s' % (n, '  '.join('%s %+.3f' % (m, 1e3 * calib[m][0][n]) for m in models)))
            print('  fit of the reference itself: ' + ', '.join('%s %.3f ms rms' % (m, 1e3 * calib[m][1]) for m in models))
            covered = set(names)
            for p in allp:
                if p['a'] in covered and p['b'] in covered:
                    p['corr'] = {m: calib[m][0][p['a']] - calib[m][0][p['b']] for m in models}
            unc = [p for p in pairs if 'corr' not in p]
            ncov = len({q['i'] for q in pairs if 'corr' in q} | {q['j'] for q in pairs if 'corr' in q})
            if unc and ncov >= 4:
                for p in unc:
                    p['ok'], p['why'] = False, ' (not in reference)'
                pairs = [p for p in pairs if 'corr' in p]
                print('  left out %d pair(s) with a receiver the reference could not calibrate' % len(unc))
            elif unc:
                # mixing corrected and uncorrected delays does more harm than good: don't calibrate
                print('! reference covers only %d of the receivers: not enough to calibrate, solving without it' % ncov)
                for p in allp:
                    p.pop('corr', None)
                calib = {}

    # receivers that share nothing with anyone probably aren't hearing the signal
    deaf = [r['name'] for k, r in enumerate(rx)
            if max(p['rho'] for p in allp if k in (p['i'], p['j'])) < args.min_rho * 1.5]
    if deaf:
        print('\nno common signal with any other receiver (probably not hearing it): ' + ', '.join(deaf))
    used = {p['i'] for p in pairs} | {p['j'] for p in pairs}
    # Cross-check: at least one triangle of accepted pairs must close (t_ij + t_jk = t_ik). Without one,
    # nothing tests the delays: any 3 delays from a "star" of pairs fit some point perfectly.
    okp = {(p['i'], p['j']): p for p in pairs}
    closes = []
    for (i, j), pij in okp.items():
        for k in range(j + 1, len(rx)):
            if (j, k) in okp and (i, k) in okp:
                closes.append(abs(pij['tdoa_s'] + okp[j, k]['tdoa_s'] - okp[i, k]['tdoa_s']) * 1e3)
    if len(pairs) >= 2 and len(used) >= 3 and not any(c <= args.check_ms for c in closes):
        print('\nNO CROSS-CHECK: the accepted pairs form no triangle that closes within %.2f ms%s, so the '
              'delays cannot be verified.' % (args.check_ms, (' (best %.2f ms)' % min(closes)) if closes else ''))
        sys.exit('\nnot enough receivers agree to verify a position (%d pairs between %d receivers). Try a '
                 'stronger signal, another time, or more receivers.' % (len(pairs), len(used)))
    if len(pairs) < 2 or len(used) < 3:
        if max(p['rho'] for p in allp) < 2 * args.min_rho:
            print('\nNO SHARED SIGNAL: the receivers recorded the carrier, but no modulation common to two of '
                  'them stood out from the noise, so there is nothing to line up. Typical for a carrier-only '
                  'or very weak signal, or a frequency shared by several stations (10 MHz: WWV, WWVH, BPM...).')
        sys.exit('\nnot enough good correlations (%d pairs between %d receivers; need 3 receivers). Listen on '
                 'each receiver first and keep the ones that clearly hear the station, add receivers, or '
                 'record longer.' % (len(pairs), len(used)))

    rlat = np.array([r['lat'] for r in rx]); rlon = np.array([r['lon'] for r in rx])
    sigma = args.sigma_ms / 1e3
    lats = np.arange(-90, 90 + 1e-9, args.grid); lons = np.arange(-180, 180 + 1e-9, args.grid)
    LON, LAT = np.meshgrid(lons, lats)

    toa = None
    if args.ticks and args.toa != 'off':
        extra = dict(TOA_EXTRA_MS)
        try:                                     # firmed up from logged runs on known sites, once there are enough
            import knownlog
            logged = knownlog.extra_delay_ms()
            if logged:
                extra = {m: logged[m] for m in ('ground', 'sky', 'mixed')}
                print('extra receiver delay from %d logged time-station runs' % logged['runs'])
        except Exception:
            pass
        if args.toa_extra_ms:
            g, sk = [float(x) for x in args.toa_extra_ms.split(',')]
            extra = {'ground': g, 'sky': sk, 'mixed': sk}
        t = {k: r['tick_abs_s'] for k, r in enumerate(rx) if r.get('tick_abs_s') is not None and r.get('tick_q', 0) >= 20}
        if len(t) >= 2:
            toa = dict(t=t, extra={m: v / 1e3 for m, v in extra.items()}, sigma=args.toa_sigma_ms / 1e3)
            print('absolute range: using the tick arrival times of %d receivers (extra delay %.2f ms ground, '
                  '%.2f ms sky, +/- %.2f ms)' % (len(t), extra['ground'], extra['sky'], args.toa_sigma_ms))

    within = None
    if args.within:
        wl, wn, wr = [float(x) for x in args.within.split(',')]
        within = lambda la, lo: ground_km(wl, wn, la, lo) <= wr

    def locate(model):
        cost = cost_map(pairs, rlat, rlon, LAT, LON, sigma, model, args.H, toa, args.rx_bias_ms / 1e3)
        if within:
            cost = np.where(within(LAT, LON), cost, 1e6)
        # local minima of the grid (lower than all 8 neighbours, longitude wraps), then refined
        pad = np.pad(cost, ((1, 1), (0, 0)), mode='edge')
        pad = np.concatenate([pad[:, -2:-1], pad, pad[:, 1:2]], axis=1)
        is_min = np.ones(cost.shape, bool)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy or dx:
                    is_min &= cost <= pad[1 + dy:1 + dy + cost.shape[0], 1 + dx:1 + dx + cost.shape[1]]
        mins = np.flatnonzero(is_min)
        mins = mins[np.argsort(cost.flat[mins])][:10]
        def f(x):
            c = float(cost_map(pairs, rlat, rlon, np.array(x[0]), np.array(x[1]), sigma, model, args.H, toa, args.rx_bias_ms / 1e3))
            return c if within is None or within(x[0], x[1]) else c + 1e6
        cands = []
        for k in mins:
            m = minimize(f, [LAT.flat[k], LON.flat[k]], method='Nelder-Mead',
                         options=dict(xatol=1e-4, fatol=1e-6, maxiter=2000))
            lat_b, lon_b = normalize_latlon(m.x[0], m.x[1])
            if all(ground_km(lat_b, lon_b, c[0], c[1]) > 300 for c in cands):
                cands.append((lat_b, lon_b, f([lat_b, lon_b])))
        cands.sort(key=lambda c: c[2])
        # Ties (typical with 3 receivers: a mirror image) go to the candidate nearest the receivers that
        # heard the signal: receivers that all hear a station clearly are usually within its skywave range.
        # Mirror images far from every receiver are the classic TDoA failure: rank candidates by cost
        # plus a soft prior that grows once the mean distance to the receivers passes 5000 km.
        mean_km = lambda c: float(np.mean([ground_km(c[0], c[1], rlat[k], rlon[k]) for k in used]))
        prior = lambda c: max(0.0, (mean_km(c) - 5000.0) / 1500.0) ** 2
        cands.sort(key=lambda c: (c[2] + prior(c), mean_km(c)))
        return cost, cands[:3]

    def far_km(c):
        return float(np.mean([ground_km(c[0], c[1], rlat[k], rlon[k]) for k in used]))

    def score(c):
        # what the candidate ranking uses: misfit plus the far-from-every-receiver penalty
        return c[2] + max(0.0, (far_km(c) - 5000.0) / 1500.0) ** 2

    def fit_all(quiet=False):
        results = {m: locate(m) for m in models}
        if len(models) > 1 and not quiet:
            print()
            for m in models:
                c = results[m][1][0]
                print('model %-6s -> %.3f, %.3f  cost %.2f' % (m, c[0], c[1], c[2]))
        # simplest model that fits: a later (more complex) one only when it fits clearly better
        model = models[0]
        for m in models[1:]:
            if results[m][1] and results[m][1][0][2] < results[model][1][0][2] - 1:
                model = m
        cost, cands = results[model]
        return model, cost, [c for c in cands if c[2] < 1e5]

    model, cost, cands = fit_all()
    best = cands[0]

    # Bad receivers. A receiver that consistently hears a different path (a longer hop, the long way
    # round, a skip-zone scatter) is late or early on all its pairs by the same amount. Its delays still
    # add up around every triangle, so the pair checks pass it; only the position fit shows it. While
    # the fit is very poor, or lands far from every receiver, try leaving out each receiver in turn and keep
    # the result if it is clearly better. At least 3 receivers stay.
    while (score(best) > 40 or far_km(best) > 5000) and len(used) >= 4:
        keep = (pairs, used)
        trials = []
        for k in sorted(used):
            trial = [p for p in keep[0] if k not in (p['i'], p['j'])]
            t_used = {p['i'] for p in trial} | {p['j'] for p in trial}
            if len(trial) < 3 or len(t_used) < 3:
                continue
            pairs, used = trial, t_used
            t_model, t_cost, t_cands = fit_all(quiet=True)
            if t_cands:
                trials.append((score(t_cands[0]), k, trial, t_used, t_model, t_cost, t_cands))
            pairs, used = keep
        if not trials:
            break
        trials.sort(key=lambda t: t[0])
        t_score, k, trial, t_used, t_model, t_cost, t_cands = trials[0]
        if not (t_score < score(best) / 3 and t_score < 10):
            break
        print('left out %s: without it the fit improves from %.1f to %.1f (it is likely hearing a different '
              'path)' % (rx[k]['name'], score(best), t_score))
        for p in keep[0]:
            if k in (p['i'], p['j']):
                p['ok'], p['why'] = False, ' (receiver left out)'
        pairs, used, model, cost, cands = trial, t_used, t_model, t_cost, t_cands
        best = cands[0]
    d_best = predicted_delays(rlat, rlon, np.array(best[0]), np.array(best[1]), model, args.H)

    # Outliers. One bad pair (a chance peak, a receiver hearing a different station or path) can drag the
    # whole fit. While the fit is poor, drop the accepted pair that disagrees most and solve again, as
    # long as 3 receivers and 3 pairs remain and the fit improves.
    dropped = 0
    while best[2] > 10 and dropped < max(1, len(pairs) // 3):
        res_ms = [abs(1e3 * (tdoa_m(p, model) - (d_best[p['i']] - d_best[p['j']]))) * math.sqrt(pair_weight(p)) for p in pairs]
        k = int(np.argmax(res_ms))
        if res_ms[k] < 3 * args.sigma_ms:
            break
        trial = pairs[:k] + pairs[k + 1:]
        t_used = {p['i'] for p in trial} | {p['j'] for p in trial}
        if len(trial) < 3 or len(t_used) < 3:
            break
        keep_pairs, keep_used = pairs, used
        pairs, used = trial, t_used
        t_cost, t_cands = locate(model)
        t_cands = [c for c in t_cands if c[2] < 1e5]
        if not t_cands or t_cands[0][2] > best[2] - 3:
            pairs, used = keep_pairs, keep_used
            break
        bad = keep_pairs[k]
        bad['ok'], bad['why'] = False, ' (outlier %.2f ms)' % res_ms[k]
        print('dropped outlier pair %s - %s (off by %.2f ms): cost %.1f -> %.1f' % (
            bad['a'], bad['b'], res_ms[k], best[2], t_cands[0][2]))
        cost, cands, best = t_cost, t_cands, t_cands[0]
        d_best = predicted_delays(rlat, rlon, np.array(best[0]), np.array(best[1]), model, args.H)
        dropped += 1
    for p in allp:
        p['resid_ms'] = 1e3 * (tdoa_m(p, model) - (d_best[p['i']] - d_best[p['j']]))
    rms = math.sqrt(np.mean([p['resid_ms'] ** 2 for p in pairs]))
    print('\nbest estimate  %.3f, %.3f   (model %s, rms residual %.3f ms, cost %.2f)' % (
        best[0], best[1], model, rms, best[2]))
    for c in cands[1:]:
        print('alternative    %.3f, %.3f   (cost %.2f)%s' % (c[0], c[1], c[2],
              '  <- nearly as good: ambiguous geometry' if c[2] - best[2] < 4 else ''))
    if best[2] > 10:
        print('! poor fit (cost %.1f): bad pairs, mixed ground/sky-wave paths, or wrong positions. '
              'Check the pair table; try --exclude or --sigma-ms.' % best[2])

    like = np.exp(-(cost - cost.min()) / 2)
    out = dict(best=dict(lat=best[0], lon=best[1], cost=best[2]),
               candidates=[dict(lat=c[0], lon=c[1], cost=c[2]) for c in cands],
               rms_residual_ms=rms, model=model, height_km=args.height, iono_stations=getattr(args.H, 'n', 0), sigma_ms=args.sigma_ms,
               receivers=[dict(name=r['name'], lat=r['lat'], lon=r['lon'], fs=r['tm'].fs,
                               warnings=r['tm'].warnings,
                               tick_abs_ms=(1e3 * r['tick_abs_s'] if r.get('tick_abs_s') is not None else None),
                               tick_q=r.get('tick_q')) for r in rx],
               pairs=[{k: v for k, v in p.items()} for p in allp])
    if calib:
        out['calibration'] = dict(ref=args.ref, site=args.ref_site, model=model,
                                  offsets_ms={n: 1e3 * v for n, v in calib[model][0].items()},
                                  ref_rms_ms=1e3 * calib[model][1])
    if args.truth:
        tl, tn = [float(x) for x in args.truth.split(',')]
        err = float(ground_km(tl, tn, best[0], best[1]))
        out['truth'] = dict(lat=tl, lon=tn, error_km=err)
        print('true position  %.3f, %.3f   -> error %.1f km' % (tl, tn, err))
    with open(os.path.join(d, 'result.json'), 'w') as f:
        json.dump(json_clean(out), f, indent=1, allow_nan=False)   # browsers reject NaN/Infinity
    write_png(os.path.join(d, 'heatmap.png'), lons, lats, like, rx, best, out.get('truth'))
    write_html(os.path.join(d, 'map.html'), lons, lats, like, rx, cands, out.get('truth'), pairs)
    print('wrote %s, heatmap.png, map.html' % os.path.join(d, 'result.json'))


def write_png(path, lons, lats, like, rx, best, truth):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(12, 6.5))
    ax.imshow(like, origin='lower', extent=[lons[0], lons[-1], lats[0], lats[-1]],
              cmap='magma', aspect='auto', vmin=0, vmax=1)
    ax.plot([r['lon'] for r in rx], [r['lat'] for r in rx], 'c^', ms=8, label='receivers')
    for r in rx:
        ax.annotate(r['name'][3:18], (r['lon'], r['lat']), color='c', fontsize=7,
                    xytext=(3, 3), textcoords='offset points')
    ax.plot(best[1], best[0], 'w+', ms=16, mew=2, label='best estimate')
    if truth:
        ax.plot(truth['lon'], truth['lat'], 'gx', ms=12, mew=2, label='truth')
    # zoom to receivers + the >1% likelihood region
    yy, xx = np.nonzero(like > 0.01)
    xs = np.r_[lons[xx], [r['lon'] for r in rx], best[1]]
    ys = np.r_[lats[yy], [r['lat'] for r in rx], best[0]]
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    padx, pady = max(3, 0.1 * (x1 - x0)), max(3, 0.1 * (y1 - y0))
    ax.set_xlim(max(-180, x0 - padx), min(180, x1 + padx))
    ax.set_ylim(max(-90, y0 - pady), min(90, y1 + pady))
    ax.set_xlabel('longitude'); ax.set_ylabel('latitude'); ax.legend(loc='lower left')
    ax.set_title('TDoA likelihood (relative)')
    fig.tight_layout(); fig.savefig(path, dpi=110); plt.close(fig)


def write_html(path, lons, lats, like, rx, cands, truth, pairs):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    levels = [0.01, 0.1, 0.5]
    cs = plt.contour(lons, lats, like, levels=levels)
    feats = []
    for lev, segs in zip(levels, cs.allsegs):
        for s in segs:
            if len(s) >= 3:
                feats.append(dict(type='Feature', properties=dict(level=lev),
                                  geometry=dict(type='Polygon',
                                                coordinates=[[[float(x), float(y)] for x, y in s]])))
    plt.close('all')
    with open(os.path.join(os.path.dirname(path), 'contours.geojson'), 'w') as f:
        json.dump(dict(type='FeatureCollection', features=feats), f)
    data = dict(contours=dict(type='FeatureCollection', features=feats),
                rx=[dict(name=r['name'], lat=r['lat'], lon=r['lon']) for r in rx],
                cands=[dict(lat=c[0], lon=c[1], cost=c[2]) for c in cands], truth=truth,
                npairs=len(pairs))
    html = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>kiwitdoa result</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>html,body,#m{height:100%;margin:0}.lg{background:#fff;padding:6px 8px;font:12px sans-serif;border-radius:4px}</style>
</head><body><div id="m"></div><script>
const D=__DATA__;
const m=L.map('m');
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:12,attribution:'&copy; OpenStreetMap'}).addTo(m);
const col={0.01:'#fde725',0.1:'#f98e09',0.5:'#d1001f'};
L.geoJSON(D.contours,{style:f=>({color:col[f.properties.level],weight:1.5,fillOpacity:0.15})}).addTo(m);
const pts=[];
D.rx.forEach(r=>{pts.push([r.lat,r.lon]);L.circleMarker([r.lat,r.lon],{radius:6,color:'#0077cc'}).bindTooltip(r.name).addTo(m);});
D.cands.forEach((c,i)=>{pts.push([c.lat,c.lon]);L.marker([c.lat,c.lon],{opacity:i?0.5:1}).bindPopup((i?'alternative':'best estimate')+'<br>'+c.lat.toFixed(3)+', '+c.lon.toFixed(3)+'<br>cost '+c.cost.toFixed(2)).addTo(m);});
if(D.truth){L.circleMarker([D.truth.lat,D.truth.lon],{radius:8,color:'#00aa00'}).bindTooltip('truth: '+D.truth.error_km.toFixed(1)+' km error').addTo(m);}
m.fitBounds(pts,{padding:[30,30]});
const lg=L.control({position:'topright'});lg.onAdd=()=>{const d=L.DomUtil.create('div','lg');d.innerHTML='<b>TDoA</b> ('+D.npairs+' pairs)<br><span style="color:#d1001f">&#9632;</span> 50% <span style="color:#f98e09">&#9632;</span> 10% <span style="color:#fde725">&#9632;</span> 1% of peak likelihood<br><span style="color:#0077cc">&#9679;</span> receivers';return d};lg.addTo(m);
</script></body></html>"""
    with open(path, 'w', encoding='utf-8') as f:
        f.write(html.replace('__DATA__', json.dumps(data)))


# ----------------------------------------------------------------------------- commands

def parse_latlon(s):
    a, b = [float(x) for x in s.split(',')]
    return a, b


def cmd_list(args):
    rcv = usable(fetch_receivers(), args.freq)
    near = parse_latlon(args.near) if args.near else None
    if args.pick:
        rcv = pick_spread(rcv, args.pick, near, args.radius)
    elif near:
        if args.radius:
            rcv = [r for r in rcv if ground_km(near[0], near[1], r['lat'], r['lon']) <= args.radius]
        rcv.sort(key=lambda r: ground_km(near[0], near[1], r['lat'], r['lon']))
    for r in rcv[:args.max]:
        dist = ' %6.0f km' % ground_km(near[0], near[1], r['lat'], r['lon']) if near else ''
        print('%-40s %8.3f %9.3f  %d/%d users  gps %2d/min%s  %s' % (
            '%s:%d' % (r['host'], r['port']), r['lat'], r['lon'], r['users'], r['users_max'],
            r['fixes_min'], dist, r['name'][:50].encode('ascii', 'replace').decode()))
    print('%d receivers' % min(len(rcv), args.max))


def cmd_record(args):
    os.makedirs(args.out, exist_ok=True)
    info = {}
    if args.rx:
        known = {(r['host'], r['port']): r for r in fetch_receivers()} if not args.no_fetch else {}
        hosts = []
        for hp in args.rx.split(','):
            h, _, p = hp.strip().partition(':')
            p = int(p or 8073)
            hosts.append((h, p))
            if (h, p) in known:
                info[station_id(h, p)] = dict(host=h, port=p, lat=known[(h, p)]['lat'],
                                              lon=known[(h, p)]['lon'], name=known[(h, p)]['name'])
    else:
        if not args.pick:
            sys.exit('give --rx host:port,... or --pick N')
        sel = pick_spread(usable(fetch_receivers(), args.freq), args.pick,
                          parse_latlon(args.near) if args.near else None, args.radius)
        hosts = [(r['host'], r['port']) for r in sel]
        for r in sel:
            info[station_id(r['host'], r['port'])] = dict(host=r['host'], port=r['port'],
                                                          lat=r['lat'], lon=r['lon'], name=r['name'])
    if len(hosts) < 3:
        sys.exit('need at least 3 receivers')
    with open(os.path.join(args.out, 'receivers.json'), 'w') as f:
        json.dump(info, f, indent=1)
    with open(os.path.join(args.out, 'run.json'), 'w') as f:      # what and when, for station matching
        json.dump(dict(freq_khz=args.freq, bw_hz=args.bw, seconds=args.seconds,
                       recorded_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())), f, indent=1)
    half = args.bw / 2
    print('recording %.3f kHz, +/-%d Hz, %d s from %d receivers' % (args.freq, half, args.seconds, len(hosts)),
          flush=True)
    # one kiwirecorder per receiver: in multi-host mode kiwirecorder stops *all* connections as
    # soon as one fails (busy, unreachable), which would cut every recording short
    procs = []
    for h, p in hosts:
        st = station_id(h, p)
        cmd = [sys.executable, os.path.join(KIWICLIENT, 'kiwirecorder.py'),
               '-s', h, '-p', str(p), '--station', st, '-u', USER_NAME,
               '-f', '%.3f' % args.freq, '-m', 'iq', '-L', '%d' % -half, '-H', '%d' % half,
               '--kiwi-wav', '-d', os.path.abspath(args.out), '--fn', 'rx',
               # the time limit includes connecting, which can take several seconds
               '--tlimit', str(args.seconds + 5), '--connect-retries', '2', '--connect-timeout', '5',
               '--busy-retries', '1', '--busy-timeout', '5', '--log', 'warn', '-q']
        log = open(os.path.join(args.out, st + '.log'), 'w')
        procs.append((h, p, st, subprocess.Popen(cmd, cwd=KIWICLIENT, stdout=log, stderr=subprocess.STDOUT,
                                                 stdin=subprocess.DEVNULL), log))
    # Hard deadline: recording time + 5 s (kiwirecorder's own limit includes connecting) + 20 s grace.
    # A receiver that hangs (endless proxy redirects, stalled connection) is cut off, never the job.
    t = time.time()
    deadline = t + args.seconds + 25
    last = 0
    while any(proc.poll() is None for _, _, _, proc, _ in procs) and time.time() < deadline:
        time.sleep(0.5)
        if time.time() - last >= 3:
            last = time.time()
            n = sum(1 for _, _, st, _, _ in procs
                    if os.path.exists(os.path.join(args.out, 'rx_%s.wav' % st))
                    and os.path.getsize(os.path.join(args.out, 'rx_%s.wav' % st)) > 10000)
            print('receiving from %d/%d receivers, %.0f s' % (n, len(procs), time.time() - t), flush=True)
    cut = []
    for h, p, st, proc, log in procs:
        if proc.poll() is None:
            proc.kill()
            cut.append(st)
        proc.wait()
        log.close()
    print('done after %.0f s' % (time.time() - t))
    for h, p, st, proc, log in procs:
        w = os.path.join(args.out, 'rx_%s.wav' % st)
        if os.path.exists(w) and os.path.getsize(w) > 10000:
            # ~4 bytes/sample: 12 kHz IQ (20.25 kHz on some Kiwis)
            print('  ok    %-42s %6.1f kB' % ('%s:%d' % (h, p), os.path.getsize(w) / 1024))
        else:
            txt = open(os.path.join(args.out, st + '.log'), errors='replace').read()
            why = [l for l in re.split(r'[\r\n]+', txt) if l.strip() and 'redirect' not in l and 'Block:' not in l]
            if txt.count('redirect') > 5:
                reason = 'stuck in a redirect loop between proxy addresses'
            elif st in cut and not why:
                reason = 'no data before the deadline'
            else:
                reason = why[-1][-90:] if why else 'no data'
            print('  FAIL  %-42s %s' % ('%s:%d' % (h, p), reason))
    print('next: python kiwitdoa.py solve %s' % args.out)


def cmd_simulate(args):
    from scipy.interpolate import CubicSpline
    rng = np.random.default_rng(args.seed)
    tx = parse_latlon(args.tx)
    rxs = [parse_latlon(s) for s in args.rx.split(';')]
    os.makedirs(args.out, exist_ok=True)
    for f in glob.glob(os.path.join(args.out, 'rx_sim*')):
        os.remove(f)
    # transmitted signal: random QPSK at args.baud, band-limited to +/- args.bw/2, on a 48 kHz master grid
    fm = 48000.0
    T = args.seconds + 3.0
    tm0 = gps_sow(time.time()) - T         # GPS seconds-of-week at master grid start (ends ~now)
    n = int(T * fm)
    nsym = int(T * args.baud) + 1
    sym = np.exp(1j * (np.pi / 4 + np.pi / 2 * rng.integers(0, 4, nsym)))
    s = sym[(np.arange(n) * args.baud / fm).astype(int)]
    S = np.fft.fft(s); f = np.fft.fftfreq(n, 1 / fm)
    S[np.abs(f) > args.bw / 2] = 0
    s = np.fft.ifft(S)
    tgrid = tm0 + np.arange(n) / fm
    sr, si = CubicSpline(tgrid, s.real), CubicSpline(tgrid, s.imag)
    pos = {}
    for k, (la, lo) in enumerate(rxs):
        name = 'rx_sim%d' % k
        delay = float(path_km(ground_km(tx[0], tx[1], la, lo), args.model, args.height)) / C_KM_S
        fs = 12001.2 * (1 + rng.uniform(-20e-6, 20e-6))
        start = tm0 + 1.0 + rng.uniform(0, 0.5)
        ns = int(args.seconds * fs)
        t = start + np.arange(ns) / fs
        df = rng.uniform(-0.3, 0.3)
        z = (sr(t - delay) + 1j * si(t - delay)) * np.exp(1j * (2 * np.pi * df * (t - tm0) + rng.uniform(0, 6.3)))
        noise = (rng.standard_normal(ns) + 1j * rng.standard_normal(ns)) / np.sqrt(2)
        p_sig = np.mean(np.abs(z) ** 2)
        z = z / np.sqrt(p_sig) * 10 ** (args.snr / 20) + noise
        z *= 2000 / np.sqrt(np.mean(np.abs(z) ** 2))
        bl = 512
        btimes = start + np.arange(0, ns, bl) / fs + rng.normal(0, 1e-7, (ns + bl - 1) // bl)
        write_kiwi_wav(os.path.join(args.out, name + '.wav'), z, btimes, bl, fs)
        with open(os.path.join(args.out, name + '.txt'), 'w') as fh:
            fh.write("d.%s = struct('coord', [%f,%f], 'host', 'sim', 'port', %d);\n" % (name, la, lo, k))
        pos[name] = (la, lo, delay)
        print('%s  %8.3f,%9.3f  path delay %.3f ms  fs %.3f  df %+.2f Hz' % (name, la, lo, 1e3 * delay, fs, df))
    print('wrote %d recordings to %s; transmitter at %.3f,%.3f' % (len(rxs), args.out, tx[0], tx[1]))
    print('next: python kiwitdoa.py solve %s --truth %s' % (args.out, args.tx))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)

    p = sp.add_parser('list', help='list usable public KiwiSDRs')
    p.add_argument('--freq', type=float, help='frequency in kHz (only receivers covering it)')
    p.add_argument('--near', help='lat,lon: sort by distance from here')
    p.add_argument('--radius', type=float, help='km around --near')
    p.add_argument('--pick', type=int, help='choose N geographically spread receivers')
    p.add_argument('--max', type=int, default=40)
    p.set_defaults(fn=cmd_list)

    p = sp.add_parser('record', help='record GPS-stamped IQ from several KiwiSDRs simultaneously')
    p.add_argument('--freq', type=float, required=True, help='centre frequency, kHz')
    p.add_argument('--rx', help='comma-separated host:port list')
    p.add_argument('--pick', type=int, help='instead of --rx: auto-pick N spread receivers')
    p.add_argument('--near', help='lat,lon for --pick')
    p.add_argument('--radius', type=float, help='km around --near for --pick')
    p.add_argument('--bw', type=float, default=10000, help='IQ passband width, Hz (default 10000)')
    p.add_argument('--seconds', type=int, default=30, help='recording length (default 30; keep it short)')
    p.add_argument('--out', required=True, help='output directory')
    p.add_argument('--no-fetch', action='store_true', help="don't fetch the public list for positions")
    p.set_defaults(fn=cmd_record)

    p = sp.add_parser('solve', help='estimate the transmitter position from a recording directory')
    p.add_argument('dir')
    p.add_argument('--model', choices=['auto', 'ground', 'sky', 'mixed'], default='auto',
                   help='path model: great-circle, n-hop ionospheric, or auto = try both, keep the better fit')
    p.add_argument('--height', type=float, default=300, help='reflection height for --model sky, km (fallback when no ionosonde data)')
    p.add_argument('--rx-bias-ms', type=float, default=0.0,
                   help='prior spread of a per-receiver path error, ms (0: off); marginalised in the fit')
    p.add_argument('--iono', choices=['record', 'on', 'off'], default='record',
                   help='record (default): save a live ionosonde snapshot with the recording but solve with the fixed '
                        '--height (ionosonde heights measured worse so far); on: use them; off: neither')
    p.add_argument('--sigma-ms', type=float, default=0.5, help='assumed TDoA error per pair, ms')
    p.add_argument('--grid', type=float, default=0.25, help='search grid step, degrees')
    p.add_argument('--seg', type=float, default=2.0, help='correlation segment length, s')
    p.add_argument('--fmax', type=float, default=1.0, help='max relative frequency offset searched, Hz')
    p.add_argument('--notch', type=float, default=20.0,
                   help='zero +/- this many Hz around the tuned frequency (AM carrier), 0 = off')
    p.add_argument('--lp', type=float, default=3500,
                   help='keep only this many Hz either side of the tuned carrier, so other stations in the '
                        'recorded passband are not timed instead (0 = keep the whole passband)')
    p.add_argument('--clock-tol', type=float, default=5.0,
                   help='max disagreement (s) between GPS stamps and the PC clock when the file was '
                        'written; catches receiver GPS time jumps (0 = off)')
    p.add_argument('--skip', type=float, default=1.0, help='seconds dropped at the start')
    p.add_argument('--margin-ms', type=float, default=2.0, help='extra lag search beyond baseline, ms')
    p.add_argument('--min-rho', type=float, default=0.05, help='min normalised correlation for a pair')
    p.add_argument('--min-psr', type=float, default=1.5, help='min peak-to-sidelobe ratio for a pair')
    p.add_argument('--check-ms', type=float, default=0.3,
                   help='a result needs a triangle of accepted pairs closing within this, ms')
    p.add_argument('--min-agree', type=float, default=0.5,
                   help='accept a pair whose per-window delays agree (within 0.25 ms) in at least this '
                        'fraction of windows, even with a weak peak')
    p.add_argument('--ticks', choices=['auto', 'on', 'off'], default='auto',
                   help='time each receiver on WWV-style second ticks (auto: on 2.5/5/10/15/20/25 MHz)')
    p.add_argument('--tick-hz', type=float, default=1000.0, help='tick tone: 1000 Hz WWV, 1200 Hz WWVH')
    p.add_argument('--toa', choices=['on', 'off'], default='on',
                   help='with --ticks: also use each tick\'s absolute arrival time (distance to the station)')
    p.add_argument('--toa-extra-ms', help='ground,sky: fixed extra tick delay (default from live WWV runs)')
    p.add_argument('--toa-sigma-ms', type=float, default=0.15, help='trust in that extra delay, ms')
    p.add_argument('--ref', help='recording of a known transmitter on the same receivers, for calibration')
    p.add_argument('--ref-site', help='lat,lon of the --ref transmitter')
    p.add_argument('--ref-max-rms', type=float, default=0.3,
                   help='skip calibration when the reference fits its own site worse than this, ms')
    p.add_argument('--weights', choices=['psr', 'chunk'], default='psr',
                   help='pair weights: peak sharpness (psr) or spread of per-window delays (chunk)')
    p.add_argument('--floor-ms', type=float, default=0.1,
                   help='with --weights chunk: delay error the windows cannot show (ionosphere), ms')
    p.add_argument('--corr', choices=['auto', 'iqfirst', 'iq', 'env', 'wht'], default='iq',
                   help='correlate the raw IQ, the envelope (demodulated AM audio), the whitened IQ (tones removed), '
                        'or all three and keep the best per pair (auto)')
    p.add_argument('--max-width-ms', type=float, default=3.0,
                   help='reject pairs whose correlation peak is wider than this (no timing information)')
    p.add_argument('--min-psr-rescue', type=float, default=1.2,
                   help='min peak-to-sidelobe ratio for a pair kept by the triangle check')
    p.add_argument('--closure-ms', type=float, default=0.05,
                   help='triangle check: max |t_ij + t_jk - t_ik| to keep weaker pairs (0 disables)')
    p.add_argument('--exclude', help='comma-separated station names to ignore')
    p.add_argument('--within', help='lat,lon,km: only accept solutions inside this circle (breaks '
                                    'the mirror ambiguity of 3-receiver fixes)')
    p.add_argument('--truth', help='lat,lon of the true transmitter, to report the error')
    p.set_defaults(fn=solve)

    p = sp.add_parser('simulate', help='write synthetic recordings for a known transmitter')
    p.add_argument('--tx', default='40.68,-105.04', help='transmitter lat,lon')
    p.add_argument('--rx', default='47.6,-122.3;30.3,-97.7;42.4,-71.1;45.5,-73.6;33.7,-84.4',
                   help='receivers "lat,lon;lat,lon;..."')
    p.add_argument('--snr', type=float, default=0.0, help='per-receiver SNR in the passband, dB')
    p.add_argument('--bw', type=float, default=6000, help='signal bandwidth, Hz')
    p.add_argument('--baud', type=float, default=2400)
    p.add_argument('--seconds', type=float, default=30)
    p.add_argument('--model', choices=['ground', 'sky'], default='ground')
    p.add_argument('--height', type=float, default=300)
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--out', default='sim')
    p.set_defaults(fn=cmd_simulate)

    args = ap.parse_args()
    args.fn(args)


if __name__ == '__main__':
    main()
