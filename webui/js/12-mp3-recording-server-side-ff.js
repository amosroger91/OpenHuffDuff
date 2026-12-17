// ================================================================ MP3 recording (server side, ffmpeg)
let recOn = false;
$('#recBtn').onclick = async () => {
  if (!st.rx || !audio.live) { status('Listen to something first', true); return; }
  if (!recOn) {
    const back = ts.live && !ts.paused ? 0 : (ts.total - ts.cur) / ts.sr;
    const r = await fetch('/api/record/start?sid=' + SID, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({back})}).then(x => x.json());
    if (r.error) { status(r.error, true); return; }
    recOn = true; status(back ? `Recording from ${fmtT(back)} ago` : 'Recording');
  } else {
    const r = await fetch('/api/record/stop?sid=' + SID, {method: 'POST'}).then(x => x.json());
    recOn = false; if (r.recording) status(`Saved ${r.recording.name} (${fmtT(r.recording.seconds)})`);
    loadRecordings();
  }
  recUi(null);
};
function recUi(info) {
  const b = $('#recBtn'); b.classList.toggle('on', recOn);
  b.textContent = recOn ? `⏹ ${fmtT(info ? info.seconds : 0)}` : '⏺ Rec';
}
async function loadRecordings() {
  const r = await fetch('/api/recordings').then(x => x.json()).catch(() => null); if (!r) return;
  if (!r.ffmpeg) { $('#recList').innerHTML = '<p class="hint" style="margin:0">MP3 recording needs ffmpeg, which isn\'t installed.</p>'; return; }
  $('#recList').innerHTML = r.recordings.length ? r.recordings.slice(0, 20).map(x =>
    `<div class="c"><a style="color:var(--accent2);flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" href="/recordings/${encodeURIComponent(x.name)}" download title="${esc(x.name)}">${esc(x.name.replace(/_/g, ' ').replace('.mp3', ''))}</a>
     <span class="hint">${(x.size / 1e6).toFixed(1)} MB</span><audio controls preload="none" src="/recordings/${encodeURIComponent(x.name)}" style="height:24px;width:110px"></audio></div>`).join('')
    : '<p class="hint" style="margin:0">Press ⏺ Rec to record what you hear to MP3.</p>';
}
loadRecordings();

