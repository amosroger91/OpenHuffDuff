// ================================================================ S-meter (analog, drawn like a backlit panel meter)
const meter = {target: -127, val: -127, peak: -127, peakT: 0, vel: 0};
let meterFace = null;                                  // static face, redrawn only when the canvas size changes
const M_ANG = 0.66;                                    // half the needle sweep, radians
const mAng = dbm => { const f = Math.max(0, Math.min(1, (dbm + 127) / 114)); return -M_ANG + f * 2 * M_ANG; };   // S0 -127 .. S9 -73 .. S9+60 -13
function meterGeom(W, H) {
  const pad = 14, fx = pad, fy = pad, fw = W - 2 * pad, fh = H - 2 * pad;
  return {pad, fx, fy, fw, fh, cx: W / 2, cy: fy + fh * 1.62, R: fh * 1.38};
}
function drawMeterFace(W, H) {
  const cv = document.createElement('canvas'); cv.width = W; cv.height = H;
  const g = cv.getContext('2d'), G = meterGeom(W, H), {fx, fy, fw, fh, cx, cy, R} = G;
  // bezel: dark case, chrome ring, screws
  let gr = g.createLinearGradient(0, 0, 0, H); gr.addColorStop(0, '#2c3035'); gr.addColorStop(1, '#121417');
  g.fillStyle = gr; g.beginPath(); g.roundRect(0, 0, W, H, 14); g.fill();
  gr = g.createLinearGradient(0, fy - 6, 0, fy + fh + 6); gr.addColorStop(0, '#c9ced3'); gr.addColorStop(.5, '#6d737a'); gr.addColorStop(1, '#d9dde1');
  g.fillStyle = gr; g.beginPath(); g.roundRect(fx - 5, fy - 5, fw + 10, fh + 10, 9); g.fill();
  for (const [x, y] of [[7, 7], [W - 7, 7], [7, H - 7], [W - 7, H - 7]]) {
    gr = g.createRadialGradient(x - 1.5, y - 1.5, .5, x, y, 4.5); gr.addColorStop(0, '#e6e9ec'); gr.addColorStop(1, '#5a6067');
    g.fillStyle = gr; g.beginPath(); g.arc(x, y, 4.5, 0, 7); g.fill();
    g.strokeStyle = '#3a3f45'; g.lineWidth = 1.2; g.beginPath(); g.moveTo(x - 3, y + 1.5); g.lineTo(x + 3, y - 1.5); g.stroke();
  }
  // face: warm backlight, brighter in the middle, vignette at the edges
  g.save(); g.beginPath(); g.roundRect(fx, fy, fw, fh, 6); g.clip();
  gr = g.createRadialGradient(cx, fy + fh * .55, 10, cx, fy + fh * .55, fw * .7);
  gr.addColorStop(0, '#fff3cf'); gr.addColorStop(.55, '#f1dca6'); gr.addColorStop(1, '#c9a96a');
  g.fillStyle = gr; g.fillRect(fx, fy, fw, fh);
  const P = (a, r) => [cx + Math.sin(a) * r, cy - Math.cos(a) * r];
  const arc = (r, a0, a1, w, col) => { g.strokeStyle = col; g.lineWidth = w; g.beginPath(); g.arc(cx, cy, r, a0 - Math.PI / 2, a1 - Math.PI / 2); g.stroke(); };
  // scale arcs: black to S9, red band above
  arc(R, -M_ANG, mAng(-73), 2, '#2a2218');
  arc(R, mAng(-73), M_ANG, 2, '#b5241a');
  arc(R - 3, mAng(-73), M_ANG, 5, 'rgba(181,36,26,.85)');
  // minor ticks every S-unit / 10 dB, major with labels
  g.textAlign = 'center'; g.textBaseline = 'middle';
  for (let s = 0; s <= 9; s++) {
    const a = mAng(-127 + s * 6), big = s % 2 === 1 || s === 9;
    const [x1, y1] = P(a, R), [x2, y2] = P(a, R - (big ? 13 : 7));
    g.strokeStyle = '#2a2218'; g.lineWidth = big ? 2 : 1.2; g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke();
    if (big) { const [tx, ty] = P(a, R + 16); g.fillStyle = '#2a2218'; g.font = '600 18px Georgia, "Times New Roman", serif'; g.fillText(String(s), tx, ty); }
  }
  for (let d = 10; d <= 60; d += 10) {
    const a = mAng(-73 + d), big = d % 20 === 0;
    const [x1, y1] = P(a, R), [x2, y2] = P(a, R - (big ? 13 : 7));
    g.strokeStyle = '#b5241a'; g.lineWidth = big ? 2 : 1.2; g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke();
    if (big) { const [tx, ty] = P(a, R + 16); g.fillStyle = '#b5241a'; g.font = '600 16px Georgia, "Times New Roman", serif'; g.fillText('+' + d, tx, ty); }
  }
  // second, inner dBm scale
  arc(R - 30, -M_ANG, M_ANG, 1, 'rgba(42,34,24,.55)');
  g.font = '11px Georgia, serif'; g.fillStyle = 'rgba(42,34,24,.7)';
  for (const d of [-120, -100, -80, -60, -40, -20]) {
    const a = mAng(d), [x1, y1] = P(a, R - 30), [x2, y2] = P(a, R - 35), [tx, ty] = P(a, R - 44);
    g.strokeStyle = 'rgba(42,34,24,.6)'; g.lineWidth = 1; g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke();
    g.fillText(String(d), tx, ty);
  }
  // legends
  g.font = 'italic 600 15px Georgia, serif'; g.fillStyle = '#2a2218'; g.fillText('S', cx - fw * .36, fy + fh * .34);
  g.fillStyle = '#b5241a'; g.fillText('dB', cx + fw * .37, fy + fh * .34);
  g.font = '9px Georgia, serif'; g.fillStyle = 'rgba(42,34,24,.65)'; g.fillText('dBm', cx, fy + fh * .57);
  g.font = '600 9px system-ui'; g.fillStyle = 'rgba(42,34,24,.55)'; g.textAlign = 'left';
  g.fillText('OPENHUFFDUFF', fx + 10, fy + fh - 11);
  g.restore();
  return cv;
}
function drawMeter() {
  const c = $('#meter'), g = c.getContext('2d'), W = c.width, H = c.height;
  if (!meterFace || meterFace.width !== W || meterFace.height !== H) meterFace = drawMeterFace(W, H);
  // needle as a damped spring: quick rise, a little overshoot, slower fall
  const tgt = audio.live ? meter.target : -135;
  meter.vel = meter.vel * 0.72 + (tgt - meter.val) * (tgt > meter.val ? 0.16 : 0.05);
  meter.val += meter.vel;
  if (meter.val > meter.peak || performance.now() - meter.peakT > 1500) { meter.peak = meter.val; meter.peakT = performance.now(); }
  g.clearRect(0, 0, W, H); g.drawImage(meterFace, 0, 0);
  const {fx, fy, fw, fh, cx, cy, R} = meterGeom(W, H);
  g.save(); g.beginPath(); g.roundRect(fx, fy, fw, fh, 6); g.clip();
  const P = (a, r) => [cx + Math.sin(a) * r, cy - Math.cos(a) * r];
  // peak-hold tick
  if (audio.live) { const pa = mAng(meter.peak), [a1, b1] = P(pa, R - 1), [a2, b2] = P(pa, R - 14);
    g.strokeStyle = 'rgba(181,36,26,.55)'; g.lineWidth = 2; g.beginPath(); g.moveTo(a1, b1); g.lineTo(a2, b2); g.stroke(); }
  // needle with a soft shadow on the face
  const a = Math.max(-M_ANG - .04, Math.min(M_ANG + .04, mAng(meter.val) + (meter.val < -127 ? (meter.val + 127) / 114 * 2 * M_ANG : 0)));
  const [nx, ny] = P(a, R + 6), [bx, by] = P(a, fh * .28 + (cy - fy - fh));
  g.lineCap = 'round';
  g.strokeStyle = 'rgba(60,40,10,.28)'; g.lineWidth = 3.5; g.beginPath(); g.moveTo(bx + 4, by + 5); g.lineTo(nx + 4, ny + 5); g.stroke();
  g.strokeStyle = '#141210'; g.lineWidth = 2.4; g.beginPath(); g.moveTo(bx, by); g.lineTo(nx, ny); g.stroke();
  g.strokeStyle = '#b5241a'; g.lineWidth = 2.4; g.beginPath(); g.moveTo(P(a, R - 18)[0], P(a, R - 18)[1]); g.lineTo(nx, ny); g.stroke();
  // pivot cover along the bottom edge
  let gr = g.createLinearGradient(0, fy + fh - 26, 0, fy + fh);
  gr.addColorStop(0, '#3a3e44'); gr.addColorStop(1, '#16181b');
  g.fillStyle = gr; g.beginPath(); g.ellipse(cx, fy + fh + 6, fw * .2, 30, 0, Math.PI, 0); g.fill();
  // digital readout on the pivot cover
  g.font = '600 13px ' + getComputedStyle(document.body).getPropertyValue('--mono'); g.textAlign = 'center'; g.textBaseline = 'alphabetic';
  const s = 9 + (meter.target + 73) / 6;
  g.fillStyle = audio.live ? '#ffb547' : '#6b5a3a';
  g.fillText(audio.live ? `${s <= 9 ? 'S' + Math.max(0, Math.round(s)) : 'S9+' + Math.round(meter.target + 73)} ${Math.round(meter.target)} dBm` : 'OFF', cx, fy + fh - 6);
  // glass: a diagonal highlight and darker top edge
  gr = g.createLinearGradient(fx, fy, fx + fw * .6, fy + fh);
  gr.addColorStop(0, 'rgba(255,255,255,.28)'); gr.addColorStop(.35, 'rgba(255,255,255,.06)'); gr.addColorStop(.36, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(fx, fy, fw, fh);
  gr = g.createLinearGradient(0, fy, 0, fy + 18); gr.addColorStop(0, 'rgba(0,0,0,.35)'); gr.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = gr; g.fillRect(fx, fy, fw, 18);
  g.restore();
  drawBars();
  requestAnimationFrame(drawMeter);
}

// ---------------------------------------------------------------- SNR and AF bar meters, LED segments
const bars = {snr: 0, snrPk: 0, snrT: 0, af: -60, afPk: -60, afT: 0, buf: null};
function drawBars() {
  const c = $('#bars'); if (!c) return;
  const d = fitCanvas(c), g = c.getContext('2d'), W = c.width, H = c.height, now = performance.now();
  // SNR: the S-meter's dBm against the noise floor the waterfall tracks
  const snr = audio.live && wf.floor != null ? Math.max(0, Math.min(60, meter.target - wf.floor)) : 0;
  bars.snr += (snr - bars.snr) * 0.2;
  // AF: RMS of the audio actually playing, dBFS
  let af = -60;
  if (audio.live && audio.an) {
    if (!bars.buf || bars.buf.length !== audio.an.fftSize) bars.buf = new Float32Array(audio.an.fftSize);
    audio.an.getFloatTimeDomainData(bars.buf);
    let e = 0; for (const v of bars.buf) e += v * v;
    af = Math.max(-60, 20 * Math.log10(Math.sqrt(e / bars.buf.length) + 1e-9));
  }
  bars.af += (af - bars.af) * (af > bars.af ? 0.5 : 0.12);
  if (bars.snr > bars.snrPk || now - bars.snrT > 1500) { bars.snrPk = bars.snr; bars.snrT = now; }
  if (bars.af > bars.afPk || now - bars.afT > 1500) { bars.afPk = bars.af; bars.afT = now; }
  let gr = g.createLinearGradient(0, 0, 0, H); gr.addColorStop(0, '#0b0e11'); gr.addColorStop(1, '#06080a');
  g.fillStyle = gr; g.beginPath(); g.roundRect(0, 0, W, H, 6 * d); g.fill();
  g.strokeStyle = '#000'; g.lineWidth = 2; g.stroke();
  const mono = getComputedStyle(document.body).getPropertyValue('--mono');
  const row = (y, label, frac, pk, txt, ticks) => {
    const x0 = 34 * d, x1 = W - 50 * d, N = 24, sw = (x1 - x0) / N, lit = Math.round(frac * N), pkI = Math.min(N - 1, Math.round(pk * N));
    g.font = `700 ${10 * d}px ${mono}`; g.fillStyle = '#c9b48a'; g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillText(label, 7 * d, y);
    for (let i = 0; i < N; i++) {
      const col = i < N * 0.6 ? [93, 255, 157] : i < N * 0.85 ? [255, 181, 71] : [255, 80, 80];
      const on = i < lit || (i === pkI && pk > 0.02);
      g.fillStyle = on ? `rgb(${col})` : `rgba(${col},.10)`;
      if (on) { g.shadowColor = `rgba(${col},.7)`; g.shadowBlur = 4 * d; }
      g.fillRect(x0 + i * sw + d, y - 5 * d, sw - 2 * d, 10 * d); g.shadowBlur = 0;
    }
    g.font = `${7.5 * d}px ${mono}`; g.fillStyle = 'rgba(201,180,138,.55)'; g.textAlign = 'center';
    for (const [f, t] of ticks) g.fillText(t, x0 + f * (x1 - x0), y + 10 * d);
    g.font = `600 ${10 * d}px ${mono}`; g.fillStyle = audio.live ? '#ffb547' : '#5a4a2a'; g.textAlign = 'right'; g.fillText(txt, W - 7 * d, y);
  };
  row(H * 0.27, 'SNR', bars.snr / 60, bars.snrPk / 60, audio.live ? `${Math.round(bars.snr)} dB` : '--', [[0, '0'], [1 / 3, '20'], [2 / 3, '40'], [1, '60']]);
  row(H * 0.76, 'AF', (bars.af + 60) / 60, (bars.afPk + 60) / 60, audio.live ? `${Math.round(bars.af)} dB` : '--', []);
}
// ---------------------------------------------------------------- receiver facts under the meters
function rxInfo(r) {
  const el = $('#rxInfo'); if (!el) return;
  clearInterval(rxInfo.t);
  if (!r) { el.innerHTML = ''; return; }
  const ant = (r.antenna || '').replace(/\s+/g, ' ').trim();
  const draw = () => {
    const t = new Date(Date.now() + r.lon / 15 * 3600e3);                    // local mean time from longitude
    const hh = String(t.getUTCHours()).padStart(2, '0') + ':' + String(t.getUTCMinutes()).padStart(2, '0');
    const day = t.getUTCHours() >= 6 && t.getUTCHours() < 18;
    const cells = [
      ['Antenna', ant ? esc(ant.slice(0, 60)) : '<span class="dim">not listed</span>'],
      ['Users', `${r.users ?? '?'} / ${r.users_max ?? '?'}`],
      ['GPS', r.fixes_min ? `<span class="ok">● ${r.fixes_min} fixes/min</span>` : '<span class="dim">no GPS timing</span>'],
      ['Local', `${hh} <span class="dim">${day ? '☀ day' : '☾ night'} (approx.)</span>`],
    ];
    el.innerHTML = cells.map(([k, v]) => `<div class="k">${k}</div><div class="v" title="${k === 'Antenna' ? esc(ant) : ''}">${v}</div>`).join('');
  };
  draw(); rxInfo.t = setInterval(draw, 30000);
}
