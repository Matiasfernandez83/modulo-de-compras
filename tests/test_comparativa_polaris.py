"""Tests de la comparativa estilo Polaris (fases 1-3):
- cálculo puro (precio unitario normalizado, variación CS%, semáforo, participación)
- matriz con los campos nuevos
- generación de OC desde las ofertas adjudicadas (incluye compra compartida)
"""

import pytest

from services.comparativa import (
    precio_unitario_normalizado, variacion_cs, clasificar_semaforo,
    participacion, referencia_precio,
)


# ----------------------------- cálculo puro -----------------------------

def test_precio_unitario_normalizado_divide_por_coeficiente():
    # caja de 60 unidades a $35.975,82 -> por unidad
    assert precio_unitario_normalizado(35975.82, 60) == pytest.approx(599.597, rel=1e-3)


def test_precio_unitario_sin_coeficiente_es_el_mismo():
    assert precio_unitario_normalizado(100.0, None) == 100.0
    assert precio_unitario_normalizado(100.0, 0) == 100.0
    assert precio_unitario_normalizado(None, 5) is None


def test_variacion_cs():
    assert variacion_cs(130, 100) == pytest.approx(30.0)
    assert variacion_cs(70, 100) == pytest.approx(-30.0)
    assert variacion_cs(100, None) is None
    assert variacion_cs(None, 100) is None


def test_semaforo():
    assert clasificar_semaforo(33.0) == 'rojo'      # más caro
    assert clasificar_semaforo(-30.7) == 'amarillo'  # más barato
    assert clasificar_semaforo(0.0) == 'verde'       # en la referencia
    assert clasificar_semaforo(None) is None


def test_participacion():
    assert participacion(40, 100) == pytest.approx(40.0)
    assert participacion(0, 100) == pytest.approx(0.0)
    assert participacion(10, 0) is None
    assert participacion(10, None) is None


def test_referencia_prefiere_ultima_compra_si_existe():
    assert referencia_precio([120, 150, 90], ultima_compra=100) == 100
    # sin última compra, usa el menor ofertado
    assert referencia_precio([120, 150, 90], ultima_compra=None) == 90
    assert referencia_precio([None, None], ultima_compra=None) is None


# --------------------------- integración DB -----------------------------

def _plan_batea(admin_client, unidades=5):
    productos = admin_client.get('/api/productos').get_json()
    batea = next(p for p in productos if p['codigo'] == 'BATEA-305')
    r = admin_client.post('/api/planificacion', json={
        'nombre': f'Plan polaris {unidades}',
        'producto_id': batea['id'],
        'cantidad_unidades': unidades,
    })
    return r.get_json()['id']


def _competencia_con_dos_proveedores(admin_client):
    """Arma una competencia con un artículo y dos proveedores con lista de precios
    (distinta presentación/precio). Devuelve (comp_id, art, prov1, prov2)."""
    plan_id = _plan_batea(admin_client)
    cats = admin_client.get(f'/api/planificacion/{plan_id}/categorias').get_json()
    cat = next(c for c in cats if c['subcategoria_id'] and c['articulos'] > 0)

    from database.connection import get_db
    conn = get_db()
    art = conn.execute("""
        SELECT DISTINCT a.id FROM planificacion_items pi
        JOIN articulos a ON pi.articulo_id = a.id
        WHERE pi.planificacion_id = ? AND a.subcategoria_id = ? LIMIT 1
    """, (plan_id, cat['subcategoria_id'])).fetchone()['id']

    # Proveedor 1: presentación x10 a $1000 (unitario 100), forma de pago 30 días
    prov1 = conn.execute(
        "INSERT INTO proveedores (nombre, forma_pago) VALUES ('Prov Uno', '30 días')"
    ).lastrowid
    l1 = conn.execute("""INSERT INTO listas_precios (nombre, proveedor_id, fecha_vigencia, activo)
                         VALUES ('L1', ?, '2026-01-01', 1)""", (prov1,)).lastrowid
    conn.execute("""INSERT INTO lista_precios_items
                    (lista_precio_id, articulo_id, precio_neto, indice_precio, presentacion)
                    VALUES (?, ?, 1000, 10, 'CAJA X10')""", (l1, art))

    # Proveedor 2: presentación x5 a $600 (unitario 120 -> más caro por unidad)
    prov2 = conn.execute(
        "INSERT INTO proveedores (nombre, forma_pago) VALUES ('Prov Dos', '60 días')"
    ).lastrowid
    l2 = conn.execute("""INSERT INTO listas_precios (nombre, proveedor_id, fecha_vigencia, activo)
                         VALUES ('L2', ?, '2026-01-01', 1)""", (prov2,)).lastrowid
    conn.execute("""INSERT INTO lista_precios_items
                    (lista_precio_id, articulo_id, precio_neto, indice_precio, presentacion)
                    VALUES (?, ?, 600, 5, 'CAJA X5')""", (l2, art))
    conn.commit()
    conn.close()

    r = admin_client.post(f'/api/planificacion/{plan_id}/generar-competencia',
                          json={'subcategoria_ids': [cat['subcategoria_id']]})
    comp_id = r.get_json()['competencia_id']
    return comp_id, art, prov1, prov2


def test_matriz_trae_precio_unitario_cs_y_forma_pago(app, admin_client):
    comp_id, art, prov1, prov2 = _competencia_con_dos_proveedores(admin_client)
    matriz = admin_client.get(f'/api/competencia/{comp_id}/matriz').get_json()

    # Los proveedores informan su forma de pago
    fp = {p['proveedor_id']: p.get('forma_pago') for p in matriz['proveedores']}
    assert fp[prov1] == '30 días'
    assert fp[prov2] == '60 días'

    fila = next(it for it in matriz['items'] if it['articulo_id'] == art)
    c1 = fila['celdas'].get(str(prov1)) or fila['celdas'].get(prov1)
    c2 = fila['celdas'].get(str(prov2)) or fila['celdas'].get(prov2)

    # Precio unitario normalizado por presentación (no el precio de la caja)
    assert c1['precio_unitario'] == pytest.approx(100.0)   # 1000/10
    assert c2['precio_unitario'] == pytest.approx(120.0)   # 600/5

    # prov2 es más caro por unidad que prov1 -> variación positiva y semáforo rojo
    assert c2['precio_unitario'] > c1['precio_unitario']
    assert c2['cs_pct'] is not None and c2['cs_pct'] > 0
    assert c2['semaforo'] == 'rojo'
    assert c1['semaforo'] in ('verde', 'amarillo')  # no es el más caro

    # El "mejor" marcado es efectivamente el de menor precio unitario de la fila
    unit_min = min(c['precio_unitario'] for c in fila['celdas'].values()
                   if c['precio_unitario'] is not None)
    mejor = fila['mejor_proveedor_id']
    celda_mejor = fila['celdas'].get(str(mejor)) or fila['celdas'].get(mejor)
    assert celda_mejor['precio_unitario'] == pytest.approx(unit_min)

    # Rollup de necesidad/asignado presente
    assert 'asignado' in fila and fila['asignado'] == 0
    assert fila['cantidad_necesaria'] > 0


def test_generar_oc_desde_ofertas_compartido(app, admin_client):
    comp_id, art, prov1, prov2 = _competencia_con_dos_proveedores(admin_client)

    # Adjudicar el insumo repartido entre los dos proveedores (compra compartida)
    admin_client.put(f'/api/competencia/{comp_id}/matriz', json={
        'ofertas': [
            {'articulo_id': art, 'proveedor_id': prov1, 'cantidad': 30, 'precio_unitario': 100},
            {'articulo_id': art, 'proveedor_id': prov2, 'cantidad': 20, 'precio_unitario': 120},
        ],
    })
    # Confirmar y generar OC
    assert admin_client.put(f'/api/competencia/{comp_id}/confirmar').status_code == 200
    r = admin_client.post(f'/api/competencia/{comp_id}/generar-oc')
    assert r.status_code == 201, r.get_json()
    data = r.get_json()

    # Una OC por proveedor (compra compartida -> 2 OC)
    assert len(data['ordenes_creadas']) == 2
    provs = {oc['proveedor_id'] for oc in data['ordenes_creadas']}
    assert provs == {prov1, prov2}

    # La OC toma la forma de pago del proveedor y el total correcto (neto + IVA 21%)
    from database.connection import get_db
    conn = get_db()
    oc1 = conn.execute("""SELECT subtotal, iva, total, forma_pago FROM comprobantes
                          WHERE competencia_id = ? AND proveedor_id = ? AND tipo='orden_compra'""",
                       (comp_id, prov1)).fetchone()
    conn.close()
    assert oc1['subtotal'] == pytest.approx(3000.0)        # 30 * 100
    assert oc1['total'] == pytest.approx(3630.0)           # + 21%
    assert oc1['forma_pago'] == '30 días'
