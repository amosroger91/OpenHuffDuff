const $ = s => document.querySelector(s);
const SID = 'ui' + Math.random().toString(36).slice(2, 12);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const sleep = ms => new Promise(r => setTimeout(r, ms));

const MODES = {am: [-4900, 4900], amn: [-2500, 2500], usb: [300, 2700], lsb: [-2700, -300], cw: [300, 700], nbfm: [-6000, 6000]};
// CW: the receiver's filter passes 300-700 Hz above its tuning, so tune it 500 Hz below the dial.
// Then the dial (and a click on the waterfall) is the carrier's own frequency, as on a real CW radio.
const CW_OFFSET = 0.5;
const rxFreq = () => st.mode === 'cw' ? st.freq - CW_OFFSET : st.freq;
const MODE_STEP = {am: 5, amn: 5, usb: 0.1, lsb: 0.1, cw: 0.01, nbfm: 5};
const BANDS = [
  ['Broadcast', [['LW', 153, 279, 'am'], ['MW', 531, 1701, 'am'], ['120 m', 2300, 2495, 'am'], ['90 m', 3200, 3400, 'am'],
    ['75 m', 3900, 4000, 'am'], ['60 m', 4750, 5060, 'am'], ['49 m', 5900, 6200, 'am'], ['41 m', 7200, 7450, 'am'],
    ['31 m', 9400, 9900, 'am'], ['25 m', 11600, 12100, 'am'], ['22 m', 13570, 13870, 'am'], ['19 m', 15100, 15800, 'am'],
    ['16 m', 17480, 17900, 'am'], ['13 m', 21450, 21850, 'am'], ['11 m', 25670, 26100, 'am']]],
  ['Amateur', [['160 m', 1800, 2000, 'lsb'], ['80 m', 3500, 4000, 'lsb'], ['60 m', 5330, 5410, 'usb'], ['40 m', 7000, 7300, 'lsb'],
    ['30 m', 10100, 10150, 'cw'], ['20 m', 14000, 14350, 'usb'], ['17 m', 18068, 18168, 'usb'], ['15 m', 21000, 21450, 'usb'],
    ['12 m', 24890, 24990, 'usb'], ['10 m', 28000, 29700, 'usb']]],
  ['Time & utility', [['WWV 2.5', 2500, 2500, 'am'], ['WWV 5', 5000, 5000, 'am'], ['WWV 10', 10000, 10000, 'am'],
    ['WWV 15', 15000, 15000, 'am'], ['WWV 20', 20000, 20000, 'am'], ['CHU 3.33', 3330, 3330, 'am'], ['CHU 7.85', 7850, 7850, 'am'],
    ['CHU 14.67', 14670, 14670, 'am'], ['RAF Volmet', 5450, 5450, 'usb'], ['Shannon Volmet', 5505, 5505, 'usb']]]];

const st = {freq: 10000, mode: 'am', step: 5, rx: null, muted: false};
// your station (callsign, location), set under ⚙ My station; kept on this computer only
let myStation = {};
const stationP = fetch('/api/station').then(r => r.json()).then(d => { myStation = d || {}; }).catch(() => {});
let RX = [], byKey = new Map(), markers = new Map();
const selected = new Map();
let resultLayer = null;
const key = r => r.host + ':' + r.port;
const maxF = () => st.rx ? (st.rx.band_hi_khz > 30001 ? 32000 : 30000) : 30000;
const covers = r => r.band_lo_khz <= st.freq && st.freq <= r.band_hi_khz;
const usable = r => r.tdoa_ready && !r.full && covers(r);
// a receiver that often failed us counts as if it were farther away (up to 1500 km)
const rxPenalty = r => r.health && r.health.rate != null ? (1 - r.health.rate) * 1500 : 0;
const canListen = r => r.api_ok !== false && !r.full && covers(r);
// receivers we couldn't listen to (failed twice in a row): greyed out and skipped by the automatic picks for
// 24 hours; you can still pick one by hand, and a good connection clears the mark
const RX_DOWN_H = 24;
const rxDownMap = () => { try { return JSON.parse(localStorage.getItem('rxDown') || '{}'); } catch (e) { return {}; } };
const rxDown = r => { const v = rxDownMap()[key(r)]; return v && v.until > Date.now() ? v : null; };
function rxMarkDown(r, why) {
  const m = rxDownMap(), now = Date.now();
  for (const k in m) if (m[k].until < now) delete m[k];
  m[key(r)] = {until: now + RX_DOWN_H * 3600e3, at: now, why: String(why || '').slice(0, 80)};
  localStorage.setItem('rxDown', JSON.stringify(m));
  if (typeof restyle === 'function') restyle(key(r));
}
function rxClearDown(r) { const m = rxDownMap(); if (m[key(r)]) { delete m[key(r)]; localStorage.setItem('rxDown', JSON.stringify(m)); if (typeof restyle === 'function') restyle(key(r)); } }

