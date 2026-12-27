"""
El "pulso" de una canción: swing y humanización.

Una rejilla recta de semicorcheas suena a máquina. Dos retoques la hacen
humana, y los dos se aplican al TOCAR (en el reproductor y en la
exportación), no a las notas guardadas: las notas siguen en la rejilla,
se ven y se editan igual en el Piano Roll, y quitar el swing devuelve la
canción exactamente a como estaba.

SWING. Las semicorcheas se agrupan por parejas: la primera cae en su sitio
y la segunda se retrasa. Se mide como en las cajas de ritmos MPC: el
porcentaje del tiempo de la pareja en el que cae la segunda. 50 % es
recto, 66,7 % es tresillo (el "shuffle" completo) y 75 % es el máximo
(muy arrastrado). El lofi y el boom bap suelen estar entre 54 y 62 %.

HUMANIZACIÓN. Cada nota se retrasa un poquito al azar (hasta
MAX_DELAY_SECONDS) y suena algo más suave (hasta MAX_SOFTER). El "azar"
sale de la posición de la nota, no de un generador: la misma canción suena
siempre igual al reproducirla y al exportarla, pero un compás repetido no
suena idéntico al anterior. Solo retrasa (nunca adelanta), porque una nota
no puede sonar antes de que el reproductor llegue a ella; el retraso medio
no se nota, solo la variación.
"""

import zlib


SWING_MIN, SWING_MAX = 50, 75

# Retraso máximo de una nota con humanización al 100 %.
MAX_DELAY_SECONDS = 0.020

# Cuánto puede bajar el volumen de una nota con humanización al 100 %.
MAX_SOFTER = 0.30


def swing_delay(swing):
    """
    Retraso, en unidades (semicorcheas), de las semicorcheas impares.

    Con swing 50 es 0; con 66,7 (tresillo) es 1/3; con 75 es 1/2.
    """

    return (swing - 50) / 50.0


def unit_time(unit, unit_seconds, swing):
    """Segundo en el que cae una unidad, con swing, desde el inicio."""

    delay = swing_delay(swing) if unit % 2 else 0.0

    return (unit + delay) * unit_seconds


def humanize(pattern_name, arrangement_index, event, amount):
    """
    (retraso en segundos, factor de volumen) de una nota.

    amount va de 0 (sin humanizar) a 1. `arrangement_index` hace que un
    mismo patrón repetido suene distinto cada vez.
    """

    if amount <= 0:
        return 0.0, 1.0

    key = (
        f"{pattern_name}|{arrangement_index}|{event.track}|"
        f"{event.note}|{event.start}"
    )
    value = zlib.crc32(key.encode("utf-8"))

    first = (value & 0xFFFF) / 0xFFFF
    second = ((value >> 16) & 0xFFFF) / 0xFFFF

    return (
        first * amount * MAX_DELAY_SECONDS,
        1.0 - second * amount * MAX_SOFTER
    )
