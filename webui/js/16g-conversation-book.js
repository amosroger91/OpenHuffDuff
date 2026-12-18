// ================================================================ the conversation book
// Transcript opens a second book: everything said on a channel, written out line by line, each speaker in
// their own ink. Speakers are told apart by signal strength (and voice pitch), and named by the callsign
// they give as their own; otherwise Person 1, 2... (conversation.py). Pages turn like the log book's.
const cv = {open: false, busy: false, id: null, list: [], pf: null, key: '', last: null};
const cvWrap = document.createElement('div'); cvWrap.id = 'cvWrap';
cvWrap.innerHTML = `<div id="cvBar" class="book">
    <div class="pageHead">
      <div class="pageTitle">Conversations<small>what was said, by speaker</small></div>
      <select id="cvSel" title="Which conversation"></select>
      <button class="ink" id="cvNow" title="The conversation on the frequency you are tuned to">On my frequency</button>
      <button class="ink" id="cvCopy" title="Copy this whole conversation to the clipboard as text">Copy to clipboard</button>
      <button class="ink warn" id="cvReset" title="Clear every saved conversation (asks first; a backup is kept)">Reset transcript</button>
      <span style="flex:1"></span>
      <span id="cvPageNo"></span>
      <button class="ink x" id="cvClose" title="Close the book (Esc)">✕</button></div>
    <div id="cvConfirm" class="lbConfirmBox"></div>
  </div>
  <div id="cvStage" class="closed"><div id="cvFlip"></div>
    <button class="lbTurn prev" title="Previous page (←)">‹</button><button class="lbTurn next" title="Next page (→)">›</button></div>`;
document.body.appendChild(cvWrap);
const INKS = ['#24367a', '#8a1c1c', '#1d6b3a', '#6a2a7a', '#7a4a12', '#0d5f6f', '#4b4b4b'];
const cvInk = i => i == null ? '#7a7a8c' : INKS[i % INKS.length];
const cvFmt = t => new Date(t * 1000).toISOString().slice(11, 16);
const cvDay = t => new Date(t * 1000).toLocaleDateString('en-GB', {timeZone: 'UTC', day: 'numeric', month: 'short', year: 'numeric'});

async function cvList() {
  const d = await fetch('/api/conversations').then(r => r.json()).catch(() => null);
  cv.list = (d && d.sessions) || [];
  $('#cvSel').innerHTML = cv.list.length ? cv.list.map(s => `<option value="${esc(s.id)}">${(+s.freq).toFixed(1)} kHz ${esc((s.mode || '').toUpperCase())} · ${cvDay(s.start)} ${cvFmt(s.start)}–${cvFmt(s.end)} UTC · ${s.n} line${s.n === 1 ? '' : 's'}${s.calls.length ? ' · ' + esc(s.calls.slice(0, 3).join(' ')) : ''}</option>`).join('')
    : '<option value="">nothing heard yet</option>';
}
function cvForFreq() {
  const near = cv.list.filter(s => Math.abs(s.freq - st.freq) <= 1.5);
  return (near[0] || cv.list[0] || {}).id || null;
}
function cvGeom() {
  const bar = $('#cvBar').offsetHeight || 56;
  const W = innerWidth - 56 - 100, H = innerHeight - 34 - 14 - bar;
  return {pw: Math.max(300, Math.floor(W / 2)), ph: Math.max(320, Math.floor(H))};
}
// lay the lines onto pages by measuring them in a hidden page of the same size
function cvPaginate(blocks, g) {
  const probe = document.createElement('div');
  probe.className = 'lbPage paper'; probe.style.cssText = `position:fixed;left:-9999px;top:0;width:${g.pw}px;height:${g.ph}px;visibility:hidden`;
  probe.innerHTML = '<div class="pgIn"><div class="pgHead"><span>x</span></div><div class="cvBody"></div></div>';
  document.body.appendChild(probe);
  const body = probe.querySelector('.cvBody'), limit = g.ph - 44 - 44;         // header above, page number below
  const pages = [[]];
  for (const b of blocks) {
    body.insertAdjacentHTML('beforeend', b);
    if (body.offsetHeight > limit - 28 && pages[pages.length - 1].length) { pages.push([]); body.innerHTML = b; }
    pages[pages.length - 1].push(b);
  }
  probe.remove();
  return pages;
}
async function cvLoad(rebuild) {
  if (!cv.id) cv.id = cvForFreq();
  $('#cvSel').value = cv.id || '';
  const d = cv.id ? await fetch('/api/conversation?id=' + encodeURIComponent(cv.id)).then(r => r.json()).catch(() => null) : null;
  const g = cvGeom();
  const el = html => { const t = document.createElement('div'); t.innerHTML = html.trim(); return t.firstChild; };
  cv.data = d && !d.error ? d : null;
  const blocks = [];
  let title = 'Nothing heard yet';
  if (d && !d.error) {
    title = `${(+d.freq).toFixed(1)} kHz ${(d.mode || '').toUpperCase()} · ${cvDay(d.start)}`;
    blocks.push(`<div class="cvNote">${d.people.length ? 'On the air:' : ''}</div>`);
    blocks.push(`<ul class="cvPeople">${d.people.map(p => `<li><b style="color:${cvInk(p.id)}">${esc(p.name)}</b> <span class="dim">· ${p.lines} line${p.lines === 1 ? '' : 's'} · ${p.rssi != null ? 'signal ' + p.rssi + ' dBm' : 'signal —'}${p.voice ? ' · voice recognised' : p.f0 ? ' · voice ~' + p.f0 + ' Hz' : ''}${p.call ? ` · named ${p.named_at ? 'at ' + cvFmt(p.named_at) + ' ' : ''}(${esc(p.named)}); earlier lines too` : ' · no callsign yet'}</span></li>`).join('')}</ul>`);
    if (!d.has_strength) blocks.push('<div class="cvNote">These lines were saved before signal strength was recorded, so speakers can\'t be told apart.</div>');
    blocks.push('<div class="cvNote">&nbsp;</div>');
    for (const l of d.lines) blocks.push(`<p class="cvLine" style="color:${cvInk(l.speaker)}"><span class="tm">${cvFmt(l.t)}</span><span class="who">${esc(l.who)}:</span>${esc(l.text)}${l.original && l.original !== l.text ? ` <span class="orig">(${esc(l.lang || '')}: ${esc(l.original)})</span>` : ''}</p>`);
  } else blocks.push(`<div class="cvNote">Nothing has been said on a channel you listened to yet. Speech is written down here as it's heard, by speaker.</div>`);
  const pages = [el(`<div class="lbPage lbCoverF" data-density="hard"><div class="coverFront"><div class="coverFrame">
      <div class="coverTitle">ON THE<br>AIR</div><div class="coverRule"></div>
      <div class="coverSub">conversations heard</div><div class="coverNo">VOL. II</div></div></div></div>`)];
  const chunks = cvPaginate(blocks, g);
  if (chunks.length % 2) chunks.push(null);
  chunks.forEach((c, i) => pages.push(el(`<div class="lbPage paper ${i % 2 ? 'pR' : 'pL'}"><div class="pgIn"><div class="pgHead"><span>${esc(title)}</span><span>${i === 0 && d && d.rx ? 'via ' + esc(d.rx) : ''}</span></div><div class="cvBody">${c ? c.join('') : ''}</div></div>${c ? `<div class="pgNo">— ${i + 1} —</div>` : ''}</div>`)));
  pages.push(el(`<div class="lbPage lbCoverB" data-density="hard"><div class="coverBackOut"></div></div>`));
  const key = g.pw + 'x' + g.ph;
  const atEnd = cv.pf && cv.pf.getCurrentPageIndex() >= cv.pages - 3;
  if (rebuild || !cv.pf || cv.key !== key) {
    if (cv.pf) { try { cv.pf.destroy(); } catch (x) {} }
    $('#cvStage').querySelectorAll('#cvFlip, .stf__parent').forEach(x => x.remove());
    const host = document.createElement('div'); host.id = 'cvFlip'; $('#cvStage').prepend(host);
    cv.key = key;
    cv.pf = new St.PageFlip(host, {width: g.pw, height: g.ph, size: 'fixed', showCover: true, usePortrait: false, autoSize: true,
      drawShadow: true, maxShadowOpacity: 0.55, flippingTime: 950, disableFlipByClick: true, mobileScrollSupport: false});
    cv.pf.on('flip', e => { cvPageNo(); $('#cvStage').classList.toggle('closed', e.data === 0); });
    cv.pf.loadFromHTML(pages);
    $('#cvStage').style.width = (g.pw * 2) + 'px'; $('#cvStage').style.height = g.ph + 'px';
  } else {
    const cur = cv.pf.getCurrentPageIndex();
    cv.pf.updateFromHtml(pages);
    const to = atEnd ? Math.max(1, pages.length - 3 + (pages.length % 2)) : cur;      // following a live conversation: stay on its last pages
    if (to) cv.pf.turnToPage(Math.min(to, pages.length - 2));
  }
  cv.pages = pages.length; cv.last = d && d.end; cvPageNo();
}
function cvPageNo() {
  const n = cv.pages - 2, p = cv.pf ? cv.pf.getCurrentPageIndex() : 0;
  $('#cvPageNo').textContent = !p ? '' : p >= cv.pages - 1 ? 'end of the book' : `pages ${p}–${Math.min(p + 1, n)} of ${n}`;
}
function cvToggle(open = !cv.open) {
  if (cv.busy || open === cv.open) return;
  if (open && lb.open) lbToggle(false);
  cv.open = open; cv.busy = true; $('#convBtn').classList.toggle('on', open);
  if (open) {
    cvWrap.classList.add('open');
    cvList().then(() => { cv.id = cvForFreq(); return cvLoad(true); }).then(() => {
      setTimeout(() => { if (cv.pf && cv.open) { $('#cvStage').classList.remove('closed'); cv.pf.flipNext('bottom'); } }, 650);
      setTimeout(() => { cv.busy = false; }, 1700);
    });
  } else {
    const away = () => { cvWrap.classList.add('leaving'); setTimeout(() => { cvWrap.classList.remove('open', 'leaving'); cv.busy = false; }, 450); };
    if (cv.pf && cv.pf.getCurrentPageIndex() > 0) {
      cv.pf.flip(0, 'bottom'); setTimeout(() => $('#cvStage').classList.add('closed'), 500); setTimeout(away, 1250);
    } else away();
  }
}
$('#convBtn').onclick = () => cvToggle();
$('#cvClose').onclick = () => cvToggle(false);
$('#cvSel').onchange = e => { cv.id = e.target.value; cvLoad(true).then(() => setTimeout(() => cv.pf && cv.pf.flipNext('bottom'), 100)); $('#cvStage').classList.remove('closed'); };
$('#cvNow').onclick = () => { cv.id = cvForFreq(); cvLoad(true).then(() => setTimeout(() => cv.pf && cv.pf.flipNext('bottom'), 100)); $('#cvStage').classList.remove('closed'); };
$('#cvStage').querySelector('.lbTurn.prev').onclick = () => cv.pf && cv.pf.flipPrev('bottom');
$('#cvStage').querySelector('.lbTurn.next').onclick = () => cv.pf && cv.pf.flipNext('bottom');
cvWrap.addEventListener('click', ev => { if ((ev.target === cvWrap || ev.target.id === 'cvStage') && cv.open && !cv.busy) cvToggle(false); });
document.addEventListener('keydown', e => {
  if (/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
  if (cv.open && e.key === 'Escape') { cvToggle(false); return; }
  if (cv.open && cv.pf && !cv.busy && (e.key === 'ArrowRight' || e.key === 'PageDown')) { e.preventDefault(); e.stopImmediatePropagation(); cv.pf.flipNext('bottom'); return; }
  if (cv.open && cv.pf && !cv.busy && (e.key === 'ArrowLeft' || e.key === 'PageUp')) { e.preventDefault(); e.stopImmediatePropagation(); cv.pf.flipPrev('bottom'); return; }
  if (!e.ctrlKey && !e.metaKey && !e.altKey && e.key === 'c' && !lb.open) cvToggle();
}, true);
// a conversation still going on: add new lines as they're written
setInterval(async () => {
  if (!cv.open || cv.busy || !cv.id || !cv.last || Date.now() / 1000 - cv.last > 20 * 60) return;
  const prev = cv.last; await cvList(); $('#cvSel').value = cv.id;
  const s = cv.list.find(x => x.id === cv.id); if (s && s.end > prev) cvLoad(false);
}, 8000);
let cvRs; window.addEventListener('resize', () => { if (!cv.open) return; clearTimeout(cvRs); cvRs = setTimeout(() => cvLoad(false), 400); });

// the whole conversation as plain text, for pasting anywhere
function cvText(d) {
  const L = [`${(+d.freq).toFixed(1)} kHz ${(d.mode || '').toUpperCase()} · ${cvDay(d.start)} ${cvFmt(d.start)}–${cvFmt(d.end)} UTC${d.rx ? ' · via ' + d.rx : ''}`];
  if (d.people.length) L.push('On the air: ' + d.people.map(p => p.name + (p.rssi != null ? ` (${p.rssi} dBm)` : '')).join(', '));
  L.push('');
  for (const l of d.lines) L.push(`${cvFmt(l.t)}  ${l.who}: ${l.text}${l.original && l.original !== l.text ? ` [${l.lang || ''}: ${l.original}]` : ''}`);
  return L.join('\n');
}
$('#cvCopy').onclick = async () => {
  const b = $('#cvCopy'), d = cv.data;
  if (!d) { b.textContent = 'Nothing to copy'; setTimeout(() => b.textContent = 'Copy to clipboard', 1600); return; }
  const t = cvText(d);
  try { await navigator.clipboard.writeText(t); }
  catch (x) { const ta = document.createElement('textarea'); ta.value = t; ta.style.cssText = 'position:fixed;left:-9999px'; document.body.appendChild(ta); ta.select(); document.execCommand('copy'); ta.remove(); }
  b.textContent = `Copied ${d.lines.length} line${d.lines.length === 1 ? '' : 's'} ✓`; setTimeout(() => b.textContent = 'Copy to clipboard', 1800);
};
$('#cvReset').onclick = () => {
  const box = $('#cvConfirm'), n = cv.list.length;
  box.innerHTML = n ? `Clear all ${n} saved conversation${n === 1 ? '' : 's'}? A backup copy is kept in the data folder.
      <button class="ink warn" id="cvResetYes">Yes, clear the transcript</button><button class="ink" id="cvResetNo">Cancel</button>`
    : 'There are no saved conversations. <button class="ink" id="cvResetNo">OK</button>';
  box.classList.add('on');
  $('#cvResetNo').onclick = () => box.classList.remove('on');
  const yes = $('#cvResetYes');
  if (yes) yes.onclick = async () => {
    yes.disabled = true;
    await fetch('/api/conversation/reset', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({confirm: 'erase'})}).catch(() => null);
    box.classList.remove('on'); cv.id = null; cv.last = null;
    await cvList(); await cvLoad(true);
    setTimeout(() => { if (cv.pf && cv.open) { $('#cvStage').classList.remove('closed'); cv.pf.flipNext('bottom'); } }, 100);
  };
};
