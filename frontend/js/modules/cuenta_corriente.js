// Módulo de Cuenta Corriente de Proveedores (mayor DEBE/HABER/SALDO, estilo Polaris)
import { CuentaCorrienteAPI, ProveedoresAPI } from '../api.js';

const money = v => '$ ' + Number(v || 0).toLocaleString('es-AR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fecha = v => v ? new Date(v).toLocaleDateString('es-AR') : '-';

export async function initCuentaCorriente() {
    const area = document.getElementById('content-area');
    area.innerHTML = `
        <div class="card">
            <div class="card-header"><h2 class="card-title">Cuenta corriente de proveedores</h2></div>
            <div class="card-body">
                <div class="form-group" style="max-width:480px;">
                    <label>Proveedor</label>
                    <select id="cc-proveedor" class="form-control"><option value="">Cargando…</option></select>
                </div>
                <div id="cc-content"></div>
            </div>
        </div>`;
    try {
        const provs = await ProveedoresAPI.getAll();
        const sel = document.getElementById('cc-proveedor');
        sel.innerHTML = '<option value="">Seleccione un proveedor…</option>' +
            provs.map(p => `<option value="${p.id}">${p.nombre}</option>`).join('');
        sel.addEventListener('change', () => { if (sel.value) cargar(sel.value); });
    } catch (e) {
        document.getElementById('cc-content').innerHTML = '<p class="error-message">Error al cargar proveedores</p>';
    }
}

async function cargar(proveedorId) {
    const cont = document.getElementById('cc-content');
    cont.innerHTML = '<div class="flex-center" style="padding:30px;"><div class="spinner"></div></div>';
    try {
        const d = await CuentaCorrienteAPI.getByProveedor(proveedorId);
        const r = d.resumen || {};
        cont.innerHTML = `
            <div style="display:flex;gap:16px;flex-wrap:wrap;margin:12px 0;">
                <div class="stat-box"><div class="stat-label">Saldo</div><div class="stat-value" style="color:${r.saldo < 0 ? '#c62828' : '#2e7d32'}">${money(r.saldo)}</div></div>
                <div class="stat-box"><div class="stat-label">Debe</div><div class="stat-value">${money(r.total_debe)}</div></div>
                <div class="stat-box"><div class="stat-label">Haber</div><div class="stat-value">${money(r.total_haber)}</div></div>
                <div class="stat-box"><div class="stat-label">Operaciones</div><div class="stat-value">${r.cantidad_operaciones || 0}</div></div>
            </div>
            <table class="table">
                <thead><tr><th>Fecha</th><th>Operación</th><th style="text-align:right">Debe</th>
                    <th style="text-align:right">Haber</th><th style="text-align:right">Saldo</th></tr></thead>
                <tbody>${(d.movimientos || []).map(m => `<tr>
                    <td>${fecha(m.fecha)}</td><td>${m.operacion}</td>
                    <td style="text-align:right">${m.debe ? money(m.debe) : '-'}</td>
                    <td style="text-align:right">${m.haber ? money(m.haber) : '-'}</td>
                    <td style="text-align:right;color:${m.saldo < 0 ? '#c62828' : '#2e7d32'}">${money(m.saldo)}</td>
                </tr>`).join('')}</tbody>
            </table>
            ${(d.movimientos && d.movimientos.length) ? '' : '<p class="text-center text-muted">Sin movimientos.</p>'}`;
    } catch (e) {
        cont.innerHTML = '<p class="error-message">Error al cargar la cuenta corriente</p>';
    }
}

window.cuentaCorrienteModule = { cargar };
