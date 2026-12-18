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

HERE = os.path.dirname(os.path.abspath(__file__))
TDIR = os.path.join(HERE, 'data', 'transcripts')
GAP_S = 20 * 60
RSSI_TOL = 4.5          # dB: closer than this to a speaker's level is the same speaker...
F0_TOL = 28.0           # Hz: ...unless the voice pitch clearly differs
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


def speakers(s):
    """Assign each line of session s to a speaker; name speakers by the callsign they give as their own."""
    spk = []                                       # {rssi, f0, n, votes: {call: n}}
    for r in s['lines']:
        rs, f0 = r.get('rssi'), r.get('f0')
        if rs is None:
            r['_spk'] = None
            continue
        best, bd = None, 1e9
        for i, p in enumerate(spk):
            d = abs(rs - p['rssi'])
            if d > RSSI_TOL:
                continue
            if f0 and p['f0'] and abs(f0 - p['f0']) > F0_TOL:
                continue
            d += abs(f0 - p['f0']) / 10 if f0 and p['f0'] else 0
            if d < bd:
                best, bd = i, d
        if best is None:
            spk.append(dict(rssi=rs, f0=f0, n=0, votes={}, sum_r=0.0, nf=0, sum_f=0.0))
            best = len(spk) - 1
        p = spk[best]
        p['n'] += 1; p['sum_r'] += rs; p['rssi'] = p['sum_r'] / p['n']
        if f0:
            p['nf'] += 1; p['sum_f'] += f0; p['f0'] = p['sum_f'] / p['nf']
        for c in _own_calls(r['text'], r.get('calls') or []):
            p['votes'][c] = p['votes'].get(c, 0) + 1
        r['_spk'] = best
    # name: strongest-voted callsign, each callsign used once (the speaker with most votes for it wins)
    taken, names = {}, {}
    for c in {c for p in spk for c in p['votes']}:
        i = max(range(len(spk)), key=lambda i: spk[i]['votes'].get(c, 0))
        if spk[i]['votes'].get(c, 0):
            taken.setdefault(i, []).append((spk[i]['votes'][c], c))
    order = sorted(range(len(spk)), key=lambda i: s['lines'].index(next(r for r in s['lines'] if r.get('_spk') == i)))
    n = 0
    for i in order:
        if i in taken:
            names[i] = max(taken[i])[1]
        else:
            n += 1
            names[i] = 'Person %d' % n
    people = [dict(id=i, name=names[i], call=names[i] if i in taken else None, rssi=round(spk[i]['rssi'], 1),
                   f0=round(spk[i]['f0']) if spk[i]['f0'] else None, lines=spk[i]['n']) for i in order]
    lines = []
    for r in s['lines']:
        i = r.pop('_spk', None)
        lines.append(dict(t=r['t'], utc=r.get('utc'), text=r['text'], original=r.get('original'), lang=r.get('lang_name') or r.get('lang'),
                          calls=r.get('calls') or [], rssi=r.get('rssi'), f0=r.get('f0'),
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
                people=people, lines=lines, has_strength=any(l['rssi'] is not None for l in lines))
