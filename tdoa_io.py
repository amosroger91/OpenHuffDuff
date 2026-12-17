"""KiwiSDR IQ WAV files with GPS timestamps, and per-receiver sample timing. Part of kiwitdoa (split out of kiwitdoa.py; kiwitdoa re-exports everything here)."""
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
