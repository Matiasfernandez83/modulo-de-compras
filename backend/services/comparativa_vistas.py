"""Vistas agregadas de la comparativa (Competencia), estilo Polaris.

Funciones puras (sin acceso a base) que arman las vistas:
Consolidado, Distribución, Análisis, Ejecución de compra, Control de entregas
y Dashboard. Reciben filas ya leídas (listas de dicts) y devuelven el payload,
para poder testearlas sin base (skill ecc-python-testing).

Mapeo de dominio (Polaris catering -> Furlong bateas): ingrediente = insumo,
receta = BOM de la batea, comensales = unidades, comedor = taller.
"""

from typing import Iterable, Optional

from services.comparativa import precio_unitario_normalizado


def ppm_ponderado(pares) -> Optional[float]:
    """Precio promedio ponderado por cantidad.

    pares: iterable de (cantidad, precio). PPM = sum(cant*precio)/sum(cant).
    Devuelve None si no hay cantidad.
    """
    num = 0.0
    den = 0.0
    for cantidad, precio in pares:
        c = float(cantidad or 0)
        p = float(precio or 0)
        num += c * p
        den += c
    if den <= 0:
        return None
    return num / den


def cumplimiento_pct(logrado: Optional[float],
                     objetivo: Optional[float]) -> Optional[float]:
    """Porcentaje de cumplimiento: logrado / objetivo * 100. None si no hay objetivo."""
    if not objetivo:
        return None
    try:
        return float(logrado or 0) / float(objetivo) * 100.0
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def consolidado(ofertas, coef_por_articulo=None) -> list:
    """Resultado adjudicado por insumo: una fila por (insumo, proveedor) con
    cantidad, precio, precio unitario normalizado e importe.

    ofertas: lista de dicts con articulo_id, codigo, articulo_nombre, categoria,
    proveedor_id, proveedor_nombre, cantidad, precio_unitario.
    coef_por_articulo: dict articulo_id -> coeficiente de conversión.
    Solo toma ofertas con cantidad > 0.
    """
    coef_por_articulo = coef_por_articulo or {}
    filas = []
    for o in ofertas:
        cantidad = float(o.get('cantidad') or 0)
        if cantidad <= 0:
            continue
        precio = o.get('precio_unitario')
        coef = coef_por_articulo.get(o.get('articulo_id'))
        importe = cantidad * float(precio or 0)
        filas.append({
            'articulo_id': o.get('articulo_id'),
            'codigo': o.get('codigo'),
            'articulo_nombre': o.get('articulo_nombre'),
            'categoria': o.get('categoria'),
            'proveedor_id': o.get('proveedor_id'),
            'proveedor_nombre': o.get('proveedor_nombre'),
            'cantidad': cantidad,
            'precio': precio,
            'precio_unitario': precio_unitario_normalizado(precio, coef),
            'importe': round(importe, 2),
        })
    filas.sort(key=lambda f: (f.get('categoria') or '', f.get('articulo_nombre') or ''))
    return filas


def distribucion(ofertas) -> list:
    """Monto adjudicado por proveedor, de mayor a menor (para el gráfico de barras)."""
    por_prov = {}
    for o in ofertas:
        cantidad = float(o.get('cantidad') or 0)
        if cantidad <= 0:
            continue
        pid = o.get('proveedor_id')
        monto = cantidad * float(o.get('precio_unitario') or 0)
        if pid not in por_prov:
            por_prov[pid] = {
                'proveedor_id': pid,
                'proveedor_nombre': o.get('proveedor_nombre'),
                'monto': 0.0,
            }
        por_prov[pid]['monto'] += monto
    filas = list(por_prov.values())
    for f in filas:
        f['monto'] = round(f['monto'], 2)
    filas.sort(key=lambda f: f['monto'], reverse=True)
    return filas


def dashboard_kpis(ocs) -> dict:
    """KPIs del dashboard a partir de las OC de la competencia.

    ocs: lista de dicts con estado y total. Emitidas = todas; pendientes =
    abiertas; aprobadas = no canceladas. Importes análogos.
    """
    emitidas = 0
    aprobadas = 0
    pendientes = 0
    importe_total = 0.0
    importe_aprobado = 0.0
    importe_pendiente = 0.0
    for oc in ocs:
        estado = (oc.get('estado') or '').lower()
        total = float(oc.get('total') or 0)
        if estado == 'cancelada':
            continue
        emitidas += 1
        importe_total += total
        if estado == 'abierta':
            pendientes += 1
            importe_pendiente += total
        else:  # cerrada / confirmada / recibida -> aprobada
            aprobadas += 1
            importe_aprobado += total
    return {
        'ordenes_emitidas': emitidas,
        'ordenes_aprobadas': aprobadas,
        'ordenes_pendientes': pendientes,
        'importe_total': round(importe_total, 2),
        'importe_aprobado': round(importe_aprobado, 2),
        'importe_pendiente': round(importe_pendiente, 2),
    }


def analisis(items, comprado_por_art, recibido_por_art,
             ppm_comprado_por_art=None, ppm_recibido_por_art=None) -> list:
    """Por insumo: necesidad / comprado / recibido + PPM + monto.

    items: lista de dicts con articulo_id, codigo, articulo_nombre, categoria, necesidad.
    comprado_por_art / recibido_por_art: dict articulo_id -> cantidad.
    ppm_*_por_art: dict articulo_id -> precio promedio ponderado.
    """
    ppm_comprado_por_art = ppm_comprado_por_art or {}
    ppm_recibido_por_art = ppm_recibido_por_art or {}
    filas = []
    for it in items:
        art = it.get('articulo_id')
        necesidad = float(it.get('necesidad') or 0)
        comprado = float(comprado_por_art.get(art, 0) or 0)
        recibido = float(recibido_por_art.get(art, 0) or 0)
        ppm_c = ppm_comprado_por_art.get(art)
        ppm_r = ppm_recibido_por_art.get(art)
        filas.append({
            'articulo_id': art,
            'codigo': it.get('codigo'),
            'articulo_nombre': it.get('articulo_nombre'),
            'categoria': it.get('categoria'),
            'necesidad': necesidad,
            'comprado': comprado,
            'recibido': recibido,
            'ppm_comprado': ppm_c,
            'ppm_recibido': ppm_r,
            'monto_comprado': round(comprado * float(ppm_c or 0), 2) if ppm_c else None,
            'monto_recibido': round(recibido * float(ppm_r or 0), 2) if ppm_r else None,
        })
    return filas


def ejecucion(items, comprado_por_art) -> list:
    """Por insumo: requerido vs comprado + cumplimiento %.

    (Sin historial de cambios de requerido, 'cambios' = 0 y requerido al competir
    = total requerido; cuando exista ese historial se completa.)
    """
    filas = []
    for it in items:
        art = it.get('articulo_id')
        requerido = float(it.get('necesidad') or 0)
        comprado = float(comprado_por_art.get(art, 0) or 0)
        filas.append({
            'articulo_id': art,
            'codigo': it.get('codigo'),
            'articulo_nombre': it.get('articulo_nombre'),
            'categoria': it.get('categoria'),
            'requerido_al_competir': requerido,
            'cambios': 0,
            'total_requerido': requerido,
            'compra_realizada': comprado,
            'cumplimiento_pct': cumplimiento_pct(comprado, requerido),
        })
    return filas


def control_entregas(ocs_por_prov) -> list:
    """Por proveedor: nº de operaciones (OC), importe y % de entrega cumplida.

    ocs_por_prov: lista de dicts con proveedor_id, proveedor_nombre, operaciones,
    importe, importe_recibido. El indicador = recibido / importe * 100.
    """
    filas = []
    for p in ocs_por_prov:
        importe = float(p.get('importe') or 0)
        recibido = float(p.get('importe_recibido') or 0)
        filas.append({
            'proveedor_id': p.get('proveedor_id'),
            'proveedor_nombre': p.get('proveedor_nombre'),
            'operaciones': p.get('operaciones') or 0,
            'importe': round(importe, 2),
            'indicador_pct': cumplimiento_pct(recibido, importe),
        })
    filas.sort(key=lambda f: (f.get('proveedor_nombre') or ''))
    return filas
