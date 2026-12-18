// Drag handles between the map, the waterfall and the radio panel. Sizes are kept in localStorage;
// double-click a handle to go back to the default.
(function () {
  const radio = $('#radio'), wfw = $('#wfwrap'), panel = $('#panel'), main = $('main');
  const KEY = 'layoutSizes', MIN_MAP = 80, MIN_WF = 150, MIN_PANEL = 190;
  let sz = {};
  try { sz = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) {}

  function apply() {
    wfw.style.height = sz.wf ? sz.wf + 'px' : '';
    panel.style.height = sz.panel ? sz.panel + 'px' : '';
    panel.classList.toggle('sized', !!sz.panel);
    // never let the map vanish: shrink the others to fit the window if needed
    const spare = main.clientHeight - MIN_MAP - (radio.offsetHeight - wfw.offsetHeight - panel.offsetHeight) - 12;
    if (sz.wf && sz.panel && sz.wf + sz.panel > spare) {
      const k = spare / (sz.wf + sz.panel);
      wfw.style.height = Math.max(MIN_WF, sz.wf * k) + 'px'; panel.style.height = Math.max(MIN_PANEL, sz.panel * k) + 'px';
    }
    redraw();
  }
  let rq = 0;
  function redraw() {
    cancelAnimationFrame(rq);
    rq = requestAnimationFrame(() => {
      try { map.invalidateSize(); } catch (e) {}
      try { drawScale(); drawOverlay(); } catch (e) {}
      window.dispatchEvent(new Event('resize'));
    });
  }
  function save() { localStorage.setItem(KEY, JSON.stringify(sz)); }

  function handle(where, before, title, onDrag) {
    const h = document.createElement('div');
    h.className = 'splitH'; h.title = title + ' · double-click to reset';
    h.innerHTML = '<i></i>';
    where.insertBefore(h, before);
    h.addEventListener('pointerdown', ev => {
      ev.preventDefault(); h.setPointerCapture(ev.pointerId); h.classList.add('drag'); document.body.classList.add('resizing');
      const y0 = ev.clientY, s0 = {wf: wfw.offsetHeight, panel: panel.offsetHeight, map: $('#map').offsetHeight};
      // the panel can grow but not get smaller than its controls need
      const keep = panel.style.height; panel.style.height = ''; s0.panelMin = Math.max(MIN_PANEL, panel.offsetHeight); panel.style.height = keep;
      const mv = e => { onDrag(e.clientY - y0, s0); apply(); };
      const up = () => { h.releasePointerCapture(ev.pointerId); h.classList.remove('drag'); document.body.classList.remove('resizing');
        h.removeEventListener('pointermove', mv); h.removeEventListener('pointerup', up); save(); redraw(); };
      h.addEventListener('pointermove', mv); h.addEventListener('pointerup', up);
    });
    return h;
  }
  const cap = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  // map | waterfall: moving it up makes the waterfall taller and the map shorter
  const h1 = handle(radio, radio.firstChild, 'Drag to resize the map and the waterfall', (dy, s0) => {
    sz.wf = Math.round(cap(s0.wf - dy, MIN_WF, s0.wf + s0.map - MIN_MAP));
  });
  h1.ondblclick = () => { delete sz.wf; save(); apply(); };
  // waterfall | radio panel: moving it up makes the panel taller and the waterfall shorter
  const h2 = handle(radio, panel, 'Drag to resize the waterfall and the radio panel', (dy, s0) => {
    const total = s0.wf + s0.panel;
    sz.wf = Math.round(cap(s0.wf + dy, MIN_WF, total - s0.panelMin));
    sz.panel = total - sz.wf;
  });
  h2.ondblclick = () => { delete sz.panel; delete sz.wf; save(); apply(); };
  // the waterfall can be collapsed: then only the map | panel handle makes sense
  new MutationObserver(() => { const off = radio.classList.contains('collapsed') || radio.classList.contains('noWf');
    h1.style.display = h2.style.display = off ? 'none' : ''; }).observe(radio, {attributes: true, attributeFilter: ['class']});
  if (radio.classList.contains('collapsed') || radio.classList.contains('noWf')) h1.style.display = h2.style.display = 'none';
  window.addEventListener('resize', () => { if (!document.body.classList.contains('resizing')) { wfw.style.height = sz.wf ? sz.wf + 'px' : ''; } });
  apply();
})();
