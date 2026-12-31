let notiCurrentPage = 0;
const NOTI_PAGE_SIZE = 3;
function renderNotiPage(page) {
  const list = document.getElementById('notiList');
  const pager = document.getElementById('notiPagination');
  const info = document.getElementById('notiPageInfo');
  const prevBtn = document.getElementById('notiPrevBtn');
  const nextBtn = document.getElementById('notiNextBtn');
  if (!list) return;
  const items = Array.from(list.querySelectorAll('.noti-item'));
  const totalPages = Math.max(1, Math.ceil(items.length / NOTI_PAGE_SIZE));
  notiCurrentPage = Math.max(0, Math.min(page, totalPages - 1));
  const start = notiCurrentPage * NOTI_PAGE_SIZE;
  const end = start + NOTI_PAGE_SIZE;
  items.forEach(function(item, idx) {
    item.style.display = (idx >= start && idx < end) ? 'flex' : 'none';
  });
  if (pager) {
    pager.style.display = items.length > NOTI_PAGE_SIZE ? 'flex' : 'none';
  }
  if (info) info.textContent = (notiCurrentPage + 1) + ' / ' + totalPages;
  if (prevBtn) prevBtn.disabled = notiCurrentPage === 0;
  if (nextBtn) nextBtn.disabled = notiCurrentPage >= totalPages - 1;
}
function changeNotiPage(delta, e) {
  if (e) e.stopPropagation();
  renderNotiPage(notiCurrentPage + delta);
}
document.addEventListener('DOMContentLoaded', function() {
  renderNotiPage(0);
});
function getNotiCsrfToken() {
  const inp = document.querySelector('[name=csrfmiddlewaretoken]');
  if (inp) return inp.value;
  const match = document.cookie.split('; ').find(r => r.startsWith('csrftoken='));
  return match ? match.split('=')[1] : '';
}
let nvrNotiCurrentPage = 0;
function renderNvrNotiPage(page) {
  const list = document.getElementById('nvrNotiList');
  const pager = document.getElementById('nvrNotiPagination');
  const info = document.getElementById('nvrNotiPageInfo');
  const prevBtn = document.getElementById('nvrNotiPrevBtn');
  const nextBtn = document.getElementById('nvrNotiNextBtn');
  if (!list) return;
  const items = Array.from(list.querySelectorAll('.noti-item'));
  const totalPages = Math.max(1, Math.ceil(items.length / NOTI_PAGE_SIZE));
  nvrNotiCurrentPage = Math.max(0, Math.min(page, totalPages - 1));
  const start = nvrNotiCurrentPage * NOTI_PAGE_SIZE;
  const end = start + NOTI_PAGE_SIZE;
  items.forEach(function(item, idx) {
    item.style.display = (idx >= start && idx < end) ? 'flex' : 'none';
  });
  if (pager) {
    pager.style.display = items.length > NOTI_PAGE_SIZE ? 'flex' : 'none';
  }
  if (info) info.textContent = (nvrNotiCurrentPage + 1) + ' / ' + totalPages;
  if (prevBtn) prevBtn.disabled = nvrNotiCurrentPage === 0;
  if (nextBtn) nextBtn.disabled = nvrNotiCurrentPage >= totalPages - 1;
}
function changeNvrNotiPage(delta, e) {
  if (e) e.stopPropagation();
  renderNvrNotiPage(nvrNotiCurrentPage + delta);
}
function positionPanelById(panelId) {
  const panel = document.getElementById(panelId);
  const topbar = document.querySelector('nav.topbar');
  if (!panel) return;
  if (window.innerWidth <= 768 && topbar) {
    const topbarRect = topbar.getBoundingClientRect();
    const parentRect = panel.offsetParent
      ? panel.offsetParent.getBoundingClientRect()
      : { left: 0, top: 0 };
    panel.style.left = Math.round(topbarRect.left - parentRect.left) + 'px';
    panel.style.right = 'auto';
    panel.style.width = Math.round(topbarRect.width) + 'px';
    panel.style.maxWidth = 'none';
    panel.style.top = Math.round(topbarRect.bottom - parentRect.top + 8) + 'px';
  } else {
    panel.style.left = '';
    panel.style.right = '';
    panel.style.width = '';
    panel.style.maxWidth = '';
    panel.style.top = '';
  }
}
function positionNotiPanel() {
  positionPanelById('notiPanel');
}
function toggleNvrNotiPanel(e) {
  e.stopPropagation();
  const panel = document.getElementById('nvrNotiPanel');
  if (panel) {
    const opening = !panel.classList.contains('show');
    panel.classList.toggle('show');
    if (opening) {
      renderNvrNotiPage(0);
      positionPanelById('nvrNotiPanel');
      document.querySelectorAll('nav.sub-topbar.open').forEach(el => el.classList.remove('open'));
      document.querySelectorAll('#camerasMenuBtn, #upsMenuBtn').forEach(btn => {
        btn.classList.remove('menu-open');
        btn.setAttribute('aria-expanded', 'false');
      });
    }
  }
  const notiPanel = document.getElementById('notiPanel');
  if (notiPanel) notiPanel.classList.remove('show');
  const userMenu = document.getElementById('userDropdownMenu');
  if (userMenu) userMenu.classList.remove('show');
}
function markOneNvrAlertSeen(alertId) {
  try {
    fetch('/nvrs/api/alertas/marcar-vistas/', {
      method: 'POST',
      keepalive: true,
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': getNotiCsrfToken(),
      },
      body: JSON.stringify({ alert_id: alertId }),
    });
  } catch (e) {}
}
async function markAllNvrAlertsSeen(e) {
  if (e) e.stopPropagation();
  try {
    const res = await fetch('/nvrs/api/alertas/marcar-vistas/', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'X-CSRFToken': getNotiCsrfToken(),
      },
      body: JSON.stringify({}),
    });
    if (!res.ok) return;
    const badge = document.getElementById('nvrNotiBadge');
    if (badge) badge.remove();
    const cnt = document.getElementById('nvrNotiCount');
    if (cnt) cnt.textContent = '0';
    const btn = document.getElementById('nvrMarkAllSeenBtn');
    if (btn) btn.remove();
    const pager = document.getElementById('nvrNotiPagination');
    if (pager) pager.style.display = 'none';
    const list = document.getElementById('nvrNotiList');
    if (list) {
      list.innerHTML = '<div class="noti-empty"><svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" style="display:block;margin:0 auto 8px;opacity:0.55;"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>Sin alertas de NVR pendientes</div>';
    }
  } catch (err) {}
}
function toggleNotiPanel(e) {
  e.stopPropagation();
  const panel = document.getElementById('notiPanel');
  if (panel) {
    const opening = !panel.classList.contains('show');
    panel.classList.toggle('show');
    if (opening) {
      renderNotiPage(0);
      positionNotiPanel();
      document.querySelectorAll('nav.sub-topbar.open').forEach(el => el.classList.remove('open'));
      document.querySelectorAll('#camerasMenuBtn, #upsMenuBtn').forEach(btn => {
        btn.classList.remove('menu-open');
        btn.setAttribute('aria-expanded', 'false');
      });
    }
  }
  const nvrPanel = document.getElementById('nvrNotiPanel');
  if (nvrPanel) nvrPanel.classList.remove('show');
  const userMenu = document.getElementById('userDropdownMenu');
  if (userMenu) userMenu.classList.remove('show');
}
window.addEventListener('resize', function() {
  const panel = document.getElementById('notiPanel');
  if (panel && panel.classList.contains('show')) positionNotiPanel();
  const nvrPanel = document.getElementById('nvrNotiPanel');
  if (nvrPanel && nvrPanel.classList.contains('show')) positionPanelById('nvrNotiPanel');
});
function toggleUserMenu(e) {
  e.stopPropagation();
  const menu = document.getElementById('userDropdownMenu');
  const btn = document.getElementById('userMenuBtn');
  if (menu) {
    const open = menu.classList.toggle('show');
    if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) {
      document.querySelectorAll('nav.sub-topbar.open').forEach(el => el.classList.remove('open'));
      document.querySelectorAll('#camerasMenuBtn, #upsMenuBtn').forEach(b => {
        b.classList.remove('menu-open');
        b.setAttribute('aria-expanded', 'false');
      });
    }
  }
  const panel = document.getElementById('notiPanel');
  if (panel) panel.classList.remove('show');
  const nvrPanel = document.getElementById('nvrNotiPanel');
  if (nvrPanel) nvrPanel.classList.remove('show');
}
document.addEventListener('click', function(e) {
  const panel = document.getElementById('notiPanel');
  const bell = document.getElementById('notiBell');
  if (panel && bell && !panel.contains(e.target) && !bell.contains(e.target)) {
    panel.classList.remove('show');
  }
  const nvrPanel = document.getElementById('nvrNotiPanel');
  const nvrBell = document.getElementById('nvrNotiBell');
  if (nvrPanel && nvrBell && !nvrPanel.contains(e.target) && !nvrBell.contains(e.target)) {
    nvrPanel.classList.remove('show');
  }
  const userMenu = document.getElementById('userDropdownMenu');
  const userBtn = document.getElementById('userMenuBtn');
  if (userMenu && userBtn && !userMenu.contains(e.target) && !userBtn.contains(e.target)) {
    userMenu.classList.remove('show');
    userBtn.setAttribute('aria-expanded', 'false');
  }
});
(function() {
  document.addEventListener('DOMContentLoaded', function() {
    const menus = [
      { btn: document.getElementById('camerasMenuBtn'), subNav: document.getElementById('camerasSubNav') },
      { btn: document.getElementById('upsMenuBtn'), subNav: document.getElementById('upsSubNav') }
    ].filter(m => m.btn && m.subNav);

    function positionSubNav(subNav) {
      const topbar = document.querySelector('nav.topbar');
      const navMenu = document.getElementById('navMenu');
      let bottom = topbar ? topbar.getBoundingClientRect().bottom : 72;
      if (navMenu && navMenu.classList.contains('show')) {
        const menuBottom = navMenu.getBoundingClientRect().bottom;
        if (menuBottom > bottom) bottom = menuBottom;
      }
      subNav.style.top = Math.round(bottom + 8) + 'px';
    }

    function setOpen(target, open) {
      if (open) positionSubNav(target.subNav);
      target.subNav.classList.toggle('open', open);
      target.btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      target.btn.classList.toggle('menu-open', open);
    }

    menus.forEach(function(item) {
      item.btn.addEventListener('click', function(e) {
        e.stopPropagation();
        const willOpen = !item.subNav.classList.contains('open');
        menus.forEach(m => setOpen(m, false));
        setOpen(item, willOpen);
      });
      item.subNav.querySelectorAll('.sub-nav-link').forEach(function(link) {
        link.addEventListener('click', function() {
          setOpen(item, false);
        });
      });
    });

    function repositionOpenMenus() {
      menus.forEach(function(item) {
        if (item.subNav.classList.contains('open')) {
          positionSubNav(item.subNav);
        }
      });
    }
    window.addEventListener('resize', repositionOpenMenus);
    window.addEventListener('scroll', repositionOpenMenus, { passive: true });

    document.addEventListener('click', function(e) {
      menus.forEach(function(item) {
        if (!item.subNav.contains(e.target) && !item.btn.contains(e.target)) {
          setOpen(item, false);
        }
      });
    });

    document.addEventListener('keydown', function(e) {
      if (e.key === 'Escape') {
        menus.forEach(m => setOpen(m, false));
      }
    });
  });
})();
