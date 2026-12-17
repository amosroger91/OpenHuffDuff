// ================================================================ bookmarks
function bms() { try { return JSON.parse(localStorage.getItem('bookmarks') || '[]'); } catch (e) { return []; } }
const bmSave = l => { localStorage.setItem('bookmarks', JSON.stringify(l)); bmRefresh(); paintBands(); };
function bmHere() { return bms().find(b => Math.abs(b.f - st.freq) < 0.05); }
function bmAdd() {
  const l = bms(), here = bmHere();
  if (here) { const i = l.findIndex(b => b === here || (b.f === here.f && b.mode === here.mode)); bmFocus(i); return; }
  const on = fiData && fiData.on_now && fiData.on_now[0], ch = fiData && fiData.band && (fiData.band.channels || [])[0];
  const label = on ? on.station : ch ? `${ch.operator}` : '';
  l.push({f: st.freq, mode: st.mode, label, rx: st.rx ? key(st.rx) : null, t: Date.now()});
  l.sort((a, b) => a.f - b.f); bmSave(l);
  bmFocus(l.findIndex(b => b.f === st.freq));
}
function bmFocus(i) { setTimeout(() => { const inp = document.querySelector(`#bmList input[data-i="${i}"]`); if (inp) { inp.scrollIntoView({block: 'nearest'}); inp.focus(); inp.select(); } }, 30); }
function bmRefresh() {
  const l = bms(), here = bmHere();
  $('#bmBtn').textContent = here ? '★' : '☆'; $('#bmBtn').classList.toggle('on', !!here);
  $('#bmBtn').title = here ? `Bookmarked: ${here.label || 'no label'} (click to edit)` : 'Bookmark this frequency (b)';
  $('#bmN').textContent = l.length;
  $('#bmList').innerHTML = l.length ? l.map((b, i) => `<div class="c"><button class="tbtn" data-go="${i}" title="Tune here">▶</button>
     <span class="lcdsm" style="min-width:74px;text-align:left">${b.f.toFixed(2)}</span><span class="hint" style="width:34px">${b.mode.toUpperCase()}</span>
     <input data-i="${i}" value="${esc(b.label || '')}" placeholder="label"><button class="ghost" data-del="${i}" title="Delete" style="padding:2px 6px">✕</button></div>`).join('')
    : '<p class="hint" style="margin:0">Press ☆ under the frequency (or b) to bookmark it. Give it a label here.</p>';
}
$('#bmList').addEventListener('click', e => {
  const t = e.target;
  if (t.dataset.go != null) { const b = bms()[+t.dataset.go]; scanStop(); setMode(b.mode); setFreq(b.f); }
  if (t.dataset.del != null) { const l = bms(); l.splice(+t.dataset.del, 1); bmSave(l); }
});
$('#bmList').addEventListener('change', e => { if (e.target.dataset.i != null) { const l = bms(); l[+e.target.dataset.i].label = e.target.value; localStorage.setItem('bookmarks', JSON.stringify(l)); bmRefresh(); paintBands(); } });
$('#bmBtn').onclick = bmAdd;
bmRefresh();
document.addEventListener('keydown', e => {
  if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
  if (e.key === 'b') bmAdd();
  else if (e.key === ']') $('#nextF').click();
  else if (e.key === '[') $('#prevF').click();
  else if (e.key === ' ') { e.preventDefault(); tsPause(!ts.paused); }
});

