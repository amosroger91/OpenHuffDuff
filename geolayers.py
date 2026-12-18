"""Map layers of the "geochron" kind: things a ham's world map usually shows besides propagation.

All sources are free and need no key; everything is cached so the services are asked rarely.
  - CQ and ITU zone boundaries: HB9HIL/hamradio-zones-geojson (MIT), downloaded once to data/
  - DX cluster spots: HamQTH's public DX cluster feed (www.hamqth.com/dxc_csv.php), every 60 s at most
  - Satellites: orbital elements (TLE) from CelesTrak, every 6 h; positions computed here with sgp4
  - Earthquakes: USGS (M4.5+, last day); storms, wildfires, volcanoes: NASA EONET (open events)
"""
import json, math, os, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
UA = {'User-Agent': 'OpenHuffDuff/1.0 (local SDR tool)'}
_lock = globals().get('_lock') or threading.Lock()
_cache = globals().get('_cache', {})


def _get(url, ttl, timeout=30):
    with _lock:
        hit = _cache.get(url)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
    with _lock:
        _cache[url] = (time.time(), data)
    return data


# ----------------------------------------------------------------------------- CQ / ITU zones
ZONES_URL = 'https://raw.githubusercontent.com/HB9HIL/hamradio-zones-geojson/main/%szones.geojson'


def _round(c):
    if isinstance(c, (int, float)):
        return round(c, 2)
    return [_round(x) for x in c]


def zones(kind):
    """GeoJSON of the CQ (kind='cq') or ITU ('itu') zones, coordinates rounded to 0.01° to keep it small."""
    if kind not in ('cq', 'itu'):
        raise ValueError('kind must be cq or itu')
    path = os.path.join(DATA, '%s-zones.min.geojson' % kind)
    if not os.path.exists(path):
        g = json.loads(urllib.request.urlopen(urllib.request.Request(ZONES_URL % kind, headers=UA), timeout=60).read())
        for f in g.get('features', []):
            f['geometry']['coordinates'] = _round(f['geometry']['coordinates'])
            p = f.get('properties') or {}
            f['properties'] = {'zone': p.get('cq_zone_number') or p.get('itu_zone_number') or p.get('zone') or p.get('name') or p.get('Name'),
                               'label': p.get('cq_zone_name') or p.get('itu_zone_name') or p.get('name') or '',
                               'lat': p.get('cq_zone_name_loc', [None, None])[0] if isinstance(p.get('cq_zone_name_loc'), list) else None,
                               'raw': {k: v for k, v in p.items() if not isinstance(v, (list, dict))}}
        os.makedirs(DATA, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(g, f, separators=(',', ':'))
    with open(path, encoding='utf-8') as f:
        return f.read()


# ----------------------------------------------------------------------------- DX cluster
BANDS = [(1800, 2000, '160m'), (3500, 4000, '80m'), (5250, 5450, '60m'), (7000, 7300, '40m'), (10100, 10150, '30m'),
         (14000, 14350, '20m'), (18068, 18168, '17m'), (21000, 21450, '15m'), (24890, 24990, '12m'), (28000, 29700, '10m'),
         (50000, 54000, '6m')]


def band_of(khz):
    return next((b for lo, hi, b in BANDS if lo <= khz <= hi), '')


def dxcluster(limit=200):
    """Recent DX cluster spots, each placed at the spotter's and the spotted station's country."""
    import callsigns
    raw = _get('https://www.hamqth.com/dxc_csv.php?limit=%d' % limit, 60).decode('utf-8', 'replace')
    out = []
    for ln in raw.splitlines():
        f = ln.split('^')
        if len(f) < 5:
            continue
        try:
            khz = float(f[1])
        except ValueError:
            continue
        a, b = callsigns.CTY.lookup(f[0].upper()), callsigns.CTY.lookup(f[2].upper())
        if not a or not b:
            continue
        out.append(dict(spotter=f[0], khz=khz, dx=f[2], comment=f[3].strip(), utc=f[4], band=band_of(khz) or (f[8] if len(f) > 8 else ''),
                        dx_country=b['name'], sp_country=a['name'],
                        dx_ll=[b['lat'], b['lon']], sp_ll=[a['lat'], a['lon']]))
    return dict(spots=out, source='HamQTH DX cluster', at=time.time())


# ----------------------------------------------------------------------------- satellites
TLE_GROUPS = {'amateur': 'https://celestrak.org/NORAD/elements/gp.php?GROUP=amateur&FORMAT=tle',
              'stations': 'https://celestrak.org/NORAD/elements/gp.php?GROUP=stations&FORMAT=tle'}


def _tles():
    sats = {}
    for grp, url in TLE_GROUPS.items():
        try:
            lines = [l.rstrip() for l in _get(url, 6 * 3600).decode('ascii', 'replace').splitlines() if l.strip()]
        except OSError:
            continue
        for i in range(0, len(lines) - 2, 3):
            name, l1, l2 = lines[i].strip(), lines[i + 1], lines[i + 2]
            if l1.startswith('1 ') and l2.startswith('2 '):
                if grp == 'stations' and 'ISS (ZARYA)' not in name and 'CSS (TIANHE)' not in name:
                    continue
                sats[name] = (l1, l2)
    return sats


def _subpoint(sat, jd, fr):
    e, r, _v = sat.sgp4(jd, fr)
    if e:
        return None
    x, y, z = r
    # Greenwich sidereal angle (IAU 1982), good enough for a map
    t = (jd - 2451545.0 + fr) / 36525.0
    gmst = (67310.54841 + (876600 * 3600 + 8640184.812866) * t + 0.093104 * t * t) % 86400 / 240.0
    lon = (math.degrees(math.atan2(y, x)) - gmst + 540) % 360 - 180
    p = math.hypot(x, y)
    lat = math.degrees(math.atan2(z, p))            # geocentric; within 0.2° of geodetic
    alt = math.sqrt(x * x + y * y + z * z) - 6378.137
    return lat, lon, alt


def satellites(track_min=90, step_s=60):
    """Every amateur satellite and the ISS / Tiangong: position now, altitude, footprint radius, and the
    ground track from 10 minutes ago to track_min minutes ahead."""
    from sgp4.api import Satrec, jday
    now = time.time()
    out = []
    for name, (l1, l2) in sorted(_tles().items()):
        s = Satrec.twoline2rv(l1, l2)
        g = time.gmtime(now)
        jd, fr = jday(g.tm_year, g.tm_mon, g.tm_mday, g.tm_hour, g.tm_min, g.tm_sec + now % 1)
        p = _subpoint(s, jd, fr)
        if not p or p[2] < 100 or p[2] > 50000:
            continue
        track = []
        for k in range(-10 * 60, track_min * 60 + 1, step_s):
            q = _subpoint(s, jd, fr + k / 86400.0)
            if q:
                track.append([round(q[0], 2), round(q[1], 2)])
        # the area that can see it (elevation above 0): Earth-centre angle acos(R / (R + h))
        foot_km = 6371.0 * math.acos(6371.0 / (6371.0 + p[2]))
        out.append(dict(name=name, lat=round(p[0], 3), lon=round(p[1], 3), alt_km=round(p[2]), footprint_km=round(foot_km),
                        track=track, iss=name.startswith(('ISS', 'CSS')), norad=l1[2:7].strip()))
    return dict(sats=out, source='CelesTrak orbital elements, computed with sgp4', at=now)


# ----------------------------------------------------------------------------- natural events
def events():
    """Earthquakes M4.5+ in the last day (USGS) and open storms, wildfires and volcanoes (NASA EONET)."""
    out = []
    try:
        q = json.loads(_get('https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson', 600))
        for f in q.get('features', []):
            lon, lat = f['geometry']['coordinates'][:2]
            p = f['properties']
            out.append(dict(kind='quake', lat=lat, lon=lon, title=p.get('title') or 'Earthquake', mag=p.get('mag'),
                            when=(p.get('time') or 0) / 1000, url=p.get('url')))
    except (OSError, ValueError, KeyError):
        pass
    try:
        e = json.loads(_get('https://eonet.gsfc.nasa.gov/api/v3/events?status=open&days=14', 1800))
        for ev in e.get('events', []):
            cat = (ev.get('categories') or [{}])[0].get('id', '')
            kind = {'severeStorms': 'storm', 'wildfires': 'fire', 'volcanoes': 'volcano'}.get(cat)
            if not kind or not ev.get('geometry'):
                continue
            pts = [g['coordinates'] for g in ev['geometry'] if g.get('type') == 'Point']
            if not pts:
                continue
            lon, lat = pts[-1][:2]
            out.append(dict(kind=kind, lat=lat, lon=lon, title=ev.get('title'), when=ev['geometry'][-1].get('date'),
                            track=[[p[1], p[0]] for p in pts] if kind == 'storm' else None,
                            url=(ev.get('sources') or [{}])[0].get('url') or ev.get('link')))
    except (OSError, ValueError, KeyError):
        pass
    return dict(events=out, source='USGS earthquakes, NASA EONET', at=time.time())


# ----------------------------------------------------------------------------- weather (cloud and rain tiles)
def weather_tiles():
    """RainViewer's latest infrared satellite (clouds) and radar (rain) frames, as tile URL templates."""
    d = json.loads(_get('https://api.rainviewer.com/public/weather-maps.json', 300))
    host = d.get('host', 'https://tilecache.rainviewer.com')
    sat = (d.get('satellite') or {}).get('infrared') or []
    rad = (d.get('radar') or {}).get('past') or []
    return dict(clouds=host + sat[-1]['path'] + '/256/{z}/{x}/{y}/0/0_0.png' if sat else None, clouds_time=sat[-1]['time'] if sat else None,
                radar=host + rad[-1]['path'] + '/256/{z}/{x}/{y}/2/1_1.png' if rad else None, radar_time=rad[-1]['time'] if rad else None,
                source='RainViewer')
