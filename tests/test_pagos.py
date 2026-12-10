"""Tests del cierre financiero estilo Polaris: factura, cuenta corriente y orden de pago.
- Lógica pura (totales, saldo, imputación, validaciones).
- Integración: alta de factura, cuenta corriente y pago con imputación + retenciones.
"""
import pytest

from services.pagos import (
    calcular_totales_factura, saldo_cuenta_corriente,
    calcular_orden_pago, validar_imputaciones,
)


# ----------------------------- lógica pura -----------------------------

def test_totales_factura_con_otros_conceptos():
    items = [{'precio_unitario': 100, 'cantidad': 10, 'impuesto_porcentaje': 21, 'descuento_porcentaje': 0}]
    otros = [{'detalle': 'Percepción IIBB', 'total': 30}]
    t = calcular_totales_factura(items, otros)
    assert t['neto_con_descuentos'] == pytest.approx(1000.0)
    assert t['iva'] == pytest.approx(210.0)
    assert t['otros_conceptos'] == pytest.approx(30.0)
    assert t['subtotal'] == pytest.approx(1210.0)
    assert t['total'] == pytest.approx(1240.0)


def test_totales_factura_con_descuento():
    items = [{'precio_unitario': 100, 'cantidad': 10, 'impuesto_porcentaje': 21, 'descuento_porcentaje': 10}]
    t = calcular_totales_factura(items)
    assert t['neto_con_descuentos'] == pytest.approx(900.0)
    assert t['iva'] == pytest.approx(189.0)
    assert t['total'] == pytest.approx(1089.0)


def test_saldo_cuenta_corriente_acumula():
    movs = [
        {'fecha': '2026-12-01', 'operacion': 'Factura A', 'debe': 0, 'haber': 1000},
        {'fecha': '2026-12-05', 'operacion': 'Orden de pago 1', 'debe': 600, 'haber': 0},
    ]
    filas, resumen = saldo_cuenta_corriente(movs)
    assert filas[0]['saldo'] == pytest.approx(-1000.0)   # le debemos 1000
    assert filas[1]['saldo'] == pytest.approx(-400.0)    # tras pagar 600, debemos 400
    assert resumen['saldo'] == pytest.approx(-400.0)
    assert resumen['total_haber'] == pytest.approx(1000.0)
    assert resumen['total_debe'] == pytest.approx(600.0)
    assert resumen['cantidad_operaciones'] == 2


def test_calcular_orden_pago_balancea():
    imput = [{'factura_id': 1, 'monto': 1000}]
    valores = [{'tipo': 'eCheq', 'monto': 900}]
    retenciones = [{'tipo': 'Ganancias', 'monto': 100}]
    r = calcular_orden_pago(imput, valores, retenciones)
    assert r['total_imputado'] == pytest.approx(1000.0)
    assert r['total_valores'] == pytest.approx(900.0)
    assert r['total_retenciones'] == pytest.approx(100.0)
    assert r['total_a_pagar'] == pytest.approx(900.0)   # al proveedor va solo lo de valores
    assert r['balanceado'] is True


def test_calcular_orden_pago_no_balancea():
    r = calcular_orden_pago([{'factura_id': 1, 'monto': 1000}], [{'monto': 800}], [])
    assert r['balanceado'] is False
    assert r['diferencia'] == pytest.approx(200.0)


def test_validar_imputaciones_detecta_sobregiro():
    errores = validar_imputaciones([{'factura_id': 1, 'monto': 1500}], {1: 1000})
    assert errores and 'supera' in errores[0]


def test_validar_imputaciones_ok():
    assert validar_imputaciones([{'factura_id': 1, 'monto': 500}], {1: 1000}) == []


# ----------------------------- integración DB -----------------------------

import uuid


def _proveedor_y_articulo(app):
    from database.connection import get_db
    codigo = f'PAGO-{uuid.uuid4().hex[:8]}'
    conn = get_db()
    pid = conn.execute("INSERT INTO proveedores (nombre, forma_pago) VALUES ('Prov Pago', '30 días')").lastrowid
    aid = conn.execute("""INSERT INTO articulos (codigo_interno, nombre, unidad_medida, activo)
                          VALUES (?, 'Insumo pago', 'Unidad', 1)""", (codigo,)).lastrowid
    conn.commit(); conn.close()
    return pid, aid


def test_circuito_factura_cuenta_corriente_pago(app, admin_client):
    pid, aid = _proveedor_y_articulo(app)

    # 1) Alta de factura
    r = admin_client.post('/api/facturas', json={
        'proveedor_id': pid,
        'fecha_emision': '2026-12-02',
        'primer_vencimiento': '2027-01-01',
        'items': [{'articulo_id': aid, 'cantidad': 10, 'precio_unitario': 100, 'impuesto_porcentaje': 21}],
        'otros_conceptos': [{'detalle': 'Percepción IIBB', 'total': 40}],
    })
    assert r.status_code == 201, r.get_json()
    fac = r.get_json()
    factura_id = fac['id']
    assert fac['totales']['total'] == pytest.approx(1250.0)  # 1000 + 210 iva + 40 otros

    # 2) Cuenta corriente: la factura queda en HABER, saldo negativo
    cc = admin_client.get(f'/api/cuenta-corriente/{pid}').get_json()
    assert cc['resumen']['saldo'] == pytest.approx(-1250.0)

    # 3) Factura pendiente para pagar
    pend = admin_client.get(f'/api/pagos/facturas-pendientes/{pid}').get_json()
    assert any(f['id'] == factura_id for f in pend)

    # 4) Orden de pago: imputa la factura con eCheq + retención
    rp = admin_client.post('/api/pagos', json={
        'proveedor_id': pid,
        'fecha': '2026-12-04',
        'imputaciones': [{'factura_id': factura_id, 'monto': 1250}],
        'valores': [{'tipo': 'eCheq', 'banco': 'Macro', 'monto': 1200}],
        'retenciones': [{'tipo': 'Ganancias', 'monto': 50}],
    })
    assert rp.status_code == 201, rp.get_json()
    assert rp.get_json()['resumen']['total_a_pagar'] == pytest.approx(1200.0)

    # 5) La factura ya no queda pendiente y el saldo de cuenta corriente vuelve a 0
    pend2 = admin_client.get(f'/api/pagos/facturas-pendientes/{pid}').get_json()
    assert not any(f['id'] == factura_id for f in pend2)
    cc2 = admin_client.get(f'/api/cuenta-corriente/{pid}').get_json()
    assert cc2['resumen']['saldo'] == pytest.approx(0.0)


def test_pago_rechaza_sobregiro(app, admin_client):
    pid, aid = _proveedor_y_articulo(app)
    r = admin_client.post('/api/facturas', json={
        'proveedor_id': pid, 'fecha_emision': '2026-12-02',
        'items': [{'articulo_id': aid, 'cantidad': 1, 'precio_unitario': 100, 'impuesto_porcentaje': 21}],
    })
    factura_id = r.get_json()['id']  # total 121
    rp = admin_client.post('/api/pagos', json={
        'proveedor_id': pid,
        'imputaciones': [{'factura_id': factura_id, 'monto': 500}],
        'valores': [{'tipo': 'efectivo', 'monto': 500}],
    })
    assert rp.status_code == 400
