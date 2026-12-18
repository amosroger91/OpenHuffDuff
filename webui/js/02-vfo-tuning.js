// ================================================================ VFO / tuning
function renderVFO() {
  const hz = Math.round(st.freq * 1000), s = String(hz).padStart(8, ' ');   // up to 32,000,000 Hz
  let h = '', lead = true;
  for (let i = 0; i < 8; i++) {
    const p = 7 - i;                         // power of ten in Hz
    const ch = s[i] === ' ' ? '0' : s[i];
    if (s[i] !== ' ' && s[i] !== '0') lead = false;
    if (p < 6) lead = lead && p >= 6;        // digits below 1 MHz are never "leading"
    h += `<span class="dc"><b class="arr up" data-p="${p}" title="Up ${p >= 3 ? 10 ** (p - 3) + ' kHz' : 10 ** p + ' Hz'}">▲</b>`
       + `<span class="d${lead && p >= 6 ? ' lead' : ''}" data-p="${p}">${ch}</span>`
       + `<b class="arr dn" data-p="${p}" title="Down ${p >= 3 ? 10 ** (p - 3) + ' kHz' : 10 ** p + ' Hz'}">▼</b></span>`;
    if (p === 6 || p === 3) h += '<span class="sep">.</span>';
  }
  $('#vfo').innerHTML = h;
  $('#modeLcd').textContent = st.mode.toUpperCase();
  $('#stepLcd').textContent = 'step ' + ($('#step').selectedOptions[0]?.textContent || '');
  $('#runFreq').textContent = st.freq.toFixed(2);
  if (st.rx) $('#kiwiLink').href = `http://${st.rx.host}:${st.rx.port}/?f=${st.freq.toFixed(2)}${st.mode}`;
}
let tuneTimer = null;
function setFreq(f, opts = {}) {
  f = Math.max(0.01, Math.min(maxF(), Math.round(f * 1000) / 1000));
  st.freq = f;
  renderVFO(); drawOverlay(); refreshMarkersSoon(); freqInfoSoon(); wsprFollow();
  if (!opts.scan && typeof scan !== 'undefined' && scan.on) scanStop('you tuned');
  if (!opts.step && typeof stepRef !== 'undefined') stepRef = null;
  if (typeof bmRefresh === 'function') bmRefresh();
  if (curJob && Math.abs(f - curJob.freq) > 0.05) cancelJob(`you tuned away from ${curJob.freq.toFixed(2)} kHz`);
  if (st.rx && audio.live) { clearTimeout(tuneTimer); tuneTimer = setTimeout(sendTune, 60); }
  if (!opts.noRecenter) keepInView();
  if (typeof saveTuned === 'function') saveTuned();     // so a reload comes back here
}
function setMode(m, opts = {}) {
  st.mode = m; st.step = MODE_STEP[m]; $('#step').value = String(st.step);
  document.querySelectorAll('#modeKeys .key').forEach(k => k.classList.toggle('on', k.dataset.m === m));
  setFreq(st.freq, opts);
}
async function sendTune() {
  try { await fetch('/api/radio/tune?sid=' + SID, {method: 'POST', body: JSON.stringify({freq: rxFreq(), mode: st.mode})}); } catch (e) {}
}
for (const m of Object.keys(MODES)) {
  const b = document.createElement('button'); b.className = 'key'; b.dataset.m = m; b.textContent = m === 'amn' ? 'AM-N' : m.toUpperCase();
  b.onclick = () => setMode(m); $('#modeKeys').appendChild(b);
}
$('#step').onchange = e => { st.step = parseFloat(e.target.value); renderVFO(); };
// band menu
{
  const sel = $('#band'); sel.innerHTML = '<option value="">—</option>';
  BANDS.forEach(([g, items], gi) => { const og = document.createElement('optgroup'); og.label = g;
    items.forEach(([n, lo, hi], i) => { const o = document.createElement('option'); o.value = gi + ':' + i;
      o.textContent = lo === hi ? `${n}  (${lo} kHz)` : `${n}  (${lo}–${hi})`; og.appendChild(o); });
    sel.appendChild(og); });
  // a second copy sits on the waterfall's band strip ("jump to band"); both work the same
  const wb = document.createElement('select'); wb.id = 'wfBand'; wb.title = 'Jump to a band';
  wb.innerHTML = sel.innerHTML.replace('<option value="">—</option>', '<option value="">Jump to band ▾</option>');
  $('#wfwrap').appendChild(wb);
  const placeWb = () => { const b = $('#bands'); wb.style.top = (b.offsetTop + (b.offsetHeight - wb.offsetHeight) / 2) + 'px'; };
  placeWb(); new ResizeObserver(placeWb).observe($('#wfwrap'));
  new MutationObserver(() => setTimeout(placeWb, 80)).observe($('#radio'), {attributes: true, attributeFilter: ['class']});
  wb.onchange = () => { if (!wb.value) return; sel.value = wb.value; sel.onchange(); wb.value = ''; wb.blur(); };
  sel.onchange = () => {
    if (!sel.value) return;
    const [gi, i] = sel.value.split(':').map(Number), [, lo, hi, mode] = BANDS[gi][1][i];
    setMode(mode);
    const c = (lo + hi) / 2, bw = Math.max(hi - lo, 20) * 1.15;
    setFreq(lo === hi ? lo : c, {noRecenter: true});
    wfSet(c, Math.max(0, Math.min(14, Math.floor(Math.log2(maxF() / bw)))));
    sel.blur();
  };
}
// digit scrolling / clicking
$('#vfo').addEventListener('wheel', e => {
  e.preventDefault();
  const d = e.target.closest('.d'); const p = d ? +d.dataset.p : Math.round(Math.log10(st.step * 1000));
  setFreq(st.freq + (e.deltaY < 0 ? 1 : -1) * 10 ** p / 1000);
}, {passive: false});
// ▲ / ▼ over each digit: click to step that digit, hold to keep stepping
{
  let rep = null;
  const stop = () => { clearTimeout(rep); rep = null; };
  $('#vfo').addEventListener('pointerdown', e => {
    const a = e.target.closest('.arr'); if (!a) return;
    e.preventDefault(); e.stopPropagation();
    const d = (a.classList.contains('up') ? 1 : -1) * 10 ** +a.dataset.p / 1000;
    const go = (wait) => { setFreq(st.freq + d); rep = setTimeout(() => go(70), wait); };
    stop(); go(400);
  });
  ['pointerup', 'pointerleave', 'pointercancel', 'blur'].forEach(ev => (ev === 'blur' ? window : $('#vfo')).addEventListener(ev, stop));
}
$('#vfo').addEventListener('click', e => {
  if (e.target.closest('.arr')) return;
  const inp = $('#vfoInput'); $('#vfo').style.display = 'none'; inp.style.display = 'block'; inp.value = st.freq.toFixed(3); inp.focus(); inp.select();
});
function closeVfoInput(apply) {
  const inp = $('#vfoInput');
  if (apply) {
    const m = inp.value.trim().toLowerCase().match(/^([\d.,]+)\s*(mhz|khz|hz|m|k)?$/);
    if (m) { let v = parseFloat(m[1].replace(',', '.')), u = m[2] || (v < 32 ? 'mhz' : 'khz');
      v = u[0] === 'm' ? v * 1000 : u === 'hz' ? v / 1000 : v; if (v > 0) setFreq(v); }
  }
  inp.style.display = 'none'; $('#vfo').style.display = '';
}
$('#vfoInput').addEventListener('keydown', e => { if (e.key === 'Enter') closeVfoInput(true); if (e.key === 'Escape') closeVfoInput(false); });
$('#vfoInput').addEventListener('blur', () => closeVfoInput(true));
document.addEventListener('keydown', e => {
  if (e.target.matches('input,select,textarea')) return;
  if (e.key === 'ArrowRight' || e.key === 'ArrowUp') { setFreq(st.freq + st.step * (e.key === 'ArrowUp' ? 10 : 1)); e.preventDefault(); }
  else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') { setFreq(st.freq - st.step * (e.key === 'ArrowDown' ? 10 : 1)); e.preventDefault(); }
  else if (e.key === '+' || e.key === '=') zoomBy(1);
  else if (e.key === '-') zoomBy(-1);
});

