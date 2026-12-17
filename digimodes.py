"""Text decoders beside speech and Morse: RTTY (built in) and FT8 (through WSJT-X's jt9, if installed).

RTTY: two steady tones a fixed shift apart, keyed at a fixed rate. Amateur RTTY is 170 Hz / 45.45 baud;
the German weather service (DWD) and similar utility stations use 450 Hz / 50 baud. The detector looks
for such a tone pair in SSB audio, then demodulates mark/space and decodes 5-bit Baudot (ITA2).

FT8: 15-second slots on fixed dial frequencies. Each slot's audio is written as a 12 kHz WAV and handed
to jt9 -8 (part of WSJT-X, https://wsjt.sourceforge.io/). Without jt9 the panel says so.
"""
import collections, glob, os, re, shutil, subprocess, tempfile, threading, time, wave

import numpy as np
from scipy.signal import lfilter, resample_poly

LTRS = "\x00E\nA SIU\rDRJNFCKTZLWHYPQOBG\x0eMXV\x0f"     # 27 FIGS, 31 LTRS
FIGS = "\x003\n- '87\r\x054',!:(5\")2#6019?&\x0e./;\x0f"
SHIFTS = ((170.0, 45.45), (450.0, 50.0))

FT8_DIALS = (1840, 3573, 5357, 7074, 10136, 14074, 18100, 21074, 24915, 28074, 50313)


def is_ft8(freq_khz):
    return freq_khz is not None and any(abs(freq_khz - f) < 1.5 for f in FT8_DIALS)


# ----------------------------------------------------------------------------- RTTY
class Rtty:
    def __init__(self, mon, fs, mode):
        self.mon, self.fs, self.lsb = mon, float(fs), mode == 'lsb'
        self.hist = collections.deque(maxlen=int(2.0 * fs / 1024) + 1)
        self.pending = np.zeros(0, np.float32)
        self.lock_n, self.cand = 0, None
        self.tones = None                           # (mark Hz, space Hz, baud)
        self.n = 0
        self.zi = None
        self.state, self.cnt, self.bits = 'idle', 0, []
        self.figs, self.text, self.last_char = False, '', time.time()
        self.good = self.bad = 0

    # tone pair search, about once a second
    def _search(self):
        a = np.concatenate(list(self.hist))
        if len(a) < self.fs:
            return
        S = np.abs(np.fft.rfft(a * np.hanning(len(a))))
        f = np.fft.rfftfreq(len(a), 1 / self.fs)
        band = (f > 300) & (f < 3000)
        med = np.median(S[band]) + 1e-12
        best = None
        for idx in np.argsort(S * band)[::-1][:6]:
            for shift, baud in SHIFTS:
                for sgn in (1, -1):
                    j = np.argmin(abs(f - (f[idx] + sgn * shift)))
                    if not band[j] or abs(f[j] - f[idx] - sgn * shift) > 12:
                        continue
                    lo, hi = sorted((S[idx], S[j]))
                    if lo > 6 * med and lo > 0.2 * hi:
                        score = lo / med
                        if best is None or score > best[0]:
                            best = (score, min(f[idx], f[j]), max(f[idx], f[j]), baud)
        if best is None:
            self.lock_n = max(0, self.lock_n - 1)
            if self.lock_n == 0 and self.tones:
                self._flush(); self.tones = None; self.mon.state['digi'] = ''
            return
        lo_f, hi_f, baud = best[1], best[2], best[3]
        if self.cand and abs(self.cand[0] - lo_f) < 15 and abs(self.cand[1] - hi_f) < 15:
            self.lock_n = min(self.lock_n + 1, 5)
        else:
            self.cand, self.lock_n = (lo_f, hi_f, baud), 1
        if self.lock_n >= 2 and (self.tones is None or abs(self.tones_lo() - lo_f) > 15):
            mark, space = (lo_f, hi_f) if self.lsb else (hi_f, lo_f)
            self.tones = (mark, space, baud)
            self.spb = self.fs / baud
            L = max(4, int(self.spb / 2))
            self.b = np.ones(L) / L
            self.zi = None
            self.state = 'idle'
            self.mon.state['digi'] = 'rtty %.0f Hz shift · %g baud' % (hi_f - lo_f, baud)

    def tones_lo(self):
        return min(self.tones[0], self.tones[1])

    def feed(self, x):
        self.pending = np.concatenate([self.pending, x])
        todo = []
        while len(self.pending) >= 1024:
            blk, self.pending = self.pending[:1024], self.pending[1024:]
            self.hist.append(blk)
            if self.tones:
                todo.append(blk)
            self.k = getattr(self, 'k', 0) + 1
            if self.k % 6 == 0:
                was = self.tones
                self._search()
                if self.tones and self.tones != was:
                    todo = list(self.hist)           # just locked on: decode the last 2 s too
        if self.tones and todo:
            self._demod(np.concatenate(todo))

    def _demod(self, x):
        mark, space, baud = self.tones
        t = (self.n + np.arange(len(x))) / self.fs
        self.n += len(x)
        zm = x * np.exp(-2j * np.pi * mark * t); zs = x * np.exp(-2j * np.pi * space * t)
        if self.zi is None:
            self.zi = (np.zeros(len(self.b) - 1, complex), np.zeros(len(self.b) - 1, complex))
        ym, zim = lfilter(self.b, 1, zm, zi=self.zi[0]); ys, zis = lfilter(self.b, 1, zs, zi=self.zi[1])
        self.zi = (zim, zis)
        d = np.abs(ym) - np.abs(ys)                  # > 0: mark
        # RTTY keeps one tone on at a steady level; speech and noise come and go
        e = np.maximum(np.abs(ym), np.abs(ys))
        self.ref = max(getattr(self, 'ref', 0.0) * 0.98, float(np.percentile(e, 90)))
        self.on = getattr(self, 'on', 0) + int(np.sum(e > 0.35 * self.ref)); self.tot = getattr(self, 'tot', 0) + len(e)
        self._uart(d > 0)
        if self.text and time.time() - self.last_char > 3:
            self._flush()

    def _uart(self, mark):
        spb = self.spb
        for m in mark:
            if self.state == 'idle':
                if not m:
                    self.state, self.cnt = 'start', 0
            else:
                self.cnt += 1
                if self.state == 'start':
                    if self.cnt >= spb / 2:
                        if m:
                            self.state = 'idle'      # glitch, not a start bit
                        else:
                            self.state, self.cnt, self.bits = 'data', 0, []
                elif self.state == 'data':
                    if self.cnt >= spb:
                        self.cnt = 0
                        self.bits.append(1 if m else 0)
                        if len(self.bits) == 5:
                            self.state = 'stop'
                elif self.state == 'stop':
                    if self.cnt >= spb:
                        if m:
                            self._char(sum(b << i for i, b in enumerate(self.bits)))
                            self.good += 1
                        else:
                            self.bad += 1
                        self.state = 'idle'

    def _char(self, code):
        c = (FIGS if self.figs else LTRS)[code]
        if c == '\x0f':
            self.figs = False; return
        if c == '\x0e':
            self.figs = True; return
        if c == ' ':
            self.figs = False                        # unshift-on-space, as most stations send
        if c in '\r\x00\x05':
            return
        self.last_char = time.time()
        if c == '\n':
            self._flush(); return
        self.text += c
        if self.steady():
            self.mon.cw_partial(self.text)
        if len(self.text) > 70 and ' ' in self.text[-15:]:
            self._flush()

    def _flush(self):
        s = self.text.strip()
        self.text = ''
        self.mon.cw_partial('')
        # keep lines that look like text: mostly letters/digits, not random characters from noise
        if len(s) >= 3 and sum(ch.isalnum() or ch == ' ' for ch in s) >= 0.8 * len(s) and self.good > 2 * self.bad \
                and self.steady():
            self.mon.add_line('rtty', s, time.time(), shift=round(abs(self.tones[0] - self.tones[1])) if self.tones else None)
        self.good = self.bad = 0
        self.on = self.tot = 0

    def steady(self):
        return getattr(self, 'tot', 0) > 0 and self.on / self.tot > 0.85


# ----------------------------------------------------------------------------- FT8 via jt9
def find_jt9():
    p = shutil.which('jt9')
    if p:
        return p
    for g in (r'C:\WSJT\wsjtx\bin\jt9.exe', r'C:\Program Files\wsjtx\bin\jt9.exe',
              r'C:\Program Files (x86)\wsjtx\bin\jt9.exe', os.path.expanduser(r'~\AppData\Local\Programs\wsjtx\bin\jt9.exe'),
              '/usr/bin/jt9', '/usr/local/bin/jt9', '/Applications/wsjtx.app/Contents/MacOS/jt9'):
        if os.path.exists(g):
            return g
    return None


FT8_LINE = re.compile(r'^\s*(\d{4,6})\s+(-?\d+)\s+(-?[\d.]+)\s+(\d+)\s+~\s+(.+?)\s*$')


def parse_jt9(out):
    res = []
    for ln in out.splitlines():
        m = FT8_LINE.match(ln)
        if m:
            res.append(dict(snr=int(m.group(2)), dt=float(m.group(3)), hz=int(m.group(4)), msg=m.group(5)))
    return res


class Ft8:
    LATENCY = 0.6                                    # Kiwi -> here, roughly; jt9 tolerates +-2 s

    def __init__(self, mon, fs):
        self.mon, self.fs = mon, int(round(fs))
        self.jt9 = find_jt9()
        self.chunks = collections.deque()            # (arrival time of the chunk's last sample, samples)
        self.next = (int(time.time()) // 15 + 1) * 15
        self.busy = False
        self.tmp = tempfile.mkdtemp(prefix='ohd_ft8_')
        mon.state['digi'] = 'ft8 · waiting for the next 15 s slot' if self.jt9 else \
            'ft8 · install WSJT-X (its jt9 decoder) to decode FT8'

    def feed(self, x):
        if not self.jt9:
            return
        now = time.time()
        self.chunks.append((now - self.LATENCY, x))
        while self.chunks and self.chunks[0][0] < now - 40:
            self.chunks.popleft()
        if now - self.LATENCY >= self.next + 0.3:
            slot, self.next = self.next - 15, self.next + 15
            if not self.busy:
                self._slot(slot)

    def _slot(self, t0):
        parts, need = [], []
        for te, c in self.chunks:
            ts = te - len(c) / self.fs
            if te <= t0 or ts >= t0 + 15:
                continue
            a = max(0, int(round((t0 - ts) * self.fs))); b = len(c) - max(0, int(round((te - t0 - 15) * self.fs)))
            parts.append(c[a:b])
        if not parts:
            return
        y = np.concatenate(parts)
        if len(y) < 12 * self.fs:
            return                                   # we joined mid-slot
        if self.fs != 12000:
            from math import gcd
            g = gcd(12000, self.fs)
            y = resample_poly(y, 12000 // g, self.fs // g)
        y = np.clip(y / (np.max(np.abs(y)) + 1e-9) * 0.7 * 32767, -32767, 32767).astype('<i2')
        name = os.path.join(self.tmp, time.strftime('%y%m%d_%H%M%S', time.gmtime(t0)) + '.wav')
        with wave.open(name, 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(12000); w.writeframes(y.tobytes())
        self.busy = True
        threading.Thread(target=self._decode, args=(name, t0), daemon=True).start()

    def _decode(self, name, t0):
        try:
            p = subprocess.run([self.jt9, '-8', '-d', '3', '-a', self.tmp, '-t', self.tmp, name],
                               cwd=self.tmp, capture_output=True, text=True, timeout=30)
            got = parse_jt9(p.stdout)
            self.mon.state['digi'] = 'ft8 · %d decoded in the %s slot' % (len(got), time.strftime('%H:%M:%S', time.gmtime(t0)))
            for g in got:
                self.mon.add_line('ft8', g['msg'], t0, snr=g['snr'], hz=g['hz'])
        except Exception as e:
            self.mon.state['digi'] = 'ft8 · jt9 failed: %s' % e
        finally:
            self.busy = False
            for f in glob.glob(os.path.join(self.tmp, '*.wav')):
                try:
                    os.remove(f)
                except OSError:
                    pass
