(function() {
    const SUBCATEGORIAS = window.SUBCATEGORIAS || {};

    const ubicacionInputOriginal = document.getElementById('id_ubicacion');
    const plantaInputOriginal = document.getElementById('id_planta');

    const plantasContainer = document.getElementById('plantasContainer');
    const btnAgregarPlanta = document.getElementById('btnAgregarPlanta');
    const tplPlantaBloque = document.getElementById('tplPlantaBloque');
    const camCounterValue = document.getElementById('camCounterValue');
    const camCounter = document.getElementById('camCounter');

    let bloqueIdCounter = 0;

    function crearBloquePlanta() {
        bloqueIdCounter++;
        const clone = tplPlantaBloque.content.cloneNode(true);
        const bloque = clone.querySelector('.planta-bloque');
        bloque.dataset.bloqueId = bloqueIdCounter;

        const numSpan = bloque.querySelector('.planta-bloque-num');
        numSpan.textContent = bloqueIdCounter;

        const btnQuitar = bloque.querySelector('.btn-quitar-planta');
        if (bloqueIdCounter > 1) {
            btnQuitar.classList.remove('d-none');
        }
        btnQuitar.addEventListener('click', function() {
            bloque.remove();
            renumerarBloques();
            actualizarConteoCamaras();
            actualizarPlantaPrincipal();
            actualizarResumen();
        });

        const selUbi = bloque.querySelector('.sel-ubicacion');
        const selPlanta = bloque.querySelector('.sel-planta');
        const plantaLoading = bloque.querySelector('.planta-loading');
        const camList = bloque.querySelector('.cam-list');
        const camToolbar = bloque.querySelector('.cam-toolbar');
        const camSearch = bloque.querySelector('.cam-search');
        const btnTodasGrupo = bloque.querySelector('.btn-todas-grupo');
        const btnNingunaGrupo = bloque.querySelector('.btn-ninguna-grupo');

        selUbi.addEventListener('change', async function() {
            const ubicacionId = this.value;
            selPlanta.innerHTML = '<option value="">Cargando...</option>';
            selPlanta.disabled = true;
            resetCamarasBloque(bloque);

            if (!ubicacionId) {
                selPlanta.innerHTML = '<option value="">Primero selecciona una ubicación</option>';
                return;
            }

            plantaLoading.classList.remove('d-none');
            try {
                const resp = await fetch(`/api/plantas/${ubicacionId}/`);
                const data = await resp.json();
                selPlanta.innerHTML = '<option value="">Selecciona una planta...</option>';
                data.forEach(p => {
                    const opt = document.createElement('option');
                    opt.value = p.id;
                    opt.textContent = p.nombre;
                    selPlanta.appendChild(opt);
                });
                selPlanta.disabled = false;
            } catch (err) {
                selPlanta.innerHTML = '<option value="">Error al cargar</option>';
            } finally {
                plantaLoading.classList.add('d-none');
            }
        });

        selPlanta.addEventListener('change', async function() {
            const plantaId = this.value;
            resetCamarasBloque(bloque);

            if (plantaId) {
                const otrasPlantas = Array.from(document.querySelectorAll('.sel-planta'))
                    .filter(s => s !== this)
                    .map(s => s.value);
                if (otrasPlantas.includes(plantaId)) {
                    alert('Esa planta ya está seleccionada en otro bloque.');
                    this.value = '';
                    return;
                }
            }

            if (!plantaId) {
                actualizarPlantaPrincipal();
                return;
            }

            camList.innerHTML = `
                <div class="cam-list-empty">
                    <span class="spinner-mini"></span>
                    <p>Cargando cámaras...</p>
                </div>`;

            try {
                const resp = await fetch(`/api/camaras/${plantaId}/`);
                const data = await resp.json();

                if (data.length === 0) {
                    camList.innerHTML = `
                        <div class="cam-list-empty">
                            <i class="bi bi-exclamation-triangle"></i>
                            <p>Esta planta no tiene cámaras registradas</p>
                        </div>`;
                    camToolbar.classList.add('d-none');
                    return;
                }

                renderCamarasBloque(bloque, data);
                camToolbar.classList.remove('d-none');
                actualizarPlantaPrincipal();
            } catch (err) {
                camList.innerHTML = `
                    <div class="cam-list-empty">
                        <i class="bi bi-exclamation-triangle"></i>
                        <p>Error al cargar cámaras</p>
                    </div>`;
            }
        });

        btnTodasGrupo.addEventListener('click', () => {
            bloque.querySelectorAll('.cam-item:not(.d-none) .cam-item-check').forEach(c => c.checked = true);
            actualizarConteoCamaras();
        });
        btnNingunaGrupo.addEventListener('click', () => {
            bloque.querySelectorAll('.cam-item-check').forEach(c => c.checked = false);
            actualizarConteoCamaras();
        });

        camSearch.addEventListener('input', function() {
            const q = this.value.toLowerCase();
            bloque.querySelectorAll('.cam-item').forEach(item => {
                const match = item.dataset.search.includes(q);
                item.classList.toggle('d-none', !match);
            });
        });

        plantasContainer.appendChild(clone);
    }

    function renderCamarasBloque(bloque, camaras) {
        const camList = bloque.querySelector('.cam-list');
        camList.innerHTML = '';
        camaras.forEach(c => {
            const item = document.createElement('label');
            item.className = 'cam-item';
            item.dataset.search = ((c.canal || '') + ' ' + c.nombre).toLowerCase();
            item.innerHTML = `
                <input type="checkbox" name="camaras" value="${c.id}" class="cam-item-check">
                <div class="cam-item-body">
                    <div class="cam-item-canal">${c.canal || '-'}</div>
                    <div class="cam-item-nombre">${c.nombre}</div>
                </div>
                <i class="bi bi-check-circle-fill cam-item-icon"></i>
            `;
            camList.appendChild(item);
        });

        camList.querySelectorAll('.cam-item-check').forEach(chk => {
            chk.addEventListener('change', actualizarConteoCamaras);
        });
    }

    function resetCamarasBloque(bloque) {
        const camList = bloque.querySelector('.cam-list');
        const camToolbar = bloque.querySelector('.cam-toolbar');
        camList.innerHTML = `
            <div class="cam-list-empty">
                <i class="bi bi-camera-video-off"></i>
                <p>Selecciona una planta para ver sus cámaras</p>
            </div>`;
        camToolbar.classList.add('d-none');
        actualizarConteoCamaras();
    }

    function renumerarBloques() {
        document.querySelectorAll('.planta-bloque').forEach((b, idx) => {
            b.querySelector('.planta-bloque-num').textContent = idx + 1;
            const btnQ = b.querySelector('.btn-quitar-planta');
            if (idx === 0) btnQ.classList.add('d-none');
            else btnQ.classList.remove('d-none');
        });
    }

    function actualizarConteoCamaras() {
        const checked = document.querySelectorAll('.cam-item-check:checked').length;
        camCounterValue.textContent = checked;
        document.getElementById('sum-cams').textContent = checked;
        camCounter.classList.toggle('cam-counter-active', checked > 0);
        actualizarResumen();
    }

    function actualizarPlantaPrincipal() {
        const primerSelect = document.querySelector('.sel-planta');
        if (primerSelect && primerSelect.value) {
            plantaInputOriginal.value = primerSelect.value;
            const primerUbi = document.querySelector('.sel-ubicacion');
            if (primerUbi) ubicacionInputOriginal.value = primerUbi.value;
        }
    }

    btnAgregarPlanta.addEventListener('click', crearBloquePlanta);

    crearBloquePlanta();

    const catCards = document.querySelectorAll('.cat-card');
    const categoriaInput = document.getElementById('id_categoria');
    const subcategoriaWrap = document.getElementById('subcategoria-wrap');
    const subcategoriaSel = document.getElementById('id_subcategoria');

    catCards.forEach(card => {
        card.addEventListener('click', function() {
            const cat = this.dataset.cat;
            catCards.forEach(c => c.classList.remove('selected'));
            this.classList.add('selected');
            categoriaInput.value = cat;

            const subs = SUBCATEGORIAS[cat] || [];
            subcategoriaSel.innerHTML = '<option value="">Selecciona una subcategoría...</option>';
            subs.forEach(s => {
                const opt = document.createElement('option');
                opt.value = s.value;
                opt.textContent = s.label;
                subcategoriaSel.appendChild(opt);
            });
            subcategoriaWrap.classList.remove('d-none');
            actualizarResumen();
        });
    });

    subcategoriaSel.addEventListener('change', actualizarResumen);

    const fechaInput = document.querySelector('input[name="fecha"]');
    const horaFallaInput = document.querySelector('input[name="hora_falla"]');
    const horaRestInput = document.querySelector('input[name="hora_restablecimiento"]');

    function sincronizarHoraFalla() {
        const now = new Date();
        const hh24 = now.getHours();
        const mm = String(now.getMinutes()).padStart(2, '0');
        if (horaFallaInput) {
            horaFallaInput.value = `${String(hh24).padStart(2, '0')}:${mm}`;
        }
        const textoEl = document.getElementById('horaFallaTexto');
        if (textoEl) {
            const ampm = hh24 >= 12 ? 'p. m.' : 'a. m.';
            const hh12 = String(hh24 % 12 || 12).padStart(2, '0');
            textoEl.textContent = `${hh12}:${mm} ${ampm}`;
        }
        actualizarResumen();
    }
    sincronizarHoraFalla();
    setInterval(sincronizarHoraFalla, 15000);
    const novedadFormEl = document.querySelector('form');
    if (novedadFormEl) {
        novedadFormEl.addEventListener('submit', sincronizarHoraFalla);
    }

    [fechaInput, horaFallaInput, horaRestInput].forEach(el => {
        if (el) {
            el.addEventListener('change', actualizarResumen);
            el.addEventListener('input', actualizarResumen);
        }
    });

    function setSummary(id, text, isEmpty = false) {
        const el = document.getElementById(id);
        if (!el) return;
        if (isEmpty) {
            el.innerHTML = '<span class="summary-empty">' + text + '</span>';
        } else {
            el.textContent = text;
        }
    }

    function actualizarResumen() {
        if (fechaInput && fechaInput.value) {
            const [y, m, d] = fechaInput.value.split('-').map(Number);
            const dt = new Date(y, m - 1, d);
            const dias = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb'];
            const meses = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
            setSummary('sum-fecha', `${dias[dt.getDay()]}, ${String(d).padStart(2, '0')} ${meses[m - 1]} ${y}`);
        } else {
            setSummary('sum-fecha', '—', true);
        }

        const plantasSel = Array.from(document.querySelectorAll('.sel-planta'))
            .filter(s => s.value)
            .map(s => s.options[s.selectedIndex].text);
        if (plantasSel.length === 0) {
            setSummary('sum-plantas', '—', true);
        } else if (plantasSel.length === 1) {
            setSummary('sum-plantas', plantasSel[0]);
        } else {
            setSummary('sum-plantas', plantasSel.length + ' plantas: ' + plantasSel.join(', '));
        }

        if (categoriaInput.value) {
            const card = document.querySelector(`.cat-card[data-cat="${categoriaInput.value}"]`);
            const nombre = card ? card.querySelector('.cat-card-name').textContent : categoriaInput.value;
            setSummary('sum-categoria', nombre);
        } else {
            setSummary('sum-categoria', '—', true);
        }
        if (subcategoriaSel.value) {
            setSummary('sum-subcategoria', subcategoriaSel.options[subcategoriaSel.selectedIndex].text);
        } else {
            setSummary('sum-subcategoria', '—', true);
        }
        if (horaFallaInput && horaFallaInput.value) {
            setSummary('sum-hora-falla', horaFallaInput.value);
        } else {
            setSummary('sum-hora-falla', '—', true);
        }
        if (horaRestInput && horaRestInput.value) {
            setSummary('sum-hora-rest', horaRestInput.value);
        } else {
            setSummary('sum-hora-rest', 'En curso', true);
        }

        const durEl = document.getElementById('sum-duracion');
        if (horaFallaInput && horaFallaInput.value && horaRestInput && horaRestInput.value) {
            const [h1, m1] = horaFallaInput.value.split(':').map(Number);
            const [h2, m2] = horaRestInput.value.split(':').map(Number);
            let min1 = h1 * 60 + m1;
            let min2 = h2 * 60 + m2;
            if (min2 < min1) min2 += 24 * 60;
            const diff = min2 - min1;
            const hrs = Math.floor(diff / 60);
            const mins = diff % 60;
            durEl.textContent = `${hrs}h ${String(mins).padStart(2, '0')}m`;
            durEl.classList.remove('summary-pending');
        } else {
            durEl.textContent = 'En curso';
            durEl.classList.add('summary-pending');
        }
    }

    document.getElementById('novedadForm').addEventListener('submit', function(e) {
        actualizarPlantaPrincipal();
        const totalCams = document.querySelectorAll('.cam-item-check:checked').length;
        if (totalCams === 0) {
            e.preventDefault();
            alert('Debes seleccionar al menos una cámara antes de registrar la novedad.');
            return;
        }
        const btn = document.getElementById('submitBtn');
        if (btn) {
            if (btn.dataset.enviando === 'true') {
                e.preventDefault();
                return;
            }
            btn.dataset.enviando = 'true';
            btn.disabled = true;
            btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" role="status"></span>Registrando novedad...';
        }
    });
})();
