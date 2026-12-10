"""Cuenta corriente de proveedores (mayor DEBE/HABER/SALDO), estilo Polaris.

Factura y Nota de Débito → HABER (aumentan la deuda con el proveedor).
Pago y Nota de Crédito → DEBE (la reducen).
Saldo acumulado = Σ (debe − haber).
"""
from flask import Blueprint, jsonify

from middleware.session_auth import login_required
from database.connection import get_db
from services.pagos import saldo_cuenta_corriente

cuenta_corriente_bp = Blueprint('cuenta_corriente', __name__)


@cuenta_corriente_bp.route('/<int:proveedor_id>', methods=['GET'])
@login_required
def get_cuenta_corriente(proveedor_id):
    conn = get_db()
    cursor = conn.cursor()
    prov = cursor.execute("SELECT id, nombre FROM proveedores WHERE id = ?", (proveedor_id,)).fetchone()
    if not prov:
        conn.close()
        return jsonify({'error': 'Proveedor no encontrado'}), 404

    movimientos = []

    # Facturas (HABER) y notas de crédito (DEBE) del proveedor
    cursor.execute("""
        SELECT id, tipo, numero, fecha_emision, total
        FROM comprobantes
        WHERE proveedor_id = ? AND tipo IN ('factura', 'nota_credito')
    """, (proveedor_id,))
    for r in cursor.fetchall():
        r = dict(r)
        total = float(r.get('total') or 0)
        if r['tipo'] == 'factura':
            movimientos.append({'fecha': r['fecha_emision'], 'operacion': f'Factura {r["numero"]}',
                                'comprobante_id': r['id'], 'debe': 0, 'haber': total})
        else:
            movimientos.append({'fecha': r['fecha_emision'], 'operacion': f'Nota de crédito {r["numero"]}',
                                'comprobante_id': r['id'], 'debe': total, 'haber': 0})

    # Órdenes de pago (DEBE, por lo imputado a las facturas del proveedor)
    cursor.execute("""
        SELECT id, numero, fecha, total_imputado
        FROM ordenes_pago WHERE proveedor_id = ?
    """, (proveedor_id,))
    for r in cursor.fetchall():
        r = dict(r)
        movimientos.append({'fecha': r['fecha'], 'operacion': f'Orden de pago {r["numero"]}',
                            'comprobante_id': None, 'debe': float(r.get('total_imputado') or 0), 'haber': 0})

    conn.close()
    movimientos.sort(key=lambda m: (str(m.get('fecha') or ''), m.get('operacion') or ''))
    filas, resumen = saldo_cuenta_corriente(movimientos)
    return jsonify({'proveedor': dict(prov), 'movimientos': filas, 'resumen': resumen}), 200
