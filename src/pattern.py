
from dataclasses import dataclass, field

from src.feel import SWING_MAX, SWING_MIN
from src.lyrics import normalize_syllable


@dataclass
class NoteEvent:
    """
    Evento musical independiente.

    note: nombre de la nota (ej. C4, F#5).
    start: posición de inicio, expresada en pasos.
    duration: duración en pasos.
    velocity: intensidad de la nota, entre 0.0 y 1.0.
    track: pista a la que pertenece (posición en Song.tracks). Decide con
           qué instrumento suena.
    lyric: sílaba japonesa que canta la nota (solo la voz la usa; ver
           lyrics.py). Vacía: la voz canta una "a".
    """

    note: str
    start: int
    duration: int = 1
    velocity: float = 1.0
    track: int = 0
    lyric: str = ""

    def __post_init__(self):
        # La sílaba que canta la voz; se guarda siempre en romaji
        # canónico, aunque se haya escrito en kana. Vacía: canta "a".
        if self.lyric:
            self.lyric = normalize_syllable(self.lyric)

        if not self.note or not isinstance(self.note, str):
            raise ValueError("La nota debe tener un nombre válido.")

        if self.start < 0:
            raise ValueError("El inicio no puede ser negativo.")

        if self.duration <= 0:
            raise ValueError("La duración debe ser positiva.")

        if not 0.0 <= self.velocity <= 1.0:
            raise ValueError("La velocidad debe estar entre 0.0 y 1.0.")

        if self.track < 0:
            raise ValueError("La pista no puede ser negativa.")


# Cada paso de la cuadrícula equivale a dos unidades del Piano Roll
# (semicorcheas).
UNITS_PER_STEP = 2


def events_from_steps(steps):
    """
    Convierte una lista de pasos (cada uno con sus notas) en eventos.

    Cada nota dura un paso completo y suena a intensidad máxima, que es
    lo que significaba el formato antiguo.
    """

    return [
        NoteEvent(note, step_index * UNITS_PER_STEP, UNITS_PER_STEP, 1.0)
        for step_index, notes in enumerate(steps)
        for note in notes
    ]


# Máximo de pistas por canción: más no caben en la pantalla y, con 32 voces
# a la vez, tampoco se distinguirían al oírlas.
MAX_TRACKS = 8


@dataclass
class Track:
    """
    Una pista: un instrumento que toca sus propias notas.

    instrument: nombre del instrumento (ver instrument_library.py), o None
    para el instrumento predeterminado. Se guarda el nombre y no el
    sample para que el proyecto siga valiendo aunque cambien los WAV.
    """

    name: str
    instrument: str | None = None


@dataclass
class Pattern:
    """
    Un patrón musical.

    events es la ÚNICA fuente de verdad de lo que suena: cada nota con
    su posición, duración e intensidad.

    steps es solo una vista de esas mismas notas, agrupadas por paso, que
    usa la cuadrícula de Pattern Studio. Quien modifique events debe
    volver a calcularla (ver PatternStudio.sync_steps_from_events), pero
    el audio no depende de ella: el reproductor y el exportador solo
    leen events.

    Por qué: antes el audio elegía entre events y steps según si events
    estaba vacío. Así, vaciar events sin actualizar steps (por ejemplo
    con clear_notes) hacía que volvieran a sonar las notas antiguas.
    """

    name: str
    steps: list[list[str]]
    events: list[NoteEvent] = field(default_factory=list)

    def __post_init__(self):
        # Formato antiguo: un patrón creado solo con steps se convierte
        # en eventos una vez, aquí. A partir de ese momento events manda,
        # también cuando se quede vacío.
        if not self.events:
            self.events = events_from_steps(self.steps)

    def add_note(
        self,
        note: str,
        start: int,
        duration: int = 1,
        velocity: float = 1.0
    ):
        event = NoteEvent(
            note=note,
            start=start,
            duration=duration,
            velocity=velocity
        )
        self.events.append(event)
        return event

    def remove_note(self, event):
        if event in self.events:
            self.events.remove(event)

    def clear_notes(self):
        self.events.clear()


@dataclass
class Song:
    """
    Una canción formada por patrones reutilizables.
    El arrangement indica en qué orden se reproducen.
    """

    title: str
    bpm: int
    patterns: dict[str, Pattern]
    arrangement: list[str]

    # Dos pasos por pulso = corcheas.
    steps_per_beat: int = 2

    # Las pistas son de toda la canción (no de cada patrón): así un patrón
    # nuevo ya sabe qué instrumentos hay. Siempre hay al menos una.
    tracks: list[Track] = field(
        default_factory=lambda: [Track("Pista 1")]
    )

    # El pulso de la canción (ver feel.py): swing en % MPC (50 = recto) y
    # humanización de 0 a 1.
    swing: int = 50
    humanize: float = 0.0

    def __post_init__(self):
        if not SWING_MIN <= self.swing <= SWING_MAX:
            raise ValueError(
                f"El swing debe estar entre {SWING_MIN} y {SWING_MAX}."
            )

        if not 0.0 <= self.humanize <= 1.0:
            raise ValueError("La humanización debe estar entre 0 y 1.")

        if not self.tracks:
            raise ValueError("La canción necesita al menos una pista.")

        if len(self.tracks) > MAX_TRACKS:
            raise ValueError(f"Máximo {MAX_TRACKS} pistas.")

        for pattern in self.patterns.values():
            for event in pattern.events:
                if event.track >= len(self.tracks):
                    raise ValueError(
                        f"El patrón {pattern.name} usa una pista "
                        f"inexistente ({event.track + 1})."
                    )

        if self.bpm <= 0:
            raise ValueError("El BPM debe ser positivo.")

        if self.steps_per_beat <= 0:
            raise ValueError(
                "steps_per_beat debe ser positivo."
            )

        if not self.arrangement:
            raise ValueError("La canción está vacía.")

        for pattern_name in self.arrangement:
            if pattern_name not in self.patterns:
                raise ValueError(
                    f"Patrón inexistente: {pattern_name}"
                )

        lengths = {
            len(pattern.steps)
            for pattern in self.patterns.values()
        }

        if len(lengths) != 1:
            raise ValueError(
                "Todos los patrones deben tener "
                "el mismo número de pasos."
            )

        if not lengths or 0 in lengths:
            raise ValueError("Los patrones no pueden estar vacíos.")

    @property
    def step_duration(self):
        return 60.0 / self.bpm / self.steps_per_beat

    @property
    def steps_per_bar(self):
        return len(next(iter(self.patterns.values())).steps)


def create_small_orbits_song():

    patterns = {
        "A": Pattern("A", [
            ["C4", "G4"], ["Eb4"], ["G4", "Bb4"], ["C5"],
            ["Bb3", "F4"], ["G4"], ["Eb4", "G4"], ["D4"]
        ]),

        "B": Pattern("B", [
            ["C4", "Eb4", "G4"], [], ["Bb4"], ["G4"],
            ["Ab4", "C5"], ["Bb4"], ["G4"], ["Eb4"]
        ]),

        "C": Pattern("C", [
            ["F4", "C5"], ["D5"], ["C5", "Ab4"], ["G4"],
            ["Eb4", "Bb4"], ["G4"], ["F4", "Ab4"], ["G4"]
        ]),

        "D": Pattern("D", [
            ["C4", "G4", "C5"], [], ["Bb4"], ["Ab4"],
            ["G4", "Eb4"], ["D4"], ["C4", "Eb4", "G4"], []
        ])
    }

    arrangement = [
        "A", "B",
        "A", "B", "C", "D",
        "A", "B", "C", "D",
        "C", "D",
        "A", "B"
    ]

    return Song(
        title="Pequeñas órbitas",
        bpm=108,
        patterns=patterns,
        arrangement=arrangement
    )
