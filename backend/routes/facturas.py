"""Facturas de compra (comprobantes tipo 'factura'), estilo Polaris.

Cabecera igual que la OC + otros conceptos (percepciones) + vínculo al circuito
(OC → parte de recepción → factura). Lista, detalle, alta manual y alta desde recepción.
"""
from flask import Blueprint, request, jsonify
from datetime import date

from middleware.session_auth import login_required, get_current_user_id
from database.connection import get_db
from routes.audit import registrar_auditoria
from services.pagos import calcular_totales_factura

facturas_bp = Blueprint('facturas', __name__)


def _proximo_numero(cursor, prefijo, tipo):
    cursor.execute("SELECT COUNT(*) as c FROM comprobantes WHERE tipo = ?", (tipo,))
    return f'{prefijo}-{cursor.fetchone()["c"] + 1:04d}'


@facturas_bp.route('', methods=['GET'])
@login_required
def listar_facturas():
    """Lista de facturas de compra."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.id, c.numero, c.fecha_emision, c.primer_vencimiento,
               c.estado, c.total, p.nombre as proveedor_nombre
        FROM comprobantes c
        JOIN proveedores p ON c.proveedor_id = p.id
        WHERE c.tipo = 'factura'
        ORDER BY c.fecha_emision DESC, c.id DESC
    """)
    facturas = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify(facturas), 200


@facturas_bp.route('/<int:id>', methods=['GET'])
@login_required
def get_factura(id):
    """Detalle de factura: cabecera + renglones + otros conceptos + totales + circuito."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.*, p.nombre as proveedor_nombre, p.forma_pago,
               d.nombre as deposito_nombre, d.direccion as deposito_direccion
        FROM comprobantes c
        JOIN proveedores p ON c.proveedor_id = p.id
        LEFT JOIN depositos d ON c.deposito_id = d.id
        WHERE c.id = ? AND c.tipo = 'factura'
    """, (id,))
    fac = cursor.fetchone()
    if not fac:
        conn.close()
        return jsonify({'error': 'Factura no encontrada'}), 404
    fac = dict(fac)

    if fac.get('lista_precios_id'):
        lp = cursor.execute("SELECT nombre, fecha_vigencia FROM listas_precios WHERE id = ?",
                            (fac['lista_precios_id'],)).fetchone()
        if lp:
            fac['lista_precios'] = dict(lp)

    cursor.execute("""
        SELECT ci.*, a.codigo_interno, a.nombre as articulo_nombre, a.unidad_medida,
               (SELECT codigo_proveedor FROM mapeo_codigos_proveedor m
                 WHERE m.articulo_id = ci.articulo_id AND m.proveedor_id = ? LIMIT 1) as codigo_externo
        FROM comprobante_items ci JOIN articulos a ON ci.articulo_id = a.id
        WHERE ci.comprobante_id = ?
    """, (fac.get('proveedor_id'), id))
    items = [dict(r) for r in cursor.fetchall()]
    for it in items:
        precio = float(it.get('precio_unitario') or 0)
        cant = float(it.get('cantidad') or 0)
        desc = float(it.get('descuento_porcentaje') or 0) / 100.0
        it['total_renglon'] = round(precio * cant * (1 - desc), 2)
    fac['items'] = items

    cursor.execute("SELECT detalle, porcentaje, total FROM comprobante_otros_conceptos WHERE comprobante_id = ?", (id,))
    otros = [dict(r) for r in cursor.fetchall()]
    fac['otros_conceptos_detalle'] = otros
    fac['totales'] = calcular_totales_factura(items, otros)

    cursor.execute("""
        SELECT cr.tipo_relacion, c2.id, c2.tipo, c2.numero, c2.fecha_emision
        FROM comprobantes_relaciones cr
        JOIN comprobantes c2 ON cr.comprobante_destino_id = c2.id
        WHERE cr.comprobante_origen_id = ?
        UNION
        SELECT cr.tipo_relacion, c1.id, c1.tipo, c1.numero, c1.fecha_emision
        FROM comprobantes_relaciones cr
        JOIN comprobantes c1 ON cr.comprobante_origen_id = c1.id
        WHERE cr.comprobante_destino_id = ?
    """, (id, id))
    fac['comprobantes_relacionados'] = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify(fac), 200


def _crear_factura(cursor, data, usuario_id):
    """Inserta la factura (comprobante tipo 'factura') + items + otros conceptos. Devuelve id, numero, totales."""
    items = data.get('items') or []
    otros = data.get('otros_conceptos') or []
    totales = calcular_totales_factura(items, otros)
    numero = data.get('numero') or _proximo_numero(cursor, 'FA', 'factura')
    cursor.execute("""
        INSERT INTO comprobantes
        (tipo, numero, fecha_emision, proveedor_id, deposito_id, competencia_id,
         subtotal, iva, otros_conceptos, total, estado, codigo_interno, forma_pago,
         primer_vencimiento, segundo_vencimiento, lista_precios_id, observaciones, usuario_creacion_id)
        VALUES ('factura', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'abierta', ?, ?, ?, ?, ?, ?, ?)
    """, (
        numero, data.get('fecha_emision') or date.today().isoformat(),
        data.get('proveedor_id'), data.get('deposito_id'), data.get('competencia_id'),
        totales['neto_con_descuentos'], totales['iva'], totales['otros_conceptos'], totales['total'],
        f'FACA.{numero}', data.get('forma_pago'),
        data.get('primer_vencimiento'), data.get('segundo_vencimiento'),
        data.get('lista_precios_id'), data.get('observaciones'), usuario_id,
    ))
    fid = cursor.lastrowid
    for it in items:
        precio = float(it.get('precio_unitario') or 0)
        cant = float(it.get('cantidad') or 0)
        cursor.execute("""
            INSERT INTO comprobante_items
            (comprobante_id, articulo_id, cantidad, presentacion, precio_unitario,
             impuesto_porcentaje, descuento_porcentaje, subtotal)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (fid, it.get('articulo_id'), cant, it.get('presentacion'), precio,
              it.get('impuesto_porcentaje', 0), it.get('descuento_porcentaje', 0), precio * cant))
    for oc in otros:
        cursor.execute("""
            INSERT INTO comprobante_otros_conceptos (comprobante_id, detalle, porcentaje, total)
            VALUES (?, ?, ?, ?)
        """, (fid, oc.get('detalle'), oc.get('porcentaje', 0), oc.get('total') or 0))
    return fid, numero, totales


@facturas_bp.route('', methods=['POST'])
@login_required
def crear_factura():
    """Alta manual de factura. Opcional: vincular a una recepción/OC (comprobante_origen_id)."""
    data = request.get_json() or {}
    if not data.get('proveedor_id') or not data.get('items'):
        return jsonify({'error': 'Proveedor e items son requeridos'}), 400
    usuario_id = get_current_user_id()
    conn = get_db()
    cursor = conn.cursor()
    fid, numero, totales = _crear_factura(cursor, data, usuario_id)

    origen_id = data.get('comprobante_origen_id')
    if origen_id:
        cursor.execute("""
            INSERT INTO comprobantes_relaciones (comprobante_origen_id, comprobante_destino_id, tipo_relacion)
            VALUES (?, ?, 'se_origina_de')
        """, (origen_id, fid))

    conn.commit()
    conn.close()
    registrar_auditoria(usuario_id=usuario_id, tabla='comprobantes', registro_id=fid,
                        accion='crear', datos_nuevos={'numero': numero, 'tipo': 'factura', 'total': totales['total']})
    return jsonify({'id': fid, 'numero': numero, 'totales': totales,
                    'message': 'Factura creada exitosamente'}), 201


@facturas_bp.route('/desde-recepcion/<int:rec_id>', methods=['POST'])
@login_required
def factura_desde_recepcion(rec_id):
    """Genera una factura copiando los renglones de un Parte de Recepción (circuito OC→recepción→factura)."""
    data = request.get_json() or {}
    usuario_id = get_current_user_id()
    conn = get_db()
    cursor = conn.cursor()
    rec = cursor.execute("""
        SELECT c.*, p.forma_pago FROM comprobantes c
        JOIN proveedores p ON c.proveedor_id = p.id
        WHERE c.id = ? AND c.tipo = 'parte_recepcion'
    """, (rec_id,)).fetchone()
    if not rec:
        conn.close()
        return jsonify({'error': 'Parte de recepción no encontrado'}), 404
    rec = dict(rec)

    cursor.execute("""
        SELECT articulo_id, cantidad, presentacion, precio_unitario, impuesto_porcentaje, descuento_porcentaje
        FROM comprobante_items WHERE comprobante_id = ?
    """, (rec_id,))
    items = [dict(r) for r in cursor.fetchall()]
    for it in items:
        if not it.get('impuesto_porcentaje'):
            it['impuesto_porcentaje'] = 21  # IVA por defecto

    payload = {
        'proveedor_id': rec['proveedor_id'],
        'deposito_id': rec['deposito_id'],
        'competencia_id': rec.get('competencia_id'),
        'lista_precios_id': rec.get('lista_precios_id'),
        'forma_pago': rec.get('forma_pago'),
        'fecha_emision': data.get('fecha_emision') or date.today().isoformat(),
        'primer_vencimiento': data.get('primer_vencimiento'),
        'numero': data.get('numero'),
        'items': items,
        'otros_conceptos': data.get('otros_conceptos') or [],
        'observaciones': data.get('observaciones'),
    }
    fid, numero, totales = _crear_factura(cursor, payload, usuario_id)
    cursor.execute("""
        INSERT INTO comprobantes_relaciones (comprobante_origen_id, comprobante_destino_id, tipo_relacion)
        VALUES (?, ?, 'se_origina_de')
    """, (rec_id, fid))
    conn.commit()
    conn.close()
    registrar_auditoria(usuario_id=usuario_id, tabla='comprobantes', registro_id=fid,
                        accion='crear', datos_nuevos={'numero': numero, 'tipo': 'factura', 'origen_recepcion': rec['numero']})
    return jsonify({'id': fid, 'numero': numero, 'totales': totales,
                    'message': f'Factura {numero} generada desde la recepción {rec["numero"]}'}), 201
