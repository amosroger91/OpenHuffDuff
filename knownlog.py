"""Every Locate that lands on a listed transmitter at a known site, logged, so accuracy and calibration
figures firm up from real use instead of a handful of test runs.

A run is logged when the schedule check says "match" with an exact (not country-average) site: the error
is then the distance from the fix to that site. data/known_log.jsonl, one JSON line per run.

For time-station runs the log also keeps each receiver's tick arrival less the predicted path delay to the
known site: the receiver's fixed extra delay. Once three or more such runs exist, the solver's absolute-
range term uses their median instead of the two-run figure it started with (extra_delay_ms()).

    python knownlog.py            summary
    python knownlog.py scan       add every past run in runs/ that qualifies
"""
import glob, json, os, sys, threading

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, 'data', 'known_log.jsonl')
_lock = globals().get('_lock') or threading.Lock()


def _all():
    try:
        with open(PATH, encoding='utf-8') as f:
            return [json.loads(l) for l in f if l.strip()]
    except OSError:
        return []


def record(run_dir, result, run, check):
    """Log one run if it matched a listed transmitter at an exact site. Returns the entry or None."""
    try:
        if not check or check.get('verdict') != 'match':
            return None
        n = check.get('nearest') or {}
        if n.get('approx') or n.get('lat') is None:
            return None
        name = os.path.basename(os.path.normpath(run_dir))
        with _lock:
            if any(e['run'] == name for e in _all()):
                return None
            import kiwitdoa as K
            b = result['best']
            e = dict(run=name, utc=run.get('recorded_utc'), freq_khz=run.get('freq_khz'), station=n['station'],
                     site=n['site'], site_lat=n['lat'], site_lon=n['lon'], fix_lat=round(b['lat'], 4),
                     fix_lon=round(b['lon'], 4), error_km=round(float(K.ground_km(n['lat'], n['lon'], b['lat'], b['lon'])), 1),
                     model=result.get('model'), n_rx=len(result.get('receivers', [])), rms_ms=result.get('rms_residual_ms'),
                     calibrated=bool(result.get('calibration')), iono_stations=result.get('iono_stations', 0))
            ticks = {}
            for r in result.get('receivers', []):
                if r.get('tick_abs_ms') is None or (r.get('tick_q') or 0) < 20:
                    continue
                g = float(K.ground_km(n['lat'], n['lon'], r['lat'], r['lon']))
                ticks[r['name']] = {m: round(r['tick_abs_ms'] - 1e3 * float(K.path_km(g, m, 300.0)) / K.C_KM_S, 3)
                                    for m in ('ground', 'sky')}
            if ticks:
                e['tick_extra_ms'] = ticks
            os.makedirs(os.path.dirname(PATH), exist_ok=True)
            with open(PATH, 'a', encoding='utf-8') as f:
                f.write(json.dumps(e) + '\n')
            return e
    except Exception as ex:                      # logging must never break showing a result
        print('known-site log: %s' % ex, flush=True)
        return None


def extra_delay_ms(min_runs=3):
    """Median fixed receiver delay (tick arrival - path delay) by model, from logged time-station runs:
    the per-run mean first, so a run with many receivers doesn't outweigh the others. None if too few."""
    import statistics
    runs = [e['tick_extra_ms'] for e in _all() if e.get('tick_extra_ms') and e['error_km'] < 400]
    if len(runs) < min_runs:
        return None
    out = {}
    for m in ('ground', 'sky'):
        out[m] = statistics.median(statistics.mean(v[m] for v in t.values()) for t in runs)
    out['mixed'] = out['sky']
    out['runs'] = len(runs)
    return out


def summary():
    import statistics
    es = _all()
    if not es:
        return dict(runs=0)
    errs = sorted(e['error_km'] for e in es)
    by = {}
    for e in es:
        by.setdefault(e['station'], []).append(e['error_km'])
    return dict(runs=len(es), median_km=statistics.median(errs), within_50=sum(x <= 50 for x in errs),
                within_100=sum(x <= 100 for x in errs),
                stations={k: dict(runs=len(v), median_km=statistics.median(v)) for k, v in by.items()},
                extra_delay_ms=extra_delay_ms())


def scan():
    import webui_server
    n = 0
    for d in sorted(glob.glob(os.path.join(HERE, 'runs', '*'))):
        if os.path.exists(os.path.join(d, 'result.json')) and os.path.exists(os.path.join(d, 'run.json')):
            r = webui_server.load_result(d)
            if record(d, r.get('result'), json.load(open(os.path.join(d, 'run.json'))), r.get('known_check')):
                n += 1
    return n


if __name__ == '__main__':
    if sys.argv[1:] == ['scan']:
        print('added %d runs' % scan())
    print(json.dumps(summary(), indent=1))
