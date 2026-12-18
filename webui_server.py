#!/usr/bin/env python3
"""Local web UI for kiwitdoa: listen to public KiwiSDRs on a map, and triangulate transmitters.

    python webui_server.py [--port 8090]      then open http://127.0.0.1:8090/

Listens on 127.0.0.1 only. Audio is proxied: the server runs kiwirecorder in netcat mode for the
receiver you pick and forwards the PCM to the browser, which plays it with Web Audio.
"""
import argparse
import glob
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import audiotap
import bandplan
import kiwitdoa
import monitor
import identify
import api_ext
import propagation
import infra
import rxhealth
import knownlog
import stations

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, 'webui')
RUNS = os.path.join(HERE, 'runs')
STREAM = os.path.join(HERE, 'kiwi_stream.py')
USER = 'OpenHuffDuff'
MAX_LISTENERS = 2           # be gentle with volunteer receivers
CONNECT_TIMEOUT = 15        # s to wait for the first audio / waterfall data before giving up
MODES = {'am': (-4900, 4900), 'amn': (-2500, 2500), 'usb': (300, 2700), 'lsb': (-2700, -300),
         'cw': (300, 700), 'nbfm': (-6000, 6000)}
HOST_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9.\-]{0,252}$')

_lock = threading.Lock()
_receivers = {'t': 0, 'data': []}
_listeners = {}             # sid -> Listener (audio)
_waterfalls = {}            # sid -> Listener (waterfall, paired with the audio one)
_jobs = {}                  # id -> Job


# ----------------------------------------------------------------------------- who may talk to this server
# The server listens on this computer only, but a web page open in your browser could still send it requests
# (cross-site requests) or reach it under its own host name (DNS rebinding). So every request must:
#  - be addressed to localhost / 127.0.0.1 / [::1] on our port (stops DNS rebinding);
#  - not come from another site: Origin, when sent, must be ours; Sec-Fetch-Site must be same-origin or none;
#  - from a browser that doesn't send Sec-Fetch-Site, carry the SameSite=Strict cookie set with the page.
TOKEN = secrets.token_urlsafe(24)


def request_allowed(h):
    port = h.server.server_address[1]
    ours = {'127.0.0.1:%d' % port, 'localhost:%d' % port, '[::1]:%d' % port}
    if (h.headers.get('Host') or '').lower() not in ours:
        return False, 'wrong host'
    org = h.headers.get('Origin')
    if org and org.lower() not in {'http://' + x for x in ours}:
        return False, 'request from another site'
    sfs = (h.headers.get('Sec-Fetch-Site') or '').lower()
    if sfs in ('cross-site', 'same-site'):
        return False, 'request from another site'
    if not sfs and 'mozilla' in (h.headers.get('User-Agent') or '').lower():
        ck = h.headers.get('Cookie') or ''
        if ('ohd=' + TOKEN) not in ck and h.path.split('?')[0] not in ('/', '/index.html'):
            return False, 'reload the page'
    return True, ''


def known_receiver(host, port):
    """Only connect to receivers in the public KiwiSDR list, never to an arbitrary address."""
    try:
        return any(r['host'].lower() == host.lower() and int(r['port']) == int(port) for r in receivers())
    except Exception:
        return False


def check_host(h):
    if not HOST_RE.match(h or ''):
        raise ValueError('bad host')
    return h


def check_port(p):
    p = int(p)
    if not 1 <= p <= 65535:
        raise ValueError('bad port')
    return p


# ----------------------------------------------------------------------------- receivers

def receivers():
    with _lock:
        if time.time() - _receivers['t'] < 600 and _receivers['data']:
            return _receivers['data']
    data = kiwitdoa.fetch_receivers()
    for r in data:
        r['tdoa_ready'] = (not r['offline']) and r['tdoa_ok'] and r['fixes_min'] > 0
        r['full'] = bool(r['users_max']) and r['users'] >= r['users_max']
        r['api_ok'] = r.get('ext_api', 4) > 0       # 0: owner allows browser listeners only
        r['tdoa_ready'] = r['tdoa_ready'] and r['api_ok']
    with _lock:
        _receivers.update(t=time.time(), data=data)
    return data


# ----------------------------------------------------------------------------- listening

class Listener:
    """One kiwi_stream.py process: kind 'snd' (audio) or 'wf' (waterfall), retunable via stdin."""

    def __init__(self, sid, host, port, freq, mode=None, lo=0, hi=0, kind='snd', zoom=0, ts=None):
        self.sid, self.host, self.port, self.freq, self.mode, self.kind = sid, host, port, freq, mode, kind
        self.rssi = None
        self.err_lines = []
        self.started = time.time()
        # audio and waterfall share a websocket timestamp so the Kiwi counts them as one user
        self.ts = ts or ((int(time.time()) + os.getpid() + hash(sid)) & 0x7fffffff)
        cmd = [sys.executable, STREAM, '-s', host, '-p', str(port), '-f', '%.3f' % freq, '-u', USER,
               '--connect-retries', '1', '--connect-timeout', '5',
               '--busy-retries', '1', '--busy-timeout', '3', '--log', 'info']
        if kind == 'snd':
            cmd += ['--nc', '--nc-wav', '--progress', '-m', mode, '-L', str(int(lo)), '-H', str(int(hi))]
        else:
            cmd += ['--nc', '--wf', '-z', str(int(zoom))]
        self.proc = subprocess.Popen(cmd, cwd=kiwitdoa.KIWICLIENT, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, stdin=subprocess.PIPE, bufsize=0,
                                     env=dict(os.environ, KIWI_WS_TS=str(self.ts)))
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def command(self, obj):
        try:
            self.proc.stdin.write((json.dumps(obj) + '\n').encode())
            self.proc.stdin.flush()
            return True
        except OSError:
            return False

    def _read_stderr(self):
        buf = b''
        while True:
            c = self.proc.stderr.read(256)
            if not c:
                break
            buf += c
            parts = re.split(rb'[\r\n]', buf)
            buf = parts.pop()
            for p in parts:
                m = re.search(rb'RSSI:\s*(-?[\d.]+)', p)
                if m:
                    self.rssi = float(m.group(1))
                elif p.strip():
                    self.err_lines = (self.err_lines + [p.decode('utf-8', 'replace').strip()])[-20:]

    def running(self):
        return self.proc.poll() is None

    def stop(self):
        if self.running():
            self.proc.kill()

    def read_first(self, n, timeout=CONNECT_TIMEOUT):
        """Read the first n bytes, giving up (and killing the process) after timeout seconds."""
        timer = threading.Timer(timeout, self.stop)
        timer.daemon = True
        timer.start()
        b = b''
        try:
            while len(b) < n:
                c = self.proc.stdout.read(n - len(b))
                if not c:
                    return None
                b += c
            return b
        finally:
            timer.cancel()

    def why_failed(self):
        """A readable reason for a connection that produced nothing."""
        time.sleep(0.2)
        text = ' '.join(self.err_lines).lower()
        for pat, msg in (
                ('too_busy', 'all of its channels are in use'),
                ('busy', 'all of its channels are in use'),
                ('badp', 'it needs a password'),
                ('password', 'it needs a password'),
                ('down', 'it is down or being updated'),
                ('getaddrinfo', 'its address could not be found'),
                ('refused', 'it refused the connection'),
                ('timed out', 'it did not answer'),
                ('closed the connection unexpectedly',
                 'it dropped the connection without sending anything. The owner probably allows browser '
                 'listeners only, or its slots for apps like this one are full'),
        ):
            if pat in text:
                return 'Receiver unavailable: ' + msg + '.'
        errs = [l for l in self.err_lines if re.search(r'error|fail|exception|refus|denied', l, re.I)]
        if errs:
            return 'Receiver unavailable: ' + re.sub(r'^\S+ \S+ pid\s+\d+ ', '', errs[-1])
        return 'Receiver did not respond within %d s.' % CONNECT_TIMEOUT


def stop_listener(sid):
    with _lock:
        ls = [_listeners.pop(sid, None), _waterfalls.pop(sid, None)]
    for l in ls:
        if l:
            l.stop()


def start_listener(sid, host, port, freq, mode, lo, hi):
    stop_listener(sid)
    with _lock:
        for k in [k for k, v in _listeners.items() if not v.running()]:
            _listeners.pop(k)
        while len(_listeners) >= MAX_LISTENERS:            # drop the oldest
            k = min(_listeners, key=lambda k: _listeners[k].started)
            _listeners.pop(k).stop()
            w = _waterfalls.pop(k, None)
            if w:
                w.stop()
        l = Listener(sid, host, port, freq, mode, lo, hi)
        _listeners[sid] = l
    return l


# ----------------------------------------------------------------------------- TDoA jobs

class Job:
    def __init__(self, params):
        self.id = time.strftime('ui-%Y%m%d-%H%M%S')
        self.dir = os.path.join(RUNS, self.id)
        self.params = params
        self.status = 'queued'
        self.log = []
        self.progress = ''
        self.started = time.time()
        self.cancelled, self._proc = False, None
        threading.Thread(target=self._run, daemon=True).start()

    def cancel(self, why='cancelled'):
        """Stop the run: kills the recorder/solver, which closes its receiver connections."""
        self.cancelled = why
        p = self._proc
        if p and p.poll() is None:
            try:
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(p.pid)], capture_output=True) if os.name == 'nt' \
                    else p.kill()
            except OSError:
                pass

    def _check(self):
        if self.cancelled:
            raise RuntimeError(self.cancelled)

    def _sh(self, args):
        self._check()
        p = subprocess.Popen([sys.executable, '-u', os.path.join(HERE, 'kiwitdoa.py')] + args, cwd=HERE,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        self._proc = p
        buf = b''
        while True:
            c = p.stdout.read(512)
            if not c:
                break
            buf += c
            parts = re.split(rb'[\r\n]', buf)
            buf = parts.pop()
            for line in parts:
                s = line.decode('utf-8', 'replace').rstrip()
                if s.startswith('receiving from') or s.startswith('comparing receivers'):
                    self.progress = s
                elif s and not s.startswith('Block:') and 'HTTP 307' not in s:
                    self.log.append(s)
        return p.wait()

    def _choose(self):
        """Locate's receiver choice, as validated against known transmitters: candidates 400-2600 km
        around a centre, a 6 s probe of ~14 of them, then the 6 that hear the modulation best while
        surrounding the centre."""
        P = self.params
        c = P['center']
        # A known transmitter on this frequency, on air now and within reach of where you are looking,
        # is a better centre than the map. Only receiver choice uses it; the solver never sees it.
        try:
            known = [o for o in stations.DB.on(P['freq'], 1.0) if o.get('on_air') and o['site'].get('exact')]
            known = [o for o in known if kiwitdoa.ground_km(c[0], c[1], o['site']['lat'], o['site']['lon']) < 9000]
            if known:
                o = min(known, key=lambda o: kiwitdoa.ground_km(c[0], c[1], o['site']['lat'], o['site']['lon']))
                c = (o['site']['lat'], o['site']['lon'])
                self.log.append('choosing receivers around %s (%s), listed on this frequency now' % (o['site']['name'], o['station']))
        except Exception as e:
            self.log.append('(station list unavailable: %s)' % e)
        with _lock:
            busy = {'%s:%d' % (l.host, l.port) for l in _listeners.values() if l.running()}
        cands = kiwitdoa.usable(receivers(), P['freq'])
        pool = []
        for rmax in (2600, 4000, 6000):
            pool = kiwitdoa.pick_ring(cands, 14, c, 400, rmax, busy | rxhealth.bad_keys())
            if len(pool) >= 8:
                break
        if len(pool) < 3:
            raise RuntimeError('too few receivers cover %.1f kHz around there' % P['freq'])
        self.status = 'probing'
        self.log.append('test-listening on %d receivers for 6 s…' % len(pool))
        snr = kiwitdoa.probe(pool, P['freq'], os.path.join(self.dir, 'probe'))
        self._check()
        for r in pool:
            k = '%s:%d' % (r['host'], r['port'])
            rxhealth.record(k, snr.get(k) is not None, 'no data in the Locate test-listen')
        for r in sorted(pool, key=lambda r: -(snr.get('%s:%d' % (r['host'], r['port'])) or -99)):
            v = snr.get('%s:%d' % (r['host'], r['port']))
            self.log.append('  %-40s %s' % ('%s:%d' % (r['host'], r['port']), '%5.1f dB' % v if v is not None else 'no data'))
        chosen = kiwitdoa.pick_heard(pool, snr, 6, c)
        P['rx_pos'] = [(r['lat'], r['lon']) for r in chosen]
        self.center = c
        if len(chosen) < 3:
            raise RuntimeError('only %d receivers hear this signal clearly (need 3). Try a stronger signal or '
                               'another time of day.' % len(chosen))
        P['rx'] = ['%s:%d' % (r['host'], r['port']) for r in chosen]
        self.log.append('using: ' + ', '.join(P['rx']))
        # a Kiwi takes one connection per address: give the test connections time to close
        self.status = 'waiting'
        for k in range(60, 0, -1):
            self._check()
            self.progress = 'waiting %d s' % k
            time.sleep(1)
        self.progress = ''

    def _record_reference(self):
        """Calibration: a known broadcaster on air now, recorded on the same receivers right after the
        target, so the solver can measure each receiver's path error on a known site and subtract it.
        Returns the reference (also saved to reference.json), or None to solve without calibration."""
        P = self.params
        center = getattr(self, 'center', None) or P.get('center')
        if not center:
            self.log.append('calibration: needs automatic receiver choice; skipped')
            return None
        pos = P.get('rx_pos') or []
        refs = stations.DB.references(center, P['freq'], rx=pos)
        if not refs:
            self.log.append('calibration: no known transmitter on air now suits these receivers; skipped')
            return None
        ref = refs[0]
        P['reference'] = ref
        self.log.append('calibration: reference %s on %.1f kHz at %s (%d km from the search centre)' % (
            ref['station'], ref['khz'], ref['site'], ref['dist_km']))
        self.status = 'waiting'
        for k in range(60, 0, -1):        # the target connections must close first (one per address)
            self._check()
            self.progress = 'waiting %d s before the calibration recording' % k
            time.sleep(1)
        self.status = 'calibrating'
        rd = os.path.join(self.dir, 'ref')
        rc = self._sh(['record', '--freq', '%.3f' % ref['khz'], '--rx', ','.join(P['rx']),
                       '--seconds', str(P['seconds']), '--bw', str(P['bw']), '--out', rd])
        self._check()
        if rc != 0 or not glob.glob(os.path.join(rd, '*.wav')):
            self.log.append('calibration: reference recording failed; solving without it')
            return None
        json.dump(ref, open(os.path.join(self.dir, 'reference.json'), 'w'), indent=1)
        return ref

    def _run(self):
        P = self.params
        try:
            if P.get('center'):
                self._choose()
            self.status = 'recording'
            rc = self._sh(['record', '--freq', '%.3f' % P['freq'], '--rx', ','.join(P['rx']),
                           '--seconds', str(P['seconds']), '--bw', str(P['bw']), '--out', self.dir])
            for ln in self.log:                       # which receivers delivered the recording
                m = re.match(r'^\s+(ok|FAIL)\s+(\S+:\d+)\s*(.*)$', ln)
                if m:
                    rxhealth.record(m.group(2), m.group(1) == 'ok', m.group(3), soft='busy' in m.group(3).lower())
            if rc != 0:
                raise RuntimeError('recording failed (exit %d)' % rc)
            ref = self._record_reference() if P.get('calibrate') else None
            self.status = 'solving'
            self.progress = ''
            args = ['solve', self.dir, '--lp', str(P['lp'])]
            if ref:
                args += ['--ref', os.path.join(self.dir, 'ref'), '--ref-site', '%.5f,%.5f' % (ref['lat'], ref['lon'])]
            if P.get('within'):
                args += ['--within', P['within']]
            if P.get('model'):
                args += ['--model', P['model']]
            rc = self._sh(args)
            self._check()
            self.status = 'done' if rc == 0 and os.path.exists(os.path.join(self.dir, 'result.json')) else 'failed'
        except Exception as e:
            self.log.append(('stopped: %s' if self.cancelled else 'error: %s') % e)
            self.status = 'cancelled' if self.cancelled else 'failed'

    def to_json(self):
        out = dict(id=self.id, status=self.status, log=self.log[-200:], params=self.params, progress=self.progress,
                   elapsed=time.time() - self.started)
        out.update(load_result(self.dir) if self.status == 'done' else {})
        return out


def _enrich(o):
    o['service'] = bandplan.classify(o['khz'], o['station'], o['lang'], o['kind'])
    o['service_label'], o['colour'] = bandplan.SERVICES[o['service']][:2]
    o['operator_note'] = bandplan.operator_note(o['station'])
    return o


def freq_info(khz, q):
    """Band allocation, service channels, and scheduled stations at khz. Optional lat/lon (the receiver
    you're listening on) adds distance and bearing to each transmitter."""
    rx = (float(q['lat']), float(q['lon'])) if q.get('lat') and q.get('lon') else None
    tol = min(5.0, max(0.1, float(q.get('tol', 2.5))))
    sts, seen = [], set()
    for o in stations.DB.on(khz, tol=tol, rx=rx, limit=400):
        k = (o['station'], o['khz'], o['time'], o['days'], o['site'].get('name'), o['lang'])
        if k not in seen:
            seen.add(k)
            sts.append(_enrich(o))
    on_now, seen = [], set()
    for o in sts:                          # one line per station+site on air now; languages merged
        if o['on_air'] and abs(o['df']) <= 0.6:
            k = (o['station'], o['site'].get('name'))
            if k in seen:
                prev = next(x for x in on_now if (x['station'], x['site'].get('name')) == k)
                if o['lang_name'] and o['lang_name'] not in prev['lang_name']:
                    prev['lang_name'] += ', ' + o['lang_name']
                continue
            seen.add(k)
            on_now.append(dict(o))
    # one schedule row per station/site/time on the exact frequency, for the "today" table
    sched = sorted((o for o in sts if abs(o['df']) <= 0.6), key=lambda o: (o['time'], o['station']))
    near = [o for o in sts if abs(o['df']) > 0.6 and o['on_air']]
    return dict(khz=khz, band=bandplan.describe(khz), on_now=on_now[:40], schedule=sched[:120],
                nearby=near[:30], utc=stations.utcnow().strftime('%H:%M'),
                db=dict(loaded=bool(stations.DB.entries), season=stations.DB.season))


def load_result(d):
    out = {}
    rf, cf = os.path.join(d, 'result.json'), os.path.join(d, 'contours.geojson')
    if os.path.exists(rf):
        out['result'] = json.load(open(rf))
    if os.path.exists(cf):
        out['contours'] = json.load(open(cf))
    # compare the fix with the transmitters the schedule lists on this frequency at recording time
    rj = os.path.join(d, 'run.json')
    if out.get('result') and os.path.exists(rj):
        try:
            run = json.load(open(rj))
            t = stations.dt.datetime.strptime(run['recorded_utc'], '%Y-%m-%dT%H:%M:%SZ')
            b = out['result']['best']
            out['known_check'] = stations.DB.check_fix(run['freq_khz'], b['lat'], b['lon'], t)
            knownlog.record(d, out['result'], run, out['known_check'])
        except Exception as e:
            out['known_check'] = dict(verdict='error', error=str(e))
    return out


# ----------------------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'          # bodies end at connection close: simple streaming

    def log_message(self, fmt, *args):
        a0 = str(args[0]) if args else ''
        if '/api/listen/status' not in a0 and '/api/tdoa/' not in a0 and '/api/monitor' not in a0:
            sys.stderr.write('%s %s\n' % (time.strftime('%H:%M:%S'), fmt % args))

    def _json(self, obj, code=200):
        b = json.dumps(kiwitdoa.json_clean(obj), allow_nan=False).encode()   # older results may hold NaN
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(b)

    def _file(self, path, ctype=None, cookie=None):
        if not os.path.isfile(path):
            return self._json({'error': 'not found'}, 404)
        ext = os.path.splitext(path)[1].lower()
        ctype = ctype or {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css',
                          '.png': 'image/png', '.json': 'application/json',
                          '.geojson': 'application/json'}.get(ext, 'application/octet-stream')
        b = open(path, 'rb').read()
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b)))
        if cookie:
            self.send_header('Set-Cookie', cookie)
            self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(b)

    def _guard(self):
        ok, why = request_allowed(self)
        if not ok:
            self._json({'error': 'refused: ' + why}, 403)
        return ok

    def do_GET(self):
        if not self._guard():
            return
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            if u.path in ('/', '/index.html'):
                return self._file(os.path.join(WEB, 'index.html'), cookie='ohd=%s; Path=/; HttpOnly; SameSite=Strict' % TOKEN)
            if u.path == '/static/app.css':
                return self._file(os.path.join(WEB, 'app.css'), 'text/css; charset=utf-8')
            if u.path == '/static/app.js':          # the page script, kept as section files, joined in order
                js = ''.join(open(f, encoding='utf-8').read() for f in sorted(glob.glob(os.path.join(WEB, 'js', '*.js'))))
                body = js.encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/javascript; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)
                return
            m = re.match(r'^/static/([\w\-]+\.(webp|png|svg))$', u.path)
            if m:
                return self._file(os.path.join(WEB, m.group(1)), {'webp': 'image/webp', 'png': 'image/png', 'svg': 'image/svg+xml'}[m.group(2)])
            if u.path == '/api/receivers':
                out = []
                for r in receivers():
                    h = rxhealth.info('%s:%d' % (r['host'], r['port']))
                    out.append(dict(r, health=h) if h else r)
                return self._json(out)
            if u.path == '/api/listen':
                return self._listen(q)
            if u.path == '/api/waterfall':
                return self._waterfall(q)
            if u.path == '/api/monitor':
                m = monitor.get(q.get('sid', ''), create=False)
                t = audiotap.find(q.get('sid', ''))
                out = m.snapshot(int(q.get('since', 0))) if m else dict(lines=[], seq=0, calls=[], state={})
                out['recording'] = t.record_info() if t else None
                out['buffered_s'] = t.buffered_s() if t else 0
                return self._json(out)
            if u.path == '/api/recordings':
                return self._json(dict(recordings=audiotap.recordings(), ffmpeg=bool(audiotap.FFMPEG)))
            m = re.match(r'^/recordings/([\w.\-]+\.mp3)$', u.path)
            if m:
                return self._file(os.path.join(audiotap.REC_DIR, m.group(1)), 'audio/mpeg')
            if u.path == '/api/listen/status':
                l = _listeners.get(q.get('sid', ''))
                if l and l.freq:
                    propagation.psk_want(l.freq)        # keep the tuned band's PSK data fresh
                if not l:
                    return self._json({'running': False})
                return self._json(dict(running=l.running(), rssi=l.rssi, host=l.host, port=l.port,
                                       freq=l.freq, mode=l.mode, errors=l.err_lines[-3:]))
            if u.path == '/api/freqinfo':          # what is this frequency for, and who is on it
                return self._json(freq_info(float(q['f']), q))
            if u.path == '/api/bandmap':           # allocations, channels and stations for a span (waterfall labels)
                lo, hi = float(q['lo']), float(q['hi'])
                if hi - lo > 32000:
                    raise ValueError('span too wide')
                out = bandplan.range_(lo, hi)
                st = stations.DB.range(lo, hi, only_on_air=True, limit=1500) if hi - lo <= 2500 else []
                for o in st:
                    o['service'] = bandplan.classify(o['khz'], o['station'], o['lang_code'], o['kind'])
                out['stations'] = st
                return self._json(out)
            if u.path == '/api/tzloc':                # rough location from the browser's time zone, computed locally
                ll = propagation.tz_location(q.get('tz', ''))
                return self._json(dict(lat=ll[0], lon=ll[1]) if ll else {'error': 'unknown time zone'}, 200 if ll else 404)
            if u.path == '/api/knownlog':
                return self._json(knownlog.summary())
            if u.path == '/api/health':
                sid = q.get('sid', '')
                with _lock:
                    l, w = _listeners.get(sid), _waterfalls.get(sid)
                    jobs = [j.id for j in _jobs.values() if j.status not in ('done', 'failed', 'cancelled')] if '_jobs' in globals() else []
                return self._json({
                    'audio': bool(l and l.running()), 'waterfall': bool(w and w.running()),
                    'receiver': ('%s:%d' % (l.host, l.port)) if l else None,
                    'osm': {'pending': len(infra._queued), 'fetching': bool(infra._status['fetching']),
                            'error': infra._status['error']},
                    'psk_age_s': round(time.time() - propagation._psk['last']) if propagation._psk['last'] else None,
                    'jobs': jobs})
            if u.path == '/api/infra/prefetch':
                try:
                    bb = [float(x) for x in q.get('bbox', '').split(',')]
                    return self._json(infra.prefetch(*bb))
                except ValueError:
                    return self._json({'error': 'bad bbox'}, 400)
            if u.path == '/api/infra':
                try:
                    bb = [float(x) for x in q.get('bbox', '').split(',')]
                    return self._json(infra.features(q.get('kind', ''), *bb))
                except ValueError:
                    return self._json({'error': 'bad bbox'}, 400)
            m = re.match(r'^/api/prop/(muf|fof2|aurora|drap|spacewx|wspr|psk)$', u.path)
            if m:                                   # propagation map layers (public sources, cached)
                k = m.group(1)
                try:
                    d = (propagation.contours('mufd') if k == 'muf' else propagation.contours('fof2') if k == 'fof2'
                         else propagation.aurora() if k == 'aurora' else propagation.drap() if k == 'drap'
                         else propagation.spacewx() if k == 'spacewx'
                         else propagation.pskreporter(float(q.get('f', 14074))) if k == 'psk'
                         else propagation.wspr(float(q.get('f', 14074)), float(q.get('min', 30))))
                except (OSError, ValueError, KeyError) as e:
                    return self._json({'error': '%s data unavailable: %s' % (k, e)}, 502)
                return self._json(d)
            if u.path == '/api/stations/search':
                res = stations.DB.search(q.get('q', ''), limit=120)
                for o in res:
                    _enrich(o)
                return self._json(dict(results=res))
            if u.path == '/api/stations/info':
                return self._json(dict(stations.DB.info(), services=bandplan.SERVICES))
            if u.path == '/api/tdoa':
                jobs = sorted(_jobs.values(), key=lambda j: j.started, reverse=True)
                past = [os.path.basename(os.path.dirname(f))
                        for f in sorted(glob.glob(os.path.join(RUNS, '*', 'result.json')), reverse=True)]
                return self._json(dict(active=[j.id for j in jobs if j.status in ('queued', 'probing', 'waiting', 'recording', 'calibrating', 'solving')],
                                       runs=past))
            m = re.match(r'^/api/tdoa/([\w\-]+)$', u.path)
            if m:
                j = _jobs.get(m.group(1))
                if j:
                    return self._json(j.to_json())
                d = os.path.join(RUNS, m.group(1))
                if os.path.isdir(d):
                    r = dict(id=m.group(1), status='done', log=[])
                    r.update(load_result(d))
                    return self._json(r)
                return self._json({'error': 'no such job'}, 404)
            m = re.match(r'^/runs/([\w\-]+)/([\w\-.]+)$', u.path)
            if m:
                return self._file(os.path.join(RUNS, m.group(1), m.group(2)))
            if sys.modules['api_ext'].handle(self, 'GET', u.path, q, None):   # routes that load without a restart
                return
            return self._json({'error': 'not found'}, 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except ValueError as e:
            self._json({'error': str(e)}, 400)

    def do_POST(self):
        if not self._guard():
            return
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        n = int(self.headers.get('Content-Length') or 0)
        body = json.loads(self.rfile.read(n) or b'{}') if n else {}
        try:
            if u.path == '/api/listen/stop':
                stop_listener(q.get('sid', ''))
                t = audiotap.find(q.get('sid', ''))
                rec = t.record_stop() if t else None
                return self._json({'ok': True, 'recording': rec})
            if u.path == '/api/monitor/config':
                m = monitor.get(q.get('sid', ''))
                m.config(voice=body.get('voice'), cw=body.get('cw'))
                if body.get('clear'):
                    m.clear()
                return self._json({'ok': True})
            if u.path == '/api/record/start':
                t = audiotap.find(q.get('sid', ''))
                if not t:
                    return self._json({'error': 'not listening'}, 409)
                return self._json(t.record_start(back_s=float(body.get('back', 0) or 0)))
            if u.path == '/api/record/stop':
                t = audiotap.find(q.get('sid', ''))
                return self._json({'recording': t.record_stop() if t else None})
            if u.path == '/api/tdoa':
                return self._start_tdoa(body)
            m = re.match(r'^/api/tdoa/([\w\-]+)/cancel$', u.path)
            if m:
                j = _jobs.get(m.group(1))
                if not j:
                    return self._json({'error': 'no such job'}, 404)
                j.cancel(body.get('why') or 'cancelled')
                return self._json({'ok': True})
            if u.path == '/api/radio/tune':           # retune the running audio stream, no reconnect
                l = _listeners.get(q.get('sid', ''))
                if not l or not l.running():
                    return self._json({'error': 'not listening'}, 409)
                freq, mode = float(body['freq']), body.get('mode', l.mode)
                if not 0 < freq <= 32000 or mode not in MODES:
                    raise ValueError('bad frequency or mode')
                lo, hi = MODES[mode]
                l.command(dict(freq=freq, mode=mode, lo=lo, hi=hi))
                l.freq, l.mode = freq, mode
                t = audiotap.find(q.get('sid', ''))
                if t:
                    t.retune(freq + (0.5 if mode == 'cw' else 0), mode)
                return self._json({'ok': True, 'lo': lo, 'hi': hi})
            if u.path == '/api/radio/wf':             # re-centre / zoom the running waterfall
                w = _waterfalls.get(q.get('sid', ''))
                if not w or not w.running():
                    return self._json({'error': 'no waterfall'}, 409)
                cf, zoom = float(body['cf']), int(body['zoom'])
                if not 0 <= cf <= 32000 or not 0 <= zoom <= 14:
                    raise ValueError('bad cf or zoom')
                w.command(dict(cf=cf, zoom=zoom))
                return self._json({'ok': True})
            if sys.modules['api_ext'].handle(self, 'POST', u.path, q, body) is not None:
                return
            return self._json({'error': 'not found'}, 404)
        except ValueError as e:
            self._json({'error': str(e)}, 400)

    def _start_tdoa(self, b):
        with _lock:
            if any(j.status in ('queued', 'probing', 'waiting', 'recording', 'calibrating', 'solving') for j in _jobs.values()):
                return self._json({'error': 'a triangulation is already running'}, 409)
        freq = float(b['freq'])
        if not 0 < freq <= 32000:
            raise ValueError('frequency out of range')
        if b.get('center'):
            la, lo = [float(x) for x in b['center']]
            if not (-90 <= la <= 90 and -180 <= lo <= 360):
                raise ValueError('bad centre')
            params = dict(freq=freq, center=(la, lo), rx=[], seconds=30, bw=10000,
                          lp=float(min(10000, max(0, float(b.get('lp', 3500))))), model='auto',
                          calibrate=bool(b.get('calibrate')))
            j = Job(params)
            _jobs[j.id] = j
            return self._json({'id': j.id})
        rx = []
        for hp in b.get('rx', []):
            h, _, p = str(hp).partition(':')
            h, p = check_host(h), check_port(p or 8073)
            if not known_receiver(h, p):
                raise ValueError('%s:%d is not in the public KiwiSDR list' % (h, p))
            rx.append('%s:%d' % (h, p))
        # A KiwiSDR refuses a second connection from the same address, and a new one can kick out the
        # first: leave out any receiver this computer is listening on right now.
        with _lock:
            busy = {'%s:%d' % (l.host, l.port) for l in _listeners.values() if l.running()}
        skipped = [r for r in rx if r in busy]
        rx = [r for r in rx if r not in busy]
        if not 3 <= len(rx) <= 10:
            raise ValueError('pick 3 to 10 receivers' + (' (left out %s: you are listening on it)' % ', '.join(skipped)
                                                         if skipped else ''))
        params = dict(freq=freq, rx=rx, seconds=int(min(60, max(10, int(b.get('seconds', 30))))),
                      bw=int(min(20000, max(1000, int(b.get('bw', 10000))))),
                      lp=float(min(10000, max(0, float(b.get('lp', 3500))))))
        if b.get('within'):
            la, lo, km = [float(x) for x in str(b['within']).split(',')]
            params['within'] = '%.4f,%.4f,%.0f' % (la, lo, km)
        if b.get('model') in ('auto', 'ground', 'sky'):
            params['model'] = b['model']
        j = Job(params)
        if skipped:
            j.log.append('left out (you are listening on it): ' + ', '.join(skipped))
        _jobs[j.id] = j
        self._json({'id': j.id})

    def _waterfall(self, q):
        sid = q.get('sid', '')
        l = _listeners.get(sid)
        if not l or not l.running():
            return self._json({'error': 'start audio first'}, 409)
        cf = float(q.get('cf', l.freq))
        zoom = int(q.get('zoom', 6))
        if not 0 <= cf <= 32000 or not 0 <= zoom <= 14:
            raise ValueError('bad cf or zoom')
        with _lock:
            old = _waterfalls.pop(sid, None)
            w = Listener(sid, l.host, l.port, cf, kind='wf', zoom=zoom, ts=l.ts)
            _waterfalls[sid] = w
        if old:
            old.stop()

        def readn(n):
            b = b''
            while len(b) < n:
                c = w.proc.stdout.read(n - len(b))
                if not c:
                    return None
                b += c
            return b

        first = w.read_first(12)
        if first is None:
            w.stop()
            return self._json({'error': w.why_failed()}, 502)
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            hdr = first
            while hdr:
                n = int.from_bytes(hdr[0:4], 'little')
                data = readn(n)
                if data is None:
                    break
                self.wfile.write(hdr + data)
                self.wfile.flush()
                hdr = readn(12)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            w.stop()
            with _lock:
                if _waterfalls.get(sid) is w:
                    _waterfalls.pop(sid)

    def _listen(self, q):
        sid = q.get('sid', '')
        if not re.match(r'^[\w\-]{4,64}$', sid):
            raise ValueError('bad sid')
        host, port = check_host(q.get('host')), check_port(q.get('port', 8073))
        if not known_receiver(host, port):
            raise ValueError('%s:%d is not in the public KiwiSDR list' % (host, port))
        freq = float(q.get('freq', 0))
        if not 0 < freq <= 32000:
            raise ValueError('frequency out of range')
        mode = q.get('mode', 'am')
        if mode not in MODES:
            raise ValueError('bad mode')
        lo, hi = MODES[mode]
        l = start_listener(sid, host, port, freq, mode, lo, hi)
        # the WAV header arrives once the Kiwi has accepted us and sent the first audio
        hdr = l.read_first(44)
        if not hdr or hdr[:4] != b'RIFF':
            l.stop()
            with _lock:
                if _listeners.get(sid) is l:
                    _listeners.pop(sid)
            why = l.why_failed()
            rxhealth.record('%s:%d' % (host, port), False, why, soft='channels are in use' in why)
            return self._json({'error': why}, 502)
        rxhealth.record('%s:%d' % (host, port), True)
        channels = int.from_bytes(hdr[22:24], 'little')
        rate = int.from_bytes(hdr[24:28], 'little')
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('X-Sample-Rate', str(rate))
        self.send_header('X-Channels', str(channels))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        tap = audiotap.get(sid)
        rx = (float(q['lat']), float(q['lon'])) if q.get('lat') and q.get('lon') else None
        tap.start(rate, freq + (0.5 if mode == 'cw' else 0), mode, host, rx)   # CW listens 500 Hz below the dial
        try:
            while True:
                c = l.proc.stdout.read(2048)
                if not c:
                    break
                tap.feed(c)
                self.wfile.write(c)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            l.stop()
            with _lock:
                if _listeners.get(sid) is l:
                    _listeners.pop(sid)


# ----------------------------------------------------------------------------- hot reload
# Code changes to these modules load into the running server, so listeners keep their streams. The web
# page is read from disk on every request already, and the solver runs as a separate process. Only a change
# to this file itself needs a restart (and the page then reconnects on its own within a few seconds).
HOT_MODULES = ('bandplan', 'callsigns', 'stations', 'propagation', 'infra', 'tdoa_geo', 'tdoa_receivers', 'tdoa_io',
               'tdoa_corr', 'kiwitdoa', 'rxhealth', 'knownlog', 'digimodes', 'ionosphere', 'identify', 'logbook', 'monitor', 'api_ext')


def _hot_reload_loop():
    import importlib
    mt = {}
    for name in HOT_MODULES:
        try:
            mt[name] = os.path.getmtime(sys.modules[name].__file__)
        except (KeyError, OSError, AttributeError):
            pass
    while True:
        time.sleep(2)
        reload_kt = False
        for name in HOT_MODULES:
            m = sys.modules.get(name)
            try:
                t = os.path.getmtime(m.__file__)
            except (OSError, AttributeError, TypeError):
                continue
            if t != mt.get(name) or (name == 'kiwitdoa' and reload_kt):
                mt[name] = t
                reload_kt = reload_kt or name.startswith('tdoa_')   # kiwitdoa re-exports them
                try:
                    importlib.reload(m)
                    print('hot reload: %s' % name, flush=True)
                except Exception as e:                     # a half-saved file: keep the old code, try again
                    mt[name] = 0
                    print('hot reload of %s failed, keeping the old code: %s' % (name, e), flush=True)


def main():
    ap = argparse.ArgumentParser(description='kiwitdoa web UI')
    ap.add_argument('--port', type=int, default=8090, help='port (the next free one is used if it is taken)')
    ap.add_argument('--open', action='store_true', help='open the page in the default browser once running')
    a = ap.parse_args()
    os.makedirs(RUNS, exist_ok=True)
    threading.Thread(target=lambda: stations.DB.ensure(), daemon=True).start()   # load the station list early
    threading.Thread(target=propagation.psk_background, daemon=True).start()     # PSK Reporter, 1 query / 5 min
    propagation.psk_want(14074)
    threading.Thread(target=_hot_reload_loop, daemon=True).start()
    srv = None
    for port in range(a.port, a.port + 20):
        try:
            srv = ThreadingHTTPServer(('127.0.0.1', port), Handler)
            break
        except OSError:
            print('port %d is taken, trying %d' % (port, port + 1), flush=True)
    if srv is None:
        sys.exit('no free port in %d-%d' % (a.port, a.port + 19))
    srv.daemon_threads = True
    url = 'http://localhost:%d/' % srv.server_address[1]
    print('OpenHuffDuff on %s' % url, flush=True)
    if a.open:
        import webbrowser
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    finally:
        for l in list(_listeners.values()):
            l.stop()


if __name__ == '__main__':
    main()
