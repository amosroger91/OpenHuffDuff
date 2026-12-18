"""Live decoding of what a receiver hears: speech-to-text for voice, a Morse decoder for CW, and
callsign spotting on both.

The web server feeds each listener's audio (16-bit mono PCM, as it streams to the browser) into a
Monitor. Decoding starts once the frequency has been left alone for SETTLE seconds ("locked on"), and
restarts on every retune.

Voice: an energy detector cuts the audio into speech segments (noise floor tracked continuously, so
SSB hiss doesn't count), which are transcribed by OpenAI Whisper running locally (GPU if available).
Nothing is sent online. Whisper invents text on pure noise, so low-confidence segments are dropped.

CW: the strongest tone in the CW passband is followed with a narrow detector; key-down/key-up times
are classed against an adaptive dot length (so the speed is learnt, 5-50 WPM), and turned into text.
"""
import collections
import os
import re
import threading
import time
import queue

import numpy as np
from scipy.signal import butter, sosfilt, sosfilt_zi, resample_poly

import sys
import callsigns
import identify
import logbook
import digimodes

SETTLE = 1.0
PARTIAL_EVERY = 0.5                  # seconds of speech between live updates
VOICE_MODES = ('am', 'amn', 'usb', 'lsb', 'nbfm')

MORSE = {'.-': 'A', '-...': 'B', '-.-.': 'C', '-..': 'D', '.': 'E', '..-.': 'F', '--.': 'G', '....': 'H', '..': 'I',
         '.---': 'J', '-.-': 'K', '.-..': 'L', '--': 'M', '-.': 'N', '---': 'O', '.--.': 'P', '--.-': 'Q', '.-.': 'R',
         '...': 'S', '-': 'T', '..-': 'U', '...-': 'V', '.--': 'W', '-..-': 'X', '-.--': 'Y', '--..': 'Z',
         '-----': '0', '.----': '1', '..---': '2', '...--': '3', '....-': '4', '.....': '5', '-....': '6',
         '--...': '7', '---..': '8', '----.': '9', '.-.-.-': '.', '--..--': ',', '..--..': '?', '-..-.': '/',
         '-...-': '=', '.-.-.': '+', '-....-': '-', '.--.-.': '@', '...-.-': '<SK>', '-.--.': '<KN>',
         '.-...': '<AS>', '...-.': '<SN>', '........': '<HH>'}

try:
    from whisper.tokenizer import LANGUAGES as _L
    LANGS = {k: v.title() for k, v in _L.items()}
except Exception:
    LANGS = {}

class _Idle:
    """A digital channel without a decoder here: keeps speech-to-text off it."""
    def __init__(self, kind):
        self.kind = kind

    def feed(self, x):
        pass


def looks_like_tones(text):
    """Whisper on data tones writes things like 'Ooooooooo' or 'eeeeeee': long runs of one letter."""
    t = re.sub(r'\W', '', text.lower())
    return bool(t) and (re.search(r'(.)\1{5,}', t) is not None or len(set(t)) <= 2 < len(t))


# Whisper hallucinates these on noise/music
JUNK = re.compile(r"^(thank you\.?|thanks for watching!?|you|\.+|bye\.?|music|\[.*\]|\(.*\))$", re.I)
PROMPT = ('Amateur radio contact. Alpha Bravo Charlie Delta Echo Foxtrot Golf Hotel India Juliet Kilo Lima Mike '
          'November Oscar Papa Quebec Romeo Sierra Tango Uniform Victor Whiskey X-ray Yankee Zulu. '
          'CQ CQ, this is Kilo Nine Romeo Alpha, K9RA. Roger, QSL, 73, over.')


# ----------------------------------------------------------------------------- Whisper (shared)
class _Whisper:
    def __init__(self):
        self.q, self.model, self.err, self.device = queue.Queue(maxsize=4), None, None, None
        self.busy = False
        self.partial = None                    # only the newest in-progress segment matters
        self.wake = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def submit(self, mon, gen, audio16k, t0):
        try:
            self.q.put_nowait((mon, gen, audio16k, t0))
            self.wake.set()
            return True
        except queue.Full:
            return False                       # falling behind: drop rather than lag further

    def submit_partial(self, mon, gen, audio16k, sid):
        """A segment still being spoken: transcribe it if the GPU is free, replacing any older partial."""
        self.partial = (mon, gen, audio16k, sid)
        self.wake.set()

    def preload(self):
        self.wake.set()                        # the worker loads the model when it wakes with nothing to do

    def _lang(self, mon, a):
        if getattr(self, 'fast', False):
            lang = self.model.detect_language(a)[0]
            mon.lang = lang
            return lang
        import whisper
        mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(a), self.model.dims.n_mels).to(self.model.device)
        _, probs = self.model.detect_language(mel)
        lang = max(probs, key=probs.get)
        mon.lang = lang                        # reused by partials on this frequency
        return lang

    def _text(self, a, lang, task, quick=False):
        if getattr(self, 'fast', False):
            segs, _ = self.model.transcribe(a, language=lang, task=task, beam_size=1, temperature=0.0,
                                            condition_on_previous_text=False, no_speech_threshold=0.6,
                                            log_prob_threshold=-1.0, compression_ratio_threshold=2.4,
                                            without_timestamps=quick, initial_prompt=PROMPT if lang == 'en' else None)
            segs = [s for s in segs if s.no_speech_prob < 0.6 and s.avg_logprob > -1.1 and not JUNK.match(s.text.strip()) and not looks_like_tones(s.text)]
            return ' '.join(s.text.strip() for s in segs).strip()
        kw = dict(fp16=self.device == 'cuda', temperature=0.0, condition_on_previous_text=False,
                  no_speech_threshold=0.6, logprob_threshold=-1.0, compression_ratio_threshold=2.4,
                  without_timestamps=quick)
        r = self.model.transcribe(a, language=lang, task=task, initial_prompt=PROMPT if lang == 'en' else None, **kw)
        segs = [s for s in r.get('segments', []) if s.get('no_speech_prob', 0) < 0.6
                and s.get('avg_logprob', 0) > -1.1 and not JUNK.match(s["text"].strip()) and not looks_like_tones(s["text"])]
        return ' '.join(s['text'].strip() for s in segs).strip()

    def _load(self):
        import torch
        self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        name = 'small' if self.device == 'cuda' else 'base'
        try:                                   # faster-whisper: same model, 1.5-2.5x quicker
            try:                               # its GPU build needs CUDA 12 cuBLAS (pip: nvidia-cublas-cu12)
                import nvidia.cublas
                d = os.path.join(list(nvidia.cublas.__path__)[0], 'bin')
                if d not in os.environ.get('PATH', ''):
                    os.environ['PATH'] = d + os.pathsep + os.environ.get('PATH', '')
            except Exception:
                pass
            from faster_whisper import WhisperModel
            m = WhisperModel(name, device=self.device, compute_type='float16' if self.device == 'cuda' else 'int8')
            m.detect_language(np.zeros(16000, np.float32))     # fails here if the GPU libraries are missing
            self.model, self.fast, self.name = m, True, 'faster-whisper ' + name
            return
        except Exception as e:
            self.fast_err = str(e)
        import whisper
        self.model, self.fast, self.name = whisper.load_model(name, device=self.device), False, name

    def _run(self):
        while True:
            self.wake.wait()
            self.wake.clear()
            if self.model is None and self.err is None:
                try:
                    self._load()
                except Exception as e:
                    self.err = str(e)
            while True:                        # finished segments first, then the newest partial
                try:
                    job = ('final',) + self.q.get_nowait()
                except queue.Empty:
                    job, self.partial = (('partial',) + self.partial if self.partial else None), None
                if job is None:
                    break
                self._do(job)

    def _do(self, job):
        kind, mon, gen, a, x = job
        if gen != mon.gen:
            return                             # retuned since: stale audio
        if self.model is None:
            mon.state['voice_status'] = 'speech recognition unavailable: %s' % (self.err or 'model not loaded')
            return
        try:
            self.busy = True
            if kind == 'partial':
                if x != mon.voice_seg:         # that segment has already ended: its final is coming
                    return
                lang = getattr(mon, 'lang', None) or self._lang(mon, a)
                text = self._text(a, lang, 'translate' if lang != 'en' else 'transcribe', quick=True)
                if gen == mon.gen and x == mon.voice_seg:
                    mon.state['voice_partial'] = text[-160:]
                return
            mon.state['voice_status'] = 'transcribing…'
            # detect the language per segment: the English ham prompt would otherwise pull everything to English
            lang = self._lang(mon, a)
            text = self._text(a, lang, 'transcribe')
            if text and gen == mon.gen:
                emb = _voiceprint(a)
                if lang != 'en':                 # not English: translate, keep the original too
                    mon.state['voice_status'] = 'translating from %s…' % LANGS.get(lang, lang)
                    en = self._text(a, lang, 'translate')
                    mon.add_line('voice', en or text, x, lang=lang, lang_name=LANGS.get(lang, lang), original=text, emb=emb)
                else:
                    mon.add_line('voice', text, x, lang=lang, emb=emb)
            if gen == mon.gen and not mon.voice_seg:
                mon.state['voice_partial'] = ''
            mon.state['voice_status'] = 'listening for speech'
        except Exception as e:             # out of memory...
            self.err = str(e)
            mon.state['voice_status'] = 'speech recognition unavailable: %s' % e
        finally:
            self.busy = False


_prev_whisper = globals().get('_whisper')      # hot reload: reuse the loaded model in a new engine
_whisper = None
_wlock = globals().get('_wlock') or threading.Lock()


def whisper_engine():
    global _whisper
    with _wlock:
        if _whisper is None:
            _whisper = _Whisper()
        return _whisper


# ----------------------------------------------------------------------------- voice activity
class _Voice:
    """Cuts speech segments out of the audio: 30 ms frames, energy in 300-3000 Hz against a tracked floor."""

    def __init__(self, mon, fs):
        self.mon, self.fs = mon, fs
        self.sos = butter(4, [300, min(3000, fs / 2 - 100)], btype='band', fs=fs, output='sos')
        self.zi = sosfilt_zi(self.sos) * 0
        self.fl = int(fs * 0.03)
        self.hist = collections.deque(maxlen=int(12 / 0.03))      # 12 s of frame energies
        self.pre = collections.deque(maxlen=int(0.4 / 0.03))      # pre-roll
        self.seg, self.quiet, self.loud, self.pend = [], 0, 0, np.zeros(0, np.float32)
        self.next_partial, self.segno = 0.0, 0

    def feed(self, x):
        y, self.zi = sosfilt(self.sos, x, zi=self.zi)
        self.pend = np.concatenate([self.pend, y.astype(np.float32)])
        raw_off = 0
        while len(self.pend) >= self.fl:
            f, self.pend = self.pend[:self.fl], self.pend[self.fl:]
            e = float(np.mean(f * f)) + 1e-12
            self.hist.append(e)
            floor = np.percentile(self.hist, 15) if len(self.hist) > 30 else e
            speech = e > floor * 3.5
            raw = x[raw_off:raw_off + self.fl] if raw_off + self.fl <= len(x) else f
            raw_off += self.fl
            if self.seg:
                self.seg.append(f)
                self.quiet = 0 if speech else self.quiet + 1
                long = len(self.seg) * 0.03
                if self.quiet * 0.03 > 0.6 or long > 12:
                    self._emit()
                elif long >= self.next_partial:
                    self.next_partial = long + PARTIAL_EVERY
                    self._partial()
            else:
                self.pre.append(f)
                self.loud = self.loud + 1 if speech else 0
                if self.loud >= 4:                                   # 120 ms of speech starts a segment
                    self.seg, self.quiet, self.t0 = list(self.pre), 0, time.time() - len(self.pre) * 0.03
                    self.pre.clear()
                    self.segno += 1
                    self.mon.voice_seg = self.segno
                    self.next_partial = 0.6                          # first words after 0.6 s of talking

    def _a16(self, seg):
        a = np.concatenate(seg)
        a = a / (np.max(np.abs(a)) + 1e-9) * 0.7
        return resample_poly(a, 16000, int(self.fs)).astype(np.float32) if int(self.fs) != 16000 else a

    def _partial(self):
        whisper_engine().submit_partial(self.mon, self.mon.gen, self._a16(self.seg), self.segno)

    def _emit(self):
        seg, self.seg, self.loud = self.seg, [], 0
        self.mon.voice_seg = 0
        dur = len(seg) * 0.03 - self.quiet * 0.03
        if dur < 0.7:
            self.mon.state['voice_partial'] = ''
            return
        t1 = time.time() - self.quiet * 0.03
        self.mon.__dict__.setdefault('seg_feat', {})[self.t0] = dict(rssi=self.mon.rssi_between(self.t0, t1), f0=_pitch(seg, self.fs))
        if not whisper_engine().submit(self.mon, self.mon.gen, self._a16(seg), self.t0):
            self.mon.state['voice_status'] = 'busy: skipped a stretch of audio'


_venc = globals().get('_venc')                # speaker-recognition model, loaded once (kept across hot reloads)


def _voiceprint(a16):
    """A 256-number voice fingerprint of 16 kHz speech (Resemblyzer, local): the same voice gives
    fingerprints pointing the same way. None if the model isn't installed."""
    global _venc
    try:
        if _venc is False:
            return None
        if _venc is None:
            from resemblyzer import VoiceEncoder
            _venc = VoiceEncoder('cpu', verbose=False)
        if len(a16) < 16000 * 0.8:
            return None
        return [round(float(v), 3) for v in _venc.embed_utterance(np.asarray(a16, np.float32))]
    except Exception:
        _venc = False if _venc is None else _venc
        return None


def _pitch(seg, fs):
    """Median voice pitch (Hz) of a speech segment: autocorrelation of its loud 40 ms frames, 70-300 Hz.
    Used with signal strength to tell speakers apart."""
    try:
        a = np.concatenate(seg).astype(np.float64)
        n = int(fs * 0.04); lo, hi = int(fs / 300), int(fs / 70)
        fr = [a[i:i + n] for i in range(0, len(a) - n, n)]
        if not fr:
            return None
        e = np.array([np.mean(f * f) for f in fr]); thr = np.percentile(e, 50)
        out = []
        for f, en in zip(fr, e):
            if en < thr:
                continue
            f = f - f.mean()
            c = np.correlate(f, f, 'full')[n - 1:]
            if c[0] <= 0:
                continue
            c = c / c[0]
            k = lo + int(np.argmax(c[lo:hi]))
            if c[k] > 0.35:
                out.append(fs / k)
        return round(float(np.median(out)), 1) if len(out) >= 3 else None
    except Exception:
        return None


# ----------------------------------------------------------------------------- Morse
class _Morse:
    BLK = 0.005                                      # 5 ms detector blocks

    def __init__(self, mon, fs, tone=None, primary=True):
        self.mon, self.fs = mon, fs
        self.tone0, self.primary, self.lost_at = tone, primary, None
        self.avoid = lambda: ()                      # tones other decoders already follow
        self.n = max(8, int(fs * self.BLK))
        self.buf = np.zeros(0, np.float32)
        self.spec = collections.deque(maxlen=int(2.0 * fs / self.n))   # last 2 s of blocks for tone finding
        self.f0, self.phase = None, 0.0
        self.env = collections.deque(maxlen=int(4 / self.BLK))
        self.key, self.run = False, 0
        self.dit = 0.06                              # 20 WPM to start
        self.sym, self.text, self.idle = '', '', 0.0
        self.since_tone = 0
        self.cs = collections.deque(maxlen=8)
        self.cand, self.cand_n = False, 0

    def feed(self, x):
        self.buf = np.concatenate([self.buf, x.astype(np.float32)])
        while len(self.buf) >= self.n:
            b, self.buf = self.buf[:self.n], self.buf[self.n:]
            self.spec.append(b)
            self.since_tone += 1
            if self.since_tone * self.BLK > (0.25 if self.f0 is None else 1.0):
                self._find_tone()
            if self.f0 is None:
                self.key = False
                self._gap_tick(force=True)           # signal gone: finish the letter / word / line
                continue
            t = (np.arange(self.n) / self.fs)
            lo = np.exp(-2j * np.pi * self.f0 * t) * np.exp(-1j * self.phase)
            self.phase = (self.phase + 2 * np.pi * self.f0 * self.n / self.fs) % (2 * np.pi)
            self.cs.append(np.dot(b, lo))
            k = int(min(8, max(2, round(0.5 * self.dit / self.BLK))))   # ~half a dot: narrower when slow
            self._step(abs(sum(list(self.cs)[-k:])) / (k * self.n))

    def _find_tone(self):
        self.since_tone = 0
        if len(self.spec) < self.spec.maxlen // 2:
            return
        a = np.concatenate(self.spec)
        S = np.abs(np.fft.rfft(a * np.hanning(len(a))))
        f = np.fft.rfftfreq(len(a), 1 / self.fs)
        band = (f > 250) & (f < 900) if self.tone0 is None else (abs(f - self.tone0) < 30)
        if not band.any():
            return
        i = np.argmax(S * band)
        if self.tone0 is not None:                   # a second signal: measure contrast against the whole passband
            band = (f > 250) & (f < 900)
        else:
            for t in self.avoid():
                if t and abs(f[i] - t) < 45:         # strongest is another decoder's station: take the next
                    S2 = S * band
                    for u in self.avoid():
                        if u:
                            S2[abs(f - u) < 45] = 0
                    i = int(np.argmax(S2))
                    break
        if S[i] > 8 * np.median(S[band]):
            if self.f0 is None or abs(f[i] - self.f0) > 25:
                self.f0, self.phase = float(f[i]), 0.0
            self.lost_at = None
            if self.primary:
                self.mon.state['cw_tone'] = round(self.f0)
        elif self.f0 is not None and S[np.argmin(abs(f - self.f0))] < 3 * np.median(S[band]):
            self.f0 = None                           # tone gone
            self.lost_at = time.time()
            if self.primary:
                self.mon.state['cw_tone'] = None

    def _step(self, v):
        self.env.append(v)
        if len(self.env) < 100:
            return
        e = np.asarray(self.env)
        hi, lo = np.percentile(e, 92), np.percentile(e, 25)
        if hi < 3 * lo:                              # no keying contrast: noise or a steady carrier
            self._gap_tick(force=True)
            return
        on_t, off_t = lo + 0.5 * (hi - lo), lo + 0.35 * (hi - lo)
        raw = v > on_t if not self.key else v > off_t
        # debounce: a change must last ~a quarter of a dot before it counts
        if raw != self.key:
            self.cand_n = self.cand_n + 1 if raw == self.cand else 1
            self.cand = raw
            need = max(2, int(0.25 * self.dit / self.BLK))
            key = raw if self.cand_n >= need else self.key
            if key != self.key:
                self.run += 0                        # the debounce blocks belong to the new state
        else:
            self.cand_n, key = 0, self.key
        if key == self.key:
            self.run += 1
            if not key:
                self._gap_tick()
            return
        need = max(2, int(0.25 * self.dit / self.BLK))
        dur = (self.run - need + 1) * self.BLK
        self.run, prev, self.key = need, self.key, key
        if prev:                                     # end of a mark
            if dur < 0.25 * self.dit:
                return                               # glitch
            if dur < 2 * self.dit:
                self.sym += '.'
                self.dit = 0.85 * self.dit + 0.15 * dur
            else:
                self.sym += '-'
                self.dit = 0.85 * self.dit + 0.15 * dur / 3
            self.dit = min(0.24, max(0.024, self.dit))         # 5-50 WPM
            if self.primary:
                self.mon.state['cw_wpm'] = round(1.2 / self.dit)
        self.idle = 0.0

    def _partial(self, text):
        if self.primary:
            self.mon.cw_partial(text)

    def _gap_tick(self, force=False):
        gap = (self.run * self.BLK) if not self.key else 0
        if force:
            gap = max(gap, self.idle + self.BLK)
            self.idle = gap
        if self.sym and gap > 2.2 * self.dit:
            self.text += MORSE.get(self.sym, '*')
            self.sym = ''
            self._partial(self.text)
        if self.text and not self.text.endswith(' ') and gap > 5 * self.dit:
            self.text += ' '
            self._partial(self.text)
            if len(self.text) > 60:                  # long over: break the line at a word, so callsigns get found
                self.mon.add_line('cw', self.text.strip(), time.time(), wpm=round(1.2 / self.dit), tone=round(self.f0 or self.tone0 or 0) or None)
                self.text = ''
                self._partial('')
        if self.text.strip() and gap > 4.0:          # a pause: the line is finished
            self.mon.add_line('cw', self.text.strip(), time.time(), wpm=round(1.2 / self.dit), tone=round(self.f0 or self.tone0 or 0) or None)
            self.text = ''
            self._partial('')


class _MultiMorse:
    """The strongest Morse signal in the passband, plus up to two more at other tones."""

    def __init__(self, mon, fs):
        self.mon, self.fs = mon, fs
        self.main = _Morse(mon, fs)
        self.more = []
        self.main.avoid = lambda: [m.f0 or m.tone0 for m in self.more]
        self.hist = collections.deque(maxlen=int(2.0 * fs / 2048) + 1)
        self.pend = np.zeros(0, np.float32)
        self.k = 0

    def feed(self, x):
        self.main.feed(x)
        for m in self.more:
            m.feed(x)
        self.pend = np.concatenate([self.pend, x.astype(np.float32)])
        while len(self.pend) >= 2048:
            self.hist.append(self.pend[:2048]); self.pend = self.pend[2048:]
            self.k += 1
            if self.k % 6 == 0:
                self._scan()

    def _scan(self):
        now = time.time()
        self.more = [m for m in self.more if not (m.lost_at and now - m.lost_at > 10)]
        if len(self.hist) < self.hist.maxlen // 2 or len(self.more) >= 2:
            return
        a = np.concatenate(list(self.hist))
        S = np.abs(np.fft.rfft(a * np.hanning(len(a))))
        f = np.fft.rfftfreq(len(a), 1 / self.fs)
        band = (f > 250) & (f < 900)
        med = np.median(S[band]) + 1e-12
        taken = [m.f0 or m.tone0 for m in [self.main] + self.more if (m.f0 or m.tone0)]
        for i in np.argsort(S * band)[::-1][:8]:
            if S[i] < 8 * med:
                break
            if all(abs(f[i] - t) > 45 for t in taken):
                self.more.append(_Morse(self.mon, self.fs, tone=float(f[i]), primary=False))
                taken.append(float(f[i]))
                if len(self.more) >= 2:
                    break


# ----------------------------------------------------------------------------- per-listener monitor
class Monitor:
    def __init__(self, sid):
        self.sid, self.gen, self.lock = sid, 0, threading.RLock()
        self.fs, self.freq, self.mode, self.tuned_at = None, None, None, time.time()
        self.voice_on, self.cw_on = True, True
        self.lines, self.seq, self.calls = [], 0, {}
        self.state = dict(voice_status='', cw_tone=None, cw_wpm=None, cw_partial='', voice_partial='', locked=False, digi='')
        self.voice_seg, self.lang = 0, None
        self._voice = self._cw = self._rtty = self._ft8 = None
        self._left = b''
        self.rx = None                               # (lat, lon) of the receiver, for distances

    def config(self, voice=None, cw=None):
        if voice is not None:
            self.voice_on = bool(voice)
        if cw is not None:
            self.cw_on = bool(cw)

    def retune(self, freq, mode, fs=None, rx=None):
        """Dial frequency (kHz) and mode; restarts decoding after SETTLE s."""
        with self.lock:
            changed = freq != self.freq or mode != self.mode or (fs and fs != self.fs)
            self.freq, self.mode = freq, mode
            if fs:
                self.fs = fs
            if rx:
                self.rx = rx
            if changed:
                self.gen += 1
                self.tuned_at = time.time()
                self._voice = self._cw = self._rtty = self._ft8 = None
                self.state['digi'] = ''
                self.state.update(locked=False, cw_tone=None, cw_wpm=None, cw_partial='', voice_partial='')
                self.voice_seg, self.lang = 0, None
                self.add_line('tune', '%.2f kHz %s' % (freq, mode.upper()), time.time())

    def _sample_rssi(self):
        """The receiver's S-meter (dBm) now, from the audio listener's stream; kept for 60 s."""
        L = getattr(sys.modules.get('__main__'), '_listeners', {}).get(self.sid)
        v = getattr(L, 'rssi', None)
        if v is None:
            return
        h = self.__dict__.setdefault('rssi_hist', collections.deque(maxlen=4000))
        now = time.time()
        if not h or now - h[-1][0] > 0.1:
            h.append((now, v))

    def rssi_between(self, t0, t1):
        h = [v for t, v in list(self.__dict__.get('rssi_hist') or []) if t0 <= t <= t1]
        return round(float(np.median(h)), 1) if h else None

    def feed(self, b):
        self._sample_rssi()
        b = self._left + b
        n = len(b) // 2 * 2
        self._left = b[n:]
        if not n or not self.fs:
            return
        if time.time() - self.tuned_at < SETTLE:
            return
        x = np.frombuffer(b[:n], '<i2').astype(np.float32) / 32768
        if not self.state['locked']:
            self.state['locked'] = True
        if self.mode == 'cw':
            if self.cw_on:
                if self._cw is None:
                    self._cw = _MultiMorse(self, self.fs)
                self._cw.feed(x)
            return
        ch = digimodes.channel(self.freq, self.mode)
        if ch:                                       # a digital-mode channel: decode it, no speech-to-text
            y, dial = digimodes.to_usb(x, self.fs, self.freq, self.mode)
            if self._ft8 is None or getattr(self._ft8, 'kind', None) != ch['kind']:
                k = ch['kind']
                if k in ('ft8', 'ft4', 'wspr'):
                    self._ft8 = digimodes.Ft8(self, self.fs, k, dial)
                elif k == 'psk31':
                    self._ft8 = digimodes.Psk31(self, self.fs)
                    self._ft8.kind = 'psk31'
                else:
                    self._ft8 = _Idle(k)
                    self.state['digi'] = '%s · %s' % (k, {'js8': 'JS8Call messages need the JS8Call program; no speech-to-text on this channel',
                                                          'sstv': 'slow-scan TV pictures (not decoded); no speech-to-text on this channel'}.get(k, 'not decoded'))
            self._ft8.feed(y)
            return
        if self.mode in ('usb', 'lsb') and self.cw_on:
            if self._rtty is None:
                self._rtty = digimodes.Rtty(self, self.fs, self.mode)
            self._rtty.feed(x)
        if self.mode in VOICE_MODES and self.voice_on:
            if self._voice is None:
                self._voice = _Voice(self, self.fs)
                self.state['voice_status'] = 'listening for speech'
                whisper_engine().preload()
            self._voice.feed(x)

    def cw_partial(self, text):
        self.state['cw_partial'] = text[-120:]

    def add_line(self, kind, text, t0, **kw):
        emb = kw.pop('emb', None)
        calls = []
        if kind in ('cw', 'rtty', 'ft8', 'ft4', 'wspr', 'psk31'):
            calls = callsigns.from_morse(text)
        elif kind == 'voice':
            calls = callsigns.from_speech(text)
            for c in callsigns.from_speech(kw.get('original') or ''):
                if c not in calls:
                    calls.append(c)
        with self.lock:
            self.seq += 1
            if kind == 'voice':
                f = self.__dict__.get('seg_feat', {}).pop(t0, None) or {}
                kw.update({k: v for k, v in f.items() if v is not None})
            line = dict(seq=self.seq, kind=kind, text=text, t=t0, freq=self.freq, mode=self.mode, calls=calls, **kw)
            self.lines.append(line)
            del self.lines[:-300]
        rx = getattr(self, 'rx', None)
        tap = sys.modules.get('audiotap')
        host = getattr(tap.find(self.sid), 'host', None) if tap else None
        identify.log_line(dict(line, rx=host or rx, emb=emb))                               # channel transcript on disk
        for c in calls:                                                            # e-logbook
            logbook.observe(c, self.freq, self.mode, kind, text, host=host)
        for c in calls:
            self._spot(c, kind)

    def _spot(self, call, kind):
        now = time.time()
        with self.lock:
            e = self.calls.get(call)
            if e:
                e.update(last=now, count=e['count'] + 1, freq=self.freq)
                return
            e = self.calls[call] = dict(call=call, first=now, last=now, count=1, kind=kind, freq=self.freq,
                                        mode=self.mode, loc=None)

        def look():
            try:
                e['loc'] = callsigns.locate(call)
            except Exception as ex:
                e['loc'] = dict(error=str(ex))
        threading.Thread(target=look, daemon=True).start()

    def snapshot(self, since=0):
        with self.lock:
            return dict(lines=[l for l in self.lines if l['seq'] > since], seq=self.seq,
                        calls=sorted(self.calls.values(), key=lambda c: -c['last']),
                        state=dict(self.state, mode=self.mode, freq=self.freq, voice_on=self.voice_on, cw_on=self.cw_on,
                                   engine=getattr(_whisper, 'name', None) if _whisper else None,
                                   device=getattr(_whisper, 'device', None) if _whisper else None))

    def clear(self):
        with self.lock:
            self.lines, self.calls = [], {}


_mons = globals().get('_mons', {})            # kept across a hot reload
_mlock = globals().get('_mlock') or threading.Lock()


def get(sid, create=True):
    with _mlock:
        m = _mons.get(sid)
        if not m and create:
            m = _mons[sid] = Monitor(sid)
        return m


# hot reload: move running monitors onto the new code; their decoders restart on the next audio block
if _prev_whisper is not None and getattr(_prev_whisper, 'model', None) is not None:
    _whisper = _Whisper()
    _whisper.model, _whisper.device = _prev_whisper.model, _prev_whisper.device
    _whisper.name = getattr(_prev_whisper, 'name', None)
    _whisper.fast = getattr(_prev_whisper, 'fast', False)
    if not _whisper.fast and not getattr(_prev_whisper, 'fast_tried', False):
        _whisper.model = None                  # reload once to pick up faster-whisper
    _whisper.fast_tried = True
for _m in list(_mons.values()):
    with _m.lock:
        _m.__class__ = Monitor
        _m.__dict__.setdefault('voice_seg', 0)
        _m.__dict__.setdefault('lang', None)
        _m.state.setdefault('voice_partial', '')
        _m._voice = _m._cw = _m._rtty = _m._ft8 = None
