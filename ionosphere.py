"""Live ionospheric reflection heights for the skywave path model.

A skywave hop reflects off the F2 layer, whose height (hmF2) moves between roughly 200 and 450 km with time
of day, season and place. The solver used one fixed height (300 km) everywhere. Here the height is taken
from the world's ionosondes, via KC2G's free feed (https://prop.kc2g.com/api/stations.json, GIRO data):
each path gets the hmF2 measured near its midpoint, interpolated (inverse distance) from stations within
2500 km whose reading is fresh. Where there is no nearby fresh reading the fixed height is used.

A snapshot is saved with each recording (iono.json), so a later re-solve uses the ionosphere of the time
the recording was made, not of today.
"""
import datetime as dt
import json
import math
import os
import urllib.request

import numpy as np

URL = 'https://prop.kc2g.com/api/stations.json'
UA = {'User-Agent': 'OpenHuffDuff/1.0 (local SDR tool)'}
R_EARTH = 6371.0
RADIUS_KM = 2500.0
MAX_AGE_H = 2.0


def fetch():
    return json.load(urllib.request.urlopen(urllib.request.Request(URL, headers=UA), timeout=30))


def _t(s):
    return dt.datetime.fromisoformat(s.replace('Z', '')).replace(tzinfo=None)


def stations_at(raw, when):
    """(lat, lon, hmF2 km) of stations whose reading is within MAX_AGE_H of `when` (naive UTC)."""
    out = []
    for s in raw:
        try:
            h = s.get('hmf2')
            if h is None or not 150 <= float(h) <= 600 or (s.get('cs') or 0) < 25:
                continue
            if abs((_t(s['time']) - when).total_seconds()) > MAX_AGE_H * 3600:
                continue
            la = float(s['station']['latitude']); lo = float(s['station']['longitude'])
            out.append((la, lo - 360 if lo > 180 else lo, float(h)))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _unit(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack(np.broadcast_arrays(np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)))


class Field:
    """hmF2 as a function of place; `default` where no fresh station is near."""

    def __init__(self, sta, default=300.0):
        self.sta, self.default = sta, default
        self.n = len(sta)

    def at(self, lat, lon):
        lat, lon = np.asarray(lat, float), np.asarray(lon, float)
        if not self.sta:
            return np.full(np.broadcast(lat, lon).shape, self.default)
        p = _unit(lat, lon)
        num = np.zeros(p.shape[1:]); den = np.zeros(p.shape[1:])
        for la, lo, h in self.sta:
            q = _unit(la, lo)
            d = R_EARTH * np.arccos(np.clip(np.tensordot(q, p, axes=(0, 0)), -1, 1))
            w = np.where(d < RADIUS_KM, 1.0 / np.maximum(d, 50.0) ** 2, 0.0)
            num += w * h; den += w
        return np.where(den > 0, num / np.maximum(den, 1e-30), self.default)

    def midpoint_height(self, la1, lo1, lat, lon):
        """Height at the great-circle midpoint between (la1, lo1) and each (lat, lon). The solver asks
        for the same grid again and again, so grid answers are cached per receiver."""
        lat, lon = np.asarray(lat, float), np.asarray(lon, float)
        big = lat.size > 16
        if big:
            key = (round(la1, 4), round(lo1, 4), lat.shape, float(lat.flat[0]), float(lat.flat[-1]),
                   float(lon.flat[0]), float(lon.flat[-1]))
            c = self.__dict__.setdefault('_grid', {})
            if key in c:
                return c[key]
        nd = max(lat.ndim, lon.ndim)
        v = _unit(la1, lo1).reshape((3,) + (1,) * nd) + _unit(lat, lon)
        v = v / np.maximum(np.linalg.norm(v, axis=0), 1e-12)
        h = self.at(np.degrees(np.arcsin(np.clip(v[2], -1, 1))), np.degrees(np.arctan2(v[1], v[0])))
        if big:
            c[key] = h
        return h


def for_run(run_dir, recorded_utc, mode='auto', default=300.0, log=print):
    """The Field for a recording: its saved snapshot, else (if recent) a live fetch saved as the snapshot."""
    if mode == 'off':
        return None
    snap = os.path.join(run_dir, 'iono.json')
    raw = None
    if os.path.exists(snap):
        try:
            raw = json.load(open(snap, encoding='utf-8'))
        except (OSError, ValueError):
            raw = None
    when = _t(recorded_utc) if recorded_utc else dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    if raw is None:
        if abs((dt.datetime.now(dt.timezone.utc).replace(tzinfo=None) - when).total_seconds()) > MAX_AGE_H * 3600:
            log('ionosonde heights: recording is older than %g h and has no saved snapshot: fixed height' % MAX_AGE_H)
            return None
        try:
            raw = fetch()
            with open(snap, 'w', encoding='utf-8') as f:
                json.dump(raw, f)
        except Exception as e:
            log('ionosonde heights unavailable (%s): fixed height' % e)
            return None
    if mode == 'record':
        return None                                  # snapshot kept for later evaluation, not used
    sta = stations_at(raw, when)
    if not sta:
        log('ionosonde heights: no fresh readings: fixed height')
        return None
    log('ionosonde heights: %d stations with fresh hmF2 (%.0f-%.0f km)' % (len(sta), min(s[2] for s in sta), max(s[2] for s in sta)))
    return Field(sta, default)
