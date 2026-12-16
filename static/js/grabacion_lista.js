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
    window.closeGrabMultiple = async function() {
        const selected = getChecks().filter(c => c.checked && c.dataset.closable === '1');
        if (!selected.length) return;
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
        form.submit();
    };
})();
