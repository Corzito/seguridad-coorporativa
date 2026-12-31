(function () {
    'use strict';

    const rootEl = document.getElementById('nvrsAppRoot');
    if (!rootEl) return;

    const CAN_ADMIN = rootEl.dataset.canAdmin === '1';
    const CAN_SYNC = rootEl.dataset.canSync === '1';
    const API_BASE = rootEl.dataset.apiBase || '/nvrs/api/';

    let nvrs = [];
    try {
        const dataEl = document.getElementById('nvrsInitialData');
        nvrs = dataEl ? JSON.parse(dataEl.textContent || '[]') : [];
    } catch (e) {
        nvrs = [];
    }

    let currentFilter = 'all';
    let currentSearch = '';
    let currentPage = 1;
    let pageSize = 10;
    let activeNvrDetail = null;
    let detailChannelFilter = 'all';
    let detailChannelSearch = '';
    let syncingAll = false;
    let syncAllPollTimer = null;
    const syncAllOrigHtml = document.getElementById('btnSyncAllNvrs')?.innerHTML || '';
    const syncingIds = new Set();

    const SNAPSHOT_INTERVAL_MS = 500;
    const snapshotState = {
        nvrId: null,
        channelId: null,
        running: false,
        timer: null,
        controller: null,
        objectUrl: null,
        token: 0,
        hasFrame: false,
        errors: 0,
    };

    function getCsrfToken() {
        const inp = document.querySelector('[name=csrfmiddlewaretoken]');
        if (inp) return inp.value;
        const match = document.cookie.split('; ').find(r => r.startsWith('csrftoken='));
        return match ? match.split('=')[1] : '';
    }

    function esc(value) {
        const d = document.createElement('div');
        d.textContent = value == null ? '' : String(value);
        return d.innerHTML;
    }

    function showToast(msg, level = 'success') {
        if (!msg) return;
        let stack = document.getElementById('toastStack');
        if (!stack) {
            stack = document.createElement('div');
            stack.id = 'toastStack';
            stack.className = 'centinela-toast-stack';
            document.body.appendChild(stack);
        }
        const bsLevel = level === 'error' ? 'danger' : (level || 'info');
        const icons = {
            success: 'bi-check-circle-fill',
            danger: 'bi-exclamation-triangle-fill',
            warning: 'bi-exclamation-circle-fill',
            info: 'bi-info-circle-fill',
        };
        const el = document.createElement('div');
        el.className = `alert alert-${bsLevel} alert-dismissible fade show d-flex align-items-center mb-0`;
        el.setAttribute('role', 'alert');
        el.innerHTML = `<i class="bi ${icons[bsLevel] || icons.info} me-2 fs-5"></i><div class="flex-grow-1"></div><button type="button" class="btn-close ms-2" data-bs-dismiss="alert" aria-label="Cerrar"></button>`;
        el.querySelector('.flex-grow-1').textContent = msg;
        stack.appendChild(el);
        setTimeout(() => {
            if (window.bootstrap) {
                bootstrap.Alert.getOrCreateInstance(el).close();
            } else {
                el.remove();
            }
        }, 3500);
    }

    function retentionClass(days) {
        if (days === null || days === undefined) return '';
        if (days >= 85) return 'is-ok';
        if (days >= 60) return 'is-warn';
        return 'is-bad';
    }

    function renderRetention(days) {
        if (days === null || days === undefined) {
            return '<span class="text-app-mute">—</span>';
        }
        return `<span class="nvr-retention-badge ${retentionClass(days)}">${esc(days)} días</span>`;
    }

    function renderStatusBadge(nvr) {
        if (nvr.estado === 'online') {
            return '<span class="audit-badge audit-LOGIN"><i class="bi bi-check-circle-fill"></i> En línea</span>';
        }
        if (nvr.estado === 'error') {
            return '<span class="audit-badge audit-REABRIR_NOVEDAD"><i class="bi bi-exclamation-triangle-fill"></i> Error</span>';
        }
        return '<span class="audit-badge audit-ELIMINAR_USUARIO"><i class="bi bi-wifi-off"></i> Sin conexión</span>';
    }

    function updateKpis(kpis) {
        if (!kpis) return;
        const set = (id, text) => {
            const el = document.getElementById(id);
            if (el) el.textContent = text;
        };
        set('kpiNvrOnline', `${kpis.online_nvrs} / ${kpis.total_nvrs}`);
        set('kpiNvrCamOnline', `${kpis.cam_online} / ${kpis.cam_total}`);
        set('kpiNvrCamOffline', String(kpis.cam_offline));
        set('kpiNvrMinRet', kpis.min_retencion != null ? `${kpis.min_retencion} d` : '—');
    }

    function filteredNvrs() {
        const q = currentSearch.trim().toLowerCase();
        return nvrs.filter(n => {
            if (currentFilter === 'online' && n.estado !== 'online') return false;
            if (currentFilter === 'issues' && !(n.camaras_offline > 0 || n.estado !== 'online' || (n.hdd_total > 0 && n.hdd_ok < n.hdd_total))) return false;
            if (currentFilter === 'offline' && n.estado === 'online') return false;
            if (!q) return true;
            return (
                (n.nombre || '').toLowerCase().includes(q) ||
                (n.ubicacion || '').toLowerCase().includes(q) ||
                (n.host || '').toLowerCase().includes(q) ||
                (n.modelo || '').toLowerCase().includes(q)
            );
        });
    }

    function renderPagination(total, totalPages, start, end) {
        const bar = document.getElementById('nvrsPagination');
        if (!bar) return;
        if (total <= 10) {
            bar.classList.add('d-none');
            bar.innerHTML = '';
            return;
        }
        bar.classList.remove('d-none');
        bar.innerHTML = '';

        const info = document.createElement('div');
        info.className = 'centinela-page-info';
        info.textContent = `Mostrando ${start + 1}–${Math.min(end, total)} de ${total}`;

        const controls = document.createElement('div');
        controls.className = 'centinela-page-controls';

        const sizeSelect = document.createElement('select');
        sizeSelect.className = 'centinela-page-size';
        sizeSelect.setAttribute('aria-label', 'Registros por página');
        [10, 25, 50].forEach(n => {
            const opt = document.createElement('option');
            opt.value = String(n);
            opt.textContent = `${n} / pág`;
            if (n === pageSize) opt.selected = true;
            sizeSelect.appendChild(opt);
        });
        sizeSelect.addEventListener('change', () => {
            pageSize = parseInt(sizeSelect.value, 10) || 10;
            currentPage = 1;
            renderTable();
        });
        controls.appendChild(sizeSelect);

        const makeBtn = (html, disabled, onClick, isActive = false) => {
            const b = document.createElement('button');
            b.type = 'button';
            b.className = isActive ? 'centinela-page-btn active' : 'centinela-page-btn';
            b.innerHTML = html;
            b.disabled = disabled;
            b.addEventListener('click', onClick);
            return b;
        };

        controls.appendChild(makeBtn('<i class="bi bi-chevron-left"></i>', currentPage <= 1, () => {
            currentPage -= 1;
            renderTable();
        }));

        for (let p = 1; p <= totalPages; p++) {
            if (totalPages > 7 && p !== 1 && p !== totalPages && Math.abs(p - currentPage) > 1) {
                if (p === 2 || p === totalPages - 1) {
                    const dots = document.createElement('span');
                    dots.className = 'centinela-page-dots';
                    dots.textContent = '…';
                    controls.appendChild(dots);
                }
                continue;
            }
            controls.appendChild(makeBtn(String(p), false, () => {
                currentPage = p;
                renderTable();
            }, p === currentPage));
        }

        controls.appendChild(makeBtn('<i class="bi bi-chevron-right"></i>', currentPage >= totalPages, () => {
            currentPage += 1;
            renderTable();
        }));

        bar.appendChild(info);
        bar.appendChild(controls);
    }

    function renderTable() {
        const tbody = document.getElementById('nvrsTableBody');
        const emptyEl = document.getElementById('nvrsEmptyState');
        const tableWrap = document.getElementById('nvrsTableWrap');
        const countEl = document.getElementById('nvrsCount');
        const list = filteredNvrs();

        if (countEl) countEl.textContent = String(list.length);
        if (!tbody) return;

        if (list.length === 0) {
            tbody.innerHTML = '';
            if (tableWrap) tableWrap.classList.add('d-none');
            if (emptyEl) emptyEl.classList.remove('d-none');
            renderPagination(0, 1, 0, 0);
            return;
        }
        if (tableWrap) tableWrap.classList.remove('d-none');
        if (emptyEl) emptyEl.classList.add('d-none');

        const totalPages = Math.max(1, Math.ceil(list.length / pageSize));
        if (currentPage > totalPages) currentPage = totalPages;
        if (currentPage < 1) currentPage = 1;
        const start = (currentPage - 1) * pageSize;
        const end = start + pageSize;
        const pageItems = list.slice(start, end);

        tbody.innerHTML = pageItems.map((n, idx) => {
            const isSyncing = syncingIds.has(n.id);
            const camBadge = n.camaras_total > 0
                ? `<span class="mono fw-semibold">${n.camaras_online}/${n.camaras_total}</span>` +
                  (n.camaras_offline > 0
                      ? ` <span class="badge bg-danger ms-1">${n.camaras_offline} off</span>`
                      : '')
                : '<span class="text-app-mute">—</span>';

            const hddText = n.hdd_total > 0
                ? `<span class="mono">${n.hdd_ok}/${n.hdd_total} ok</span><br><small class="text-app-mute mono">${n.hdd_capacidad_tb} TB</small>`
                : '<span class="text-app-mute">—</span>';

            const errorHint = n.ultimo_error
                ? `<div class="nvr-error-hint">${esc(n.ultimo_error)}</div>`
                : '';

            const syncBtn = CAN_SYNC
                ? `<button type="button" class="table-action-btn ${isSyncing ? 'is-spinning' : ''}" data-action="sync" data-id="${n.id}" title="Sincronizar ahora" ${isSyncing ? 'disabled' : ''}><i class="bi bi-arrow-repeat"></i></button>`
                : '';
            const editBtn = CAN_ADMIN
                ? `<button type="button" class="table-action-btn" data-action="edit" data-id="${n.id}" title="Editar NVR"><i class="bi bi-pencil"></i></button>`
                : '';
            const delBtn = CAN_ADMIN
                ? `<button type="button" class="table-action-btn is-red" data-action="delete" data-id="${n.id}" title="Eliminar NVR"><i class="bi bi-trash"></i></button>`
                : '';

            const safeUrl = /^https?:\/\//i.test(n.url || '') ? n.url : '';
            const endpointHtml = safeUrl
                ? `<a href="${esc(safeUrl)}" target="_blank" rel="noopener noreferrer" class="nvr-endpoint-link" title="Abrir interfaz web del NVR">${esc(n.url)}</a>`
                : `<span class="nvr-endpoint">${esc(n.host)}:${esc(n.port)}</span>`;

            return `
                <tr>
                    <td class="col-item">${start + idx + 1}</td>
                    <td>
                        <div class="fw-semibold">${esc(n.nombre)}</div>
                        <small class="text-app-mute">${esc(n.ubicacion || 'Sin ubicación')}</small>
                        ${errorHint}
                    </td>
                    <td>
                        <div>${endpointHtml}</div>
                        <small class="text-app-mute">${esc(n.modelo || 'Pendiente de sync')}</small>
                    </td>
                    <td>${renderStatusBadge(n)}</td>
                    <td>${camBadge}</td>
                    <td>${hddText}</td>
                    <td>${renderRetention(n.min_dias_retencion)}</td>
                    <td><small class="mono text-app-mute">${esc(n.ultima_sync || 'Nunca')}</small></td>
                    <td>
                        <div class="d-flex gap-1 justify-content-center">
                            <button type="button" class="table-action-btn" data-action="detail" data-id="${n.id}" title="Ver detalle, discos y canales"><i class="bi bi-eye"></i></button>
                            ${syncBtn}
                            ${editBtn}
                            ${delBtn}
                        </div>
                    </td>
                </tr>`;
        }).join('');
        renderPagination(list.length, totalPages, start, end);
    }

    async function reloadList() {
        try {
            const res = await fetch(API_BASE);
            const data = await res.json();
            if (data.ok) {
                nvrs = data.nvrs || [];
                updateKpis(data.kpis);
                renderTable();
            }
        } catch (e) {
            console.error('Error cargando NVRs:', e);
        }
    }

    function renderDetailModalContent() {
        if (!activeNvrDetail) return;
        const n = activeNvrDetail;

        const titleEl = document.getElementById('nvrDetailTitle');
        const subEl = document.getElementById('nvrDetailSubtitle');
        const statusWrap = document.getElementById('nvrDetailStatusBadge');
        const infoGrid = document.getElementById('nvrDetailInfoGrid');
        const hddGrid = document.getElementById('nvrDetailHddGrid');
        const syncDetailBtn = document.getElementById('nvrDetailSyncBtn');

        if (titleEl) titleEl.textContent = n.nombre;
        if (subEl) {
            const safeUrl = /^https?:\/\//i.test(n.url || '') ? n.url : '';
            const loc = esc(n.ubicacion || 'Sin ubicación');
            subEl.innerHTML = safeUrl
                ? `${loc} · <a href="${esc(safeUrl)}" target="_blank" rel="noopener noreferrer" class="nvr-endpoint-link" title="Abrir interfaz web del NVR">${esc(n.url)}</a>`
                : `${loc} · ${esc(n.url || '')}`;
        }
        if (statusWrap) statusWrap.innerHTML = renderStatusBadge(n);
        if (syncDetailBtn) {
            syncDetailBtn.disabled = syncingIds.has(n.id);
            syncDetailBtn.classList.toggle('is-spinning', syncingIds.has(n.id));
        }

        const ramPct = n.ram_pct != null ? Number(n.ram_pct) : null;
        const ramBarCls = ramPct != null ? (ramPct >= 85 ? 'is-bad' : (ramPct >= 70 ? 'is-warn' : '')) : '';
        const ramValue = n.ram_usada_mb != null
            ? (n.ram_total_mb != null ? `${Math.round(n.ram_usada_mb)} / ${Math.round(n.ram_total_mb)} MB` : `${Math.round(n.ram_usada_mb)} MB`)
            : '—';
        const ramBarHtml = ramPct != null
            ? `<div class="nvr-ram-bar ${ramBarCls}"><span style="width:${Math.min(100, Math.max(0, ramPct))}%"></span></div>`
            : '';

        if (infoGrid) {
            const modoTag = n.modo_hora ? `<span class="nvr-info-tag">${esc(n.modo_hora)}</span>` : '';
            const ramTag = ramPct != null ? `<span class="nvr-info-tag">${esc(ramPct)}%</span>` : '';
            infoGrid.innerHTML = `
                <div class="nvr-info-item">
                    <div class="nvr-info-label">Modelo</div>
                    <div class="nvr-info-value" title="${esc(n.modelo || '—')}">${esc(n.modelo || '—')}</div>
                </div>
                <div class="nvr-info-item">
                    <div class="nvr-info-label">Firmware</div>
                    <div class="nvr-info-value">${esc(n.firmware || '—')}</div>
                </div>
                <div class="nvr-info-item">
                    <div class="nvr-info-label">Uptime</div>
                    <div class="nvr-info-value">${esc(n.uptime_text || '—')}</div>
                </div>
                <div class="nvr-info-item">
                    <div class="nvr-info-label">MAC</div>
                    <div class="nvr-info-value">${esc(n.mac || '—')}</div>
                </div>
                <div class="nvr-info-item">
                    <div class="nvr-info-label">RAM ${ramTag}</div>
                    <div class="nvr-info-value">${esc(ramValue)}</div>
                    ${ramBarHtml}
                </div>
                <div class="nvr-info-item">
                    <div class="nvr-info-label">Reloj NVR ${modoTag}</div>
                    <div class="nvr-info-value" title="${esc(n.hora_nvr || '—')}">${esc(n.hora_nvr || '—')}</div>
                </div>
                <div class="nvr-info-item is-wide">
                    <div class="nvr-info-label">Serial</div>
                    <div class="nvr-info-value" title="${esc(n.serial || '—')}">${esc(n.serial || '—')}</div>
                </div>`;
        }

        if (hddGrid) {
            const discos = n.discos || [];
            if (!discos.length) {
                hddGrid.innerHTML = '<div class="text-app-mute small">Sin discos reportados.</div>';
            } else {
                hddGrid.innerHTML = discos.map(d => {
                    const st = (d.estado || '').toLowerCase();
                    let cls = 'is-bad';
                    let pill = (d.estado || 'ERROR').toUpperCase();
                    let capHtml = '';
                    if (st === 'notexist') {
                        cls = 'is-empty';
                        pill = 'VACÍA';
                        capHtml = '<small>Sin disco instalado</small>';
                    } else if (st === 'ok' || st === 'normal' || st === 'active') {
                        cls = 'is-ok';
                        pill = 'OK';
                        capHtml = `${esc(d.capacidad_tb)} TB <small>· ${Math.round(Number(d.capacidad_gb) || 0).toLocaleString('es-CO')} GB</small>`;
                    } else {
                        capHtml = `${esc(d.capacidad_tb)} TB <small>· ${Math.round(Number(d.capacidad_gb) || 0).toLocaleString('es-CO')} GB</small>`;
                    }
                    return `
                        <div class="nvr-hdd-card ${cls}">
                            <div class="nvr-hdd-icon"><i class="bi bi-hdd-fill"></i></div>
                            <div class="nvr-hdd-body">
                                <div class="nvr-hdd-head">
                                    <span class="fw-semibold small">${esc((d.nombre || 'HDD ' + d.id).toUpperCase())}</span>
                                    <span class="nvr-hdd-pill">${esc(pill)}</span>
                                </div>
                                <div class="nvr-hdd-cap">${capHtml}</div>
                            </div>
                        </div>`;
                }).join('');
            }
        }

        renderDetailChannels();
    }

    function renderDetailChannels() {
        const tbody = document.getElementById('nvrDetailChannelsBody');
        const emptyEl = document.getElementById('nvrDetailChannelsEmpty');
        if (!tbody || !activeNvrDetail) return;

        const q = detailChannelSearch.trim().toLowerCase();
        const canales = (activeNvrDetail.canales || []).filter(c => {
            if (detailChannelFilter === 'online' && !c.online) return false;
            if (detailChannelFilter === 'offline' && c.online) return false;
            if (!q) return true;
            return (
                String(c.id).includes(q) ||
                (c.nombre || '').toLowerCase().includes(q) ||
                (c.ip || '').toLowerCase().includes(q)
            );
        });

        if (!canales.length) {
            tbody.innerHTML = '';
            if (emptyEl) emptyEl.classList.remove('d-none');
            return;
        }
        if (emptyEl) emptyEl.classList.add('d-none');

        tbody.innerHTML = canales.map(c => {
            const badge = c.online
                ? '<span class="audit-badge audit-LOGIN"><i class="bi bi-record-circle-fill"></i> Online</span>'
                : '<span class="audit-badge audit-ELIMINAR_USUARIO"><i class="bi bi-exclamation-octagon-fill"></i> Offline</span>';
            const snapBtn = c.online
                ? `<button type="button" class="table-action-btn" data-snapshot-ch="${c.id}" data-snapshot-name="${esc(c.nombre)}" title="Ver captura en vivo"><i class="bi bi-camera-fill"></i></button>`
                : '<span class="text-app-mute">—</span>';
            return `
                <tr>
                    <td class="mono fw-semibold">CH ${esc(c.id)}</td>
                    <td>${esc(c.nombre)}</td>
                    <td class="mono small text-app-mute">${esc(c.ip || '—')}</td>
                    <td>${badge}</td>
                    <td class="mono small">${esc(c.primera_grabacion || '—')}</td>
                    <td>${renderRetention(c.dias_retencion)}</td>
                    <td class="text-center">${snapBtn}</td>
                </tr>`;
        }).join('');
    }

    async function openDetailModal(id, initialFilter = 'all') {
        try {
            const res = await fetch(`${API_BASE}${id}/`);
            const data = await res.json();
            if (!res.ok || !data.ok) {
                showToast(data.error || 'No se pudo cargar el detalle del NVR.', 'error');
                return;
            }
            activeNvrDetail = data.nvr;
            detailChannelFilter = ['all', 'online', 'offline'].includes(initialFilter) ? initialFilter : 'all';
            detailChannelSearch = '';
            const chSearch = document.getElementById('nvrDetailChannelSearch');
            if (chSearch) chSearch.value = '';
            document.querySelectorAll('[data-ch-filter]').forEach(btn => {
                btn.classList.toggle('active', btn.dataset.chFilter === detailChannelFilter);
            });
            renderDetailModalContent();
            const modalEl = document.getElementById('modalNvrDetail');
            if (modalEl && window.bootstrap) {
                bootstrap.Modal.getOrCreateInstance(modalEl).show();
            }
        } catch (e) {
            showToast('Error de conexión cargando el detalle del NVR.', 'error');
        }
    }

    function openFormModal(nvr = null) {
        const form = document.getElementById('nvrForm');
        const title = document.getElementById('nvrFormModalTitle');
        const pwdHint = document.getElementById('nvrPwdHint');
        const pwdInput = document.getElementById('nvrPassword');
        if (!form) return;

        document.getElementById('nvrId').value = nvr ? nvr.id : '';
        document.getElementById('nvrNombre').value = nvr ? (nvr.nombre || '') : '';
        document.getElementById('nvrUbicacion').value = nvr ? (nvr.ubicacion || '') : '';
        document.getElementById('nvrProtocolo').value = nvr ? (nvr.protocolo || 'http') : 'http';
        document.getElementById('nvrHost').value = nvr ? (nvr.host || '') : '';
        document.getElementById('nvrPort').value = nvr ? (nvr.port || 80) : 80;
        document.getElementById('nvrUsername').value = nvr ? (nvr.username || 'admin') : 'admin';
        pwdInput.value = '';
        pwdInput.required = !nvr;

        if (title) title.textContent = nvr ? 'Editar NVR / DVR' : 'Registrar NVR / DVR';
        if (pwdHint) pwdHint.textContent = nvr ? 'Déjala vacía para conservar la contraseña actual.' : 'Se guarda cifrada en la base de datos.';

        const modalEl = document.getElementById('modalNvrForm');
        if (modalEl && window.bootstrap) {
            bootstrap.Modal.getOrCreateInstance(modalEl).show();
        }
    }

    async function syncOne(id) {
        if (!CAN_SYNC || syncingIds.has(id)) return;
        syncingIds.add(id);
        renderTable();
        if (activeNvrDetail && activeNvrDetail.id === id) renderDetailModalContent();

        try {
            const res = await fetch(`${API_BASE}${id}/sync/`, {
                method: 'POST',
                headers: { 'X-CSRFToken': getCsrfToken() },
            });
            const data = await res.json().catch(() => ({}));
            if (data.nvr) {
                const idx = nvrs.findIndex(x => x.id === data.nvr.id);
                if (idx >= 0) nvrs[idx] = data.nvr;
                else nvrs.push(data.nvr);
                if (activeNvrDetail && activeNvrDetail.id === data.nvr.id) {
                    activeNvrDetail = data.nvr;
                }
            }
            if (data.kpis) updateKpis(data.kpis);
            if (data.ok) {
                showToast(data.message || 'NVR sincronizado.', 'success');
            } else {
                showToast(data.error || 'No se pudo sincronizar el NVR.', 'error');
            }
        } catch (e) {
            showToast('Error de red al sincronizar el NVR.', 'error');
        } finally {
            syncingIds.delete(id);
            renderTable();
            if (activeNvrDetail && activeNvrDetail.id === id) renderDetailModalContent();
        }
    }

    function setSyncAllBtnState(active, state = null) {
        const btn = document.getElementById('btnSyncAllNvrs');
        if (!btn) return;
        if (active) {
            const total = state ? Number(state.total || 0) : 0;
            const done = state ? Number(state.done || 0) : 0;
            const label = total > 0 ? `Sincronizando ${done}/${total}...` : 'Sincronizando...';
            btn.disabled = true;
            btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>${label}`;
        } else {
            btn.disabled = false;
            btn.innerHTML = syncAllOrigHtml;
        }
    }

    function stopSyncAllPolling() {
        if (syncAllPollTimer) {
            clearTimeout(syncAllPollTimer);
            syncAllPollTimer = null;
        }
    }

    async function pollSyncAllStatus(notifyOnDone = true) {
        try {
            const res = await fetch(`${API_BASE}sync-all/status/`, { cache: 'no-store' });
            const data = await res.json().catch(() => ({}));
            if (!data.ok) {
                stopSyncAllPolling();
                syncingAll = false;
                setSyncAllBtnState(false);
                return;
            }
            if (Array.isArray(data.nvrs)) {
                nvrs = data.nvrs;
                updateKpis(data.kpis);
                renderTable();
            }
            const state = data.sync || {};
            if (state.running) {
                syncingAll = true;
                setSyncAllBtnState(true, state);
                syncAllPollTimer = setTimeout(() => pollSyncAllStatus(true), 2000);
            } else {
                stopSyncAllPolling();
                syncingAll = false;
                setSyncAllBtnState(false);
                if (notifyOnDone) {
                    const total = Number(state.total || 0);
                    const okCount = Number(state.ok_count || 0);
                    const failed = Number(state.failed || 0);
                    if (state.error) {
                        showToast(`Sincronización finalizada con error: ${state.error}`, 'error');
                    } else if (failed > 0) {
                        showToast(`Sincronización completada: ${okCount}/${total} ok, ${failed} con error.`, 'warning');
                    } else {
                        showToast(`Sincronización completada (${okCount}/${total} ok).`, 'success');
                    }
                }
            }
        } catch (e) {
            syncAllPollTimer = setTimeout(() => pollSyncAllStatus(notifyOnDone), 3000);
        }
    }

    async function checkOngoingSyncAll() {
        if (!CAN_SYNC) return;
        try {
            const res = await fetch(`${API_BASE}sync-all/status/`, { cache: 'no-store' });
            const data = await res.json().catch(() => ({}));
            if (data.ok && data.sync && data.sync.running) {
                syncingAll = true;
                setSyncAllBtnState(true, data.sync);
                pollSyncAllStatus(true);
            }
        } catch (e) {
        }
    }

    async function syncAll() {
        if (!CAN_SYNC || syncingAll) return;
        syncingAll = true;
        setSyncAllBtnState(true, null);
        try {
            const res = await fetch(`${API_BASE}sync-all/`, {
                method: 'POST',
                headers: { 'X-CSRFToken': getCsrfToken() },
            });
            const data = await res.json().catch(() => ({}));
            if (!data.ok) {
                syncingAll = false;
                setSyncAllBtnState(false);
                showToast(data.error || 'Error iniciando sincronización.', 'error');
                return;
            }
            const state = data.sync || {};
            if (state.running) {
                setSyncAllBtnState(true, state);
                showToast(data.message || 'Sincronización iniciada en segundo plano.', 'info');
                stopSyncAllPolling();
                syncAllPollTimer = setTimeout(() => pollSyncAllStatus(true), 1500);
            } else {
                syncingAll = false;
                setSyncAllBtnState(false);
                showToast(data.message || 'No hay NVRs activos para sincronizar.', 'info');
            }
        } catch (e) {
            syncingAll = false;
            setSyncAllBtnState(false);
            showToast('Error de red al iniciar sincronización.', 'error');
        }
    }

    async function deleteNvr(id) {
        const target = nvrs.find(x => x.id === id);
        if (!target) return;
        const ok = window.centinelaConfirm
            ? await window.centinelaConfirm({
                title: 'Eliminar NVR / DVR',
                message: `¿Eliminar "${target.nombre}" (${target.host}:${target.port}) junto con sus canales y discos guardados?`,
                confirmText: 'Sí, eliminar',
                danger: true,
            })
            : window.confirm(`¿Eliminar "${target.nombre}"?`);
        if (!ok) return;

        try {
            const res = await fetch(`${API_BASE}${id}/`, {
                method: 'DELETE',
                headers: { 'X-CSRFToken': getCsrfToken() },
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok || !data.ok) {
                showToast(data.error || 'No se pudo eliminar el NVR.', 'error');
                return;
            }
            showToast(data.message || 'NVR eliminado.', 'success');
            await reloadList();
        } catch (e) {
            showToast('Error de red al eliminar el NVR.', 'error');
        }
    }

    function setSnapshotBadge(mode) {
        const badge = document.getElementById('nvrSnapshotLiveBadge');
        const label = document.getElementById('nvrSnapshotLiveLabel');
        const toggleBtn = document.getElementById('nvrSnapshotToggleBtn');
        if (badge) {
            badge.classList.remove('is-live', 'is-paused', 'is-error');
            badge.classList.add(mode === 'paused' ? 'is-paused' : (mode === 'error' ? 'is-error' : 'is-live'));
        }
        if (label) {
            label.textContent = mode === 'paused' ? 'PAUSADO' : (mode === 'error' ? 'SIN SEÑAL' : 'EN VIVO');
        }
        if (toggleBtn) {
            if (mode === 'paused') {
                toggleBtn.innerHTML = '<i class="bi bi-play-fill me-1"></i>Reanudar';
            } else {
                toggleBtn.innerHTML = '<i class="bi bi-pause-fill me-1"></i>Pausar';
            }
        }
    }

    function revokeSnapshotUrl() {
        if (snapshotState.objectUrl) {
            URL.revokeObjectURL(snapshotState.objectUrl);
            snapshotState.objectUrl = null;
        }
    }

    function stopSnapshotLoop() {
        snapshotState.running = false;
        snapshotState.token += 1;
        if (snapshotState.timer) {
            clearTimeout(snapshotState.timer);
            snapshotState.timer = null;
        }
        if (snapshotState.controller) {
            snapshotState.controller.abort();
            snapshotState.controller = null;
        }
    }

    function formatTimeNow() {
        const d = new Date();
        const pad = n => String(n).padStart(2, '0');
        return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
    }

    function scheduleNextSnapshot(delayMs, token) {
        if (!snapshotState.running || token !== snapshotState.token) return;
        snapshotState.timer = setTimeout(() => {
            snapshotState.timer = null;
            loadSnapshotFrame(token);
        }, delayMs);
    }

    async function loadSnapshotFrame(token) {
        if (!snapshotState.running || token !== snapshotState.token) return;
        const imgEl = document.getElementById('nvrSnapshotImg');
        const loadingEl = document.getElementById('nvrSnapshotLoading');
        const errEl = document.getElementById('nvrSnapshotError');
        const updatedEl = document.getElementById('nvrSnapshotUpdated');
        if (!imgEl || !snapshotState.nvrId || !snapshotState.channelId) return;

        const startedAt = Date.now();
        const url = `${API_BASE}${snapshotState.nvrId}/canales/${snapshotState.channelId}/snapshot/?t=${startedAt}`;
        const controller = new AbortController();
        snapshotState.controller = controller;

        try {
            const res = await fetch(url, { signal: controller.signal, cache: 'no-store' });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const blob = await res.blob();
            if (!snapshotState.running || token !== snapshotState.token) return;

            const nextObjectUrl = URL.createObjectURL(blob);
            const prevObjectUrl = snapshotState.objectUrl;
            snapshotState.objectUrl = nextObjectUrl;

            imgEl.onload = () => {
                if (prevObjectUrl) URL.revokeObjectURL(prevObjectUrl);
            };
            imgEl.src = nextObjectUrl;
            imgEl.classList.remove('d-none');
            if (loadingEl) loadingEl.classList.add('d-none');
            if (errEl) { errEl.classList.add('d-none'); errEl.textContent = ''; }
            snapshotState.hasFrame = true;
            snapshotState.errors = 0;
            setSnapshotBadge('live');
            if (updatedEl) updatedEl.textContent = `Última trama: ${formatTimeNow()}`;

            const elapsed = Date.now() - startedAt;
            scheduleNextSnapshot(Math.max(0, SNAPSHOT_INTERVAL_MS - elapsed), token);
        } catch (err) {
            if (err && err.name === 'AbortError') return;
            if (!snapshotState.running || token !== snapshotState.token) return;
            snapshotState.errors += 1;
            if (!snapshotState.hasFrame || snapshotState.errors >= 3) {
                setSnapshotBadge('error');
                if (!snapshotState.hasFrame) {
                    if (loadingEl) loadingEl.classList.add('d-none');
                    if (errEl) {
                        errEl.textContent = 'No se pudo obtener la vista en vivo de este canal.';
                        errEl.classList.remove('d-none');
                    }
                }
            }
            const retryDelay = snapshotState.errors >= 3 ? 1500 : SNAPSHOT_INTERVAL_MS;
            scheduleNextSnapshot(retryDelay, token);
        } finally {
            if (snapshotState.controller === controller) {
                snapshotState.controller = null;
            }
        }
    }

    function startSnapshotLoop() {
        stopSnapshotLoop();
        snapshotState.running = true;
        setSnapshotBadge('live');
        loadSnapshotFrame(snapshotState.token);
    }

    function openSnapshot(nvrId, channelId, channelName) {
        const modalEl = document.getElementById('modalNvrSnapshot');
        const titleEl = document.getElementById('nvrSnapshotTitle');
        const imgEl = document.getElementById('nvrSnapshotImg');
        const loadingEl = document.getElementById('nvrSnapshotLoading');
        const errEl = document.getElementById('nvrSnapshotError');
        const updatedEl = document.getElementById('nvrSnapshotUpdated');
        if (!modalEl || !imgEl) return;

        stopSnapshotLoop();
        revokeSnapshotUrl();
        snapshotState.nvrId = nvrId;
        snapshotState.channelId = channelId;
        snapshotState.hasFrame = false;
        snapshotState.errors = 0;

        if (titleEl) titleEl.textContent = `CH ${channelId} · ${channelName || ''}`;
        imgEl.classList.add('d-none');
        imgEl.removeAttribute('src');
        if (errEl) { errEl.classList.add('d-none'); errEl.textContent = ''; }
        if (loadingEl) loadingEl.classList.remove('d-none');
        if (updatedEl) updatedEl.textContent = 'Última trama: —';

        if (window.bootstrap) {
            bootstrap.Modal.getOrCreateInstance(modalEl).show();
        }
        startSnapshotLoop();
    }

    document.getElementById('nvrSnapshotToggleBtn')?.addEventListener('click', () => {
        if (snapshotState.running) {
            stopSnapshotLoop();
            setSnapshotBadge('paused');
        } else if (snapshotState.nvrId && snapshotState.channelId) {
            startSnapshotLoop();
        }
    });

    document.getElementById('modalNvrSnapshot')?.addEventListener('hidden.bs.modal', () => {
        stopSnapshotLoop();
        const imgEl = document.getElementById('nvrSnapshotImg');
        if (imgEl) {
            imgEl.classList.add('d-none');
            imgEl.removeAttribute('src');
        }
        revokeSnapshotUrl();
    });

    document.getElementById('btnAddNvr')?.addEventListener('click', () => openFormModal(null));
    document.getElementById('btnSyncAllNvrs')?.addEventListener('click', syncAll);
    document.getElementById('nvrDetailSyncBtn')?.addEventListener('click', () => {
        if (activeNvrDetail) syncOne(activeNvrDetail.id);
    });

    document.getElementById('nvrsSearchInput')?.addEventListener('input', (e) => {
        currentSearch = e.target.value || '';
        currentPage = 1;
        renderTable();
    });

    document.querySelectorAll('[data-nvr-filter]').forEach(btn => {
        btn.addEventListener('click', () => {
            currentFilter = btn.dataset.nvrFilter;
            currentPage = 1;
            document.querySelectorAll('[data-nvr-filter]').forEach(b => {
                b.classList.toggle('active', b === btn);
            });
            renderTable();
        });
    });

    document.getElementById('nvrDetailChannelSearch')?.addEventListener('input', (e) => {
        detailChannelSearch = e.target.value || '';
        renderDetailChannels();
    });

    document.querySelectorAll('[data-ch-filter]').forEach(btn => {
        btn.addEventListener('click', () => {
            detailChannelFilter = btn.dataset.chFilter;
            document.querySelectorAll('[data-ch-filter]').forEach(b => {
                b.classList.toggle('active', b === btn);
            });
            renderDetailChannels();
        });
    });

    document.getElementById('nvrsTableBody')?.addEventListener('click', (e) => {
        const btn = e.target.closest('button[data-action]');
        if (!btn) return;
        const id = Number(btn.dataset.id);
        const action = btn.dataset.action;
        if (action === 'detail') openDetailModal(id);
        else if (action === 'sync') syncOne(id);
        else if (action === 'edit') openFormModal(nvrs.find(x => x.id === id) || null);
        else if (action === 'delete') deleteNvr(id);
    });

    document.getElementById('nvrDetailChannelsBody')?.addEventListener('click', (e) => {
        const btn = e.target.closest('button[data-snapshot-ch]');
        if (!btn || !activeNvrDetail) return;
        openSnapshot(activeNvrDetail.id, Number(btn.dataset.snapshotCh), btn.dataset.snapshotName);
    });

    document.getElementById('nvrForm')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const form = e.target;
        const id = document.getElementById('nvrId').value;
        const isEdit = Boolean(id);
        const submitBtn = document.getElementById('nvrFormSubmitBtn');
        const origHtml = submitBtn ? submitBtn.innerHTML : '';

        const payload = {
            nombre: document.getElementById('nvrNombre').value.trim(),
            ubicacion: document.getElementById('nvrUbicacion').value.trim(),
            protocolo: document.getElementById('nvrProtocolo').value,
            host: document.getElementById('nvrHost').value.trim(),
            port: Number(document.getElementById('nvrPort').value) || 80,
            username: document.getElementById('nvrUsername').value.trim() || 'admin',
            password: document.getElementById('nvrPassword').value,
        };

        if (!payload.nombre || !payload.host) {
            showToast('Nombre e IP/host son obligatorios.', 'warning');
            return;
        }
        if (!isEdit && !payload.password) {
            showToast('La contraseña es obligatoria al registrar un NVR nuevo.', 'warning');
            return;
        }

        if (submitBtn) {
            submitBtn.disabled = true;
            submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>Guardando...';
        }
        try {
            const res = await fetch(isEdit ? `${API_BASE}${id}/` : API_BASE, {
                method: isEdit ? 'PATCH' : 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken(),
                },
                body: JSON.stringify(payload),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok || !data.ok) {
                showToast(data.error || 'No se pudo guardar el NVR.', 'error');
                return;
            }
            const modalEl = document.getElementById('modalNvrForm');
            if (modalEl && window.bootstrap) {
                bootstrap.Modal.getOrCreateInstance(modalEl).hide();
            }
            await reloadList();
            showToast(data.message || 'NVR guardado correctamente.', 'success');
        } catch (err) {
            showToast('Error de red al guardar el NVR.', 'error');
        } finally {
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.innerHTML = origHtml;
            }
        }
    });

    renderTable();
    checkOngoingSyncAll();
    try {
        const params = new URLSearchParams(window.location.search);
        const deepNvrId = Number(params.get('nvr'));
        const deepChFilter = params.get('ch_filter') || 'all';
        if (deepNvrId > 0) {
            openDetailModal(deepNvrId, deepChFilter);
        }
    } catch (e) {}
})();
