"""Lógica pura del módulo de Stock (estilo Polaris): semáforo por punto de pedido
y stock proyectado. Sin acceso a base, para testear fácil.
"""
from __future__ import annotations


def estado_semaforo(cantidad, punto_pedido):
    """Estado del stock según el punto de pedido.

    - rojo: sin stock (cantidad <= 0)
    - amarillo: por debajo o en el punto de pedido (hay que reponer)
    - verde: stock suficiente
    """
    cantidad = float(cantidad or 0)
    pp = float(punto_pedido or 0)
    if cantidad <= 0:
        return 'rojo'
    if pp > 0 and cantidad <= pp:
        return 'amarillo'
    return 'verde'


def stock_proyectado(stock_actual, por_recibir, necesidad):
    """Proyección simple: stock actual + lo que está por recibir − la necesidad."""
    return round(float(stock_actual or 0) + float(por_recibir or 0) - float(necesidad or 0), 2)
