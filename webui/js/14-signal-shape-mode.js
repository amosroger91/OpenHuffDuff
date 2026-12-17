// ================================================================ signal shape -> mode
// Looks at the waterfall around a frequency (average of the recent rows, and how much each bin varies)
// and returns the mode it most likely is, the frequency to put the dial on, and why.
function classify(fk) {
  const v = wf.view; if (!v || !wf.avg || wf.rows.length < 5) return {mode: null, why: 'no waterfall yet'};
  const n = wf.avg.length, bin = v.span / n, idx = f => Math.round((f - v.start) / bin);
  const sorted = Array.from(wf.avg).sort((a, b) => a - b), noise = sorted[Math.floor(n * 0.3)];
  const w = Math.min(n, Math.round(6 / bin)), c = idx(fk);
  if (c < 0 || c >= n) return {mode: null, why: 'frequency outside the waterfall'};
  const a0 = Math.max(0, c - w), a1 = Math.min(n - 1, c + w), sig = [];
  for (let i = a0; i <= a1; i++) sig.push(wf.avg[i] - noise);
  const thr = 6;
  // occupied region: contiguous bins above threshold (small gaps bridged) nearest the dial
  let best = null, cur = null, gap = 0; const gapMax = Math.max(1, Math.round(0.4 / bin));
  for (let i = 0; i < sig.length; i++) {
    if (sig[i] > thr) { if (!cur) cur = {a: i, b: i, e: 0}; cur.b = i; cur.e += 10 ** (sig[i] / 10); gap = 0; }
    else if (cur && ++gap > gapMax) { if (!best || cur.e > best.e) best = cur; cur = null; gap = 0; }
  }
  if (cur && (!best || cur.e > best.e)) best = cur;
  if (!best) return {mode: null, why: 'no signal here'};
  const kf = i => v.start + (a0 + i) * bin;
  const lo = kf(best.a) - bin / 2, hi = kf(best.b) + bin / 2, width = hi - lo;
  let p = best.a; for (let i = best.a; i <= best.b; i++) if (sig[i] > sig[p]) p = i;
  const pf = kf(p), inner = sig.slice(best.a, best.b + 1).sort((x, y) => x - y), med = inner[Math.floor(inner.length / 2)];
  const carrier = sig[p] - med > 8 && width > 1.2;
  // keying: how much the peak bin varies row to row (CW turns on and off)
  const pr = wf.rows.slice(-30).map(r => r[Math.min(r.length - 1, a0 + p)] - 255), pm = pr.reduce((x, y) => x + y, 0) / pr.length;
  const varDb = Math.sqrt(pr.reduce((x, y) => x + (y - pm) ** 2, 0) / pr.length);
  const ham = (bm.data && bm.data.allocations || []).some(al => al.service === 'amateur' && pf >= al.lo && pf <= al.hi);
  const coarse = bin > 0.15;
  if (width > 8 && !carrier) return {mode: 'nbfm', f: (lo + hi) / 2, why: `wide (${width.toFixed(1)} kHz) with no carrier: FM`};
  if (carrier && pf - lo > 1 && hi - pf > 1) return {mode: width < 6 ? 'amn' : 'am', f: pf, why: `carrier with sidebands on both sides (${width.toFixed(1)} kHz): AM`};
  if (width < 0.5 && !coarse) {
    if (varDb > 6) return {mode: 'cw', f: pf, why: `narrow (${Math.round(width * 1000)} Hz) and keyed on/off: Morse`};
    return {mode: 'am', f: pf, why: `steady unmodulated carrier (${Math.round(width * 1000)} Hz wide)`};
  }
  if (width <= 4) {
    const usb = !(ham && pf < 10000) || (bm.data && bm.data.channels || []).some(ch => /USB|FT8|FT4|WSPR|JS8|PSK|DSC|FAX/i.test(ch.mode) && Math.abs(ch.khz - pf) < 3);
    return usb ? {mode: 'usb', f: Math.round((lo - 0.25) * 10) / 10, why: `one-sided, ${width.toFixed(1)} kHz, no carrier: SSB (upper, the convention here)`}
               : {mode: 'lsb', f: Math.round((hi + 0.25) * 10) / 10, why: `one-sided, ${width.toFixed(1)} kHz, no carrier: SSB (lower, the ham convention below 10 MHz)`};
  }
  return {mode: 'am', f: pf, why: `${width.toFixed(1)} kHz wide signal`};
}
function applyClassify(fk, opts = {}) {
  const r = classify(fk);
  if (!r.mode) { if (!opts.quiet) status('Auto mode: ' + r.why, true); return r; }
  if (r.mode !== st.mode) setMode(r.mode, {scan: opts.scan, step: opts.step});
  if (Math.abs(r.f - st.freq) > 0.02) setFreq(r.f, {scan: opts.scan, step: opts.step});
  status(`Auto mode: ${r.mode.toUpperCase()} · ${r.why}`);
  return r;
}
$('#autoMode').onclick = () => applyClassify(st.freq);

