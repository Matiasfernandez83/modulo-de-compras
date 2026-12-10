from flask import Blueprint, request, jsonify
from middleware.session_auth import login_required, get_current_user_id, require_permission
import sqlite3
from routes.audit import registrar_auditoria
from services.notification_service import crear_notificacion

ordenes_compra_bp = Blueprint('ordenes_compra', __name__)

import os

from database.connection import get_db

@ordenes_compra_bp.route('', methods=['GET'])
@login_required
def get_ordenes_compra():
    """Obtener todas las órdenes de compra"""
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT c.id, c.numero, c.fecha_emision, c.fecha_entrega_estimada,
               c.estado, c.total, p.nombre as proveedor_nombre,
               d.nombre as deposito_nombre
        FROM comprobantes c
        JOIN proveedores p ON c.proveedor_id = p.id
        LEFT JOIN depositos d ON c.deposito_id = d.id
        WHERE c.tipo = 'orden_compra'
        ORDER BY c.fecha_emision DESC
    """)
    
    ordenes = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return jsonify(ordenes), 200

@ordenes_compra_bp.route('/<int:id>', methods=['GET'])
@login_required
def get_orden_compra(id):
    """Obtener una orden de compra completa"""
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT c.*, p.nombre as proveedor_nombre, p.forma_pago, p.plazo_pago, p.tiempo_entrega,
               d.nombre as deposito_nombre
        FROM comprobantes c
        JOIN proveedores p ON c.proveedor_id = p.id
        LEFT JOIN depositos d ON c.deposito_id = d.id
        WHERE c.id = ? AND c.tipo = 'orden_compra'
    """, (id,))
    
    orden = cursor.fetchone()
    
    if not orden:
        conn.close()
        return jsonify({'error': 'Orden de compra no encontrada'}), 404
    
    orden_dict = dict(orden)

    # Depósito con dirección (cabecera estilo Polaris)
    if orden_dict.get('deposito_id'):
        dep = cursor.execute("SELECT nombre, direccion FROM depositos WHERE id = ?",
                             (orden_dict['deposito_id'],)).fetchone()
        if dep:
            orden_dict['deposito_direccion'] = dep['direccion']

    # Lista de precios usada (trazabilidad)
    if orden_dict.get('lista_precios_id'):
        lp = cursor.execute(
            "SELECT nombre, fecha_vigencia FROM listas_precios WHERE id = ?",
            (orden_dict['lista_precios_id'],)).fetchone()
        if lp:
            orden_dict['lista_precios'] = dict(lp)

    # Competencia asociada
    if orden_dict.get('competencia_id'):
        comp = cursor.execute(
            "SELECT id, nombre FROM competencias WHERE id = ?",
            (orden_dict['competencia_id'],)).fetchone()
        if comp:
            orden_dict['competencia'] = dict(comp)

    # Items con código externo del proveedor, IVA y total de renglón
    cursor.execute("""
        SELECT ci.*, a.codigo_interno, a.nombre as articulo_nombre,
               a.unidad_medida,
               (SELECT codigo_proveedor FROM mapeo_codigos_proveedor m
                 WHERE m.articulo_id = ci.articulo_id AND m.proveedor_id = ?
                 LIMIT 1) as codigo_externo
        FROM comprobante_items ci
        JOIN articulos a ON ci.articulo_id = a.id
        WHERE ci.comprobante_id = ?
    """, (orden_dict.get('proveedor_id'), id))
    items = [dict(row) for row in cursor.fetchall()]
    for it in items:
        precio = float(it.get('precio_unitario') or 0)
        cant = float(it.get('cantidad') or 0)
        desc = float(it.get('descuento_porcentaje') or 0) / 100.0
        it['total_renglon'] = round(precio * cant * (1 - desc), 2)
    orden_dict['items'] = items

    # Totales estilo Polaris
    from services.oc_fidelidad import calcular_totales
    orden_dict['totales'] = calcular_totales(items)

    # Comprobantes asociados (ambos sentidos)
    cursor.execute("""
        SELECT cr.tipo_relacion, c2.id, c2.tipo, c2.numero, c2.fecha_emision
        FROM comprobantes_relaciones cr
        JOIN comprobantes c2 ON cr.comprobante_destino_id = c2.id
        WHERE cr.comprobante_origen_id = ?
        UNION
        SELECT cr.tipo_relacion, c1.id, c1.tipo, c1.numero, c1.fecha_emision
        FROM comprobantes_relaciones cr
        JOIN comprobantes c1 ON cr.comprobante_origen_id = c1.id
        WHERE cr.comprobante_destino_id = ?
    """, (id, id))
    orden_dict['comprobantes_relacionados'] = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return jsonify(orden_dict), 200


def _recibido_por_articulo(cursor, oc_id):
    """Cantidad recibida por artículo, sumando los partes de recepción vinculados a la OC."""
    cursor.execute("""
        SELECT ci.articulo_id, SUM(ci.cantidad) as recibido
        FROM comprobantes_relaciones cr
        JOIN comprobantes rec ON (rec.id = cr.comprobante_destino_id OR rec.id = cr.comprobante_origen_id)
        JOIN comprobante_items ci ON ci.comprobante_id = rec.id
        WHERE rec.tipo = 'parte_recepcion'
          AND (cr.comprobante_origen_id = ? OR cr.comprobante_destino_id = ?)
        GROUP BY ci.articulo_id
    """, (oc_id, oc_id))
    return {row['articulo_id']: row['recibido'] for row in cursor.fetchall()}


@ordenes_compra_bp.route('/<int:id>/pendientes', methods=['GET'])
@login_required
def get_pendientes_oc(id):
    """Pendientes por renglón: original / imputado / pendiente / estado / recepciones."""
    from services.oc_fidelidad import calcular_pendientes
    conn = get_db()
    cursor = conn.cursor()
    oc = cursor.execute("SELECT id FROM comprobantes WHERE id = ? AND tipo = 'orden_compra'", (id,)).fetchone()
    if not oc:
        conn.close()
        return jsonify({'error': 'Orden de compra no encontrada'}), 404

    cursor.execute("""
        SELECT ci.articulo_id, a.codigo_interno as codigo, a.nombre as item, ci.cantidad
        FROM comprobante_items ci JOIN articulos a ON ci.articulo_id = a.id
        WHERE ci.comprobante_id = ?
    """, (id,))
    oc_items = [dict(r) for r in cursor.fetchall()]
    recibido = _recibido_por_articulo(cursor, id)

    # Números de los partes de recepción vinculados
    cursor.execute("""
        SELECT DISTINCT rec.numero FROM comprobantes_relaciones cr
        JOIN comprobantes rec ON (rec.id = cr.comprobante_destino_id OR rec.id = cr.comprobante_origen_id)
        WHERE rec.tipo = 'parte_recepcion'
          AND (cr.comprobante_origen_id = ? OR cr.comprobante_destino_id = ?)
    """, (id, id))
    recepciones = [r['numero'] for r in cursor.fetchall()]
    conn.close()

    filas = calcular_pendientes(oc_items, recibido)
    for f in filas:
        f['comprobantes'] = recepciones if f['imputado'] > 0 else []
    return jsonify({'items': filas, 'recepciones': recepciones}), 200


@ordenes_compra_bp.route('/<int:id>/saldos-pagos', methods=['GET'])
@login_required
def get_saldos_pagos_oc(id):
    """Saldos y pagos: el comprobante y los pagos vinculados."""
    conn = get_db()
    cursor = conn.cursor()
    oc = cursor.execute("""
        SELECT id, numero, fecha_emision, total FROM comprobantes
        WHERE id = ? AND tipo = 'orden_compra'
    """, (id,)).fetchone()
    if not oc:
        conn.close()
        return jsonify({'error': 'Orden de compra no encontrada'}), 404

    filas = [{'fecha': oc['fecha_emision'], 'comprobante': f"Orden de compra {oc['numero']}",
              'monto': oc['total']}]
    # Pagos vinculados (comprobantes tipo 'pago' relacionados)
    cursor.execute("""
        SELECT p.fecha_emision, p.numero, p.total
        FROM comprobantes_relaciones cr
        JOIN comprobantes p ON (p.id = cr.comprobante_origen_id OR p.id = cr.comprobante_destino_id)
        WHERE p.tipo = 'pago'
          AND (cr.comprobante_origen_id = ? OR cr.comprobante_destino_id = ?)
    """, (id, id))
    for r in cursor.fetchall():
        filas.append({'fecha': r['fecha_emision'], 'comprobante': f"Pago {r['numero']}",
                      'monto': -(r['total'] or 0)})
    conn.close()
    saldo = round(sum(f['monto'] for f in filas), 2)
    return jsonify({'items': filas, 'saldo': saldo}), 200


@ordenes_compra_bp.route('/<int:id>/seguimiento', methods=['GET'])
@login_required
def get_seguimiento_oc(id):
    """Seguimiento completo: circuito de comprobantes vinculados a la OC."""
    from services.oc_fidelidad import construir_seguimiento
    conn = get_db()
    cursor = conn.cursor()
    oc = cursor.execute("SELECT id FROM comprobantes WHERE id = ? AND tipo = 'orden_compra'", (id,)).fetchone()
    if not oc:
        conn.close()
        return jsonify({'error': 'Orden de compra no encontrada'}), 404

    cursor.execute("SELECT id, tipo, numero, fecha_emision as fecha FROM comprobantes")
    nodos = {r['id']: dict(r) for r in cursor.fetchall()}
    cursor.execute("""
        SELECT comprobante_origen_id as origen, comprobante_destino_id as destino, tipo_relacion as tipo
        FROM comprobantes_relaciones
    """)
    relaciones = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return jsonify(construir_seguimiento(id, nodos, relaciones)), 200

@ordenes_compra_bp.route('', methods=['POST'])
@require_permission('ordenes_compra', 'crear')
def create_orden_compra():
    """Crear una nueva orden de compra"""
    data = request.get_json()
    current_user_id = get_current_user_id()
    
    if not data.get('proveedor_id') or not data.get('items'):
        return jsonify({'error': 'Proveedor e items son requeridos'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    # Calcular totales
    subtotal = sum(item['precio_unitario'] * item['cantidad'] for item in data['items'])
    iva = subtotal * 0.21
    total = subtotal + iva
    
    # Generar número de OC provisional antes del insert
    cursor.execute("SELECT COUNT(*) as c FROM comprobantes WHERE tipo = 'orden_compra'")
    count = cursor.fetchone()['c'] + 1
    numero_oc = data.get('numero', f'OC-{count:04d}')
    
    # Crear orden de compra
    cursor.execute("""
        INSERT INTO comprobantes
        (tipo, numero, fecha_emision, proveedor_id, deposito_id, competencia_id,
         subtotal, iva, total, estado, usuario_creacion_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        'orden_compra',
        numero_oc,
        data.get('fecha_emision'),
        data.get('proveedor_id'),
        data.get('deposito_id'),
        data.get('competencia_id'),
        subtotal,
        iva,
        total,
        'abierta',
        current_user_id
    ))
    
    oc_id = cursor.lastrowid
    
    # Agregar items
    for item in data['items']:
        cursor.execute("""
            INSERT INTO comprobante_items
            (comprobante_id, articulo_id, cantidad, precio_unitario, subtotal)
            VALUES (?, ?, ?, ?, ?)
        """, (
            oc_id,
            item['articulo_id'],
            item['cantidad'],
            item['precio_unitario'],
            item['precio_unitario'] * item['cantidad']
        ))
    
    # Obtener nombre del proveedor para los mensajes
    cursor.execute("SELECT nombre FROM proveedores WHERE id = ?", (data.get('proveedor_id'),))
    prov_row = cursor.fetchone()
    proveedor_nombre = prov_row['nombre'] if prov_row else 'Desconocido'
    
    # Obtener todos los usuarios para notificar
    cursor.execute("SELECT id FROM usuarios WHERE activo = 1")
    todos_usuarios = [row['id'] for row in cursor.fetchall()]
    
    conn.commit()
    conn.close()
    
    # Registrar auditoría
    registrar_auditoria(
        usuario_id=current_user_id,
        tabla='comprobantes',
        registro_id=oc_id,
        accion='crear',
        datos_nuevos={
            'numero': numero_oc,
            'proveedor_id': data.get('proveedor_id'),
            'proveedor_nombre': proveedor_nombre,
            'total': total,
            'cantidad_items': len(data['items'])
        }
    )
    
    # Notificar a todos los usuarios
    for uid in todos_usuarios:
        crear_notificacion(
            usuario_id=uid,
            tipo='info',
            titulo=f'Nueva Orden de Compra: {numero_oc}',
            mensaje=f'Se creó la orden {numero_oc} para el proveedor {proveedor_nombre} por un total de ${total:,.2f}.'
        )
    
    return jsonify({'id': oc_id, 'message': 'Orden de compra creada exitosamente'}), 201


@ordenes_compra_bp.route('/<int:id>/estado', methods=['PUT', 'PATCH'])
@login_required
def update_estado_orden_compra(id):
    """Cambiar el estado de una orden de compra (ej: abierta -> confirmada -> cerrada / cancelada)"""
    data = request.get_json() or {}
    nuevo_estado = data.get('estado')
    
    estados_validos = ('abierta', 'confirmada', 'cerrada', 'cancelada')
    if not nuevo_estado or nuevo_estado not in estados_validos:
        return jsonify({'error': f'Estado inválido. Estados permitidos: {", ".join(estados_validos)}'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, numero, estado, proveedor_id FROM comprobantes WHERE id = ? AND tipo = 'orden_compra'", (id,))
    orden = cursor.fetchone()
    if not orden:
        conn.close()
        return jsonify({'error': 'Orden de compra no encontrada'}), 404
    
    estado_anterior = orden['estado']
    cursor.execute("UPDATE comprobantes SET estado = ? WHERE id = ?", (nuevo_estado, id))
    
    current_user_id = get_current_user_id()
    cursor.execute("SELECT id FROM usuarios WHERE activo = 1")
    todos_usuarios = [row['id'] for row in cursor.fetchall()]
    
    conn.commit()
    conn.close()
    
    registrar_auditoria(
        usuario_id=current_user_id,
        tabla='comprobantes',
        registro_id=id,
        accion='actualizar_estado',
        datos_anteriores={'estado': estado_anterior},
        datos_nuevos={'estado': nuevo_estado}
    )
    
    for uid in todos_usuarios:
        crear_notificacion(
            usuario_id=uid,
            tipo='info',
            titulo=f'Orden {orden["numero"]}: Estado {nuevo_estado.upper()}',
            mensaje=f'La orden de compra {orden["numero"]} cambió de estado {estado_anterior} a {nuevo_estado}.'
        )
    
    return jsonify({
        'id': id,
        'estado_anterior': estado_anterior,
        'estado_nuevo': nuevo_estado,
        'message': f'Estado actualizado a {nuevo_estado}'
    }), 200


@ordenes_compra_bp.route('/<int:id>/recepcionar', methods=['POST'])
@login_required
def recepcionar_orden_compra(id):
    """Generar automáticamente el Parte de Recepción a partir de una Orden de Compra"""
    current_user_id = get_current_user_id()
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT c.*, p.nombre as proveedor_nombre
        FROM comprobantes c
        JOIN proveedores p ON c.proveedor_id = p.id
        WHERE c.id = ? AND c.tipo = 'orden_compra'
    """, (id,))
    orden = cursor.fetchone()
    if not orden:
        conn.close()
        return jsonify({'error': 'Orden de compra no encontrada'}), 404

    # Generar número de recepción
    cursor.execute("SELECT COUNT(*) as c FROM comprobantes WHERE tipo = 'parte_recepcion'")
    count = cursor.fetchone()['c'] + 1
    numero_rec = f'REC-{count:04d}'

    from datetime import date
    today_str = date.today().isoformat()

    cursor.execute("""
        INSERT INTO comprobantes
        (tipo, numero, fecha_emision, proveedor_id, deposito_id, competencia_id,
         subtotal, iva, total, estado, usuario_creacion_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        'parte_recepcion',
        numero_rec,
        today_str,
        orden['proveedor_id'],
        orden['deposito_id'],
        orden['competencia_id'],
        orden['subtotal'],
        orden['iva'],
        orden['total'],
        'cerrada',
        current_user_id
    ))
    rec_id = cursor.lastrowid

    # Copiar items y actualizar stock (ingreso por recepción)
    cursor.execute("SELECT * FROM comprobante_items WHERE comprobante_id = ?", (id,))
    items = cursor.fetchall()
    deposito_id = orden['deposito_id']
    for item in items:
        cursor.execute("""
            INSERT INTO comprobante_items
            (comprobante_id, articulo_id, cantidad, precio_unitario, subtotal)
            VALUES (?, ?, ?, ?, ?)
        """, (rec_id, item['articulo_id'], item['cantidad'], item['precio_unitario'], item['subtotal']))

        aid = item['articulo_id']
        cant = item['cantidad'] or 0
        # Stock a nivel artículo
        cursor.execute("""
            INSERT INTO stock (articulo_id, cantidad) VALUES (?, ?)
            ON CONFLICT(articulo_id) DO UPDATE SET cantidad = cantidad + ?
        """, (aid, cant, cant))
        # Stock por depósito (si hay depósito)
        if deposito_id:
            cursor.execute("""
                INSERT INTO stock_por_deposito (articulo_id, deposito_id, cantidad) VALUES (?, ?, ?)
                ON CONFLICT(articulo_id, deposito_id) DO UPDATE SET cantidad = cantidad + ?
            """, (aid, deposito_id, cant, cant))
        # Movimiento de ingreso
        cursor.execute("""
            INSERT INTO stock_movimientos (articulo_id, deposito_id, tipo, cantidad, motivo, comprobante_id, usuario_id)
            VALUES (?, ?, 'ingreso', ?, ?, ?, ?)
        """, (aid, deposito_id, cant, f'Recepción {numero_rec}', rec_id, current_user_id))

    # Vincular en comprobantes_relaciones
    cursor.execute("""
        INSERT INTO comprobantes_relaciones (comprobante_origen_id, comprobante_destino_id, tipo_relacion)
        VALUES (?, ?, 'se_origina_de')
    """, (id, rec_id))

    # Cambiar estado de OC a cerrada
    cursor.execute("UPDATE comprobantes SET estado = 'cerrada' WHERE id = ?", (id,))

    cursor.execute("SELECT id FROM usuarios WHERE activo = 1")
    todos_usuarios = [row['id'] for row in cursor.fetchall()]

    conn.commit()
    conn.close()

    registrar_auditoria(
        usuario_id=current_user_id,
        tabla='comprobantes',
        registro_id=rec_id,
        accion='crear',
        datos_nuevos={
            'numero': numero_rec,
            'origen_oc': orden['numero'],
            'proveedor': orden['proveedor_nombre']
        }
    )

    for uid in todos_usuarios:
        crear_notificacion(
            usuario_id=uid,
            tipo='info',
            titulo=f'Parte de Recepción Creado: {numero_rec}',
            mensaje=f'Se generó la recepción {numero_rec} para la orden {orden["numero"]}.'
        )

    return jsonify({
        'recepcion_id': rec_id,
        'numero': numero_rec,
        'message': f'Parte de Recepción {numero_rec} generado y Orden de Compra cerrada.'
    }), 201


