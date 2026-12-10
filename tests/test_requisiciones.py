"""Tests de Requisiciones (demanda de insumos por taller, estilo Polaris)."""
import pytest


def _plan(admin_client, taller='Fabricación', unidades=3):
    prods = admin_client.get('/api/productos').get_json()
    batea = next((p for p in prods if p['codigo'] == 'BATEA-305'), prods[0])
    r = admin_client.post('/api/planificacion', json={
        'nombre': f'Req {taller}', 'producto_id': batea['id'],
        'cantidad_unidades': unidades, 'taller': taller,
        'fecha_entrega': '2026-12-20',
    })
    assert r.status_code in (200, 201), r.get_json()
    return r.get_json()['id']


def test_lista_requisiciones_incluye_taller(app, admin_client):
    pid = _plan(admin_client, taller='Mantenimiento')
    reqs = admin_client.get('/api/requisiciones').get_json()
    mia = next((x for x in reqs if x['id'] == pid), None)
    assert mia is not None
    assert mia['numero'] == f'RQ #{pid}'
    assert mia['taller'] == 'Mantenimiento'
    assert mia['categorias'] >= 1


def test_detalle_requisicion_agrupa_por_rubro_con_necesidad(app, admin_client):
    pid = _plan(admin_client, unidades=5)
    d = admin_client.get(f'/api/requisiciones/{pid}').get_json()
    assert d['requisicion']['fecha_entrega'] == '2026-12-20'
    assert d['rubros']                       # al menos un rubro
    algun_item = d['rubros'][0]['items'][0]
    assert 'necesidad_neta' in algun_item
    assert 'semaforo' in algun_item
    assert d['resumen']['total_insumos'] >= 1
