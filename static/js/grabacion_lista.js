(function() {
    document.addEventListener('DOMContentLoaded', function() {
        const bar = document.getElementById('grabFloatingBar');
        if (bar && bar.parentElement !== document.body) {
            document.body.appendChild(bar);
        }
        updateGrabBar();
    });
    function getChecks() {
        return Array.from(document.querySelectorAll('.table-grabacion .grab-select-check'));
    }
    function updateGrabBar() {
        const checks = getChecks();
        let selected = checks.filter(c => c.checked);
        const activeGroup = selected.length > 0 ? selected[0].dataset.group : null;

        checks.forEach(c => {
            const incompatible = Boolean(activeGroup && c.dataset.group !== activeGroup);
            c.disabled = incompatible;
            if (incompatible) {
                c.checked = false;
                c.title = 'No puedes mezclar cámaras grabando con cámaras sin grabación activa';
            } else {
                c.title = '';
            }
            const row = c.closest('tr');
            if (row) row.classList.toggle('opacity-50', incompatible);
        });

        selected = checks.filter(c => c.checked);
        const enabledChecks = checks.filter(c => !c.disabled);
        const startTargets = selected.filter(c => c.dataset.startable === '1');
        const closeTargets = selected.filter(c => c.dataset.closable === '1');
        const bar = document.getElementById('grabFloatingBar');
        const countEl = document.getElementById('grabSelectedCount');
        const startBtn = document.getElementById('grabStartBtn');
        const startCount = document.getElementById('grabStartCount');
        const closeBtn = document.getElementById('grabCloseBtn');
        const closeCount = document.getElementById('grabCloseCount');
        const selectAll = document.getElementById('grabSelectAll');
        if (countEl) countEl.textContent = selected.length;
        if (bar) bar.style.display = selected.length > 0 ? 'flex' : 'none';
        if (startBtn) {
            startBtn.style.display = startTargets.length > 0 ? 'inline-flex' : 'none';
            if (startCount) startCount.textContent = startTargets.length;
        }
        if (closeBtn) {
            closeBtn.style.display = closeTargets.length > 0 ? 'inline-flex' : 'none';
            if (closeCount) closeCount.textContent = closeTargets.length;
        }
        if (selectAll) {
            selectAll.checked = enabledChecks.length > 0 && selected.length === enabledChecks.length;
            selectAll.indeterminate = selected.length > 0 && selected.length < enabledChecks.length;
        }
    }
    document.addEventListener('change', function(e) {
        if (e.target && e.target.id === 'grabSelectAll') {
            const checked = e.target.checked;
            const visible = getChecks().filter(c => c.closest('tr')?.style.display !== 'none');
            const selected = visible.filter(c => c.checked);
            const targetGroup = selected.length > 0
                ? selected[0].dataset.group
                : (visible[0]?.dataset.group || null);
            visible.forEach(c => {
                if (!checked) {
                    c.checked = false;
                } else if (!targetGroup || c.dataset.group === targetGroup) {
                    c.checked = true;
                }
            });
            updateGrabBar();
        } else if (e.target && e.target.classList.contains('grab-select-check')) {
            updateGrabBar();
        }
    });
    window.clearGrabSelection = function() {
        getChecks().forEach(c => { c.checked = false; });
        updateGrabBar();
    };
    window.openGrabMultipleModal = function() {
        const selected = getChecks().filter(c => c.checked && c.dataset.startable === '1');
        if (!selected.length) return;
        const wrap = document.getElementById('grabMultipleInputs');
        const countEl = document.getElementById('modalGrabCount');
        const fechaEl = document.getElementById('grabMultipleFecha');
        if (countEl) countEl.textContent = selected.length;
        if (wrap) {
            wrap.innerHTML = '';
            selected.forEach(c => {
                const inp = document.createElement('input');
                inp.type = 'hidden';
                inp.name = 'camaras_ids';
                inp.value = c.value;
                wrap.appendChild(inp);
            });
        }
        if (fechaEl && !fechaEl.value) {
            const now = new Date();
            const yyyy = now.getFullYear();
            const mm = String(now.getMonth() + 1).padStart(2, '0');
            const dd = String(now.getDate()).padStart(2, '0');
            fechaEl.value = `${yyyy}-${mm}-${dd}`;
            fechaEl.dispatchEvent(new Event('change', { bubbles: true }));
        }
        const modalEl = document.getElementById('modalGrabMultiple');
        if (modalEl && window.bootstrap) {
            bootstrap.Modal.getOrCreateInstance(modalEl).show();
        }
    };
    function showGrabToast(message, level = 'success') {
        if (!message) return;
        let stack = document.getElementById('toastStack');
        if (!stack) {
            stack = document.createElement('div');
            stack.className = 'centinela-toast-stack';
            stack.id = 'toastStack';
            const main = document.querySelector('main') || document.body;
            main.insertBefore(stack, main.firstChild);
        }
        const bsLevel = level === 'error' ? 'danger' : (level || 'info');
        const iconMap = {
            success: 'bi-check-circle-fill',
            danger: 'bi-exclamation-triangle-fill',
            warning: 'bi-exclamation-circle-fill',
            info: 'bi-info-circle-fill'
        };
        const icon = iconMap[bsLevel] || iconMap.info;
        const alertEl = document.createElement('div');
        alertEl.className = `alert alert-${bsLevel} alert-dismissible fade show d-flex align-items-center mb-0`;
        alertEl.setAttribute('role', 'alert');
        alertEl.innerHTML = `<i class="bi ${icon} me-2 fs-5"></i><div class="flex-grow-1"></div><button type="button" class="btn-close ms-2" data-bs-dismiss="alert" aria-label="Cerrar"></button>`;
        alertEl.querySelector('.flex-grow-1').textContent = message;
        stack.appendChild(alertEl);
        setTimeout(() => {
            if (window.bootstrap) {
                bootstrap.Alert.getOrCreateInstance(alertEl).close();
            } else {
                alertEl.remove();
            }
        }, 3500);
    }

    async function refreshGrabacionView() {
        const res = await fetch(window.location.href, {
            headers: { 'X-Requested-With': 'XMLHttpRequest' }
        });
        if (!res.ok) throw new Error('No se pudo actualizar la tabla.');
        const html = await res.text();
        const doc = new DOMParser().parseFromString(html, 'text/html');

        ['#grabacionKpiRow', '#grabacionListCard', '#grabacionPagination'].forEach(sel => {
            const nextEl = doc.querySelector(sel);
            const curEl = document.querySelector(sel);
            if (nextEl && curEl) {
                curEl.innerHTML = nextEl.innerHTML;
            }
        });

        const curList = document.querySelector('#grabacionListCard');
        if (curList && window.CentinelaTables) {
            window.CentinelaTables.initItemColumns(curList);
            window.CentinelaTables.initClientPagination(curList);
        }
        updateGrabBar();
    }

    let grabSubmitting = false;
    document.addEventListener('submit', async function(e) {
        const form = e.target;
        if (!form || form.id !== 'grabMultipleForm') return;
        e.preventDefault();
        if (grabSubmitting) return;
        const fechaEl = form.querySelector('input[name="fecha_inicio"]');
        if (!fechaEl || !fechaEl.value) {
            showGrabToast('Debes especificar la fecha de inicio.', 'error');
            return;
        }

        grabSubmitting = true;
        const submitBtn = form.querySelector('button[type="submit"]');
        const originalHtml = submitBtn ? submitBtn.innerHTML : '';
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>Guardando...';
        }

        try {
            const res = await fetch(form.action, {
                method: 'POST',
                headers: {
                    'X-Requested-With': 'XMLHttpRequest',
                    'Accept': 'application/json'
                },
                body: new FormData(form)
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok || !data.ok) {
                showGrabToast(data.error || 'No se pudo iniciar la grabación.', 'error');
                return;
            }

            const modalEl = document.getElementById('modalGrabMultiple');
            if (modalEl && window.bootstrap) {
                bootstrap.Modal.getOrCreateInstance(modalEl).hide();
            }
            const obsEl = form.querySelector('textarea[name="observaciones"]');
            if (obsEl) obsEl.value = '';

            await refreshGrabacionView();
            showGrabToast(data.message || 'Grabación iniciada correctamente.', data.level || 'success');
        } catch (err) {
            showGrabToast('Error de conexión al guardar la grabación.', 'error');
        } finally {
            grabSubmitting = false;
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.innerHTML = originalHtml;
            }
        }
    });

    window.closeGrabMultiple = async function() {
        const selected = getChecks().filter(c => c.checked && c.dataset.closable === '1');
        if (!selected.length || grabSubmitting) return;
        const confirmed = window.centinelaConfirm
            ? await window.centinelaConfirm({
                title: 'Cerrar grabaciones',
                message: `¿Cerrar ${selected.length} registro(s) de grabación activo(s)? No podrás editarlos después.`,
                confirmText: 'Sí, cerrar',
                danger: true
            })
            : true;
        if (!confirmed) return;
        const form = document.getElementById('grabCloseMultipleForm');
        const wrap = document.getElementById('grabCloseMultipleInputs');
        if (!form || !wrap) return;
        wrap.innerHTML = '';
        selected.forEach(c => {
            const inp = document.createElement('input');
            inp.type = 'hidden';
            inp.name = 'camaras_ids';
            inp.value = c.value;
            wrap.appendChild(inp);
        });

        grabSubmitting = true;
        try {
            const res = await fetch(form.action, {
                method: 'POST',
                headers: {
                    'X-Requested-With': 'XMLHttpRequest',
                    'Accept': 'application/json'
                },
                body: new FormData(form)
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok || !data.ok) {
                showGrabToast(data.error || 'No se pudieron cerrar las grabaciones.', 'error');
                return;
            }
            await refreshGrabacionView();
            showGrabToast(data.message || 'Grabaciones cerradas correctamente.', data.level || 'success');
        } catch (err) {
            showGrabToast('Error de conexión al cerrar las grabaciones.', 'error');
        } finally {
            grabSubmitting = false;
        }
    };
})();
