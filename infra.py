"""Transmitting infrastructure from OpenStreetMap, for the map's optional layers.

Uses the public Overpass API (https://overpass-api.de), which needs no key. Results are cached a day per
area, and only one query runs at a time, as its usage policy asks. Only what volunteers have mapped in
OpenStreetMap shows up: coverage is good for big broadcast masts, airports and public services, and
patchy for cell sites and small installations.

For amateur radio this shows clubs, repeaters and shared stations, not where individual licensees live.
"""
import json, math, threading, time, urllib.parse, urllib.request

URLS = ['https://overpass-api.de/api/interpreter', 'https://lz4.overpass-api.de/api/interpreter',
        'https://z.overpass-api.de/api/interpreter']
UA = {'User-Agent': 'OpenHuffDuff/1.0 (local SDR tool)'}
MAX_TILES = 12               # 0.5 deg tiles in one view (about 150 x 200 km); larger views must zoom in
STEP = 0.5                   # areas snap to this grid so nearby views share the cache

KINDS = {
    'broadcast': ('Broadcast and communication towers', [
        'nwr["man_made"~"^(mast|tower)$"]["tower:type"~"communication|broadcast|radar"]',
        'nwr["communication:radio"="yes"]', 'nwr["communication:television"="yes"]',
        'nwr["communication:microwave"="yes"]',
        'nwr["man_made"="antenna"]',
        'nwr["man_made"="monitoring_station"]["monitoring:radio"]',
    ]),
    'cell': ('Cell sites', [
        'nwr["communication:mobile_phone"]',
        'nwr["telecom"="antenna"]',
        'nwr["tower:type"="communication"]["operator"~"Verizon|AT&T|T-Mobile|Sprint|US Cellular|Vodafone|Orange|Telekom|O2|EE|Three|Rogers|Bell|Telus|Telstra|Optus|Movistar|Claro|TIM|Airtel|Jio|American Tower|Crown Castle|SBA|Cellnex",i]',
    ]),
    'military': ('Military sites (as publicly mapped)', [
        'nwr["landuse"="military"]',
        'nwr["military"~"^(base|airfield|naval_base|barracks|office|range|training_area|bunker)$"]',
    ]),
    'public': ('Public services and municipalities', [
        'nwr["amenity"~"^(police|fire_station|townhall)$"]',
        'nwr["emergency"="ambulance_station"]',
        'nwr["office"="government"]["government"~"emergency|police|fire|public_safety"]',
    ]),
    'air': ('Airports and air traffic', [
        'nwr["aeroway"~"^(aerodrome|heliport)$"]',
        'nwr["aeroway"="navigationaid"]',
        'nwr["man_made"="beacon"]',
    ]),
    'ham': ('Amateur radio clubs and repeaters', [
        'nwr["club"="amateur_radio"]',
        'nwr["man_made"~"^(mast|tower|antenna)$"]["communication:amateur_radio"]',
        'nwr["man_made"~"^(mast|tower|antenna)$"]["communication:radio_amateur"="yes"]',
        'nwr["repeater"~"."]',
    ]),
}

_cache = globals().get('_cache', {}); _lock = globals().get('_lock') or threading.Lock()   # kept across hot reloads
_net = globals().get('_net') or threading.Lock()


def _snap(s, w, n, e):
    f = lambda x: math.floor(x / STEP) * STEP
    c = lambda x: math.ceil(x / STEP) * STEP
    return max(-90.0, f(s)), max(-180.0, f(w)), min(90.0, c(n)), min(180.0, c(e))


def _desc(t):
    out = []
    for k in ('operator', 'owner', 'tower:type', 'military', 'aeroway', 'amenity', 'emergency', 'government',
              'frequency', 'communication:radio', 'communication:television', 'communication:mobile_phone',
              'repeater', 'callsign', 'height', 'ele', 'iata', 'icao', 'navigationaid', 'website'):
        if t.get(k):
            out.append('%s: %s' % (k.replace('communication:', '').replace('_', ' '), t[k][:80]))
    return out[:8]


import re as _re
_CARRIERS = _re.compile(r'Verizon|AT&T|T-Mobile|Sprint|US Cellular|Vodafone|Orange|Telekom|O2|EE|Three|Rogers|Bell|'
                        r'Telus|Telstra|Optus|Movistar|Claro|TIM|Airtel|Jio|American Tower|Crown Castle|SBA|Cellnex', _re.I)


def _kinds_of(t):
    """Which layers an OpenStreetMap object belongs to (mirrors the queries in KINDS)."""
    k = set()
    mm, tt = t.get('man_made', ''), t.get('tower:type', '')
    if (mm in ('mast', 'tower') and _re.search('communication|broadcast|radar', tt)) or mm == 'antenna' \
            or t.get('communication:radio') == 'yes' or t.get('communication:television') == 'yes' \
            or t.get('communication:microwave') == 'yes' or (mm == 'monitoring_station' and t.get('monitoring:radio')):
        k.add('broadcast')
    if t.get('communication:mobile_phone') or t.get('telecom') == 'antenna' \
            or (tt == 'communication' and _CARRIERS.search(t.get('operator', ''))):
        k.add('cell')
    if t.get('landuse') == 'military' or t.get('military') in ('base', 'airfield', 'naval_base', 'barracks', 'office',
                                                               'range', 'training_area', 'bunker'):
        k.add('military')
    if t.get('amenity') in ('police', 'fire_station', 'townhall') or t.get('emergency') == 'ambulance_station' \
            or (t.get('office') == 'government' and _re.search('emergency|police|fire|public_safety', t.get('government', ''))):
        k.add('public')
    if t.get('aeroway') in ('aerodrome', 'heliport', 'navigationaid') or mm == 'beacon':
        k.add('air')
    if t.get('club') == 'amateur_radio' or t.get('repeater') \
            or (mm in ('mast', 'tower', 'antenna') and (t.get('communication:amateur_radio') or t.get('communication:radio_amateur') == 'yes')):
        k.add('ham')
    return k


# ------------------------------------------------------------------ tile cache (memory + disk)
# The world is cut into STEP x STEP degree tiles. Each tile's objects are kept in memory and in
# data/osm/, for TILE_TTL; a view is assembled from its tiles, and only missing ones are fetched.
import os
TILE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'osm')
TILE_TTL = 30 * 86400
_tiles = globals().get('_tiles', {})   # (lat0, lon0) -> (fetched_at, {kind: [points]})
_queue = globals().get('_queue', []); _queued = globals().get('_queued', set())
_wake = globals().get('_wake') or threading.Condition()
_status = globals().get('_status') or {'fetching': None, 'error': None}


def _tkey(la, lo):
    return (round(math.floor(la / STEP) * STEP, 3), round(math.floor(lo / STEP) * STEP, 3))


def _tiles_in(s, w, n, e):
    s, w, n, e = _snap(s, w, n, e)
    out, la = [], s
    while la < n - 1e-9:
        lo = w
        while lo < e - 1e-9:
            out.append((round(la, 3), round(lo, 3)))
            lo += STEP
        la += STEP
    return out


def _tile_path(k):
    return os.path.join(TILE_DIR, '%+08.3f_%+09.3f.json' % k)


def _get_tile(k):
    with _lock:
        t = _tiles.get(k)
    if t and time.time() - t[0] < TILE_TTL:
        return t[1]
    try:
        with open(_tile_path(k), encoding='utf-8') as f:
            d = json.load(f)
        if time.time() - d['t'] < TILE_TTL:
            with _lock:
                _tiles[k] = (d['t'], d['by'])
            return d['by']
    except (OSError, ValueError, KeyError):
        pass
    return None


def _fetch(keys):
    """One Overpass query for the rectangle around `keys`; every tile in that rectangle is stored."""
    s = min(k[0] for k in keys); w = min(k[1] for k in keys)
    n = max(k[0] for k in keys) + STEP; e = max(k[1] for k in keys) + STEP
    bbox = '(%.3f,%.3f,%.3f,%.3f)' % (s, w, n, e)
    stmts = [x for _, qs in KINDS.values() for x in qs]
    q = '[out:json][timeout:150];(' + ''.join(x + bbox + ';' for x in stmts) + ');out center tags;'
    raw, err = None, None
    with _net:                                      # one Overpass query at a time
        _status['fetching'] = [s, w, n, e]
        try:
            for url in URLS + URLS[:1]:             # the main server, its mirrors, then the main one again
                if err and url == URLS[0]:
                    time.sleep(10)
                try:
                    req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': q}).encode(), headers=UA)
                    raw = json.load(urllib.request.urlopen(req, timeout=180))
                    break
                except urllib.error.HTTPError as x:
                    err = 'busy (HTTP %d)' % x.code
                except Exception as x:
                    err = 'no answer (%s)' % x
        finally:
            _status['fetching'] = None
    if raw is None:
        _status['error'] = err
        return 'OpenStreetMap (Overpass) is %s; retrying shortly' % err
    _status['error'] = None
    now = time.time()
    by_tile = {k: {kk: [] for kk in KINDS} for k in _tiles_in(s, w, n, e)}
    seen = set()
    for el in raw.get('elements', []):
        la = el.get('lat', (el.get('center') or {}).get('lat'))
        lo = el.get('lon', (el.get('center') or {}).get('lon'))
        if la is None or (el['type'], el['id']) in seen:
            continue
        seen.add((el['type'], el['id']))
        tk = _tkey(la, lo)
        if tk not in by_tile:
            continue
        t = el.get('tags', {})
        name = t.get('name') or t.get('callsign') or t.get('ref') or t.get('operator') or ''
        pt = [round(la, 5), round(lo, 5), name[:80], _desc(t), '%s/%d' % (el['type'], el['id'])]
        for kind in _kinds_of(t):
            by_tile[tk][kind].append(pt)
    os.makedirs(TILE_DIR, exist_ok=True)
    for k, by in by_tile.items():
        with _lock:
            _tiles[k] = (now, by)
        try:
            tmp = _tile_path(k) + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump({'t': now, 'by': by}, f)
            os.replace(tmp, _tile_path(k))
        except OSError:
            pass
    return None


def _missing(keys):
    return [k for k in keys if _get_tile(k) is None]


def prefetch(s, w, n, e, ring=1):
    """Queue the tiles of a view, plus `ring` tiles around it, for background loading."""
    pad = ring * STEP
    keys = _tiles_in(s, w, n, e)
    if len(keys) > MAX_TILES:
        return {'queued': 0, 'zoom_in': True}
    near = [k for k in _tiles_in(s - pad, w - pad, n + pad, e + pad) if k not in keys]
    add = [k for k in _missing(keys) + _missing(near) if k not in _queued]
    with _wake:
        for k in add:
            _queue.append(k); _queued.add(k)
        _wake.notify()
    return {'queued': len(add), 'pending': len(_queued), 'fetching': _status['fetching'], 'error': _status['error']}


def _worker():
    """Background loader: takes queued tiles in rows of up to 6 (one query each), oldest view first."""
    while True:
        with _wake:
            while not _queue:
                _wake.wait()
            first = _queue[0]
            batch = [k for k in _queue if abs(k[0] - first[0]) < STEP * 2 - 1e-9 and abs(k[1] - first[1]) < STEP * 3 - 1e-9][:6]
        batch = [k for k in batch if _get_tile(k) is None]
        err = _fetch(batch) if batch else None
        with _wake:
            for k in batch or [first]:
                if k in _queued:
                    _queued.discard(k)
                    try:
                        _queue.remove(k)
                    except ValueError:
                        pass
            if err:                                 # put them back and back off
                for k in batch:
                    _queue.append(k); _queued.add(k)
        time.sleep(30 if err else 2)


if not globals().get('_worker_started'):          # one background loader, also after a hot reload
    _worker_started = True
    threading.Thread(target=lambda: _worker(), daemon=True).start()


def features(kind, s, w, n, e):
    if kind not in KINDS:
        return {'error': 'unknown layer'}
    keys = _tiles_in(s, w, n, e)
    if len(keys) > MAX_TILES:
        return {'zoom_in': True, 'label': KINDS[kind][0]}
    miss = _missing(keys)
    if miss:                                        # load what's in view now (the queue does the rest)
        err = _fetch(miss)
        if err and _missing(keys) == miss:
            return {'error': err}
    pts = []
    for k in keys:
        pts += (_get_tile(k) or {}).get(kind, [])
    return {'label': KINDS[kind][0], 'bbox': list(_snap(s, w, n, e)), 'points': pts, 'truncated': False}


if __name__ == '__main__':
    import sys
    k = sys.argv[1] if len(sys.argv) > 1 else 'broadcast'
    r = features(k, 39.5, -105.5, 40.5, -104.5)
    print(r.get('error') or '%d %s' % (len(r['points']), r['label']))
    for p in r.get('points', [])[:5]:
        print(p)
