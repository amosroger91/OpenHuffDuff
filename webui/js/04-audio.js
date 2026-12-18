// ================================================================ audio
const audio = {ac: null, gain: null, an: null, ctrl: null, t: 0, gen: 0, live: false};
function status(msg, err) { const s = $('#status'); s.textContent = msg || ''; s.className = err ? 'err' : ''; }

async function listen(r, opts = {}) {
  if (!r) return;
  const gen = ++audio.gen;
  clearTimeout(rc.audioTimer); clearTimeout(rc.wfTimer);
  if (!opts.resume) { rc.audioTries = 0; rc.wfTries = 0; }
  const keepView = opts.resume && wf.view ? {cf: wf.view.start + wf.view.span / 2, zoom: wf.view.zoom} : null;
  stopStreams(false);
  const prev = st.rx; st.rx = r; if (prev) restyle(key(prev)); restyle(key(r));
  if (!opts.resume && (!prev || key(prev) !== key(r))) tsReset(0);   // new receiver: new buffer
  if (st.freq > maxF()) setFreq(maxF());
  $('#rxName').textContent = r.name; $('#rxSub').textContent = `${r.host}:${r.port} · ${r.lat.toFixed(2)}, ${r.lon.toFixed(2)}`; rxInfo(r);
  $('#kiwiLink').style.display = ''; renderVFO(); freqInfoSoon(true);
  $('#power').classList.add('on'); $('#power').textContent = '⏻ On';
  if (opts.resume) status(`Reconnecting to ${r.name.slice(0, 40)}…`);
  else { status('Connecting…'); wfMsg('Connecting…'); }
  if (!audio.ac) {
    audio.ac = new AudioContext();
    audio.gain = audio.ac.createGain(); audio.gain.connect(audio.ac.destination);
    audio.an = audio.ac.createAnalyser(); audio.an.fftSize = 1024; audio.an.smoothingTimeConstant = 0.6;
    applyVol(); drawASpec();
  }
  if (navigator.userActivation && !navigator.userActivation.hasBeenActive) audio.ac.resume().catch(() => {});
  else await audio.ac.resume();
  audio.ctrl = new AbortController();
  const q = new URLSearchParams({sid: SID, host: r.host, port: r.port, freq: rxFreq().toFixed(3), mode: st.mode, lat: r.lat, lon: r.lon});
  let res;
  const ctl = audio.ctrl, giveUp = setTimeout(() => ctl.abort(), 25000);
  try { res = await fetch('/api/listen?' + q, {signal: audio.ctrl.signal}); }
  catch (e) { clearTimeout(giveUp); if (gen === audio.gen) {
      if (opts.resume) return audioLost(r, gen, 'No answer');
      connectFailed(r, gen, 'no answer', opts); } return; }
  clearTimeout(giveUp);
  if (!res.ok) {
    let msg = 'receiver refused'; try { msg = (await res.json()).error; } catch (e) {}
    if (gen === audio.gen) {
      if (opts.resume) return audioLost(r, gen, msg);
      connectFailed(r, gen, msg, opts); }
    return;
  }
  const sr = parseInt(res.headers.get('X-Sample-Rate')), ch = parseInt(res.headers.get('X-Channels')) || 1;
  audio.live = true; audio.lastData = audio.connectedAt = performance.now(); rxClearDown(r);
  status(opts.resume ? `Reconnected · audio ${sr} Hz` : `Audio ${sr} Hz`);
  pollStatus(gen);
  startWaterfall(gen, keepView);
  const reader = res.body.getReader();
  let left = new Uint8Array(0), pend = [], pendLen = 0; audio.t = 0;
  try {
    while (true) {
      const {value, done} = await reader.read();
      if (done || gen !== audio.gen) break;
      audio.lastData = performance.now();
      let b = value;
      if (left.length) { const c = new Uint8Array(left.length + b.length); c.set(left); c.set(b, left.length); b = c; }
      const fb = 2 * ch, n = Math.floor(b.length / fb) * fb; left = b.slice(n);
      const dv = new DataView(b.buffer, b.byteOffset, n), frames = n / fb, f = new Float32Array(frames);
      for (let i = 0; i < frames; i++) f[i] = dv.getInt16(i * fb, true) / 32768;
      tsPush(f, sr);
    }
  } catch (e) {}
  if (gen === audio.gen) { audio.live = false; audioLost(r, gen, audio.stalled ? 'Audio stalled' : 'Stream dropped'); }
}
// ---------------- auto-reconnect: never give up. Same receiver, frequency, mode and waterfall view;
// after RC_SWITCH failed tries on one receiver, move to the nearest other receiver that covers the
// frequency. While the local server itself is down (e.g. restarting) just keep waiting for it.
const RC_MAX = 6, RC_SWITCH = 3, RC_DELAY = [2, 4, 8, 15];
const rc = {audioTries: 0, wfTries: 0, audioTimer: null, wfTimer: null, failed: new Map()};
const serverUp = () => fetch('/api/infra/prefetch?bbox=0,0,0,0', {cache: 'no-store'}).then(() => true, () => false);
function nextReceiver(r, from = r) {
  const now = Date.now();
  return RX.filter(x => key(x) !== key(r) && canListen(x) && !rxDown(x) && !(rc.failed.get(key(x)) > now) && !(x.health && x.health.bad))
           .sort((a, b) => gc(from, a) + rxPenalty(a) - gc(from, b) - rxPenalty(b))[0];
}
// a receiver that won't take us: try it once more after 3 s; if that fails too, grey it out for 24 hours
// and move to the nearest other receiver (nearest to you if your location is known), up to 6 hops
async function connectFailed(r, gen, why, opts) {
  if (gen !== audio.gen) return;
  why = String(why || 'no answer').replace(/[.\s]+$/, '');
  if (!(await serverUp())) { status('Local server not answering: trying again as soon as it is back…', true);
    rc.audioTimer = setTimeout(() => { if (gen === audio.gen && st.rx && key(st.rx) === key(r)) listen(r, opts); }, 3000); return; }
  if (!opts.retried) {
    status(`${r.name.slice(0, 40)}: ${why}. Trying again…`, true); wfMsg(`Couldn't connect (${why}). Trying again in 3 s…`);
    rc.audioTimer = setTimeout(() => { if (gen === audio.gen && st.rx && key(st.rx) === key(r)) listen(r, {...opts, retried: true}); }, 3000);
    return;
  }
  rxMarkDown(r, why);
  const hops = (opts.hops || 0) + 1;
  const home = myStation.lat != null ? {lat: myStation.lat, lon: myStation.lon} : youMarker ? {lat: youMarker.getLatLng().lat, lon: youMarker.getLatLng().lng} : r;
  const n = hops <= 6 ? nextReceiver(r, home) : null;
  if (!n) { stopStreams(true); status(`${r.name.slice(0, 40)}: ${why}`, true); wfMsg(`Couldn't connect (${why}), and no other receiver nearby would take us: pick one on the map.`); return; }
  status(`${r.name.slice(0, 30)} couldn't be reached (${why}): switching to ${n.name.slice(0, 40)}`, true);
  wfMsg(`Couldn't connect to ${r.name.slice(0, 40)} (greyed out for 24 h). Trying the nearest other receiver: ${n.name.slice(0, 50)}…`);
  listen(n, {hops});
}
async function audioLost(r, gen, why) {
  audio.stalled = false; audio.live = false; meter.target = -127;
  if (gen !== audio.gen || !st.rx || key(st.rx) !== key(r)) return;
  clearTimeout(rc.audioTimer);
  if (!(await serverUp())) {                              // our own server is down: wait for it, don't blame the receiver
    status('Local server not answering: reconnecting as soon as it is back…', true); wfMsg('Waiting for the local server…');
    rc.audioTimer = setTimeout(() => { if (gen === audio.gen && st.rx && key(st.rx) === key(r)) listen(r, {resume: true}); }, 3000);
    return;
  }
  if (rc.audioTries >= RC_SWITCH) {                       // this receiver keeps failing: move to the nearest other one
    rxMarkDown(r, why);
    const n = nextReceiver(r);
    if (n) {
      status(`${r.name.slice(0, 30)} keeps dropping (${why}): switching to ${n.name.slice(0, 40)}, ${Math.round(gc(r, n))} km away`, true);
      wfMsg(`Switching to the nearest other receiver: ${n.name.slice(0, 50)}…`);
      rc.audioTries = 0;
      listen(n, {resume: true});
      return;
    }
  }
  const d = RC_DELAY[Math.min(rc.audioTries++, RC_DELAY.length - 1)];
  status(`${why}: reconnecting in ${d} s…`, true);
  wfMsg(`${why}. Reconnecting in ${d} s…`);
  rc.audioTimer = setTimeout(() => { if (gen === audio.gen && st.rx && key(st.rx) === key(r)) listen(r, {resume: true}); }, d * 1000);
}
function wfLost(gen, why) {
  wf.stalled = false; wf.live = false;
  if (gen !== audio.gen || !audio.live) return;          // audio is reconnecting both, or we stopped
  const d = RC_DELAY[Math.min(rc.wfTries++, RC_DELAY.length - 1)], v = wf.view ? {cf: wf.view.start + wf.view.span / 2, zoom: wf.view.zoom} : null;
  wfMsg(`Waterfall ${why.toLowerCase()}: reconnecting in ${d} s…`);
  clearTimeout(rc.wfTimer);
  rc.wfTimer = setTimeout(() => { if (gen === audio.gen && audio.live) startWaterfall(gen, v); }, d * 1000);
}
// watchdog: a stream that stops delivering without closing counts as dropped
setInterval(() => {
  const now = performance.now();
  if (audio.live && audio.ctrl) {
    if (now - audio.lastData > 6000) { audio.stalled = true; audio.ctrl.abort(); }
    else if (now - audio.connectedAt > 20000) rc.audioTries = 0;      // healthy again: fresh budget
  }
  if (wf.live && wf.ctrl) {
    if (now - wf.lastData > 8000) { wf.stalled = true; wf.ctrl.abort(); }
    else if (now - wf.connectedAt > 20000) rc.wfTries = 0;
  }
}, 2000);
function schedule(chunks, len, sr) {
  const buf = audio.ac.createBuffer(1, len, sr), d = buf.getChannelData(0);
  let o = 0; for (const c of chunks) { d.set(c, o); o += c.length; }
  const now = audio.ac.currentTime;
  if (audio.t < now + 0.05) audio.t = now + 0.35;
  if (audio.t > now + 2.5) return;
  const s = audio.ac.createBufferSource(); s.buffer = buf; s.connect(audio.gain); s.connect(audio.an); s.start(audio.t); audio.t += buf.duration;
}
function stopStreams(clear = true) {
  if (audio.ctrl) audio.ctrl.abort(); audio.ctrl = null;
  if (wf.ctrl) wf.ctrl.abort(); wf.ctrl = null;
  audio.live = false; wf.live = false;
  if (clear) {
    audio.gen++; clearTimeout(rc.audioTimer); clearTimeout(rc.wfTimer);
    fetch('/api/listen/stop?sid=' + SID, {method: 'POST'});
    const prev = st.rx; st.rx = null; if (prev) restyle(key(prev));
    $('#power').classList.remove('on'); $('#power').textContent = '⏻ Off';
    $('#rxName').textContent = 'No receiver'; $('#rxSub').textContent = '—'; rxInfo(null); $('#kiwiLink').style.display = 'none'; freqInfoSoon(true);
    meter.target = -127; status('');
    wfMsg('Pick a receiver on the map and press ▶ Listen: its live waterfall appears here.');
  }
}
$('#power').onclick = () => { if (st.rx) stopStreams(true); else status('Pick a receiver on the map first', true); };
function applyVol() { if (audio.gain) audio.gain.gain.value = st.muted ? 0 : parseFloat($('#vol').value); }
$('#vol').oninput = applyVol;
$('#mute').onclick = () => { st.muted = !st.muted; $('#mute').classList.toggle('on', st.muted); applyVol(); };
async function pollStatus(gen) {
  while (gen === audio.gen) {
    try {
      const s = await (await fetch('/api/listen/status?sid=' + SID)).json();
      if (gen !== audio.gen) break;
      if (s.running && s.rssi != null) meter.target = s.rssi;
      if (!s.running) { meter.target = -127; break; }
    } catch (e) {}
    await sleep(250);
  }
}
// Audio scope drawn like a real green-phosphor CRT (an old station-monitor scope):
//  - one thin electron beam, no fill; it's bright where it moves slowly and dim on fast vertical swings,
//    with a soft halo (bloom) around a hot white-green core, and a little beam jitter;
//  - P31-style persistence: each frame fades the last one rather than wiping it;
//  - the reading is averaged like an analogue detector (quick attack, slow release) instead of raw FFT noise;
//  - the graticule is etched on the faceplate in front of the phosphor: dim, not glowing.
// The screen's curve, glass reflection and bezel are CSS on #scope.
function drawASpec() {
  const c = $('#aspec'), data = new Uint8Array(audio.an.frequencyBinCount);
  let lvl = null, pts = null;
  (function loop() {
    const d = fitCanvas(c), g = c.getContext('2d'), W = c.width, H = c.height;
    audio.an.getByteFrequencyData(data);
    const n = data.length / 2, sr = audio.ac ? audio.ac.sampleRate : 48000, top = 7 * d, bot = H - 11 * d;
    // detector: per-bin attack/release, then a gentle smoothing along the sweep (the beam's finite spot)
    if (!lvl || lvl.length !== n) lvl = new Float32Array(n);
    for (let i = 0; i < n; i++) { const v = data[i] / 255; lvl[i] += (v - lvl[i]) * (v > lvl[i] ? 0.55 : 0.16); }
    const P = Math.max(60, Math.min(420, Math.round(W / (2.2 * d))));
    if (!pts || pts.length !== P) pts = new Float32Array(P);
    for (let k = 0; k < P; k++) {
      const a = k / (P - 1) * (n - 1), i0 = Math.floor(a), f = a - i0;
      let v = lvl[i0] * (1 - f) + lvl[Math.min(n - 1, i0 + 1)] * f;
      const lo = Math.max(0, i0 - 1), hi = Math.min(n - 1, i0 + 2);
      for (let q = lo; q <= hi; q++) v = Math.max(v * 0.985, lvl[q] * 0.92);
      pts[k] = v;
    }
    for (let k = 1; k < P - 1; k++) pts[k] = pts[k] * 0.6 + (pts[k - 1] + pts[k + 1]) * 0.2;
    // persistence
    g.globalCompositeOperation = 'source-over';
    g.fillStyle = 'rgba(3,11,6,0.30)'; g.fillRect(0, 0, W, H);
    // beam: halo pass then core pass, brightness falls with segment length (beam speed)
    const xs = k => k / (P - 1) * W, ys = k => bot - pts[k] * (bot - top) + (Math.random() - 0.5) * 0.6 * d;
    g.globalCompositeOperation = 'lighter'; g.lineCap = 'round';
    const pass = (width, rgb, alpha, blur) => {
      g.lineWidth = width; g.shadowBlur = blur; g.shadowColor = `rgba(${rgb},${alpha})`;
      let px = xs(0), py = ys(0);
      for (let k = 1; k < P; k++) {
        const x = xs(k), y = ys(k), len = Math.hypot(x - px, y - py) / d;
        g.strokeStyle = `rgba(${rgb},${(alpha * Math.min(1, 2.4 / Math.max(1, len * 0.55))).toFixed(3)})`;
        g.beginPath(); g.moveTo(px, py); g.lineTo(x, y); g.stroke(); px = x; py = y;
      }
    };
    pass(3.2 * d, '60,255,120', 0.16, 10 * d);         // bloom
    pass(1.1 * d, '205,255,215', 0.85, 3 * d);         // hot core
    g.shadowBlur = 0; g.globalCompositeOperation = 'source-over';
    // faceplate graticule: etched, unlit, drawn fresh each frame so it never smears
    g.strokeStyle = 'rgba(150,175,160,0.16)'; g.lineWidth = d;
    g.beginPath();
    for (let k = 1; k < 10; k++) { const x = Math.round(k * W / 10) + .5; g.moveTo(x, top); g.lineTo(x, bot); }
    for (let k = 0; k <= 4; k++) { const y = Math.round(top + k * (bot - top) / 4) + .5; g.moveTo(0, y); g.lineTo(W, y); }
    g.stroke();
    g.strokeStyle = 'rgba(150,175,160,0.24)'; g.beginPath();
    const yc = Math.round((top + bot) / 2) + .5, xc = Math.round(W / 2) + .5;
    for (let k = 1; k < 50; k++) { const x = Math.round(k * W / 50) + .5; g.moveTo(x, yc - 2 * d); g.lineTo(x, yc + 2 * d); }
    for (let k = 1; k < 20; k++) { const y = Math.round(top + k * (bot - top) / 20) + .5; g.moveTo(xc - 2 * d, y); g.lineTo(xc + 2 * d, y); }
    g.stroke();
    // printed legends, in the faceplate's grey, not phosphor
    g.fillStyle = 'rgba(170,190,178,0.55)'; g.font = `600 ${8 * d}px ui-monospace,Consolas,monospace`;
    g.textBaseline = 'top'; g.textAlign = 'left'; g.fillText('AF', 5 * d, 2 * d);
    g.textAlign = 'right'; g.fillText('dB', W - 5 * d, 2 * d);
    const kmax = sr / 4000; g.textBaseline = 'bottom'; g.textAlign = 'center'; g.font = `${7.5 * d}px ui-monospace,Consolas,monospace`;
    for (let k = 1; k < kmax; k++) g.fillText(k + 'k', k / kmax * W, H - 1 * d);
    requestAnimationFrame(loop);
  })();
}

