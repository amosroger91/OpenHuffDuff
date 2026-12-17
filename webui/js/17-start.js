// ================================================================ start
$('#step').value = '5';
setMode('am'); setFreq(10000);
drawMeter(); drawScale(); updateZoomTxt();
loadReceivers();
loadRuns().then(r => { if (r.active.length) watchJob(r.active[0]); }).catch(() => {});
startNearest().catch(e => { autoMsg('Could not start the nearest receiver (' + e.message + '): pick one on the map.'); bootDone(2500); });
renderSel();
window.addEventListener('beforeunload', () => navigator.sendBeacon('/api/listen/stop?sid=' + SID));
