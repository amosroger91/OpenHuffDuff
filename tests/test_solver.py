"""The TDoA solver end to end on simulated recordings, plus geometry sanity checks.

Set OHD_KNOWN_RUNS=1 to also re-solve the saved recordings of transmitters at known sites (runs/, not in
git) and check the median error has not got worse."""
import json, os, re, statistics, subprocess, sys, tempfile, unittest

from tests.helpers import ROOT
import kiwitdoa as K


def run(*args, timeout=600):
    return subprocess.run([sys.executable, os.path.join(ROOT, 'kiwitdoa.py')] + list(args),
                          capture_output=True, text=True, timeout=timeout, cwd=ROOT)


class Geometry(unittest.TestCase):
    def test_distance(self):
        # Nashville -> Fort Collins, about 1,640 km
        self.assertAlmostEqual(float(K.ground_km(36.21, -86.89, 40.68, -105.04)), 1640, delta=60)

    def test_sky_path_is_longer(self):
        self.assertGreater(float(K.path_km(1000.0, 'sky', 300.0)), 1000.0)


class Simulated(unittest.TestCase):
    def test_locates_simulated_transmitter(self):
        with tempfile.TemporaryDirectory() as d:
            rx = '45.0,-93.0;33.7,-84.4;40.7,-74.0;29.8,-95.4;39.7,-105.0'
            p = run('simulate', '--tx', '36.2,-86.9', '--rx', rx, '--snr', '10', '--seconds', '20', '--seed', '7', '--out', d)
            self.assertEqual(p.returncode, 0, p.stderr[-800:])
            p = run('solve', d, '--truth', '36.2,-86.9')
            self.assertEqual(p.returncode, 0, p.stderr[-800:])
            m = re.search(r'error ([\d.]+) km', p.stdout)
            self.assertIsNotNone(m, p.stdout[-800:])
            self.assertLess(float(m.group(1)), 25.0)


BASELINE = os.path.join(ROOT, 'tests', 'known_baseline.json')


@unittest.skipUnless(os.environ.get('OHD_KNOWN_RUNS'), 'set OHD_KNOWN_RUNS=1 to re-solve saved known-site runs '
                     '(OHD_KNOWN_RUNS=update records the current errors as the baseline)')
class KnownSites(unittest.TestCase):
    """Re-solve every logged known-site recording still on disk; the median error must not get more than
    20 % worse than the recorded baseline for the same runs."""

    def test_saved_runs(self):
        import shutil
        errs = {}
        import sqlite3                      # the real accuracy record, read-only
        con = sqlite3.connect('file:%s?mode=ro' % os.path.join(ROOT, 'data', 'openhuffduff.db').replace('\\', '/'), uri=True)
        for (line,) in con.execute("SELECT data FROM docs WHERE coll='known'"):
            e = json.loads(line)
            d = os.path.join(ROOT, 'runs', e['run'])
            if not os.path.isdir(d):
                continue
            with tempfile.TemporaryDirectory() as t:
                dst = os.path.join(t, e['run'])
                shutil.copytree(d, dst)
                p = run('solve', dst, '--truth', '%f,%f' % (e['site_lat'], e['site_lon']))
                m = re.search(r'error ([\d.]+) km', p.stdout)
                errs[e['run']] = float(m.group(1)) if m else None
        if os.environ['OHD_KNOWN_RUNS'] == 'update':
            json.dump(errs, open(BASELINE, 'w'), indent=1)
            self.skipTest('baseline written: %s' % errs)
        base = json.load(open(BASELINE))
        common = [k for k in errs if k in base and errs[k] is not None and base[k] is not None]
        self.assertGreaterEqual(len(common), 3)
        now, then = statistics.median(errs[k] for k in common), statistics.median(base[k] for k in common)
        lost = [k for k in base if base[k] is not None and errs.get(k) is None]
        self.assertLessEqual(now, then * 1.2, 'median %.0f km, baseline %.0f km' % (now, then))
        self.assertFalse(lost, 'runs no longer located: %s' % lost)


if __name__ == '__main__':
    unittest.main()
