"""API routes that load into the running server without a restart.

webui_server.py hands any /api/ request it doesn't know to handle() here, and reloads this module whenever
the file changes. So a new endpoint added here works straight away, and nobody's audio drops for it.
"""
import sys

import importlib
import os
import threading
import time

import identify
import conversation
import station
import geolayers
import logbook
import monitor

# modules added after the server started aren't in its hot-reload list: reload them here when they change
EXTRA_HOT = ('logbook', 'geolayers', 'conversation', 'station')


def _watch():
    mt = {}
    while True:
        for name in EXTRA_HOT:
            m = sys.modules.get(name)
            try:
                t = os.path.getmtime(m.__file__)
            except (OSError, AttributeError, TypeError):
                continue
            if mt.get(name) not in (None, t):
                try:
                    importlib.reload(m)
                    print('hot reload: %s' % name, flush=True)
                except Exception as e:
                    print('hot reload of %s failed: %s' % (name, e), flush=True)
            mt[name] = t
        time.sleep(2)


if not getattr(sys, '_ohd_ext_watch', False):
    sys._ohd_ext_watch = True
    threading.Thread(target=_watch, daemon=True).start()


def _srv():
    return sys.modules.get('__main__')          # webui_server (freq_info lives there)


def _send(h, obj, code=200):
    h._json(obj, code)
    return True


def _download(h, text, name, ctype):
    b = text.encode('utf-8')
    h.send_response(200)
    h.send_header('Content-Type', ctype + '; charset=utf-8')
    h.send_header('Content-Disposition', 'attachment; filename="%s"' % name)
    h.send_header('Content-Length', str(len(b)))
    h.end_headers()
    h.wfile.write(b)
    return True


def handle(h, method, path, q, body):
    """True when this module answered the request, else None."""
    if method == 'GET':
        if path == '/api/identify/status':
            j = identify.status(q.get('id', ''))
            return _send(h, j if j else {'error': 'unknown job'}, 200 if j else 404)
        if path == '/api/identify/ai':
            return _send(h, identify.ai_status())
        if path == '/api/transcript':
            return _send(h, {'lines': identify.transcript(float(q['f']), tol=float(q.get('tol', 2.5)),
                                                         since_s=float(q.get('since', 86400)), limit=500)})
        if path == '/api/station':
            return _send(h, station.get())
        if path == '/api/conversations':
            return _send(h, {'sessions': conversation.listing()})
        if path == '/api/conversation':
            c = conversation.get(q.get('id', ''))
            return _send(h, c if c else {'error': 'no such conversation'}, 200 if c else 404)
        if path in ('/api/geo/cq', '/api/geo/itu'):
            b = geolayers.zones(path[-3:].strip('/')).encode('utf-8')
            h.send_response(200); h.send_header('Content-Type', 'application/json'); h.send_header('Cache-Control', 'max-age=86400')
            h.send_header('Content-Length', str(len(b))); h.end_headers(); h.wfile.write(b)
            return True
        if path == '/api/geo/dx':
            return _send(h, geolayers.dxcluster())
        if path == '/api/geo/sats':
            return _send(h, geolayers.satellites())
        if path == '/api/geo/events':
            return _send(h, geolayers.events())
        if path == '/api/geo/weather':
            return _send(h, geolayers.weather_tiles())
        if path == '/api/logbook':
            if q.get('view') == 'stations':
                return _send(h, {'stations': logbook.stations(q.get('q', ''))})
            return _send(h, {'entries': logbook.entries(q.get('q', ''), int(q.get('limit', 2000)))})
        if path == '/api/logbook/export':
            stamp = time.strftime('%Y%m%d-%H%M', time.gmtime())
            if q.get('fmt') == 'adif':
                return _download(h, logbook.to_adif(q.get('q', '')), 'openhuffduff-log-%s.adi' % stamp, 'text/plain')
            return _download(h, logbook.to_csv(q.get('q', '')), 'openhuffduff-log-%s.csv' % stamp, 'text/csv')
        if path == '/api/ext/version':
            return _send(h, {'ok': True})
    if method == 'POST':
        if path == '/api/logbook/add':            # written in by hand
            try:
                return _send(h, {'entry': logbook.add_manual(body.get('call'), body.get('freq'), body.get('mode'),
                                                             body.get('host'), body.get('note', ''), body.get('at'))})
            except (ValueError, TypeError) as ex:
                return _send(h, {'error': str(ex)}, 400)
        if path == '/api/logbook/remove':
            e = logbook.remove(body.get('id'))
            return _send(h, {'removed': e} if e else {'error': 'no such entry'}, 200 if e else 404)
        if path == '/api/station':
            try:
                return _send(h, station.save(body))
            except (ValueError, TypeError) as e:
                return _send(h, {'error': str(e)}, 400)
        if path == '/api/conversation/reset':
            if body.get('confirm') != 'erase':
                return _send(h, {'error': 'confirm with {"confirm": "erase"}'}, 400)
            n, name = conversation.reset()
            return _send(h, {'removed': n, 'backup': name})
        if path == '/api/logbook/reset':
            if body.get('confirm') != 'erase':          # the page must say so explicitly
                return _send(h, {'error': 'confirm with {"confirm": "erase"}'}, 400)
            n, name = logbook.reset()
            return _send(h, {'removed': n, 'backup': name})
        if path == '/api/logbook/restore':
            try:
                return _send(h, {'entry': logbook.restore(body.get('entry'))})
            except ValueError as ex:
                return _send(h, {'error': str(ex)}, 400)
        if path == '/api/identify':               # "what is this signal?"
            f = float(body['freq'])
            rx = body.get('rx') or {}
            qq = {'lat': rx.get('lat'), 'lon': rx.get('lon')} if rx.get('lat') is not None else {}
            m = monitor.get(q.get('sid', ''), create=False)
            jid = identify.start(dict(freq=f, mode=body.get('mode'), rx=rx, shape=body.get('shape')),
                                 _srv().freq_info(f, qq), m.snapshot() if m else None)
            return _send(h, {'id': jid})
    return None
