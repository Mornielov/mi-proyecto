"""
Generador de bases: batería, bajo y acordes para una tonalidad y un estilo.

Todo es determinista: la misma petición (estilo, tonalidad, compases y
semilla) da siempre la misma base. La semilla solo elige entre variantes
del mismo estilo, así que "otra semilla" es "otra versión", no un
resultado al azar impredecible.

Trabaja en unidades del Piano Roll (una semicorchea): un compás de 4/4
son 16 unidades. No usa Qt ni audio, así que se prueba sin ventanas.

LÍMITES QUE CONVIENE SABER
- El swing y la humanización no se escriben en las notas: los aplica el
  reproductor (ver feel.py). El generador solo propone los valores del
  estilo y añade semicorcheas fantasma, que son las que el swing retrasa.
- Los acordes son siempre del mismo tipo por tonalidad (los acordes de
  séptima de la escala), sin préstamos ni cadencias raras.
"""

import random
from dataclasses import dataclass

from src.pattern import NoteEvent


UNITS_PER_BAR = 16

NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

# Nombres de las tonalidades para mostrar, en el orden de NAMES.
KEYS = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

SCALES = {
    "menor": (0, 2, 3, 5, 7, 8, 10),
    "mayor": (0, 2, 4, 5, 7, 9, 11),
}

# Grados (0 = tónica) de cada compás del bucle, por modo. Son progresiones
# de uso común; la semilla elige una.
PROGRESSIONS = {
    "menor": ((0, 5, 2, 6), (0, 3, 6, 2), (0, 6, 5, 4)),
    "mayor": ((0, 4, 5, 3), (1, 4, 0, 5), (0, 5, 3, 4)),
}

# Notas fijas de la batería (las mismas de tools/generar_base.py).
KICK, SNARE, CLAP, HAT, OPEN_HAT = "C2", "D2", "Eb2", "Gb2", "Bb2"

# Rangos de los instrumentos (MIDI, C4 = 60): los acordes caben en el
# piano eléctrico (C3-C5) y el bajo en el Bajo (C1-C3).
CHORD_LOW, CHORD_HIGH = 48, 72
BASS_LOW, BASS_HIGH = 28, 40          # de E1 a E2: el registro de un bajo

# Pistas que genera, en este orden (el número es la pista del evento).
TRACK_DRUMS, TRACK_BASS, TRACK_CHORDS = 0, 1, 2


@dataclass(frozen=True)
class Style:
    key: str
    label: str
    bpm: int                  # tempo habitual (lo propone el diálogo)
    seventh_chords: bool
    swing: int                # % MPC habitual (ver feel.py)
    humanize: float           # 0-1 habitual


STYLES = {
    "lofi": Style("lofi", "Lofi", 78, True, 60, 0.5),
    "boom bap": Style("boom bap", "Boom bap", 90, True, 58, 0.35),
    "trap": Style("trap", "Trap", 140, False, 50, 0.15),
}


def note_name(midi):
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


def scale_pitches(root, mode):
    """Las 7 notas (semitonos 0-11) de la escala."""

    return [(root + step) % 12 for step in SCALES[mode]]


def chord_pitches(root, mode, degree, seventh=True):
    """
    El acorde que se forma sobre un grado de la escala, apilando terceras
    de la propia escala (así queda siempre dentro de la tonalidad). Con
    seventh=False, solo la tríada.
    """

    scale = SCALES[mode]
    count = 4 if seventh else 3

    return [
        (root + scale[(degree + 2 * k) % 7]) % 12 for k in range(count)
    ]


def voice_chord(pitch_classes, previous_center=None):
    """
    Pone un acorde en el registro del piano eléctrico, de grave a agudo.

    Prueba cada posición posible de la fundamental y se queda con la que
    deja el acorde más cerca del anterior (así los acordes se suceden
    suavemente en vez de saltar de registro).
    """

    best = None

    for low in range(CHORD_LOW, CHORD_LOW + 12):
        if low % 12 != pitch_classes[0]:
            continue

        notes = [low]

        for pitch in pitch_classes[1:]:
            note = notes[-1] + 1

            while note % 12 != pitch:
                note += 1

            notes.append(note)

        if notes[-1] > CHORD_HIGH:
            continue

        center = sum(notes) / len(notes)
        target = previous_center if previous_center is not None else 60
        distance = abs(center - target)

        if best is None or distance < best[0]:
            best = (distance, notes)

    return best[1]


def bass_note(pitch_class):
    """La nota de bajo de una fundamental, dentro del rango del bajo."""

    for midi in range(BASS_LOW, BASS_HIGH + 1):
        if midi % 12 == pitch_class:
            return midi

    raise ValueError(pitch_class)


def _event(note, start, duration, velocity, track):
    return NoteEvent(
        note, start, duration, round(max(0.05, min(1.0, velocity)), 2),
        track
    )


# ---------------------------------------------------------------------------
# BATERÍA
# ---------------------------------------------------------------------------

def _ghost_hats(hit, rng, probability, velocity):
    """
    Hi-hats suaves en las semicorcheas impares (1, 3, 5...), cada una con
    esa probabilidad. La rejilla recta no las distingue de las pares, pero
    con swing caen tarde y es lo que da el balanceo.
    """

    for start in range(1, 16, 2):
        if rng.random() < probability:
            hit(HAT, start, velocity)


def _drums(style, bar, bars, rng):
    """La batería de un compás. El último compás del bucle lleva un redoble."""

    events = []
    last = bar == bars - 1

    def hit(note, start, velocity, duration=1):
        events.append(_event(note, start, duration, velocity, TRACK_DRUMS))

    if style == "lofi":
        kicks = rng.choice(((0, 10), (0, 7, 10), (0, 9)))
        snares = (4, 12)

        for start in kicks:
            hit(KICK, start, 0.9)

        for start in snares:
            hit(SNARE, start, 0.7)

        for start in range(0, 16, 2):
            # Hi-hat flojo, con el contratiempo un poco más fuerte.
            hit(HAT, start, 0.45 if start % 4 == 0 else 0.3)

        # Semicorcheas fantasma, muy suaves: son las que el swing retrasa
        # y las que dan la sensación de "arrastre" del lofi.
        _ghost_hats(hit, rng, 0.35, 0.16)

        if rng.random() < 0.5:
            hit(OPEN_HAT, 14, 0.35, 2)

        if last:
            hit(SNARE, 14, 0.5)
            hit(SNARE, 15, 0.45)

    elif style == "boom bap":
        kicks = rng.choice(((0, 7, 10), (0, 3, 10), (0, 6, 10, 14)))

        for start in kicks:
            hit(KICK, start, 1.0)

        for start in (4, 12):
            hit(SNARE, start, 0.95)

        for start in range(0, 16, 2):
            hit(HAT, start, 0.6 if start % 4 == 0 else 0.4)

        _ghost_hats(hit, rng, 0.5, 0.22)

        if last:
            hit(SNARE, 13, 0.6)
            hit(SNARE, 14, 0.7)
            hit(SNARE, 15, 0.8)

    else:  # trap
        kicks = rng.choice(((0, 10), (0, 3, 10), (0, 6, 10, 13)))

        for start in kicks:
            hit(KICK, start, 1.0)

        # Medio tiempo: la caja y la palmada juntas en el tercer pulso.
        hit(SNARE, 8, 0.9)
        hit(CLAP, 8, 0.7)

        for start in range(16):
            accent = 0.65 if start % 4 == 0 else (0.45 if start % 2 == 0 else 0.3)
            hit(HAT, start, accent)

        if rng.random() < 0.5:
            hit(OPEN_HAT, 14, 0.5, 2)

        if last:
            for start in (12, 13, 14, 15):
                hit(SNARE, start, 0.5 + 0.1 * (start - 12))

    return events


# ---------------------------------------------------------------------------
# BAJO
# ---------------------------------------------------------------------------

def _bass(style, root_pc, fifth_pc, rng):
    """El bajo de un compás sobre la fundamental del acorde."""

    root = bass_note(root_pc)
    fifth = bass_note(fifth_pc)
    octave = root + 12 if root + 12 <= BASS_HIGH + 7 else root

    def play(midi, start, duration, velocity):
        return _event(note_name(midi), start, duration, velocity, TRACK_BASS)

    if style == "lofi":
        return [
            play(root, 0, 6, 0.9),
            play(root, 7, 2, 0.7),
            play(fifth if rng.random() < 0.5 else octave, 10, 4, 0.75),
        ]

    if style == "boom bap":
        return [
            play(root, 0, 3, 1.0),
            play(root, 3, 1, 0.7),
            play(root, 8, 3, 0.9),
            play(fifth if rng.random() < 0.5 else root, 11, 2, 0.8),
        ]

    # trap: un 808 largo y un segundo golpe.
    return [
        play(root, 0, 10, 1.0),
        play(root if rng.random() < 0.5 else fifth, 12, 4, 0.85),
    ]


# ---------------------------------------------------------------------------
# ACORDES
# ---------------------------------------------------------------------------

def _chords(style, voicing, rng):
    """Los acordes de un compás (notas del acorde ya colocadas)."""

    def play(midi, start, duration, velocity):
        return _event(note_name(midi), start, duration, velocity, TRACK_CHORDS)

    events = []

    if style == "lofi":
        for midi in voicing:
            events.append(play(midi, 0, 7, 0.65))
            events.append(play(midi, 10, 4, 0.5))

    elif style == "boom bap":
        pattern = rng.choice(((0, 3), (0, 6), (0, 10)))

        for start in pattern:
            for midi in voicing:
                events.append(play(midi, start, 3, 0.7))

    else:  # trap: arpegio oscuro en semicorcheas dobles
        for index in range(8):
            events.append(
                play(voicing[index % len(voicing)], index * 2, 2, 0.5)
            )

    return events


# ---------------------------------------------------------------------------
# PRINCIPAL
# ---------------------------------------------------------------------------

def generate_backing(style, key, mode, bars=4, seed=0):
    """
    Genera una base de `bars` compases.

    style: "lofi", "boom bap" o "trap".
    key:   tonalidad ("C", "Eb", ...; ver KEYS).
    mode:  "menor" o "mayor".

    Devuelve una lista de compases (uno por patrón); cada compás es una
    lista de NoteEvent, con `track` 0 (batería), 1 (bajo) o 2 (acordes).
    Los compases se pueden repetir tal cual para alargar la canción.
    """

    if style not in STYLES:
        raise ValueError(f"Estilo desconocido: {style!r}")

    if key not in KEYS:
        raise ValueError(f"Tonalidad desconocida: {key!r}")

    if mode not in SCALES:
        raise ValueError(f"Modo desconocido: {mode!r}")

    if not 1 <= bars <= 16:
        raise ValueError("De 1 a 16 compases.")

    rng = random.Random(f"{style}|{key}|{mode}|{bars}|{seed}")

    root = KEYS.index(key)
    progression = rng.choice(PROGRESSIONS[mode])
    seventh = STYLES[style].seventh_chords

    result = []
    previous_center = None

    for bar in range(bars):
        degree = progression[bar % len(progression)]
        pitches = chord_pitches(root, mode, degree, seventh)

        voicing = voice_chord(pitches, previous_center)
        previous_center = sum(voicing) / len(voicing)

        # La quinta del acorde es la segunda nota de la tríada apilada.
        fifth = pitches[2]

        events = _drums(style, bar, bars, rng)
        events += _bass(style, pitches[0], fifth, rng)
        events += _chords(style, voicing, rng)

        result.append(events)

    return result
