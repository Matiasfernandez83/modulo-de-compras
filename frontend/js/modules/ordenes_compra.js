// Módulo de Órdenes de Compra
import { OrdenesCompraAPI, ProveedoresAPI, ArticulosAPI, API } from '../api.js';

let ordenes = [];
let currentOrdenId = null;

export async function initOrdenesCompra() {
    renderOrdenesCompraView();
    await loadOrdenes();
}

function renderOrdenesCompraView() {
    const contentArea = document.getElementById('content-area');
    contentArea.innerHTML = `
        <div class="card">
            <div class="card-header">
                <h2 class="card-title">Órdenes de Compra</h2>
                <button class="btn btn-primary" onclick="window.ordenesCompraModule.showCreateModal()">
                    + Nueva Orden de Compra
                </button>
            </div>
            <div class="card-body">
                <div id="ordenes-table-container">
                    <div class="flex-center" style="padding: 40px;">
                        <div class="spinner"></div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Modal para crear orden de compra -->
        <div id="orden-modal" class="modal-overlay" style="display: none;">
            <div class="modal" style="max-width: 900px;">
                <div class="modal-header">
                    <h3 class="modal-title">Nueva Orden de Compra</h3>
                    <button class="modal-close" onclick="window.ordenesCompraModule.closeModal()">&times;</button>
                </div>
                <div class="modal-body">
                    <form id="orden-form">
                        <div class="form-group">
                            <label for="proveedor_id">Proveedor *</label>
                            <select id="proveedor_id" name="proveedor_id" required>
                                <option value="">Seleccione un proveedor...</option>
                            </select>
                        </div>
                        <div class="form-group">
                            <label for="fecha_emision">Fecha Emisión *</label>
                            <input type="date" id="fecha_emision" name="fecha_emision" required>
                        </div>
                        
                        <hr>
                        <h4>Items de la Orden</h4>
                        <div id="items-container">
                            <!-- Items se agregarán dinámicamente -->
                        </div>
                        <button type="button" class="btn btn-secondary" onclick="window.ordenesCompraModule.addItem()">+ Agregar Item</button>
                        
                        <hr>
                        <div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 15px; margin-top: 20px;">
                            <div>
                                <label>Subtotal:</label>
                                <p id="subtotal-display" style="font-size: 18px; font-weight: bold;">$0.00</p>
                            </div>
                            <div>
                                <label>IVA (21%):</label>
                                <p id="iva-display" style="font-size: 18px; font-weight: bold;">$0.00</p>
                            </div>
                            <div>
                                <label>Total:</label>
                                <p id="total-display" style="font-size: 20px; font-weight: bold; color: var(--primary-color);">$0.00</p>
                            </div>
                        </div>
                    </form>
                </div>
                <div class="modal-footer">
                    <button class="btn btn-secondary" onclick="window.ordenesCompraModule.closeModal()">Cancelar</button>
                    <button class="btn btn-primary" onclick="window.ordenesCompraModule.saveOrden()">Crear Orden</button>
                </div>
            </div>
        </div>

        <!-- Modal para vista detallada -->
        <div id="orden-detail-modal" class="modal-overlay" style="display: none;">
            <div class="modal" style="max-width: 95%; width: 1000px;">
                <div class="modal-header">
                    <h3 class="modal-title" id="detail-modal-title">Orden de Compra</h3>
                    <button class="modal-close" onclick="window.ordenesCompraModule.closeDetailModal()">&times;</button>
                </div>
                <div class="modal-body" id="orden-detail-content">
                    <!-- Contenido se cargará dinámicamente -->
                </div>
                <div class="modal-footer">
                    <button class="btn btn-secondary" onclick="window.ordenesCompraModule.closeDetailModal()">Cerrar</button>
                    <button class="btn btn-primary" id="export-orden-btn">Exportar a Excel</button>
                </div>
            </div>
        </div>
    `;

    // Establecer fecha actual por defecto
    const today = new Date().toISOString().split('T')[0];
    const fechaInput = document.getElementById('fecha_emision');
    if (fechaInput) {
        fechaInput.value = today;
    }
}

async function loadOrdenes() {
    try {
        ordenes = await OrdenesCompraAPI.getAll();
        renderOrdenesTable();
    } catch (error) {
        console.error('Error loading ordenes:', error);
        document.getElementById('ordenes-table-container').innerHTML = 
            '<p class="error-message">Error al cargar órdenes de compra</p>';
    }
}

function renderOrdenesTable() {
    const container = document.getElementById('ordenes-table-container');
    
    if (ordenes.length === 0) {
        container.innerHTML = '<p class="text-center">No hay órdenes de compra registradas</p>';
        return;
    }
    
    const html = `
        <table class="table">
            <thead>
                <tr>
                    <th>Número</th>
                    <th>Proveedor</th>
                    <th>Fecha Emisión</th>
                    <th>Fecha Entrega</th>
                    <th>Estado</th>
                    <th>Total</th>
                    <th>Acciones</th>
                </tr>
            </thead>
            <tbody>
                ${ordenes.map(o => `
                    <tr>
                        <td>${o.numero || '-'}</td>
                        <td>${o.proveedor_nombre}</td>
                        <td>${formatDate(o.fecha_emision)}</td>
                        <td>${formatDate(o.fecha_entrega_estimada)}</td>
                        <td><span class="badge badge-${getEstadoClass(o.estado)}">${o.estado}</span></td>
                        <td>${formatCurrency(o.total)}</td>
                        <td>
                            <button class="btn btn-sm btn-secondary" onclick="window.ordenesCompraModule.viewOrden(${o.id})">Ver Detalle</button>
                            ${o.estado === 'abierta' ? `
                                <button class="btn btn-sm btn-success" onclick="window.ordenesCompraModule.cambiarEstado(${o.id}, 'confirmada')">Confirmar</button>
                            ` : ''}
                            ${o.estado === 'confirmada' ? `
                                <button class="btn btn-sm btn-success" onclick="window.ordenesCompraModule.cambiarEstado(${o.id}, 'cerrada')">Recibir</button>
                            ` : ''}
                            <button class="btn btn-sm btn-primary" onclick="window.ordenesCompraModule.exportOrden(${o.id})">Exportar</button>
                        </td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
    
    container.innerHTML = html;
}

async function showCreateModal() {
    // Cargar proveedores
    try {
        const proveedores = await ProveedoresAPI.getAll();
        const select = document.getElementById('proveedor_id');
        
        select.innerHTML = '<option value="">Seleccione un proveedor...</option>' +
            proveedores.map(p => `<option value="${p.id}">${p.nombre}</option>`).join('');
    } catch (error) {
        console.error('Error loading proveedores:', error);
    }
    
    // Limpiar items
    document.getElementById('items-container').innerHTML = '';
    addItem(); // Agregar primer item
    
    document.getElementById('orden-form').reset();
    const today = new Date().toISOString().split('T')[0];
    document.getElementById('fecha_emision').value = today;
    
    updateTotals();
    document.getElementById('orden-modal').style.display = 'flex';
}

function closeModal() {
    document.getElementById('orden-modal').style.display = 'none';
}

let itemCounter = 0;

async function addItem() {
    itemCounter++;
    const container = document.getElementById('items-container');
    
    // Cargar artículos
    let articulosOptions = '<option value="">Seleccione un artículo...</option>';
    try {
        const articulos = await ArticulosAPI.getAll();
        articulosOptions += articulos.map(a => 
            `<option value="${a.id}">${a.codigo_interno} - ${a.nombre}</option>`
        ).join('');
    } catch (error) {
        console.error('Error loading articulos:', error);
    }
    
    const itemDiv = document.createElement('div');
    itemDiv.className = 'item-row';
    itemDiv.dataset.itemId = itemCounter;
    itemDiv.style.cssText = 'display: grid; grid-template-columns: 2fr 1fr 1fr 1fr auto; gap: 10px; margin-bottom: 10px; align-items: end;';
    
    itemDiv.innerHTML = `
        <div class="form-group" style="margin: 0;">
            <label>Artículo</label>
            <select name="articulo_id" class="item-articulo" required>
                ${articulosOptions}
            </select>
        </div>
        <div class="form-group" style="margin: 0;">
            <label>Cantidad</label>
            <input type="number" name="cantidad" class="item-cantidad" min="1" value="1" required>
        </div>
        <div class="form-group" style="margin: 0;">
            <label>Precio Unit.</label>
            <input type="number" name="precio_unitario" class="item-precio" step="0.01" min="0" value="0" required>
        </div>
        <div class="form-group" style="margin: 0;">
            <label>Subtotal</label>
            <input type="text" class="item-subtotal" readonly style="background: #f5f5f5;" value="$0.00">
        </div>
        <button type="button" class="btn btn-sm btn-danger" onclick="window.ordenesCompraModule.removeItem(${itemCounter})" style="margin-bottom: 0;">×</button>
    `;
    
    container.appendChild(itemDiv);
    
    // Agregar listeners para calcular subtotales
    const cantidadInput = itemDiv.querySelector('.item-cantidad');
    const precioInput = itemDiv.querySelector('.item-precio');
    
    cantidadInput.addEventListener('input', updateItemSubtotal);
    precioInput.addEventListener('input', updateItemSubtotal);
    
    function updateItemSubtotal() {
        const cantidad = parseFloat(cantidadInput.value) || 0;
        const precio = parseFloat(precioInput.value) || 0;
        const subtotal = cantidad * precio;
        
        itemDiv.querySelector('.item-subtotal').value = formatCurrency(subtotal);
        updateTotals();
    }
}

function removeItem(itemId) {
    const itemDiv = document.querySelector(`[data-item-id="${itemId}"]`);
    if (itemDiv) {
        itemDiv.remove();
        updateTotals();
    }
}

function updateTotals() {
    const items = document.querySelectorAll('.item-row');
    let subtotal = 0;
    
    items.forEach(item => {
        const cantidad = parseFloat(item.querySelector('.item-cantidad').value) || 0;
        const precio = parseFloat(item.querySelector('.item-precio').value) || 0;
        subtotal += cantidad * precio;
    });
    
    const iva = subtotal * 0.21;
    const total = subtotal + iva;
    
    document.getElementById('subtotal-display').textContent = formatCurrency(subtotal);
    document.getElementById('iva-display').textContent = formatCurrency(iva);
    document.getElementById('total-display').textContent = formatCurrency(total);
}

async function saveOrden() {
    const form = document.getElementById('orden-form');
    const formData = new FormData(form);
    
    const proveedorId = formData.get('proveedor_id');
    const fechaEmision = formData.get('fecha_emision');
    
    if (!proveedorId || !fechaEmision) {
        alert('Proveedor y fecha de emisión son requeridos');
        return;
    }
    
    // Obtener items
    const itemsRows = document.querySelectorAll('.item-row');
    const items = [];
    
    itemsRows.forEach(row => {
        const articuloId = row.querySelector('.item-articulo').value;
        const cantidad = parseFloat(row.querySelector('.item-cantidad').value);
        const precioUnitario = parseFloat(row.querySelector('.item-precio').value);
        
        if (articuloId && cantidad && precioUnitario) {
            items.push({
                articulo_id: parseInt(articuloId),
                cantidad: cantidad,
                precio_unitario: precioUnitario
            });
        }
    });
    
    if (items.length === 0) {
        alert('Debe agregar al menos un item a la orden');
        return;
    }
    
    const data = {
        proveedor_id: parseInt(proveedorId),
        fecha_emision: fechaEmision,
        items: items
    };
    
    try {
        await OrdenesCompraAPI.create(data);
        closeModal();
        await loadOrdenes();
        alert('Orden de compra creada exitosamente');
    } catch (error) {
        console.error('Error saving orden:', error);
        alert('Error al guardar orden de compra: ' + error.message);
    }
}

let ordenActual = null;

async function viewOrden(id) {
    currentOrdenId = id;

    try {
        const orden = await OrdenesCompraAPI.getById(id);
        ordenActual = orden;

        document.getElementById('detail-modal-title').textContent = `Orden de Compra ${orden.numero || '#' + orden.id}`;

        const content = `
            <div class="orden-detail">
                <div class="tabs-nav" id="oc-tabs" style="display:flex; flex-wrap:wrap; gap:4px; border-bottom:1px solid #eee; margin-bottom:16px;">
                    <button class="tab-btn active" data-octab="comprobante" onclick="window.ordenesCompraModule.showOcTab('comprobante')">Comprobante</button>
                    <button class="tab-btn" data-octab="pendientes" onclick="window.ordenesCompraModule.showOcTab('pendientes')">Pendientes</button>
                    <button class="tab-btn" data-octab="saldos" onclick="window.ordenesCompraModule.showOcTab('saldos')">Saldos y pagos</button>
                    <button class="tab-btn" data-octab="seguimiento" onclick="window.ordenesCompraModule.showOcTab('seguimiento')">Seguimiento completo</button>
                </div>
                <div id="oc-tab-content"></div>
            </div>
        `;

        document.getElementById('orden-detail-content').innerHTML = content;
        showOcTab('comprobante');

        let footerBtns = '';
        if (orden.estado === 'abierta') {
            footerBtns += `<button class="btn btn-success" onclick="window.ordenesCompraModule.cambiarEstado(${orden.id}, 'confirmada')">✔ Confirmar Orden</button>`;
            footerBtns += `<button class="btn btn-danger" onclick="window.ordenesCompraModule.cambiarEstado(${orden.id}, 'cancelada')">❌ Cancelar</button>`;
        } else if (orden.estado === 'confirmada') {
            footerBtns += `<button class="btn btn-success" onclick="window.ordenesCompraModule.generarRecepcion(${orden.id})">📦 Generar Parte de Recepción</button>`;
            footerBtns += `<button class="btn btn-danger" onclick="window.ordenesCompraModule.cambiarEstado(${orden.id}, 'cancelada')">❌ Cancelar</button>`;
        }
        footerBtns += `<button class="btn btn-secondary" onclick="window.ordenesCompraModule.closeDetailModal()">Cerrar</button>`;
        footerBtns += `<button class="btn btn-primary" onclick="window.ordenesCompraModule.exportOrden(${orden.id})">Exportar a Excel</button>`;
        
        const footerElem = document.querySelector('#orden-detail-modal .modal-footer');
        if (footerElem) footerElem.innerHTML = footerBtns;
        
        document.getElementById('orden-detail-modal').style.display = 'flex';
    } catch (error) {
        console.error('Error loading orden:', error);
        alert('Error al cargar orden de compra');
    }
}

function closeDetailModal() {
    document.getElementById('orden-detail-modal').style.display = 'none';
    currentOrdenId = null;
}

async function showOcTab(tab) {
    document.querySelectorAll('#oc-tabs .tab-btn').forEach(b =>
        b.classList.toggle('active', b.dataset.octab === tab));
    const cont = document.getElementById('oc-tab-content');
    if (!cont || !ordenActual) return;
    const o = ordenActual;

    if (tab === 'comprobante') {
        const t = o.totales || {};
        cont.innerHTML = `
            <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:16px 24px; margin-bottom:20px;">
                <div><label>Proveedor</label><p>${o.proveedor_nombre || '-'}</p></div>
                <div><label>Estado</label><p><span class="badge badge-${getEstadoClass(o.estado)}">${o.estado}</span></p></div>
                <div><label>Emisión</label><p>${formatDate(o.fecha_emision)}</p></div>
                <div><label>Depósito</label><p>${o.deposito_nombre || '-'}${o.deposito_direccion ? `<br><small class="text-muted">${o.deposito_direccion}</small>` : ''}</p></div>
                <div><label>Entrega</label><p>${formatDate(o.fecha_entrega_estimada)}</p></div>
                <div><label>Forma de pago</label><p>${o.forma_pago || '-'}</p></div>
                <div><label>Competencia asociada</label><p>${o.competencia ? (o.competencia.nombre || ('#' + o.competencia.id)) : '-'}</p></div>
                <div><label>Lista de precios</label><p>${o.lista_precios ? `${o.lista_precios.nombre}${o.lista_precios.fecha_vigencia ? ` (vig. ${formatDate(o.lista_precios.fecha_vigencia)})` : ''}` : '-'}</p></div>
                <div><label>Código interno</label><p>${o.codigo_interno || '-'}</p></div>
                <div><label>1er vencimiento</label><p>${formatDate(o.primer_vencimiento)}</p></div>
                <div><label>2do vencimiento</label><p>${formatDate(o.segundo_vencimiento)}</p></div>
                <div style="grid-column:1/-1;"><label>Comprobantes asociados</label><p>${(o.comprobantes_relacionados || []).map(c => `${c.tipo} ${c.numero}`).join(' · ') || '-'}</p></div>
            </div>
            <table class="table">
                <thead><tr><th>Código</th><th>Descripción</th><th>Cód. ext.</th><th>Cantidad</th><th>Presentación</th><th>Precio</th><th>Impuesto</th><th>Descuento</th><th>Total</th></tr></thead>
                <tbody>
                    ${(o.items || []).map(it => `
                        <tr>
                            <td>${it.codigo_interno || '-'}</td>
                            <td>${it.articulo_nombre || ''}</td>
                            <td>${it.codigo_externo || '-'}</td>
                            <td>${it.cantidad}</td>
                            <td>${it.presentacion || '-'}</td>
                            <td>${formatCurrency(it.precio_unitario)}</td>
                            <td>${(it.impuesto_porcentaje || 0)}%</td>
                            <td>${(it.descuento_porcentaje || 0)}%</td>
                            <td>${formatCurrency(it.total_renglon)}</td>
                        </tr>`).join('') || '<tr><td colspan="9">Sin renglones</td></tr>'}
                </tbody>
            </table>
            ${o.observaciones ? `<p style="margin-top:12px;"><strong>Observaciones:</strong> ${o.observaciones}</p>` : ''}
            <div style="display:flex; justify-content:flex-end; gap:30px; margin-top:16px; padding:16px; background:#f5f5f5; border-radius:8px;">
                <div><p style="margin:0;"><strong>Neto c/desc.:</strong></p><p>${formatCurrency(t.neto_con_descuentos ?? o.subtotal)}</p></div>
                <div><p style="margin:0;"><strong>IVA:</strong></p><p>${formatCurrency(t.iva ?? o.iva)}</p></div>
                <div><p style="margin:0;"><strong>Subtotal:</strong></p><p>${formatCurrency(t.subtotal ?? o.total)}</p></div>
                <div><p style="margin:0;"><strong>TOTAL:</strong></p><p style="font-size:20px; font-weight:bold; color:var(--primary-color);">${formatCurrency(t.total ?? o.total)}</p></div>
            </div>`;
        return;
    }

    cont.innerHTML = '<div class="flex-center" style="padding:30px;"><div class="spinner"></div></div>';

    if (tab === 'pendientes') {
        const d = await OrdenesCompraAPI.getPendientes(o.id);
        cont.innerHTML = `
            <table class="table">
                <thead><tr><th>Código</th><th>Item</th><th>Original</th><th>Imputado</th><th>Pendiente</th><th>Estado</th><th>Comprobantes</th></tr></thead>
                <tbody>
                    ${(d.items || []).map(f => `
                        <tr>
                            <td>${f.codigo || '-'}</td><td>${f.item || ''}</td>
                            <td>${f.original}</td><td>${f.imputado}</td><td>${f.pendiente}</td>
                            <td><span class="badge badge-${f.estado === 'OK' ? 'success' : 'warning'}">${f.estado}</span></td>
                            <td>${(f.comprobantes || []).join(', ') || '-'}</td>
                        </tr>`).join('') || '<tr><td colspan="7">Sin renglones</td></tr>'}
                </tbody>
            </table>`;
        return;
    }

    if (tab === 'saldos') {
        const d = await OrdenesCompraAPI.getSaldosPagos(o.id);
        cont.innerHTML = `
            <table class="table">
                <thead><tr><th>Fecha</th><th>Comprobante</th><th>Monto</th></tr></thead>
                <tbody>
                    ${(d.items || []).map(f => `<tr><td>${formatDate(f.fecha)}</td><td>${f.comprobante}</td><td>${formatCurrency(f.monto)}</td></tr>`).join('')}
                </tbody>
                <tfoot><tr><th colspan="2" style="text-align:right;">Saldo</th><th>${formatCurrency(d.saldo)}</th></tr></tfoot>
            </table>`;
        return;
    }

    if (tab === 'seguimiento') {
        const d = await OrdenesCompraAPI.getSeguimiento(o.id);
        const icon = { orden_compra: '📋', parte_recepcion: '📦', factura: '🧾', pago: '💰', nota_credito: '↩️' };
        cont.innerHTML = `
            <div style="display:flex; align-items:center; flex-wrap:wrap; gap:8px;">
                ${(d.nodos || []).map((n, i) => `
                    ${i > 0 ? '<span style="color:#999; font-size:20px;">→</span>' : ''}
                    <div style="border:2px solid ${n.actual ? 'var(--primary-color)' : '#ddd'}; border-radius:8px; padding:10px 14px; text-align:center; min-width:120px;">
                        <div style="font-size:22px;">${icon[n.tipo] || '📄'}</div>
                        <div style="font-weight:bold; font-size:13px;">${n.tipo.replace('_', ' ')}</div>
                        <div style="font-size:12px; color:#666;">${n.numero}</div>
                        <div style="font-size:11px; color:#999;">${formatDate(n.fecha)}</div>
                    </div>`).join('')}
            </div>`;
        return;
    }
}

async function exportOrden(id) {
    try {
        const url = `${API.baseURL}/export/orden-compra/${id}`;
        const token = localStorage.getItem('access_token');
        
        const response = await fetch(url, {
            headers: {
                'Authorization': `Bearer ${token}`
            }
        });
        
        if (!response.ok) {
            throw new Error('Error al exportar');
        }
        
        const blob = await response.blob();
        const downloadUrl = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = downloadUrl;
        a.download = `orden_compra_${id}.xlsx`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        
        alert('Orden de compra exportada exitosamente');
    } catch (error) {
        console.error('Error exporting orden:', error);
        alert('Error al exportar orden de compra');
    }
}

async function cambiarEstado(id, nuevoEstado) {
    if (!confirm(`¿Estás seguro de cambiar el estado de la orden de compra a ${nuevoEstado.toUpperCase()}?`)) {
        return;
    }
    try {
        await OrdenesCompraAPI.updateEstado(id, nuevoEstado);
        alert(`Estado de la orden actualizado a ${nuevoEstado.toUpperCase()}`);
        closeDetailModal();
        await loadOrdenes();
    } catch (error) {
        console.error('Error al cambiar estado:', error);
        alert('Error al cambiar estado: ' + (error.message || 'Error del servidor'));
    }
}

async function generarRecepcion(id) {
    if (!confirm('¿Desea generar el Parte de Recepción para esta Orden de Compra?')) {
        return;
    }
    try {
        const result = await OrdenesCompraAPI.recepcionar(id);
        alert(result.message || 'Parte de Recepción generado con éxito.');
        closeDetailModal();
        await loadOrdenes();
    } catch (error) {
        console.error('Error al recepcionar OC:', error);
        alert('Error al generar Parte de Recepción: ' + (error.message || 'Error del servidor'));
    }
}

// Funciones auxiliares
function formatDate(dateString) {
    if (!dateString) return '-';
    const date = new Date(dateString);
    return date.toLocaleDateString('es-AR');
}

function formatCurrency(amount) {
    if (amount === null || amount === undefined) return '$0.00';
    return '$' + parseFloat(amount).toFixed(2).replace(/\d(?=(\d{3})+\.)/g, '$&,');
}

function getEstadoClass(estado) {
    const classes = {
        'abierta': 'info',
        'confirmada': 'warning',
        'cerrada': 'success',
        'recibida': 'success',
        'cancelada': 'danger'
    };
    return classes[estado] || 'secondary';
}

// Exportar funciones para uso global
window.ordenesCompraModule = {
    showCreateModal,
    closeModal,
    saveOrden,
    addItem,
    removeItem,
    viewOrden,
    showOcTab,
    closeDetailModal,
    exportOrden,
    cambiarEstado,
    generarRecepcion
};


