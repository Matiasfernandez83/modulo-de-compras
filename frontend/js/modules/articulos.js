// Módulo de artículos con paginación server-side, filtros, ordenamiento, búsqueda y navegabilidad por hash
import { ArticulosAPI, API } from '../api.js';

let articulos = [];
let categorias = [];
let rubrosData = [];
let editingId = null;
let debounceTimer = null;

let estado = {
    q: '',
    rubro: '',
    subrubro: '',
    page: 1,
    perPage: 50,
    sort: 'nombre',
    order: 'asc',
    total: 0,
    pages: 0
};

export async function initArticulos() {
    const savedState = sessionStorage.getItem('articulos:estado');
    if (savedState) {
        try {
            const parsed = JSON.parse(savedState);
            estado = { ...estado, ...parsed };
        } catch {}
    }
    renderArticulosView();
    await Promise.all([
        loadCategorias(),
        loadRubros()
    ]);
    poblarSelectsFiltro();
    await loadArticulos();
}

function guardarEstado() {
    sessionStorage.setItem('articulos:estado', JSON.stringify({
        q: estado.q,
        rubro: estado.rubro,
        subrubro: estado.subrubro,
        page: estado.page,
        perPage: estado.perPage,
        sort: estado.sort,
        order: estado.order
    }));
}

function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#039;');
}

function renderArticulosView() {
    const contentArea = document.getElementById('content-area');
    if (!contentArea) return;

    contentArea.innerHTML = `
        <div class="card">
            <div class="card-header">
                <h2 class="card-title">Artículos</h2>
                <div style="display: flex; gap: 8px; flex-wrap:wrap;">
                    <a href="${window.location.origin}/api/articulos/template"
                       class="btn btn-secondary" download title="Descargar planilla Excel para carga masiva">
                        📥 Descargar Template Excel
                    </a>
                    <button class="btn btn-secondary" onclick="window.articulosModule.showUploadModal()">
                        📤 Importar Excel
                    </button>
                    <button class="btn btn-secondary" onclick="window.articulosModule.exportar()">
                        📊 Exportar Excel
                    </button>
                    <button class="btn btn-primary" onclick="window.articulosModule.showCreateModal()">
                        + Nuevo Artículo
                    </button>
                </div>
            </div>

            <!-- Barra de Filtros -->
            <div style="padding: 16px; background-color: #f8f9fa; border-bottom: 1px solid #eee; display: flex; flex-wrap: wrap; gap: 12px; align-items: center;">
                <div style="flex: 1; min-width: 200px;">
                    <input type="text" id="filtro-q" class="form-control" placeholder="Buscar por código, nombre, rubro..." value="${escapeHtml(estado.q)}">
                </div>
                <div style="min-width: 160px;">
                    <select id="filtro-rubro" class="form-control">
                        <option value="">Todos los rubros</option>
                    </select>
                </div>
                <div style="min-width: 160px;">
                    <select id="filtro-subrubro" class="form-control">
                        <option value="">Todos los subrubros</option>
                    </select>
                </div>
                <div style="min-width: 130px; display: flex; align-items: center; gap: 6px;">
                    <label for="filtro-per-page" style="margin:0; font-size: 0.85rem; color: #666; white-space: nowrap;">Mostrar:</label>
                    <select id="filtro-per-page" class="form-control" style="width: auto;">
                        <option value="25" ${estado.perPage === 25 ? 'selected' : ''}>25</option>
                        <option value="50" ${estado.perPage === 50 ? 'selected' : ''}>50</option>
                        <option value="100" ${estado.perPage === 100 ? 'selected' : ''}>100</option>
                        <option value="200" ${estado.perPage === 200 ? 'selected' : ''}>200</option>
                    </select>
                </div>
                <div>
                    <button class="btn btn-secondary btn-sm" onclick="window.articulosModule.limpiarFiltros()">Limpiar filtros</button>
                </div>
            </div>

            <p style="padding: 8px 16px; margin:0; color:#666; font-size:0.85rem">
                💡 <strong>Doble click</strong> en una fila para abrir el detalle del artículo (Ctrl+click en el código para abrirlo en otra pestaña)
            </p>
            <div class="card-body">
                <div id="articulos-table-container">
                    <div class="flex-center" style="padding: 40px;">
                        <div class="spinner"></div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Modal importar Excel -->
        <div id="upload-modal" class="modal-overlay" style="display: none;">
            <div class="modal">
                <div class="modal-header">
                    <h3 class="modal-title">Importar Artículos desde Excel</h3>
                    <button class="modal-close" onclick="window.articulosModule.closeUploadModal()">&times;</button>
                </div>
                <div class="modal-body">
                    <div class="upload-area" id="upload-area">
                        <div class="upload-icon">📁</div>
                        <p><strong>Arrastrá tu archivo Excel aquí</strong></p>
                        <p>o hacé click para seleccionar</p>
                        <input type="file" id="file-input" accept=".xlsx,.xls" style="display: none;">
                        <button class="btn btn-secondary" onclick="document.getElementById('file-input').click()">
                            Seleccionar Archivo
                        </button>
                    </div>
                    <div style="margin-top:12px; text-align:center">
                        <a href="${window.location.origin}/api/articulos/template" download class="btn btn-secondary btn-sm">
                            📥 Descargar Template
                        </a>
                    </div>
                    <div id="upload-result" style="margin-top: 20px;"></div>
                </div>
            </div>
        </div>

        <!-- Modal crear/editar artículo -->
        <div id="articulo-modal" class="modal-overlay" style="display: none;">
            <div class="modal">
                <div class="modal-header">
                    <h3 class="modal-title" id="articulo-modal-titulo">Nuevo Artículo</h3>
                    <button class="modal-close" onclick="window.articulosModule.closeModal()">&times;</button>
                </div>
                <div class="modal-body">
                    <form id="articulo-form">
                        <div class="form-group">
                            <label for="art-codigo">Código Interno *</label>
                            <input type="text" id="art-codigo" name="codigo_interno" required>
                        </div>
                        <div class="form-group">
                            <label for="art-codigo-softland">Código Softland</label>
                            <input type="text" id="art-codigo-softland" name="codigo_softland">
                        </div>
                        <div class="form-group">
                            <label for="art-nombre">Nombre *</label>
                            <input type="text" id="art-nombre" name="nombre" required>
                        </div>
                        <div class="form-group">
                            <label for="art-descripcion">Descripción</label>
                            <input type="text" id="art-descripcion" name="descripcion">
                        </div>
                        <div class="form-group">
                            <label for="art-rubro">Rubro</label>
                            <input type="text" id="art-rubro" name="rubro">
                        </div>
                        <div class="form-group">
                            <label for="art-subrubro">Subrubro</label>
                            <input type="text" id="art-subrubro" name="subrubro">
                        </div>
                        <div class="form-group">
                            <label for="art-categoria">Categoría</label>
                            <select id="art-categoria" name="categoria_id">
                                <option value="">Seleccione...</option>
                            </select>
                        </div>
                        <div class="form-group">
                            <label for="art-unidad">Unidad de Medida</label>
                            <input type="text" id="art-unidad" name="unidad_medida" placeholder="KG, UN, LT, etc.">
                        </div>
                    </form>
                </div>
                <div class="modal-footer">
                    <button class="btn btn-secondary" onclick="window.articulosModule.closeModal()">Cancelar</button>
                    <button class="btn btn-primary" onclick="window.articulosModule.saveArticulo()">Guardar</button>
                </div>
            </div>
        </div>
    `;

    setupFiltrosEvents();
    setupDragAndDrop();
}

function setupFiltrosEvents() {
    const inputQ = document.getElementById('filtro-q');
    const selectRubro = document.getElementById('filtro-rubro');
    const selectSubrubro = document.getElementById('filtro-subrubro');
    const selectPerPage = document.getElementById('filtro-per-page');

    if (inputQ) {
        inputQ.addEventListener('input', (e) => {
            clearTimeout(debounceTimer);
            debounceTimer = setTimeout(() => {
                estado.q = e.target.value;
                estado.page = 1;
                guardarEstado();
                loadArticulos();
            }, 300);
        });
    }

    if (selectRubro) {
        selectRubro.addEventListener('change', (e) => {
            estado.rubro = e.target.value;
            estado.subrubro = '';
            estado.page = 1;
            poblarSubrubros();
            guardarEstado();
            loadArticulos();
        });
    }

    if (selectSubrubro) {
        selectSubrubro.addEventListener('change', (e) => {
            estado.subrubro = e.target.value;
            estado.page = 1;
            guardarEstado();
            loadArticulos();
        });
    }

    if (selectPerPage) {
        selectPerPage.addEventListener('change', (e) => {
            estado.perPage = parseInt(e.target.value) || 50;
            estado.page = 1;
            guardarEstado();
            loadArticulos();
        });
    }
}

async function loadCategorias() {
    try {
        categorias = await ArticulosAPI.getCategorias();
    } catch { categorias = []; }
}

async function loadRubros() {
    try {
        rubrosData = await ArticulosAPI.getRubros();
    } catch { rubrosData = []; }
}

function poblarSelectsFiltro() {
    const selectRubro = document.getElementById('filtro-rubro');
    if (!selectRubro) return;

    selectRubro.innerHTML = '<option value="">Todos los rubros</option>';
    (rubrosData || []).forEach(item => {
        if (item.rubro) {
            const opt = document.createElement('option');
            opt.value = item.rubro;
            opt.textContent = item.rubro;
            if (item.rubro === estado.rubro) opt.selected = true;
            selectRubro.appendChild(opt);
        }
    });

    poblarSubrubros();
}

function poblarSubrubros() {
    const selectSubrubro = document.getElementById('filtro-subrubro');
    if (!selectSubrubro) return;

    selectSubrubro.innerHTML = '<option value="">Todos los subrubros</option>';
    if (!estado.rubro) return;

    const itemRubro = (rubrosData || []).find(r => r.rubro === estado.rubro);
    const subrubros = itemRubro ? itemRubro.subrubros : [];

    subrubros.forEach(sub => {
        if (sub) {
            const opt = document.createElement('option');
            opt.value = sub;
            opt.textContent = sub;
            if (sub === estado.subrubro) opt.selected = true;
            selectSubrubro.appendChild(opt);
        }
    });
}

function poblarSelectCategorias() {
    const sel = document.getElementById('art-categoria');
    if (!sel) return;
    sel.innerHTML = '<option value="">Seleccione...</option>';
    (categorias || []).forEach(c => {
        const opt = document.createElement('option');
        opt.value = c.id;
        opt.textContent = c.nombre;
        sel.appendChild(opt);
    });
}

async function loadArticulos() {
    const container = document.getElementById('articulos-table-container');
    if (container) {
        container.innerHTML = '<div class="flex-center" style="padding: 40px;"><div class="spinner"></div></div>';
    }

    try {
        const resp = await ArticulosAPI.getAll({
            q: estado.q,
            rubro: estado.rubro,
            subrubro: estado.subrubro,
            page: estado.page,
            per_page: estado.perPage,
            sort: estado.sort,
            order: estado.order
        });

        if (resp && typeof resp === 'object' && Array.isArray(resp.items)) {
            articulos = resp.items;
            estado.total = resp.total || 0;
            estado.page = resp.page || 1;
            estado.perPage = resp.per_page || 50;
            estado.pages = resp.pages || 0;
        } else if (Array.isArray(resp)) {
            articulos = resp;
            estado.total = resp.length;
            estado.page = 1;
            estado.pages = 1;
        } else {
            articulos = [];
            estado.total = 0;
            estado.pages = 0;
        }

        guardarEstado();
        renderArticulosTable();
    } catch (error) {
        console.error('Error loading articulos:', error);
        if (container) {
            container.innerHTML = '<p class="error-message">Error al cargar artículos</p>';
        }
    }
}

function getSortIndicator(field) {
    if (estado.sort !== field) return '';
    return estado.order === 'asc' ? ' ▲' : ' ▼';
}

function renderArticulosTable() {
    const container = document.getElementById('articulos-table-container');
    if (!container) return;

    if (articulos.length === 0) {
        container.innerHTML = '<p class="text-center" style="padding: 20px;">No se encontraron artículos con los filtros aplicados.</p>';
        return;
    }

    const fromItem = (estado.page - 1) * estado.perPage + 1;
    const toItem = Math.min(estado.page * estado.perPage, estado.total);
    const infoText = estado.total > 0 ? `Mostrando ${fromItem}–${toItem} de ${estado.total} artículos` : 'Mostrando 0 de 0 artículos';

    const html = `
        <table class="table" id="articulos-tabla">
            <thead>
                <tr>
                    <th style="cursor:pointer" onclick="window.articulosModule.changeSort('codigo_interno')">
                        Código${getSortIndicator('codigo_interno')}
                    </th>
                    <th style="cursor:pointer" onclick="window.articulosModule.changeSort('codigo_softland')">
                        Cód. Softland${getSortIndicator('codigo_softland')}
                    </th>
                    <th style="cursor:pointer" onclick="window.articulosModule.changeSort('nombre')">
                        Nombre${getSortIndicator('nombre')}
                    </th>
                    <th style="cursor:pointer" onclick="window.articulosModule.changeSort('rubro')">
                        Rubro / Subrubro${getSortIndicator('rubro')}
                    </th>
                    <th>Categoría</th>
                    <th>Unidad</th>
                    <th>Acciones</th>
                </tr>
            </thead>
            <tbody>
                ${articulos.map(a => {
                    const rubroStr = [a.rubro, a.subrubro].filter(Boolean).map(escapeHtml).join(' / ') || '-';
                    return `
                    <tr data-id="${a.id}" style="cursor:pointer">
                        <td>
                            <a href="#articulos/${a.id}" style="color: var(--primary-color); font-weight: bold; text-decoration: underline;" onclick="event.stopPropagation();">
                                ${escapeHtml(a.codigo_interno)}
                            </a>
                        </td>
                        <td>${escapeHtml(a.codigo_softland || '-')}</td>
                        <td>${escapeHtml(a.nombre || a.descripcion)}</td>
                        <td>${rubroStr}</td>
                        <td>${escapeHtml(a.categoria || a.categoria_nombre || '-')}</td>
                        <td>${escapeHtml(a.unidad_medida || '-')}</td>
                        <td onclick="event.stopPropagation()">
                            <button class="btn btn-sm btn-secondary"
                                    onclick="window.articulosModule.editArticulo(${a.id})">✏️ Editar</button>
                        </td>
                    </tr>
                    `;
                }).join('')}
            </tbody>
        </table>

        <!-- Paginador -->
        <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 16px; flex-wrap: wrap; gap: 12px;">
            <div style="font-size: 0.9rem; color: #666;">
                ${infoText}
            </div>
            <div style="display: flex; align-items: center; gap: 8px;">
                <button class="btn btn-secondary btn-sm" ${estado.page <= 1 ? 'disabled' : ''} onclick="window.articulosModule.irAPagina(1)">« Primera</button>
                <button class="btn btn-secondary btn-sm" ${estado.page <= 1 ? 'disabled' : ''} onclick="window.articulosModule.irAPagina(${estado.page - 1})">‹ Anterior</button>
                <span style="font-size: 0.9rem;">Página ${estado.page} de ${estado.pages || 1}</span>
                <button class="btn btn-secondary btn-sm" ${estado.page >= estado.pages ? 'disabled' : ''} onclick="window.articulosModule.irAPagina(${estado.page + 1})">Siguiente ›</button>
                <button class="btn btn-secondary btn-sm" ${estado.page >= estado.pages ? 'disabled' : ''} onclick="window.articulosModule.irAPagina(${estado.pages})">Última »</button>
                
                <div style="display: inline-flex; align-items: center; gap: 4px; margin-left: 8px;">
                    <input type="number" id="input-ir-pagina" min="1" max="${estado.pages || 1}" style="width: 60px;" class="form-control form-control-sm" placeholder="${estado.page}">
                    <button class="btn btn-secondary btn-sm" onclick="window.articulosModule.submitIrAPagina()">Ir</button>
                </div>
            </div>
        </div>
    `;

    container.innerHTML = html;

    // Doble click en fila → navega al detalle por hash
    document.querySelectorAll('#articulos-tabla tbody tr').forEach(tr => {
        tr.addEventListener('dblclick', () => {
            const id = parseInt(tr.dataset.id);
            if (id) {
                window.location.hash = `#articulos/${id}`;
            }
        });
    });
}

function changeSort(field) {
    if (estado.sort === field) {
        estado.order = estado.order === 'asc' ? 'desc' : 'asc';
    } else {
        estado.sort = field;
        estado.order = 'asc';
    }
    estado.page = 1;
    guardarEstado();
    loadArticulos();
}

function irAPagina(p) {
    if (p < 1 || (estado.pages > 0 && p > estado.pages)) return;
    estado.page = p;
    guardarEstado();
    loadArticulos();
}

function submitIrAPagina() {
    const input = document.getElementById('input-ir-pagina');
    if (!input) return;
    const p = parseInt(input.value);
    if (!isNaN(p)) {
        irAPagina(p);
    }
}

function limpiarFiltros() {
    estado.q = '';
    estado.rubro = '';
    estado.subrubro = '';
    estado.page = 1;
    
    const inputQ = document.getElementById('filtro-q');
    if (inputQ) inputQ.value = '';
    
    const selectRubro = document.getElementById('filtro-rubro');
    if (selectRubro) selectRubro.value = '';
    
    poblarSubrubros();
    guardarEstado();
    loadArticulos();
}

function showUploadModal() {
    document.getElementById('upload-modal').style.display = 'flex';
    document.getElementById('upload-result').innerHTML = '';
}

function closeUploadModal() {
    document.getElementById('upload-modal').style.display = 'none';
}

function showCreateModal() {
    editingId = null;
    document.getElementById('articulo-modal-titulo').textContent = 'Nuevo Artículo';
    document.getElementById('articulo-form').reset();
    poblarSelectCategorias();
    document.getElementById('articulo-modal').style.display = 'flex';
}

function editArticulo(id) {
    const a = articulos.find(x => x.id === id);
    if (!a) return;

    editingId = id;
    document.getElementById('articulo-modal-titulo').textContent = 'Editar Artículo';
    poblarSelectCategorias();

    document.getElementById('art-codigo').value = a.codigo_interno || '';
    document.getElementById('art-codigo-softland').value = a.codigo_softland || '';
    document.getElementById('art-nombre').value = a.nombre || '';
    document.getElementById('art-descripcion').value = a.descripcion || '';
    document.getElementById('art-rubro').value = a.rubro || '';
    document.getElementById('art-subrubro').value = a.subrubro || '';
    document.getElementById('art-categoria').value = a.categoria_id || '';
    document.getElementById('art-unidad').value = a.unidad_medida || '';

    document.getElementById('articulo-modal').style.display = 'flex';
}

function closeModal() {
    document.getElementById('articulo-modal').style.display = 'none';
    editingId = null;
}

async function saveArticulo() {
    const data = {
        codigo_interno: document.getElementById('art-codigo').value,
        codigo_softland: document.getElementById('art-codigo-softland').value,
        nombre: document.getElementById('art-nombre').value,
        descripcion: document.getElementById('art-descripcion').value,
        rubro: document.getElementById('art-rubro').value,
        subrubro: document.getElementById('art-subrubro').value,
        categoria_id: document.getElementById('art-categoria').value || null,
        unidad_medida: document.getElementById('art-unidad').value,
    };

    try {
        if (editingId) {
            await ArticulosAPI.update(editingId, data);
            alert('Artículo actualizado exitosamente');
        } else {
            await ArticulosAPI.create(data);
            alert('Artículo creado exitosamente');
        }
        closeModal();
        await loadRubros();
        poblarSelectsFiltro();
        await loadArticulos();
    } catch (error) {
        alert('Error al guardar artículo: ' + error.message);
    }
}

async function exportar() {
    const a = document.createElement('a');
    a.href = `${window.location.origin}/api/export/articulos`;
    a.download = 'articulos.xlsx';
    a.click();
}

function setupDragAndDrop() {
    const uploadArea = document.getElementById('upload-area');
    const fileInput = document.getElementById('file-input');
    if (!uploadArea || !fileInput) return;

    ['dragenter','dragover','dragleave','drop'].forEach(e =>
        uploadArea.addEventListener(e, ev => { ev.preventDefault(); ev.stopPropagation(); }));

    ['dragenter','dragover'].forEach(e => uploadArea.addEventListener(e, () => {
        uploadArea.style.borderColor = 'var(--primary-color)';
        uploadArea.style.background = 'rgba(198,34,0,0.05)';
    }));

    ['dragleave','drop'].forEach(e => uploadArea.addEventListener(e, () => {
        uploadArea.style.borderColor = '#ddd';
        uploadArea.style.background = '#f9f9f9';
    }));

    uploadArea.addEventListener('drop', e => {
        if (e.dataTransfer.files.length) handleFile(e.dataTransfer.files[0]);
    });

    fileInput.addEventListener('change', e => {
        if (e.target.files.length) handleFile(e.target.files[0]);
    });
}

async function handleFile(file) {
    const resultDiv = document.getElementById('upload-result');
    if (!file.name.match(/\.(xlsx|xls)$/i)) {
        resultDiv.innerHTML = '<div class="error-message">❌ Formato inválido. Usá .xlsx o .xls</div>';
        return;
    }
    resultDiv.innerHTML = '<p>📤 Subiendo archivo...</p>';

    const formData = new FormData();
    formData.append('file', file);

    try {
        const response = await fetch(`${window.location.origin}/api/upload/articulos`, {
            method: 'POST',
            credentials: 'include',
            body: formData
        });
        const data = await response.json();
        if (response.ok) {
            resultDiv.innerHTML = `<div class="success-message">
                ✅ Importación exitosa. Insertados: ${data.insertados || 0} de ${data.total || 0}
                ${data.errores?.length ? `<br><small>${data.errores.join(', ')}</small>` : ''}
            </div>`;
            setTimeout(async () => {
                await loadRubros();
                poblarSelectsFiltro();
                await loadArticulos();
            }, 1000);
        } else {
            resultDiv.innerHTML = `<div class="error-message">❌ ${data.error || 'Error al procesar'}</div>`;
        }
    } catch (e) {
        resultDiv.innerHTML = `<div class="error-message">❌ Error de conexión: ${e.message}</div>`;
    }
}

window.articulosModule = {
    showUploadModal,
    closeUploadModal,
    showCreateModal,
    editArticulo,
    closeModal,
    saveArticulo,
    exportar,
    changeSort,
    irAPagina,
    submitIrAPagina,
    limpiarFiltros
};
