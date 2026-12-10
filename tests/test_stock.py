"""Tests del módulo de Stock: lógica pura + integración (ingreso por recepción)."""
import pytest

from services.stock import estado_semaforo, stock_proyectado


def test_semaforo():
    assert estado_semaforo(0, 10) == 'rojo'       # sin stock
    assert estado_semaforo(-5, 10) == 'rojo'
    assert estado_semaforo(8, 10) == 'amarillo'   # bajo el punto de pedido
    assert estado_semaforo(10, 10) == 'amarillo'  # en el punto de pedido
    assert estado_semaforo(20, 10) == 'verde'     # suficiente
    assert estado_semaforo(5, 0) == 'verde'       # sin punto de pedido definido


def test_proyectado():
    assert stock_proyectado(100, 50, 120) == 30
    assert stock_proyectado(0, 0, 10) == -10


# --------------------------- integración DB ---------------------------

def _crear_oc(admin_client, cantidad=10):
    from database.connection import get_db
    conn = get_db()
    art = conn.execute("SELECT id FROM articulos LIMIT 1").fetchone()['id']
    dep = conn.execute("INSERT INTO depositos (nombre, direccion) VALUES ('Dep Test', 'Calle 1')").lastrowid
    prov = conn.execute("INSERT INTO proveedores (nombre) VALUES ('Prov Stk')").lastrowid
    conn.commit(); conn.close()
    r = admin_client.post('/api/ordenes-compra', json={
        'proveedor_id': prov, 'fecha_emision': '2026-12-02', 'deposito_id': dep,
        'items': [{'articulo_id': art, 'cantidad': cantidad, 'precio_unitario': 100}],
    })
    assert r.status_code == 201, r.get_json()
    return r.get_json()['id'], art, dep


def test_recepcion_actualiza_stock_y_movimiento(app, admin_client):
    oc_id, art, dep = _crear_oc(admin_client, cantidad=7)
    admin_client.post(f'/api/ordenes-compra/{oc_id}/recepcionar')

    pd = admin_client.get('/api/stock/por-deposito').get_json()
    assert any(f['codigo'] and f['cantidad'] >= 7 for f in pd['items'])

    mov = admin_client.get('/api/stock/movimientos').get_json()
    assert any(m['tipo'] == 'ingreso' and m['cantidad'] == 7 for m in mov['items'])


def test_proyectado_endpoint(app, admin_client):
    oc_id, art, dep = _crear_oc(admin_client, cantidad=5)  # OC abierta => por_recibir
    proy = admin_client.get('/api/stock/proyectado').get_json()
    fila = next((f for f in proy['items'] if f['por_recibir'] >= 5), None)
    assert fila is not None
    assert fila['proyectado'] == fila['stock_actual'] + fila['por_recibir'] - fila['requerido']
