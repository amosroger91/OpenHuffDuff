"""Cross-correlation between receivers, and WWV/WWVH second-tick timing. Part of kiwitdoa (split out of kiwitdoa.py; kiwitdoa re-exports everything here)."""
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
from tdoa_io import *  # noqa: F401,F403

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
