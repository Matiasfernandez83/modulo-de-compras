"""Módulo de Stock estilo Polaris: stock por depósito (con punto de pedido y
semáforo), movimientos (ingresos por recepción / egresos por consumo) y una
proyección simple (stock + por recibir − necesidad)."""
from flask import Blueprint, jsonify
from middleware.session_auth import login_required
from database.connection import get_db
from services.stock import estado_semaforo, stock_proyectado

stock_bp = Blueprint('stock', __name__)


@stock_bp.route('/por-deposito', methods=['GET'])
@login_required
def por_deposito():
    """Stock por artículo × depósito, con punto de pedido y semáforo."""
    conn = get_db()
    cursor = conn.cursor()
    filas = []
    # Stock cargado por depósito
    cursor.execute("""
        SELECT COALESCE(d.nombre, 'General') as deposito,
               c.nombre as categoria, s.nombre as subcategoria,
               a.codigo_interno as codigo, a.nombre as detalle,
               a.unidad_medida as presentacion,
               COALESCE(a.punto_pedido, 0) as punto_pedido,
               spd.cantidad as cantidad
        FROM stock_por_deposito spd
        JOIN articulos a ON spd.articulo_id = a.id
        LEFT JOIN depositos d ON spd.deposito_id = d.id
        LEFT JOIN subcategorias s ON a.subcategoria_id = s.id
        LEFT JOIN categorias c ON a.categoria_id = c.id
    """)
    for r in cursor.fetchall():
        d = dict(r)
        d['estado'] = estado_semaforo(d['cantidad'], d['punto_pedido'])
        filas.append(d)
    # Stock a nivel artículo (sin depósito) como depósito 'General'
    cursor.execute("""
        SELECT 'General' as deposito, c.nombre as categoria, s.nombre as subcategoria,
               a.codigo_interno as codigo, a.nombre as detalle,
               a.unidad_medida as presentacion,
               COALESCE(a.punto_pedido, 0) as punto_pedido, st.cantidad as cantidad
        FROM stock st JOIN articulos a ON st.articulo_id = a.id
        LEFT JOIN subcategorias s ON a.subcategoria_id = s.id
        LEFT JOIN categorias c ON a.categoria_id = c.id
        WHERE st.cantidad <> 0
    """)
    for r in cursor.fetchall():
        d = dict(r)
        d['estado'] = estado_semaforo(d['cantidad'], d['punto_pedido'])
        filas.append(d)
    conn.close()
    return jsonify({'items': filas}), 200


@stock_bp.route('/movimientos', methods=['GET'])
@login_required
def movimientos():
    """Últimos movimientos de stock (ingresos/egresos/ajustes)."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT m.id, m.fecha, m.tipo, m.cantidad, m.motivo,
               a.codigo_interno as codigo, a.nombre as articulo,
               d.nombre as deposito, c.numero as comprobante
        FROM stock_movimientos m
        JOIN articulos a ON m.articulo_id = a.id
        LEFT JOIN depositos d ON m.deposito_id = d.id
        LEFT JOIN comprobantes c ON m.comprobante_id = c.id
        ORDER BY m.fecha DESC, m.id DESC
        LIMIT 500
    """)
    movs = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify({'items': movs}), 200


@stock_bp.route('/proyectado', methods=['GET'])
@login_required
def proyectado():
    """Stock proyectado = stock actual + por recibir (OC abiertas) − requerido (planificado)."""
    conn = get_db()
    cursor = conn.cursor()

    stock_actual = {}
    for r in cursor.execute("SELECT articulo_id, cantidad FROM stock").fetchall():
        stock_actual[r['articulo_id']] = r['cantidad']

    por_recibir = {}
    cursor.execute("""
        SELECT ci.articulo_id, SUM(ci.cantidad) as cant
        FROM comprobante_items ci JOIN comprobantes c ON ci.comprobante_id = c.id
        WHERE c.tipo = 'orden_compra' AND c.estado IN ('abierta', 'confirmada')
        GROUP BY ci.articulo_id
    """)
    for r in cursor.fetchall():
        por_recibir[r['articulo_id']] = r['cant']

    requerido = {}
    cursor.execute("""
        SELECT pi.articulo_id, SUM(pi.cantidad_requerida) as cant
        FROM planificacion_items pi JOIN planificaciones pl ON pi.planificacion_id = pl.id
        WHERE pl.activo = 1
        GROUP BY pi.articulo_id
    """)
    for r in cursor.fetchall():
        requerido[r['articulo_id']] = r['cant']

    ids = set(stock_actual) | set(por_recibir) | set(requerido)
    filas = []
    if ids:
        placeholders = ','.join('?' * len(ids))
        info = {r['id']: r for r in cursor.execute(
            f"SELECT id, codigo_interno, nombre FROM articulos WHERE id IN ({placeholders})",
            tuple(ids)).fetchall()}
        for aid in ids:
            a = info.get(aid)
            if not a:
                continue
            sa = stock_actual.get(aid, 0)
            pr = por_recibir.get(aid, 0)
            req = requerido.get(aid, 0)
            filas.append({
                'codigo': a['codigo_interno'], 'articulo': a['nombre'],
                'stock_actual': sa, 'por_recibir': pr, 'requerido': req,
                'proyectado': stock_proyectado(sa, pr, req),
            })
        filas.sort(key=lambda x: x['proyectado'])
    conn.close()
    return jsonify({'items': filas}), 200
