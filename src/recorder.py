"""
Grabar lo que se toca: de pulsaciones con su hora a notas en la rejilla.

Quien toca no pulsa exactamente en el tiempo (nadie lo hace), así que
cada nota se ajusta ("cuantiza") a la semicorchea más cercana, que es la
cuadrícula del Piano Roll. Este módulo hace solo esa cuenta: no usa Qt ni
el reloj, así que se puede probar con horas inventadas.
"""

from dataclasses import dataclass, field

from src.pattern import NoteEvent


# Una unidad del Piano Roll es una semicorchea: un cuarto de pulso con
# steps_per_beat = 2 (ver pattern.UNITS_PER_STEP).
UNITS_PER_BEAT = 4


@dataclass
class RecordedNote:
    """Una nota tal como se tocó: segundos desde el inicio de la grabación."""

    note: str
    start: float
    end: float


@dataclass
class Take:
    """Una grabación terminada."""

    notes: list[RecordedNote] = field(default_factory=list)
    bpm: int = 100
    instrument: str | None = None

    # Con metrónomo la grabación empieza en un pulso y la rejilla se
    # respeta tal cual; sin él, la primera nota marca el inicio.
    metronome: bool = True


def unit_seconds(bpm):
    """Duración de una semicorchea."""

    return 60.0 / bpm / UNITS_PER_BEAT


def quantize(take):
    """
    Convierte una grabación en eventos del Piano Roll, ajustados a la
    semicorchea más cercana. Los inicios son absolutos (desde el comienzo
    de la grabación); ver split_into_bars para repartirlos en patrones.
    """

    unit = unit_seconds(take.bpm)

    notes = sorted(take.notes, key=lambda n: (n.start, n.note))

    if not notes:
        return []

    origin = 0.0 if take.metronome else notes[0].start

    events = []

    for recorded in notes:
        start = round((recorded.start - origin) / unit)

        # Una nota tocada un pelo antes del pulso 1 cuenta como del pulso 1;
        # una tocada claramente antes (en la cuenta atrás) se descarta.
        if start < 0:
            if start < -1:
                continue

            start = 0

        end = round((recorded.end - origin) / unit)
        duration = max(1, end - start)

        events.append(NoteEvent(recorded.note, start, duration, 1.0))

    # La misma nota no puede sonar dos veces a la vez: si al ajustar se
    # solapan, la primera termina donde empieza la segunda; si empiezan
    # juntas, se queda una.
    events.sort(key=lambda e: (e.note, e.start))

    cleaned = []

    for event in events:
        previous = cleaned[-1] if cleaned else None

        if previous is not None and previous.note == event.note:

            if previous.start == event.start:
                previous.duration = max(previous.duration, event.duration)
                continue

            if previous.start + previous.duration > event.start:
                previous.duration = event.start - previous.start

        cleaned.append(event)

    cleaned.sort(key=lambda e: (e.start, e.note))

    return cleaned


def split_into_bars(events, units_per_bar):
    """
    Reparte los eventos en compases (uno por patrón), con el inicio
    relativo a su compás. Una nota que cruza la barra se corta en ella:
    partirla en dos haría que una nota sostenida volviera a atacarse.

    Siempre devuelve al menos un compás.
    """

    if units_per_bar <= 0:
        raise ValueError("El compás debe tener unidades.")

    last = max((e.start for e in events), default=0)
    bars = [[] for _ in range(last // units_per_bar + 1)]

    for event in events:
        bar, start = divmod(event.start, units_per_bar)

        duration = min(event.duration, units_per_bar - start)

        bars[bar].append(
            NoteEvent(event.note, start, duration, event.velocity)
        )

    return bars
