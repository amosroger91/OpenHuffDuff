"""What is this signal?

Gathers everything OpenHuffDuff already knows about a frequency (band plan, service channels, scheduled
stations and their transmitter sites, the decoded text kept for that channel, callsigns heard, the shape
of the signal on the waterfall, any Locate result), looks the likely station up on the web (Wikipedia and
the DuckDuckGo Instant Answer API, both official free APIs), and asks a small local model, run by Ollama,
for a verdict. Without Ollama it still returns all the evidence with a rule-based verdict.

Also keeps the decoded text of every channel you tune to in data/transcripts/<kHz>kHz.jsonl.

Settings (environment variables):
  OHD_OLLAMA     Ollama address, default http://127.0.0.1:11434
  OHD_AI_MODEL   model to use; default: the first installed one of MODELS below
"""
import glob
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
TDIR = os.path.join(HERE, 'data', 'transcripts')
IDIR = os.path.join(HERE, 'data', 'identify')
RUNS = os.path.join(HERE, 'runs')
OLLAMA = os.environ.get('OHD_OLLAMA', 'http://127.0.0.1:11434').rstrip('/')
# small models that run on a 4-6 GB graphics card (or slowly on CPU); first installed one wins
MODELS = ['qwen3.5:4b', 'qwen3.5:4b-q4_K_M', 'qwen3.5:9b', 'gemma4:e2b-it-qat', 'gemma4:e2b', 'qwen3:4b',
          'qwen3.5:2b', 'llama3.2:3b', 'qwen2.5:3b', 'gemma3:4b', 'phi4-mini', 'qwen3.5:0.8b']
DEFAULT_MODEL = 'qwen3.5:4b'          # what tools/install-ai pulls on a 4 GB+ graphics card
UA = {'User-Agent': 'OpenHuffDuff/1.0 (local SDR tool; https://github.com/amosroger91/OpenHuffDuff)'}

_tlock = globals().get('_tlock') or threading.Lock()
_jobs = globals().get('_jobs', {})
_wcache = globals().get('_wcache', {})


# ----------------------------------------------------------------------------- transcripts on disk
def _tfile(khz):
    return os.path.join(TDIR, '%dkHz.jsonl' % round(khz))


def log_line(d):
    """Append one decoded line (dict with t, freq, mode, kind, text, ...) to its channel's file."""
    if d.get('kind') == 'tune' or not d.get('text') or not d.get('freq') or os.environ.get('OHD_NO_LOG'):
        return
    rec = {k: d.get(k) for k in ('t', 'freq', 'mode', 'kind', 'text', 'original', 'lang', 'lang_name', 'calls',
                                 'snr', 'hz', 'tone', 'wpm', 'rx', 'rssi', 'f0', 'emb') if d.get(k) not in (None, '', [])}
    rec['utc'] = time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(d.get('t') or time.time()))
    try:
        os.makedirs(TDIR, exist_ok=True)
        with _tlock, open(_tfile(d['freq']), 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except OSError:
        pass


def transcript(khz, tol=2.5, since_s=6 * 3600, limit=60):
    """Decoded lines kept for this channel (within tol kHz), newest last."""
    out = []
    for k in range(round(khz - tol), round(khz + tol) + 1):
        try:
            with open(_tfile(k), encoding='utf-8') as f:
                for ln in f:
                    try:
                        r = json.loads(ln)
                    except ValueError:
                        continue
                    if abs(r.get('freq', 0) - khz) <= tol and time.time() - r.get('t', 0) <= since_s:
                        out.append(r)
        except OSError:
            pass
    out.sort(key=lambda r: r.get('t', 0))
    return out[-limit:]


# ----------------------------------------------------------------------------- web lookups (official APIs)
def _get(url, timeout=15):
    hit = _wcache.get(url)
    if hit and time.time() - hit[0] < 24 * 3600:
        return hit[1]
    v = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read())
    _wcache[url] = (time.time(), v)
    return v


def wiki(query, n=3):
    """Wikipedia search, with the lead summary of the top hits."""
    try:
        s = _get('https://en.wikipedia.org/w/api.php?' + urllib.parse.urlencode(
            dict(action='query', list='search', format='json', srlimit=n, srsearch=query)))
    except (OSError, ValueError):
        return []
    out = []
    for h in s.get('query', {}).get('search', [])[:n]:
        title = h['title']
        try:
            p = _get('https://en.wikipedia.org/api/rest_v1/page/summary/' + urllib.parse.quote(title.replace(' ', '_')))
        except (OSError, ValueError):
            p = {}
        out.append(dict(source='Wikipedia', title=title, text=(p.get('extract') or re.sub('<.*?>', '', h.get('snippet', '')))[:900],
                        url=(p.get('content_urls') or {}).get('desktop', {}).get('page') or
                        'https://en.wikipedia.org/wiki/' + urllib.parse.quote(title.replace(' ', '_')),
                        thumb=(p.get('thumbnail') or {}).get('source'), desc=p.get('description')))
    return out


def ddg(query):
    """DuckDuckGo Instant Answer API: a short abstract when it has one (no page scraping)."""
    try:
        d = _get('https://api.duckduckgo.com/?' + urllib.parse.urlencode(dict(q=query, format='json', no_html=1,
                                                                             skip_disambig=1, t='openhuffduff')))
    except (OSError, ValueError):
        return []
    if d.get('AbstractText'):
        return [dict(source=d.get('AbstractSource') or 'DuckDuckGo', title=d.get('Heading') or query,
                     text=d['AbstractText'][:900], url=d.get('AbstractURL'), thumb=None)]
    return []


def web_search(query):
    res = ddg(query) + wiki(query)
    seen, out = set(), []
    for r in res:
        if r['url'] not in seen:
            seen.add(r['url'])
            out.append(r)
    return out[:4]


# ----------------------------------------------------------------------------- local model (Ollama)
def models():
    try:
        tags = json.loads(urllib.request.urlopen(OLLAMA + '/api/tags', timeout=3).read())
        return [m['name'] for m in tags.get('models', [])]
    except (OSError, ValueError):
        return None                      # Ollama not running / not installed


def pick_model():
    have = models()
    if have is None:
        return None, 'Ollama is not running (install it with tools/install-ai, see docs/DEPENDENCIES.md)'
    want = os.environ.get('OHD_AI_MODEL')
    if want:
        return (want, None) if want in have or want + ':latest' in have else (None, 'model %s is not pulled (ollama pull %s)' % (want, want))
    for m in MODELS:
        if m in have:
            return m, None
    return None, 'no suitable model pulled (ollama pull %s)' % DEFAULT_MODEL


def _chat(model, messages, tools=None, fmt=None, timeout=240):
    body = dict(model=model, messages=messages, stream=False, think=False, keep_alive='10m',
                options=dict(num_ctx=8192, temperature=0.2))
    if tools:
        body['tools'] = tools
    if fmt:
        body['format'] = fmt
    req = urllib.request.Request(OLLAMA + '/api/chat', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())['message']


SYSTEM = """You are a radio monitoring expert built into OpenHuffDuff, a shortwave receiver app. Your one job
is to answer: "what is this signal?" for the frequency the user is tuned to.
Use the evidence given: the band plan, scheduled stations on air right now (EiBi schedule), known service
channels, the text decoded from the signal, callsigns heard, the signal's shape on the waterfall, and web
results. Weigh it the way an experienced listener would: what is actually heard (decoded text, language,
shape) beats what is merely scheduled; a schedule entry is only a guess if nothing heard confirms it.
Never invent facts that are not in the evidence or web results. If the evidence is thin, say so and keep
confidence low. You may call web_search once or twice to learn about a station, service or signal type."""

TOOLS = [dict(type='function', function=dict(
    name='web_search', description='Search the web (Wikipedia and DuckDuckGo) for a station, service, callsign or signal type.',
    parameters=dict(type='object', properties=dict(query=dict(type='string', description='what to look up')),
                    required=['query'])))]

SCHEMA = dict(type='object', properties=dict(
    verdict=dict(type='string', description='one line: what this signal most likely is'),
    confidence=dict(type='string', enum=['high', 'medium', 'low']),
    kind=dict(type='string', description='e.g. international broadcast, amateur SSB voice, Morse, data, time signal, radar, noise'),
    station=dict(type='string', description='station or service name, empty if unknown'),
    summary=dict(type='string', description='3-5 sentences about the station or signal, from the evidence and web results'),
    reasons=dict(type='array', items=dict(type='string'), description='the evidence that supports the verdict'),
    caveats=dict(type='array', items=dict(type='string'), description='what is uncertain or contradicts it'),
    listen_tips=dict(type='array', items=dict(type='string'), description='optional: how to confirm or listen better')),
    required=['verdict', 'confidence', 'kind', 'station', 'summary', 'reasons', 'caveats'])


# ----------------------------------------------------------------------------- evidence
def last_locate(khz, max_age_s=12 * 3600):
    best = None
    for f in glob.glob(os.path.join(RUNS, '*', 'run.json')):
        try:
            run = json.load(open(f))
            if abs(float(run.get('freq_khz', 0)) - khz) > 1 or time.time() - os.path.getmtime(f) > max_age_s:
                continue
            res = json.load(open(os.path.join(os.path.dirname(f), 'result.json')))
            if best is None or os.path.getmtime(f) > best[0]:
                best = (os.path.getmtime(f), dict(lat=res['best']['lat'], lon=res['best']['lon'],
                                                  run=os.path.basename(os.path.dirname(f)), model=res.get('model')))
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return best[1] if best else None


def evidence(ctx, info, mon):
    f = ctx['freq']
    band = info.get('band') or {}
    ev = dict(freq_khz=f, mode=ctx.get('mode'), utc=time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime()),
              receiver=ctx.get('rx'), shape=ctx.get('shape'),
              allocations=[dict(name=a.get('name'), service=a.get('service_label'), who=a.get('who'), note=a.get('note'))
                           for a in band.get('allocations', [])],
              channels=[dict(khz=c.get('khz'), name=c.get('name'), mode=c.get('mode'), note=c.get('note'))
                        for c in band.get('channels', [])][:8],
              radars=[r.get('name') for r in band.get('radars', [])][:6],
              on_air=[dict(station=o['station'], khz=o['khz'], language=o.get('lang_name'), target=o.get('target_name'),
                           time=o.get('time'), days=o.get('days_text'), country=o.get('country'),
                           site=(o.get('site') or {}).get('name'), site_lat=(o.get('site') or {}).get('lat'),
                           site_lon=(o.get('site') or {}).get('lon'), dist_km=o.get('dist_km'), bearing=o.get('bearing'),
                           service=o.get('service_label'), operator=o.get('operator_note'), last_heard=o.get('last_heard'))
                      for o in info.get('on_now', [])][:6],
              scheduled_today=sorted({'%s %s' % (o.get('time'), o['station']) for o in info.get('schedule', [])})[:20],
              nearby=['%.1f %s' % (o['khz'], o['station']) for o in info.get('nearby', [])][:8])
    st = (mon or {}).get('state', {})
    ev['decoder'] = {k: st.get(k) for k in ('voice_status', 'cw_tone', 'cw_wpm', 'digi', 'engine') if st.get(k)}
    ev['transcript'] = [dict(utc=r['utc'][11:16], kind=r['kind'], text=r['text'], original=r.get('original'),
                             lang=r.get('lang_name') or r.get('lang')) for r in transcript(f)][-25:]
    ev['callsigns'] = [dict(call=c['call'], count=c.get('count'), where=', '.join(x for x in [
        (c.get('loc') or {}).get('name'), (c.get('loc') or {}).get('city'), (c.get('loc') or {}).get('country')] if x),
        licence=(c.get('loc') or {}).get('lic'), uls=(c.get('loc') or {}).get('uls'))
        for c in (mon or {}).get('calls', []) if c.get('freq') and abs(c['freq'] - f) < 3][:10]
    ev['locate'] = last_locate(f)
    return ev


def evidence_text(ev):
    """The evidence as compact text for the model."""
    L = ['Frequency: %.2f kHz, mode %s, %s' % (ev['freq_khz'], (ev.get('mode') or '?').upper(), ev['utc'])]
    rx = ev.get('receiver') or {}
    if rx:
        L.append('Heard on receiver: %s (%.1f, %.1f)' % (rx.get('name', '?'), rx.get('lat', 0), rx.get('lon', 0)))
    for a in ev['allocations']:
        L.append('Band: %s (%s). %s %s' % (a['name'], a['service'], a.get('who') or '', a.get('note') or ''))
    for c in ev['channels']:
        L.append('Known channel: %s kHz %s (%s) %s' % (c['khz'], c['name'], c.get('mode') or '', c.get('note') or ''))
    if ev['radars']:
        L.append('Radars that operate in this range: ' + '; '.join(ev['radars']))
    if ev['on_air']:
        for o in ev['on_air']:
            L.append('Scheduled on air now: %s, %s, to %s, %s %s, transmitter %s (%s), %s km from the receiver. %s' % (
                o['station'], o.get('language'), o.get('target'), o.get('time'), o.get('days') or '', o.get('site'),
                o.get('country'), o.get('dist_km'), o.get('operator') or ''))
    else:
        L.append('No station is scheduled on this exact frequency right now (EiBi schedule).')
    if ev['scheduled_today']:
        L.append('Scheduled here at other times today: ' + '; '.join(ev['scheduled_today'][:10]))
    if ev['nearby']:
        L.append('On air nearby (within 2.5 kHz): ' + '; '.join(ev['nearby']))
    sh = ev.get('shape') or {}
    if sh.get('why'):
        L.append('Signal shape on the waterfall: %s (looks like %s)' % (sh['why'], (sh.get('mode') or '?').upper()))
    if ev['decoder']:
        L.append('Decoder: ' + ', '.join('%s=%s' % kv for kv in ev['decoder'].items()))
    if ev['transcript']:
        L.append('Decoded text heard on this channel (oldest first):')
        for r in ev['transcript']:
            L.append('  [%s %s%s] %s%s' % (r['utc'], r['kind'], ' ' + r['lang'] if r.get('lang') else '', r['text'],
                                           ' (original: %s)' % r['original'] if r.get('original') else ''))
    else:
        L.append('Nothing has been decoded on this channel yet.')
    for c in ev['callsigns']:
        L.append('Callsign heard: %s x%s, %s%s' % (c['call'], c.get('count'), c.get('where') or 'location unknown',
                                                   ', FCC %s licence' % c['licence'] if c.get('licence') else ''))
    if ev.get('locate'):
        L.append('Locate (TDoA) put the transmitter at %.2f, %.2f.' % (ev['locate']['lat'], ev['locate']['lon']))
    return '\n'.join(L)


def rule_verdict(ev):
    """No model: the best guess straight from the evidence."""
    on, ch, al = ev['on_air'], ev['channels'], ev['allocations']
    heard = bool(ev['transcript'])
    if on:
        o = on[0]
        return dict(verdict='Most likely %s (%s)' % (o['station'], o.get('service') or 'broadcast'),
                    confidence='medium' if heard else 'low', kind=o.get('service') or 'broadcast', station=o['station'],
                    summary='%s is scheduled on %.0f kHz right now in %s to %s, from %s.' % (
                        o['station'], o['khz'], o.get('language') or '?', o.get('target') or '?', o.get('site') or '?'),
                    reasons=['Scheduled on air now (EiBi)'] + (['Signal decoded on this channel'] if heard else []),
                    caveats=['Rule-based guess: the local AI is not available'] + ([] if heard else ['Nothing decoded yet to confirm it']))
    if ch:
        c = ch[0]
        return dict(verdict='%s channel' % c['name'], confidence='low', kind='service channel', station=c['name'],
                    summary='%s kHz is a known %s channel. %s' % (c['khz'], c['name'], c.get('note') or ''),
                    reasons=['Matches a known service channel'], caveats=['Rule-based guess: the local AI is not available'])
    a = al[0] if al else {}
    return dict(verdict='Unidentified signal in the %s' % (a.get('name') or 'HF spectrum'), confidence='low',
                kind=a.get('service') or 'unknown', station='',
                summary='%s %s' % (a.get('who') or '', a.get('note') or '').strip() or 'No allocation information.',
                reasons=['Band allocation only'], caveats=['Rule-based guess: the local AI is not available'])


# ----------------------------------------------------------------------------- the job
def _step(job, text):
    job['steps'].append(dict(t=round(time.time() - job['t0'], 1), text=text))


def _run(job, ctx, info, mon):
    try:
        _step(job, 'Gathering what the app knows about %.2f kHz' % ctx['freq'])
        ev = evidence(ctx, info, mon)
        job['evidence'] = ev
        # look up the likeliest names on the web up front, so even a model that never searches has them
        names = [o['station'] for o in ev['on_air']][:2] + [c['name'] for c in ev['channels']][:1]
        sources = []
        for n in names:
            _step(job, 'Looking up %s' % n)
            q = re.sub(r'\b(Int\.?|Intl\.?)\b', 'International', n) + ('' if ev['channels'] and n == ev['channels'][0]['name'] else ' radio')
            sources += web_search(q)[:2]
        job['sources'] = sources
        model, why = pick_model()
        if not model:
            _step(job, 'Local AI not available (%s): using a rule-based verdict' % why)
            job['result'] = rule_verdict(ev)
            job['ai'] = dict(model=None, note=why)
            return
        _step(job, 'Asking the local AI (%s)' % model)
        text = evidence_text(ev)
        if sources:
            text += '\n\nWeb results already found:\n' + '\n'.join('- %s (%s): %s' % (s['title'], s['url'], s['text'][:500]) for s in sources)
        msgs = [dict(role='system', content=SYSTEM),
                dict(role='user', content='What is this signal?\n\nEVIDENCE\n' + text)]
        for _ in range(2):                                   # let it search once or twice
            m = _chat(model, msgs, tools=TOOLS)
            calls = m.get('tool_calls') or []
            if not calls:
                break
            msgs.append(m)
            for c in calls[:2]:
                q = ((c.get('function') or {}).get('arguments') or {}).get('query') or ''
                if not q:
                    continue
                _step(job, 'AI is searching the web: %s' % q)
                r = web_search(q)
                job['sources'] += [s for s in r if s['url'] not in {x['url'] for x in job['sources']}][:2]
                msgs.append(dict(role='tool', tool_name='web_search', content=json.dumps(
                    [dict(title=s['title'], url=s['url'], text=s['text'][:600]) for s in r]) or 'no results'))
        _step(job, 'Writing the answer')
        msgs.append(dict(role='user', content='Now give your answer as JSON with the fields: verdict, confidence, kind, '
                                              'station, summary, reasons, caveats, listen_tips.'))
        m = _chat(model, msgs, fmt=SCHEMA)
        try:
            res = json.loads(m.get('content') or '{}')
        except ValueError:
            res = rule_verdict(ev)
            res['caveats'] = res.get('caveats', []) + ['The AI answer could not be read']
        job['result'] = res
        job['ai'] = dict(model=model)
    except Exception as e:                                   # never leave the panel spinning
        job['error'] = str(e)
        if 'evidence' in job and not job.get('result'):
            job['result'] = rule_verdict(job['evidence'])
    finally:
        job['done'] = True
        job['took_s'] = round(time.time() - job['t0'], 1)
        _step(job, 'Done in %.0f s' % job['took_s'])
        try:
            os.makedirs(IDIR, exist_ok=True)
            with open(os.path.join(IDIR, time.strftime('%Y%m%d-%H%M%S-') + '%dkHz.json' % round(ctx['freq'])), 'w',
                      encoding='utf-8') as f:
                json.dump({k: job.get(k) for k in ('freq', 'result', 'ai', 'sources', 'evidence', 'took_s', 'error')}, f,
                          ensure_ascii=False, indent=1)
        except OSError:
            pass


def start(ctx, info, mon):
    """ctx: freq, mode, rx {name, host, lat, lon}, shape {mode, why}. info: freq_info(); mon: monitor snapshot."""
    jid = uuid.uuid4().hex[:10]
    job = dict(id=jid, freq=ctx['freq'], t0=time.time(), steps=[], done=False)
    _jobs[jid] = job
    for k in [k for k, j in _jobs.items() if time.time() - j['t0'] > 3600]:
        _jobs.pop(k, None)
    threading.Thread(target=_run, args=(job, ctx, info, mon), daemon=True).start()
    return jid


def status(jid):
    j = _jobs.get(jid)
    if not j:
        return None
    return {k: v for k, v in j.items() if k != 't0'}


def ai_status():
    m, why = pick_model()
    return dict(model=m, note=why, ollama=OLLAMA)
