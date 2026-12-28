
(() => {
  if (window.top !== window) return;
  const install = () => {
    if (!document.documentElement || document.getElementById('__rec_cursor')) return;
    const style = document.createElement('style');
    style.textContent = \`
      #__rec_cursor { position: fixed; left: 0; top: 0; width: 30px; height: 30px; z-index: 2147483647; pointer-events: none; filter: drop-shadow(0 2px 3px rgba(0,0,0,.35)); transition: transform .08s ease; will-change: left, top; }
      #__rec_cursor.down { transform: scale(.82); }
      #__rec_ripple { position: fixed; width: 14px; height: 14px; border-radius: 999px; border: 3px solid rgba(37,99,235,.85); background: rgba(37,99,235,.16); z-index: 2147483646; pointer-events: none; transform: translate(-50%, -50%); animation: __rec_ripple .48s ease-out forwards; }
      @keyframes __rec_ripple { from { opacity: .95; width: 14px; height: 14px; } to { opacity: 0; width: 78px; height: 78px; } }
    \