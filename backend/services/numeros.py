"""Parseo de números en formato argentino para el lector de cotizaciones."""
import re


def numero_ar(valor, default=0.0):
    """Convierte un número en formato argentino a float.

    Soporta: '1.234,56' (miles '.', decimal ','), '123,5' (un decimal),
    '1234.56', '$ 1.234,56', '12,5%', y el signo menos al final ('1.234,56-').
    Si no se puede interpretar, devuelve `default` (no rompe la carga).
    """
    if valor is None:
        return default
    if isinstance(valor, (int, float)):
        return float(valor)
    s = str(valor).strip()
    if not s:
        return default
    neg = s.endswith('-') or s.startswith('-')
    s = s.strip('-').replace('$', '').replace('%', '').replace(' ', '').replace('\xa0', '')
    if not s:
        return default
    if ',' in s and '.' in s:              # 1.234,56 -> miles '.', decimal ','
        s = s.replace('.', '').replace(',', '.')
    elif ',' in s:                          # 123,5 -> decimal ','
        s = s.replace(',', '.')
    elif re.fullmatch(r'\d{1,3}(\.\d{3})+', s):  # 1.234 / 12.345.678 -> miles
        s = s.replace('.', '')
    try:
        n = float(s)
    except ValueError:
        return default
    return -n if neg else n
