"""All your data in one portable SQLite file: data/openhuffduff.db (or the path in OHD_DB).

SQLite comes with Python, needs no server, and the whole database is that one file: copy it to move or back
up everything (the logbook, every transcript, your station, receiver health, the Locate accuracy record).
Downloaded reference data (schedules, zone maps, map caches) stays as plain cache files in data/.

Tables
  kv(key, value)                     small settings: your station, receiver health
  docs(coll, key, t, data)           records kept whole: logbook entries ('log'), known-site Locate runs ('known')
  lines(id, t, freq, kind, data)     every decoded line, per channel (the transcripts)
  archive(id, name, t, data)         what a Reset removed, kept so it can be put back
On first use, the older files (logbook.json, station.json, rx_health.json, known_log.jsonl, transcripts/*.jsonl)
are imported and renamed *.imported.
"""
import glob
import json
import os
import sqlite3
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('OHD_DATA') or os.path.join(HERE, 'data')
PATH = os.environ.get('OHD_DB') or os.path.join(DATA, 'openhuffduff.db')
_lock = globals().get('_lock') or threading.RLock()
_conn = globals().get('_conn')

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS docs(coll TEXT, key TEXT, t REAL, data TEXT, PRIMARY KEY(coll, key));
CREATE TABLE IF NOT EXISTS lines(id INTEGER PRIMARY KEY AUTOINCREMENT, t REAL, freq REAL, kind TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS lines_freq_t ON lines(freq, t);
CREATE INDEX IF NOT EXISTS lines_t ON lines(t);
CREATE TABLE IF NOT EXISTS archive(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, t REAL, data TEXT);
"""


def conn():
    global _conn
    with _lock:
        if _conn is None:
            os.makedirs(os.path.dirname(PATH), exist_ok=True)
            c = sqlite3.connect(PATH, check_same_thread=False, isolation_level=None, timeout=10)
            c.execute('PRAGMA journal_mode=WAL')
            c.execute('PRAGMA synchronous=NORMAL')
            c.executescript(SCHEMA)
            _conn = c
            _migrate()
        return _conn


def q(sql, args=()):
    with _lock:
        return conn().execute(sql, args).fetchall()


def tx(fn):
    """Run fn(connection) in one transaction."""
    with _lock:
        c = conn()
        c.execute('BEGIN')
        try:
            out = fn(c)
            c.execute('COMMIT')
            return out
        except Exception:
            c.execute('ROLLBACK')
            raise


# ----------------------------------------------------------------------------- key / value
def kv_get(key, default=None):
    r = q('SELECT value FROM kv WHERE key=?', (key,))
    return json.loads(r[0][0]) if r else default


def kv_set(key, value):
    q('INSERT OR REPLACE INTO kv(key, value) VALUES(?, ?)', (key, json.dumps(value, ensure_ascii=False)))


# ----------------------------------------------------------------------------- documents
def docs(coll):
    return [json.loads(d) for (d,) in q('SELECT data FROM docs WHERE coll=? ORDER BY t', (coll,))]


def doc_put(coll, key, data, t=None):
    q('INSERT OR REPLACE INTO docs(coll, key, t, data) VALUES(?, ?, ?, ?)',
      (coll, str(key), t if t is not None else time.time(), json.dumps(data, ensure_ascii=False)))


def docs_replace(coll, items, keyfn, tfn):
    """Make collection `coll` exactly `items`."""
    def run(c):
        c.execute('DELETE FROM docs WHERE coll=?', (coll,))
        c.executemany('INSERT OR REPLACE INTO docs(coll, key, t, data) VALUES(?, ?, ?, ?)',
                      [(coll, str(keyfn(d)), tfn(d), json.dumps(d, ensure_ascii=False)) for d in items])
    tx(run)


# ----------------------------------------------------------------------------- decoded lines (transcripts)
def line_add(rec):
    q('INSERT INTO lines(t, freq, kind, data) VALUES(?, ?, ?, ?)',
      (rec.get('t') or time.time(), float(rec.get('freq') or 0), rec.get('kind'), json.dumps(rec, ensure_ascii=False)))


def lines_near(khz, tol, since):
    return [json.loads(d) for (d,) in q('SELECT data FROM lines WHERE freq BETWEEN ? AND ? AND t >= ? ORDER BY t',
                                        (khz - tol, khz + tol, since))]


def lines_all(kind=None):
    if kind:
        return [json.loads(d) for (d,) in q('SELECT data FROM lines WHERE kind=? ORDER BY t', (kind,))]
    return [json.loads(d) for (d,) in q('SELECT data FROM lines ORDER BY t')]


def lines_count():
    return q('SELECT COUNT(*) FROM lines')[0][0]


def lines_delete_before(t):
    return tx(lambda c: c.execute('DELETE FROM lines WHERE t < ?', (t,)).rowcount)


# ----------------------------------------------------------------------------- archive (what a Reset removed)
def archive(name, data):
    q('INSERT INTO archive(name, t, data) VALUES(?, ?, ?)', (name, time.time(), json.dumps(data, ensure_ascii=False)))


# ----------------------------------------------------------------------------- one-time import of the old files
def _migrate():
    c = _conn
    if c.execute("SELECT 1 FROM kv WHERE key='_imported_v1'").fetchall():
        return
    done = []

    def take(path):
        try:
            os.replace(path, path + '.imported'); done.append(os.path.basename(path))
        except OSError:
            pass
    p = os.path.join(DATA, 'logbook.json')
    if os.path.isfile(p):
        try:
            L = json.load(open(p, encoding='utf-8'))
            c.executemany('INSERT OR REPLACE INTO docs(coll, key, t, data) VALUES(?, ?, ?, ?)',
                          [('log', str(e.get('id')), e.get('first') or 0, json.dumps(e, ensure_ascii=False)) for e in L])
            take(p)
        except (OSError, ValueError):
            pass
    for name, key in (('station.json', 'station'), ('rx_health.json', 'rx_health')):
        p = os.path.join(DATA, name)
        if os.path.isfile(p):
            try:
                c.execute('INSERT OR REPLACE INTO kv(key, value) VALUES(?, ?)', (key, json.dumps(json.load(open(p, encoding='utf-8')))))
                take(p)
            except (OSError, ValueError):
                pass
    p = os.path.join(DATA, 'known_log.jsonl')
    if os.path.isfile(p):
        rows = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
        c.executemany('INSERT OR REPLACE INTO docs(coll, key, t, data) VALUES(?, ?, ?, ?)',
                      [('known', r['run'], 0, json.dumps(r)) for r in rows])
        take(p)
    files = glob.glob(os.path.join(DATA, 'transcripts', '*kHz.jsonl'))
    rows = []
    for f in files:
        for l in open(f, encoding='utf-8'):
            try:
                r = json.loads(l)
            except ValueError:
                continue
            rows.append((r.get('t') or 0, float(r.get('freq') or 0), r.get('kind'), json.dumps(r, ensure_ascii=False)))
    if rows:
        c.executemany('INSERT INTO lines(t, freq, kind, data) VALUES(?, ?, ?, ?)', rows)
    if files:
        take(os.path.join(DATA, 'transcripts'))
    c.execute("INSERT OR REPLACE INTO kv(key, value) VALUES('_imported_v1', ?)", (json.dumps({'t': time.time(), 'files': done}),))
