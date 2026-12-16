(function() {
    function showHotToast(msg) {
        let stack = document.getElementById('toastStack');
        if (!stack) {
            stack = document.createElement('div');
            stack.id = 'toastStack';
            stack.className = 'centinela-toast-stack';
            document.body.appendChild(stack);
        }
        const el = document.createElement('div');
        el.className = 'alert alert-success alert-dismissible fade show d-flex align-items-center mb-0';
        el.setAttribute('role', 'alert');
        el.innerHTML = `<i class="bi bi-check-circle-fill me-2 fs-5"></i><div class="flex-grow-1"></div><button type="button" class="btn-close ms-2" data-bs-dismiss="alert" aria-label="Cerrar"></button>`;
        el.querySelector('.flex-grow-1').textContent = msg;
        stack.appendChild(el);
        setTimeout(function() {
            if (window.bootstrap) {
                bootstrap.Alert.getOrCreateInstance(el).close();
            } else {
                el.remove();
            }
        }, 3000);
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

                const tbody = row.closest('tbody');
                const filtro = new URLSearchParams(window.location.search).get('estado') || '';
                if (data.nuevo && tbody && filtro !== 'COMPLETADO' && filtro !== 'vencidos' && filtro !== 'proximos') {
                    const hasRowNum = cells.length === 6;
                    const newTr = document.createElement('tr');
                    let html = '';
                    if (hasRowNum) {
                        html += `<td class="ct-num-col">${tbody.querySelectorAll('tr').length + 1}</td>`;
                    }
                    const esc = (s) => {
                        const d = document.createElement('div');
                        d.textContent = s || '';
                        return d.innerHTML;
                    };
                    const descHtml = data.nuevo.descripcion ? `<br><small class="text-app-mute">${esc(data.nuevo.descripcion.slice(0, 50))}</small>` : '';
                    html += `
                        <td><small class="fw-semibold">${esc(data.nuevo.alcance_display)}</small></td>
                        <td>${esc(data.nuevo.objetivo_texto)}${descHtml}</td>
                        <td><small class="mono">${esc(data.nuevo.fecha_display)}</small></td>
                        <td><span class="audit-badge audit-LOGOUT"><i class="bi bi-calendar"></i> Programado</span></td>
                        <td>
                            <div class="d-flex gap-1 justify-content-center">
                                <form method="post" action="${data.nuevo.completar_url}" class="d-inline mant-complete-form">
                                    <input type="hidden" name="csrfmiddlewaretoken" value="${esc(csrf)}">
                                    <input type="hidden" name="reprogramar" value="on">
                                    <button type="submit" class="table-action-btn is-green" title="Completar y reprogramar +3 meses">
                                        <i class="bi bi-check-lg"></i>
                                    </button>
                                </form>
                                <form method="post" action="${data.nuevo.eliminar_url}" class="d-inline" data-confirm="¿Eliminar este mantenimiento?" data-confirm-title="Eliminar mantenimiento" data-confirm-btn="Sí, eliminar">
                                    <input type="hidden" name="csrfmiddlewaretoken" value="${esc(csrf)}">
                                    <button type="submit" class="table-action-btn is-red" title="Eliminar">
                                        <i class="bi bi-trash"></i>
                                    </button>
                                </form>
                            </div>
                        </td>`;
                    newTr.innerHTML = html;
                    tbody.appendChild(newTr);
                }
            }

            if (data.kpis) {
                const setTxt = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
                setTxt('kpiMantTotal', data.kpis.total);
                setTxt('kpiMantProximos', data.kpis.proximos);
                setTxt('kpiMantVencidos', data.kpis.vencidos);
                setTxt('kpiMantCompletados', data.kpis.completados);
            }
            if (data.message) showHotToast(data.message);
        } catch (err) {
            console.error(err);
            if (btn) btn.disabled = false;
        }
    });
})();
