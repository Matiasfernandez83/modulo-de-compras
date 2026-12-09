"""Cálculos puros de la comparativa (Competencia), estilo Polaris.

Funciones sin estado ni acceso a base, para poder testearlas fácil
(skill ecc-python-testing) y reusarlas desde la ruta de competencia.

Conceptos (ver `claude/RELEVAMIENTO - Circuito de Compras en Polaris.md`):
- Precio unitario normalizado: lleva el precio de la presentación del proveedor
  a una unidad base común, para comparar peras con peras (caja x5kg vs x6kg vs
  docena). Se divide el precio por el coeficiente de conversión (unidades por
  presentación).
- Variación CS%: cuánto más caro (+) o más barato (-) está un precio respecto de
  una referencia (la última compra del artículo, o el mejor precio de la ronda).
- Semáforo: verde = en la referencia, amarillo = más barato, rojo = más caro.
"""

from typing import Optional

# Umbral (en %) dentro del cual un precio se considera "en la referencia" (verde).
UMBRAL_SEMAFORO = 2.0


def precio_unitario_normalizado(precio: Optional[float],
                                coeficiente: Optional[float]) -> Optional[float]:
    """Precio llevado a la unidad base.

    precio / coeficiente, donde coeficiente = unidades por presentación
    (ej. caja x60 -> coeficiente 60). Si no hay precio devuelve None; si el
    coeficiente no es válido (None/0/negativo) se asume 1 (sin conversión).
    """
    if precio is None:
        return None
    try:
        precio = float(precio)
    except (TypeError, ValueError):
        return None
    if not coeficiente or coeficiente <= 0:
        return precio
    return precio / float(coeficiente)


def variacion_cs(precio_norm: Optional[float],
                 referencia: Optional[float]) -> Optional[float]:
    """Variación porcentual del precio normalizado contra la referencia.

    (precio / referencia - 1) * 100. Devuelve None si falta algún dato o la
    referencia es 0. Positivo = más caro, negativo = más barato.
    """
    if precio_norm is None or not referencia:
        return None
    try:
        return (float(precio_norm) / float(referencia) - 1.0) * 100.0
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def clasificar_semaforo(cs_pct: Optional[float],
                        umbral: float = UMBRAL_SEMAFORO) -> Optional[str]:
    """Color según la variación: verde (en referencia), amarillo (más barato),
    rojo (más caro). None si no hay variación calculable."""
    if cs_pct is None:
        return None
    if cs_pct > umbral:
        return 'rojo'
    if cs_pct < -umbral:
        return 'amarillo'
    return 'verde'


def participacion(cantidad: Optional[float],
                  necesidad: Optional[float]) -> Optional[float]:
    """Qué porcentaje de la necesidad cubre la cantidad asignada a un proveedor."""
    if not necesidad:
        return None
    try:
        cant = float(cantidad or 0)
        return cant / float(necesidad) * 100.0
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def referencia_precio(precios_norm, ultima_compra: Optional[float] = None) -> Optional[float]:
    """Precio de referencia para el semáforo.

    Preferencia: la última compra del artículo (si se conoce); si no, el mejor
    (menor) precio normalizado ofertado en esta ronda. `precios_norm` es una
    lista de precios normalizados (puede traer None, se ignoran).
    """
    if ultima_compra:
        try:
            return float(ultima_compra)
        except (TypeError, ValueError):
            pass
    validos = [float(p) for p in precios_norm if p is not None]
    return min(validos) if validos else None
