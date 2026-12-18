"""Text decoders beside speech and Morse: RTTY and PSK31 (built in), FT8 / FT4 / WSPR (through WSJT-X's
jt9 and wsprd, if installed).

Which decoder runs is decided by where you are tuned: on a published digital-mode channel (FT8, FT4,
WSPR, JS8Call, PSK31, SSTV...) speech-to-text is switched off, because it only turns data tones into
nonsense, and the matching decoder runs instead. LSB audio is mirrored back to USB first, so digital
signals decode whichever sideband you listen on.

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


# Digital channels: signals sit in a window above the published dial frequency (USB data convention).
WINDOW = {'FT8': (0.1, 3.1), 'FT4': (0.1, 3.1), 'WSPR': (1.35, 1.65), 'JS8Call': (0.1, 3.1), 'PSK31': (0.0, 3.0),
          'SSTV': (-1.2, 2.5)}
KIND = {'FT8': 'ft8', 'FT4': 'ft4', 'WSPR': 'wspr', 'JS8Call': 'js8', 'PSK31': 'psk31', 'SSTV': 'sstv'}


def passband(freq_khz, mode):
    return (freq_khz + 0.3, freq_khz + 2.7) if mode != 'lsb' else (freq_khz - 2.7, freq_khz - 0.3)


def channel(freq_khz, mode):
    """The digital-mode channel the receiver's passband sits on, or None: dict(kind, name, dial).
    The channel with the most overlap wins; at least 0.25 kHz (all of WSPR's 0.3 kHz window) is needed."""
    if freq_khz is None or mode not in ('usb', 'lsb'):
        return None
    import bandplan
    lo, hi = passband(freq_khz, mode)
    best = None
    for f, _m, name, cat, _d in bandplan.CHANNELS:
        if cat != 'datamode' or name not in WINDOW:
            continue
        a, b = f + WINDOW[name][0], f + WINDOW[name][1]
        ov = min(hi, b) - max(lo, a)
        if ov >= min(0.25, b - a - 0.01) and (best is None or ov > best[0]):
            best = (ov, dict(kind=KIND[name], name=name, dial=f))
    return best[1] if best else None


def to_usb(x, fs, freq_khz, mode):
    """Audio as a USB receiver would give it. LSB audio is spectrally mirrored: a tone at a Hz is RF
    freq - a. Mixing with 3 kHz and low-passing turns it into 3000 - a Hz, i.e. USB audio for a dial
    3 kHz below. Returns (audio, dial_khz of that audio)."""
    if mode != 'lsb':
        return x, freq_khz
    from scipy.signal import butter, sosfilt
    n = np.arange(len(x))
    y = x * np.cos(2 * np.pi * 3000.0 * n / fs) * 2
    return sosfilt(butter(8, 3000.0, fs=fs, output='sos'), y).astype(np.float32), freq_khz - 3.0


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


FT8_LINE = re.compile(r'^\s*(\d{4,6})\s+(-?\d+)\s+(-?[\d.]+)\s+(\d+)\s+[~+`]\s+(.+?)\s*$')


def parse_jt9(out):
    res = []
    for ln in out.splitlines():
        m = FT8_LINE.match(ln)
        if m:
            res.append(dict(snr=int(m.group(2)), dt=float(m.group(3)), hz=int(m.group(4)), msg=m.group(5)))
    return res


def find_wsprd():
    j = find_jt9()
    if j:
        w = os.path.join(os.path.dirname(j), 'wsprd' + ('.exe' if j.endswith('.exe') else ''))
        if os.path.exists(w):
            return w
    return shutil.which('wsprd')


WSPR_LINE = re.compile(r'^\s*(\d{4})\s+(-?\d+)\s+(-?[\d.]+)\s+([\d.]+)\s+(-?\d+)\s+(.+?)\s*$')


def parse_wsprd(out, dial_khz):
    res = []
    for ln in out.splitlines():
        m = WSPR_LINE.match(ln)
        if m and not ln.startswith('<DecodeFinished>'):
            mhz = float(m.group(4))
            res.append(dict(snr=int(m.group(2)), dt=float(m.group(3)), hz=int(round(mhz * 1e6 - dial_khz * 1e3)),
                            msg=m.group(6)))
    return res


class Ft8:
    """Slotted WSJT-X modes: FT8 (15 s), FT4 (7.5 s) through jt9, WSPR (2 min, even minutes) through wsprd."""
    LATENCY = 0.6                                    # Kiwi -> here, roughly; jt9 tolerates +-2 s
    SPEC = {'ft8': (15.0, 12.0), 'ft4': (7.5, 6.0), 'wspr': (120.0, 114.0)}   # slot length, audio needed

    def __init__(self, mon, fs, kind='ft8', dial_khz=None):
        self.mon, self.fs, self.kind, self.dial = mon, int(round(fs)), kind, dial_khz
        self.period, self.need = self.SPEC[kind]
        self.exe = find_wsprd() if kind == 'wspr' else find_jt9()
        self.jt9 = self.exe
        self.chunks = collections.deque()            # (arrival time of the chunk's last sample, samples)
        self.next = (time.time() // self.period + 1) * self.period
        self.busy = False
        self.tmp = tempfile.mkdtemp(prefix='ohd_%s_' % kind)
        what = {'ft8': 'the next 15 s slot', 'ft4': 'the next 7.5 s slot', 'wspr': 'the next even minute (2 min cycle)'}[kind]
        mon.state['digi'] = ('%s · waiting for %s' % (kind, what)) if self.exe else \
            '%s · install WSJT-X to decode %s (its %s decoder)' % (kind, kind.upper(), 'wsprd' if kind == 'wspr' else 'jt9')

    def feed(self, x):
        now = time.time()
        if not self.exe:                             # installed while listening? look again every 15 s
            if now - getattr(self, '_looked', 0) > 15:
                self._looked = now
                self.exe = self.jt9 = find_wsprd() if self.kind == 'wspr' else find_jt9()
                if self.exe:
                    self.mon.state['digi'] = '%s · decoder found, waiting for the next slot' % self.kind
            return
        self.chunks.append((now - self.LATENCY, x))
        while self.chunks and self.chunks[0][0] < now - self.period - 30:
            self.chunks.popleft()
        if now - self.LATENCY >= self.next + 0.3:
            slot, self.next = self.next - self.period, self.next + self.period
            if not self.busy:
                self._slot(slot)

    def _slot(self, t0):
        parts, need = [], []
        for te, c in self.chunks:
            ts = te - len(c) / self.fs
            if te <= t0 or ts >= t0 + self.period:
                continue
            a = max(0, int(round((t0 - ts) * self.fs))); b = len(c) - max(0, int(round((te - t0 - self.period) * self.fs)))
            parts.append(c[a:b])
        if not parts:
            return
        y = np.concatenate(parts)
        if len(y) < self.need * self.fs:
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
            if self.kind == 'wspr':
                p = subprocess.run([self.exe, '-f', '%.6f' % (self.dial / 1e3), '-a', self.tmp, name],
                                   cwd=self.tmp, capture_output=True, text=True, timeout=110)
                got = parse_wsprd(p.stdout, self.dial)
            else:
                p = subprocess.run([self.exe, '-8' if self.kind == 'ft8' else '-5', '-d', '3', '-a', self.tmp, '-t', self.tmp, name],
                                   cwd=self.tmp, capture_output=True, text=True, timeout=30)
                got = parse_jt9(p.stdout)
            self.mon.state['digi'] = '%s · %d decoded in the %s slot' % (self.kind, len(got), time.strftime('%H:%M:%S', time.gmtime(t0)))
            for g in got:
                self.mon.add_line(self.kind, g['msg'], t0, snr=g['snr'], hz=g['hz'])
        except Exception as e:
            self.mon.state['digi'] = '%s · decoder failed: %s' % (self.kind, e)
        finally:
            self.busy = False
            for f in glob.glob(os.path.join(self.tmp, '*.wav')):
                try:
                    os.remove(f)
                except OSError:
                    pass


# ----------------------------------------------------------------------------- PSK31
VARICODE = {0: '1010101011', 1: '1011011011', 2: '1011101101', 3: '1101110111', 4: '1011101011', 5: '1101011111', 6: '1011101111', 7: '1011111101', 8: '1011111111', 9: '11101111', 10: '11101', 11: '1101101111', 12: '1011011101', 13: '11111', 14: '1101110101', 15: '1110101011', 16: '1011110111', 17: '1011110101', 18: '1110101101', 19: '1110101111', 20: '1101011011', 21: '1101101011', 22: '1101101101', 23: '1101010111', 24: '1101111011', 25: '1101111101', 26: '1110110111', 27: '1101010101', 28: '1101011101', 29: '1110111011', 30: '1011111011', 31: '1101111111', 32: '1', 33: '111111111', 34: '101011111', 35: '111110101', 36: '111011011', 37: '1011010101', 38: '1010111011', 39: '101111111', 40: '11111011', 41: '11110111', 42: '101101111', 43: '111011111', 44: '1110101', 45: '110101', 46: '1010111', 47: '110101111', 48: '10110111', 49: '10111101', 50: '11101101', 51: '11111111', 52: '101110111', 53: '101011011', 54: '101101011', 55: '110101101', 56: '110101011', 57: '110110111', 58: '11110101', 59: '110111101', 60: '111101101', 61: '1010101', 62: '111010111', 63: '1010101111', 64: '1010111101', 65: '1111101', 66: '11101011', 67: '10101101', 68: '10110101', 69: '1110111', 70: '11011011', 71: '11111101', 72: '101010101', 73: '1111111', 74: '111111101', 75: '101111101', 76: '11010111', 77: '10111011', 78: '11011101', 79: '10101011', 80: '11010101', 81: '111011101', 82: '10101111', 83: '1101111', 84: '1101101', 85: '101010111', 86: '110110101', 87: '101011101', 88: '101110101', 89: '101111011', 90: '1010101101', 91: '111110111', 92: '111101111', 93: '111111011', 94: '1010111111', 95: '101101101', 96: '1011011111', 97: '1011', 98: '1011111', 99: '101111', 100: '101101', 101: '11', 102: '111101', 103: '1011011', 104: '101011', 105: '1101', 106: '111101011', 107: '10111111', 108: '11011', 109: '111011', 110: '1111', 111: '111', 112: '111111', 113: '110111111', 114: '10101', 115: '10111', 116: '101', 117: '110111', 118: '1111011', 119: '1101011', 120: '11011111', 121: '1011101', 122: '111010101', 123: '1010110111', 124: '110111011', 125: '1010110101', 126: '1011010111', 127: '1110110101'}
_VDEC = {v: chr(k) for k, v in VARICODE.items()}


class Psk31:
    """BPSK31: 31.25 baud, a phase reversal = 0, none = 1; characters in Varicode, separated by 00.
    Follows up to three of the strongest narrow carriers in the passband, each on its own line."""
    BAUD = 31.25

    def __init__(self, mon, fs):
        self.mon, self.fs = mon, float(fs)
        self.buf = np.zeros(0, np.float32)
        self.hist = np.zeros(0, np.float32)          # last 2 s, for finding carriers
        self.t = 0                                   # samples consumed (for the mixer phase)
        self.ch = {}                                 # carrier Hz -> state
        self.last_scan = 0.0
        mon.state['digi'] = 'psk31 · looking for PSK31 signals'

    def _scan(self, x):
        from scipy.signal import welch
        f, p = welch(x, self.fs, nperseg=4096)
        band = (f > 250) & (f < 2900)
        f, p = f[band], p[band]
        floor = np.median(p)
        found = []
        for k in np.argsort(p)[::-1]:
            if p[k] < floor * 6 or len(found) >= 3:
                break
            if all(abs(f[k] - g) > 60 for g in found):
                # PSK31 is about 60 Hz wide: reject wide signals (voice, RTTY) by looking +-80 Hz away
                side = p[(np.abs(f - f[k]) > 70) & (np.abs(f - f[k]) < 110)]
                if len(side) and np.median(side) < p[k] / 6:
                    w = np.abs(f - f[k]) < 40
                    found.append(float(np.sum(f[w] * p[w]) / np.sum(p[w])))
        return found

    def feed(self, x):
        self.buf = np.concatenate([self.buf, x])
        self.hist = np.concatenate([self.hist, x])[-int(self.fs * 2):]
        now = time.time()
        if now - self.last_scan > 2.0 and len(self.hist) >= self.fs * 2:
            self.last_scan = now
            keep = {}
            for f in self._scan(self.hist):
                old = next((k for k in self.ch if abs(k - f) < 15), None)
                keep[old if old is not None else f] = self.ch.get(old) or dict(f=f, ph=0.0, prev=None, bits='',
                                                                              text='', last=now, mu=None, zi=None)
            for k in list(self.ch):
                if k not in keep and now - self.ch[k]['last'] > 10:
                    self._flush(self.ch[k])
            self.ch = {k: v for k, v in {**self.ch, **keep}.items() if k in keep or now - v['last'] <= 10}
        sps = self.fs / self.BAUD
        n = int(len(self.buf) // sps) * int(sps)
        if n < sps * 8:
            return
        blk, self.buf = self.buf[:n], self.buf[n:]
        t = np.arange(n) / self.fs
        self.t += n
        from scipy.signal import butter, sosfilt
        sos = butter(4, 15.0, fs=self.fs, output='sos')
        for c in self.ch.values():
            # running mixer phase, so a frequency correction never makes the phase jump between blocks
            z = blk * np.exp(-1j * (c['ph'] + 2 * np.pi * c['f'] * t))
            c['ph'] = (c['ph'] + 2 * np.pi * c['f'] * n / self.fs) % (2 * np.pi)
            if c['zi'] is None:
                c['zi'] = np.zeros((sos.shape[0], 2), complex)
            z, c['zi'] = sosfilt(sos, z, zi=c['zi'])
            self._demod(c, z, sps)

    def _demod(self, c, z, sps):
        k = int(round(sps))
        m = len(z) // k
        zz = z[:m * k].reshape(m, k)
        # symbol timing: the envelope dips at every phase reversal, so its average over the symbol period,
        # kept across blocks, peaks at the symbol centre. Text with few reversals adds little; it can't
        # drag the timing around.
        e = np.mean(np.abs(zz), axis=0)
        e = np.convolve(np.r_[e, e, e], np.ones(9) / 9, 'same')[k:2 * k]
        e = e - e.min()
        c['env'] = e if c.get('env') is None else 0.8 * c['env'] + 0.2 * e
        c['mu'] = int(np.argmax(c['env']))
        s = zz[:, c['mu']]
        # AFC: BPSK squared is a pure carrier; its phase step per symbol is the frequency error
        sq = s[1:] ** 2 * np.conj(s[:-1] ** 2)
        if len(sq) and np.abs(np.sum(sq)) > 0:
            df = np.angle(np.sum(sq)) / 2 / (2 * np.pi) * self.BAUD
            c['f'] += float(np.clip(df, -3, 3)) * 0.5
        for v in s:
            if c['prev'] is not None:
                c['bits'] += '1' if (v * np.conj(c['prev'])).real > 0 else '0'
            c['prev'] = v
        self._chars(c)

    def _chars(self, c):
        while '00' in c['bits']:
            i = c['bits'].index('00')
            code, c['bits'] = c['bits'][:i], c['bits'][i + 2:].lstrip('0')
            ch = _VDEC.get(code)
            if ch is None:
                continue
            c['last'] = time.time()
            if ch in '\r\n':
                self._flush(c)
            elif ch.isprintable():
                c['text'] += ch
                if len(c['text']) > 70 and ch == ' ':
                    self._flush(c)
        if len(c['bits']) > 40:                      # idle carrier sends all zeros; noise gives runs of 1s
            c['bits'] = c['bits'][-12:]
        if c['text'].strip():
            self.mon.cw_partial('[%d Hz] %s' % (c['f'], c['text'][-80:]))
        self.mon.state['digi'] = 'psk31 · %d signal%s at %s Hz' % (
            len(self.ch), '' if len(self.ch) == 1 else 's', ', '.join('%d' % v['f'] for v in self.ch.values()))

    def _flush(self, c):
        t = ' '.join(c['text'].split())
        c['text'] = ''
        # keep it only if it reads like text: mostly letters/digits/spaces
        if len(t) >= 4 and sum(ch.isalnum() or ch == ' ' for ch in t) / len(t) > 0.8:
            self.mon.add_line('psk31', t, time.time(), hz=int(c['f']))
