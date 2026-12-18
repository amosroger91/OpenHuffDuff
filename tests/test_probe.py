"""The Locate test-listen launches the recorder as a separate program; make sure it launches one that
actually has the `record` command (it once pointed at a helper module and silently recorded nothing)."""
import os, subprocess, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import tdoa_receivers


class ProbeLaunch(unittest.TestCase):
    def test_probe_runs_the_record_command(self):
        seen = {}
        def fake_run(cmd, **kw):
            seen['cmd'] = cmd
            return subprocess.CompletedProcess(cmd, 0)
        with mock.patch.object(tdoa_receivers.subprocess, 'run', fake_run):
            tdoa_receivers.probe([{'host': 'example.invalid', 'port': 8073}], 10000, os.path.join(HERE, 'runs', '_probe_test'))
        script = seen['cmd'][1]
        self.assertTrue(os.path.exists(script), script)
        self.assertEqual(seen['cmd'][2], 'record')
        out = subprocess.run([sys.executable, script, 'record', '--help'], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr[-500:])
        self.assertIn('--rx', out.stdout)


if __name__ == '__main__':
    unittest.main()
