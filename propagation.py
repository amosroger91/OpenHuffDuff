"""Propagation data for the map layers, fetched from public sources and cached.

  muf, fof2  KC2G (prop.kc2g.com): contour maps of MUF(3000 km) and foF2 assimilated from ionosondes,
             plus the latest ionosonde readings
  aurora     NOAA SWPC OVATION aurora forecast (probability of visible aurora, %)
  drap       NOAA SWPC D-region absorption: highest frequency suffering 1 dB absorption, MHz
  spacewx    NOAA SWPC solar flux (F10.7), planetary Kp, X-ray/proton status
  wspr       wspr.live: WSPR spots on one amateur band in the last 30 minutes
"""
import datetime as dt
import json
import threading
import time
import urllib.parse
import urllib.request

UA = {'User-Agent': 'OpenHuffDuff/1.0 (local SDR tool)'}
_cache = globals().get('_cache', {}); _lock = globals().get('_lock') or threading.Lock()   # kept across hot reloads


def _get(url, ttl, timeout=30):
    with _lock:
        hit = _cache.get(url)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
    with _lock:
        _cache[url] = (time.time(), data)
    return data


def _utcnow():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def _wrap_lines(coords):
    """Lon to -180..180, splitting a line where it crosses the dateline."""
    out, cur, prev = [], [], None
    for lon, lat in coords:
        lon = ((lon + 180) % 360) - 180
        if prev is not None and abs(lon - prev) > 180:
            if len(cur) > 1:
                out.append(cur)
            cur = []
        cur.append([round(lat, 3), round(lon, 3)])
        prev = lon
    if len(cur) > 1:
        out.append(cur)
    return out


def contours(kind):
    assert kind in ('mufd', 'fof2')
    g = json.loads(_get('https://prop.kc2g.com/renders/current/%s-normal-now.geojson' % kind, 900))
    lines = []
    for f in g['features']:
        if f['geometry']['type'] != 'LineString':
            continue
        v = f['properties'].get('level-value')
        for seg in _wrap_lines(f['geometry']['coordinates']):
            lines.append(dict(mhz=v, pts=seg))
    st = json.loads(_get('https://prop.kc2g.com/api/stations.json', 900))
    now, sts = _utcnow(), []
    for x in st:
        try:
            age = (now - dt.datetime.fromisoformat(x['time'])).total_seconds() / 60
        except Exception:
            continue
        if age > 180 or x.get(kind) is None:
            continue
        s = x['station']
        lon = ((float(s['longitude']) + 180) % 360) - 180
        sts.append(dict(name=s['name'], code=s['code'], lat=float(s['latitude']), lon=lon, value=x[kind],
                        mufd=x.get('mufd'), fof2=x.get('fof2'), conf=x.get('cs'), age_min=round(age)))
    return dict(kind=kind, lines=lines, stations=sts, source='KC2G prop.kc2g.com (ionosonde data via GIRO/NOAA)')


def aurora():
    d = json.loads(_get('https://services.swpc.noaa.gov/json/ovation_aurora_latest.json', 900))
    pts = [[lat, ((lon + 180) % 360) - 180, v] for lon, lat, v in d['coordinates'] if v >= 5]
    return dict(observed=d.get('Observation Time'), forecast=d.get('Forecast Time'), points=pts,
                source='NOAA SWPC OVATION aurora model')


def drap():
    t = _get('https://services.swpc.noaa.gov/text/drap_global_frequencies.txt', 600).decode('latin-1').splitlines()
    lons, cells, info = None, [], {}
    for l in t:
        if l.startswith('#'):
            if ':' in l:
                k, v = l[1:].split(':', 1)
                info[k.strip()] = v.strip()
            continue
        if '|' in l:
            lat_s, vals = l.split('|', 1)
            lat = float(lat_s)
            for lon, v in zip(lons, vals.split()):
                v = float(v)
                if v > 0:
                    cells.append([lat, lon, v])
        elif l.strip() and set(l.strip()) - set('-') and lons is None:      # header row of longitudes
            lons = [float(x) for x in l.split()]
    return dict(valid=info.get('Product Valid At'), xray=info.get('X-RAY Message'), proton=info.get('Proton Message'),
                recovery=info.get('Estimated Recovery Time'), cells=cells, dlat=2, dlon=4,
                source='NOAA SWPC D-Region Absorption Prediction (D-RAP)')


def spacewx():
    out = {}
    try:
        k = json.loads(_get('https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json', 900))
        last = k[-1]
        out['kp'], out['kp_time'] = float(last['Kp']), last['time_tag']
    except Exception as e:
        out['kp_error'] = str(e)
    try:
        f = json.loads(_get('https://services.swpc.noaa.gov/json/f107_cm_flux.json', 3600))
        f = sorted(f, key=lambda x: x['time_tag'])[-1]
        out['sfi'], out['sfi_time'] = round(float(f['flux'])), f['time_tag']
    except Exception as e:
        out['sfi_error'] = str(e)
    try:
        d = drap()
        out['xray'], out['proton'] = d['xray'], d['proton']
    except Exception:
        pass
    return out


# wspr.live band codes (MHz) and the frequency ranges they cover, kHz
WSPR_BANDS = [(-1, 135.7, 137.8), (0, 472, 479), (1, 1800, 2000), (3, 3500, 4000), (5, 5250, 5450), (7, 7000, 7300),
              (10, 10100, 10150), (14, 14000, 14350), (18, 18068, 18168), (21, 21000, 21450), (24, 24890, 24990),
              (28, 28000, 29700)]


def wspr_band_for(khz):
    """The amateur band containing khz, else the nearest one."""
    best = min(WSPR_BANDS, key=lambda b: 0 if b[1] <= khz <= b[2] else min(abs(khz - b[1]), abs(khz - b[2])))
    return best[0], best[1] <= khz <= best[2]


def wspr(khz, minutes=30):
    band, inside = wspr_band_for(khz)
    minutes = int(max(10, min(120, minutes)))
    q = ('SELECT time, tx_sign, tx_lat, tx_lon, rx_sign, rx_lat, rx_lon, snr, distance, power FROM wspr.rx '
         'WHERE band = %d AND time > now() - INTERVAL %d MINUTE ORDER BY time DESC LIMIT 2500 FORMAT JSON'
         % (band, minutes))
    d = json.loads(_get('https://db1.wspr.live/?' + urllib.parse.urlencode({'query': q}), 300))
    seen, spots = set(), []
    for r in d['data']:
        k = (r['tx_sign'], r['rx_sign'])
        if k in seen or r['distance'] < 50:
            continue
        seen.add(k)
        spots.append([r['tx_lat'], r['tx_lon'], r['rx_lat'], r['rx_lon'], r['snr'], r['distance'],
                      r['tx_sign'], r['rx_sign'], r['time'][11:16]])
    name = {-1: '2200 m', 0: '630 m', 1: '160 m', 3: '80 m', 5: '60 m', 7: '40 m', 10: '30 m', 14: '20 m',
            18: '17 m', 21: '15 m', 24: '12 m', 28: '10 m'}[band]
    return dict(band=band, band_name=name, inside=inside, minutes=minutes, spots=spots, source='wspr.live')


_tz = globals().get('_tz')


def tz_location(name):
    """Approximate coordinates for an IANA time zone (its principal city, from the tz database's
    zone.tab, bundled with Python's tzdata). Used when the browser won't share a location."""
    global _tz
    if _tz is None:
        import importlib.resources
        txt = importlib.resources.files('tzdata').joinpath('zoneinfo', 'zone.tab').read_text(encoding='utf-8')
        _tz = {}
        for l in txt.splitlines():
            if l.startswith('#') or not l.strip():
                continue
            f = l.split('\t')
            c = f[1]
            i = max(c.rfind('+'), c.rfind('-'))
            la, lo = c[:i], c[i:]

            def dms(v, degw):
                sg = -1 if v[0] == '-' else 1
                v = v[1:]
                d, m, sec = int(v[:degw]), int(v[degw:degw + 2]), int(v[degw + 2:] or 0)
                return sg * (d + m / 60 + sec / 3600)
            _tz[f[2]] = (round(dms(la, 2), 3), round(dms(lo, 3), 3))
    return _tz.get(name)


# ----------------------------------------------------------------------------- PSK Reporter
# PSK Reporter asks automated clients to query no more than once every five minutes, so there is one
# upstream query per 5 minutes at most, whatever the page asks for; each band's answer is kept 10 minutes.
PSK_MIN_INTERVAL, PSK_TTL = 300, 600
_psk = globals().get('_psk') or {'last': 0.0, 'bands': {}}


def maidenhead(loc):
    """Centre of a Maidenhead locator (2, 4, 6 or 8 characters)."""
    loc = (loc or '').strip()
    if len(loc) < 2 or not loc[:2].isalpha():
        return None
    loc = loc[:2].upper() + loc[2:4] + loc[4:6].lower() + loc[6:8]
    lon, lat, w, h = -180.0, -90.0, 20.0, 10.0
    lon += (ord(loc[0]) - 65) * w
    lat += (ord(loc[1]) - 65) * h
    if len(loc) >= 4 and loc[2:4].isdigit():
        w, h = w / 10, h / 10
        lon += int(loc[2]) * w
        lat += int(loc[3]) * h
        if len(loc) >= 6 and loc[4:6].isalpha():
            w, h = w / 24, h / 24
            lon += (ord(loc[4]) - 97) * w
            lat += (ord(loc[5]) - 97) * h
            if len(loc) >= 8 and loc[6:8].isdigit():
                w, h = w / 10, h / 10
                lon += int(loc[6]) * w
                lat += int(loc[7]) * h
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        return None
    return round(lat + h / 2, 3), round(lon + w / 2, 3)


PSK_NAMES = {-1: '2200 m', 0: '630 m', 1: '160 m', 3: '80 m', 5: '60 m', 7: '40 m', 10: '30 m', 14: '20 m',
             18: '17 m', 21: '15 m', 24: '12 m', 28: '10 m'}
PSK_ROTATION = [14, 7, 10, 21, 18, 3, 28, 24, 1, 5]     # busiest bands first
_psk.update(want={}, active=0.0)


def _psk_fetch(band):
    import xml.etree.ElementTree as ET
    lo, hi = next((b[1], b[2]) for b in WSPR_BANDS if b[0] == band)
    with _lock:
        _psk['last'] = time.time()
    url = 'https://retrieve.pskreporter.info/query?' + urllib.parse.urlencode(dict(
        flowStartSeconds=-900, frange='%d-%d' % (lo * 1000, hi * 1000), rptlimit=3000, noactive=1))
    raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
    now = time.time()
    seen, reps, modes = set(), [], {}
    for r in ET.fromstring(raw).iter('receptionReport'):
        a = r.attrib
        s_, d = maidenhead(a.get('senderLocator')), maidenhead(a.get('receiverLocator'))
        if not s_ or not d:
            continue
        k = (a.get('senderCallsign'), a.get('receiverCallsign'))
        if k in seen:
            continue
        seen.add(k)
        m = a.get('mode', '?')
        modes[m] = modes.get(m, 0) + 1
        snr = a.get('sNR')
        reps.append([s_[0], s_[1], d[0], d[1], int(snr) if snr not in (None, '') else None, m, k[0], k[1],
                     round(float(a.get('frequency', 0)) / 1000, 1), int(now - float(a.get('flowStartSeconds', now)))])
    data = dict(band=band, band_name=PSK_NAMES[band], reports=reps,
                modes=dict(sorted(modes.items(), key=lambda x: -x[1])), minutes=15,
                source='PSK Reporter (pskreporter.info, Philip Gladstone)')
    with _lock:
        _psk['bands'][band] = dict(fetched=time.time(), data=data)
    return data


def psk_want(khz):
    """The page asks for this band (layer on, or tuned there): fetch it next."""
    band, _ = wspr_band_for(khz)
    with _lock:
        _psk['want'][band] = time.time()
        _psk['active'] = time.time()
    return band


def psk_background():
    """One query per 5 minutes, as PSK Reporter asks, while the page is open (asked within 15 min):
    the band you're on if it's over 5 min old, otherwise the stalest band in PSK_ROTATION. Every band's
    last result is kept, so turning the layer on or changing band shows data at once."""
    while True:
        time.sleep(5)
        with _lock:
            due = time.time() - _psk['last'] >= PSK_MIN_INTERVAL
            idle = time.time() - _psk['active'] > 900
            wanted = sorted(_psk['want'].items(), key=lambda x: -x[1])
            have = {b: v['fetched'] for b, v in _psk['bands'].items()}
        if not due or idle:
            continue
        band = None
        for b, t in wanted:
            if time.time() - t < 900 and time.time() - have.get(b, 0) > PSK_MIN_INTERVAL:
                band = b
                break
        if band is None:
            band = min(PSK_ROTATION, key=lambda b: have.get(b, 0))
        try:
            _psk_fetch(band)
        except Exception:
            with _lock:
                _psk['last'] = time.time()      # back off a full interval after an error too


def pskreporter(khz):
    band = psk_want(khz)
    _, inside = wspr_band_for(khz)
    now = time.time()
    with _lock:
        hit = _psk['bands'].get(band)
        due = now - _psk['last'] >= PSK_MIN_INTERVAL
    if not hit and due:                         # nothing yet for this band and the window is open: fetch now
        _psk_fetch(band)
        with _lock:
            hit = _psk['bands'].get(band)
    if not hit:
        with _lock:
            wait = max(0, PSK_MIN_INTERVAL - (now - _psk['last']))
        return dict(band=band, band_name=PSK_NAMES[band], inside=inside, reports=[], modes={}, wait_s=round(wait))
    return dict(hit['data'], age_s=round(now - hit['fetched']), inside=inside)
