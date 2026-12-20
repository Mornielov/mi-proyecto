
from dataclasses import dataclass, field


@dataclass
class NoteEvent:
    """
    Evento musical independiente.

    note: nombre de la nota (ej. C4, F#5).
    start: posición de inicio, expresada en pasos.
    duration: duración en pasos.
    velocity: intensidad de la nota, entre 0.0 y 1.0.
    """

    note: str
    start: int
    duration: int = 1
    velocity: float = 1.0

    def __post_init__(self):
        if not self.note or not isinstance(self.note, str):
            raise ValueError("La nota debe tener un nombre válido.")

        if self.start < 0:
            raise ValueError("El inicio no puede ser negativo.")

        if self.duration <= 0:
            raise ValueError("La duración debe ser positiva.")

        if not 0.0 <= self.velocity <= 1.0:
            raise ValueError("La velocidad debe estar entre 0.0 y 1.0.")


@dataclass
class Pattern:
    """
    Un patrón musical.

    steps conserva el sistema del secuenciador actual.
    events permite representar notas con posición y duración
    independientes para el futuro Piano Roll.
    """

    name: str
    steps: list[list[str]]
    events: list[NoteEvent] = field(default_factory=list)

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

    def __post_init__(self):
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
