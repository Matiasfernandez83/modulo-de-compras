// Módulo de Facturas de compra (estilo Polaris)
import { FacturasAPI } from '../api.js';

const money = v => '$ ' + Number(v || 0).toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fecha = v => v ? new Date(v).toLocaleDateString('es-AR') : '-';

export async function initFacturas() {
    document.getElementById('content-area').innerHTML = `
        <div class="card">
            <div class="card-header"><h2 class="card-title">Facturas de compra</h2></div>
            <div class="card-body"><div id="fac-content">
                <div class="flex-center" style="padding:30px;"><div class="spinner"></div></div>
            </div></div>
        </div>`;
    await loadFacturas();
}

async function loadFacturas() {
    const cont = document.getElementById('fac-content');
    try {
        const fs = await FacturasAPI.getAll();
        if (!fs.length) { cont.innerHTML = '<p class="text-center text-muted">No hay facturas cargadas.</p>'; return; }
        cont.innerHTML = `
            <table class="table">
                <thead><tr><th>Número</th><th>Emisión</th><th>1er Venc.</th><th>Proveedor</th>
                    <th>Total</th><th>Estado</th><th></th></tr></thead>
                <tbody>${fs.map(f => `
                    <tr>
                        <td>${f.numero}</td><td>${fecha(f.fecha_emision)}</td><td>${fecha(f.primer_vencimiento)}</td>
                        <td>${f.proveedor_nombre}</td><td>${money(f.total)}</td>
                        <td><span class="badge badge-${f.estado === 'cerrada' ? 'success' : 'warning'}">${f.estado}</span></td>
                        <td><button class="btn btn-sm btn-secondary" onclick="window.facturasModule.ver(${f.id})">Ver</button></td>
                    </tr>`).join('')}</tbody>
            </table>`;
    } catch (e) {
        cont.innerHTML = '<p class="error-message">Error al cargar las facturas</p>';
    }
}

async function ver(id) {
    const cont = document.getElementById('fac-content');
    cont.innerHTML = '<div class="flex-center" style="padding:30px;"><div class="spinner"></div></div>';
    try {
        const f = await FacturasAPI.getById(id);
        const t = f.totales || {};
        cont.innerHTML = `
            <button class="btn btn-secondary btn-sm" onclick="window.facturasModule.volver()">← Volver</button>
            <h3 style="margin:12px 0;">Factura ${f.numero} — ${f.proveedor_nombre}
                <span class="badge badge-${f.estado === 'cerrada' ? 'success' : 'warning'}">${f.estado}</span></h3>
            <div class="grid" style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px 24px;margin-bottom:16px;">
                <div><strong>Emisión:</strong> ${fecha(f.fecha_emision)}</div>
                <div><strong>1er Vencimiento:</strong> ${fecha(f.primer_vencimiento)}</div>
                <div><strong>2do Vencimiento:</strong> ${fecha(f.segundo_vencimiento)}</div>
                <div><strong>Depósito:</strong> ${f.deposito_nombre || '-'}</div>
                <div><strong>Forma de pago:</strong> ${f.forma_pago || '-'}</div>
                <div><strong>Lista de precios:</strong> ${f.lista_precios ? f.lista_precios.nombre : '-'}</div>
                <div><strong>Código interno:</strong> ${f.codigo_interno || '-'}</div>
            </div>
            <h4>Artículos</h4>
            <table class="table"><thead><tr><th>Código</th><th>Descripción</th><th>Cód. Ext.</th><th>Cant.</th>
                <th>Presentación</th><th>Precio</th><th>Desc.</th><th>Total</th></tr></thead>
                <tbody>${(f.items || []).map(it => `<tr>
                    <td>${it.codigo_interno || '-'}</td><td>${it.articulo_nombre || '-'}</td>
                    <td>${it.codigo_externo || '-'}</td><td>${it.cantidad}</td><td>${it.presentacion || '-'}</td>
                    <td>${money(it.precio_unitario)}</td><td>${(it.descuento_porcentaje || 0)}%</td>
                    <td>${money(it.total_renglon)}</td></tr>`).join('')}</tbody></table>
            ${(f.otros_conceptos_detalle && f.otros_conceptos_detalle.length) ? `
                <h4>Otros conceptos</h4>
                <table class="table"><thead><tr><th>Detalle</th><th>%</th><th>Total</th></tr></thead>
                <tbody>${f.otros_conceptos_detalle.map(o => `<tr><td>${o.detalle || '-'}</td>
                    <td>${o.porcentaje || 0}%</td><td>${money(o.total)}</td></tr>`).join('')}</tbody></table>` : ''}
            <div style="max-width:360px;margin-left:auto;margin-top:12px;">
                <table class="table">
                    <tr><td>Neto con descuentos</td><td style="text-align:right">${money(t.neto_con_descuentos)}</td></tr>
                    <tr><td>IVA</td><td style="text-align:right">${money(t.iva)}</td></tr>
                    <tr><td>Subtotal</td><td style="text-align:right">${money(t.subtotal)}</td></tr>
                    <tr><td>Otros conceptos</td><td style="text-align:right">${money(t.otros_conceptos)}</td></tr>
                    <tr><td><strong>TOTAL</strong></td><td style="text-align:right"><strong>${money(t.total)}</strong></td></tr>
                </table>
            </div>
            ${(f.comprobantes_relacionados && f.comprobantes_relacionados.length) ? `
                <h4>Comprobantes asociados</h4>
                <ul>${f.comprobantes_relacionados.map(c => `<li>${c.tipo} ${c.numero}</li>`).join('')}</ul>` : ''}`;
    } catch (e) {
        cont.innerHTML = '<p class="error-message">Error al cargar la factura</p>';
    }
}

window.facturasModule = { ver, volver: loadFacturas };
