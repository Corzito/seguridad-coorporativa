(function() {
    function showHotToast(msg, level = 'success') {
        let stack = document.getElementById('toastStack');
        if (!stack) {
            stack = document.createElement('div');
            stack.id = 'toastStack';
            stack.className = 'centinela-toast-stack';
            document.body.appendChild(stack);
        }
        const bsLevel = level === 'error' ? 'danger' : (level || 'info');
        const iconMap = {
            success: 'bi-check-circle-fill',
            danger: 'bi-exclamation-triangle-fill',
            warning: 'bi-exclamation-circle-fill',
            info: 'bi-info-circle-fill',
        };
        const icon = iconMap[bsLevel] || iconMap.info;
        const el = document.createElement('div');
        el.className = `alert alert-${bsLevel} alert-dismissible fade show d-flex align-items-center mb-0`;
        el.setAttribute('role', 'alert');
        el.innerHTML = `<i class="bi ${icon} me-2 fs-5"></i><div class="flex-grow-1"></div><button type="button" class="btn-close ms-2" data-bs-dismiss="alert" aria-label="Cerrar"></button>`;
        el.querySelector('.flex-grow-1').textContent = msg;
        stack.appendChild(el);
        setTimeout(function() {
            if (window.bootstrap) {
                bootstrap.Alert.getOrCreateInstance(el).close();
            } else {
                el.remove();
            }
        }, 3200);
    }

    function updateObjetivoCell(row, objetivoTexto, descripcion) {
        if (!row) return;
        const cell = row.querySelector('.mant-objetivo-cell');
        if (!cell) return;
        cell.innerHTML = '';

        const titleDiv = document.createElement('div');
        titleDiv.className = 'mant-objetivo-title';
        titleDiv.textContent = objetivoTexto || '—';
        cell.appendChild(titleDiv);

        if (descripcion) {
            const small = document.createElement('small');
            small.className = 'text-app-mute mant-descripcion-text';
            const truncated = descripcion.length > 120 ? descripcion.slice(0, 119) + '…' : descripcion;
            const lines = truncated.split(/\r?\n/);
            lines.forEach((line, idx) => {
                if (idx > 0) small.appendChild(document.createElement('br'));
                small.appendChild(document.createTextNode(line));
            });
            cell.appendChild(small);
        }
    }

    let activeObsRow = null;
    let activeObsObjetivo = '';

    function openObservacionModal(row, data) {
        const modalEl = document.getElementById('modalMantObservacion');
        const formEl = document.getElementById('mantObservacionForm');
        const objetivoEl = document.getElementById('mantObsObjetivo');
        const textareaEl = document.getElementById('mantObsTextarea');
        const prevWrap = document.getElementById('mantObsPrevWrap');
        const prevText = document.getElementById('mantObsPrevText');
        if (!modalEl || !formEl || !window.bootstrap) return;

        activeObsRow = row;
        activeObsObjetivo = data.objetivo_texto || '';
        formEl.setAttribute('action', data.observacion_url || '');
        if (objetivoEl) objetivoEl.textContent = data.objetivo_texto || '—';
        if (textareaEl) textareaEl.value = '';

        if (prevWrap && prevText) {
            if (data.descripcion && data.descripcion.trim()) {
                prevText.textContent = data.descripcion;
                prevWrap.classList.remove('d-none');
            } else {
                prevText.textContent = '';
                prevWrap.classList.add('d-none');
            }
        }

        const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
        modal.show();
        modalEl.addEventListener('shown.bs.modal', function onShown() {
            modalEl.removeEventListener('shown.bs.modal', onShown);
            if (textareaEl) textareaEl.focus();
        });
    }

    document.addEventListener('submit', async function(e) {
        const form = e.target.closest('.mant-complete-form');
        if (!form) return;
        e.preventDefault();

        const btn = form.querySelector('button[type="submit"]');
        if (btn) btn.disabled = true;

        try {
            const csrf = form.querySelector('input[name="csrfmiddlewaretoken"]')?.value || '';
            const res = await fetch(form.getAttribute('action'), {
                method: 'POST',
                headers: {
                    'X-CSRFToken': csrf,
                    'X-Requested-With': 'XMLHttpRequest',
                },
                body: new FormData(form),
            });
            const data = await res.json();
            if (!data || !data.ok) {
                if (btn) btn.disabled = false;
                showHotToast((data && data.error) || 'No se pudo completar el mantenimiento.', 'error');
                return;
            }

            const row = form.closest('tr');
            if (row) {
                const cells = row.querySelectorAll('td');
                const estadoCell = cells.length >= 2 ? cells[cells.length - 2] : null;
                if (estadoCell) {
                    estadoCell.innerHTML = '<span class="audit-badge audit-LOGIN"><i class="bi bi-check-circle"></i> Completado</span>';
                }
                form.remove();
            }

            if (data.kpis) {
                const setTxt = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
                setTxt('kpiMantTotal', data.kpis.total);
                setTxt('kpiMantProximos', data.kpis.proximos);
                setTxt('kpiMantVencidos', data.kpis.vencidos);
                setTxt('kpiMantCompletados', data.kpis.completados);
            }
            if (data.message) showHotToast(data.message, 'success');

            if (data.observacion_url) {
                openObservacionModal(row, data);
            }
        } catch (err) {
            console.error(err);
            if (btn) btn.disabled = false;
            showHotToast('Error de conexión al completar el mantenimiento.', 'error');
        }
    });

    document.addEventListener('submit', async function(e) {
        const form = e.target.closest('#mantObservacionForm');
        if (!form) return;
        e.preventDefault();

        const textareaEl = document.getElementById('mantObsTextarea');
        const observacion = (textareaEl?.value || '').trim();
        if (!observacion) {
            showHotToast('Escribe una observación antes de guardar.', 'warning');
            if (textareaEl) textareaEl.focus();
            return;
        }

        const submitBtn = document.getElementById('mantObsSubmitBtn');
        const originalHtml = submitBtn ? submitBtn.innerHTML : '';
        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>Guardando...';
        }

        try {
            const csrf = form.querySelector('input[name="csrfmiddlewaretoken"]')?.value || '';
            const res = await fetch(form.getAttribute('action'), {
                method: 'POST',
                headers: {
                    'X-CSRFToken': csrf,
                    'X-Requested-With': 'XMLHttpRequest',
                },
                body: new FormData(form),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok || !data.ok) {
                showHotToast(data.error || 'No se pudo guardar la observación.', 'error');
                return;
            }

            if (activeObsRow) {
                updateObjetivoCell(activeObsRow, data.objetivo_texto || activeObsObjetivo, data.descripcion || '');
            }

            const modalEl = document.getElementById('modalMantObservacion');
            if (modalEl && window.bootstrap) {
                bootstrap.Modal.getOrCreateInstance(modalEl).hide();
            }
            if (textareaEl) textareaEl.value = '';
            showHotToast(data.message || 'Observación guardada correctamente.', 'success');
        } catch (err) {
            console.error(err);
            showHotToast('Error de conexión al guardar la observación.', 'error');
        } finally {
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.innerHTML = originalHtml;
            }
        }
    });
})();
