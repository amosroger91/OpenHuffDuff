// ================================================================ time shift: the last 5 minutes
// Audio and waterfall frames are kept in a sample-indexed buffer; playback reads from a cursor, which
// follows the live edge unless you pause or rewind.
const TS_MAX = 300;
const ts = {sr: 0, chunks: [], total: 0, cur: 0, paused: false, live: true, wfFrames: [], drawnIdx: 0, srcs: []};
function tsReset(sr) { Object.assign(ts, {sr, chunks: [], total: 0, cur: 0, paused: false, live: true, wfFrames: [], drawnIdx: 0}); tsUi(); }
const tsOldest = () => ts.chunks.length ? ts.chunks[0].i : ts.total;
function tsPush(f, sr) {
  if (ts.sr !== sr) { tsReset(sr); }
  ts.chunks.push({i: ts.total, f}); ts.total += f.length;
  const keep = ts.total - TS_MAX * sr;
  while (ts.chunks.length && ts.chunks[0].i + ts.chunks[0].f.length < keep) ts.chunks.shift();
  while (ts.wfFrames.length && ts.wfFrames[0].i < keep) ts.wfFrames.shift();
  if (ts.cur < tsOldest()) {                    // the buffer has moved past where you are
    ts.cur = tsOldest();
    if (ts.paused) {                            // paused for over 5 minutes: play from the oldest audio kept
      ts.paused = false; audio.ac && audio.ac.resume();
      status('Paused for more than 5 minutes: playing from the oldest audio kept (press LIVE to catch up)');
      tsRedrawWf();
    }
  }
  if (ts.live && !ts.paused) tsPump();
}
function tsRead(from, n) {
  const out = new Float32Array(n); let got = 0, lo = 0, hi = ts.chunks.length - 1;
  while (lo < hi) { const m = (lo + hi + 1) >> 1; if (ts.chunks[m].i <= from) lo = m; else hi = m - 1; }
  for (let k = lo; k < ts.chunks.length && got < n; k++) {
    const c = ts.chunks[k], s0 = from + got - c.i; if (s0 < 0 || s0 >= c.f.length) continue;
    const take = Math.min(c.f.length - s0, n - got); out.set(c.f.subarray(s0, s0 + take), got); got += take;
  }
  return out.subarray(0, got);
}
function tsFlush() { for (const s of ts.srcs) try { s.stop(); } catch (e) {} ts.srcs = []; if (audio.ac) audio.t = 0; }
function tsPump() {
  if (!audio.ac || ts.paused || !ts.sr) return;
  const now = audio.ac.currentTime;
  if (audio.t < now + 0.05) audio.t = now + (ts.live ? 0.3 : 0.1);
  if (ts.live && ts.total - ts.cur > ts.sr * 2.5) ts.cur = ts.total - Math.round(ts.sr * 0.3);   // drifted: catch up
  while (audio.t < now + 0.6 && ts.cur < ts.total) {
    const f = tsRead(ts.cur, Math.min(Math.round(ts.sr * 0.1), ts.total - ts.cur));
    if (!f.length) { ts.cur = Math.max(ts.cur + 1, tsOldest()); break; }
    const buf = audio.ac.createBuffer(1, f.length, ts.sr); buf.getChannelData(0).set(f);
    const s = audio.ac.createBufferSource(); s.buffer = buf; s.connect(audio.gain); s.connect(audio.an); s.start(audio.t);
    ts.srcs.push(s); s.onended = () => { const k = ts.srcs.indexOf(s); if (k >= 0) ts.srcs.splice(k, 1); };
    audio.t += buf.duration; ts.cur += f.length;
  }
  if (!ts.live) tsDrawWf();
}
setInterval(() => { tsPump(); tsUi(); }, 100);
function tsDrawWf() {                           // behind live: draw the frames up to where the audio is
  for (const fr of ts.wfFrames) if (fr.i > ts.drawnIdx && fr.i <= ts.cur) { drawFrame(fr.xb, fr.z, fr.data); ts.drawnIdx = fr.i; }
}
function tsRedrawWf() {                         // after a jump: repaint the waterfall as it was at the cursor
  const upto = ts.live ? ts.total : ts.cur, fr = ts.wfFrames.filter(x => x.i <= upto).slice(-WFC.height);
  wf.view = null; WFG.fillStyle = '#000'; WFG.fillRect(0, 0, WFC.width, WFC.height);
  for (const x of fr) drawFrame(x.xb, x.z, x.data);
  ts.drawnIdx = fr.length ? fr[fr.length - 1].i : upto;
}
function tsSeek(idx) {
  if (!ts.sr) return;
  idx = Math.max(tsOldest(), Math.min(ts.total, Math.round(idx)));
  tsFlush();
  if (ts.total - idx < ts.sr * 0.5) { ts.live = true; ts.cur = ts.total - Math.round(ts.sr * 0.3); }
  else { ts.live = false; ts.cur = idx; }
  tsRedrawWf(); tsPump(); tsUi();
}
function tsPause(p) {
  if (!audio.ac || !ts.sr) return;
  ts.paused = p;
  if (p) { ts.live = false; audio.ac.suspend(); } else { audio.ac.resume(); tsPump(); }
  tsUi();
}
const fmtT = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
function tsUi() {
  const behind = ts.sr ? (ts.total - ts.cur) / ts.sr : 0, buffered = ts.sr ? (ts.total - tsOldest()) / ts.sr : 0;
  const isLive = ts.live && !ts.paused;
  $('#tsTime').textContent = ts.paused ? `❚❚ −${fmtT(behind)}` : isLive ? 'LIVE' : `−${fmtT(behind)}`;
  $('#tsTime').title = `${fmtT(buffered)} of audio kept (up to 5:00)`;
  $('#tsPlay').textContent = ts.paused ? '▶' : '⏸';
  $('#tsLive').classList.toggle('on', isLive);
  const sc = $('#tsScrub'); sc.min = -Math.max(1, Math.ceil(buffered));
  const span = Math.max(1, Math.ceil(buffered)); $('#tsMin').textContent = '−' + fmtT(span); $('#tsMid').textContent = '−' + fmtT(span / 2);
  if (!sc.matches(':active')) sc.value = isLive ? 0 : -behind;
}
$('#tsPlay').onclick = () => tsPause(!ts.paused);
$('#tsBack').onclick = () => { if (ts.paused) tsPause(false); tsSeek(ts.cur - 10 * ts.sr); };
$('#tsFwd').onclick = () => tsSeek(ts.cur + 10 * ts.sr);
$('#tsLive').onclick = () => { if (ts.paused) tsPause(false); tsSeek(ts.total); };
$('#tsScrub').oninput = e => { if (ts.paused) tsPause(false); tsSeek(ts.total + parseFloat(e.target.value) * ts.sr); };

