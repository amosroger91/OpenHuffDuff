// ================================================================ start
$('#step').value = '5';
{ const last = lastTuned();                       // the frequency and mode you were on before the reload
  if (last && last.freq > 0 && MODE_STEP[last.mode] != null) {
    st.freq = last.freq; setMode(last.mode);
    if (last.step) { st.step = last.step; $('#step').value = String(last.step); }
  } else { setMode('am'); setFreq(10000); } }
drawMeter(); drawScale(); updateZoomTxt();
loadReceivers();
loadRuns().then(r => { if (r.active.length) watchJob(r.active[0]); }).catch(() => {});
startNearest().catch(e => { autoMsg('Could not start the nearest receiver (' + e.message + '): pick one on the map.'); bootDone(2500); });
renderSel();
window.addEventListener('beforeunload', () => navigator.sendBeacon('/api/listen/stop?sid=' + SID));
