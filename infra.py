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
MAX_AREA_DEG2 = 2.5          # about 150 x 180 km at mid latitudes; larger views must zoom in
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

_cache, _lock, _net = {}, threading.Lock(), threading.Lock()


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


_pending = {}


def _area(s, w, n, e):
    """All six layers for one area in a single Overpass query, cached a day."""
    key = (s, w, n, e)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < 86400:
            return hit[1]
        ev = _pending.get(key)
        if ev is None:
            ev = _pending[key] = threading.Event(); owner = True
        else:
            owner = False
    if not owner:                                   # another layer is already fetching this area
        ev.wait(400)
        with _lock:
            hit = _cache.get(key)
        return hit[1] if hit else {'error': 'OpenStreetMap (Overpass) did not answer'}
    try:
        bbox = '(%.3f,%.3f,%.3f,%.3f)' % (s, w, n, e)
        stmts = [x for _, qs in KINDS.values() for x in qs]
        q = '[out:json][timeout:120];(' + ''.join(x + bbox + ';' for x in stmts) + ');out center tags 8000;'
        raw, err = None, None
        with _net:                                  # one Overpass query at a time
            for url in URLS + URLS[:1]:             # the main server, its mirrors, then the main one again
                if err and url == URLS[0]:
                    time.sleep(10)
                try:
                    req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': q}).encode(), headers=UA)
                    raw = json.load(urllib.request.urlopen(req, timeout=150))
                    break
                except urllib.error.HTTPError as x:
                    err = 'busy (HTTP %d)' % x.code
                except Exception as x:
                    err = 'no answer (%s)' % x
        if raw is None:
            return {'error': 'OpenStreetMap (Overpass) is %s; try again in a minute' % err}
        by = {k: [] for k in KINDS}
        seen = set()
        for el in raw.get('elements', []):
            la = el.get('lat', (el.get('center') or {}).get('lat'))
            lo = el.get('lon', (el.get('center') or {}).get('lon'))
            if la is None or (el['type'], el['id']) in seen:
                continue
            seen.add((el['type'], el['id']))
            t = el.get('tags', {})
            name = t.get('name') or t.get('callsign') or t.get('ref') or t.get('operator') or ''
            pt = [round(la, 5), round(lo, 5), name[:80], _desc(t), '%s/%d' % (el['type'], el['id'])]
            for k in _kinds_of(t):
                by[k].append(pt)
        d = {'by': by, 'truncated': len(seen) >= 8000}
        with _lock:
            _cache[key] = (time.time(), d)
        return d
    finally:
        with _lock:
            _pending.pop(key, None)
        ev.set()


def features(kind, s, w, n, e):
    if kind not in KINDS:
        return {'error': 'unknown layer'}
    s, w, n, e = _snap(s, w, n, e)
    if (n - s) * (e - w) > MAX_AREA_DEG2:
        return {'zoom_in': True, 'label': KINDS[kind][0]}
    a = _area(s, w, n, e)
    if 'error' in a:
        return a
    return {'label': KINDS[kind][0], 'bbox': [s, w, n, e], 'points': a['by'][kind], 'truncated': a['truncated']}


if __name__ == '__main__':
    import sys
    k = sys.argv[1] if len(sys.argv) > 1 else 'broadcast'
    r = features(k, 39.5, -105.5, 40.5, -104.5)
    print(r.get('error') or '%d %s' % (len(r['points']), r['label']))
    for p in r.get('points', [])[:5]:
        print(p)
