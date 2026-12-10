"""Tests de las vistas agregadas de la comparativa estilo Polaris
(consolidado, distribución, análisis, ejecución, control de entregas, dashboard)."""

import pytest

from services.comparativa_vistas import (
    ppm_ponderado, cumplimiento_pct, consolidado, distribucion,
    dashboard_kpis, analisis, ejecucion, control_entregas,
)


# ----------------------------- cálculo puro -----------------------------

def test_ppm_ponderado():
    # 10 u a $100 + 30 u a $200 -> (1000+6000)/40 = 175
    assert ppm_ponderado([(10, 100), (30, 200)]) == pytest.approx(175.0)
    assert ppm_ponderado([]) is None
    assert ppm_ponderado([(0, 100)]) is None


def test_cumplimiento_pct():
    assert cumplimiento_pct(80, 100) == pytest.approx(80.0)
    assert cumplimiento_pct(120, 100) == pytest.approx(120.0)
    assert cumplimiento_pct(10, None) is None
    assert cumplimiento_pct(10, 0) is None


def test_consolidado_calcula_importe_y_unitario():
    ofertas = [
        {'articulo_id': 1, 'codigo': 'A1', 'articulo_nombre': 'Insumo 1', 'categoria': 'Cat',
         'proveedor_id': 7, 'proveedor_nombre': 'Prov', 'cantidad': 5, 'precio_unitario': 1000},
        {'articulo_id': 2, 'codigo': 'A2', 'articulo_nombre': 'Insumo 2', 'categoria': 'Cat',
         'proveedor_id': 7, 'proveedor_nombre': 'Prov', 'cantidad': 0, 'precio_unitario': 50},
    ]
    filas = consolidado(ofertas, coef_por_articulo={1: 10})
    assert len(filas) == 1  # la de cantidad 0 se descarta
    f = filas[0]
    assert f['importe'] == pytest.approx(5000.0)
    assert f['precio_unitario'] == pytest.approx(100.0)  # 1000 / coef 10


def test_distribucion_suma_por_proveedor_y_ordena():
    ofertas = [
        {'articulo_id': 1, 'proveedor_id': 1, 'proveedor_nombre': 'A', 'cantidad': 2, 'precio_unitario': 100},
        {'articulo_id': 2, 'proveedor_id': 2, 'proveedor_nombre': 'B', 'cantidad': 10, 'precio_unitario': 100},
        {'articulo_id': 3, 'proveedor_id': 1, 'proveedor_nombre': 'A', 'cantidad': 1, 'precio_unitario': 100},
    ]
    filas = distribucion(ofertas)
    assert filas[0]['proveedor_id'] == 2  # B (1000) va primero
    assert filas[0]['monto'] == pytest.approx(1000.0)
    assert filas[1]['monto'] == pytest.approx(300.0)  # A: 200+100


def test_dashboard_kpis():
    ocs = [
        {'estado': 'abierta', 'total': 100},
        {'estado': 'cerrada', 'total': 200},
        {'estado': 'cancelada', 'total': 999},
    ]
    k = dashboard_kpis(ocs)
    assert k['ordenes_emitidas'] == 2
    assert k['ordenes_pendientes'] == 1
    assert k['ordenes_aprobadas'] == 1
    assert k['importe_total'] == pytest.approx(300.0)
    assert k['importe_pendiente'] == pytest.approx(100.0)
    assert k['importe_aprobado'] == pytest.approx(200.0)


def test_analisis_y_ejecucion():
    items = [{'articulo_id': 1, 'codigo': 'A1', 'articulo_nombre': 'Insumo', 'categoria': 'C', 'necesidad': 100}]
    comprado = {1: 90}
    recibido = {1: 40}
    fa = analisis(items, comprado, recibido, {1: 50.0}, {1: 50.0})[0]
    assert fa['necesidad'] == 100 and fa['comprado'] == 90 and fa['recibido'] == 40
    assert fa['monto_comprado'] == pytest.approx(4500.0)
    fe = ejecucion(items, comprado)[0]
    assert fe['total_requerido'] == 100
    assert fe['compra_realizada'] == 90
    assert fe['cumplimiento_pct'] == pytest.approx(90.0)


def test_control_entregas():
    filas = control_entregas([
        {'proveedor_id': 1, 'proveedor_nombre': 'Prov', 'operaciones': 2,
         'importe': 1000, 'importe_recibido': 920},
    ])
    assert filas[0]['operaciones'] == 2
    assert filas[0]['indicador_pct'] == pytest.approx(92.0)


# --------------------------- integración DB -----------------------------

def _competencia_con_ofertas(admin_client):
    """Arma una competencia desde un plan de batea, adjudica cantidades por
    proveedor en la matriz y la devuelve (comp_id)."""
    productos = admin_client.get('/api/productos').get_json()
    batea = next(p for p in productos if p['codigo'] == 'BATEA-305')
    plan_id = admin_client.post('/api/planificacion', json={
        'nombre': 'Plan vistas', 'producto_id': batea['id'], 'cantidad_unidades': 3,
    }).get_json()['id']
    cats = admin_client.get(f'/api/planificacion/{plan_id}/categorias').get_json()
    cat = next(c for c in cats if c['subcategoria_id'] and c['articulos'] > 0)

    from database.connection import get_db
    conn = get_db()
    art = conn.execute("""
        SELECT DISTINCT a.id FROM planificacion_items pi
        JOIN articulos a ON pi.articulo_id = a.id
        WHERE pi.planificacion_id = ? AND a.subcategoria_id = ? LIMIT 1
    """, (plan_id, cat['subcategoria_id'])).fetchone()['id']
    prov = conn.execute("INSERT INTO proveedores (nombre, forma_pago) VALUES ('Prov Vistas', '30 días')").lastrowid
    lid = conn.execute("""INSERT INTO listas_precios (nombre, proveedor_id, fecha_vigencia, activo)
                          VALUES ('L', ?, '2026-01-01', 1)""", (prov,)).lastrowid
    conn.execute("""INSERT INTO lista_precios_items
                    (lista_precio_id, articulo_id, precio_neto, indice_precio, presentacion)
                    VALUES (?, ?, 1000, 10, 'CAJA X10')""", (lid, art))
    conn.commit(); conn.close()

    comp_id = admin_client.post(f'/api/planificacion/{plan_id}/generar-competencia',
                                json={'subcategoria_ids': [cat['subcategoria_id']]}).get_json()['competencia_id']
    # Adjudicar 5 unidades a ese proveedor
    admin_client.put(f'/api/competencia/{comp_id}/matriz', json={
        'items': [], 'ofertas': [{'articulo_id': art, 'proveedor_id': prov, 'cantidad': 5, 'precio_unitario': 1000}]
    })
    return comp_id, art, prov


def test_endpoints_vistas_responden(app, admin_client):
    comp_id, art, prov = _competencia_con_ofertas(admin_client)
    for ruta in ('consolidado', 'distribucion', 'dashboard', 'analisis', 'ejecucion',
                 'control-entregas', 'origen-necesidad'):
        r = admin_client.get(f'/api/competencia/{comp_id}/{ruta}')
        assert r.status_code == 200, (ruta, r.get_json())

    cons = admin_client.get(f'/api/competencia/{comp_id}/consolidado').get_json()
    assert cons['total'] == pytest.approx(5000.0)  # 5 u x $1000
    dist = admin_client.get(f'/api/competencia/{comp_id}/distribucion').get_json()
    assert dist['proveedores'][0]['monto'] == pytest.approx(5000.0)
    ejec = admin_client.get(f'/api/competencia/{comp_id}/ejecucion').get_json()
    fila = next(f for f in ejec['items'] if f['articulo_id'] == art)
    assert fila['compra_realizada'] == pytest.approx(5.0)
