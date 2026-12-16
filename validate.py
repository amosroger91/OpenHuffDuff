#!/usr/bin/env python3
"""Validate kiwitdoa against transmitters whose positions are known.

    python validate.py CHU 7850 45.2949,-75.7576          record + solve one run
    python validate.py --resolve                          re-solve every validation run
    python validate.py --table                            results so far

Receivers are picked 400-2600 km around the known site (as one would around a rough guess); the
solver never sees the true position, which is only used to score the result afterwards.
"""
import argparse, glob, json, math, os, subprocess, sys, time
import kiwitdoa as K

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, 'runs')


def run_solve(d, extra=()):
    meta = json.load(open(os.path.join(d, 'validation.json')))
    cmd = [sys.executable, os.path.join(HERE, 'kiwitdoa.py'), 'solve', d,
           '--truth', '%f,%f' % (meta['lat'], meta['lon'])] + list(extra)
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    res = os.path.join(d, 'result.json')
    ok = 'true position' in out
    r = json.load(open(res)) if ok and os.path.exists(res) else None
    return meta, r, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name', nargs='?'); ap.add_argument('freq', nargs='?', type=float)
    ap.add_argument('site', nargs='?')
    ap.add_argument('--n', type=int, default=6)
    ap.add_argument('--probe', type=int, default=14, help='probe this many candidates first (0: no probe)')
    ap.add_argument('--seconds', type=int, default=30)
    ap.add_argument('--rmin', type=float, default=400); ap.add_argument('--rmax', type=float, default=2600)
    ap.add_argument('--avoid', default='', help='host:port list not to use (e.g. ones used recently)')
    ap.add_argument('--resolve', action='store_true'); ap.add_argument('--table', action='store_true')
    ap.add_argument('--solve-args', default='', help='extra arguments for kiwitdoa solve, as one string')
    a = ap.parse_args()
    a.solve_args = a.solve_args.split()

    if a.resolve or a.table:
        rows = []
        for d in sorted(glob.glob(os.path.join(RUNS, 'val-*'))):
            if not os.path.exists(os.path.join(d, 'validation.json')):
                continue
            if a.resolve:
                meta, r, out = run_solve(d, a.solve_args)
            else:
                meta = json.load(open(os.path.join(d, 'validation.json')))
                rf = os.path.join(d, 'result.json')
                r = json.load(open(rf)) if os.path.exists(rf) else None
            if r and r.get('truth'):
                b = r['best']
                rows.append((os.path.basename(d), meta['name'], meta['freq'], r['truth']['error_km'], b['cost'], r['model']))
                print('%-26s %-6s %8.1f kHz  error %7.1f km  cost %6.2f  %s' % rows[-1])
            else:
                rows.append((os.path.basename(d), meta['name'], meta['freq'], None, None, None))
                print('%-26s %-6s %8.1f kHz  no fix' % rows[-1][:3])
        errs = sorted(x[3] for x in rows if x[3] is not None)
        if errs:
            print('\n%d runs, %d fixes, median error %.0f km' % (len(rows), len(errs), errs[len(errs) // 2]))
        return

    lat, lon = [float(x) for x in a.site.split(',')]
    cands = K.usable(K.fetch_receivers(), a.freq)
    avoid = set(x.strip() for x in a.avoid.split(',') if x.strip())
    d = os.path.join(RUNS, 'val-%s-%s' % (a.name.lower(), time.strftime('%Y%m%d-%H%M%S')))
    os.makedirs(d)
    if a.probe:
        # a short listen on ~14 spread ring candidates; keep the ones that clearly hear it
        pool = K.pick_ring(cands, a.probe, (lat, lon), a.rmin, a.rmax, avoid)
        snr = K.probe(pool, a.freq, os.path.join(d, 'probe'))
        for r in sorted(pool, key=lambda r: -(snr.get('%s:%d' % (r['host'], r['port'])) or -99)):
            v = snr.get('%s:%d' % (r['host'], r['port']))
            print('  probe %-40s %5.0f km %3.0f deg  %s' % ('%s:%d' % (r['host'], r['port']),
                  K.ground_km(lat, lon, r['lat'], r['lon']), K.bearing_deg(lat, lon, r['lat'], r['lon']),
                  '%5.1f dB' % v if v is not None else 'no data'))
        chosen = K.pick_heard(pool, snr, a.n, (lat, lon))
        time.sleep(60)      # let the receivers close the probe connections (one connection per IP)
    else:
        chosen = K.pick_ring(cands, a.n, (lat, lon), a.rmin, a.rmax, avoid)
    if len(chosen) < 3:
        sys.exit('only %d receivers hear it clearly' % len(chosen))
    json.dump(dict(name=a.name, freq=a.freq, lat=lat, lon=lon, utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                   rx=['%s:%d' % (r['host'], r['port']) for r in chosen]), open(os.path.join(d, 'validation.json'), 'w'), indent=1)
    for r in chosen:
        print('  %-40s %5.0f km  %3.0f deg' % ('%s:%d' % (r['host'], r['port']), K.ground_km(lat, lon, r['lat'], r['lon']),
                                              K.bearing_deg(lat, lon, r['lat'], r['lon'])))
    subprocess.run([sys.executable, os.path.join(HERE, 'kiwitdoa.py'), 'record', '--freq', str(a.freq),
                    '--rx', ','.join('%s:%d' % (r['host'], r['port']) for r in chosen),
                    '--seconds', str(a.seconds), '--out', d], check=False)
    meta, r, out = run_solve(d, a.solve_args)
    print('\n'.join(l for l in out.splitlines() if l.startswith(('best', 'true', 'left', 'dropped', 'NO ', 'not enough', 'model'))))
    if not r:
        print(out[-600:])


if __name__ == '__main__':
    main()
