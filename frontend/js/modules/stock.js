// Módulo de Stock (estilo Polaris)
import { StockAPI } from '../api.js';

export async function initStock() {
    document.getElementById('content-area').innerHTML = `
        <div class="card">
            <div class="card-header"><h2 class="card-title">Stock</h2></div>
            <div class="card-body">
                <div class="tabs-nav" id="stk-tabs" style="display:flex; gap:4px; border-bottom:1px solid #eee; margin-bottom:16px;">
                    <button class="tab-btn active" data-stk="deposito" onclick="window.stockModule.tab('deposito')">Por depósito</button>
                    <button class="tab-btn" data-stk="movimientos" onclick="window.stockModule.tab('movimientos')">Movimientos</button>
                    <button class="tab-btn" data-stk="proyectado" onclick="window.stockModule.tab('proyectado')">Proyectado</button>
                </div>
                <div id="stk-content"></div>
            </div>
        </div>`;
    tab('deposito');
}

async function tab(t) {
    document.querySelectorAll('#stk-tabs .tab-btn').forEach(b => b.classList.toggle('active', b.dataset.stk === t));
    const cont = document.getElementById('stk-content');
    cont.innerHTML = '<div class="flex-center" style="padding:30px;"><div class="spinner"></div></div>';
    try {
        if (t === 'deposito') {
            const d = await StockAPI.porDeposito();
            cont.innerHTML = tabla(d.items, [
                ['deposito', 'Depósito'], ['categoria', 'Categoría'], ['subcategoria', 'Subcategoría'],
                ['codigo', 'Código'], ['detalle', 'Detalle'], ['presentacion', 'Presentación'],
                ['punto_pedido', 'Punto de pedido'], ['cantidad', 'Cantidad'], ['__estado', 'Est.'],
            ], row => `<span class="badge badge-${row.estado === 'rojo' ? 'danger' : row.estado === 'amarillo' ? 'warning' : 'success'}">${row.estado}</span>`);
        } else if (t === 'movimientos') {
            const d = await StockAPI.movimientos();
            cont.innerHTML = tabla(d.items, [
                ['fecha', 'Fecha'], ['tipo', 'Tipo'], ['codigo', 'Código'], ['articulo', 'Artículo'],
                ['deposito', 'Depósito'], ['cantidad', 'Cantidad'], ['motivo', 'Motivo'], ['comprobante', 'Comprobante'],
            ]);
        } else {
            const d = await StockAPI.proyectado();
            cont.innerHTML = tabla(d.items, [
                ['codigo', 'Código'], ['articulo', 'Artículo'], ['stock_actual', 'Stock actual'],
                ['por_recibir', 'Por recibir'], ['requerido', 'Requerido'], ['proyectado', 'Proyectado'],
            ]);
        }
    } catch (e) {
        cont.innerHTML = '<p class="error-message">Error al cargar el stock</p>';
    }
}

function tabla(items, cols, estadoRenderer) {
    if (!items || !items.length) return '<p class="text-center text-muted">Sin datos</p>';
    return `
        <table class="table">
            <thead><tr>${cols.map(c => `<th>${c[1]}</th>`).join('')}</tr></thead>
            <tbody>
                ${items.map(row => `<tr>${cols.map(c => {
                    if (c[0] === '__estado' && estadoRenderer) return `<td>${estadoRenderer(row)}</td>`;
                    let v = row[c[0]];
                    if (c[0] === 'fecha' && v) v = new Date(v).toLocaleDateString('es-AR');
                    return `<td>${v ?? '-'}</td>`;
                }).join('')}</tr>`).join('')}
            </tbody>
        </table>`;
}

window.stockModule = { tab };
