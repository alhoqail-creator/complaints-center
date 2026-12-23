// Notifications polling, browser notifications, clipboard helpers
(function () {
  const bell = document.getElementById('notif-count');
  if (!bell) return;
  const list = document.getElementById('notif-list');
  async function poll() {
    try {
      const r = await fetch('/api/notifications', { headers: { 'Accept': 'application/json' } });
      if (!r.ok) return;
      const d = await r.json();
      bell.textContent = d.count || '';
      bell.style.display = d.count ? '' : 'none';
      if (list) {
        list.innerHTML = '';
        if (!d.items.length) list.innerHTML = '<li class="dropdown-item text-muted small">—</li>';
        d.items.forEach(i => {
          const li = document.createElement('li');
          li.innerHTML = `<a class="dropdown-item small" href="/escalations"><span class="badge ${i.level == 2 ? 'bg-danger' : 'bg-warning text-dark'}">L${i.level}</span>
            <b>${i.ref || ''}</b> <span class="text-muted">${i.entity.toUpperCase()} · ${i.owner || ''} · ${Math.round(i.wd || 0)} WD</span></a>`;
          list.appendChild(li);
        });
      }
      const seen = parseInt(localStorage.getItem('cc_seen_esc') || '0');
      const fresh = d.items.filter(i => i.id > seen);
      if (fresh.length) {
        showToast(fresh);
        if ('Notification' in window && Notification.permission === 'granted') {
          new Notification('Complaints Center – ' + fresh.length + ' new escalation(s)', { body: fresh.slice(0, 3).map(i => `L${i.level} ${i.ref} (${Math.round(i.wd)} WD)`).join('\n') });
        }
        localStorage.setItem('cc_seen_esc', String(d.max_id || seen));
      }
    } catch (e) { }
  }
  function showToast(items) {
    const box = document.getElementById('toast-box');
    if (!box || !window.bootstrap) return;
    const el = document.createElement('div');
    el.className = 'toast align-items-center text-bg-danger border-0';
    el.innerHTML = `<div class="d-flex"><div class="toast-body"><i class="bi bi-bell-fill"></i> <b>${items.length}</b> new escalation(s):<br>` +
      items.slice(0, 4).map(i => `L${i.level} – ${i.ref} (${Math.round(i.wd)} WD)`).join('<br>') +
      `<br><a href="/escalations" class="text-white fw-bold">Open escalations →</a></div><button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>`;
    box.appendChild(el);
    new bootstrap.Toast(el, { delay: 15000 }).show();
  }
  if ('Notification' in window && Notification.permission === 'default') {
    document.addEventListener('click', () => Notification.requestPermission(), { once: true });
  }
  poll();
  setInterval(poll, 60000);
})();

function copyText(text, btn) {
  const done = () => { if (btn) { const o = btn.innerHTML; btn.innerHTML = '<i class="bi bi-check2"></i> ' + (window.CC_COPIED || 'Copied!'); setTimeout(() => btn.innerHTML = o, 1500); } };
  if (navigator.clipboard && window.isSecureContext !== false) {
    navigator.clipboard.writeText(text).then(done, () => fallback());
  } else fallback();
  function fallback() {
    const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); done(); } catch (e) { } document.body.removeChild(ta);
  }
}
async function postJSON(url, data) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
  if (!r.ok) throw new Error('Request failed: ' + r.status);
  return r.json();
}
