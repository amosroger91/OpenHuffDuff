"""E-logbook: every callsign the decoders hear, with frequency, mode, time and the receiver that heard it.

One entry per station heard on one channel through one receiver: hearing the same callsign again on the
same frequency (within 1 kHz) through the same receiver within 10 minutes adds to that entry (count, last
heard) instead of starting a new one. Kept in data/logbook.json; exports to CSV and ADIF (an SWL log:
these are stations heard, not contacts made).
"""
import csv
import io
import json
import os
import sys
import threading
import time

import callsigns

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, 'data', 'logbook.json')
MERGE_S, MERGE_KHZ = 600, 1.0

_lock = globals().get('_lock') or threading.Lock()
_entries = None                     # (re)read from disk on load and on every hot reload
_dirty = globals().get('_dirty', [False])


def _load():
    global _entries
    if _entries is None:
        try:
            with open(PATH, encoding='utf-8') as f:
                _entries = json.load(f)
        except (OSError, ValueError):
            _entries = []
            threading.Thread(target=_backfill, daemon=True).start()
    return _entries


def _backfill():
    """First run: start the log from the channel transcripts already on disk."""
    import glob
    time.sleep(1)
    rows = []
    for fn in glob.glob(os.path.join(HERE, 'data', 'transcripts', '*.jsonl')):
        try:
            with open(fn, encoding='utf-8') as f:
                for ln in f:
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    if r.get('calls'):
                        rows.append(r)
        except OSError:
            pass
    rows.sort(key=lambda r: r.get('t', 0))
    for r in rows:
        rx = r.get('rx')
        host = rx if isinstance(rx, str) else None
        for c in r['calls']:
            observe(c, r['freq'], r.get('mode'), r.get('kind'), r.get('text', ''), host=host, at=r.get('t'),
                    rxpos=rx if isinstance(rx, list) and len(rx) == 2 else None)


def _save_soon():
    if _dirty[0]:
        return
    _dirty[0] = True

    def later():
        time.sleep(3)
        with _lock:
            _dirty[0] = False
            data = list(_entries)
        try:
            os.makedirs(os.path.dirname(PATH), exist_ok=True)
            tmp = PATH + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, PATH)
        except OSError:
            pass
    threading.Thread(target=later, daemon=True).start()


def _rx_info(host):
    """Name and position of a receiver, from the server's receiver list."""
    try:
        for r in sys.modules['__main__'].receivers():
            if r.get('host') == host:
                return dict(rx_name=r.get('name'), rx_lat=r.get('lat'), rx_lon=r.get('lon'))
    except Exception:
        pass
    return {}


def band(khz):
    for lo, hi, b in ((1800, 2000, '160m'), (3500, 4000, '80m'), (5330, 5410, '60m'), (7000, 7300, '40m'),
                      (10100, 10150, '30m'), (14000, 14350, '20m'), (18068, 18168, '17m'), (21000, 21450, '15m'),
                      (24890, 24990, '12m'), (28000, 29700, '10m')):
        if lo <= khz <= hi:
            return b
    for lo, hi, b in ((2300, 2495, '120m'), (3200, 3400, '90m'), (4750, 5060, '60m'), (5900, 6200, '49m'),
                      (7300, 7450, '41m'), (9400, 9900, '31m'), (11600, 12100, '25m'), (13570, 13870, '22m'),
                      (15100, 15800, '19m'), (17480, 17900, '16m'), (21450, 21850, '13m'), (25670, 26100, '11m')):
        if lo <= khz <= hi:
            return b
    return ''


def observe(call, freq, mode, kind, text, host=None, at=None, rxpos=None):
    """Note one hearing of call. Called by the decoder for every callsign in a decoded line."""
    if not call or not freq or os.environ.get('OHD_NO_LOG'):
        return
    now = at or time.time()
    with _lock:
        L = _load()
        for e in reversed(L[-400:]):
            if (e['call'] == call and e.get('rx_host') == host and abs(e['freq'] - freq) <= MERGE_KHZ
                    and now - e['last'] <= MERGE_S):
                e.update(last=now, count=e['count'] + 1)
                if text and len(e.get('heard', [])) < 3 and text not in e.get('heard', []):
                    e.setdefault('heard', []).append(text[:200])
                _save_soon()
                return
        e = dict(id='%d-%s' % (now * 1000, call), call=call, first=now, last=now, count=1, freq=round(freq, 3),
                 band=band(freq), mode=mode, kind=kind, rx_host=host, heard=[text[:200]] if text else [])
        e.update(_rx_info(host) if host else {})
        if rxpos and 'rx_lat' not in e:
            e.update(rx_lat=rxpos[0], rx_lon=rxpos[1])
        L.append(e)
        _save_soon()

    def look():                                   # where the station is (cached by callsigns)
        try:
            loc = callsigns.locate(call) or {}
            with _lock:
                e.update({k: loc.get(k) for k in ('country', 'name', 'city', 'grid', 'lat', 'lon', 'lic', 'uls', 'how')
                          if loc.get(k) not in (None, '')})
            _save_soon()
        except Exception:
            pass
    threading.Thread(target=look, daemon=True).start()


def add_manual(call, freq, mode, host=None, note='', at=None):
    """An entry the user writes in by hand (something the decoder missed)."""
    call = (call or '').strip().upper()
    if not call or not freq:
        raise ValueError('call and frequency are needed')
    now = float(at or time.time())
    e = dict(id='%d-%s-m' % (now * 1000, call), call=call, first=now, last=now, count=1, freq=round(float(freq), 3),
             band=band(float(freq)), mode=(mode or '').lower() or None, kind='manual', rx_host=host or None,
             heard=[note.strip()[:200]] if note and note.strip() else [], manual=True)
    e.update(_rx_info(host) if host else {})
    with _lock:
        _load().append(e)
        _save_soon()

    def look():
        try:
            loc = callsigns.locate(call) or {}
            with _lock:
                e.update({k: loc.get(k) for k in ('country', 'name', 'city', 'grid', 'lat', 'lon', 'lic', 'uls', 'how')
                          if loc.get(k) not in (None, '')})
            _save_soon()
        except Exception:
            pass
    threading.Thread(target=look, daemon=True).start()
    return e


def remove(eid):
    """Take an entry out of the log; returns it so the page can offer Undo."""
    with _lock:
        L = _load()
        for i, e in enumerate(L):
            if e.get('id') == eid:
                L.pop(i)
                _save_soon()
                return e
    return None


def reset():
    """Empty the log. The old log is kept as data/logbook-backup-<UTC time>.json first, so it can be
    put back by hand. Returns (number of entries removed, backup file name or None)."""
    with _lock:
        L = _load()
        n, name = len(L), None
        if n:
            name = 'logbook-backup-%s.json' % time.strftime('%Y%m%d-%H%M%S', time.gmtime())
            with open(os.path.join(os.path.dirname(PATH), name), 'w', encoding='utf-8') as f:
                json.dump(L, f, ensure_ascii=False)
        L.clear()
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        with open(PATH, 'w', encoding='utf-8') as f:    # an empty file, so the log isn't rebuilt from transcripts
            json.dump([], f)
    return n, name


def restore(e):
    """Put back an entry that was just removed (Undo)."""
    if not isinstance(e, dict) or not e.get('id') or not e.get('call'):
        raise ValueError('not a log entry')
    with _lock:
        L = _load()
        if not any(x.get('id') == e['id'] for x in L):
            L.append(e)
            L.sort(key=lambda x: x.get('first', 0))
            _save_soon()
    return e


DIGITAL = {'ft8': 'FT8', 'ft4': 'FT4', 'wspr': 'WSPR', 'psk31': 'PSK31', 'rtty': 'RTTY', 'js8': 'JS8'}


def op_mode(e):
    """What was actually on the air, for people: 'FT8 (digital)', 'SSB voice (USB)', 'CW', 'AM'...
    The receiver's own mode (e['mode']) stays as it is, for tuning back to it."""
    k, m = (e.get('kind') or '').lower(), (e.get('mode') or '').lower()
    if k in DIGITAL:
        return '%s (digital)' % DIGITAL[k]
    if m in DIGITAL:                                 # hand-written entries pick the mode itself
        return '%s (digital)' % DIGITAL[m]
    if k == 'cw' or m == 'cw':
        return 'CW'
    if m in ('usb', 'lsb'):
        return 'SSB voice (%s)' % m.upper()
    if m in ('am', 'amn'):
        return 'AM voice'
    if m == 'nbfm':
        return 'FM voice'
    return m.upper()


def entries(q='', limit=2000):
    q = (q or '').strip().lower()
    with _lock:
        L = [dict(e, op_mode=op_mode(e)) for e in _load()]
    if q:
        L = [e for e in L if q in ' '.join(str(e.get(k) or '') for k in
                                           ('call', 'freq', 'mode', 'op_mode', 'kind', 'band', 'rx_name', 'rx_host', 'country', 'city', 'name')).lower()
             or any(q in h.lower() for h in e.get('heard', []))]
    L.sort(key=lambda e: -e['last'])
    return L[:limit]


def stations(q=''):
    """One row per callsign: first/last heard, how often, bands, modes, receivers."""
    by = {}
    for e in entries(q, limit=100000):
        s = by.setdefault(e['call'], dict(call=e['call'], first=e['first'], last=e['last'], count=0, entries=0,
                                          bands=set(), modes=set(), receivers=set(), country=e.get('country'),
                                          city=e.get('city'), name=e.get('name'), grid=e.get('grid'), uls=e.get('uls'),
                                          lic=e.get('lic'), lat=e.get('lat'), lon=e.get('lon')))
        s['first'], s['last'] = min(s['first'], e['first']), max(s['last'], e['last'])
        s['count'] += e['count']
        s['entries'] += 1
        s['bands'].add(e.get('band') or '%.0f kHz' % e['freq'])
        s['modes'].add(op_mode(e))
        s['receivers'].add(e.get('rx_name') or e.get('rx_host') or '?')
    out = []
    for s in by.values():
        out.append(dict(s, bands=sorted(x for x in s['bands'] if x), modes=sorted(x for x in s['modes'] if x),
                        receivers=sorted(s['receivers'])))
    return sorted(out, key=lambda s: -s['last'])


def _utc(t, fmt):
    return time.strftime(fmt, time.gmtime(t))


def to_csv(q=''):
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow(['first_heard_utc', 'last_heard_utc', 'callsign', 'freq_khz', 'band', 'mode', 'decoded_as', 'times_heard',
                'country', 'location', 'grid', 'receiver', 'receiver_host', 'receiver_lat', 'receiver_lon', 'heard'])
    for e in sorted(entries(q, 100000), key=lambda e: e['first']):
        w.writerow([_utc(e['first'], '%Y-%m-%d %H:%M:%S'), _utc(e['last'], '%Y-%m-%d %H:%M:%S'), e['call'], e['freq'],
                    e.get('band', ''), op_mode(e), e.get('kind', ''), e['count'], e.get('country', ''),
                    ', '.join(x for x in (e.get('name'), e.get('city')) if x), e.get('grid', ''), e.get('rx_name', ''),
                    e.get('rx_host', ''), e.get('rx_lat', ''), e.get('rx_lon', ''), ' | '.join(e.get('heard', []))])
    return b.getvalue()


def _adif_mode(e):
    k, m = (e.get('kind') or '').lower(), (e.get('mode') or '').lower()
    for x in (k, m):
        if x in ('ft8', 'rtty', 'wspr', 'js8'):
            return x.upper(), None
        if x == 'ft4':
            return 'MFSK', 'FT4'
        if x == 'psk31':
            return 'PSK', 'PSK31'
    if k == 'cw' or m == 'cw':
        return 'CW', None
    if m in ('usb', 'lsb'):
        return 'SSB', m.upper()
    if m in ('am', 'amn'):
        return 'AM', None
    if m == 'nbfm':
        return 'FM', None
    return m.upper() or 'AM', None


def to_adif(q=''):
    def f(tag, v):
        v = str(v)
        return '<%s:%d>%s ' % (tag, len(v.encode('utf-8')), v)
    out = ['OpenHuffDuff e-logbook: stations heard (SWL log, not contacts).\n',
           f('ADIF_VER', '3.1.4'), f('PROGRAMID', 'OpenHuffDuff'), f('CREATED_TIMESTAMP', _utc(time.time(), '%Y%m%d %H%M%S')), '<EOH>\n']
    try:
        import station
        me = station.get()
    except Exception:
        me = {}
    for e in sorted(entries(q, 100000), key=lambda e: e['first']):
        mode, sub = _adif_mode(e)
        r = [f('CALL', e['call']), f('QSO_DATE', _utc(e['first'], '%Y%m%d')), f('TIME_ON', _utc(e['first'], '%H%M%S')),
             f('TIME_OFF', _utc(e['last'], '%H%M%S')), f('FREQ', '%.6f' % (e['freq'] / 1000)), f('MODE', mode), f('SWL', 'Y')]
        if me.get('call'):
            r += [f('STATION_CALLSIGN', me['call']), f('OPERATOR', me['call'])]
        if me.get('grid'):
            r.append(f('MY_GRIDSQUARE', me['grid']))
        if sub:
            r.append(f('SUBMODE', sub))
        if e.get('band') and e['band'].endswith('m') and e['band'] in ('160m', '80m', '60m', '40m', '30m', '20m', '17m', '15m', '12m', '10m'):
            r.append(f('BAND', e['band']))
        if e.get('country'):
            r.append(f('COUNTRY', e['country']))
        if e.get('grid'):
            r.append(f('GRIDSQUARE', e['grid']))
        if e.get('name'):
            r.append(f('NAME', e['name']))
        note = 'heard %dx via %s' % (e['count'], e.get('rx_name') or e.get('rx_host') or 'KiwiSDR')
        if e.get('heard'):
            note += ': ' + e['heard'][0]
        r.append(f('COMMENT', note.replace('\n', ' ')[:250]))
        out.append(''.join(r) + '<EOR>\n')
    return ''.join(out)
