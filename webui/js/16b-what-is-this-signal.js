// ================================================================ "what is this signal?"
// The server gathers everything known about the tuned frequency (band plan, schedule, decoded text kept for
// the channel, callsigns, signal shape, Locate), looks the likely station up on the web, and asks a local
// AI (Ollama) for a verdict. This draws the right-hand panel and follows the job.
const ai = {job: null, freq: null, timer: null};
function setAi(open) { $('#app').classList.toggle('aiopen', open); $('#whatIs').classList.toggle('on', open); setTimeout(() => map.invalidateSize(), 300); }
$('#aiClose').onclick = () => setAi(false);
$('#whatIs').onclick = () => whatIsIt();
$('#aiRerun').onclick = () => whatIsIt(true);
document.addEventListener('keydown', e => {
  if (e.key === 'w' && !e.ctrlKey && !e.metaKey && !e.altKey && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) whatIsIt();
});

async function whatIsIt(again) {
  const f = st.freq;
  setAi(true);
  if (!again && ai.job && ai.freq === f && !ai.failed) { aiPoll(); return; }   // same frequency: show what we have
  clearTimeout(ai.timer);
  ai.freq = f; ai.job = null; ai.failed = false;
  $('#aiFreq').textContent = f.toFixed(2) + ' kHz · ' + st.mode.toUpperCase();
  $('#aiBody').innerHTML = '<ul class="aiSteps"><li class="cur">Starting…</li></ul>';
  let shape = null;
  try { const c = classify(f); if (c && c.mode) shape = {mode: c.mode, why: c.why}; } catch (e) { }
  const rx = st.rx ? {name: st.rx.name, host: st.rx.host, lat: st.rx.lat, lon: st.rx.lon} : null;
  try {
    const r = await fetch('/api/identify?sid=' + SID, {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({freq: f, mode: st.mode, rx, shape})}).then(x => x.json());
    if (!r.id) throw new Error(r.error || 'the server did not start the lookup');
    ai.job = r.id; aiPoll();
  } catch (e) {
    ai.failed = true;
    $('#aiBody').innerHTML = `<div class="aiNote">Couldn't start: ${esc(e.message)}</div>`;
  }
}

async function aiPoll() {
  clearTimeout(ai.timer);
  if (!ai.job) return;
  let j;
  try { j = await fetch('/api/identify/status?id=' + ai.job).then(x => x.json()); }
  catch (e) { ai.timer = setTimeout(aiPoll, 1500); return; }
  if (j.error === 'unknown job') { ai.failed = true; $('#aiBody').innerHTML = '<div class="aiNote">The server restarted; press ↻ Again.</div>'; return; }
  aiRender(j);
  if (!j.done) ai.timer = setTimeout(aiPoll, 800);
}

function aiRender(j) {
  const ev = j.evidence || {}, r = j.result, steps = j.steps || [];
  let h = '';
  if (!j.done || !r) {
    h += '<ul class="aiSteps">' + steps.map((s, i) => `<li class="${!j.done && i === steps.length - 1 ? 'cur' : ''}">${esc(s.text)}</li>`).join('') + '</ul>';
  }
  if (r) {
    const conf = (r.confidence || 'low').toLowerCase();
    h += `<div class="aiVerdict"><h2>${esc(r.verdict || 'Unknown')}</h2><div class="aiBadges">
      <span class="aiBadge ${esc(conf)}">${esc(conf)} confidence</span>${r.kind ? `<span class="aiBadge">${esc(r.kind)}</span>` : ''}
      ${j.ai && j.ai.model ? `<span class="aiBadge" title="Local AI model, run by Ollama on this computer">AI · ${esc(j.ai.model)}</span>` : '<span class="aiBadge" title="No local AI: this verdict comes straight from the data">rule-based</span>'}</div>
      <p class="aiSummary">${esc(r.summary || '')}</p></div>`;
    if (j.ai && !j.ai.model && j.ai.note) h += `<div class="aiNote">Local AI not available: ${esc(j.ai.note)}. See <b>AI setup</b> in the README; everything below still works without it.</div>`;
    if (j.error) h += `<div class="aiNote">The AI step failed (${esc(j.error)}); showing a rule-based verdict.</div>`;
    if ((r.reasons || []).length) h += `<div class="aiCard"><h3>Why</h3><ul>${r.reasons.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
    if ((r.caveats || []).length) h += `<div class="aiCard"><h3>Not certain because</h3><ul class="cav">${r.caveats.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
  }
  // known facts, straight from the data (never from the model)
  const src = j.sources || [];
  for (const o of (ev.on_air || []).slice(0, 3)) {
    const w = src.find(s => o.station && s.title && o.station.toLowerCase().includes(s.title.toLowerCase().split(' ')[0])) || null;
    h += `<div class="aiCard"><h3>Scheduled on air now</h3><div class="aiStation">${w && w.thumb ? `<img src="${esc(w.thumb)}" alt="">` : ''}
      <div><b>${esc(o.station)}</b>${w && w.desc ? `<div class="hint">${esc(w.desc)}</div>` : ''}</div></div><div class="aiFacts">
      ${fact('Frequency', o.khz + ' kHz')}${fact('Language', o.language)}${fact('Aimed at', o.target)}${fact('On air', [o.time, o.days].filter(Boolean).join(' · '))}
      ${fact('Transmitter', [o.site, o.country].filter(Boolean).join(', '))}${o.dist_km != null ? fact('From receiver', `${Math.round(o.dist_km).toLocaleString()} km, bearing ${o.bearing}°`) : ''}
      ${fact('Service', o.service)}${fact('Operator', o.operator)}${fact('Last logged', o.last_heard)}</div>
      ${o.site_lat != null ? `<div class="aiBtns"><button class="hw sm" onclick="map.flyTo([${+o.site_lat},${+o.site_lon}],6)">Show transmitter on map</button></div>` : ''}</div>`;
  }
  const al = ev.allocations || [], ch = ev.channels || [];
  if (al.length || ch.length) {
    h += `<div class="aiCard"><h3>Band and service</h3><div class="aiFacts">${al.map(a => fact('Band', `${a.name} (${a.service})`) + (a.who ? fact('Used by', a.who) : '')).join('')}
      ${ch.map(c => fact('Channel', `${c.khz} kHz ${c.name}${c.mode ? ' · ' + c.mode : ''}${c.note ? ' · ' + c.note : ''}`)).join('')}
      ${(ev.radars || []).length ? fact('Radars here', ev.radars.join('; ')) : ''}</div></div>`;
  }
  if (ev.shape && ev.shape.why) h += `<div class="aiCard"><h3>Signal shape</h3>${esc(ev.shape.why)}</div>`;
  const tx = ev.transcript || [];
  h += `<div class="aiCard"><h3>Heard on this channel</h3>${tx.length ? `<div class="aiTx">${tx.slice(-12).map(x =>
      `<div><span class="t">${esc(x.utc)} ${esc(x.kind)}</span>${esc(x.text)}${x.original ? `<div class="hint">${esc(x.lang || '')}: ${esc(x.original)}</div>` : ''}</div>`).join('')}</div>
      <div class="aiBtns"><a class="clink" href="/api/transcript?f=${ev.freq_khz}" target="_blank" rel="noopener">Full transcript (${tx.length}${tx.length >= 25 ? '+' : ''} lines)</a></div>`
    : '<span class="hint">Nothing decoded here yet. Leave it tuned a minute and press ↻ Again: what is heard weighs more than any schedule.</span>'}</div>`;
  if ((ev.callsigns || []).length) h += `<div class="aiCard"><h3>Callsigns heard</h3>${ev.callsigns.map(c =>
      `<div style="margin:3px 0"><b>${esc(c.call)}</b> <span class="hint">×${c.count || 1} ${esc(c.where || '')}</span><div class="clinks">${callLinks({call: c.call, loc: {uls: c.uls, lic: c.licence}})}</div></div>`).join('')}</div>`;
  if (ev.locate) h += `<div class="aiCard"><h3>Locate result</h3>${fact('Fix', ev.locate.lat.toFixed(2) + ', ' + ev.locate.lon.toFixed(2))}
      <div class="aiBtns"><button class="hw sm" onclick="map.flyTo([${ev.locate.lat},${ev.locate.lon}],6)">Show on map</button></div></div>`;
  if (r && (r.listen_tips || []).length) h += `<div class="aiCard"><h3>To confirm it</h3><ul>${r.listen_tips.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
  if (src.length) h += `<div class="aiCard aiSrc"><h3>Sources</h3>${src.map(s => `<a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.title)} <small>· ${esc(s.source)}</small></a>`).join('')}
      <a href="https://www.google.com/search?q=${encodeURIComponent((ev.freq_khz || '') + ' kHz ' + (((ev.on_air || [])[0] || {}).station || 'shortwave'))}" target="_blank" rel="noopener noreferrer">Search the web yourself <small>· Google</small></a></div>`;
  if (j.done) h += `<div class="aiFoot">Took ${j.took_s} s. The verdict is the AI's reading of the evidence above; the facts come straight from the schedule (EiBi), the band plan and what this app decoded. Web lookups send only station names to Wikipedia and DuckDuckGo; the AI runs on this computer.</div>`;
  $('#aiBody').innerHTML = h;
}
function fact(k, v) { return v ? `<span class="k">${esc(k)}</span><span>${esc(v)}</span>` : ''; }
