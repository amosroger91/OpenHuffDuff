// ================================================================ next / previous / scan
function wfSignals() {          // signal centres on the current waterfall view
  const v = wf.view; if (!v || !wf.avg) return [];
  const n = wf.avg.length, bin = v.span / n, sorted = Array.from(wf.avg).sort((a, b) => a - b), noise = sorted[Math.floor(n * 0.3)];
  const out = []; let cur = null;
  const minGap = Math.max(1, Math.round(1.5 / bin));
  for (let i = 0; i < n; i++) {
    const s = wf.avg[i] - noise;
    if (s > 8) { if (!cur || i - cur.b > minGap) { if (cur) out.push(cur); cur = {a: i, b: i, p: i}; } cur.b = i; if (wf.avg[i] > wf.avg[cur.p]) cur.p = i; }
  }
  if (cur) out.push(cur);
  return out.map(g => Math.round((v.start + g.p * bin) * 100) / 100);
}
function scanList() {
  const src = $('#scanSrc').value;
  if (src === 'bm') return bms().map(b => b.f);
  if (src === 'known') {
    const d = bm.data; if (!d) return [];
    return [...new Set([...(d.stations || []).filter(o => o.on_air).map(o => o.khz), ...(d.channels || []).map(c => c.khz)])];
  }
  return wfSignals();
}
function stepList(dir, opts = {}) {
  const L_ = [...new Set(scanList())].sort((a, b) => a - b);
  if (!L_.length) { status($('#scanSrc').value === 'sig' ? 'No signals on the waterfall view' : 'Nothing in the list to step through', true); return null; }
  // signals: step from the last signal stepped to (the dial sits beside an SSB signal, not on it)
  const sig = $('#scanSrc').value === 'sig', cur = sig && stepRef != null ? stepRef : st.freq, gap = sig ? 1.5 : 0.15;
  let f = dir > 0 ? L_.find(x => x > cur + gap) : [...L_].reverse().find(x => x < cur - gap);
  if (f == null) f = dir > 0 ? L_[0] : L_[L_.length - 1];              // wrap around
  const b = bms().find(x => Math.abs(x.f - f) < 0.01);
  if (b && b.mode && $('#scanSrc').value === 'bm') setMode(b.mode, {scan: opts.scan});
  else { const ch = bm.data && (bm.data.channels || []).find(c => Math.abs(c.khz - f) < 0.01); const m = ch && modeFor(ch.mode, ch.khz); if (m) setMode(m, {scan: opts.scan}); }
  setFreq(f, {scan: opts.scan, step: true}); stepRef = f;
  if ($('#scanSrc').value === 'sig' || !(b && b.mode)) setTimeout(() => applyClassify(f, {scan: opts.scan, step: true, quiet: true}), 1600);
  return f;
}
$('#nextF').onclick = () => { scanStop(); stepList(1); };
$('#prevF').onclick = () => { scanStop(); stepList(-1); };
var scan = {on: false, timer: null}, stepRef = null;
setInterval(() => { if (map.hasLayer(pskLayer)) pskLayer._load(); }, 5 * 60000);   // the server refreshes PSK data in the background
function scanStop(why) {
  if (!scan.on) return; scan.on = false; clearTimeout(scan.timer);
  $('#scanBtn').classList.remove('on'); $('#scanBtn').textContent = 'Scan';
  if (why) status('Scan stopped: ' + why);
}
function scanStep() {
  if (!scan.on) return;
  const f = stepList(1, {scan: true}); if (f == null) { scanStop(); return; }
  const dwell = parseInt($('#scanDwell').value) * 1000;
  $('#scanBtn').textContent = 'Scan ■';
  // known lists may hold stations that are off the air: skip quickly if nothing shows up
  scan.timer = setTimeout(() => {
    if (!scan.on) return;
    const r = classify(st.freq);
    if (!r.mode && $('#scanSrc').value !== 'sig') { scanStep(); return; }
    scan.timer = setTimeout(scanStep, Math.max(0, dwell - 2500));
  }, 2500);
}
$('#scanBtn').onclick = () => {
  if (scan.on) { scanStop('stopped'); return; }
  if (!st.rx) { status('Listen to a receiver first', true); return; }
  scan.on = true; $('#scanBtn').classList.add('on'); scanStep();
};

