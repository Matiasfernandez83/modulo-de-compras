from flask import Blueprint, request, jsonify
from middleware.session_auth import login_required, get_current_user_id, require_permission
import sqlite3
from routes.audit import registrar_auditoria
from services.notification_service import crear_notificacion

competencia_bp = Blueprint('competencia', __name__)

import os

from database.connection import get_db
from services.comparativa import (
    precio_unitario_normalizado, variacion_cs, clasificar_semaforo,
    participacion, referencia_precio,
)
from services.comparativa_vistas import (
    ppm_ponderado, consolidado as armar_consolidado, distribucion as armar_distribucion,
    dashboard_kpis, analisis as armar_analisis, ejecucion as armar_ejecucion,
    control_entregas as armar_control_entregas,
)

@competencia_bp.route('', methods=['GET'])
@login_required
def get_competencias():
    """Obtener todas las competencias"""
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT id, nombre, origen, fecha_inicio_periodo, fecha_fin_periodo,
               estado, fecha_creacion
        FROM competencias
        ORDER BY fecha_creacion DESC
    """)
    
    competencias = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return jsonify(competencias), 200

@competencia_bp.route('/<int:id>', methods=['GET'])
@login_required
def get_competencia(id):
    """Obtener una competencia completa"""
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT * FROM competencias WHERE id = ?
    """, (id,))
    
    competencia = cursor.fetchone()
    
    if not competencia:
        conn.close()
        return jsonify({'error': 'Competencia no encontrada'}), 404
    
    competencia_dict = dict(competencia)
    
    # Obtener proveedores participantes
    cursor.execute("""
        SELECT cp.id, cp.proveedor_id, cp.seleccionado,
               p.nombre, p.forma_pago, p.plazo_pago, p.tiempo_entrega
        FROM competencia_proveedores cp
        JOIN proveedores p ON cp.proveedor_id = p.id
        WHERE cp.competencia_id = ?
    """, (id,))
    
    competencia_dict['proveedores'] = [dict(row) for row in cursor.fetchall()]
    
    # Obtener items
    cursor.execute("""
        SELECT ci.*, a.codigo_interno, a.nombre as articulo_nombre,
               c.nombre as categoria_nombre
        FROM competencia_items ci
        JOIN articulos a ON ci.articulo_id = a.id
        LEFT JOIN categorias c ON a.categoria_id = c.id
        WHERE ci.competencia_id = ?
        ORDER BY c.nombre, a.nombre
    """, (id,))
    
    items = [dict(row) for row in cursor.fetchall()]
    
    # Agrupar por categoría
    categorias = {}
    for item in items:
        cat_nombre = item['categoria_nombre'] or 'Sin Categoría'
        if cat_nombre not in categorias:
            categorias[cat_nombre] = []
        categorias[cat_nombre].append(item)
    
    competencia_dict['items_por_categoria'] = categorias
    
    conn.close()
    
    return jsonify(competencia_dict), 200

@competencia_bp.route('', methods=['POST'])
@require_permission('competencia', 'crear')
def create_competencia():
    """Crear una nueva competencia"""
    data = request.get_json()
    current_user_id = get_current_user_id()
    
    if not data.get('nombre'):
        return jsonify({'error': 'El nombre es requerido'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("""
        INSERT INTO competencias
        (nombre, planificacion_id, origen, fecha_inicio_periodo, fecha_fin_periodo,
         fecha_precios_desde, deposito_entrega_id, tipo_entrega, usuario_creacion_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        data.get('nombre'),
        data.get('planificacion_id'),
        data.get('origen'),
        data.get('fecha_inicio_periodo'),
        data.get('fecha_fin_periodo'),
        data.get('fecha_precios_desde'),
        data.get('deposito_entrega_id'),
        data.get('tipo_entrega'),
        current_user_id
    ))
    
    competencia_id = cursor.lastrowid
    
    # Agregar proveedores
    if 'proveedores' in data:
        for prov_id in data['proveedores']:
            cursor.execute("""
                INSERT INTO competencia_proveedores (competencia_id, proveedor_id)
                VALUES (?, ?)
            """, (competencia_id, prov_id))
    
    conn.commit()
    conn.close()
    
    # Registrar auditoría
    registrar_auditoria(
        usuario_id=current_user_id,
        tabla='competencias',
        registro_id=competencia_id,
        accion='crear',
        datos_nuevos={
            'nombre': data.get('nombre'),
            'origen': data.get('origen'),
            'fecha_inicio_periodo': data.get('fecha_inicio_periodo'),
            'fecha_fin_periodo': data.get('fecha_fin_periodo')
        }
    )
    
    return jsonify({'id': competencia_id, 'message': 'Competencia creada exitosamente'}), 201

@competencia_bp.route('/<int:id>/matriz', methods=['GET'])
@login_required
def get_matriz_comparacion(id):
    """Matriz de comparación: cada insumo × cada proveedor con su precio.

    Para cada ítem de la competencia busca el precio de cada proveedor
    participante (último precio vigente de sus listas) y marca el más barato.
    Es la vista de comparativa propiamente dicha.
    """
    conn = get_db()
    cursor = conn.cursor()

    comp = cursor.execute("SELECT id, nombre FROM competencias WHERE id = ?", (id,)).fetchone()
    if not comp:
        conn.close()
        return jsonify({'error': 'Competencia no encontrada'}), 404

    proveedores = [dict(row) for row in cursor.execute("""
        SELECT cp.proveedor_id, p.nombre, p.forma_pago, p.plazo_pago, p.tiempo_entrega
        FROM competencia_proveedores cp
        JOIN proveedores p ON cp.proveedor_id = p.id
        WHERE cp.competencia_id = ?
        ORDER BY p.nombre
    """, (id,)).fetchall()]

    items_raw = cursor.execute("""
        SELECT ci.articulo_id, ci.cantidad_necesaria, ci.necesidad,
               ci.stock_disponible, ci.compra_sugerida, ci.coeficiente_conversion,
               a.codigo_interno, a.nombre, a.unidad_medida, s.nombre as categoria
        FROM competencia_items ci
        JOIN articulos a ON ci.articulo_id = a.id
        LEFT JOIN subcategorias s ON a.subcategoria_id = s.id
        WHERE ci.competencia_id = ?
        ORDER BY s.nombre, a.nombre
    """, (id,)).fetchall()

    # Precio de cada artículo por cada proveedor participante (último precio vigente),
    # junto con su coeficiente de conversión (indice_precio) y presentación.
    precios = {}  # (articulo_id, proveedor_id) -> {'precio', 'coef', 'presentacion'}
    if proveedores and items_raw:
        art_ids = [it['articulo_id'] for it in items_raw]
        prov_ids = [p['proveedor_id'] for p in proveedores]
        art_ph = ','.join('?' * len(art_ids))
        prov_ph = ','.join('?' * len(prov_ids))
        for row in cursor.execute(f"""
            SELECT lpi.articulo_id, lp.proveedor_id,
                   lpi.precio_neto, lpi.indice_precio, lpi.presentacion, lp.fecha_vigencia
            FROM lista_precios_items lpi
            JOIN listas_precios lp ON lpi.lista_precio_id = lp.id AND lp.activo = 1
            WHERE lpi.articulo_id IN ({art_ph}) AND lp.proveedor_id IN ({prov_ph})
              AND lpi.precio_neto IS NOT NULL
            ORDER BY lp.fecha_vigencia ASC
        """, (*art_ids, *prov_ids)).fetchall():
            # ASC + sobreescritura deja el precio de la lista más reciente
            precios[(row['articulo_id'], row['proveedor_id'])] = {
                'precio': row['precio_neto'],
                'coef': row['indice_precio'],
                'presentacion': row['presentacion'],
            }

    # Última compra por artículo (referencia para el semáforo): el precio unitario
    # más reciente en OC/facturas ya emitidas.
    ultima_compra = {}  # articulo_id -> precio_unitario
    if items_raw:
        art_ids = [it['articulo_id'] for it in items_raw]
        art_ph = ','.join('?' * len(art_ids))
        for row in cursor.execute(f"""
            SELECT ci.articulo_id, ci.precio_unitario
            FROM comprobante_items ci
            JOIN comprobantes c ON ci.comprobante_id = c.id
            WHERE ci.articulo_id IN ({art_ph})
              AND c.tipo IN ('orden_compra', 'factura')
              AND ci.precio_unitario IS NOT NULL
            ORDER BY c.fecha_emision ASC, c.id ASC
        """, art_ids).fetchall():
            ultima_compra[row['articulo_id']] = row['precio_unitario']

    # Cantidades y precios ya cargados en la comparativa (ofertas guardadas)
    ofertas = {}  # (articulo_id, proveedor_id) -> {cantidad, precio_unitario}
    for row in cursor.execute("""
        SELECT articulo_id, proveedor_id, cantidad, precio_unitario
        FROM competencia_ofertas WHERE competencia_id = ?
    """, (id,)).fetchall():
        ofertas[(row['articulo_id'], row['proveedor_id'])] = {
            'cantidad': row['cantidad'], 'precio_unitario': row['precio_unitario']
        }

    items = []
    for it in items_raw:
        fila = dict(it)
        art_id = it['articulo_id']
        necesidad = it['cantidad_necesaria']
        coef_item = it['coeficiente_conversion']
        celdas = {}
        norm_por_pid = {}       # pid -> precio normalizado
        asignado = 0.0
        for p in proveedores:
            pid = p['proveedor_id']
            oferta = ofertas.get((art_id, pid))
            info = precios.get((art_id, pid)) or {}
            # El precio guardado en la oferta manda; si no hay, el de la lista
            precio = (oferta['precio_unitario'] if oferta and oferta['precio_unitario'] is not None
                      else info.get('precio'))
            # Coeficiente de conversión: el de la presentación del proveedor; si no,
            # el del ítem de la competencia; si no, 1 (sin conversión).
            coef = info.get('coef') or coef_item
            precio_norm = precio_unitario_normalizado(precio, coef)
            cantidad = oferta['cantidad'] if oferta else 0
            asignado += float(cantidad or 0)
            celdas[pid] = {
                'precio': precio,
                'cantidad': cantidad,
                'precio_unitario': precio_norm,
                'presentacion': info.get('presentacion'),
                'participacion': participacion(cantidad, necesidad),
            }
            if precio_norm is not None:
                norm_por_pid[pid] = precio_norm
        # Referencia y semáforo por celda (CS%)
        referencia = referencia_precio(norm_por_pid.values(), ultima_compra.get(art_id))
        for pid, cel in celdas.items():
            cs = variacion_cs(cel['precio_unitario'], referencia)
            cel['cs_pct'] = cs
            cel['semaforo'] = clasificar_semaforo(cs)
        # El más barato se decide por PRECIO UNITARIO normalizado (no por el
        # precio de la presentación), como en Polaris.
        mejor = min(norm_por_pid.items(), key=lambda x: x[1])[0] if norm_por_pid else None
        fila['celdas'] = celdas
        fila['mejor_proveedor_id'] = mejor
        fila['asignado'] = asignado
        fila['precio_referencia'] = referencia
        items.append(fila)

    conn.close()
    hay_precios = any(any(c['precio'] is not None for c in it['celdas'].values()) for it in items)
    return jsonify({
        'competencia': dict(comp),
        'proveedores': proveedores,
        'items': items,
        'sin_precios': not hay_precios
    }), 200


@competencia_bp.route('/<int:id>/matriz', methods=['PUT'])
@require_permission('competencia', 'editar')
def guardar_matriz(id):
    """Guardar la matriz editada: cantidad requerida por insumo y
    cantidad/precio asignados a cada proveedor.
    """
    data = request.get_json() or {}
    conn = get_db()
    cursor = conn.cursor()

    if not cursor.execute("SELECT 1 FROM competencias WHERE id = ?", (id,)).fetchone():
        conn.close()
        return jsonify({'error': 'Competencia no encontrada'}), 404

    # Actualizar cantidades requeridas de los ítems
    for it in data.get('items', []):
        if it.get('articulo_id') is not None and it.get('cantidad_necesaria') is not None:
            cursor.execute("""
                UPDATE competencia_items SET cantidad_necesaria = ?
                WHERE competencia_id = ? AND articulo_id = ?
            """, (it['cantidad_necesaria'], id, it['articulo_id']))

    # Upsert de ofertas (cantidad y precio por proveedor)
    for of in data.get('ofertas', []):
        art = of.get('articulo_id')
        prov = of.get('proveedor_id')
        if art is None or prov is None:
            continue
        cantidad = of.get('cantidad') or 0
        precio = of.get('precio_unitario')
        cursor.execute("""
            INSERT INTO competencia_ofertas (competencia_id, articulo_id, proveedor_id, cantidad, precio_unitario)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(competencia_id, articulo_id, proveedor_id)
            DO UPDATE SET cantidad = excluded.cantidad, precio_unitario = excluded.precio_unitario
        """, (id, art, prov, cantidad, precio))

    conn.commit()
    conn.close()
    return jsonify({'message': 'Comparativa guardada'}), 200


@competencia_bp.route('/<int:id>/confirmar', methods=['PUT'])
@require_permission('competencia', 'editar')
def confirmar_competencia(id):
    """Confirmar una competencia"""
    current_user_id = get_current_user_id()
    conn = get_db()
    cursor = conn.cursor()
    
    # Obtener datos anteriores
    cursor.execute("SELECT nombre, estado FROM competencias WHERE id = ?", (id,))
    row = cursor.fetchone()
    datos_anteriores = dict(row) if row else {}
    
    cursor.execute("""
        UPDATE competencias SET estado = 'confirmada' WHERE id = ?
    """, (id,))
    
    conn.commit()
    conn.close()
    
    # Registrar auditoría
    registrar_auditoria(
        usuario_id=current_user_id,
        tabla='competencias',
        registro_id=id,
        accion='editar',
        datos_anteriores=datos_anteriores,
        datos_nuevos={'estado': 'confirmada'}
    )
    
    return jsonify({'message': 'Competencia confirmada exitosamente'}), 200


@competencia_bp.route('/<int:id>/generar-oc', methods=['POST'])
@require_permission('ordenes_compra', 'crear')
def generar_oc_competencia(id):
    """Generar órdenes de compra automáticas a partir de los mejores precios seleccionados en una competencia confirmada"""
    current_user_id = get_current_user_id()
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT id, nombre, estado, deposito_entrega_id FROM competencias WHERE id = ?", (id,))
    comp = cursor.fetchone()
    if not comp:
        conn.close()
        return jsonify({'error': 'Competencia no encontrada'}), 404

    if comp['estado'] != 'confirmada':
        conn.close()
        return jsonify({'error': 'La competencia debe estar en estado CONFIRMADA para generar las Órdenes de Compra'}), 400

    # Adjudicación: se toma de las ofertas cargadas en la matriz (una cantidad y
    # un precio por proveedor). Esto soporta compra COMPARTIDA (un mismo insumo
    # repartido entre varios proveedores), como en Polaris.
    por_proveedor = {}
    for row in cursor.execute("""
        SELECT co.proveedor_id, co.articulo_id, co.cantidad, co.precio_unitario,
               a.codigo_interno, a.nombre as articulo_nombre
        FROM competencia_ofertas co
        JOIN articulos a ON co.articulo_id = a.id
        WHERE co.competencia_id = ? AND co.cantidad > 0 AND co.precio_unitario IS NOT NULL
    """, (id,)).fetchall():
        por_proveedor.setdefault(row['proveedor_id'], []).append({
            'articulo_id': row['articulo_id'],
            'codigo_interno': row['codigo_interno'],
            'articulo_nombre': row['articulo_nombre'],
            'cantidad': row['cantidad'],
            'precio': row['precio_unitario'],
        })

    # Fallback: compatibilidad con el método anterior (proveedor_seleccionado_id)
    if not por_proveedor:
        for item in cursor.execute("""
            SELECT ci.articulo_id, ci.cantidad_necesaria, ci.compra_sugerida,
                   ci.proveedor_seleccionado_id, ci.precio_seleccionado,
                   a.codigo_interno, a.nombre as articulo_nombre
            FROM competencia_items ci
            JOIN articulos a ON ci.articulo_id = a.id
            WHERE ci.competencia_id = ? AND ci.proveedor_seleccionado_id IS NOT NULL
        """, (id,)).fetchall():
            cant = item['compra_sugerida'] if item['compra_sugerida'] is not None else item['cantidad_necesaria']
            por_proveedor.setdefault(item['proveedor_seleccionado_id'], []).append({
                'articulo_id': item['articulo_id'],
                'codigo_interno': item['codigo_interno'],
                'articulo_nombre': item['articulo_nombre'],
                'cantidad': cant,
                'precio': item['precio_seleccionado'],
            })

    if not por_proveedor:
        conn.close()
        return jsonify({'error': 'No hay insumos adjudicados (con cantidad y precio por proveedor) en esta competencia'}), 400

    from datetime import date
    today_str = date.today().isoformat()
    ordenes_creadas = []

    for prov_id, prov_items in por_proveedor.items():
        # Forma de pago del proveedor (va en la cabecera de la OC, estilo Polaris)
        prov_row = cursor.execute(
            "SELECT nombre, forma_pago FROM proveedores WHERE id = ?", (prov_id,)
        ).fetchone()
        prov_nombre = prov_row['nombre'] if prov_row else 'Proveedor'
        forma_pago = prov_row['forma_pago'] if prov_row else None

        # Totales (neto con descuentos ya aplicados en el precio) + IVA 21%
        subtotal = 0.0
        for item in prov_items:
            subtotal += float(item['cantidad'] or 0) * float(item['precio'] or 0)

        iva = subtotal * 0.21
        total = subtotal + iva

        # Generar número de OC
        cursor.execute("SELECT COUNT(*) as c FROM comprobantes WHERE tipo = 'orden_compra'")
        count = cursor.fetchone()['c'] + 1
        numero_oc = f'OC-{count:04d}'

        observaciones = f'Generada desde la Comparativa "{comp["nombre"]}" (#{id}).'

        cursor.execute("""
            INSERT INTO comprobantes
            (tipo, numero, fecha_emision, proveedor_id, deposito_id, competencia_id,
             subtotal, iva, total, estado, forma_pago, observaciones, usuario_creacion_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            'orden_compra',
            numero_oc,
            today_str,
            prov_id,
            comp['deposito_entrega_id'],
            id,
            subtotal,
            iva,
            total,
            'abierta',
            forma_pago,
            observaciones,
            current_user_id
        ))
        oc_id = cursor.lastrowid

        for item in prov_items:
            cant = float(item['cantidad'] or 0)
            precio = float(item['precio'] or 0)
            cursor.execute("""
                INSERT INTO comprobante_items
                (comprobante_id, articulo_id, cantidad, precio_unitario, subtotal)
                VALUES (?, ?, ?, ?, ?)
            """, (oc_id, item['articulo_id'], cant, precio, cant * precio))

        ordenes_creadas.append({
            'id': oc_id,
            'numero': numero_oc,
            'proveedor_id': prov_id,
            'proveedor_nombre': prov_nombre,
            'total': total
        })

    cursor.execute("SELECT id FROM usuarios WHERE activo = 1")
    todos_usuarios = [row['id'] for row in cursor.fetchall()]

    conn.commit()
    conn.close()

    for oc in ordenes_creadas:
        registrar_auditoria(
            usuario_id=current_user_id,
            tabla='comprobantes',
            registro_id=oc['id'],
            accion='crear',
            datos_nuevos={
                'numero': oc['numero'],
                'proveedor_nombre': oc['proveedor_nombre'],
                'origen': f'Competencia #{id}',
                'total': oc['total']
            }
        )
        for uid in todos_usuarios:
            crear_notificacion(
                usuario_id=uid,
                tipo='info',
                titulo=f'OC Generada Automáticamente: {oc["numero"]}',
                mensaje=f'Se generó automáticamente la orden {oc["numero"]} para {oc["proveedor_nombre"]} desde la Comparativa {comp["nombre"]}.'
            )

    return jsonify({
        'message': f'Se generaron exitosamente {len(ordenes_creadas)} Orden(es) de Compra',
        'ordenes_creadas': ordenes_creadas
    }), 201



# ---------------------------------------------------------------------------
# Vistas de la Competencia estilo Polaris (solo lectura)
# ---------------------------------------------------------------------------

def _comp_existe(cursor, id):
    return cursor.execute("SELECT 1 FROM competencias WHERE id = ?", (id,)).fetchone() is not None


def _ofertas_adjudicadas(cursor, id):
    """Ofertas con cantidad adjudicada (cantidad > 0) de la competencia."""
    return [dict(r) for r in cursor.execute("""
        SELECT co.articulo_id, co.cantidad, co.precio_unitario,
               co.proveedor_id, p.nombre AS proveedor_nombre,
               a.codigo_interno AS codigo, a.nombre AS articulo_nombre,
               s.nombre AS categoria
        FROM competencia_ofertas co
        JOIN proveedores p ON co.proveedor_id = p.id
        JOIN articulos a ON co.articulo_id = a.id
        LEFT JOIN subcategorias s ON a.subcategoria_id = s.id
        WHERE co.competencia_id = ? AND co.cantidad > 0
    """, (id,)).fetchall()]


def _coef_por_articulo(cursor, id):
    coef = {}
    for r in cursor.execute("""
        SELECT articulo_id, coeficiente_conversion
        FROM competencia_items WHERE competencia_id = ?
    """, (id,)).fetchall():
        coef[r['articulo_id']] = r['coeficiente_conversion']
    return coef


def _items_necesidad(cursor, id):
    return [dict(r) for r in cursor.execute("""
        SELECT ci.articulo_id, ci.necesidad, ci.cantidad_necesaria,
               a.codigo_interno AS codigo, a.nombre AS articulo_nombre,
               s.nombre AS categoria
        FROM competencia_items ci
        JOIN articulos a ON ci.articulo_id = a.id
        LEFT JOIN subcategorias s ON a.subcategoria_id = s.id
        WHERE ci.competencia_id = ?
        ORDER BY s.nombre, a.nombre
    """, (id,)).fetchall()]


def _ocs_competencia(cursor, id):
    return [dict(r) for r in cursor.execute("""
        SELECT c.id, c.estado, c.total, c.proveedor_id, p.nombre AS proveedor_nombre
        FROM comprobantes c
        LEFT JOIN proveedores p ON c.proveedor_id = p.id
        WHERE c.tipo = 'orden_compra' AND c.competencia_id = ?
    """, (id,)).fetchall()]


def _recibido_por_articulo(cursor, id):
    """Cantidad recibida por artículo: partes de recepción vinculados a las OC
    de la competencia (en cualquier sentido de la relación)."""
    rec = {}
    for r in cursor.execute("""
        SELECT ci.articulo_id, SUM(ci.cantidad) AS recibido
        FROM comprobantes oc
        JOIN comprobantes_relaciones rel
             ON (rel.comprobante_origen_id = oc.id OR rel.comprobante_destino_id = oc.id)
        JOIN comprobantes pr
             ON pr.id = (CASE WHEN rel.comprobante_origen_id = oc.id
                              THEN rel.comprobante_destino_id
                              ELSE rel.comprobante_origen_id END)
            AND pr.tipo = 'parte_recepcion'
        JOIN comprobante_items ci ON ci.comprobante_id = pr.id
        WHERE oc.tipo = 'orden_compra' AND oc.competencia_id = ?
        GROUP BY ci.articulo_id
    """, (id,)).fetchall():
        rec[r['articulo_id']] = r['recibido']
    return rec


@competencia_bp.route('/<int:id>/consolidado', methods=['GET'])
@login_required
def vista_consolidado(id):
    conn = get_db(); cursor = conn.cursor()
    if not _comp_existe(cursor, id):
        conn.close(); return jsonify({'error': 'Competencia no encontrada'}), 404
    ofertas = _ofertas_adjudicadas(cursor, id)
    coef = _coef_por_articulo(cursor, id)
    conn.close()
    filas = armar_consolidado(ofertas, coef)
    total = round(sum(f['importe'] for f in filas), 2)
    return jsonify({'items': filas, 'total': total}), 200


@competencia_bp.route('/<int:id>/distribucion', methods=['GET'])
@login_required
def vista_distribucion(id):
    conn = get_db(); cursor = conn.cursor()
    if not _comp_existe(cursor, id):
        conn.close(); return jsonify({'error': 'Competencia no encontrada'}), 404
    ofertas = _ofertas_adjudicadas(cursor, id)
    conn.close()
    return jsonify({'proveedores': armar_distribucion(ofertas)}), 200


@competencia_bp.route('/<int:id>/dashboard', methods=['GET'])
@login_required
def vista_dashboard(id):
    conn = get_db(); cursor = conn.cursor()
    if not _comp_existe(cursor, id):
        conn.close(); return jsonify({'error': 'Competencia no encontrada'}), 404
    ocs = _ocs_competencia(cursor, id)
    # Aprobado / pendiente por proveedor (para los gráficos)
    por_prov = {}
    for oc in ocs:
        pid = oc['proveedor_id']
        estado = (oc['estado'] or '').lower()
        if estado == 'cancelada':
            continue
        d = por_prov.setdefault(pid, {'proveedor_id': pid, 'proveedor_nombre': oc['proveedor_nombre'],
                                      'aprobado': 0.0, 'pendiente': 0.0})
        total = float(oc['total'] or 0)
        if estado == 'abierta':
            d['pendiente'] += total
        else:
            d['aprobado'] += total
    conn.close()
    payload = dashboard_kpis(ocs)
    payload['por_proveedor'] = sorted(por_prov.values(),
                                      key=lambda x: (x['aprobado'] + x['pendiente']), reverse=True)
    return jsonify(payload), 200


@competencia_bp.route('/<int:id>/analisis', methods=['GET'])
@login_required
def vista_analisis(id):
    conn = get_db(); cursor = conn.cursor()
    if not _comp_existe(cursor, id):
        conn.close(); return jsonify({'error': 'Competencia no encontrada'}), 404
    items = _items_necesidad(cursor, id)
    ofertas = _ofertas_adjudicadas(cursor, id)
    recibido = _recibido_por_articulo(cursor, id)
    conn.close()
    comprado_por_art = {}
    ppm_pairs = {}
    for o in ofertas:
        art = o['articulo_id']
        comprado_por_art[art] = comprado_por_art.get(art, 0) + float(o['cantidad'] or 0)
        ppm_pairs.setdefault(art, []).append((o['cantidad'], o['precio_unitario']))
    ppm_comprado = {art: ppm_ponderado(pares) for art, pares in ppm_pairs.items()}
    filas = armar_analisis(items, comprado_por_art, recibido, ppm_comprado, ppm_comprado)
    return jsonify({'items': filas}), 200


@competencia_bp.route('/<int:id>/ejecucion', methods=['GET'])
@login_required
def vista_ejecucion(id):
    conn = get_db(); cursor = conn.cursor()
    if not _comp_existe(cursor, id):
        conn.close(); return jsonify({'error': 'Competencia no encontrada'}), 404
    items = _items_necesidad(cursor, id)
    ofertas = _ofertas_adjudicadas(cursor, id)
    conn.close()
    comprado_por_art = {}
    for o in ofertas:
        art = o['articulo_id']
        comprado_por_art[art] = comprado_por_art.get(art, 0) + float(o['cantidad'] or 0)
    return jsonify({'items': armar_ejecucion(items, comprado_por_art)}), 200


@competencia_bp.route('/<int:id>/control-entregas', methods=['GET'])
@login_required
def vista_control_entregas(id):
    conn = get_db(); cursor = conn.cursor()
    if not _comp_existe(cursor, id):
        conn.close(); return jsonify({'error': 'Competencia no encontrada'}), 404
    ocs = _ocs_competencia(cursor, id)
    # Importe recibido por OC (suma de los partes de recepción vinculados)
    recibido_por_oc = {}
    for r in cursor.execute("""
        SELECT oc.id AS oc_id, SUM(ci.cantidad * COALESCE(ci.precio_unitario, 0)) AS recibido
        FROM comprobantes oc
        JOIN comprobantes_relaciones rel
             ON (rel.comprobante_origen_id = oc.id OR rel.comprobante_destino_id = oc.id)
        JOIN comprobantes pr
             ON pr.id = (CASE WHEN rel.comprobante_origen_id = oc.id
                              THEN rel.comprobante_destino_id
                              ELSE rel.comprobante_origen_id END)
            AND pr.tipo = 'parte_recepcion'
        JOIN comprobante_items ci ON ci.comprobante_id = pr.id
        WHERE oc.tipo = 'orden_compra' AND oc.competencia_id = ?
        GROUP BY oc.id
    """, (id,)).fetchall():
        recibido_por_oc[r['oc_id']] = r['recibido']
    conn.close()
    por_prov = {}
    for oc in ocs:
        pid = oc['proveedor_id']
        d = por_prov.setdefault(pid, {'proveedor_id': pid, 'proveedor_nombre': oc['proveedor_nombre'],
                                      'operaciones': 0, 'importe': 0.0, 'importe_recibido': 0.0})
        d['operaciones'] += 1
        d['importe'] += float(oc['total'] or 0)
        d['importe_recibido'] += float(recibido_por_oc.get(oc['id'], 0) or 0)
    return jsonify({'proveedores': armar_control_entregas(list(por_prov.values()))}), 200


@competencia_bp.route('/<int:id>/origen-necesidad', methods=['GET'])
@login_required
def vista_origen_necesidad(id):
    """Origen de la necesidad: de qué planificación/requisición y taller sale cada insumo."""
    conn = get_db(); cursor = conn.cursor()
    comp = cursor.execute("""
        SELECT c.id, c.planificacion_id, c.taller, pl.nombre AS plan_nombre,
               pl.taller AS plan_taller
        FROM competencias c
        LEFT JOIN planificaciones pl ON c.planificacion_id = pl.id
        WHERE c.id = ?
    """, (id,)).fetchone()
    if not comp:
        conn.close(); return jsonify({'error': 'Competencia no encontrada'}), 404
    comp = dict(comp)
    taller = comp.get('taller') or comp.get('plan_taller')
    origen = f"PLAN #{comp['planificacion_id']}" if comp.get('planificacion_id') else 'Manual'
    filas = []
    for r in cursor.execute("""
        SELECT a.codigo_interno AS codigo, a.nombre AS articulo_nombre,
               s.nombre AS categoria, ci.necesidad,
               pi.fecha_necesidad
        FROM competencia_items ci
        JOIN articulos a ON ci.articulo_id = a.id
        LEFT JOIN subcategorias s ON a.subcategoria_id = s.id
        LEFT JOIN planificacion_items pi
               ON pi.planificacion_id = ? AND pi.articulo_id = ci.articulo_id
        WHERE ci.competencia_id = ?
        ORDER BY s.nombre, a.nombre
    """, (comp.get('planificacion_id'), id)).fetchall():
        r = dict(r)
        filas.append({
            'codigo': r['codigo'],
            'articulo_nombre': r['articulo_nombre'],
            'categoria': r['categoria'],
            'concepto': taller or '-',
            'fecha': r['fecha_necesidad'],
            'cantidad': r['necesidad'],
            'origen': origen,
        })
    conn.close()
    return jsonify({'taller': taller, 'origen': origen, 'items': filas}), 200
