document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('main .modal').forEach(function(m) {
        document.body.appendChild(m);
    });
    const alertasToast = document.querySelectorAll('#toastStack .alert, .alert-success');
    alertasToast.forEach(function(alerta) {
        setTimeout(function() {
            const bsAlert = bootstrap.Alert.getOrCreateInstance(alerta);
            bsAlert.close();
        }, 3000);
    });
});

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
    });

    const navMenuEl = document.getElementById('navMenu');
    if (navMenuEl) {
        navMenuEl.addEventListener('hidden.bs.collapse', function() {
            menus.forEach(m => setOpen(m, false));
        });
    }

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
})();

(function() {
    const root = document.documentElement;
    const btn = document.getElementById('appThemeBtn');
    const iconSun = document.getElementById('appIconSun');
    const iconMoon = document.getElementById('appIconMoon');
    if (!btn || !iconSun || !iconMoon) return;

    function isDark() {
        const attr = root.getAttribute('data-theme');
        if (attr === 'dark') return true;
        if (attr === 'light') return false;
        return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    }

    function sync() {
        const dark = isDark();
        iconSun.style.display = dark ? 'inline-block' : 'none';
        iconMoon.style.display = dark ? 'none' : 'inline-block';
        btn.title = dark ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro';
    }

    sync();
    btn.addEventListener('click', function() {
        const next = isDark() ? 'light' : 'dark';
        root.setAttribute('data-theme', next);
        try { localStorage.setItem('centinela-theme', next); } catch (e) {}
        sync();
    });
})();

(function() {
    function closeAll(except) {
        document.querySelectorAll('.custom-select.open').forEach(function(el) {
            if (el !== except) el.classList.remove('open');
        });
    }

    function enhanceSelect(select) {
        if (!select || select.dataset.csEnhanced === '1') return;
        if (select.closest('template') || select.multiple) return;
        select.dataset.csEnhanced = '1';

        const wrap = document.createElement('div');
        wrap.className = 'custom-select';

        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'custom-select-btn';
        const labelSpan = document.createElement('span');
        btn.appendChild(labelSpan);
        btn.insertAdjacentHTML('beforeend', '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"></polyline></svg>');

        const menu = document.createElement('div');
        menu.className = 'custom-select-menu';

        select.parentNode.insertBefore(wrap, select);
        wrap.appendChild(select);
        select.classList.add('custom-select-native');
        wrap.appendChild(btn);
        wrap.appendChild(menu);

        function sync() {
            btn.disabled = !!select.disabled;
            const selectedOpt = select.options[select.selectedIndex];
            labelSpan.textContent = selectedOpt ? selectedOpt.textContent : 'Seleccionar...';

            menu.innerHTML = '';
            Array.from(select.options).forEach(function(opt, idx) {
                const item = document.createElement('button');
                item.type = 'button';
                item.className = 'custom-select-opt' + (idx === select.selectedIndex ? ' active' : '');
                item.textContent = opt.textContent;
                item.disabled = !!opt.disabled;
                item.addEventListener('click', function(e) {
                    e.stopPropagation();
                    if (opt.disabled) return;
                    select.selectedIndex = idx;
                    select.dispatchEvent(new Event('change', { bubbles: true }));
                    wrap.classList.remove('open');
                    sync();
                });
                menu.appendChild(item);
            });
        }

        btn.addEventListener('click', function(e) {
            e.stopPropagation();
            if (btn.disabled) return;
            const willOpen = !wrap.classList.contains('open');
            closeAll(wrap);
            if (willOpen) {
                sync();
                wrap.classList.add('open');
            } else {
                wrap.classList.remove('open');
            }
        });

        select.addEventListener('change', sync);
        const obs = new MutationObserver(sync);
        obs.observe(select, { childList: true, attributes: true, attributeFilter: ['disabled'] });
        sync();
    }

    function scan(rootEl) {
        (rootEl || document).querySelectorAll('select.form-select').forEach(enhanceSelect);
    }

    document.addEventListener('click', function() { closeAll(null); });
    document.addEventListener('DOMContentLoaded', function() {
        scan(document);
        const bodyObs = new MutationObserver(function(muts) {
            muts.forEach(function(m) {
                m.addedNodes.forEach(function(node) {
                    if (node.nodeType === 1) scan(node);
                });
            });
        });
        bodyObs.observe(document.body, { childList: true, subtree: true });
    });
})();

(function() {
    function closeAllTimes(except) {
        document.querySelectorAll('.custom-time.open').forEach(function(el) {
            if (el !== except) el.classList.remove('open');
        });
    }

    function pad(n) { return String(n).padStart(2, '0'); }

    function parse24(val) {
        if (!val || !/^\d{2}:\d{2}/.test(val)) return null;
        const parts = val.split(':');
        const h24 = parseInt(parts[0], 10);
        const m = parseInt(parts[1], 10);
        const ampm = h24 >= 12 ? 'PM' : 'AM';
        let h12 = h24 % 12;
        if (h12 === 0) h12 = 12;
        return { h24, h12, m, ampm };
    }

    function to24(h12, m, ampm) {
        let h24 = h12 % 12;
        if (ampm === 'PM') h24 += 12;
        return pad(h24) + ':' + pad(m);
    }

    function enhanceTime(input) {
        if (!input || input.dataset.ctEnhanced === '1') return;
        if (input.closest('template')) return;
        input.dataset.ctEnhanced = '1';

        const wrap = document.createElement('div');
        wrap.className = 'custom-time';

        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'custom-time-btn';
        const labelSpan = document.createElement('span');
        const icon = document.createElement('i');
        icon.className = 'bi bi-clock';
        btn.appendChild(labelSpan);
        btn.appendChild(icon);

        const menu = document.createElement('div');
        menu.className = 'custom-time-menu';

        const cols = document.createElement('div');
        cols.className = 'custom-time-cols';

        const colH = document.createElement('div');
        colH.className = 'custom-time-col';
        colH.innerHTML = '<div class="custom-time-col-head">Hora</div>';

        const colM = document.createElement('div');
        colM.className = 'custom-time-col';
        colM.innerHTML = '<div class="custom-time-col-head">Min</div>';

        const colP = document.createElement('div');
        colP.className = 'custom-time-col';
        colP.innerHTML = '<div class="custom-time-col-head">AM/PM</div>';

        cols.appendChild(colH);
        cols.appendChild(colM);
        cols.appendChild(colP);

        const foot = document.createElement('div');
        foot.className = 'custom-time-foot';
        const btnNow = document.createElement('button');
        btnNow.type = 'button';
        btnNow.className = 'custom-time-action';
        btnNow.textContent = 'Ahora';
        const btnClear = document.createElement('button');
        btnClear.type = 'button';
        btnClear.className = 'custom-time-action';
        btnClear.textContent = 'Limpiar';
        foot.appendChild(btnNow);
        foot.appendChild(btnClear);

        menu.appendChild(cols);
        menu.appendChild(foot);

        input.parentNode.insertBefore(wrap, input);
        wrap.appendChild(input);
        input.classList.add('custom-select-native');
        wrap.appendChild(btn);
        wrap.appendChild(menu);

        let selH12 = 12, selM = 0, selAmpm = 'AM';

        function setVal(val) {
            input.value = val;
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));
            sync();
        }

        function sync() {
            const parsed = parse24(input.value);
            if (parsed) {
                selH12 = parsed.h12;
                selM = parsed.m;
                selAmpm = parsed.ampm;
                labelSpan.textContent = pad(parsed.h12) + ':' + pad(parsed.m) + ' ' + (parsed.ampm === 'AM' ? 'a. m.' : 'p. m.');
                btn.classList.remove('is-empty');
            } else {
                const now = new Date();
                const np = parse24(pad(now.getHours()) + ':' + pad(now.getMinutes()));
                selH12 = np.h12; selM = np.m; selAmpm = np.ampm;
                labelSpan.textContent = '--:-- -----';
                btn.classList.add('is-empty');
            }

            colH.querySelectorAll('.custom-time-opt').forEach(function(n) { n.remove(); });
            for (let h = 1; h <= 12; h++) {
                const b = document.createElement('button');
                b.type = 'button';
                b.className = 'custom-time-opt' + (parsed && parsed.h12 === h ? ' active' : '');
                b.textContent = pad(h);
                b.addEventListener('click', function(e) {
                    e.stopPropagation();
                    selH12 = h;
                    setVal(to24(selH12, selM, selAmpm));
                });
                colH.appendChild(b);
            }

            colM.querySelectorAll('.custom-time-opt').forEach(function(n) { n.remove(); });
            for (let m = 0; m < 60; m++) {
                const b = document.createElement('button');
                b.type = 'button';
                b.className = 'custom-time-opt' + (parsed && parsed.m === m ? ' active' : '');
                b.textContent = pad(m);
                b.addEventListener('click', function(e) {
                    e.stopPropagation();
                    selM = m;
                    setVal(to24(selH12, selM, selAmpm));
                });
                colM.appendChild(b);
            }

            colP.querySelectorAll('.custom-time-opt').forEach(function(n) { n.remove(); });
            [['AM', 'a. m.'], ['PM', 'p. m.']].forEach(function(pair) {
                const b = document.createElement('button');
                b.type = 'button';
                b.className = 'custom-time-opt' + (parsed && parsed.ampm === pair[0] ? ' active' : '');
                b.textContent = pair[1];
                b.addEventListener('click', function(e) {
                    e.stopPropagation();
                    selAmpm = pair[0];
                    setVal(to24(selH12, selM, selAmpm));
                });
                colP.appendChild(b);
            });
        }

        btnNow.addEventListener('click', function(e) {
            e.stopPropagation();
            const now = new Date();
            setVal(pad(now.getHours()) + ':' + pad(now.getMinutes()));
            wrap.classList.remove('open');
        });

        btnClear.addEventListener('click', function(e) {
            e.stopPropagation();
            setVal('');
            wrap.classList.remove('open');
        });

        btn.addEventListener('click', function(e) {
            e.stopPropagation();
            const willOpen = !wrap.classList.contains('open');
            closeAllTimes(wrap);
            document.querySelectorAll('.custom-select.open').forEach(function(el) { el.classList.remove('open'); });
            if (willOpen) {
                sync();
                wrap.classList.add('open');
                menu.style.left = '';
                menu.style.right = '';
                const margin = 12;
                const vw = window.innerWidth;
                const rect = wrap.getBoundingClientRect();
                const mw = menu.offsetWidth || 220;
                let left = rect.left;
                if (left + mw > vw - margin) left = vw - margin - mw;
                if (left < margin) left = margin;
                menu.style.left = Math.round(left - rect.left) + 'px';
                menu.querySelectorAll('.custom-time-opt.active').forEach(function(act) {
                    act.scrollIntoView({ block: 'nearest' });
                });
            } else {
                wrap.classList.remove('open');
            }
        });

        input.addEventListener('change', sync);
        sync();
    }

    document.addEventListener('click', function() { closeAllTimes(null); });
    document.addEventListener('DOMContentLoaded', function() {
        document.querySelectorAll('input[type="time"]').forEach(enhanceTime);
    });
})();

(function() {
    const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
    const DIAS = ['DO', 'LU', 'MA', 'MI', 'JU', 'VI', 'SA'];

    function closeAllDates(except) {
        document.querySelectorAll('.custom-date.open').forEach(function(el) {
            if (el !== except) el.classList.remove('open');
        });
    }

    function pad(n) { return String(n).padStart(2, '0'); }

    function parseISO(val) {
        if (!val || !/^\d{4}-\d{2}-\d{2}$/.test(val)) return null;
        const p = val.split('-');
        return { y: parseInt(p[0], 10), m: parseInt(p[1], 10) - 1, d: parseInt(p[2], 10) };
    }

    function toISO(y, m, d) {
        return y + '-' + pad(m + 1) + '-' + pad(d);
    }

    function enhanceDate(input) {
        if (!input || input.dataset.cdEnhanced === '1') return;
        if (input.closest('template')) return;
        input.dataset.cdEnhanced = '1';

        const wrap = document.createElement('div');
        wrap.className = 'custom-date';

        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'custom-date-btn';
        const labelSpan = document.createElement('span');
        const icon = document.createElement('i');
        icon.className = 'bi bi-calendar3';
        btn.appendChild(labelSpan);
        btn.appendChild(icon);

        const menu = document.createElement('div');
        menu.className = 'custom-date-menu';

        const head = document.createElement('div');
        head.className = 'custom-date-head';
        const monthLabel = document.createElement('span');
        monthLabel.className = 'custom-date-month';
        const nav = document.createElement('div');
        nav.className = 'custom-date-nav';
        const btnPrev = document.createElement('button');
        btnPrev.type = 'button';
        btnPrev.innerHTML = '<i class="bi bi-chevron-left"></i>';
        const btnNext = document.createElement('button');
        btnNext.type = 'button';
        btnNext.innerHTML = '<i class="bi bi-chevron-right"></i>';
        nav.appendChild(btnPrev);
        nav.appendChild(btnNext);
        head.appendChild(monthLabel);
        head.appendChild(nav);

        const weekdays = document.createElement('div');
        weekdays.className = 'custom-date-weekdays';
        DIAS.forEach(function(d) {
            const s = document.createElement('span');
            s.textContent = d;
            weekdays.appendChild(s);
        });

        const grid = document.createElement('div');
        grid.className = 'custom-date-grid';

        const foot = document.createElement('div');
        foot.className = 'custom-time-foot';
        const btnToday = document.createElement('button');
        btnToday.type = 'button';
        btnToday.className = 'custom-time-action';
        btnToday.textContent = 'Hoy';
        const btnClear = document.createElement('button');
        btnClear.type = 'button';
        btnClear.className = 'custom-time-action';
        btnClear.textContent = 'Borrar';
        foot.appendChild(btnToday);
        foot.appendChild(btnClear);

        menu.appendChild(head);
        menu.appendChild(weekdays);
        menu.appendChild(grid);
        menu.appendChild(foot);

        input.parentNode.insertBefore(wrap, input);
        wrap.appendChild(input);
        input.classList.add('custom-select-native');
        wrap.appendChild(btn);
        wrap.appendChild(menu);

        const now = new Date();
        let viewY = now.getFullYear();
        let viewM = now.getMonth();

        function setVal(val) {
            input.value = val;
            input.dispatchEvent(new Event('input', { bubbles: true }));
            input.dispatchEvent(new Event('change', { bubbles: true }));
            sync();
        }

        function renderCalendar() {
            monthLabel.textContent = MESES[viewM] + ' de ' + viewY;
            grid.innerHTML = '';

            const selected = parseISO(input.value);
            const todayY = now.getFullYear(), todayM = now.getMonth(), todayD = now.getDate();

            const firstDay = new Date(viewY, viewM, 1).getDay();
            const daysInMonth = new Date(viewY, viewM + 1, 0).getDate();
            const prevDays = new Date(viewY, viewM, 0).getDate();

            for (let i = firstDay - 1; i >= 0; i--) {
                const d = prevDays - i;
                const py = viewM === 0 ? viewY - 1 : viewY;
                const pm = viewM === 0 ? 11 : viewM - 1;
                addDayBtn(py, pm, d, true);
            }
            for (let d = 1; d <= daysInMonth; d++) {
                addDayBtn(viewY, viewM, d, false);
            }
            const totalCells = firstDay + daysInMonth;
            const rem = (7 - (totalCells % 7)) % 7;
            for (let d = 1; d <= rem; d++) {
                const ny = viewM === 11 ? viewY + 1 : viewY;
                const nm = viewM === 11 ? 0 : viewM + 1;
                addDayBtn(ny, nm, d, true);
            }

            function addDayBtn(y, m, d, isOther) {
                const minISO = input.getAttribute('min') || '';
                const iso = toISO(y, m, d);
                const isDisabled = Boolean(minISO && iso < minISO);
                const b = document.createElement('button');
                b.type = 'button';
                b.className = 'custom-date-day';
                if (isOther) b.classList.add('other-month');
                if (y === todayY && m === todayM && d === todayD) b.classList.add('today');
                if (selected && selected.y === y && selected.m === m && selected.d === d) b.classList.add('active');
                if (isDisabled) {
                    b.disabled = true;
                    b.classList.add('disabled');
                }
                b.textContent = d;
                b.addEventListener('click', function(e) {
                    e.stopPropagation();
                    if (isDisabled) return;
                    viewY = y; viewM = m;
                    setVal(iso);
                    wrap.classList.remove('open');
                });
                grid.appendChild(b);
            }
        }

        function sync() {
            const parsed = parseISO(input.value);
            if (parsed) {
                const dt = new Date(parsed.y, parsed.m, parsed.d);
                const diasShort = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb'];
                labelSpan.textContent = diasShort[dt.getDay()] + ', ' + pad(parsed.d) + ' ' + MESES[parsed.m].slice(0, 3) + ' ' + parsed.y;
                btn.classList.remove('is-empty');
            } else {
                labelSpan.textContent = 'Seleccionar';
                btn.classList.add('is-empty');
            }
            renderCalendar();
        }

        btnPrev.addEventListener('click', function(e) {
            e.stopPropagation();
            viewM--;
            if (viewM < 0) { viewM = 11; viewY--; }
            renderCalendar();
        });

        btnNext.addEventListener('click', function(e) {
            e.stopPropagation();
            viewM++;
            if (viewM > 11) { viewM = 0; viewY++; }
            renderCalendar();
        });

        btnToday.addEventListener('click', function(e) {
            e.stopPropagation();
            const t = new Date();
            viewY = t.getFullYear(); viewM = t.getMonth();
            setVal(toISO(viewY, viewM, t.getDate()));
            wrap.classList.remove('open');
        });

        btnClear.addEventListener('click', function(e) {
            e.stopPropagation();
            setVal('');
            wrap.classList.remove('open');
        });

        btn.addEventListener('click', function(e) {
            e.stopPropagation();
            const willOpen = !wrap.classList.contains('open');
            closeAllDates(wrap);
            document.querySelectorAll('.custom-select.open, .custom-time.open').forEach(function(el) { el.classList.remove('open'); });
            if (willOpen) {
                const p = parseISO(input.value);
                if (p) { viewY = p.y; viewM = p.m; }
                sync();
                wrap.classList.add('open');
                menu.style.left = '';
                menu.style.right = '';
                const margin = 12;
                const vw = window.innerWidth;
                const rect = wrap.getBoundingClientRect();
                const mw = menu.offsetWidth || 280;
                let left = rect.left;
                if (left + mw > vw - margin) left = vw - margin - mw;
                if (left < margin) left = margin;
                menu.style.left = Math.round(left - rect.left) + 'px';
            } else {
                wrap.classList.remove('open');
            }
        });

        input.addEventListener('change', sync);
        sync();
    }

    document.addEventListener('click', function() { closeAllDates(null); });
    document.addEventListener('DOMContentLoaded', function() {
        document.querySelectorAll('input[type="date"]').forEach(enhanceDate);
    });
})();

(function() {
    const tipEl = document.createElement('div');
    tipEl.className = 'centinela-tooltip';
    tipEl.setAttribute('role', 'tooltip');
    document.body.appendChild(tipEl);

    let activeTarget = null;

    function getTipTarget(node) {
        if (!node || node.nodeType !== 1) return null;
        return node.closest('[title], [data-tip]');
    }

    function positionTip(target) {
        const rect = target.getBoundingClientRect();
        const tipRect = tipEl.getBoundingClientRect();
        const gap = 8;

        let top = rect.top - tipRect.height - gap;
        if (top < 8) {
            top = rect.bottom + gap;
        }

        let left = rect.left + (rect.width - tipRect.width) / 2;
        left = Math.max(8, Math.min(left, window.innerWidth - tipRect.width - 8));

        tipEl.style.top = Math.round(top) + 'px';
        tipEl.style.left = Math.round(left) + 'px';
    }

    function showTip(target) {
        if (!target) return;
        if (target.hasAttribute('title')) {
            const val = target.getAttribute('title');
            if (val) target.setAttribute('data-tip', val);
            target.removeAttribute('title');
        }
        const text = target.getAttribute('data-tip');
        if (!text) return;

        activeTarget = target;
        tipEl.textContent = text;
        tipEl.classList.add('show');
        positionTip(target);
    }

    function hideTip() {
        activeTarget = null;
        tipEl.classList.remove('show');
    }

    document.addEventListener('mouseover', function(e) {
        const target = getTipTarget(e.target);
        if (target) {
            if (target !== activeTarget) showTip(target);
        } else if (activeTarget) {
            hideTip();
        }
    });

    document.addEventListener('mouseout', function(e) {
        if (!activeTarget) return;
        const related = getTipTarget(e.relatedTarget);
        if (!related || related !== activeTarget) hideTip();
    });

    document.addEventListener('focusin', function(e) {
        const target = getTipTarget(e.target);
        if (target) showTip(target);
    });

    document.addEventListener('focusout', hideTip);
    document.addEventListener('mousedown', hideTip);
    window.addEventListener('scroll', hideTip, true);
})();

(function() {
    let activeForm = null;
    let firstInvalidHandled = false;
    let resetTimer = null;

    function getVisualTarget(field) {
        const custom = field.closest('.custom-select, .custom-time, .custom-date');
        if (custom) {
            return custom.querySelector('.custom-select-btn, .custom-time-btn, .custom-date-btn') || custom;
        }
        return field;
    }

    function clearFieldError(field) {
        const visual = getVisualTarget(field);
        visual.classList.remove('centinela-invalid');
        const container = visual.closest('.custom-select, .custom-time, .custom-date') || visual;
        const next = container.nextElementSibling;
        if (next && next.classList.contains('centinela-field-error')) {
            next.remove();
        }
    }

    function getSpanishMessage(field) {
        const v = field.validity;
        if (v.valueMissing) {
            return field.tagName === 'SELECT'
                ? 'Selecciona una opción de la lista.'
                : 'Este campo es obligatorio.';
        }
        if (v.typeMismatch) return 'Ingresa un formato válido.';
        if (v.rangeUnderflow) return 'El valor es menor al permitido.';
        if (v.rangeOverflow) return 'El valor supera el máximo permitido.';
        return field.validationMessage || 'Revisa este campo.';
    }

    function showFieldError(field, isFirst) {
        clearFieldError(field);
        const visual = getVisualTarget(field);
        visual.classList.add('centinela-invalid');

        const msg = document.createElement('div');
        msg.className = 'centinela-field-error';
        msg.innerHTML = '<i class="bi bi-exclamation-circle-fill"></i><span></span>';
        msg.querySelector('span').textContent = getSpanishMessage(field);

        const anchor = visual.closest('.custom-select, .custom-time, .custom-date') || visual;
        anchor.insertAdjacentElement('afterend', msg);

        if (isFirst) {
            visual.scrollIntoView({ behavior: 'smooth', block: 'center' });
            if (typeof visual.focus === 'function') {
                try { visual.focus({ preventScroll: true }); } catch (err) {}
            }
        }
    }

    document.addEventListener('invalid', function(e) {
        e.preventDefault();
        const field = e.target;
        if (!field || !field.form) return;

        if (activeForm !== field.form) {
            activeForm = field.form;
            firstInvalidHandled = false;
        }
        clearTimeout(resetTimer);
        resetTimer = setTimeout(function() {
            activeForm = null;
            firstInvalidHandled = false;
        }, 50);

        const isFirst = !firstInvalidHandled;
        firstInvalidHandled = true;
        showFieldError(field, isFirst);
    }, true);

    document.addEventListener('input', function(e) {
        if (e.target && e.target.matches('input, textarea, select')) {
            if (e.target.checkValidity()) clearFieldError(e.target);
        }
    }, true);

    document.addEventListener('change', function(e) {
        if (e.target && e.target.matches('input, textarea, select')) {
            if (e.target.checkValidity()) clearFieldError(e.target);
        }
    }, true);
})();

(function() {
    window.centinelaConfirm = function({ title = 'Confirmar acción', message = '', confirmText = 'Confirmar', danger = true } = {}) {
        return new Promise(function(resolve) {
            const modalEl = document.getElementById('centinelaConfirmModal');
            const titleEl = document.getElementById('centinelaConfirmTitle');
            const msgEl = document.getElementById('centinelaConfirmMsg');
            const okBtn = document.getElementById('centinelaConfirmOk');
            if (!modalEl || !okBtn || !window.bootstrap) {
                resolve(window.confirm(message || title));
                return;
            }
            if (titleEl) {
                const span = titleEl.querySelector('span');
                const icon = document.getElementById('centinelaConfirmIcon');
                if (span) span.textContent = title;
                if (icon) {
                    icon.className = danger
                        ? 'bi bi-exclamation-triangle-fill text-danger'
                        : 'bi bi-question-circle-fill text-warning';
                }
            }
            if (msgEl) msgEl.textContent = message;
            okBtn.textContent = confirmText;
            okBtn.className = danger ? 'btn btn-danger' : 'btn btn-warning';

            const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
            let decided = false;

            function onOk() {
                decided = true;
                cleanup();
                modal.hide();
                resolve(true);
            }
            function onHidden() {
                if (!decided) {
                    cleanup();
                    resolve(false);
                }
            }
            function cleanup() {
                okBtn.removeEventListener('click', onOk);
                modalEl.removeEventListener('hidden.bs.modal', onHidden);
            }

            okBtn.addEventListener('click', onOk);
            modalEl.addEventListener('hidden.bs.modal', onHidden);
            modal.show();
        });
    };

    document.addEventListener('submit', async function(e) {
        const form = e.target;
        if (!form || !form.matches('form[data-confirm]')) return;
        if (form.dataset.confirmBypass === '1') {
            delete form.dataset.confirmBypass;
            return;
        }
        e.preventDefault();
        const ok = await window.centinelaConfirm({
            title: form.dataset.confirmTitle || 'Confirmar acción',
            message: form.dataset.confirm,
            confirmText: form.dataset.confirmBtn || 'Confirmar',
            danger: form.dataset.confirmDanger !== '0',
        });
        if (ok) {
            form.dataset.confirmBypass = '1';
            if (typeof form.requestSubmit === 'function') {
                form.requestSubmit();
            } else {
                form.submit();
            }
        }
    });
})();
