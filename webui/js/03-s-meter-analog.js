// ================================================================ S-meter (analog)
const meter = {target: -127, val: -127, peak: -127, peakT: 0};
function drawMeter() {
  const c = $('#meter'), g = c.getContext('2d'), W = c.width, H = c.height;
  meter.val += (meter.target - meter.val) * (meter.target > meter.val ? 0.35 : 0.08);
  if (meter.val > meter.peak || performance.now() - meter.peakT > 1500) { meter.peak = meter.val; meter.peakT = performance.now(); }
  g.clearRect(0, 0, W, H);
  // face
  const grd = g.createLinearGradient(0, 0, 0, H); grd.addColorStop(0, '#f3e6c4'); grd.addColorStop(1, '#d9c79c');
  g.fillStyle = grd; g.beginPath(); g.roundRect(4, 4, W - 8, H - 8, 10); g.fill();
  const cx = W / 2, cy = H * 1.55, R = H * 1.32;
  // dBm -> angle: S0 (-127) .. S9 (-73) .. S9+60 (-13)
  const ang = dbm => { const f = Math.max(0, Math.min(1, (dbm + 127) / 114)); return -0.62 + f * 1.24; };
  g.lineWidth = 3; g.strokeStyle = '#2b2b2b'; g.beginPath(); g.arc(cx, cy, R, -Math.PI / 2 - 0.62, -Math.PI / 2 + ang(-73)); g.stroke();
  g.strokeStyle = '#c4291c'; g.beginPath(); g.arc(cx, cy, R, -Math.PI / 2 + ang(-73), -Math.PI / 2 + 0.62); g.stroke();
  g.font = '600 17px system-ui'; g.textAlign = 'center';
  const ticks = [[1, -121], [3, -109], [5, -97], [7, -85], [9, -73], ['+20', -53], ['+40', -33], ['+60', -13]];
  for (const [lab, db] of ticks) {
    const a = ang(db) - Math.PI / 2, x1 = cx + Math.cos(a) * R, y1 = cy + Math.sin(a) * R;
    const x2 = cx + Math.cos(a) * (R - 12), y2 = cy + Math.sin(a) * (R - 12);
    g.strokeStyle = db > -73 ? '#c4291c' : '#2b2b2b'; g.lineWidth = 2; g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke();
    g.fillStyle = db > -73 ? '#c4291c' : '#2b2b2b';
    g.fillText(lab, cx + Math.cos(a) * (R + 18), cy + Math.sin(a) * (R + 18) + 6);
  }
  g.font = '700 13px system-ui'; g.fillStyle = '#5a4a2a'; g.textAlign = 'left'; g.fillText('SIGNAL', 18, H - 16);
  // peak marker + needle
  const pa = ang(meter.peak) - Math.PI / 2;
  g.strokeStyle = 'rgba(196,41,28,.5)'; g.lineWidth = 2; g.beginPath();
  g.moveTo(cx + Math.cos(pa) * (R - 2), cy + Math.sin(pa) * (R - 2)); g.lineTo(cx + Math.cos(pa) * (R - 16), cy + Math.sin(pa) * (R - 16)); g.stroke();
  const a = ang(meter.val) - Math.PI / 2;
  g.strokeStyle = '#151515'; g.lineWidth = 3; g.beginPath(); g.moveTo(cx + Math.cos(a) * (R * 0.45), cy + Math.sin(a) * (R * 0.45));
  g.lineTo(cx + Math.cos(a) * (R + 4), cy + Math.sin(a) * (R + 4)); g.stroke();
  // digital readout
  g.font = '600 15px ' + getComputedStyle(document.body).getPropertyValue('--mono'); g.fillStyle = '#3b3020'; g.textAlign = 'right';
  const s = 9 + (meter.target + 73) / 6;
  g.fillText(audio.live ? `${s <= 9 ? 'S' + Math.max(0, Math.round(s)) : 'S9+' + Math.round(meter.target + 73)}  ${Math.round(meter.target)} dBm` : 'OFF', W - 18, H - 16);
  requestAnimationFrame(drawMeter);
}

