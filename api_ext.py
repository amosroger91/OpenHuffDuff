"""API routes that load into the running server without a restart.

webui_server.py hands any /api/ request it doesn't know to handle() here, and reloads this module whenever
the file changes. So a new endpoint added here works straight away, and nobody's audio drops for it.
"""
import sys

import identify
import monitor


def _srv():
    return sys.modules.get('__main__')          # webui_server (freq_info lives there)


def _send(h, obj, code=200):
    h._json(obj, code)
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
        if path == '/api/ext/version':
            return _send(h, {'ok': True})
    if method == 'POST':
        if path == '/api/identify':               # "what is this signal?"
            f = float(body['freq'])
            rx = body.get('rx') or {}
            qq = {'lat': rx.get('lat'), 'lon': rx.get('lon')} if rx.get('lat') is not None else {}
            m = monitor.get(q.get('sid', ''), create=False)
            jid = identify.start(dict(freq=f, mode=body.get('mode'), rx=rx, shape=body.get('shape')),
                                 _srv().freq_info(f, qq), m.snapshot() if m else None)
            return _send(h, {'id': jid})
    return None
