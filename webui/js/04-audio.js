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
      stopStreams(true); status('No answer from receiver', true); wfMsg('No answer from this receiver: try another one.'); } return; }
  clearTimeout(giveUp);
  if (!res.ok) {
    let msg = 'receiver refused'; try { msg = (await res.json()).error; } catch (e) {}
    if (gen === audio.gen) {
      if (opts.resume) return audioLost(r, gen, msg);
      stopStreams(true); status(msg, true); wfMsg(msg + ' Try another receiver.'); }
    return;
  }
  const sr = parseInt(res.headers.get('X-Sample-Rate')), ch = parseInt(res.headers.get('X-Channels')) || 1;
  audio.live = true; audio.lastData = audio.connectedAt = performance.now();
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
function nextReceiver(r) {
  const now = Date.now();
  return RX.filter(x => key(x) !== key(r) && canListen(x) && !(rc.failed.get(key(x)) > now) && !(x.health && x.health.bad))
           .sort((a, b) => gc(r, a) + rxPenalty(a) - gc(r, b) - rxPenalty(b))[0];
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
    rc.failed.set(key(r), Date.now() + 10 * 60000);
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
function drawASpec() {
  const c = $('#aspec'); fitCanvas(c); const g = c.getContext('2d'), data = new Uint8Array(audio.an.frequencyBinCount);
  (function loop() {
    audio.an.getByteFrequencyData(data);
    g.fillStyle = '#0a0d10'; g.fillRect(0, 0, c.width, c.height);
    const n = data.length / 2, w = c.width / n;              // show 0..sr/4 (where speech is)
    for (let i = 0; i < n; i++) { const h = data[i] / 255 * c.height;
      g.fillStyle = `hsl(${150 - data[i] / 2},70%,${32 + data[i] / 10}%)`; g.fillRect(i * w, c.height - h, Math.max(1, w), h); }
    g.fillStyle = '#7b8a96'; g.font = '18px system-ui'; g.fillText('AUDIO', 8, 22);
    requestAnimationFrame(loop);
  })();
}

