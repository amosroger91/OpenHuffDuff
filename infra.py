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
MAX_AREA_DEG2 = 6.0          # about 250 x 250 km at mid latitudes; larger views must zoom in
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


def features(kind, s, w, n, e):
    if kind not in KINDS:
        return {'error': 'unknown layer'}
    s, w, n, e = _snap(s, w, n, e)
    if (n - s) * (e - w) > MAX_AREA_DEG2:
        return {'zoom_in': True, 'label': KINDS[kind][0]}
    key = (kind, s, w, n, e)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < 86400:
            return hit[1]
    bbox = '(%.3f,%.3f,%.3f,%.3f)' % (s, w, n, e)
    q = '[out:json][timeout:80];(' + ''.join(x + bbox + ';' for x in KINDS[kind][1]) + ');out center tags 2000;'
    raw, err = None, None
    with _net:                                      # one Overpass query at a time
        for url in URLS + URLS[:1]:                 # the main server, its mirrors, then the main one again
            if err and url == URLS[0]:
                time.sleep(10)
            try:
                req = urllib.request.Request(url, data=urllib.parse.urlencode({'data': q}).encode(), headers=UA)
                raw = json.load(urllib.request.urlopen(req, timeout=90))
                break
            except urllib.error.HTTPError as x:
                err = 'busy (HTTP %d)' % x.code
            except Exception as x:
                err = 'no answer (%s)' % x
    if raw is None:
        return {'error': 'OpenStreetMap (Overpass) is %s; try again in a minute' % err}
    pts, seen = [], set()
    for el in raw.get('elements', []):
        la = el.get('lat', (el.get('center') or {}).get('lat'))
        lo = el.get('lon', (el.get('center') or {}).get('lon'))
        if la is None or (el['type'], el['id']) in seen:
            continue
        seen.add((el['type'], el['id']))
        t = el.get('tags', {})
        name = t.get('name') or t.get('callsign') or t.get('ref') or t.get('operator') or ''
        pts.append([round(la, 5), round(lo, 5), name[:80], _desc(t), '%s/%d' % (el['type'], el['id'])])
    d = {'label': KINDS[kind][0], 'bbox': [s, w, n, e], 'points': pts, 'truncated': len(pts) >= 2000}
    with _lock:
        _cache[key] = (time.time(), d)
    return d


if __name__ == '__main__':
    import sys
    k = sys.argv[1] if len(sys.argv) > 1 else 'broadcast'
    r = features(k, 39.5, -105.5, 40.5, -104.5)
    print(r.get('error') or '%d %s' % (len(r['points']), r['label']))
    for p in r.get('points', [])[:5]:
        print(p)
