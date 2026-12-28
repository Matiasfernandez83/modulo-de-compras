"""Tests del parseo de números del lector de cotizaciones (formato argentino)."""
import os
import sys
import tempfile

import openpyxl

BACKEND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backend')
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from services.numeros import numero_ar
from services.excel_parser import parse_lista_precios_excel


def test_numero_ar_formatos():
    assert numero_ar('1.234,56') == 1234.56     # miles . + decimal ,
    assert numero_ar('123,5') == 123.5          # un decimal
    assert numero_ar('1234.56') == 1234.56      # decimal con punto
    assert numero_ar('$ 1.000,00') == 1000.0    # con símbolo
    assert numero_ar('21%') == 21.0
    assert numero_ar('1.234,56-') == -1234.56   # signo menos al final
    assert numero_ar('1.000') == 1000.0         # miles sin decimales
    assert numero_ar('', 0) == 0.0
    assert numero_ar('basura', 7) == 7.0


def test_lista_precios_excel_casos_raros():
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(['Codigo', 'Articulo', 'Precio', 'IVA', 'Descuento'])
    ws.append(['A1', 'Caño', '1.234,56', '21', '5'])
    ws.append(['A2', 'Chapa', '123,5', '21', '0'])       # un decimal
    ws.append(['A3', 'Perno', '1.000,00-', '21', '0'])   # menos al final
    ws.append(['', 'Sin código', '99,9', '21', '0'])     # fila sin código -> se ignora
    fd, path = tempfile.mkstemp(suffix='.xlsx'); os.close(fd)
    wb.save(path)
    try:
        r = parse_lista_precios_excel(path, proveedor_id=1)
    finally:
        os.unlink(path)
    assert r['success'], r
    precios = [round(i['precio_bruto'], 2) for i in r['items']]
    # Las 3 filas con código se parsean (antes se descartaban por el formato)
    assert precios == [1234.56, 123.5, -1000.0], precios
    assert r['total'] == 3


def test_lista_precios_excel_encabezados_con_tilde():
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append([chr(67)+chr(243)+"digo Proveedor", "C"+chr(243)+"digo Interno", "Art"+chr(237)+"culo", "Precio", "IVA", "Descuento"])
    ws.append(["P1", "A1", "Ca"+chr(241)+"o", "1.234,56", "21", "5"])
    ws.append(["P2", "A2", "Chapa", "500,00", "21", "0"])
    fd, path = tempfile.mkstemp(suffix=".xlsx"); os.close(fd)
    wb.save(path)
    try:
        r = parse_lista_precios_excel(path, proveedor_id=1)
    finally:
        os.unlink(path)
    assert r["success"], r
    assert r["total"] == 2, r
    assert [round(i["precio_bruto"], 2) for i in r["items"]] == [1234.56, 500.0]
    assert r["items"][0]["codigo_interno"] == "A1"
