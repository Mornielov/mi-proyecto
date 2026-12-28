"""
Los instrumentos de una canción, listos para sonar.

Cada pista de una canción tiene su instrumento, y cada instrumento es una
carpeta de samples (ver instrument_library.py). Este módulo carga esas
carpetas cuando hacen falta (analizarlas es lo lento, así que cada una se
hace una sola vez) y responde a la pregunta del reproductor y del
exportador: "¿qué sample, y cómo se comporta, para la nota C4 de este
instrumento?".

No usa Qt, así que se puede probar sin abrir ninguna ventana.
"""

from typing import NamedTuple, Optional

from src.instrument_library import (
    RENAMED_INSTRUMENTS, is_voice_folder, load_instrument_config
)
from src.sample_catalog import load_instrument
from src.sample_processor import trim_sample


# Los instrumentos que no aguantan se recortan a esta duración: suena todo
# lo útil y se evita guardar colas larguísimas por cada nota.
TRIM_SECONDS = 1.7

# Nombre interno del banco que se crea a partir de un diccionario suelto
# (ver from_samples).
LEGACY_NAME = "(samples)"

_SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def note_to_midi(note):
    """
    Número de semitono de una nota escrita como "C4", "Eb4" o "F#5".

    Lanza ValueError si el texto no es una nota. Se usa también para
    validar los proyectos guardados.
    """

    if not isinstance(note, str) or len(note) < 2:
        raise ValueError(f"Nota no válida: {note!r}")

    letter = note[0]

    if letter not in _SEMITONES:
        raise ValueError(f"Nota no válida: {note!r}")

    accidental = 0
    rest = note[1:]

    if rest[0] in ("#", "b"):
        accidental = 1 if rest[0] == "#" else -1
        rest = rest[1:]

    try:
        octave = int(rest)

    except ValueError:
        raise ValueError(f"Nota no válida: {note!r}") from None

    return (octave + 1) * 12 + _SEMITONES[letter] + accidental


class Voice(NamedTuple):
    """Qué sample tocar para una nota y cómo se comporta al soltarla."""

    sample: object
    mode: str
    loop: Optional[tuple]
    release: float
    note: str


class InstrumentBanks:
    """
    Todos los instrumentos disponibles, cargados bajo demanda.

    library: {nombre: carpeta}, como devuelve discover_instruments.
    default: instrumento de las pistas que no eligieron ninguno.
    """

    def __init__(self, library, default=None):
        self.library = dict(library)

        if default is None or default not in self.library:
            default = next(iter(self.library), None)

        self.default_name = default

        self._catalogs = {}
        self._banks = {}
        self._configs = {}
        self._injected = {}

    @classmethod
    def from_samples(cls, samples):
        """
        Un único instrumento hecho de un diccionario {nota: sample}.

        Es el formato antiguo (el "banco de samples"); sigue valiendo para
        scripts y pruebas que no necesitan carpetas.
        """

        banks = cls({})
        banks.default_name = LEGACY_NAME
        banks._injected[LEGACY_NAME] = dict(samples)
        banks._configs[LEGACY_NAME] = {
            "modo": "percusivo", "bucle": None, "liberacion": 0.12
        }

        return banks

    # ------------------------------------------------------------------

    def names(self):
        if self._injected:
            return [LEGACY_NAME]

        return list(self.library)

    def canonical(self, name):
        """El nombre pedido si existe; si no (o None), el predeterminado."""

        name = RENAMED_INSTRUMENTS.get(name, name)

        if name in self.library or name in self._injected:
            return name

        return self.default_name

    def catalog(self, name):
        """
        La lista de samples analizados de un instrumento (la que usa el
        pad). Se carga una sola vez y se comparte con el pad.
        """

        if name not in self._catalogs:
            self._catalogs[name] = load_instrument(self.library[name])

        return self._catalogs[name]

    def set_catalog(self, name, catalog):
        """Registra un catálogo que alguien ya cargó, para no repetirlo."""

        self._catalogs[name] = catalog

    def config(self, name):
        name = self.canonical(name)

        if name not in self._configs:
            self._configs[name] = load_instrument_config(
                self.library[name]
            )

        return self._configs[name]

    def _bank(self, name):
        name = self.canonical(name)

        if name in self._injected:
            return self._injected[name]

        if name is None:
            return {}

        if name not in self._banks:
            sustained = self.config(name)["modo"] == "sostenido"
            bank = {}

            for item in self.catalog(name):
                sample = item["sample"]

                # Una nota sostenida necesita el sample entero: su bucle
                # puede caer después de TRIM_SECONDS.
                if not sustained:
                    sample = trim_sample(
                        sample, 0, min(TRIM_SECONDS, sample.duration)
                    )

                bank[item["note"] + str(item["octave"])] = sample

            self._banks[name] = bank

        return self._banks[name]

    def notes(self, name):
        """Las notas de un instrumento, de grave a aguda."""

        return sorted(self._bank(name), key=note_to_midi)

    def resolve_note(self, name, note):
        """
        La nota del instrumento que suena en lugar de `note`.

        Si el instrumento tiene la nota, es ella. Si no (por ejemplo, un
        C3 en una armónica que empieza en C4), suena la misma nota en la
        octava disponible más cercana, para que cambiar de instrumento
        nunca deje una canción muda. Si el instrumento no tiene esa nota
        en ninguna octava, devuelve None.
        """

        bank = self._bank(name)

        if note in bank:
            return note

        try:
            wanted = note_to_midi(note)

        except ValueError:
            return None

        candidates = [
            other for other in bank
            if (note_to_midi(other) - wanted) % 12 == 0
        ]

        if not candidates:
            return None

        return min(
            candidates,
            key=lambda other: (
                abs(note_to_midi(other) - wanted), note_to_midi(other)
            )
        )

    def is_voice(self, name):
        """True si el instrumento es la voz sintetizada (con sílabas)."""

        name = self.canonical(name)

        return name in self.library and is_voice_folder(self.library[name])

    def lead(self, name, lyric):
        """
        Segundos que hay que adelantar una nota para que su vocal caiga
        en el tiempo: la consonante suena antes. Solo la voz con sílaba
        tiene; el resto, 0.
        """

        if not lyric or not self.is_voice(name):
            return 0.0

        from src.voice_bank import syllable_lead

        return syllable_lead(lyric)

    def voice(self, name, note, lyric=""):
        """
        Qué tocar para `note` en el instrumento `name`, o None si el
        instrumento no puede tocarla (ver resolve_note).

        `lyric` es la sílaba de la nota. Solo la usa la voz; en los
        demás instrumentos se ignora (una letra que se quedó en una
        nota no rompe nada si se cambia la pista a un piano).
        """

        name = self.canonical(name)
        played = self.resolve_note(name, note)

        if played is None:
            return None

        config = self.config(name)
        sample = self._bank(name)[played]

        if lyric and self.is_voice(name):
            from src.voice_bank import syllable_sample

            sample = syllable_sample(note_to_midi(played), lyric)

        return Voice(
            sample,
            config["modo"],
            config["bucle"],
            config["liberacion"],
            played
        )
