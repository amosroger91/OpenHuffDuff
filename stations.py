#!/usr/bin/env python3
"""Known shortwave stations: who is on a frequency, where the transmitter is, and whether it's on air.

Sources (downloaded on first use, cached in data/, refreshed weekly):
  EiBi  http://www.eibispace.de/dx/  sked-<season>.csv: the volunteer-maintained schedule of
        broadcast and utility stations; README.TXT: language, country, target-area and
        transmitter-site codes (with coordinates).
  KiwiSDR TDoA reference list (jks-prv/Beagle_SDR_GPS, refs.cjson): exact coordinates of
        time-signal, VLF, utility and some broadcast stations.

Command line:  python stations.py 9955            stations on 9955 kHz, on air now first
               python stations.py --search wwv    find a station by name
               python stations.py --refresh       download the lists again
"""
import argparse
import calendar
import csv
import datetime as dt
import io
import json
import math
import os
import re
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
EIBI = 'http://www.eibispace.de/dx/'
REFS = 'https://raw.githubusercontent.com/jks-prv/Beagle_SDR_GPS/master/web/extensions/TDoA/refs.cjson'
MAX_AGE = 7 * 86400
UA = {'User-Agent': 'OpenHuffDuff/1.0 (local SDR tool)'}

def utcnow():
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


DAYS = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su']
MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
REF_KIND = {'v': 'VLF/LF', 'm': 'military', 'r': 'radar', 'a': 'aviation', 'w': 'marine',
            'b': 'broadcast', 'u': 'utility', 't': 'time signal'}
UTILITY_LANG = {'-CW': 'Morse', '-EC': 'empty carrier', '-HF': 'HFDL data', '-MX': 'music',
                '-TS': 'time signal', '-TY': 'teletype / data'}


# ----------------------------------------------------------------------------- download / cache

def season_codes(now=None):
    """EiBi seasons to try, newest first. A = summer (last Sunday of March to last Sunday of
    October), B = winter. B26 = winter 2026/27."""
    now = now or utcnow()

    def last_sunday(y, m):
        d = dt.date(y, m, calendar.monthrange(y, m)[1])
        return d - dt.timedelta(days=(d.weekday() + 1) % 7)
    y, d = now.year, now.date()
    if d >= last_sunday(y, 10):
        cur, prev = 'B%02d' % (y % 100), 'A%02d' % (y % 100)
    elif d >= last_sunday(y, 3):
        cur, prev = 'A%02d' % (y % 100), 'B%02d' % ((y - 1) % 100)
    else:
        cur, prev = 'B%02d' % ((y - 1) % 100), 'A%02d' % ((y - 1) % 100)
    return [cur, prev]


def _fetch(url, path):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        b = r.read()
    if len(b) < 1000:
        raise IOError('%s: response too short' % url)
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(b)
    os.replace(tmp, path)


def ensure_data(force=False, log=print):
    """Download the lists if missing or older than a week. Keeps the old copy when offline."""
    os.makedirs(DATA, exist_ok=True)
    stale = lambda p: force or not os.path.exists(p) or time.time() - os.path.getmtime(p) > MAX_AGE
    errors = []
    seasons = season_codes()
    have = [s for s in seasons if os.path.exists(os.path.join(DATA, 'sked-%s.csv' % s))]
    if force or not have or have[0] != seasons[0] and stale(os.path.join(DATA, 'sked-%s.csv' % have[0])) \
            or stale(os.path.join(DATA, 'sked-%s.csv' % have[0])):
        for s in seasons:
            try:
                _fetch(EIBI + 'sked-%s.csv' % s.lower(), os.path.join(DATA, 'sked-%s.csv' % s))
                log('downloaded EiBi schedule %s' % s)
                break
            except Exception as e:
                errors.append('EiBi %s: %s' % (s, e))
    for url, name in ((EIBI + 'README.TXT', 'eibi-README.TXT'), (REFS, 'kiwi-refs.cjson')):
        p = os.path.join(DATA, name)
        if stale(p):
            try:
                _fetch(url, p)
                log('downloaded %s' % name)
            except Exception as e:
                errors.append('%s: %s' % (name, e))
    return errors


# ----------------------------------------------------------------------------- parsing

COORD = re.compile(r"(\d{1,2})([NS])(\d{2})(?:'(\d{2}(?:\.\d+)?)[\"']?)?\s*-\s*0?(\d{1,3})([EW])(\d{2})(?:'(\d{2}(?:\.\d+)?)[\"']?)?")


def parse_coord(s):
    m = COORD.search(s)
    if not m:
        return None
    ld, lh, lm, ls, od, oh, om, os_ = m.groups()
    lat = int(ld) + int(lm) / 60 + float(ls or 0) / 3600
    lon = int(od) + int(om) / 60 + float(os_ or 0) / 3600
    if lat > 90 or lon > 180:
        return None
    return (-lat if lh == 'S' else lat, -lon if oh == 'W' else lon)


def _section(text, start, end):
    i = text.find(start)
    j = text.find(end, i + len(start)) if i >= 0 else -1
    return text[i:j] if i >= 0 and j > 0 else (text[i:] if i >= 0 else '')


def parse_readme(path):
    """Language, country and target-area names, and transmitter sites, from the EiBi README."""
    text = io.open(path, encoding='latin-1').read()
    langs, countries, targets, sites = {}, {}, {}, {}
    for line in _section(text, '   I) Language codes.', '   II) Country codes.').splitlines():
        m = re.match(r'^\s{2,4}(-?[A-Z0-9]{1,4})\s{2,}(.+?)(?::|\s{2,}\[|$)', line)
        if m:
            langs[m.group(1)] = m.group(2).strip()
    for line in _section(text, '   II) Country codes.', '   III) Target-area codes.').splitlines():
        m = re.match(r'^\s{2,4}([A-Z0-9]{1,3})\*?\s{2,}(.+)$', line)
        if m:
            countries[m.group(1)] = m.group(2).strip()
    for line in _section(text, '   III) Target-area codes.', '   IV) Transmitter site codes.').splitlines():
        m = re.match(r'^\s{2,4}([A-Za-z.]{1,4})\s+-\s+(.+)$', line)
        if m:
            targets[m.group(1)] = m.group(2).strip()
    country = None
    for line in _section(text, '   IV) Transmitter site codes.', '\n   V) ').splitlines():
        m = re.match(r'^\s{2,4}([A-Z0-9]{1,3}):\s*(.*)$', line)
        if m:
            country, rest = m.group(1), m.group(2)
        elif country and re.match(r'^\s{6,}\S', line):
            rest = line.strip()
        else:
            continue
        if not rest:
            continue
        mc = re.match(r'^([A-Za-z0-9]{1,3})-(.+)$', rest)
        code, desc = (mc.group(1), mc.group(2)) if mc else ('', rest)
        pos = parse_coord(desc)
        name = re.sub(r'\s+\d{1,2}[NS]\d{2}.*$', '', desc).replace(' except:', '').strip(' ,')
        sites.setdefault(country, {})[code] = dict(name=name, lat=pos[0] if pos else None,
                                                   lon=pos[1] if pos else None, country=country, code=code)
    return langs, countries, targets, sites


def parse_refs(path):
    """KiwiSDR TDoA reference stations (JSON with // comments)."""
    s = io.open(path, encoding='utf-8', errors='replace').read()
    s = re.sub(r'^\s*//.*$', '', s, flags=re.M)
    s = re.sub(r',\s*([\]}])', r'\1', s)
    out = []
    for r in json.loads(s):
        if 'f' not in r or 'lat' not in r:
            continue
        kinds = [REF_KIND[c] for c in r.get('r', '') if c in REF_KIND]
        out.append(dict(khz=float(r['f']), station=r.get('id', ''), note=r.get('t', ''),
                        kind=', '.join(kinds) or 'reference', lat=float(r['lat']), lon=float(r['lon'])))
    return out


# ----------------------------------------------------------------------------- schedule logic

def _days_set(s):
    """Weekday numbers (0=Mon) for 'Mo-Fr', 'Tu,Th', 'SaSu', 'We-Mo', '1245'; None if not a weekday rule."""
    if not s:
        return set(range(7))
    if re.fullmatch(r'[1-7]+', s):
        return {int(c) - 1 for c in s}
    toks = re.findall(r'(Mo|Tu|We|Th|Fr|Sa|Su)(?:-(Mo|Tu|We|Th|Fr|Sa|Su))?', s)
    if not toks or re.sub(r'(Mo|Tu|We|Th|Fr|Sa|Su|-|,)', '', s):
        return None
    out = set()
    for a, b in toks:
        i = DAYS.index(a)
        if not b:
            out.add(i)
            continue
        j = DAYS.index(b)
        while True:
            out.add(i)
            if i == j:
                break
            i = (i + 1) % 7
    return out


def describe_days(s):
    if not s:
        return 'daily'
    if s == 'irr':
        return 'irregular'
    if s == 'alt':
        return 'alternative frequency (not usually used)'
    if s.startswith('alt'):
        return 'alternate ' + s[3:]
    if re.fullmatch(r'[1-7]+', s):
        return ', '.join(DAYS[int(c) - 1] for c in s)
    m = re.fullmatch(r'(\d)\.(\w\w)', s)
    if m:
        return '%s %s of the month' % (['', '1st', '2nd', '3rd', '4th', '5th'][int(m.group(1))], m.group(2))
    m = re.fullmatch(r'Last(\d)', s)
    if m:
        return 'last %s of the month' % DAYS[int(m.group(1)) - 1]
    return {'Ram': 'Ramadan only', 'Haj': 'Hajj only', 'test': 'test transmissions', 'tent': 'tentative',
            'harm': 'harmonic', 'imod': 'intermodulation product', 'SaSu': 'Sa, Su'}.get(s, s)


def on_air(e, t):
    """True / False / None (unknown) for a schedule entry at UTC datetime t."""
    if e.get('always'):
        return True
    if e.get('p') == 8:
        return False
    a, b = e['t0'], e['t1']
    m = t.hour * 60 + t.minute
    wd = t.weekday()
    days = e['days']
    if a == b or (a == 0 and b == 1440):
        in_time, start_day = True, wd
    elif a < b:
        in_time, start_day = a <= m < b, wd
    else:                                       # crosses midnight: started yesterday if before b
        in_time = m >= a or m < b
        start_day = wd if m >= a else (wd - 1) % 7
    if not in_time:
        return False
    # date ranges (persistence 6, or start/stop given as ddmm)
    for key, cmp in (('d0', lambda d: t.date() >= d), ('d1', lambda d: t.date() <= d)):
        if e.get(key):
            dd, mm = e[key]
            try:
                y = t.year
                d = dt.date(y, mm, dd)
                # a winter season spans the new year
                if key == 'd0' and d > t.date() + dt.timedelta(days=180):
                    d = dt.date(y - 1, mm, dd)
                if key == 'd1' and d < t.date() - dt.timedelta(days=180):
                    d = dt.date(y + 1, mm, dd)
                if not cmp(d):
                    return False
            except ValueError:
                pass
    if days in ('irr', 'alt', 'tent', 'test', 'harm', 'imod') or days.startswith('alt'):
        return None
    m = re.fullmatch(r'(\d{1,2})(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)', days)
    if m:
        return t.day == int(m.group(1)) and t.month == MONTHS.index(m.group(2)) + 1
    m = re.fullmatch(r'(\d)\.(Mo|Tu|We|Th|Fr|Sa|Su)', days)
    if m:
        return start_day == DAYS.index(m.group(2)) and (t.day - 1) // 7 + 1 == int(m.group(1))
    s = _days_set(days)
    if s is None:
        return None
    return start_day in s


def _ddmm(s):
    m = re.fullmatch(r'(\d\d)(\d\d)', s.strip())
    return (int(m.group(1)), int(m.group(2))) if m else None


def _mmyy(s):
    m = re.search(r'\[(\d\d)(\d\d)\]', s)
    if not m:
        return None
    mm, yy = int(m.group(1)), int(m.group(2))
    return '%s 20%02d' % (MONTHS[mm - 1], yy) if 1 <= mm <= 12 else None


def gc_km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(a)))


def bearing(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    y = math.sin((lon2 - lon1) * p) * math.cos(lat2 * p)
    x = math.cos(lat1 * p) * math.sin(lat2 * p) - math.sin(lat1 * p) * math.cos(lat2 * p) * math.cos((lon2 - lon1) * p)
    return (math.atan2(y, x) / p + 360) % 360


# ----------------------------------------------------------------------------- the database

class Stations:
    def __init__(self):
        self.lock = threading.Lock()
        self.entries, self.loaded_at, self.season, self.errors = [], 0, None, []
        self.langs, self.countries, self.targets, self.sites = {}, {}, {}, {}
        self.loading = False

    def load(self, force=False):
        with self.lock:
            self.loading = True
            try:
                self.errors = ensure_data(force, log=lambda s: sys.stderr.write('stations: %s\n' % s))
                self._parse()
            finally:
                self.loading = False

    def ensure(self):
        if not self.entries or time.time() - self.loaded_at > MAX_AGE:
            self.load()

    def _parse(self):
        csvs = sorted([f for f in os.listdir(DATA) if re.fullmatch(r'sked-[AB]\d\d\.csv', f)],
                      key=lambda f: (int(f[6:8]), f[5]), reverse=True)
        readme = os.path.join(DATA, 'eibi-README.TXT')
        if os.path.exists(readme):
            self.langs, self.countries, self.targets, self.sites = parse_readme(readme)
        entries = []
        if csvs:
            self.season = csvs[0][5:8]
            with io.open(os.path.join(DATA, csvs[0]), encoding='latin-1') as f:
                rows = list(csv.reader(f, delimiter=';'))[1:]
            for r in rows:
                if len(r) < 11:
                    continue
                try:
                    khz = float(r[0])
                except ValueError:
                    continue
                m = re.fullmatch(r'(\d\d)(\d\d)-(\d\d)(\d\d)', r[1])
                if not m:
                    continue
                t0 = int(m.group(1)) * 60 + int(m.group(2))
                t1 = int(m.group(3)) * 60 + int(m.group(4))
                p = int(r[8]) if r[8].strip().isdigit() else 1
                if p == 8:
                    continue
                itu, lang, target, rem = r[3].strip(), r[5].strip(), r[6].strip(), r[7].strip()
                site = self._site(itu, rem)
                kind = 'utility' if (lang.startswith('-') or p >= 90) else 'broadcast'
                if lang == '-TS':
                    kind = 'time signal'
                entries.append(dict(
                    khz=khz, t0=t0, t1=t1, time='%s-%s UTC' % (r[1][:4], r[1][5:]), days=r[2].strip(),
                    days_text=describe_days(r[2].strip()), itu=itu, country=self.countries.get(itu, itu),
                    station=r[4].strip(), lang=lang, lang_name=UTILITY_LANG.get(lang) or self.langs.get(lang, lang),
                    target=target, target_name=self._target(target),
                    site=site, p=p % 90, d0=_ddmm(r[9]), d1=_ddmm(r[10]), last_heard=_mmyy(r[10]),
                    kind=kind, source='EiBi ' + self.season))
        refs = os.path.join(DATA, 'kiwi-refs.cjson')
        if os.path.exists(refs):
            for x in parse_refs(refs):
                entries.append(dict(
                    khz=x['khz'], t0=0, t1=1440, time='continuous', days='', days_text='continuous / frequent',
                    itu='', country='', station=x['station'], lang='', lang_name=x['note'], target='', target_name='',
                    site=dict(name=x['station'], lat=x['lat'], lon=x['lon'], country='', code='', exact=True, approx=False),
                    p=1, d0=None, d1=None, last_heard=None, kind=x['kind'], always=True,
                    source='KiwiSDR reference list'))
        entries.sort(key=lambda e: e['khz'])
        self.entries = entries
        self.loaded_at = time.time()

    def _site(self, itu, rem):
        """Transmitter site for an EiBi entry: remarks 'o' = site o in the home country, '/USA-o' = site o
        in the USA, '/UZB' = the (only or main) site in Uzbekistan, '' = the home country's main site."""
        m = re.match(r'^/([A-Z0-9]{1,3})(?:-([A-Za-z0-9]{1,3}))?', rem)
        if m:
            country, code = m.group(1), m.group(2) or ''
        else:
            m = re.match(r'^([A-Za-z0-9]{1,3})(?:\b|$)', rem)
            country, code = itu, (m.group(1) if m else '')
        cs = self.sites.get(country, {})
        s = cs.get(code) or (cs.get('') if not code or code not in cs else None)
        if s is None and len(cs) == 1:
            s = next(iter(cs.values()))
        cname = self.countries.get(country, country)
        if s and s.get('lat') is not None:
            return dict(s, exact=bool(code) or len(cs) == 1, approx=False, country_name=cname)
        # site not given (or listed without coordinates): the middle of the country's known sites,
        # marked approximate. Good to a few hundred km for most countries.
        known = [x for x in cs.values() if x.get('lat') is not None]
        if known:
            lat = sum(x['lat'] for x in known) / len(known)
            lon = sum(x['lon'] for x in known) / len(known)
            name = (s or {}).get('name') or ('one of %d sites' % len(cs) if len(cs) > 1 else cname)
            return dict(name='%s, %s (approximate)' % (name, cname), lat=round(lat, 3), lon=round(lon, 3),
                        country=country, code=code, exact=False, approx=True, country_name=cname)
        return dict(name=(s or {}).get('name') or 'site not known', lat=None, lon=None, country=country,
                    code=code, exact=False, approx=False, country_name=cname)

    def _target(self, code):
        if not code:
            return ''
        if code in self.targets:
            return self.targets[code]
        if code in self.countries:
            return self.countries[code]
        if len(code) > 1 and code[0] + '..' in self.targets:      # NAm = N.. + Am, SEu = S.. + Eu
            rest = self._target(code[1:])
            if rest and rest != code[1:]:
                return self.targets[code[0] + '..'].replace('..', '').strip() + ' ' + rest
        return code

    # --------------------------------------------------------------------- queries

    def _out(self, e, t, rx=None):
        o = {k: v for k, v in e.items() if k not in ('t0', 't1', 'd0', 'd1', 'p', 'always')}
        o['on_air'] = on_air(e, t)
        s = e['site']
        if rx and s.get('lat') is not None:
            o['dist_km'] = round(gc_km(rx[0], rx[1], s['lat'], s['lon']))
            o['bearing'] = round(bearing(rx[0], rx[1], s['lat'], s['lon']))
        return o

    @staticmethod
    def _rank(o):
        return ({True: 0, None: 1, False: 2}[o['on_air']], o.get('df', 0) != 0, abs(o.get('df', 0)),
                o['site'].get('lat') is None)

    def on(self, khz, tol=0.5, t=None, rx=None, limit=200):
        """Entries within tol kHz of khz, most relevant first (on air, exact frequency, known site)."""
        self.ensure()
        t = t or utcnow()
        out = []
        for e in self.entries:
            if abs(e['khz'] - khz) <= tol + 1e-9:
                o = self._out(e, t, rx)
                o['df'] = round(e['khz'] - khz, 3)
                out.append(o)
        out.sort(key=self._rank)
        return out[:limit]

    def range(self, lo, hi, t=None, only_on_air=True, limit=400):
        """Compact list of stations between lo and hi kHz (for waterfall labels)."""
        self.ensure()
        t = t or utcnow()
        best = {}
        for e in self.entries:
            if lo <= e['khz'] <= hi:
                a = on_air(e, t)
                if only_on_air and a is False:
                    continue
                k = round(e['khz'], 2)
                score = {True: 0, None: 1, False: 2}[a]
                if k not in best or score < best[k][0]:
                    best[k] = (score, dict(khz=e['khz'], station=e['station'], on_air=a, kind=e['kind'],
                                           lang=e['lang_name'], lang_code=e['lang'], itu=e['itu'], n=1))
                elif score == best[k][0]:
                    best[k][1]['n'] += 1
        out = [v[1] for v in best.values()]
        out.sort(key=lambda x: x['khz'])
        return out[:limit]

    def references(self, center, khz, rx=(), t=None, limit=5):
        """Known transmitters on air now that can calibrate a Locate run: broadcasters at an exact site,
        alone within 5 kHz (so the receivers can't time a neighbour by mistake), not at a site already
        listed on the target frequency, not single-sideband, at least 300 km from every receiver, ranked by closeness to center (similar paths)
        and to the target frequency (similar ionospheric refraction)."""
        self.ensure()
        t = t or utcnow()
        live = [e for e in self.entries if 2300 <= e['khz'] <= 26100 and on_air(e, t)]
        # sites already listed on the target frequency: calibrating on them would hide a wrong fix
        own = {o['site'].get('name') for o in live if abs(o['khz'] - khz) <= 5}
        out, seen = [], set()
        for e in live:
            s = e['site']
            if (e['kind'] != 'broadcast' or not s.get('exact') or s.get('lat') is None or abs(e['khz'] - khz) < 20
                    or s.get('name') in own or re.search(r'\b(USB|LSB)\b', e['station'])):
                continue
            key = (round(e['khz'], 1), s.get('name'))
            if key in seen:
                continue
            seen.add(key)
            near = [o for o in live if abs(o['khz'] - e['khz']) <= 5]
            if any(o['site'].get('name') != s.get('name') for o in near):
                continue
            if any(gc_km(r[0], r[1], s['lat'], s['lon']) < 300 for r in rx):
                continue
            d = gc_km(center[0], center[1], s['lat'], s['lon'])
            score = d / 1000.0 + 2.0 * abs(math.log(e['khz'] / khz))
            out.append((score, dict(khz=e['khz'], station=e['station'], site=s.get('name'),
                                    lat=s['lat'], lon=s['lon'], dist_km=round(d))))
        out.sort(key=lambda x: x[0])
        return [o for _, o in out[:limit]]

    def search(self, q, t=None, limit=80):
        self.ensure()
        t = t or utcnow()
        q = q.strip().lower()
        if len(q) < 2:
            return []
        out = []
        for e in self.entries:
            hay = ' '.join((e['station'], e['country'], e['site'].get('name') or '', e['itu'])).lower()
            if q in hay:
                out.append(self._out(e, t))
        out.sort(key=lambda o: ({True: 0, None: 1, False: 2}[o['on_air']], o['station'].lower().find(q) != 0, o['khz']))
        return out[:limit]

    def match(self, khz, lat, lon, t=None, tol=2.5):
        """Known stations on khz at time t, ranked by distance of their transmitter from a located
        position. Used to say which station a Locate result most likely is."""
        cands = []
        for o in self.on(khz, tol=tol, t=t, limit=500):
            s = o['site']
            if s.get('lat') is None:
                continue
            o['dist_km'] = round(gc_km(lat, lon, s['lat'], s['lon']))
            o['bearing'] = round(bearing(lat, lon, s['lat'], s['lon']))
            cands.append(o)
        # dedupe: one entry per station+site, keeping the on-air one
        seen, uniq = {}, []
        for o in sorted(cands, key=lambda o: ({True: 0, None: 1, False: 2}[o['on_air']], abs(o['df']), o['dist_km'])):
            k = (o['station'], o['site']['name'], o['khz'])
            if k not in seen:
                seen[k] = o
                uniq.append(o)
        uniq.sort(key=lambda o: ({True: 0, None: 1, False: 2}[o['on_air']] * 3000 + o['dist_km'] + abs(o['df']) * 400))
        return uniq[:25]

    def check_fix(self, khz, lat, lon, t=None, near_km=500.0):
        """Does a located position agree with the schedule? On a crowded or jammed frequency the
        receivers can end up timing a stronger, different emitter, and that fix looks just as
        confident as a right one. Returns a verdict:
          match     a station listed on air now transmits within near_km of the fix
          mismatch  stations are listed on air, but all their sites are farther than near_km
          unlisted  nothing with a known site is listed on air on this frequency: can't check
        """
        on = [o for o in self.match(khz, lat, lon, t, tol=1.0) if o['on_air'] is not False]
        on.sort(key=lambda o: o['dist_km'])
        brief = lambda o: dict(station=o['station'], site=o['site']['name'], khz=o['khz'], dist_km=o['dist_km'],
                               bearing=o['bearing'], lat=o['site']['lat'], lon=o['site']['lon'],
                               approx=bool(o['site'].get('approx')), on_air=o['on_air'])
        if not on:
            return dict(verdict='unlisted', near_km=near_km, stations=[])
        best = on[0]
        # an approximate site (country average) is too vague to call a mismatch on its own
        limit = near_km + (1500 if best['site'].get('approx') else 0)
        verdict = 'match' if best['dist_km'] <= limit else 'mismatch'
        return dict(verdict=verdict, near_km=near_km, nearest=brief(best), stations=[brief(o) for o in on[:6]])

    def info(self):
        return dict(season=self.season, entries=len(self.entries), loaded_at=self.loaded_at,
                    sites=sum(len(v) for v in self.sites.values()), errors=self.errors, loading=self.loading,
                    sources=[dict(name='EiBi shortwave schedule', url=EIBI),
                             dict(name='KiwiSDR TDoA reference stations', url=REFS)])


DB = Stations()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('khz', nargs='?', type=float)
    ap.add_argument('--tol', type=float, default=0.5)
    ap.add_argument('--search')
    ap.add_argument('--refresh', action='store_true')
    a = ap.parse_args()
    DB.load(force=a.refresh)
    i = DB.info()
    print('%d entries, %d transmitter sites, EiBi season %s %s' % (i['entries'], i['sites'], i['season'],
                                                                   '; '.join(i['errors'])))
    rows = DB.search(a.search) if a.search else DB.on(a.khz, a.tol) if a.khz else []
    for o in rows:
        s = o['site']
        air = {True: 'ON AIR', False: '      ', None: '  ?   '}[o['on_air']]
        print('%s %8.1f  %-14s %-26s %-12s %-10s %s%s' % (
            air, o['khz'], o['time'], o['station'][:26], (o['lang_name'] or '')[:12], o['days_text'][:10],
            s['name'][:40], ' (%.2f, %.2f)' % (s['lat'], s['lon']) if s.get('lat') is not None else ''))


if __name__ == '__main__':
    main()
