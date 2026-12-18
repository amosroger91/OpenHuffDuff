// ================================================================ waterfall
const wf = {ctrl: null, live: false, view: null, req: {cf: 10000, zoom: 6}, avg: null, floor: -120, lut: null, rows: []};
const WFC = $('#wf'), WFG = WFC.getContext('2d');
const tmp = document.createElement('canvas'); tmp.width = WFC.width; tmp.height = WFC.height;
wf.lut = (() => {   // colour map
  const stops = [[0, [0, 0, 16]], [.18, [0, 0, 110]], [.36, [0, 80, 210]], [.52, [0, 190, 210]], [.66, [110, 235, 90]],
                 [.8, [255, 215, 30]], [.92, [255, 85, 30]], [1, [255, 255, 255]]];
  const lut = new Uint8ClampedArray(256 * 3);
  for (let i = 0; i < 256; i++) { const x = i / 255; let k = 0; while (stops[k + 1][0] < x) k++;
    const [x0, c0] = stops[k], [x1, c1] = stops[k + 1], t = (x - x0) / (x1 - x0);
    for (let j = 0; j < 3; j++) lut[i * 3 + j] = c0[j] + (c1[j] - c0[j]) * t; }
  return lut; })();
function wfMsg(m) { const e = $('#wfMsg'); e.textContent = m || ''; e.style.display = m ? '' : 'none'; }
function curView() {
  if (wf.view) return wf.view;
  const span = maxF() / 2 ** wf.req.zoom; let start = wf.req.cf - span / 2;
  start = Math.max(0, Math.min(maxF() - span, start)); return {start, span, zoom: wf.req.zoom};
}
const f2x = f => { const v = curView(); return (f - v.start) / v.span; };          // 0..1
const x2f = x => { const v = curView(); return v.start + x * v.span; };

async function startWaterfall(gen, keep) {
  if (wf.ctrl) wf.ctrl.abort();
  const ctl = wf.ctrl = new AbortController(); wf.view = null; wf.avg = null;
  const zoom = wf.req.zoom = keep ? keep.zoom : Math.max(wf.req.zoom, 3);
  const cf = wf.req.cf = keep ? keep.cf : st.freq;
  let res;
  try { res = await fetch(`/api/waterfall?sid=${SID}&cf=${cf.toFixed(3)}&zoom=${zoom}`, {signal: ctl.signal}); }
  catch (e) { if (gen === audio.gen && wf.ctrl === ctl && !ctl.signal.aborted) wfLost(gen, 'No answer'); return; }
  if (!res.ok) { let m = 'not available'; try { m = (await res.json()).error; } catch (e) {}
    if (gen === audio.gen && wf.ctrl === ctl) wfLost(gen, 'not available (' + String(m).replace(/\.$/, '') + ')'); return; }   // keep trying: a slot often frees up
  wf.live = true; wf.lastData = wf.connectedAt = performance.now(); wfMsg('');
  const reader = res.body.getReader();
  let buf = new Uint8Array(0);
  try {
    while (true) {
      const {value, done} = await reader.read();
      if (done || gen !== audio.gen) break;
      wf.lastData = performance.now();
      const c = new Uint8Array(buf.length + value.length); c.set(buf); c.set(value, buf.length); buf = c;
      let off = 0;
      while (buf.length - off >= 12) {
        const dv = new DataView(buf.buffer, buf.byteOffset + off, 12);
        const n = dv.getUint32(0, true), xb = dv.getUint32(4, true), z = dv.getUint32(8, true);
        if (buf.length - off < 12 + n) break;
        onFrame(xb, z, buf.subarray(off + 12, off + 12 + n)); off += 12 + n;
      }
      buf = buf.slice(off);
    }
  } catch (e) {}
  if (gen === audio.gen && wf.ctrl === ctl) wfLost(gen, wf.stalled ? 'Stalled' : 'Dropped');
}
function onFrame(xb, z, data) {
  ts.wfFrames.push({i: ts.total, xb, z, data: data.slice()});
  wf.rows.push(data.slice()); if (wf.rows.length > 60) wf.rows.shift();
  if (ts.live && !ts.paused) drawFrame(xb, z, data);
}
function drawFrame(xb, z, data) {
  const mf = maxF(), span = mf / 2 ** z, start = xb * mf / (1024 * 2 ** 14);
  const v = {start, span, zoom: z}, old = wf.view;
  if (!old || Math.abs(old.start - start) > 1e-6 || old.zoom !== z) {
    if (old) remap(old, v); else { WFG.fillStyle = '#000'; WFG.fillRect(0, 0, WFC.width, WFC.height); }
    wf.view = v; wf.avg = null; wf.hist = []; drawScale(); drawOverlay(); updateZoomTxt();
  }
  const n = data.length, db = new Float32Array(n);
  for (let i = 0; i < n; i++) db[i] = data[i] - 255;
  // auto floor: low percentile, smoothed
  const s = Array.from(db).sort((a, b) => a - b), p = s[Math.floor(n * 0.2)];
  wf.floor = wf.floor * 0.9 + p * 0.1;
  const lo = wf.floor + parseFloat($('#wfFloor').value) - 2, range = parseFloat($('#wfRange').value);
  // scroll down 1 px and draw the new line at the top
  WFG.drawImage(WFC, 0, 0, WFC.width, WFC.height - 1, 0, 1, WFC.width, WFC.height - 1);
  const row = WFG.createImageData(WFC.width, 1), d = row.data;
  for (let x = 0; x < WFC.width; x++) {
    const v = db[Math.min(n - 1, Math.floor(x * n / WFC.width))];
    const k = Math.max(0, Math.min(255, Math.round((v - lo) / range * 255))) * 3;
    d[x * 4] = wf.lut[k]; d[x * 4 + 1] = wf.lut[k + 1]; d[x * 4 + 2] = wf.lut[k + 2]; d[x * 4 + 3] = 255;
  }
  WFG.putImageData(row, 0, 0);
  if (!wf.avg || wf.avg.length !== n) wf.avg = db; else for (let i = 0; i < n; i++) wf.avg[i] = wf.avg[i] * 0.6 + db[i] * 0.4;
  if (!wf.hist || (wf.hist[0] && wf.hist[0].length !== n)) wf.hist = [];
  wf.hist.unshift(Float32Array.from(wf.avg)); if (wf.hist.length > SPEC_DEPTH) wf.hist.length = SPEC_DEPTH;
  drawSpectrum(lo, range);
}
function remap(old, nv) {         // keep the history aligned when panning/zooming
  const tg = tmp.getContext('2d'); tg.clearRect(0, 0, tmp.width, tmp.height); tg.drawImage(WFC, 0, 0);
  WFG.fillStyle = '#000'; WFG.fillRect(0, 0, WFC.width, WFC.height);
  const x = (old.start - nv.start) / nv.span * WFC.width, w = old.span / nv.span * WFC.width;
  WFG.drawImage(tmp, 0, 0, tmp.width, tmp.height, x, 0, w, WFC.height);
  $('#wf').style.transform = $('#spectrum').style.transform = '';
}
function fitCanvas(c) { const r = c.getBoundingClientRect(), d = devicePixelRatio || 1;
  if (c.width !== Math.round(r.width * d) || c.height !== Math.round(r.height * d)) { c.width = Math.round(r.width * d); c.height = Math.round(r.height * d); } return d; }
// Spectrum scope, drawn like a 3D spectrum stream: the live trace in front and the last few seconds
// receding behind it (narrower, lower, fainter, bluer), each older trace hidden behind the newer ones.
const SPEC_DEPTH = 32;
function drawSpectrum(lo, range) {
  if ($('#radio').classList.contains('noScope')) return;
  const c = $('#spectrum'), d = fitCanvas(c), g = c.getContext('2d'), W = c.width, H = c.height;
  let bg = g.createLinearGradient(0, 0, 0, H); bg.addColorStop(0, '#020308'); bg.addColorStop(1, '#070b16');
  g.fillStyle = bg; g.fillRect(0, 0, W, H);
  if (!wf.avg) return;
  const top = lo + range + 10, bot = lo - 5, hist = wf.hist && wf.hist.length ? wf.hist : [wf.avg], n = hist[0].length;
  const front = H * 0.62, depthY = H * 0.5, vx = W / 2;            // front trace height, how far back the stream rises
  const lev = v => Math.max(0, Math.min(1, (v - bot) / (top - bot)));
  // perspective floor lines
  g.strokeStyle = 'rgba(90,120,200,.10)'; g.lineWidth = 1;
  for (let k = 0; k <= 4; k++) { const t = k / 4, y = H - 1 - t * depthY, sx = 1 - 0.3 * t;
    g.beginPath(); g.moveTo(vx - vx * sx, y); g.lineTo(vx + vx * sx, y); g.stroke(); }
  for (let k = 0; k <= 8; k++) { const x = k / 8 * W;
    g.beginPath(); g.moveTo(x, H); g.lineTo(vx + (x - vx) * 0.7, H - depthY); g.stroke(); }
  // oldest first, so newer traces cover older ones
  const step = Math.max(1, Math.floor(hist.length / 16));
  for (let a = Math.floor((hist.length - 1) / step) * step; a >= 0; a -= step) {
    const t = a / SPEC_DEPTH, sx = 1 - 0.3 * t, base = H - 1 - t * depthY, amp = front * (1 - 0.45 * t), row = hist[a];
    const cols = Math.ceil(W / (2 * d));
    g.beginPath(); g.moveTo(vx - vx * sx, base);
    for (let i = 0; i <= cols; i++) { const fx = i / cols, v = row[Math.min(n - 1, Math.floor(fx * n))];
      g.lineTo(vx + (fx * W - vx) * sx, base - lev(v) * amp); }
    g.lineTo(vx + vx * sx, base); g.closePath();
    if (a === 0) {
      const grd = g.createLinearGradient(0, base - amp, 0, base);
      grd.addColorStop(0, 'rgba(120,255,190,.55)'); grd.addColorStop(1, 'rgba(30,90,160,.25)');
      g.fillStyle = '#04060c'; g.fill(); g.fillStyle = grd; g.fill();
      g.strokeStyle = '#8affc6'; g.lineWidth = 1.4 * d; g.shadowColor = 'rgba(120,255,190,.8)'; g.shadowBlur = 6 * d; g.stroke(); g.shadowBlur = 0;
    } else {
      const f = 1 - t;                                              // 1 = recent, 0 = oldest
      g.fillStyle = `rgba(4,6,14,${0.55 + 0.35 * f})`; g.fill();
      const r = Math.round(60 + 90 * f * f), gg = Math.round(70 + 150 * f), b = 255;
      g.strokeStyle = `rgba(${r},${gg},${b},${0.15 + 0.55 * f})`; g.lineWidth = d; g.stroke();
    }
  }
  g.fillStyle = '#7b8a96'; g.font = `${10 * d}px system-ui`; g.fillText(`${Math.round(top)} dBm`, 4 * d, 11 * d); g.fillText(`${Math.round(bot)}`, 4 * d, H - 3 * d);
}
function niceStep(span) { const raw = span / 9, p = 10 ** Math.floor(Math.log10(raw)); for (const m of [1, 2, 5, 10]) if (m * p >= raw) return m * p; }
function drawScale() {
  const c = $('#scale'), d = fitCanvas(c), g = c.getContext('2d'), W = c.width, H = c.height, v = curView();
  g.fillStyle = '#0c1116'; g.fillRect(0, 0, W, H);
  const step = niceStep(v.span), minor = step / 5;
  g.strokeStyle = '#4b5862'; g.fillStyle = '#b8c4ce'; g.font = `${10.5 * d}px ${getComputedStyle(document.body).getPropertyValue('--mono')}`; g.textAlign = 'center';
  for (let f = Math.ceil(v.start / minor) * minor; f <= v.start + v.span; f += minor) {
    const x = (f - v.start) / v.span * W, major = Math.abs(f / step - Math.round(f / step)) < 1e-6;
    g.beginPath(); g.moveTo(x, 0); g.lineTo(x, major ? 7 * d : 3 * d); g.stroke();
    if (major) g.fillText(step >= 1000 ? (f / 1000).toFixed(step >= 1000 ? 0 : 1) + ' MHz' : step >= 1 ? f.toFixed(0) : f.toFixed(step >= 0.1 ? 1 : 2), x, H - 4 * d);
  }
  drawBands();
}
function drawOverlay() {
  const [lo, hi] = MODES[st.mode], W = $('#wfwrap').clientWidth;
  const x0 = f2x(rxFreq() + lo / 1000) * W, x1 = f2x(rxFreq() + hi / 1000) * W, xc = f2x(st.freq) * W;
  const pb = $('#pb'), ln = $('#pbLine'), show = !!st.rx;
  pb.style.display = ln.style.display = show ? 'block' : 'none';
  pb.style.left = Math.min(x0, x1) + 'px'; pb.style.width = Math.max(2, Math.abs(x1 - x0)) + 'px'; ln.style.left = xc + 'px';
}
function updateZoomTxt() { const v = curView(); $('#zoomTxt').textContent = v.span >= 1000 ? (v.span / 1000).toFixed(v.span >= 10000 ? 0 : 1) + ' MHz' : v.span.toFixed(v.span >= 100 ? 0 : 1) + ' kHz'; }
async function wfSet(cf, zoom) {
  zoom = Math.max(0, Math.min(14, zoom));
  const span = maxF() / 2 ** zoom; cf = Math.max(span / 2, Math.min(maxF() - span / 2, cf));
  wf.req = {cf, zoom};
  if (!wf.live) { wf.view = null; drawScale(); drawOverlay(); updateZoomTxt(); return; }
  try { await fetch('/api/radio/wf?sid=' + SID, {method: 'POST', body: JSON.stringify({cf, zoom})}); } catch (e) {}
}
function zoomBy(dz, atF) {
  const v = curView(), z = v.zoom + dz; if (z < 0 || z > 14) return;
  const f = atF ?? st.freq, frac = (f - v.start) / v.span, span = maxF() / 2 ** z;
  wfSet(f - frac * span + span / 2, z);
}
function keepInView() {
  const v = curView(); if (!st.rx) { wf.req.cf = st.freq; drawScale(); drawOverlay(); updateZoomTxt(); return; }
  if (st.freq < v.start + v.span * 0.04 || st.freq > v.start + v.span * 0.96) wfSet(st.freq, v.zoom);
}
$('#zoomIn').onclick = () => zoomBy(1);
$('#zoomOut').onclick = () => zoomBy(-1);
$('#wfCenter').onclick = () => { if (audio.live && !wf.live) { rc.wfTries = 0; startWaterfall(audio.gen, {cf: st.freq, zoom: curView().zoom}); } else wfSet(st.freq, curView().zoom); };
// Scope and Waterfall keys (LED on = shown): each can be hidden on its own; with both hidden the whole
// strip (scale and band labels too) folds away and the map gets the room. Kept across reloads.
{
  const R = $('#radio');
  const show = {scope: localStorage.getItem('showScope') !== '0', wf: localStorage.getItem('showWf') !== '0'};
  const apply = () => {
    R.classList.toggle('noScope', !show.scope); R.classList.toggle('noWf', !show.wf);
    R.classList.toggle('collapsed', !show.scope && !show.wf);
    $('#scopeBtn').classList.toggle('on', show.scope); $('#wfBtn').classList.toggle('on', show.wf);
    setTimeout(() => { try { map.invalidateSize(); drawScale(); drawOverlay(); } catch (e) {} window.dispatchEvent(new Event('resize')); }, 60);
  };
  $('#scopeBtn').onclick = () => { show.scope = !show.scope; localStorage.setItem('showScope', show.scope ? '1' : '0'); apply(); };
  $('#wfBtn').onclick = () => { show.wf = !show.wf; localStorage.setItem('showWf', show.wf ? '1' : '0'); apply(); };
  apply();
}
// mouse: click = tune, drag = pan, wheel = zoom (shift+wheel = tune)
{
  const area = $('#wfwrap'); let drag = null;
  const fracX = e => (e.clientX - area.getBoundingClientRect().left) / area.clientWidth;
  area.addEventListener('mousedown', e => { if (e.target.closest('.wfctl,#collapse')) return; drag = {x: e.clientX, v: curView(), moved: false}; });
  window.addEventListener('mousemove', e => {
    const r = area.getBoundingClientRect(), h = $('#hoverF');
    if (e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom && !e.target.closest('.wfctl')) {
      h.style.display = 'block'; h.style.left = (e.clientX - r.left) + 'px'; h.textContent = x2f(fracX(e)).toFixed(2) + ' kHz';
      if (e.target.id === 'bands') { const hit = bandHit(e.clientX - r.left); if (hit) h.textContent = hit.text; }
    } else h.style.display = 'none';
    if (!drag) return;
    const dx = e.clientX - drag.x; if (Math.abs(dx) > 3) drag.moved = true;
    if (drag.moved) { $('#wf').style.transform = $('#spectrum').style.transform = `translateX(${dx}px)`; }
  });
  window.addEventListener('mouseup', e => {
    if (!drag) return; const d = drag; drag = null;
    if (d.moved) { const df = -(e.clientX - d.x) / area.clientWidth * d.v.span; wfSet(d.v.start + d.v.span / 2 + df, d.v.zoom);
      if (!wf.live) $('#wf').style.transform = $('#spectrum').style.transform = ''; }
    else if (e.target.closest('#wfwrap') && !e.target.closest('.wfctl,#collapse')) {
      const f = x2f(fracX(e)), sn = st.mode === 'cw' ? 0.01 : st.mode === 'usb' || st.mode === 'lsb' ? 0.1 : st.step;
      const hit = e.target.id === 'bands' ? bandHit(e.clientX - area.getBoundingClientRect().left) : null;
      if (hit && hit.khz != null) { if (hit.mode) setMode(hit.mode); setFreq(hit.khz, {noRecenter: true}); }
      else setFreq(Math.round(f / sn) * sn, {noRecenter: true});
    }
  });
  area.addEventListener('wheel', e => {
    if (e.target.closest('.wfctl')) return; e.preventDefault();
    if (e.shiftKey) { setFreq(st.freq + (e.deltaY < 0 ? 1 : -1) * st.step); return; }
    zoomBy(e.deltaY < 0 ? 1 : -1, x2f(fracX(e)));
  }, {passive: false});
  window.addEventListener('resize', () => { drawScale(); drawOverlay(); });
}

