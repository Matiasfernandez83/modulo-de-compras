"""Requisiciones de insumos (estilo "Requisición de Materia Prima" de Polaris).

Una requisición es la demanda de insumos de una planificación (BOM × unidades),
atribuida a un taller (Fabricación / Mantenimiento = "comedor" de Polaris) y
desplegada por fecha de entrega. Es el "origen de la necesidad" de la comparativa.

Pantalla de solo lectura construida sobre las planificaciones existentes.
"""
from flask import Blueprint, jsonify
from middleware.session_auth import login_required
from database.connection import get_db
from routes.planificacion import _calcular_necesidades

requisiciones_bp = Blueprint('requisiciones', __name__)


@requisiciones_bp.route('', methods=['GET'])
@login_required
def listar_requisiciones():
    """Lista de requisiciones: EST · # · taller · inicio · fin · instancia · categorías."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pl.id, pl.nombre, pl.taller, pl.fecha_inicio, pl.fecha_fin,
               pl.fecha_entrega, pl.cantidad_unidades, pl.activo,
               pr.nombre as producto_nombre,
               (SELECT COUNT(DISTINCT a.subcategoria_id)
                  FROM planificacion_items pi JOIN articulos a ON pi.articulo_id = a.id
                 WHERE pi.planificacion_id = pl.id) as categorias
        FROM planificaciones pl
        LEFT JOIN productos pr ON pl.producto_id = pr.id
        ORDER BY pl.id DESC
    """)
    reqs = []
    for row in cursor.fetchall():
        d = dict(row)
        reqs.append({
            'id': d['id'],
            'numero': f"RQ #{d['id']}",
            'estado': 'abierta' if d['activo'] else 'cerrada',
            'taller': d['taller'] or '—',
            'inicio': d['fecha_inicio'],
            'fin': d['fecha_fin'],
            'fecha_entrega': d['fecha_entrega'],
            'instancia': d['producto_nombre'] or 'Manual',
            'unidades': d['cantidad_unidades'],
            'categorias': d['categorias'] or 0,
        })
    conn.close()
    return jsonify(reqs), 200


@requisiciones_bp.route('/<int:req_id>', methods=['GET'])
@login_required
def detalle_requisicion(req_id):
    """Detalle: insumos agrupados por rubro, requerido − stock = necesidad neta,
    con la fecha de entrega (despliegue estilo Polaris)."""
    conn = get_db()
    cursor = conn.cursor()
    plan = cursor.execute("""
        SELECT pl.*, pr.nombre as producto_nombre FROM planificaciones pl
        LEFT JOIN productos pr ON pl.producto_id = pr.id WHERE pl.id = ?
    """, (req_id,)).fetchone()
    if not plan:
        conn.close()
        return jsonify({'error': 'Requisición no encontrada'}), 404
    plan = dict(plan)

    necesidades = _calcular_necesidades(cursor, req_id)
    conn.close()

    # Agrupar por rubro (categoría/subcategoría), estilo Polaris
    grupos = {}
    for n in necesidades:
        rubro = n.get('categoria') or 'Sin rubro'
        grupos.setdefault(rubro, {'rubro': rubro, 'items': [], 'subtotal': 0})
        grupos[rubro]['items'].append(n)
        grupos[rubro]['subtotal'] = round(
            grupos[rubro]['subtotal'] + (n.get('cantidad_requerida') or 0), 2)

    fecha_entrega = plan.get('fecha_entrega') or plan.get('fecha_inicio')
    cabecera = {
        'id': plan['id'],
        'numero': f"RQ #{plan['id']}",
        'taller': plan.get('taller') or '—',
        'instancia': plan.get('producto_nombre') or 'Manual',
        'unidades': plan.get('cantidad_unidades'),
        'inicio': plan.get('fecha_inicio'),
        'fin': plan.get('fecha_fin'),
        'fecha_entrega': fecha_entrega,
        'estado': 'abierta' if plan.get('activo') else 'cerrada',
    }
    total = len(necesidades)
    a_comprar = sum(1 for n in necesidades if n['necesidad_neta'] > 0)
    return jsonify({
        'requisicion': cabecera,
        'rubros': list(grupos.values()),
        'resumen': {'total_insumos': total, 'a_comprar': a_comprar,
                    'cubiertos_por_stock': total - a_comprar},
    }), 200
