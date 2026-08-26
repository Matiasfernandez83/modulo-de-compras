from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import os
from datetime import datetime

from database.connection import get_db


def export_lista_precios_to_excel(lista_id, output_path):
    """Exporta una lista de precios a Excel con formato."""
    conn = get_db()
    cursor = conn.cursor()
    
    # Obtener datos de la lista
    cursor.execute("""
        SELECT lp.*, p.nombre as proveedor_nombre
        FROM listas_precios lp
        JOIN proveedores p ON lp.proveedor_id = p.id
        WHERE lp.id = ?
    """, (lista_id,))
    lista = cursor.fetchone()
    
    if not lista:
        conn.close()
        raise ValueError("Lista de precios no encontrada")
    
    # Obtener items
    cursor.execute("""
        SELECT lpi.*, a.codigo_interno, a.nombre as articulo_nombre, c.nombre as categoria_nombre
        FROM lista_precios_items lpi
        JOIN articulos a ON lpi.articulo_id = a.id
        LEFT JOIN categorias c ON a.categoria_id = c.id
        WHERE lpi.lista_precio_id = ?
        ORDER BY c.nombre, a.nombre
    """, (lista_id,))
    items = cursor.fetchall()
    conn.close()
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Lista de Precios"
    
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    ws['A1'] = "LISTA DE PRECIOS"
    ws['A1'].font = Font(bold=True, size=16)
    ws.merge_cells('A1:I1')
    
    ws['A2'] = f"Proveedor: {lista['proveedor_nombre'] or ''}"
    ws['A3'] = f"Nombre: {lista['nombre'] or ''}"
    ws['A4'] = f"Moneda: {lista['moneda'] or ''}"
    ws['A5'] = f"Vigencia: {lista['fecha_vigencia'] or ''}"
    ws['A6'] = f"Fecha de Ingreso: {lista['fecha_ingreso'] or ''}"
    
    headers = [
        'Código Interno', 'Código Proveedor', 'Artículo', 'Categoría',
        'Presentación', 'Precio Bruto', 'IVA %', 'Descuento %', 'Precio Neto'
    ]
    
    row = 8
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border
    
    row = 9
    for item in items:
        p_bruto = float(item['precio_bruto']) if item['precio_bruto'] is not None else 0.0
        p_neto = float(item['precio_neto']) if item['precio_neto'] is not None else 0.0
        iva = float(item['iva_porcentaje']) if item['iva_porcentaje'] is not None else 0.0
        desc = float(item['descuento_porcentaje']) if item['descuento_porcentaje'] is not None else 0.0

        ws.cell(row=row, column=1, value=item['codigo_interno'] or '').border = border
        ws.cell(row=row, column=2, value=item['codigo_proveedor'] or '').border = border
        ws.cell(row=row, column=3, value=item['articulo_nombre'] or '').border = border
        ws.cell(row=row, column=4, value=item['categoria_nombre'] or '').border = border
        ws.cell(row=row, column=5, value=item['presentacion'] or '').border = border
        
        c6 = ws.cell(row=row, column=6, value=p_bruto)
        c6.number_format = '$#,##0.00'
        c6.border = border

        ws.cell(row=row, column=7, value=iva).border = border
        ws.cell(row=row, column=8, value=desc).border = border

        c9 = ws.cell(row=row, column=9, value=p_neto)
        c9.number_format = '$#,##0.00'
        c9.border = border

        row += 1
    
    ws.column_dimensions['A'].width = 15
    ws.column_dimensions['B'].width = 18
    ws.column_dimensions['C'].width = 35
    ws.column_dimensions['D'].width = 20
    ws.column_dimensions['E'].width = 15
    ws.column_dimensions['F'].width = 14
    ws.column_dimensions['G'].width = 10
    ws.column_dimensions['H'].width = 14
    ws.column_dimensions['I'].width = 14
    
    wb.save(output_path)
    return output_path


def export_competencia_to_excel(competencia_id, output_path):
    """Exporta una competencia a Excel con la matriz comparativa de ofertas."""
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM competencias WHERE id = ?", (competencia_id,))
    competencia = cursor.fetchone()
    
    if not competencia:
        conn.close()
        raise ValueError("Competencia no encontrada")
    
    # Obtener proveedores participantes
    cursor.execute("""
        SELECT DISTINCT p.id, p.nombre
        FROM proveedores p
        JOIN competencia_proveedores cp ON cp.proveedor_id = p.id
        WHERE cp.competencia_id = ?
        ORDER BY p.nombre
    """, (competencia_id,))
    proveedores = cursor.fetchall()
    
    # Obtener items de la competencia
    cursor.execute("""
        SELECT ci.*, a.codigo_interno, a.nombre as articulo_nombre, p.nombre as proveedor_nombre
        FROM competencia_items ci
        JOIN articulos a ON ci.articulo_id = a.id
        LEFT JOIN proveedores p ON ci.proveedor_seleccionado_id = p.id
        WHERE ci.competencia_id = ?
        ORDER BY a.nombre
    """, (competencia_id,))
    items = cursor.fetchall()

    # Obtener ofertas registradas
    cursor.execute("""
        SELECT articulo_id, proveedor_id, precio_unitario
        FROM competencia_ofertas
        WHERE competencia_id = ?
    """, (competencia_id,))
    ofertas_rows = cursor.fetchall()
    conn.close()

    precios_ofertas = {}
    for o in ofertas_rows:
        if o['precio_unitario'] is not None:
            precios_ofertas[(o['articulo_id'], o['proveedor_id'])] = float(o['precio_unitario'])

    wb = Workbook()
    ws = wb.active
    ws.title = "Competencia Comparativa"

    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    green_fill = PatternFill(start_color="D4EDDA", end_color="D4EDDA", fill_type="solid")
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    ws['A1'] = f"COMPETENCIA COMPARATIVA: {competencia['nombre'] or ''}"
    ws['A1'].font = Font(bold=True, size=14)

    ws['A2'] = f"Fecha: {competencia['fecha_creacion'] or ''}"
    ws['A3'] = f"Estado: {competencia['estado'] or ''}"

    headers = ['Código Interno', 'Artículo', 'Cantidad Requerida']
    for prov in proveedores:
        headers.append(f"Precio ({prov['nombre']})")
    headers.extend(['Proveedor Seleccionado', 'Precio Seleccionado', 'Subtotal Seleccionado'])

    row = 5
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=header)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.border = border

    row = 6
    for item in items:
        art_id = item['articulo_id']
        cant = float(item['cantidad_necesaria']) if item['cantidad_necesaria'] is not None else 0.0
        precio_sel = float(item['precio_seleccionado']) if item['precio_seleccionado'] is not None else 0.0
        subtotal_sel = cant * precio_sel

        ws.cell(row=row, column=1, value=item['codigo_interno'] or '').border = border
        ws.cell(row=row, column=2, value=item['articulo_nombre'] or '').border = border
        ws.cell(row=row, column=3, value=cant).border = border

        curr_col = 4
        for prov in proveedores:
            price = precios_ofertas.get((art_id, prov['id']))
            c = ws.cell(row=row, column=curr_col)
            c.border = border
            if price is not None:
                c.value = price
                c.number_format = '$#,##0.00'
                if item['proveedor_seleccionado_id'] == prov['id']:
                    c.fill = green_fill
            else:
                c.value = '-'
            curr_col += 1

        ws.cell(row=row, column=curr_col, value=item['proveedor_nombre'] or '-').border = border
        
        c_p = ws.cell(row=row, column=curr_col + 1, value=precio_sel)
        c_p.number_format = '$#,##0.00'
        c_p.border = border

        c_s = ws.cell(row=row, column=curr_col + 2, value=subtotal_sel)
        c_s.number_format = '$#,##0.00'
        c_s.border = border

        row += 1

    ws.column_dimensions['A'].width = 16
    ws.column_dimensions['B'].width = 35
    ws.column_dimensions['C'].width = 18
    for c_idx in range(4, len(headers) + 1):
        ws.column_dimensions[get_column_letter(c_idx)].width = 22

    wb.save(output_path)
    return output_path


def export_orden_compra_to_excel(orden_id, output_path):
    """Exporta una orden de compra a Excel de forma segura."""
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT c.*, p.nombre as proveedor_nombre, p.direccion, p.telefono
        FROM comprobantes c
        JOIN proveedores p ON c.proveedor_id = p.id
        WHERE c.id = ? AND c.tipo = 'orden_compra'
    """, (orden_id,))
    orden = cursor.fetchone()
    
    if not orden:
        conn.close()
        raise ValueError("Orden de compra no encontrada")
    
    cursor.execute("""
        SELECT ci.*, a.codigo_interno, a.nombre as articulo_nombre
        FROM comprobante_items ci
        JOIN articulos a ON ci.articulo_id = a.id
        WHERE ci.comprobante_id = ?
    """, (orden_id,))
    items = cursor.fetchall()
    conn.close()
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Orden de Compra"
    
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    ws['A1'] = "ORDEN DE COMPRA"
    ws['A1'].font = Font(bold=True, size=16)
    ws.merge_cells('A1:E1')
    
    ws['A3'] = f"Número: {orden['numero'] or ''}"
    ws['A4'] = f"Fecha: {orden['fecha_emision'] or ''}"
    ws['A5'] = f"Proveedor: {orden['proveedor_nombre'] or ''}"
    ws['A6'] = f"Dirección: {orden['direccion'] or ''}"
    ws['A7'] = f"Teléfono: {orden['telefono'] or ''}"
    ws['A8'] = f"Estado: {orden['estado'] or ''}"
    
    headers = ['Código', 'Artículo', 'Cantidad', 'Precio Unit.', 'Subtotal']
    row = 10
    for col, header in enumerate(headers, 1):
        c = ws.cell(row=row, column=col, value=header)
        c.fill = header_fill
        c.font = header_font
        c.border = border
    
    row = 11
    total = 0.0
    for item in items:
        cant = float(item['cantidad']) if item['cantidad'] is not None else 0.0
        pu = float(item['precio_unitario']) if item['precio_unitario'] is not None else 0.0
        subtotal = float(item['subtotal']) if item['subtotal'] is not None else (cant * pu)
        total += subtotal

        ws.cell(row=row, column=1, value=item['codigo_interno'] or '').border = border
        ws.cell(row=row, column=2, value=item['articulo_nombre'] or '').border = border
        ws.cell(row=row, column=3, value=cant).border = border
        
        c4 = ws.cell(row=row, column=4, value=pu)
        c4.number_format = '$#,##0.00'
        c4.border = border

        c5 = ws.cell(row=row, column=5, value=subtotal)
        c5.number_format = '$#,##0.00'
        c5.border = border
        
        row += 1
    
    row += 1
    ws.cell(row=row, column=4, value="TOTAL:").font = Font(bold=True)
    c_tot = ws.cell(row=row, column=5, value=total)
    c_tot.number_format = '$#,##0.00'
    c_tot.font = Font(bold=True)
    
    ws.column_dimensions['A'].width = 16
    ws.column_dimensions['B'].width = 40
    ws.column_dimensions['C'].width = 12
    ws.column_dimensions['D'].width = 15
    ws.column_dimensions['E'].width = 15
    
    wb.save(output_path)
    return output_path


def export_proveedores_to_excel(output_path):
    """Exporta todos los proveedores activos a Excel."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM proveedores WHERE activo = 1 ORDER BY nombre")
    proveedores = cursor.fetchall()
    conn.close()
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Proveedores"
    
    headers = ['ID', 'Nombre', 'Teléfono', 'Dirección', 'Email', 'Forma Pago', 'Plazo Pago', 'Tiempo Entrega']
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    
    for col, header in enumerate(headers, 1):
        cell = ws.cell(1, col, header)
        cell.fill = header_fill
        cell.font = header_font
    
    for row, prov in enumerate(proveedores, 2):
        ws.cell(row, 1, prov['id'])
        ws.cell(row, 2, prov['nombre'] or '')
        ws.cell(row, 3, prov['telefono'] or '')
        ws.cell(row, 4, prov['direccion'] or '')
        ws.cell(row, 5, prov['email'] or '')
        ws.cell(row, 6, prov['forma_pago'] or '')
        ws.cell(row, 7, prov['plazo_pago'] or '')
        ws.cell(row, 8, prov['tiempo_entrega'] or '')
    
    wb.save(output_path)
    return output_path


def export_articulos_to_excel(output_path):
    """Exporta todos los artículos activos a Excel."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT a.*, c.nombre as categoria_nombre
        FROM articulos a
        LEFT JOIN categorias c ON a.categoria_id = c.id
        WHERE a.activo = 1
        ORDER BY c.nombre, a.nombre
    """)
    articulos = cursor.fetchall()
    conn.close()
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Artículos"
    
    headers = ['Código', 'Nombre', 'Descripción', 'Categoría', 'Unidad Medida']
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    
    for col, header in enumerate(headers, 1):
        cell = ws.cell(1, col, header)
        cell.fill = header_fill
        cell.font = header_font
    
    for row, art in enumerate(articulos, 2):
        ws.cell(row, 1, art['codigo_interno'] or '')
        ws.cell(row, 2, art['nombre'] or '')
        ws.cell(row, 3, art['descripcion'] or '')
        ws.cell(row, 4, art['categoria_nombre'] or '')
        ws.cell(row, 5, art['unidad_medida'] or '')
    
    wb.save(output_path)
    return output_path


def export_usuarios_to_excel(output_path):
    """Exporta todos los usuarios activos a Excel."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, email, nombre_completo, rol, ultimo_acceso FROM usuarios WHERE activo = 1 ORDER BY username")
    usuarios = cursor.fetchall()
    conn.close()
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Usuarios"
    
    headers = ['ID', 'Usuario', 'Email', 'Nombre Completo', 'Rol', 'Último Acceso']
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    
    for col, header in enumerate(headers, 1):
        cell = ws.cell(1, col, header)
        cell.fill = header_fill
        cell.font = header_font
    
    for row, user in enumerate(usuarios, 2):
        ws.cell(row, 1, user['id'])
        ws.cell(row, 2, user['username'] or '')
        ws.cell(row, 3, user['email'] or '')
        ws.cell(row, 4, user['nombre_completo'] or '')
        ws.cell(row, 5, user['rol'] or '')
        ws.cell(row, 6, str(user['ultimo_acceso']) if user['ultimo_acceso'] else '')
    
    wb.save(output_path)
    return output_path
