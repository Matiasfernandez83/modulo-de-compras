// Módulo de Órdenes de Pago (estilo Polaris: imputa facturas + valores + retenciones)
import { PagosAPI, ProveedoresAPI } from '../api.js';

const money = v => '$ ' + Number(v || 0).toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fecha = v => v ? new Date(v).toLocaleDateString('es-AR') : '-';

export async function initPagos() {
    document.getElementById('content-area').innerHTML = `
        <div class="card">
            <div class="card-header">
                <h2 class="card-title">Órdenes de pago</h2>
                <button class="btn btn-primary" onclick="window.pagosModule.nuevo()">+ Nuevo pago</button>
            </div>
            <div class="card-body"><div id="pago-content">
                <div class="flex-center" style="padding:30px;"><div class="spinner"></div></div>
            </div></div>
        </div>`;
    await loadPagos();
}

async function loadPagos() {
    const cont = document.getElementById('pago-content');
    try {
        const ps = await PagosAPI.getAll();
        if (!ps.length) { cont.innerHTML = '<p class="text-center text-muted">No hay pagos cargados.</p>'; return; }
        cont.innerHTML = `
            <table class="table">
                <thead><tr><th>Número</th><th>Fecha</th><th>Proveedor</th><th>Imputado</th>
                    <th>Valores</th><th>Retenciones</th><th></th></tr></thead>
                <tbody>${ps.map(p => `<tr>
                    <td>${p.numero}</td><td>${fecha(p.fecha)}</td><td>${p.proveedor_nombre}</td>
                    <td>${money(p.total_imputado)}</td><td>${money(p.total_valores)}</td><td>${money(p.total_retenciones)}</td>
                    <td><button class="btn btn-sm btn-secondary" onclick="window.pagosModule.ver(${p.id})">Ver</button></td>
                </tr>`).join('')}</tbody>
            </table>`;
    } catch (e) {
        cont.innerHTML = '<p class="error-message">Error al cargar los pagos</p>';
    }
}

async function ver(id) {
    const cont = document.getElementById('pago-content');
    cont.innerHTML = '<div class="flex-center" style="padding:30px;"><div class="spinner"></div></div>';
    try {
        const p = await PagosAPI.getById(id);
        cont.innerHTML = `
            <button class="btn btn-secondary btn-sm" onclick="window.pagosModule.volver()">← Volver</button>
            <h3 style="margin:12px 0;">Orden de pago ${p.numero} — ${p.proveedor_nombre}</h3>
            <h4>Facturas imputadas</h4>
            <table class="table"><thead><tr><th>Comprobante</th><th>Emisión</th><th>1er Venc.</th>
                <th>Total</th><th>Imputado</th></tr></thead>
                <tbody>${(p.facturas_imputadas || []).map(f => `<tr>
                    <td>Factura ${f.numero}</td><td>${fecha(f.fecha_emision)}</td><td>${fecha(f.primer_vencimiento)}</td>
                    <td>${money(f.total)}</td><td>${money(f.monto_imputado)}</td></tr>`).join('')}</tbody></table>
            <h4>Valores y retenciones</h4>
            <table class="table"><thead><tr><th>Tipo</th><th>Detalle</th><th>Monto</th></tr></thead>
                <tbody>${(p.valores || []).map(v => `<tr><td>${v.tipo || '-'}</td>
                    <td>${[v.banco, v.numero, v.fecha_cobranza ? 'Cobranza ' + fecha(v.fecha_cobranza) : ''].filter(Boolean).join(' · ') || '-'}</td>
                    <td>${money(v.monto)}</td></tr>`).join('')}
                ${(p.retenciones || []).map(r => `<tr><td>Retención ${r.tipo || ''}</td>
                    <td>${r.porcentaje ? r.porcentaje + '%' : ''}</td><td>${money(r.monto)}</td></tr>`).join('')}</tbody></table>
            <div style="max-width:360px;margin-left:auto;">
                <table class="table">
                    <tr><td>Subtotal en valores</td><td style="text-align:right">${money(p.total_valores)}</td></tr>
                    <tr><td>Subtotal en retenciones</td><td style="text-align:right">${money(p.total_retenciones)}</td></tr>
                    <tr><td>Total imputado</td><td style="text-align:right">${money(p.total_imputado)}</td></tr>
                    <tr><td><strong>Total a pagar</strong></td><td style="text-align:right"><strong>${money(p.total_a_pagar)}</strong></td></tr>
                </table>
            </div>`;
    } catch (e) {
        cont.innerHTML = '<p class="error-message">Error al cargar el pago</p>';
    }
}

async function nuevo() {
    const cont = document.getElementById('pago-content');
    const provs = await ProveedoresAPI.getAll();
    cont.innerHTML = `
        <button class="btn btn-secondary btn-sm" onclick="window.pagosModule.volver()">← Volver</button>
        <h3 style="margin:12px 0;">Nuevo pago</h3>
        <div class="form-group" style="max-width:480px;">
            <label>Proveedor</label>
            <select id="np-prov" class="form-control">
                <option value="">Seleccione…</option>
                ${provs.map(p => `<option value="${p.id}">${p.nombre}</option>`).join('')}
            </select>
        </div>
        <div id="np-facturas"></div>`;
    document.getElementById('np-prov').addEventListener('change', e => {
        if (e.target.value) cargarPendientes(e.target.value);
    });
}

async function cargarPendientes(proveedorId) {
    const cont = document.getElementById('np-facturas');
    cont.innerHTML = '<div class="flex-center" style="padding:20px;"><div class="spinner"></div></div>';
    const facturas = await PagosAPI.facturasPendientes(proveedorId);
    if (!facturas.length) { cont.innerHTML = '<p class="text-muted">No hay facturas pendientes para este proveedor.</p>'; return; }
    cont.innerHTML = `
        <h4>Facturas a imputar</h4>
        <table class="table"><thead><tr><th></th><th>Factura</th><th>Vencimiento</th><th>Saldo</th><th>A imputar</th></tr></thead>
            <tbody>${facturas.map(f => `<tr>
                <td><input type="checkbox" class="np-check" data-id="${f.id}" data-saldo="${f.saldo}" checked onchange="window.pagosModule.recalc()"></td>
                <td>Factura ${f.numero}</td><td>${fecha(f.primer_vencimiento)}</td><td>${money(f.saldo)}</td>
                <td><input type="number" step="0.01" class="np-monto" data-id="${f.id}" value="${f.saldo}" style="width:130px" oninput="window.pagosModule.recalc()"></td>
            </tr>`).join('')}</tbody></table>
        <h4>Valores</h4>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:end;">
            <div class="form-group"><label>Tipo</label>
                <select id="np-valtipo" class="form-control">
                    <option>eCheq</option><option>Cheque</option><option>Transferencia</option><option>Efectivo</option></select></div>
            <div class="form-group"><label>Banco</label><input id="np-valbanco" class="form-control"></div>
            <div class="form-group"><label>Monto valores</label><input id="np-valmonto" type="number" step="0.01" class="form-control" oninput="window.pagosModule.recalc()"></div>
        </div>
        <h4>Retención (opcional)</h4>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:end;">
            <div class="form-group"><label>Tipo</label><input id="np-rettipo" class="form-control" placeholder="Ganancias RG-830"></div>
            <div class="form-group"><label>Monto retención</label><input id="np-retmonto" type="number" step="0.01" class="form-control" value="0" oninput="window.pagosModule.recalc()"></div>
        </div>
        <div id="np-balance" style="margin:12px 0;font-weight:bold;"></div>
        <button class="btn btn-primary" onclick="window.pagosModule.guardar(${proveedorId})">Registrar pago</button>`;
    recalc();
}

function _imputado() {
    let total = 0;
    document.querySelectorAll('.np-check:checked').forEach(c => {
        const inp = document.querySelector(`.np-monto[data-id="${c.dataset.id}"]`);
        total += Number(inp.value || 0);
    });
    return Math.round(total * 100) / 100;
}

function recalc() {
    const imputado = _imputado();
    const valores = Number(document.getElementById('np-valmonto')?.value || 0);
    const ret = Number(document.getElementById('np-retmonto')?.value || 0);
    const dif = Math.round((imputado - (valores + ret)) * 100) / 100;
    const el = document.getElementById('np-balance');
    if (!el) return;
    el.innerHTML = `Imputado ${money(imputado)} = Valores ${money(valores)} + Retenciones ${money(ret)} ` +
        (Math.abs(dif) <= 0.01 ? '<span style="color:#2e7d32">✓ balanceado</span>' : `<span style="color:#c62828">(diferencia ${money(dif)})</span>`);
}

async function guardar(proveedorId) {
    const imputaciones = [];
    document.querySelectorAll('.np-check:checked').forEach(c => {
        const monto = Number(document.querySelector(`.np-monto[data-id="${c.dataset.id}"]`).value || 0);
        if (monto > 0) imputaciones.push({ factura_id: Number(c.dataset.id), monto });
    });
    if (!imputaciones.length) { alert('Seleccioná al menos una factura con monto.'); return; }
    const valMonto = Number(document.getElementById('np-valmonto').value || 0);
    const retMonto = Number(document.getElementById('np-retmonto').value || 0);
    const valores = valMonto > 0 ? [{ tipo: document.getElementById('np-valtipo').value, banco: document.getElementById('np-valbanco').value, monto: valMonto }] : [];
    const retenciones = retMonto > 0 ? [{ tipo: document.getElementById('np-rettipo').value, monto: retMonto }] : [];
    try {
        const r = await PagosAPI.create({ proveedor_id: Number(proveedorId), imputaciones, valores, retenciones });
        alert(r.message || 'Pago registrado');
        await initPagos();
    } catch (e) {
        alert('No se pudo registrar el pago: ' + (e.message || 'error'));
    }
}

window.pagosModule = { ver, nuevo, volver: initPagos, recalc, guardar };
