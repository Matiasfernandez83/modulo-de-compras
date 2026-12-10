"""Lógica pura (testeable, sin tocar la base) para el cierre financiero estilo Polaris:
- Totales de la factura de compra (con otros conceptos / percepciones).
- Saldo de la cuenta corriente de proveedores (mayor DEBE/HABER/SALDO).
- Armado de la orden de pago: imputación de facturas + valores + retenciones.

Convención de cuenta corriente (igual que Polaris):
- La FACTURA y la NOTA DE DÉBITO van al HABER (aumentan lo que le debemos al proveedor).
- El PAGO y la NOTA DE CRÉDITO van al DEBE (reducen lo que le debemos).
- Saldo acumulado = Σ (debe − haber). Saldo negativo = le debemos al proveedor.
"""
from __future__ import annotations


def calcular_totales_factura(items, otros_conceptos=None):
    """Totales de la factura a partir de los renglones y los otros conceptos (percepciones).

    Cada item: precio_unitario, cantidad, descuento_porcentaje, impuesto_porcentaje.
    otros_conceptos: lista de dicts con 'total' (ej. percepción IIBB).
    Devuelve neto_con_descuentos, iva, subtotal, otros_conceptos (monto) y total.
    """
    neto = 0.0
    iva = 0.0
    for it in items or []:
        precio = float(it.get('precio_unitario') or 0)
        cant = float(it.get('cantidad') or 0)
        desc = float(it.get('descuento_porcentaje') or 0) / 100.0
        imp = float(it.get('impuesto_porcentaje') or 0) / 100.0
        neto_renglon = precio * cant * (1 - desc)
        neto += neto_renglon
        iva += neto_renglon * imp
    neto = round(neto, 2)
    iva = round(iva, 2)
    otros = round(sum(float(c.get('total') or 0) for c in (otros_conceptos or [])), 2)
    subtotal = round(neto + iva, 2)
    total = round(subtotal + otros, 2)
    return {
        'neto_con_descuentos': neto,
        'iva': iva,
        'subtotal': subtotal,
        'otros_conceptos': otros,
        'total': total,
    }


def saldo_cuenta_corriente(movimientos):
    """Mayor del proveedor con saldo acumulado.

    movimientos: lista de dicts con 'fecha', 'operacion', 'debe', 'haber' (ya ordenados por fecha).
    Devuelve (filas_con_saldo, resumen). resumen: saldo final, total_debe, total_haber, cantidad.
    """
    filas = []
    saldo = 0.0
    total_debe = 0.0
    total_haber = 0.0
    for m in movimientos or []:
        debe = round(float(m.get('debe') or 0), 2)
        haber = round(float(m.get('haber') or 0), 2)
        saldo = round(saldo + debe - haber, 2)
        total_debe = round(total_debe + debe, 2)
        total_haber = round(total_haber + haber, 2)
        filas.append({
            'fecha': m.get('fecha'),
            'operacion': m.get('operacion'),
            'comprobante_id': m.get('comprobante_id'),
            'debe': debe,
            'haber': haber,
            'saldo': saldo,
        })
    resumen = {
        'saldo': saldo,
        'total_debe': total_debe,
        'total_haber': total_haber,
        'cantidad_operaciones': len(filas),
    }
    return filas, resumen


def calcular_orden_pago(imputaciones, valores, retenciones, tolerancia=0.01):
    """Resumen de la orden de pago.

    - imputaciones: [{factura_id, monto}] — cuánto se imputa a cada factura.
    - valores: [{tipo, monto, ...}] — cheques/eCheq/transferencias/efectivo.
    - retenciones: [{tipo, monto, ...}] — retenciones impositivas.

    total_imputado = Σ imputaciones · total_valores = Σ valores · total_retenciones = Σ retenciones
    total_a_pagar = total_valores (lo que se entrega; la retención se descuenta).
    'balanceado' = (imputado == valores + retenciones) dentro de la tolerancia.
    """
    total_imputado = round(sum(float(i.get('monto') or 0) for i in (imputaciones or [])), 2)
    total_valores = round(sum(float(v.get('monto') or 0) for v in (valores or [])), 2)
    total_retenciones = round(sum(float(r.get('monto') or 0) for r in (retenciones or [])), 2)
    diferencia = round(total_imputado - (total_valores + total_retenciones), 2)
    return {
        'total_imputado': total_imputado,
        'total_valores': total_valores,
        'total_retenciones': total_retenciones,
        'total_a_pagar': total_valores,
        'diferencia': diferencia,
        'balanceado': abs(diferencia) <= tolerancia,
    }


def validar_imputaciones(imputaciones, saldos_por_factura):
    """Valida que lo imputado a cada factura no supere su saldo pendiente.

    - imputaciones: [{factura_id, monto}]
    - saldos_por_factura: {factura_id: saldo_pendiente}
    Devuelve lista de errores (vacía si todo ok).
    """
    errores = []
    for imp in imputaciones or []:
        fid = imp.get('factura_id')
        monto = round(float(imp.get('monto') or 0), 2)
        saldo = round(float(saldos_por_factura.get(fid, 0) or 0), 2)
        if monto <= 0:
            errores.append(f'La imputación a la factura {fid} debe ser mayor a 0.')
        elif monto - saldo > 0.01:
            errores.append(
                f'La imputación a la factura {fid} (${monto:,.2f}) supera su saldo pendiente (${saldo:,.2f}).')
    return errores
