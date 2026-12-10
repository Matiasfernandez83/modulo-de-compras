"""Órdenes de pago estilo Polaris: imputan una o varias facturas y se cancelan con
valores (cheque/eCheq/transferencia/efectivo) + retenciones impositivas.
"""
from flask import Blueprint, request, jsonify
from datetime import date

from middleware.session_auth import login_required, get_current_user_id
from database.connection import get_db
from routes.audit import registrar_auditoria
from services.pagos import calcular_orden_pago, validar_imputaciones

pagos_bp = Blueprint('pagos', __name__)


def _saldo_factura(cursor, factura_id):
    """Saldo pendiente de una factura = total − lo ya imputado por órdenes de pago."""
    fac = cursor.execute("SELECT total FROM comprobantes WHERE id = ? AND tipo = 'factura'", (factura_id,)).fetchone()
    if not fac:
        return None
    total = float(fac['total'] or 0)
    imp = cursor.execute("SELECT COALESCE(SUM(monto_imputado),0) as s FROM orden_pago_facturas WHERE factura_id = ?",
                         (factura_id,)).fetchone()['s']
    return round(total - float(imp or 0), 2)


@pagos_bp.route('', methods=['GET'])
@login_required
def listar_pagos():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT op.id, op.numero, op.fecha, op.total_imputado, op.total_valores,
               op.total_retenciones, op.total_a_pagar, p.nombre as proveedor_nombre
        FROM ordenes_pago op JOIN proveedores p ON op.proveedor_id = p.id
        ORDER BY op.fecha DESC, op.id DESC
    """)
    pagos = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify(pagos), 200


@pagos_bp.route('/facturas-pendientes/<int:proveedor_id>', methods=['GET'])
@login_required
def facturas_pendientes(proveedor_id):
    """Facturas del proveedor con saldo pendiente, para imputar en un pago."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, numero, fecha_emision, primer_vencimiento, segundo_vencimiento, total
        FROM comprobantes WHERE proveedor_id = ? AND tipo = 'factura'
        ORDER BY fecha_emision
    """, (proveedor_id,))
    out = []
    for r in cursor.fetchall():
        r = dict(r)
        saldo = _saldo_factura(cursor, r['id'])
        if saldo and saldo > 0.01:
            r['saldo'] = saldo
            out.append(r)
    conn.close()
    return jsonify(out), 200


@pagos_bp.route('/<int:id>', methods=['GET'])
@login_required
def get_pago(id):
    conn = get_db()
    cursor = conn.cursor()
    op = cursor.execute("""
        SELECT op.*, p.nombre as proveedor_nombre
        FROM ordenes_pago op JOIN proveedores p ON op.proveedor_id = p.id
        WHERE op.id = ?
    """, (id,)).fetchone()
    if not op:
        conn.close()
        return jsonify({'error': 'Orden de pago no encontrada'}), 404
    op = dict(op)

    cursor.execute("""
        SELECT opf.monto_imputado, c.id as factura_id, c.numero, c.fecha_emision,
               c.primer_vencimiento, c.segundo_vencimiento, c.total
        FROM orden_pago_facturas opf JOIN comprobantes c ON opf.factura_id = c.id
        WHERE opf.orden_pago_id = ?
    """, (id,))
    op['facturas_imputadas'] = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT tipo, banco, numero, fecha_cobranza, monto FROM orden_pago_valores WHERE orden_pago_id = ?", (id,))
    op['valores'] = [dict(r) for r in cursor.fetchall()]

    cursor.execute("SELECT tipo, base, porcentaje, monto FROM orden_pago_retenciones WHERE orden_pago_id = ?", (id,))
    op['retenciones'] = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify(op), 200


@pagos_bp.route('', methods=['POST'])
@login_required
def crear_pago():
    """Crea una orden de pago: imputa facturas, con valores + retenciones.

    Body: proveedor_id, fecha, periodo_contable, observaciones,
          imputaciones=[{factura_id, monto}], valores=[{tipo,banco,numero,fecha_cobranza,monto}],
          retenciones=[{tipo,base,porcentaje,monto}].
    """
    data = request.get_json() or {}
    proveedor_id = data.get('proveedor_id')
    imputaciones = data.get('imputaciones') or []
    valores = data.get('valores') or []
    retenciones = data.get('retenciones') or []
    if not proveedor_id or not imputaciones:
        return jsonify({'error': 'Proveedor e imputaciones son requeridos'}), 400

    usuario_id = get_current_user_id()
    conn = get_db()
    cursor = conn.cursor()

    # Validar saldos de las facturas imputadas
    saldos = {}
    for imp in imputaciones:
        fid = imp.get('factura_id')
        saldo = _saldo_factura(cursor, fid)
        if saldo is None:
            conn.close()
            return jsonify({'error': f'La factura {fid} no existe'}), 400
        saldos[fid] = saldo
    errores = validar_imputaciones(imputaciones, saldos)
    if errores:
        conn.close()
        return jsonify({'error': 'Imputaciones inválidas', 'detalle': errores}), 400

    resumen = calcular_orden_pago(imputaciones, valores, retenciones)
    if not resumen['balanceado']:
        conn.close()
        return jsonify({'error': 'El pago no balancea: el total imputado debe ser igual a valores + retenciones.',
                        'resumen': resumen}), 400

    cursor.execute("SELECT COUNT(*) as c FROM ordenes_pago")
    numero = data.get('numero') or f'OP-{cursor.fetchone()["c"] + 1:04d}'
    fecha = data.get('fecha') or date.today().isoformat()

    # Comprobante 'pago' (para el circuito/seguimiento)
    cursor.execute("""
        INSERT INTO comprobantes (tipo, numero, fecha_emision, proveedor_id, total, estado, usuario_creacion_id)
        VALUES ('pago', ?, ?, ?, ?, 'cerrada', ?)
    """, (numero, fecha, proveedor_id, resumen['total_imputado'], usuario_id))
    comprobante_pago_id = cursor.lastrowid

    cursor.execute("""
        INSERT INTO ordenes_pago
        (numero, fecha, proveedor_id, periodo_contable, total_imputado, total_valores,
         total_retenciones, total_a_pagar, observaciones, comprobante_id, usuario_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (numero, fecha, proveedor_id, data.get('periodo_contable'),
          resumen['total_imputado'], resumen['total_valores'], resumen['total_retenciones'],
          resumen['total_a_pagar'], data.get('observaciones'), comprobante_pago_id, usuario_id))
    op_id = cursor.lastrowid

    for imp in imputaciones:
        cursor.execute("INSERT INTO orden_pago_facturas (orden_pago_id, factura_id, monto_imputado) VALUES (?, ?, ?)",
                       (op_id, imp.get('factura_id'), round(float(imp.get('monto') or 0), 2)))
        # Vincular el pago con la factura (circuito)
        cursor.execute("""
            INSERT INTO comprobantes_relaciones (comprobante_origen_id, comprobante_destino_id, tipo_relacion)
            VALUES (?, ?, 'paga')
        """, (comprobante_pago_id, imp.get('factura_id')))
    for v in valores:
        cursor.execute("""
            INSERT INTO orden_pago_valores (orden_pago_id, tipo, banco, numero, fecha_cobranza, monto)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (op_id, v.get('tipo'), v.get('banco'), v.get('numero'), v.get('fecha_cobranza'), v.get('monto') or 0))
    for r in retenciones:
        cursor.execute("""
            INSERT INTO orden_pago_retenciones (orden_pago_id, tipo, base, porcentaje, monto)
            VALUES (?, ?, ?, ?, ?)
        """, (op_id, r.get('tipo'), r.get('base', 0), r.get('porcentaje', 0), r.get('monto') or 0))

    conn.commit()
    conn.close()
    registrar_auditoria(usuario_id=usuario_id, tabla='ordenes_pago', registro_id=op_id,
                        accion='crear', datos_nuevos={'numero': numero, 'total_a_pagar': resumen['total_a_pagar']})
    return jsonify({'id': op_id, 'numero': numero, 'resumen': resumen,
                    'message': f'Orden de pago {numero} creada exitosamente'}), 201
