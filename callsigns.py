"""Find amateur callsigns in decoded text, and say where they are.

Extraction works on Morse text ("CQ CQ DE K9RA K9RA K") and on speech transcripts, where callsigns are
often spoken phonetically ("this is kilo nine romeo alpha"). A candidate only counts if its prefix
belongs to a real DXCC entity in cty.dat (country-files.com), which weeds out most noise.

Location, best first:
  1. PSK Reporter: the station's own grid locator, if it was spotted in the data the map layer fetched
  2. callook.info: US licence database (FCC), exact licence address coordinates (US calls only)
  3. cty.dat: the country's (or US call area's) reference point: approximate
"""
import json
import os
import re
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CTY_URL = 'https://www.country-files.com/cty/cty.dat'
CTY_PATH = os.path.join(HERE, 'data', 'cty.dat')
UA = {'User-Agent': 'OpenHuffDuff/1.0 (local SDR tool)'}

# prefix (1-2 chars, at least one letter, or a digit+letter) + digit + 1-4 letter suffix, optional /portable
_CORE = r'(?:[A-Z]{1,2}|[0-9][A-Z]|[A-Z][0-9])[0-9][A-Z]{1,4}'
CALL_RE = re.compile(r'(?:[A-Z0-9]{1,4}/)?' + _CORE + r'(?:/[A-Z0-9]{1,4})?')
WORD_CALL_RE = re.compile(r'(?<![A-Z0-9/])((?:[A-Z0-9]{1,4}/)?' + _CORE + r'(?:/[A-Z0-9]{1,4})?)(?![A-Z0-9/])')
NOT_CALLS = {'5NN', '599', 'TU', 'CQ'}

PHONETIC = {
    'alpha': 'A', 'alfa': 'A', 'bravo': 'B', 'charlie': 'C', 'delta': 'D', 'echo': 'E', 'foxtrot': 'F', 'fox': 'F',
    'golf': 'G', 'hotel': 'H', 'india': 'I', 'juliet': 'J', 'juliett': 'J', 'kilo': 'K', 'lima': 'L', 'mike': 'M',
    'november': 'N', 'oscar': 'O', 'papa': 'P', 'quebec': 'Q', 'romeo': 'R', 'sierra': 'S', 'tango': 'T',
    'uniform': 'U', 'victor': 'V', 'whiskey': 'W', 'whisky': 'W', 'xray': 'X', 'x-ray': 'X', 'yankee': 'Y',
    'zulu': 'Z',
    # common amateur alternatives
    'able': 'A', 'baker': 'B', 'king': 'K', 'queen': 'Q', 'sugar': 'S', 'japan': 'J', 'london': 'L', 'mexico': 'M',
    'norway': 'N', 'ontario': 'O', 'portugal': 'P', 'radio': 'R', 'santiago': 'S', 'italy': 'I', 'germany': 'G',
    'canada': 'C', 'america': 'A', 'denmark': 'D', 'england': 'E', 'france': 'F', 'honolulu': 'H',
}
NUMBER = {'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4', 'five': '5', 'six': '6', 'seven': '7',
          'eight': '8', 'nine': '9', 'niner': '9', 'fife': '5', 'tree': '3', 'won': '1', 'to': None}


# ----------------------------------------------------------------------------- cty.dat
class Cty:
    def __init__(self):
        self.prefixes, self.exact, self.loaded, self._lock = {}, {}, False, threading.Lock()

    def ensure(self):
        with self._lock:
            if self.loaded:
                return
            os.makedirs(os.path.dirname(CTY_PATH), exist_ok=True)
            if not os.path.exists(CTY_PATH) or time.time() - os.path.getmtime(CTY_PATH) > 30 * 86400:
                try:
                    data = urllib.request.urlopen(urllib.request.Request(CTY_URL, headers=UA), timeout=60).read()
                    open(CTY_PATH, 'wb').write(data)
                except OSError:
                    if not os.path.exists(CTY_PATH):
                        raise
            self._parse(open(CTY_PATH, encoding='latin-1').read())
            self.loaded = True

    def _parse(self, txt):
        for rec in txt.split(';'):
            rec = rec.strip()
            if not rec:
                continue
            head, _, pfx = rec.partition('\n')
            f = [x.strip() for x in head.split(':')]
            if len(f) < 8:
                continue
            ent = dict(name=f[0], cq=f[1], itu=f[2], cont=f[3], lat=float(f[4]), lon=-float(f[5]),  # cty.dat: +W
                       prefix=f[7].lstrip('*'))
            for p in pfx.replace('\n', ' ').split(','):
                p = p.strip()
                if not p:
                    continue
                over = dict(ent)
                m = re.search(r'<([-\d.]+)/([-\d.]+)>', p)
                if m:
                    over['lat'], over['lon'] = float(m.group(1)), -float(m.group(2))
                core = re.sub(r'\(.*?\)|\[.*?\]|<.*?>|\{.*?\}|~.*?~', '', p)
                if core.startswith('='):
                    self.exact[core[1:]] = over
                else:
                    self.prefixes[core] = over

    def lookup(self, call):
        """DXCC entity for a callsign (longest matching prefix), or None."""
        self.ensure()
        call = call.upper()
        if call in self.exact:
            return self.exact[call]
        base = call
        if '/' in call:                     # VE3/K9RA -> VE3 prefix; K9RA/P -> K9RA
            parts = call.split('/')
            suff = {'P', 'M', 'MM', 'AM', 'QRP', 'A', 'B'}
            parts = [p for p in parts if p and p not in suff and not p.isdigit()]
            if not parts:
                return None
            base = min(parts, key=len) if len(parts) > 1 else parts[0]
            if base in self.exact:
                return self.exact[base]
        for n in range(len(base), 0, -1):
            e = self.prefixes.get(base[:n])
            if e:
                return e
        return None


CTY = Cty()


def is_call(c):
    c = c.upper()
    if c in NOT_CALLS or not CALL_RE.fullmatch(c):
        return False
    try:
        return CTY.lookup(c) is not None
    except OSError:
        return True


# ----------------------------------------------------------------------------- extraction
def from_morse(text):
    """Callsigns in decoded Morse."""
    out = []
    for m in WORD_CALL_RE.finditer(text.upper()):
        c = m.group(1)
        if is_call(c) and c not in out:
            out.append(c)
    return out


def from_speech(text):
    """Callsigns in a transcript: written ones (K9RA, K-9-R-A) and phonetic ones (kilo nine romeo alpha)."""
    out = []
    for c in from_morse(re.sub(r'(?<=[A-Z0-9])[-.](?=[A-Z0-9])', '', text)):
        out.append(c)
    run, runs = '', []
    # speech recognisers put commas between spelled letters ("Whiskey, one Alpha Whiskey"), so only a
    # sentence end breaks a run; anything that isn't a letter/digit word does too
    text = re.sub(r"(\d)'(\d)\"?", r'\1 \2', text)          # "5'9"" -> 5 9
    for tok in re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)?|\d|[.;:!?]", text):
        low = tok.lower()
        ch = None
        if tok in '.;:!?':
            pass
        elif low in PHONETIC:
            ch = PHONETIC[low]
        elif low in NUMBER and NUMBER[low]:
            ch = NUMBER[low]
        elif tok.isdigit():
            ch = tok
        elif tok.isupper() and len(tok) <= 6 and tok.isalpha():
            ch = tok                       # "K 9 RA" style
        elif len(tok) == 1 and tok.isupper():
            ch = tok
        if ch:
            run += ch
        else:
            if run:
                runs.append(run)
            run = ''
    if run:
        runs.append(run)
    core = re.compile(_CORE)
    for r in runs:
        i = 0
        while i < len(r):
            best = None
            for j in range(i, len(r)):
                m = core.match(r, j)
                if not m:
                    continue
                g = m.group(0)
                # all valid lengths of this candidate; a callsign is usually said twice, so prefer the
                # length that recurs in the run (W1AW W1AW -> W1AW, not W1AWW), else the longest
                opts = [g[:n] for n in range(len(g), 2, -1) if g[n - 1].isalpha() and core.fullmatch(g[:n]) and is_call(g[:n])]
                if opts:
                    rep = [o for o in opts if r.count(o) >= 2]
                    best = (j, rep[0] if rep else opts[0])
                    break
            if not best:
                break
            if best[1] not in out:
                out.append(best[1])
            i = best[0] + len(best[1])
    return out


# ----------------------------------------------------------------------------- location
_cache = globals().get('_cache', {}); _clock = globals().get('_clock') or threading.Lock()
US_NAMES = {'United States', 'Alaska', 'Hawaii', 'Puerto Rico', 'US Virgin Islands', 'Guam'}


def _psk_locator(call):
    try:
        import propagation
    except ImportError:
        return None
    for b in list(propagation._psk['bands'].values()):
        for r in b['data']['reports']:
            if r[6] == call:
                return r[0], r[1]
            if r[7] == call:
                return r[2], r[3]
    return None


def locate(call):
    """Where a callsign is: dict with lat, lon, how ('psk', 'licence', 'country'), country, and for US
    licences the licensee name and city (public FCC data; no street address)."""
    call = call.upper()
    with _clock:
        hit = _cache.get(call)
        if hit and time.time() - hit['t'] < 6 * 3600:
            return hit['v']
    ent = CTY.lookup(call)
    if not ent:
        return None
    v = dict(call=call, country=ent['name'], cont=ent['cont'], cq=ent['cq'], lat=ent['lat'], lon=ent['lon'],
             how='country', precision='approximate: country reference point')
    base = call.split('/')[0] if '/' in call and len(call.split('/')[0]) > 3 else call
    if ent['name'] in US_NAMES:
        try:
            d = json.loads(urllib.request.urlopen(urllib.request.Request(
                'https://callook.info/%s/json' % urllib.request.quote(base), headers=UA), timeout=15).read())
            if d.get('status') == 'VALID' and d.get('location'):
                loc = d['location']
                city = re.sub(r'\s+\d{5}(-\d{4})?$', '', (d.get('address') or {}).get('line2', '')).title()
                v.update(lat=float(loc['latitude']), lon=float(loc['longitude']), grid=loc.get('gridsquare'),
                         name=(d.get('name') or '').title(), city=city, how='licence',
                         precision='licence address (FCC, via callook.info)')
                oi, cur = d.get('otherInfo') or {}, d.get('current') or {}
                v.update(uls=oi.get('ulsUrl'), expires=oi.get('expiryDate'),
                         lic=(cur.get('operClass') or d.get('type') or '').title())
            elif d.get('status') == 'INVALID':
                v['note'] = 'not in the FCC database'
        except (OSError, ValueError):
            pass
    p = _psk_locator(call)
    if p and v['how'] != 'licence':
        v.update(lat=p[0], lon=p[1], how='psk', precision='its own grid locator (PSK Reporter)')
    with _clock:
        _cache[call] = dict(t=time.time(), v=v)
    return v
