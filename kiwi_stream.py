#!/usr/bin/env python3
"""One live KiwiSDR stream (audio or waterfall) on stdout, retunable through stdin.

Wraps kiwiclient's netcat client. Run with the kiwirecorder netcat arguments, e.g.
    audio:     kiwi_stream.py --nc --nc-wav --progress -s HOST -p PORT -f 9955 -m am -L -4900 -H 4900
    waterfall: kiwi_stream.py --nc --wf -s HOST -p PORT -f 9955 -z 6

stdin takes one JSON command per line, applied without reconnecting:
    audio:     {"freq": 9955.0, "mode": "am", "lo": -4900, "hi": 4900}
    waterfall: {"cf": 9955.0, "zoom": 6}
Waterfall frames on stdout: <uint32 len><uint32 x_bin><uint32 zoom> + len bytes (dBm + 255).
Env KIWI_WS_TS: websocket timestamp; give the audio and waterfall streams the same value so the
Kiwi pairs them on one receiver channel, as its own web page does.
"""
import json
import logging
import os
import struct
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
KIWICLIENT = os.path.join(HERE, 'vendor', 'kiwiclient')
sys.path.insert(0, KIWICLIENT)
os.chdir(KIWICLIENT)

import kiwirecorder  # noqa: E402

Base = kiwirecorder.KiwiNetcat
_orig_init = Base.__init__
_orig_send = Base._send_message
_orig_setup = Base._setup_rx_params


# kiwiclient calls super(KiwiNetcat, self) by name, so the class is patched in place, not subclassed
class Stream:
    def __init__(self, options, reader):
        _orig_init(self, options, reader)
        ts = os.environ.get('KIWI_WS_TS')
        if ts:
            options.ws_timestamp = int(ts)
        self._send_lock = threading.Lock()
        if reader:
            threading.Thread(target=self._commands, daemon=True).start()

    def _send_message(self, msg):
        with self._send_lock:              # commands arrive on another thread than keepalives
            _orig_send(self, msg)

    def _commands(self):
        for line in sys.stdin:
            try:
                c = json.loads(line)
                if self._stream is None:
                    continue
                if self._type == 'W/F':
                    self._set_zoom_cf(int(c['zoom']), float(c['cf']))
                else:
                    self._options.modulation = c['mode']
                    self.set_mod(c['mode'], int(c['lo']), int(c['hi']), float(c['freq']))
            except Exception as e:
                logging.warning('command %r failed: %s' % (line.strip(), e))

    def _setup_rx_params(self):
        if self._type == 'W/F':
            self.set_name(self._options.user)
            self._set_maxdb_mindb(-10, -110)
            self._set_zoom_cf(self._options.zoom, self._options.frequency)
            self._set_wf_comp(False)
            self._set_wf_speed(self._options.speed or 4)
            self._set_wf_interp(13)
        else:
            _orig_setup(self)

    def _process_wf(self, body):
        x_bin, flags_zoom, _seq = struct.unpack('<III', bytes(body[0:12]))
        data = bytes(body[12:])
        self._fp_stdout.write(struct.pack('<III', len(data), x_bin, flags_zoom & 0xffff) + data)
        self._fp_stdout.flush()


for _name in ('__init__', '_send_message', '_commands', '_setup_rx_params', '_process_wf'):
    setattr(Base, _name, Stream.__dict__[_name])
sys.argv = ['kiwirecorder.py'] + sys.argv[1:]
kiwirecorder.main()
