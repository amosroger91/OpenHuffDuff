"""What the server does with a listener's audio besides passing it to the browser:

- feeds the live decoders (monitor.py) on a worker thread, so decoding never delays the audio
- keeps the last 5 minutes (BACK_S) in memory, so a recording can start from where you are listening
  in the rewind buffer rather than only from now
- writes MP3 recordings with ffmpeg

One Tap per browser session (sid). It outlives reconnects: a retune or an automatic reconnect carries
on the same recording.
"""
import collections
import os
import queue
import re
import shutil
import subprocess
import threading
import time

import monitor

HERE = os.path.dirname(os.path.abspath(__file__))
REC_DIR = os.path.join(HERE, 'recordings')
BACK_S = 300
FFMPEG = shutil.which('ffmpeg')


class Recording:
    def __init__(self, rate, name, meta):
        os.makedirs(REC_DIR, exist_ok=True)
        self.name, self.rate, self.meta, self.started = name, rate, meta, time.time()
        self.path = os.path.join(REC_DIR, name)
        self.bytes, self.err = 0, None
        cmd = [FFMPEG, '-hide_banner', '-loglevel', 'error', '-f', 's16le', '-ar', str(rate), '-ac', '1', '-i', '-',
               '-codec:a', 'libmp3lame', '-b:a', '64k']
        for k, v in meta.items():
            cmd += ['-metadata', '%s=%s' % (k, v)]
        cmd += ['-y', self.path]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    def write(self, b):
        try:
            self.proc.stdin.write(b)
            self.bytes += len(b)
        except OSError as e:
            self.err = str(e)

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(20)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        return self.info()

    def info(self):
        return dict(name=self.name, seconds=round(self.bytes / 2 / self.rate, 1), started=self.started,
                    size=os.path.getsize(self.path) if os.path.exists(self.path) else 0, error=self.err, **self.meta)


class Tap:
    def __init__(self, sid):
        self.sid, self.rate = sid, None
        self.ring, self.ring_bytes = collections.deque(), 0
        self.rec, self.lock = None, threading.Lock()
        self.mon = monitor.get(sid)
        self.q = queue.Queue(maxsize=400)
        self.last = time.time()
        threading.Thread(target=self._work, daemon=True).start()

    def start(self, rate, freq, mode, host, rx=None):
        with self.lock:
            if self.rate and self.rate != rate:
                self.ring.clear()
                self.ring_bytes = 0
                if self.rec:                     # a recording can't change sample rate mid-file
                    self.rec.close()
                    self.rec = None
            self.rate = rate
        self.host = host
        self.retune(freq, mode, rx)

    def retune(self, freq, mode, rx=None):
        self.freq, self.mode = freq, mode
        self.mon.retune(freq, mode, fs=self.rate, rx=rx)

    def feed(self, b):
        self.last = time.time()
        with self.lock:
            self.ring.append((time.time(), b))
            self.ring_bytes += len(b)
            while self.ring and self.ring[0][0] < time.time() - BACK_S:
                self.ring_bytes -= len(self.ring.popleft()[1])
            if self.rec:
                self.rec.write(b)
        try:
            self.q.put_nowait(b)
        except queue.Full:
            pass                                 # decoder behind: skip rather than delay

    def _work(self):
        while True:
            b = self.q.get()
            try:
                self.mon.feed(b)
            except Exception as e:               # a decoder bug must not stop the audio
                self.mon.state['voice_status'] = 'decoder error: %s' % e

    # ------------------------------------------------------------------ recording
    def record_start(self, back_s=0, meta=None):
        if not FFMPEG:
            raise RuntimeError('ffmpeg is not installed, so MP3 recording is unavailable')
        with self.lock:
            if not self.rate:
                raise RuntimeError('not listening')
            if self.rec:
                return self.rec.info()
            safe = re.sub(r'[^\w.\-]+', '_', '%.2fkHz_%s_%s' % (self.freq, self.mode, self.host.split('.')[0]))
            name = time.strftime('%Y%m%d-%H%M%S', time.gmtime(time.time() - back_s)) + 'Z_' + safe + '.mp3'
            meta = dict(meta or {}, title='%.2f kHz %s' % (self.freq, self.mode.upper()),
                        comment='KiwiSDR %s' % self.host)
            self.rec = Recording(self.rate, name, meta)
            if back_s > 0:                       # start from the point in the rewind buffer you're hearing
                cut = time.time() - min(back_s, BACK_S)
                for t, b in self.ring:
                    if t >= cut:
                        self.rec.write(b)
            return self.rec.info()

    def record_stop(self):
        with self.lock:
            r, self.rec = self.rec, None
        return r.close() if r else None

    def record_info(self):
        r = self.rec
        return r.info() if r else None

    def buffered_s(self):
        return round(self.ring_bytes / 2 / self.rate, 1) if self.rate else 0


_taps, _tlock = {}, threading.Lock()


def get(sid):
    with _tlock:
        t = _taps.get(sid)
        if not t:
            t = _taps[sid] = Tap(sid)
        return t


def find(sid):
    return _taps.get(sid)


def recordings():
    if not os.path.isdir(REC_DIR):
        return []
    out = []
    for f in sorted(os.listdir(REC_DIR), reverse=True):
        if f.endswith('.mp3'):
            p = os.path.join(REC_DIR, f)
            out.append(dict(name=f, size=os.path.getsize(p), mtime=os.path.getmtime(p)))
    return out
