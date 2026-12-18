"""Conversations: the spoken lines kept for each channel (data/transcripts/), split into sessions and
speakers.

A session is one channel (within 1.5 kHz) on one receiver with no gap over 20 minutes. Within a session,
each spoken line carries the receiver's S-meter reading (dBm) while it was said and the speaker's voice
pitch. Stations on the same frequency almost always arrive at different strengths (different distances,
antennas, power), so lines are grouped by strength, and pitch separates voices when two arrive at about
the same strength. A callsign a speaker gives as their own ("this is K1ABC", "K1ABC here", "de K1ABC", or
at the end of an over, the usual sign-off) names that speaker; otherwise they're Person 1, 2, ...

This is a best guess: fading moves a signal by several dB, and older lines saved before strength was
recorded can't be told apart (they go to "Unknown speaker").
"""
import glob
import json
import os
import re
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TDIR = os.path.join(HERE, 'data', 'transcripts')
GAP_S = 20 * 60
RSSI_TOL = 4.5          # dB: closer than this to a speaker's level is the same speaker...
F0_TOL = 28.0           # Hz: ...unless the voice pitch clearly differs
VOICE_MIN = 0.80        # voice fingerprints this alike (cosine) are the same person; different people score ~0.6-0.75
CALL = r'[A-Z0-9]{1,3}[0-9][A-Z]{1,4}(?:/[A-Z0-9]+)?'


def _lines():
    out = []
    for fn in glob.glob(os.path.join(TDIR, '*kHz.jsonl')):
        try:
            with open(fn, encoding='utf-8') as f:
                for ln in f:
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    if r.get('kind') == 'voice' and r.get('text') and r.get('t'):
                        out.append(r)
        except OSError:
            pass
    out.sort(key=lambda r: r['t'])
    return out


def _rx_key(r):
    rx = r.get('rx')
    return rx if isinstance(rx, str) else ('%.2f,%.2f' % tuple(rx[:2]) if isinstance(rx, list) and len(rx) >= 2 else '')


def sessions():
    """All conversations, newest first: [{id, freq, mode, rx, start, end, lines: [...]}]."""
    out, open_ = [], []
    for r in _lines():
        k = _rx_key(r)
        s = next((s for s in open_ if s['rx'] == k and abs(s['freq'] - r['freq']) <= 1.5 and r['t'] - s['end'] <= GAP_S), None)
        if not s:
            s = dict(freq=r['freq'], mode=r.get('mode'), rx=k, start=r['t'], end=r['t'], lines=[])
            open_.append(s); out.append(s)
        s['lines'].append(r); s['end'] = r['t']
        open_ = [x for x in open_ if r['t'] - x['end'] <= GAP_S]
    for s in out:
        s['id'] = '%d-%d' % (round(s['freq'] * 10), int(s['start']))
    out.sort(key=lambda s: -s['end'])
    return out


def _unit(v):
    if not v:
        return None
    a = np.asarray(v, np.float32); n = float(np.linalg.norm(a))
    return a / n if n else None


def _own_calls(text, calls):
    """The callsigns in a line that the speaker gives as their own."""
    if not calls:
        return []
    t = ' ' + re.sub(r'[^A-Z0-9/ ]', ' ', text.upper()) + ' '
    own = []
    for c in calls:
        pats = [r'\b(?:THIS IS|THIS|DE|FROM|IT\'?S|HERE IS|MY CALL IS|CALLSIGN IS)\s+' + re.escape(c) + r'\b',
                r'\b' + re.escape(c) + r'\s+(?:HERE|CALLING|LISTENING|CLEAR|CLEARING|MOBILE|PORTABLE|OVER|OUT)\b']
        if any(re.search(p, t) for p in pats):
            own.append(c)
    if not own:                                    # an over usually ends with the speaker's own call
        w = t.split()
        for c in calls:
            if w and (w[-1] == c or (c in w[-3:] and w[-1] in ('OVER', 'OUT', 'CLEAR', 'K', 'BK', 'SK'))):
                own.append(c)
    return own


def _addressed(text, calls, own):
    """Callsigns a speaker calls rather than gives as their own: at the start of the line ("W1ABC, this is ..."),
    or right after 'for', 'to', 'calling', 'hello'."""
    t = ' ' + re.sub(r'[^A-Z0-9/ ]', ' ', text.upper()) + ' '
    w = t.split()
    out = []
    for c in calls:
        if c in own:
            continue
        if c in w[:2] or re.search(r'\b(?:FOR|TO|CALLING|HELLO|HI|THANKS|THANK YOU|GOOD MORNING|GOOD EVENING|ROGER)\s+' + re.escape(c) + r'\b', t):
            out.append(c)
    return out


def speakers(s):
    """Assign each line of session s to a speaker; name speakers by the callsign they give as their own."""
    spk = []                                       # {rssi, f0, n, votes: {call: n}}
    called = []                                    # (speaker, callsign they called, when)
    for r in s['lines']:
        rs, f0, e = r.get('rssi'), r.get('f0'), _unit(r.get('emb'))
        if rs is None and e is None:
            r['_spk'] = None
            continue
        best, bs = None, -1e9
        for i, p in enumerate(spk):
            if e is not None and p['emb'] is not None:
                # voice first: how alike the two voices are (0..1), less a little for a big jump in strength
                sc = float(e @ p['emb'])
                if rs is not None and p['rssi'] is not None:
                    sc -= 0.015 * max(0.0, abs(rs - p['rssi']) - 6)
                if sc < VOICE_MIN:
                    continue
            else:
                # no voice fingerprint on one side: strength, then pitch
                if rs is None or p['rssi'] is None:
                    continue
                d = abs(rs - p['rssi'])
                if d > RSSI_TOL or (f0 and p['f0'] and abs(f0 - p['f0']) > F0_TOL):
                    continue
                sc = 0.5 - d / 20 - (abs(f0 - p['f0']) / 200 if f0 and p['f0'] else 0)
            if sc > bs:
                best, bs = i, sc
        if best is None:
            spk.append(dict(rssi=None, f0=None, emb=None, n=0, votes={}, sum_r=0.0, nr=0, nf=0, sum_f=0.0, sum_e=None))
            best = len(spk) - 1
        p = spk[best]
        p['n'] += 1
        if rs is not None:
            p['nr'] += 1; p['sum_r'] += rs; p['rssi'] = p['sum_r'] / p['nr']
        if f0:
            p['nf'] += 1; p['sum_f'] += f0; p['f0'] = p['sum_f'] / p['nf']
        if e is not None:
            p['sum_e'] = e if p['sum_e'] is None else p['sum_e'] + e
            p['emb'] = p['sum_e'] / np.linalg.norm(p['sum_e'])
        own = _own_calls(r['text'], r.get('calls') or [])
        for c in own:
            p['votes'][c] = p['votes'].get(c, 0) + 1
            p.setdefault('first', {}).setdefault(c, r['t'])
        for c in _addressed(r['text'], r.get('calls') or [], own):
            called.append((best, c, r['t']))
        r['_spk'] = best
    # name: strongest-voted callsign, each callsign used once (the speaker with most votes for it wins)
    taken, names = {}, {}
    for c in {c for p in spk for c in p['votes']}:
        i = max(range(len(spk)), key=lambda i: spk[i]['votes'].get(c, 0))
        if spk[i]['votes'].get(c, 0):
            taken.setdefault(i, []).append((spk[i]['votes'][c], c))
    order = sorted(range(len(spk)), key=lambda i: s['lines'].index(next(r for r in s['lines'] if r.get('_spk') == i)))
    how = {}
    for i in taken:
        c = max(taken[i])[1]
        names[i] = c; how[i] = ('gave their call', spk[i].get('first', {}).get(c))
    # someone called by name ("W1ABC, this is K2XYZ") is one of the *other* speakers: when only one other
    # speaker is still unnamed, that's them
    for _ in range(3):
        used, votes = set(names.values()), {}
        for a, c, t in called:
            if c in used:
                continue
            cand = [i for i in order if i != a and i not in names]
            if len(cand) == 1:
                v = votes.setdefault((cand[0], c), [0, t, names.get(a)])
                v[0] += 1
        if not votes:
            break
        for (i, c), (k, t, by) in sorted(votes.items(), key=lambda kv: -kv[1][0]):
            if i not in names and c not in names.values():
                names[i] = c; how[i] = ('called by ' + by if by else 'called by name', t)
    n = 0
    for i in order:
        if i not in names:
            n += 1
            names[i] = 'Person %d' % n
    people = [dict(id=i, name=names[i], call=names[i] if i in how else None, rssi=round(spk[i]['rssi'], 1) if spk[i]['rssi'] is not None else None, voice=spk[i]['emb'] is not None,
                   f0=round(spk[i]['f0']) if spk[i]['f0'] else None, lines=spk[i]['n'],
                   named=how[i][0] if i in how else None, named_at=how[i][1] if i in how else None) for i in order]
    lines = []
    for r in s['lines']:
        i = r.pop('_spk', None)
        lines.append(dict(t=r['t'], utc=r.get('utc'), text=r['text'], original=r.get('original'), lang=r.get('lang_name') or r.get('lang'),
                          calls=r.get('calls') or [], rssi=r.get('rssi'), f0=r.get('f0'), voice=bool(r.get('emb')),
                          speaker=i, who=names.get(i, 'Unknown speaker')))
    return people, lines


def listing(limit=200):
    out = []
    for s in sessions()[:limit]:
        calls = sorted({c for r in s['lines'] for c in (r.get('calls') or [])})
        out.append(dict(id=s['id'], freq=s['freq'], mode=s.get('mode'), rx=s['rx'], start=s['start'], end=s['end'],
                        n=len(s['lines']), calls=calls[:8], first=s['lines'][0]['text'][:90]))
    return out


def get(sid):
    s = next((s for s in sessions() if s['id'] == sid), None)
    if not s:
        return None
    people, lines = speakers(s)
    return dict(id=s['id'], freq=s['freq'], mode=s.get('mode'), rx=s['rx'], start=s['start'], end=s['end'],
                people=people, lines=lines, has_strength=any(l['rssi'] is not None or l['voice'] for l in lines))


def reset():
    """Clear every saved conversation. The transcript files are moved, not deleted, into
    data/transcripts-backup-<UTC time>/ so they can be put back by hand. Returns (files moved, folder name)."""
    import shutil
    try:
        import identify
        lock = identify._tlock
    except Exception:
        import threading
        lock = threading.Lock()
    files = glob.glob(os.path.join(TDIR, '*kHz.jsonl'))
    if not files:
        return 0, None
    name = 'transcripts-backup-%s' % time.strftime('%Y%m%d-%H%M%S', time.gmtime())
    dst = os.path.join(os.path.dirname(TDIR), name)
    os.makedirs(dst, exist_ok=True)
    n = 0
    with lock:
        for f in files:
            try:
                shutil.move(f, os.path.join(dst, os.path.basename(f))); n += 1
            except OSError:
                pass
    return n, name
