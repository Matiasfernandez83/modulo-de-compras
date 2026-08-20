// Módulo de Vista de Detalle de Artículo (pantalla completa con routing por hash)
import { ArticulosAPI, API } from '../api.js';

let currentArticuloId = null;
let currentArticuloData = null;
let categorias = [];

export async function initArticuloDetalle(id) {
    currentArticuloId = id;
    const contentArea = document.getElementById('content-area');
    if (contentArea) {
        contentArea.innerHTML = '<div class="card"><div class="card-body flex-center" style="padding:50px"><div class="spinner"></div></div></div>';
    }

    try {
        const [articulo, compras, precios, cats] = await Promise.all([
            ArticulosAPI.getById(id).catch(() => null),
            API.get(`/articulos/${id}/historial-compras`).catch(() => []),
            API.get(`/articulos/${id}/historial-precios`).catch(() => []),
            ArticulosAPI.getCategorias().catch(() => [])
        ]);

        categorias = cats || [];

        if (!articulo || articulo.error) {
            renderNotFound();
            return;
        }

        currentArticuloData = articulo;
        renderDetalleView(articulo, compras || [], precios || []);
    } catch (error) {
        console.error('Error al cargar el detalle del artículo:', error);
        renderNotFound();
    }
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

function renderNotFound() {
    const contentArea = document.getElementById('content-area');
    if (!contentArea) return;
    contentArea.innerHTML = `
        <div class="card">
            <div class="card-body text-center" style="padding: 40px;">
                <h3>⚠️ Artículo no encontrado</h3>
                <p class="text-muted">El artículo solicitado no existe o fue eliminado.</p>
                <div style="margin-top: 20px;">
                    <a href="#articulos" class="btn btn-primary">← Volver a Artículos</a>
                </div>
            </div>
        </div>
    `;
}

function renderDetalleView(art, compras, precios) {
    const contentArea = document.getElementById('content-area');
    if (!contentArea) return;

    const tablaCompras = compras.length === 0
        ? '<p class="text-muted">Sin órdenes de compra registradas para este artículo</p>'
        : `<div class="table-responsive">
            <table class="table">
                <thead><tr>
                    <th>N° OC</th><th>Fecha</th><th>Proveedor</th>
                    <th>Cantidad</th><th>Precio Unit.</th><th>Subtotal</th><th>Estado</th>
                </tr></thead>
                <tbody>
                    ${compras.map(c => `<tr>
                        <td><strong>${escapeHtml(c.numero || c.comprobante_id)}</strong></td>
                        <td>${c.fecha_emision ? new Date(c.fecha_emision).toLocaleDateString('es-AR') : '-'}</td>
                        <td>${escapeHtml(c.proveedor)}</td>
                        <td>${c.cantidad}</td>
                        <td>$${(c.precio_unitario || 0).toLocaleString('es-AR', {minimumFractionDigits:2})}</td>
                        <td>$${(c.subtotal || 0).toLocaleString('es-AR', {minimumFractionDigits:2})}</td>
                        <td><span class="badge badge-info">${escapeHtml(c.estado || '-')}</span></td>
                    </tr>`).join('')}
                </tbody>
            </table>
           </div>`;

    const tablaPrecios = precios.length === 0
        ? '<p class="text-muted">Sin historial de precios para este artículo</p>'
        : `<div class="table-responsive">
            <table class="table">
                <thead><tr>
                    <th>Lista</th><th>Proveedor</th><th>Vigencia</th>
                    <th>Precio Bruto</th><th>Desc %</th><th>IVA %</th><th>Precio Neto</th>
                </tr></thead>
                <tbody>
                    ${precios.map(p => `<tr>
                        <td>${escapeHtml(p.lista)}</td>
                        <td>${escapeHtml(p.proveedor)}</td>
                        <td>${p.fecha_vigencia ? new Date(p.fecha_vigencia).toLocaleDateString('es-AR') : '-'}</td>
                        <td>$${(p.precio_bruto || 0).toLocaleString('es-AR', {minimumFractionDigits:2})}</td>
                        <td>${p.descuento_porcentaje || 0}%</td>
                        <td>${p.iva_porcentaje || 0}%</td>
                        <td><strong>$${(p.precio_neto || 0).toLocaleString('es-AR', {minimumFractionDigits:2})}</strong></td>
                    </tr>`).join('')}
                </tbody>
            </table>
           </div>`;

    contentArea.innerHTML = `
        <div class="card">
            <div class="card-header" style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
                <div style="display:flex; align-items:center; gap:12px;">
                    <a href="#articulos" class="btn btn-secondary">← Volver a Artículos</a>
                    <h2 class="card-title" style="margin:0;">
                        ${escapeHtml(art.codigo_interno)} — ${escapeHtml(art.nombre || art.descripcion)}
                    </h2>
                </div>
                <div>
                    <button class="btn btn-primary" onclick="window.articuloDetalleModule.editArticulo()">✏️ Editar</button>
                </div>
            </div>
            <div class="card-body">
                <!-- Tarjeta de Datos Básicos -->
                <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:16px; background:#f8f9fa; padding:16px; border-radius:6px; margin-bottom:24px;">
                    <div><p style="margin:4px 0;"><strong>Código Interno:</strong> ${escapeHtml(art.codigo_interno)}</p></div>
                    <div><p style="margin:4px 0;"><strong>Cód. Softland:</strong> ${escapeHtml(art.codigo_softland || '-')}</p></div>
                    <div><p style="margin:4px 0;"><strong>Nombre:</strong> ${escapeHtml(art.nombre || art.descripcion)}</p></div>
                    <div><p style="margin:4px 0;"><strong>Descripción:</strong> ${escapeHtml(art.descripcion || '-')}</p></div>
                    <div><p style="margin:4px 0;"><strong>Rubro / Subrubro:</strong> ${escapeHtml([art.rubro, art.subrubro].filter(Boolean).join(' / ') || '-')}</p></div>
                    <div><p style="margin:4px 0;"><strong>Categoría:</strong> ${escapeHtml(art.categoria_nombre || '-')}</p></div>
                    <div><p style="margin:4px 0;"><strong>Unidad de Medida:</strong> ${escapeHtml(art.unidad_medida || '-')}</p></div>
                    <div><p style="margin:4px 0;"><strong>Fecha de Alta:</strong> ${art.fecha_creacion ? new Date(art.fecha_creacion).toLocaleDateString('es-AR') : '-'}</p></div>
                </div>

                <!-- Historial OC -->
                <h4 style="border-bottom:2px solid var(--primary-color); padding-bottom:6px; margin-bottom:12px">
                    📋 Historial de Órdenes de Compra (${compras.length})
                </h4>
                ${tablaCompras}

                <!-- Historial Precios -->
                <h4 style="border-bottom:2px solid var(--primary-color); padding-bottom:6px; margin:24px 0 12px">
                    💰 Historial de Listas de Precios (${precios.length})
                </h4>
                ${tablaPrecios}
            </div>
        </div>

        <!-- Modal Editar Artículo desde el Detalle -->
        <div id="articulo-detalle-edit-modal" class="modal-overlay" style="display: none;">
            <div class="modal">
                <div class="modal-header">
                    <h3 class="modal-title">Editar Artículo</h3>
                    <button class="modal-close" onclick="window.articuloDetalleModule.closeEditModal()">&times;</button>
                </div>
                <div class="modal-body">
                    <form id="articulo-detalle-form">
                        <div class="form-group">
                            <label for="art-det-codigo">Código Interno *</label>
                            <input type="text" id="art-det-codigo" name="codigo_interno" required>
                        </div>
                        <div class="form-group">
                            <label for="art-det-codigo-softland">Código Softland</label>
                            <input type="text" id="art-det-codigo-softland" name="codigo_softland">
                        </div>
                        <div class="form-group">
                            <label for="art-det-nombre">Nombre *</label>
                            <input type="text" id="art-det-nombre" name="nombre" required>
                        </div>
                        <div class="form-group">
                            <label for="art-det-descripcion">Descripción</label>
                            <input type="text" id="art-det-descripcion" name="descripcion">
                        </div>
                        <div class="form-group">
                            <label for="art-det-rubro">Rubro</label>
                            <input type="text" id="art-det-rubro" name="rubro">
                        </div>
                        <div class="form-group">
                            <label for="art-det-subrubro">Subrubro</label>
                            <input type="text" id="art-det-subrubro" name="subrubro">
                        </div>
                        <div class="form-group">
                            <label for="art-det-categoria">Categoría</label>
                            <select id="art-det-categoria" name="categoria_id">
                                <option value="">Seleccione...</option>
                            </select>
                        </div>
                        <div class="form-group">
                            <label for="art-det-unidad">Unidad de Medida</label>
                            <input type="text" id="art-det-unidad" name="unidad_medida" placeholder="KG, UN, LT, etc.">
                        </div>
                    </form>
                </div>
                <div class="modal-footer">
                    <button class="btn btn-secondary" onclick="window.articuloDetalleModule.closeEditModal()">Cancelar</button>
                    <button class="btn btn-primary" onclick="window.articuloDetalleModule.saveEditArticulo()">Guardar</button>
                </div>
            </div>
        </div>
    `;
}

function editArticulo() {
    if (!currentArticuloData) return;
    const a = currentArticuloData;

    const sel = document.getElementById('art-det-categoria');
    if (sel) {
        sel.innerHTML = '<option value="">Seleccione...</option>';
        (categorias || []).forEach(c => {
            const opt = document.createElement('option');
            opt.value = c.id;
            opt.textContent = c.nombre;
            if (c.id === a.categoria_id) opt.selected = true;
            sel.appendChild(opt);
        });
    }

    document.getElementById('art-det-codigo').value = a.codigo_interno || '';
    document.getElementById('art-det-codigo-softland').value = a.codigo_softland || '';
    document.getElementById('art-det-nombre').value = a.nombre || '';
    document.getElementById('art-det-descripcion').value = a.descripcion || '';
    document.getElementById('art-det-rubro').value = a.rubro || '';
    document.getElementById('art-det-subrubro').value = a.subrubro || '';
    document.getElementById('art-det-categoria').value = a.categoria_id || '';
    document.getElementById('art-det-unidad').value = a.unidad_medida || '';

    const modal = document.getElementById('articulo-detalle-edit-modal');
    if (modal) modal.style.display = 'flex';
}

function closeEditModal() {
    const modal = document.getElementById('articulo-detalle-edit-modal');
    if (modal) modal.style.display = 'none';
}

async function saveEditArticulo() {
    if (!currentArticuloId) return;

    const data = {
        codigo_interno: document.getElementById('art-det-codigo').value,
        codigo_softland: document.getElementById('art-det-codigo-softland').value,
        nombre: document.getElementById('art-det-nombre').value,
        descripcion: document.getElementById('art-det-descripcion').value,
        rubro: document.getElementById('art-det-rubro').value,
        subrubro: document.getElementById('art-det-subrubro').value,
        categoria_id: document.getElementById('art-det-categoria').value || null,
        unidad_medida: document.getElementById('art-det-unidad').value,
    };

    try {
        await ArticulosAPI.update(currentArticuloId, data);
        alert('Artículo actualizado exitosamente');
        closeEditModal();
        await initArticuloDetalle(currentArticuloId);
    } catch (error) {
        alert('Error al guardar artículo: ' + error.message);
    }
}

window.articuloDetalleModule = {
    editArticulo,
    closeEditModal,
    saveEditArticulo
};
