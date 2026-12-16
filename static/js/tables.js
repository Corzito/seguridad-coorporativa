/**
 * CentinelaTables
 * Módulo centralizado para:
 *  1. Filtros y búsqueda en caliente (AJAX con fetch + DOMParser) + paginación sin recarga.
 *  2. Paginación en cliente para tablas sin paginación de backend (data-paginate="10").
 */
(function () {
    'use strict';

    const CentinelaTables = {
        init(root) {
            const scope = root || document;
            this.initItemColumns(scope);
            this.initAjaxFilters(scope);
            this.initClientPagination(scope);
        },

        /**
         * Agrega columna "#" (Item) al inicio de cada .table-novedades
         * respetando paginación servidor (data-start-index) y filas con colspan.
         */
        initItemColumns(scope) {
            scope.querySelectorAll('table.table-novedades').forEach((table) => {
                if (table.dataset.ctItemCol === '1') return;
                const theadRow = table.querySelector('thead tr');
                const tbody = table.querySelector('tbody');
                if (!theadRow || !tbody) return;

                table.dataset.ctItemCol = '1';

                const th = document.createElement('th');
                th.className = 'col-item';
                th.textContent = '#';
                theadRow.insertBefore(th, theadRow.firstChild);

                const startIndex = parseInt(table.getAttribute('data-start-index'), 10) || 1;
                let counter = startIndex;

                Array.from(tbody.querySelectorAll('tr')).forEach((row) => {
                    const firstCell = row.firstElementChild;
                    if (firstCell && firstCell.hasAttribute('colspan')) {
                        const span = parseInt(firstCell.getAttribute('colspan'), 10) || 1;
                        firstCell.setAttribute('colspan', String(span + 1));
                        return;
                    }
                    const td = document.createElement('td');
                    td.className = 'col-item';
                    td.textContent = String(counter++);
                    row.insertBefore(td, row.firstChild);
                });
            });
        },

        /**
         * Conecta formularios con atributo [data-live-filter]:
         *  - data-target="#idTarjeta" (contenedor a reemplazar)
         *  - data-pagination="#idPaginacion" (opcional, contenedor de paginación servidor)
         */
        initAjaxFilters(scope) {
            scope.querySelectorAll('form[data-live-filter]').forEach((form) => {
                if (form.dataset.ctLiveBound === '1') return;
                form.dataset.ctLiveBound = '1';

                const targetSel = form.getAttribute('data-target');
                const pagSel = form.getAttribute('data-pagination');
                const countSel = form.getAttribute('data-count');
                const formId = form.getAttribute('id');
                const searchInput = form.querySelector('[data-search-input], input[name="q"], input[name="usuario"]')
                    || (formId ? document.querySelector(`[data-search-input][form="${formId}"]`) : null);
                const clearBtn = form.querySelector('[data-search-clear]')
                    || (formId ? document.querySelector(`[data-search-clear][form="${formId}"]`) : null);
                const autoFields = form.querySelectorAll('select, input[type="date"]');

                let timer = null;
                let controller = null;

                function syncClear() {
                    if (!clearBtn || !searchInput) return;
                    clearBtn.classList.toggle('d-none', searchInput.value.trim().length === 0);
                }

                async function fetchAndSwap(url) {
                    if (controller) controller.abort();
                    controller = new AbortController();
                    try {
                        const res = await fetch(url, { signal: controller.signal });
                        if (!res.ok) return;
                        const html = await res.text();
                        const doc = new DOMParser().parseFromString(html, 'text/html');

                        if (targetSel) {
                            const nextEl = doc.querySelector(targetSel);
                            const curEl = document.querySelector(targetSel);
                            if (nextEl && curEl) {
                                curEl.innerHTML = nextEl.innerHTML;
                                CentinelaTables.initItemColumns(curEl);
                                CentinelaTables.initClientPagination(curEl);
                            }
                        }

                        if (pagSel) {
                            const nextPag = doc.querySelector(pagSel);
                            const curPag = document.querySelector(pagSel);
                            if (nextPag && curPag) {
                                curPag.innerHTML = nextPag.innerHTML;
                                bindAjaxPagination(curPag);
                            }
                        }

                        if (countSel) {
                            const nextCount = doc.querySelector(countSel);
                            const curCount = document.querySelector(countSel);
                            if (nextCount && curCount) {
                                curCount.textContent = nextCount.textContent;
                            }
                        }

                        window.history.replaceState(null, '', url);
                    } catch (err) {
                        if (err.name !== 'AbortError') console.error('CentinelaTables:', err);
                    }
                }

                function runSearch() {
                    const params = new URLSearchParams(new FormData(form));
                    const url = window.location.pathname + '?' + params.toString();
                    fetchAndSwap(url);
                }

                function bindAjaxPagination(container) {
                    if (!container) return;
                    container.querySelectorAll('a[href]').forEach((link) => {
                        link.addEventListener('click', (e) => {
                            const href = link.getAttribute('href');
                            if (!href || href === '#') return;
                            e.preventDefault();
                            const url = href.startsWith('?') ? window.location.pathname + href : href;
                            fetchAndSwap(url);
                        });
                    });
                }

                if (searchInput) {
                    syncClear();
                    searchInput.addEventListener('input', () => {
                        syncClear();
                        clearTimeout(timer);
                        timer = setTimeout(runSearch, 260);
                    });
                    searchInput.addEventListener('keydown', (e) => {
                        if (e.key === 'Escape' && searchInput.value) {
                            searchInput.value = '';
                            syncClear();
                            clearTimeout(timer);
                            runSearch();
                        }
                    });
                }

                if (clearBtn && searchInput) {
                    clearBtn.addEventListener('click', () => {
                        searchInput.value = '';
                        syncClear();
                        clearTimeout(timer);
                        runSearch();
                        searchInput.focus();
                    });
                }

                autoFields.forEach((field) => {
                    field.addEventListener('change', runSearch);
                });

                form.addEventListener('submit', (e) => {
                    e.preventDefault();
                    clearTimeout(timer);
                    runSearch();
                });

                if (pagSel) {
                    bindAjaxPagination(document.querySelector(pagSel));
                }
            });
        },

        /**
         * Paginación en cliente para tablas con [data-paginate="N"]
         */
        initClientPagination(scope) {
            scope.querySelectorAll('table[data-paginate]').forEach((table) => {
                if (table.dataset.ctPaginated === '1') return;
                const tbody = table.querySelector('tbody');
                if (!tbody) return;

                const rows = Array.from(tbody.querySelectorAll('tr'));
                let pageSize = parseInt(table.getAttribute('data-paginate'), 10) || 10;
                if (rows.length <= pageSize) return;

                table.dataset.ctPaginated = '1';
                let currentPage = 1;

                const wrap = table.closest('.table-responsive') || table;
                const bar = document.createElement('div');
                bar.className = 'centinela-pagination';
                wrap.parentNode.insertBefore(bar, wrap.nextSibling);

                function render() {
                    const total = rows.length;
                    const totalPages = Math.max(1, Math.ceil(total / pageSize));
                    if (currentPage > totalPages) currentPage = totalPages;

                    const start = (currentPage - 1) * pageSize;
                    const end = start + pageSize;

                    rows.forEach((row, idx) => {
                        row.style.display = (idx >= start && idx < end) ? '' : 'none';
                    });

                    const showingFrom = total === 0 ? 0 : start + 1;
                    const showingTo = Math.min(end, total);

                    bar.innerHTML = '';

                    const info = document.createElement('div');
                    info.className = 'centinela-page-info';
                    info.textContent = `Mostrando ${showingFrom}–${showingTo} de ${total}`;

                    const controls = document.createElement('div');
                    controls.className = 'centinela-page-controls';

                    const sizeSelect = document.createElement('select');
                    sizeSelect.className = 'centinela-page-size';
                    sizeSelect.setAttribute('aria-label', 'Registros por página');
                    [10, 25, 50].forEach((n) => {
                        const opt = document.createElement('option');
                        opt.value = n;
                        opt.textContent = `${n} / pág`;
                        if (n === pageSize) opt.selected = true;
                        sizeSelect.appendChild(opt);
                    });
                    sizeSelect.addEventListener('change', () => {
                        pageSize = parseInt(sizeSelect.value, 10);
                        currentPage = 1;
                        render();
                    });
                    controls.appendChild(sizeSelect);

                    const prevBtn = makePageBtn('<i class="bi bi-chevron-left"></i>', currentPage === 1, () => {
                        currentPage--;
                        render();
                    });
                    controls.appendChild(prevBtn);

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
                        const btn = makePageBtn(String(p), false, () => {
                            currentPage = p;
                            render();
                        });
                        if (p === currentPage) btn.classList.add('active');
                        controls.appendChild(btn);
                    }

                    const nextBtn = makePageBtn('<i class="bi bi-chevron-right"></i>', currentPage === totalPages, () => {
                        currentPage++;
                        render();
                    });
                    controls.appendChild(nextBtn);

                    bar.appendChild(info);
                    bar.appendChild(controls);
                }

                function makePageBtn(html, disabled, onClick) {
                    const b = document.createElement('button');
                    b.type = 'button';
                    b.className = 'centinela-page-btn';
                    b.innerHTML = html;
                    b.disabled = disabled;
                    b.addEventListener('click', onClick);
                    return b;
                }

                render();
            });
        },
    };

    window.CentinelaTables = CentinelaTables;
    document.addEventListener('DOMContentLoaded', () => CentinelaTables.init(document));
})();
