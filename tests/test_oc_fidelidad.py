"""Tests de la lógica pura de la OC a fidelidad Polaris."""
import pytest

from services.oc_fidelidad import (
    calcular_pendientes, calcular_totales, construir_seguimiento,
)


def test_pendientes_sin_recepcion():
    items = [{'articulo_id': 1, 'codigo': 'A1', 'item': 'Disco', 'cantidad': 10}]
    filas = calcular_pendientes(items, {})
    assert filas[0]['original'] == 10
    assert filas[0]['imputado'] == 0
    assert filas[0]['pendiente'] == 10
    assert filas[0]['estado'] == 'Pendiente'


def test_pendientes_recepcion_total():
    items = [{'articulo_id': 1, 'codigo': 'A1', 'item': 'Disco', 'cantidad': 10}]
    filas = calcular_pendientes(items, {1: 10})
    assert filas[0]['imputado'] == 10
    assert filas[0]['pendiente'] == 0
    assert filas[0]['estado'] == 'OK'


def test_pendientes_recepcion_parcial_y_sobrante():
    items = [{'articulo_id': 1, 'codigo': 'A1', 'item': 'Disco', 'cantidad': 10}]
    parcial = calcular_pendientes(items, {1: 4})
    assert parcial[0]['imputado'] == 4
    assert parcial[0]['pendiente'] == 6
    # Recibir de más no deja pendiente negativo ni imputado mayor al pedido
    sobra = calcular_pendientes(items, {1: 15})
    assert sobra[0]['imputado'] == 10
    assert sobra[0]['pendiente'] == 0
    assert sobra[0]['estado'] == 'OK'


def test_totales_con_descuento_e_iva():
    items = [
        {'precio_unitario': 1000, 'cantidad': 2, 'descuento_porcentaje': 10, 'impuesto_porcentaje': 21},
    ]
    t = calcular_totales(items)
    # neto = 1000*2*0.9 = 1800 ; iva = 1800*0.21 = 378 ; subtotal = 2178
    assert t['neto_con_descuentos'] == 1800.0
    assert t['iva'] == 378.0
    assert t['subtotal'] == 2178.0
    assert t['total'] == 2178.0


def test_totales_vacio():
    t = calcular_totales([])
    assert t['total'] == 0.0


def test_seguimiento_encadena_oc_recepcion_factura():
    nodos = {
        1: {'id': 1, 'tipo': 'orden_compra', 'numero': 'OC-1', 'fecha': '2026-12-01'},
        2: {'id': 2, 'tipo': 'parte_recepcion', 'numero': 'REC-1', 'fecha': '2026-12-02'},
        3: {'id': 3, 'tipo': 'factura', 'numero': 'FC-1', 'fecha': '2026-12-03'},
        9: {'id': 9, 'tipo': 'orden_compra', 'numero': 'OC-9', 'fecha': '2026-12-01'},
    }
    relaciones = [
        {'origen': 1, 'destino': 2, 'tipo': 'se_origina_de'},
        {'origen': 2, 'destino': 3, 'tipo': 'se_origina_de'},
    ]
    res = construir_seguimiento(1, nodos, relaciones)
    ids = [n['id'] for n in res['nodos']]
    assert ids == [1, 2, 3]            # ordenado por fecha, sin el OC-9 inconexo
    assert any(n['actual'] for n in res['nodos'] if n['id'] == 1)
    assert len(res['edges']) == 2


# ----------------------------- integración DB -----------------------------

def _crear_oc(admin_client):
    from database.connection import get_db
    conn = get_db()
    art = conn.execute("SELECT id FROM articulos LIMIT 1").fetchone()['id']
    prov = conn.execute("INSERT INTO proveedores (nombre, forma_pago) VALUES ('Prov OC', '30 días')").lastrowid
    conn.commit(); conn.close()
    r = admin_client.post('/api/ordenes-compra', json={
        'proveedor_id': prov, 'fecha_emision': '2026-12-02',
        'items': [{'articulo_id': art, 'cantidad': 10, 'precio_unitario': 100}],
    })
    assert r.status_code == 201, r.get_json()
    return r.get_json()['id'], art, prov


def test_oc_detalle_totales_y_items(app, admin_client):
    oc_id, art, prov = _crear_oc(admin_client)
    d = admin_client.get(f'/api/ordenes-compra/{oc_id}').get_json()
    assert d['items'][0]['articulo_id'] == art
    assert 'totales' in d and d['totales']['total'] > 0


def test_oc_pendientes_y_seguimiento_tras_recepcion(app, admin_client):
    oc_id, art, prov = _crear_oc(admin_client)
    # Antes de recibir: todo pendiente
    pend = admin_client.get(f'/api/ordenes-compra/{oc_id}/pendientes').get_json()
    assert pend['items'][0]['estado'] == 'Pendiente'
    # Recepcionar genera el parte y lo vincula
    admin_client.post(f'/api/ordenes-compra/{oc_id}/recepcionar')
    pend2 = admin_client.get(f'/api/ordenes-compra/{oc_id}/pendientes').get_json()
    assert pend2['items'][0]['estado'] == 'OK'
    assert pend2['recepciones']
    seg = admin_client.get(f'/api/ordenes-compra/{oc_id}/seguimiento').get_json()
    tipos = {n['tipo'] for n in seg['nodos']}
    assert 'orden_compra' in tipos and 'parte_recepcion' in tipos
