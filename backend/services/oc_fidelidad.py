"""Lógica pura para la OC a fidelidad Polaris: pendientes por renglón,
totales del comprobante y armado del seguimiento (circuito de comprobantes).

Funciones puras y testeables (sin tocar la base).
"""
from __future__ import annotations


def calcular_pendientes(oc_items, recibido_por_articulo):
    """Por renglón de la OC: original, imputado (recibido), pendiente y estado.

    - oc_items: lista de dicts con articulo_id, codigo, item (descripción) y cantidad.
    - recibido_por_articulo: {articulo_id: cantidad_total_recibida}.
    Estado 'OK' si no queda pendiente; 'Pendiente' en caso contrario.
    """
    filas = []
    for it in oc_items:
        aid = it.get('articulo_id')
        original = float(it.get('cantidad') or 0)
        imputado = float(recibido_por_articulo.get(aid, 0) or 0)
        # El imputado no puede superar lo pedido para el cálculo del pendiente
        imputado_efectivo = min(imputado, original)
        pendiente = round(max(0.0, original - imputado_efectivo), 4)
        filas.append({
            'articulo_id': aid,
            'codigo': it.get('codigo'),
            'item': it.get('item'),
            'original': round(original, 4),
            'imputado': round(imputado_efectivo, 4),
            'pendiente': pendiente,
            'estado': 'OK' if pendiente <= 0 else 'Pendiente',
        })
    return filas


def calcular_totales(items):
    """Totales del comprobante estilo Polaris a partir de los renglones.

    Cada item: precio_unitario, cantidad, descuento_porcentaje, impuesto_porcentaje.
    Devuelve neto_con_descuentos, iva, subtotal (neto+iva), otros_conceptos y total.
    """
    neto = 0.0
    iva = 0.0
    for it in items:
        precio = float(it.get('precio_unitario') or 0)
        cant = float(it.get('cantidad') or 0)
        desc = float(it.get('descuento_porcentaje') or 0) / 100.0
        imp = float(it.get('impuesto_porcentaje') or 0) / 100.0
        neto_renglon = precio * cant * (1 - desc)
        neto += neto_renglon
        iva += neto_renglon * imp
    neto = round(neto, 2)
    iva = round(iva, 2)
    otros = 0.0
    subtotal = round(neto + iva, 2)
    total = round(subtotal + otros, 2)
    return {
        'neto_con_descuentos': neto,
        'iva': iva,
        'subtotal': subtotal,
        'otros_conceptos': round(otros, 2),
        'total': total,
    }


def construir_seguimiento(actual_id, nodos, relaciones):
    """Arma el circuito de comprobantes (seguimiento completo) alrededor de `actual_id`.

    - nodos: {id: {'id','tipo','numero','fecha'}}
    - relaciones: lista de {'origen','destino','tipo'}
    Devuelve {'nodos': [...], 'edges': [...]} con todos los comprobantes conectados
    (recorriendo las relaciones en ambos sentidos desde el actual).
    """
    adyacencia = {}
    for r in relaciones:
        adyacencia.setdefault(r['origen'], set()).add(r['destino'])
        adyacencia.setdefault(r['destino'], set()).add(r['origen'])

    visitados = set()
    cola = [actual_id]
    while cola:
        n = cola.pop()
        if n in visitados:
            continue
        visitados.add(n)
        for vecino in adyacencia.get(n, ()):
            if vecino not in visitados:
                cola.append(vecino)

    nodos_out = [
        {**nodos[n], 'actual': (n == actual_id)}
        for n in visitados if n in nodos
    ]
    nodos_out.sort(key=lambda x: (str(x.get('fecha') or ''), x.get('id') or 0))

    edges_out = [
        {'origen': r['origen'], 'destino': r['destino'], 'tipo': r.get('tipo')}
        for r in relaciones
        if r['origen'] in visitados and r['destino'] in visitados
    ]
    return {'nodos': nodos_out, 'edges': edges_out}
