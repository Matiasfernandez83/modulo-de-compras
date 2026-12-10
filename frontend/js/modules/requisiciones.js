// Módulo de Requisiciones (estilo "Requisición de Materia Prima" de Polaris)
import { RequisicionesAPI } from '../api.js';

export async function initRequisiciones() {
    renderLista();
    await cargarLista();
}

function renderLista() {
    document.getElementById('content-area').innerHTML = `
        <div class="card">
            <div class="card-header"><h2 class="card-title">Requisiciones de insumos</h2></div>
            <div class="card-body">
                <div id="req-container"><div class="flex-center" style="padding:40px;"><div class="spinner"></div></div></div>
            </div>
        </div>`;
}

async function cargarLista() {
    const cont = document.getElementById('req-container');
    try {
        const reqs = await RequisicionesAPI.getAll();
        if (!reqs.length) { cont.innerHTML = '<p class="text-center">No hay requisiciones</p>'; return; }
        cont.innerHTML = `
            <table class="table">
                <thead><tr><th>Est.</th><th>#</th><th>Taller</th><th>Inicio</th><th>Fin</th><th>Instancia</th><th>Categorías</th><th></th></tr></thead>
                <tbody>
                    ${reqs.map(r => `
                        <tr>
                            <td><span class="badge badge-${r.estado === 'abierta' ? 'warning' : 'success'}">${r.estado}</span></td>
                            <td>${r.numero}</td>
                            <td>${r.taller}</td>
                            <td>${fmt(r.inicio)}</td>
                            <td>${fmt(r.fin)}</td>
                            <td>${r.instancia}</td>
                            <td>${r.categorias}</td>
                            <td><button class="btn btn-sm btn-secondary" onclick="window.requisicionesModule.ver(${r.id})">Ver detalle</button></td>
                        </tr>`).join('')}
                </tbody>
            </table>`;
    } catch (e) {
        cont.innerHTML = '<p class="error-message">Error al cargar requisiciones</p>';
    }
}

async function ver(id) {
    const cont = document.getElementById('content-area');
    cont.innerHTML = '<div class="card"><div class="card-body"><div class="flex-center" style="padding:40px;"><div class="spinner"></div></div></div></div>';
    try {
        const d = await RequisicionesAPI.getById(id);
        const r = d.requisicion;
        cont.innerHTML = `
            <div class="card">
                <div class="card-header">
                    <h2 class="card-title">${r.numero} — ${r.taller}</h2>
                    <button class="btn btn-secondary" onclick="window.requisicionesModule.volver()">← Volver</button>
                </div>
                <div class="card-body">
                    <div style="display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:16px;">
                        <div><label>Instancia</label><p>${r.instancia}</p></div>
                        <div><label>Unidades</label><p>${r.unidades ?? '-'}</p></div>
                        <div><label>Fecha de entrega</label><p>${fmt(r.fecha_entrega)}</p></div>
                        <div><label>Estado</label><p><span class="badge badge-${r.estado === 'abierta' ? 'warning' : 'success'}">${r.estado}</span></p></div>
                    </div>
                    <p class="text-muted">Insumos requeridos (BOM × unidades), por rubro, con necesidad neta = requerido − stock.</p>
                    ${d.rubros.map(g => `
                        <h4 style="margin-top:16px;">${g.rubro} <small class="text-muted">(subtotal req.: ${g.subtotal})</small></h4>
                        <table class="table">
                            <thead><tr><th>Código</th><th>Insumo</th><th>${fmt(r.fecha_entrega) || 'Requerido'}</th><th>Stock</th><th>Necesidad neta</th></tr></thead>
                            <tbody>
                                ${g.items.map(it => `
                                    <tr>
                                        <td>${it.codigo_interno || '-'}</td>
                                        <td>${it.nombre}</td>
                                        <td>${it.cantidad_requerida}</td>
                                        <td>${it.stock_disponible}</td>
                                        <td><span class="badge badge-${it.semaforo === 'rojo' ? 'danger' : it.semaforo === 'amarillo' ? 'warning' : 'success'}">${it.necesidad_neta}</span></td>
                                    </tr>`).join('')}
                            </tbody>
                        </table>`).join('')}
                </div>
            </div>`;
    } catch (e) {
        cont.innerHTML = '<p class="error-message">Error al cargar la requisición</p>';
    }
}

function volver() { initRequisiciones(); }
function fmt(s) { return s ? new Date(s).toLocaleDateString('es-AR') : '-'; }

window.requisicionesModule = { ver, volver };
