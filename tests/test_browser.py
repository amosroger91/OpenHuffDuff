"""The page in a real browser (headless Edge or Chrome through Playwright): it loads without script errors and
the main controls work. Never connects to a volunteer receiver: start-up auto-listen is switched off, and the
one listening test uses a fake receiver. Skipped when Playwright or a browser isn't installed.
"""
import os, socket, subprocess, sys, time, unittest, urllib.request

from tests.helpers import ROOT

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close()
    return p


@unittest.skipUnless(sync_playwright, 'pip install playwright to run the browser tests')
class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        cls.srv = subprocess.Popen([sys.executable, os.path.join(ROOT, 'webui_server.py'), '--port', str(cls.port)],
                                   cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen('http://127.0.0.1:%d/static/app.css' % cls.port, timeout=1); break
            except Exception:
                time.sleep(0.2)
        cls.pw = sync_playwright().start()
        cls.browser = None
        for ch in ('msedge', 'chrome', None):
            try:
                cls.browser = cls.pw.chromium.launch(channel=ch) if ch else cls.pw.chromium.launch()
                break
            except Exception:
                continue
        if not cls.browser:
            cls.tearDownClass()
            raise unittest.SkipTest('no Edge, Chrome or Playwright browser found')

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.browser:
                cls.browser.close()
            cls.pw.stop()
        except Exception:
            pass
        cls.srv.terminate(); cls.srv.wait(10)

    def setUp(self):
        self.ctx = self.browser.new_context(viewport={'width': 1440, 'height': 900})
        # never start listening on a volunteer receiver
        self.ctx.add_init_script("localStorage.setItem('autoNearest','0'); localStorage.removeItem('lastTuned');")
        self.page = self.ctx.new_page()
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.page.goto('http://127.0.0.1:%d/' % self.port)
        self.page.wait_for_function('typeof RX !== "undefined" && typeof lb !== "undefined"', timeout=30000)
        self.page.wait_for_timeout(2500)
        self.page.evaluate("() => { const b = document.getElementById('boot'); if (b) b.remove(); lb.t0 = 1e12; }")

    def tearDown(self):
        self.ctx.close()

    def js(self, code):
        return self.page.evaluate(code)

    def test_loads_without_errors(self):
        self.assertEqual(self.errors, [])
        self.assertTrue(self.js("!!document.querySelector('#vfo') && !!document.querySelector('#wf')"))

    def test_books_open_and_close(self):
        self.page.click('#logBtn'); self.page.wait_for_timeout(2500)
        self.assertTrue(self.js("document.querySelector('#lbWrap').classList.contains('open')"))
        self.page.keyboard.press('Escape'); self.page.wait_for_timeout(1800)
        self.assertFalse(self.js("document.querySelector('#lbWrap').classList.contains('open')"))
        self.page.click('#convBtn'); self.page.wait_for_timeout(2500)
        self.assertTrue(self.js("document.querySelector('#cvWrap').classList.contains('open')"))
        self.page.keyboard.press('Escape'); self.page.wait_for_timeout(1800)
        self.assertEqual(self.errors, [])

    def test_scope_and_waterfall_keys(self):
        self.page.click('#scopeBtn'); self.page.click('#wfBtn'); self.page.wait_for_timeout(200)
        self.assertTrue(self.js("document.querySelector('#radio').classList.contains('collapsed')"))
        self.page.reload(); self.page.wait_for_function('typeof RX !== "undefined"'); self.page.wait_for_timeout(1500)
        self.assertTrue(self.js("document.querySelector('#radio').classList.contains('noScope') && document.querySelector('#radio').classList.contains('noWf')"))
        self.js("() => { const b = document.getElementById('boot'); if (b) b.remove(); }")
        self.page.click('#scopeBtn'); self.page.click('#wfBtn')
        self.assertFalse(self.js("document.querySelector('#radio').classList.contains('collapsed')"))

    def test_jump_to_band(self):
        self.page.select_option('#wfBand', label='20 m  (14000–14350)')
        self.page.wait_for_timeout(300)
        self.assertTrue(self.js("st.freq >= 14000 && st.freq <= 14350 && st.mode === 'usb'"))

    def test_station_settings(self):
        self.page.click('#stationBtn')
        self.page.fill('#msCall', 'w1tst'); self.page.fill('#msGrid', 'FN31pr'); self.page.click('#msSave')
        self.page.wait_for_timeout(500)
        self.assertEqual(self.js("myStation.call"), 'W1TST')
        self.page.click('#stationBtn'); self.page.fill('#msCall', 'not a call'); self.page.click('#msSave')
        self.page.wait_for_timeout(400)
        self.assertIn('callsign', self.js("document.querySelector('#msErr').textContent"))
        self.page.click('#msClear'); self.page.wait_for_timeout(400)
        self.assertIsNone(self.js("myStation.call || null"))

    def test_dead_receiver_retried_then_greyed(self):
        # a receiver that isn't in the public list: the server refuses it, the page retries once, then greys it out
        self.js("""() => { const r = {host: 'dead.invalid', port: 8073, name: 'Fake receiver', lat: 10, lon: 10, users: 0, users_max: 4,
                     band_lo_khz: 0, band_hi_khz: 30000, full: false, api_ok: true, tdoa_ready: false};
                   RX.length = 0; RX.push(r); byKey.set(key(r), r); window._fake = r; listen(r); }""")
        self.page.wait_for_function('!!rxDown(window._fake)', timeout=40000)
        self.assertFalse(self.js("audio.live"))
        self.js("() => { const m = rxDownMap(); delete m[key(window._fake)]; localStorage.setItem('rxDown', JSON.stringify(m)); }")


if __name__ == '__main__':
    unittest.main()
