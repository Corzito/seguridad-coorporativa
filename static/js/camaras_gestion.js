(function() {
    function getCsrfToken() {
        const inp = document.querySelector('input[name="csrfmiddlewaretoken"]');
        if (inp) return inp.value;
        const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return m ? decodeURIComponent(m[1]) : '';
    }
    async function toggleCamRow(row, url) {
        if (!row || !url) return;
        const badge = row.querySelector('.cam-status-toggle');
        const actionBtn = row.querySelector('.cam-toggle-form button');
        if (badge) badge.disabled = true;
        if (actionBtn) actionBtn.disabled = true;
        try {
            const res = await fetch(url, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': getCsrfToken(),
                    'X-Requested-With': 'XMLHttpRequest',
                },
            });
            const data = await res.json();
            if (data && data.ok) {
                if (badge) {
                    badge.classList.toggle('audit-LOGIN', data.activo);
                    badge.classList.toggle('audit-ELIMINAR_USUARIO', !data.activo);
                    badge.title = data.activo ? 'Clic para desactivar' : 'Clic para activar';
                    badge.innerHTML = data.activo
                        ? '<i class="bi bi-check-circle"></i> Operativa'
                        : '<i class="bi bi-slash-circle"></i> Desactivada';
                }
                if (actionBtn) {
                    actionBtn.classList.toggle('is-amber', data.activo);
                    actionBtn.classList.toggle('is-green', !data.activo);
                    actionBtn.title = data.activo ? 'Desactivar' : 'Activar';
                    actionBtn.innerHTML = data.activo
                        ? '<i class="bi bi-toggle-on"></i>'
                        : '<i class="bi bi-toggle-off"></i>';
                }
                const chk = row.querySelector('.cam-select-check');
                if (chk) {
                    chk.dataset.activo = data.activo ? '1' : '0';
                    updateCamBar();
                }
                const kAct = document.getElementById('kpiActivas');
                const kInact = document.getElementById('kpiInactivas');
                if (kAct && typeof data.total_activas === 'number') kAct.textContent = data.total_activas;
                if (kInact && typeof data.total_inactivas === 'number') kInact.textContent = data.total_inactivas;
            }
        } catch (err) {
            console.error(err);
        } finally {
            if (badge) badge.disabled = false;
            if (actionBtn) actionBtn.disabled = false;
        }
    }
    document.addEventListener('click', function(e) {
        const badge = e.target.closest('.cam-status-toggle');
        if (badge) {
            e.preventDefault();
            toggleCamRow(badge.closest('tr'), badge.dataset.url);
        }
    });
    document.addEventListener('submit', function(e) {
        const form = e.target.closest('.cam-toggle-form');
        if (form) {
            e.preventDefault();
            toggleCamRow(form.closest('tr'), form.getAttribute('action'));
        }
    });

    function getCamChecks() {
        return Array.from(document.querySelectorAll('#camarasTableWrap .cam-select-check'));
    }
    function updateCamBar() {
        const checks = getCamChecks();
        const selected = checks.filter(c => c.checked);
        const inactivos = selected.filter(c => c.dataset.activo === '0');
        const activos = selected.filter(c => c.dataset.activo === '1');
        const bar = document.getElementById('camFloatingBar');
        const countEl = document.getElementById('camSelectedCount');
        const actBtn = document.getElementById('camActivateBtn');
        const actCount = document.getElementById('camActivateCount');
        const deactBtn = document.getElementById('camDeactivateBtn');
        const deactCount = document.getElementById('camDeactivateCount');
        const delCount = document.getElementById('camDeleteCount');
        const selectAll = document.getElementById('camSelectAll');

        if (countEl) countEl.textContent = selected.length;
        if (delCount) delCount.textContent = selected.length;
        if (bar) bar.style.display = selected.length > 0 ? 'flex' : 'none';
        if (actBtn) {
            actBtn.style.display = inactivos.length > 0 ? 'inline-flex' : 'none';
            if (actCount) actCount.textContent = inactivos.length;
        }
        if (deactBtn) {
            deactBtn.style.display = activos.length > 0 ? 'inline-flex' : 'none';
            if (deactCount) deactCount.textContent = activos.length;
        }
        if (selectAll) {
            selectAll.checked = checks.length > 0 && selected.length === checks.length;
            selectAll.indeterminate = selected.length > 0 && selected.length < checks.length;
        }
    }
    document.addEventListener('change', function(e) {
        if (e.target && e.target.id === 'camSelectAll') {
            getCamChecks().forEach(c => { c.checked = e.target.checked; });
            updateCamBar();
        } else if (e.target && e.target.classList && e.target.classList.contains('cam-select-check')) {
            updateCamBar();
        }
    });
    window.clearCamSelection = function() {
        getCamChecks().forEach(c => { c.checked = false; });
        updateCamBar();
    };
    window.submitCamBulkAction = async function(accion) {
        const selected = getCamChecks().filter(c => c.checked);
        let targets = selected;
        if (accion === 'activar') targets = selected.filter(c => c.dataset.activo === '0');
        if (accion === 'desactivar') targets = selected.filter(c => c.dataset.activo === '1');
        if (!targets.length) return;

        if (accion === 'eliminar') {
            const ok = window.centinelaConfirm
                ? await window.centinelaConfirm({
                    title: 'Eliminar cámaras',
                    message: `¿Eliminar definitivamente ${targets.length} cámara(s) seleccionada(s)? Esta acción no se puede deshacer.`,
                    confirmText: 'Sí, eliminar',
                    danger: true
                })
                : true;
            if (!ok) return;
        }

        const form = document.getElementById('camBulkForm');
        const accionInp = document.getElementById('camBulkAccion');
        const wrap = document.getElementById('camBulkInputs');
        if (!form || !accionInp || !wrap) return;
        accionInp.value = accion;
        wrap.innerHTML = '';
        targets.forEach(c => {
            const inp = document.createElement('input');
            inp.type = 'hidden';
            inp.name = 'camaras_ids';
            inp.value = c.value;
            wrap.appendChild(inp);
        });
        form.submit();
    };
})();
