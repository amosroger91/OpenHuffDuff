"""Decoders on synthetic signals: RTTY, two Morse stations at once, and the FT8 (jt9) output parser."""
import unittest

import numpy as np

from tests import helpers  # noqa: F401
import digimodes as D
import monitor as M


class _Mon:
    def __init__(self):
        self.state, self.lines = {}, []

    def cw_partial(self, text):
        pass

    def add_line(self, kind, text, t0, **kw):
        self.lines.append(text)


def baudot(text):
    codes, figs = [], False
    for ch in text:
        if ch in ' \n':
            codes.append(D.LTRS.index(ch)); figs = figs and ch != ' '
        elif ch in D.LTRS[1:27]:
            if figs:
                codes.append(31); figs = False
            codes.append(D.LTRS.index(ch))
        else:
            if not figs:
                codes.append(27); figs = True
            codes.append(D.FIGS.index(ch))
    return codes


def rtty(text, fs, mark, space, baud, snr_db, seed=0):
    rng = np.random.default_rng(seed)
    bits = [1] * int(baud)
    for c in baudot(text):
        bits += [0] + [(c >> i) & 1 for i in range(5)] + [1, 1]
    bits += [1] * int(2 * baud)
    spb = fs / baud
    n = int(len(bits) * spb)
    b = np.array(bits)[(np.arange(n) / spb).astype(int)]
    ph = 2 * np.pi * np.cumsum(np.where(b == 1, mark, space)) / fs
    return ((np.sin(ph) + 10 ** (-snr_db / 20) * rng.standard_normal(n) * 0.7) * 0.3).astype(np.float32)


def morse(text, wpm, fs):
    inv = {v: k for k, v in M.MORSE.items()}
    dit, out = 1.2 / wpm, []
    for w in text.split(' '):
        for ch in w:
            for s in inv[ch]:
                out += [1] * int((dit if s == '.' else 3 * dit) * fs) + [0] * int(dit * fs)
            out += [0] * int(2 * dit * fs)
        out += [0] * int(4 * dit * fs)
    return np.array(out, float)


class Rtty(unittest.TestCase):
    MSG = 'CQ CQ CQ DE K1ABC K1ABC PSE K\nRYRYRY 599 TU 73'

    def run_rtty(self, mode, mark, space, baud, snr):
        m = _Mon()
        r = D.Rtty(m, 12000, mode)
        x = rtty(self.MSG, 12000, mark, space, baud, snr)
        for i in range(0, len(x), 1200):
            r.feed(x[i:i + 1200])
        r._flush()
        return m.lines

    def test_amateur_usb(self):
        self.assertEqual(self.run_rtty('usb', 2295, 2125, 45.45, 10), self.MSG.split('\n'))

    def test_amateur_lsb_weak(self):
        self.assertEqual(self.run_rtty('lsb', 1275, 1445, 45.45, 3), self.MSG.split('\n'))

    def test_weather_450hz_50bd(self):
        self.assertEqual(self.run_rtty('usb', 1500, 1050, 50, 8), self.MSG.split('\n'))

    def test_noise_stays_silent(self):
        m = _Mon()
        r = D.Rtty(m, 12000, 'usb')
        x = (np.random.default_rng(1).standard_normal(120000) * 0.1).astype(np.float32)
        for i in range(0, len(x), 1200):
            r.feed(x[i:i + 1200])
        r._flush()
        self.assertEqual(m.lines, [])


class Morse(unittest.TestCase):
    def test_two_stations_at_once(self):
        fs = 12000
        rng = np.random.default_rng(3)
        a, b = morse('CQ CQ DE W1AW W1AW K', 22, fs), morse('TEST DE K9XYZ K9XYZ TU', 16, fs)
        n = max(len(a), len(b)) + 6 * fs
        t = np.arange(n) / fs
        x = np.zeros(n)
        x[fs:fs + len(a)] += a * np.sin(2 * np.pi * 600 * t[:len(a)])
        x[fs:fs + len(b)] += 0.6 * b * np.sin(2 * np.pi * 760 * t[:len(b)])
        x += 0.05 * rng.standard_normal(n)
        mon = M.Monitor('test')
        mon._spot = lambda call, kind: mon.calls.setdefault(call, {})     # no network lookups in tests
        mon.retune(7030, 'cw', fs=fs)
        mon.tuned_at = 0
        pcm = (np.clip(x * 0.4, -1, 1) * 32767).astype('<i2').tobytes()
        for i in range(0, len(pcm), 2400):
            mon.feed(pcm[i:i + 2400])
        self.assertEqual(sorted(mon.calls), ['K9XYZ', 'W1AW'])


class Ft8(unittest.TestCase):
    def test_parse_jt9(self):
        out = '032415 -12  0.3 1234 ~  CQ K1ABC FN42\n032415   4 -0.1  640 ~  K1ABC W9XYZ -07\n<DecodeFinished>   0   2        0'
        got = D.parse_jt9(out)
        self.assertEqual([g['msg'] for g in got], ['CQ K1ABC FN42', 'K1ABC W9XYZ -07'])
        self.assertEqual((got[0]['snr'], got[0]['hz']), (-12, 1234))

    def test_ft8_channels(self):
        self.assertTrue(D.is_ft8(14074.0))
        self.assertFalse(D.is_ft8(14080.0))


if __name__ == '__main__':
    unittest.main()
