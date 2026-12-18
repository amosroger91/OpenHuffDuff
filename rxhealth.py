"""Which receivers actually work, from what happened when we used them.

Every listen attempt, Locate test-listen and Locate recording is recorded per receiver (host:port), kept
in data/rx_health.json. A receiver that failed twice in a row recently is "bad" for a while (longer the
more it keeps failing); auto-start, failover and Locate skip bad receivers and prefer ones that have
worked. "All channels in use" counts only briefly, since that clears up on its own.
"""
import json, os, threading, time

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'rx_health.json')
_lock = globals().get('_lock') or threading.Lock()
_db = globals().get('_db')
_dirty = globals().get('_dirty', False)


def _load():
    global _db
    if _db is None:
        try:
            with open(PATH, encoding='utf-8') as f:
                _db = json.load(f)
        except (OSError, ValueError):
            _db = {}
    return _db


def record(key, ok, why='', soft=False):
    """One outcome for receiver `key` ('host:port'). soft: a failure that isn't the receiver's fault
    (all channels busy)."""
    global _dirty
    now = time.time()
    with _lock:
        d = _load().setdefault(key, {'ok': 0, 'fail': 0, 'streak': 0, 'last_ok': 0, 'last_fail': 0, 'why': '', 'bad_until': 0})
        if ok:
            d['ok'] += 1; d['streak'] = 0; d['last_ok'] = now; d['bad_until'] = 0
        else:
            d['fail'] += 1; d['last_fail'] = now; d['why'] = (why or '')[:160]
            if soft:
                d['bad_until'] = max(d['bad_until'], now + 600)
            else:
                d['streak'] += 1
                if d['streak'] >= 2:          # 30 min, 1 h, 2 h ... up to 12 h
                    d['bad_until'] = now + min(12 * 3600, 1800 * 2 ** (d['streak'] - 2))
        _dirty = True


def info(key):
    with _lock:
        d = _load().get(key)
        if not d:
            return None
        now = time.time()
        n = d['ok'] + d['fail']
        return {'ok': d['ok'], 'fail': d['fail'], 'rate': round(d['ok'] / n, 2) if n else None,
                'bad': d['bad_until'] > now, 'bad_min': max(0, round((d['bad_until'] - now) / 60)),
                'why': d['why'] if d['fail'] else ''}


# Before 18 Dec 2026 ~02:05 UTC a bug stopped the Locate test-listen from recording at all, so every
# receiver it tried was marked "no data". Those marks weren't the receivers' fault: forget them once.
_BUG_FIXED = 1797577500


def _forgive_test_listen_bug():
    global _dirty
    with _lock:
        for d in _load().values():
            if d.get('why') == 'no data in the Locate test-listen' and d.get('last_fail', 0) < _BUG_FIXED and d['fail']:
                n = d['streak'] if d['streak'] else 1
                d['fail'] = max(0, d['fail'] - n); d['streak'] = 0; d['bad_until'] = 0; d['why'] = ''
                _dirty = True


_forgive_test_listen_bug()


def bad_keys():
    now = time.time()
    with _lock:
        return {k for k, d in _load().items() if d['bad_until'] > now}


def _saver():
    global _dirty
    while True:
        time.sleep(15)
        if not _dirty:
            continue
        with _lock:
            data, _dirty = json.dumps(_load()), False
        try:
            os.makedirs(os.path.dirname(PATH), exist_ok=True)
            with open(PATH + '.tmp', 'w', encoding='utf-8') as f:
                f.write(data)
            os.replace(PATH + '.tmp', PATH)
        except OSError:
            pass


if not globals().get('_saver_started'):
    _saver_started = True
    threading.Thread(target=lambda: _saver(), daemon=True).start()
