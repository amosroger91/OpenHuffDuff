// Full screen: the whole app, not just the map
(function () {
  const b = $('#fullBtn');
  const on = () => !!document.fullscreenElement;
  const show = () => { b.textContent = on() ? '🗗' : '⛶'; b.title = on() ? 'Leave full screen (Esc)' : 'Full screen'; b.classList.toggle('on', on()); };
  b.onclick = () => (on() ? document.exitFullscreen() : document.documentElement.requestFullscreen()).catch(() => {});
  document.addEventListener('fullscreenchange', () => { show(); setTimeout(() => { try { map.invalidateSize(); } catch (e) {} window.dispatchEvent(new Event('resize')); }, 200); });
  show();
})();
