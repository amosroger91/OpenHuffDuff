"""Your own station: callsign and location, set in the page (⚙ My station). Kept only in data/station.json on
this computer; never sent to any outside service. Used for the "you" marker and nearest receiver at start-up,
distances on the map, the QSL cards, and the ADIF export (STATION_CALLSIGN / MY_GRIDSQUARE)."""
import json
import os
import re
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, 'data', 'station.json')
_lock = threading.Lock()
CALL_RE = re.compile(r'^[A-Z0-9]{1,3}[0-9][A-Z0-9]{0,4}[A-Z](?:/[A-Z0-9]{1,4})?$|^[A-Z0-9]+/[A-Z0-9]{1,3}[0-9][A-Z0-9]{0,4}[A-Z]$')


def grid_to_latlon(g):
    """Centre of a Maidenhead square (4, 6 or 8 characters)."""
    g = g.strip().upper()
    if not re.fullmatch(r'[A-R]{2}[0-9]{2}(?:[A-X]{2}(?:[0-9]{2})?)?', g):
        return None
    lon = (ord(g[0]) - 65) * 20 - 180; lat = (ord(g[1]) - 65) * 10 - 90
    lon += int(g[2]) * 2; lat += int(g[3])
    w, h = 2.0, 1.0
    if len(g) >= 6:
        w, h = 2 / 24, 1 / 24
        lon += (ord(g[4]) - 65) * w; lat += (ord(g[5]) - 65) * h
    if len(g) == 8:
        w, h = w / 10, h / 10
        lon += int(g[6]) * w; lat += int(g[7]) * h
    return round(lat + h / 2, 5), round(lon + w / 2, 5)


def latlon_to_grid(lat, lon):
    lon += 180; lat += 90
    a = chr(65 + int(lon // 20)) + chr(65 + int(lat // 10))
    a += str(int(lon % 20 // 2)) + str(int(lat % 10 // 1))
    a += chr(97 + int(lon % 2 / (2 / 24))) + chr(97 + int(lat % 1 / (1 / 24)))
    return a[:4].upper() + a[4:]


def get():
    try:
        with open(PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(d):
    """d: {call, name, grid} or {call, name, lat, lon}. Returns the stored record, or raises ValueError."""
    out = {}
    call = (d.get('call') or '').strip().upper()
    if call:
        if not CALL_RE.match(call):
            raise ValueError("That doesn't look like a callsign (for example K1ABC or VE3/G4XYZ).")
        out['call'] = call
    name = (d.get('name') or '').strip()[:60]
    if name:
        out['name'] = name
    lat, lon = d.get('lat'), d.get('lon')
    grid = (d.get('grid') or '').strip()
    if lat not in (None, '') and lon not in (None, ''):
        lat, lon = float(lat), float(lon)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError('Latitude must be -90..90 and longitude -180..180.')
        out.update(lat=round(lat, 4), lon=round(lon, 4), grid=latlon_to_grid(lat, lon))
    elif grid:
        ll = grid_to_latlon(grid)
        if not ll:
            raise ValueError('A grid square looks like EN52 or EN52wd.')
        out.update(lat=ll[0], lon=ll[1], grid=grid[:4].upper() + grid[4:].lower())
    with _lock:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        with open(PATH, 'w', encoding='utf-8') as f:
            json.dump(out, f, indent=1)
    return out
