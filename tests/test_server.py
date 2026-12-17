"""The web server starts, serves the page, its joined script parses, and the local APIs answer."""
import json, os, shutil, socket, subprocess, sys, tempfile, time, unittest, urllib.request

from tests.helpers import ROOT


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close()
    return p


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        cls.p = subprocess.Popen([sys.executable, os.path.join(ROOT, 'webui_server.py'), '--port', str(cls.port)],
                                 cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/static/app.css' % cls.port, timeout=1)
                return
            except Exception:
                time.sleep(0.2)
        raise RuntimeError('server did not start')

    @classmethod
    def tearDownClass(cls):
        cls.p.terminate()
        cls.p.wait(10)

    def get(self, path):
        return urllib.request.urlopen('http://127.0.0.1:%d%s' % (self.port, path), timeout=20).read()

    def test_page(self):
        html = self.get('/').decode()
        self.assertIn('/static/app.js', html)
        self.assertIn('OpenHuff', html)

    def test_script_parses(self):
        js = self.get('/static/app.js')
        self.assertGreater(len(js), 50000)
        node = shutil.which('node')
        if not node:
            self.skipTest('node not installed')
        with tempfile.NamedTemporaryFile('wb', suffix='.js', delete=False) as f:
            f.write(js)
        try:
            p = subprocess.run([node, '--check', f.name], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
        finally:
            os.remove(f.name)

    def test_health(self):
        h = json.loads(self.get('/api/health?sid=test1234'))
        self.assertFalse(h['audio'])
        self.assertIn('osm', h)

    def test_freqinfo(self):
        d = json.loads(self.get('/api/freqinfo?f=14074'))
        self.assertTrue(d)


if __name__ == '__main__':
    unittest.main()
