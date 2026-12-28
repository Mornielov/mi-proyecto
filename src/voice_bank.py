"""
La voz como instrumento: sílabas sintetizadas bajo demanda.

Un instrumento normal es una carpeta de WAV, uno por nota. La voz no
puede serlo: son unas 70 sílabas por unas 37 notas, más de 2.500 audios
(casi 2 GB). En su lugar, cada pareja (sílaba, nota) se sintetiza la
primera vez que hace falta (ver voice_synth.py) y se guarda en memoria.

Una carpeta de instrumento es "de voz" si su `instrumento.json` dice
`"voz": true`; no lleva WAV. Para el resto del programa se comporta como
cualquier instrumento que aguanta las notas: la nota sin sílaba canta
una "a".

No usa Qt, así que se prueba sin ventanas.
"""

from functools import lru_cache
from pathlib import Path

import numpy as np

from src.lyrics import normalize_syllable, parse_syllable
from src.sample_manager import AudioSample, PROJECT_CHANNELS
from src.voice_synth import (
    HIGHEST_MIDI,
    LOWEST_MIDI,
    SAMPLE_RATE,
    lead_seconds,
    make_syllable_note,
    midi_to_frequency,
)

DEFAULT_SYLLABLE = "a"

_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

# Cada audio ocupa ~0,9 MB (estéreo, float32, 2,4 s); 160 son ~140 MB,
# suficientes para una canción entera con letra.
CACHE_SIZE = 160


def note_name(midi):
    return f"{_NAMES[midi % 12]}{midi // 12 - 1}"


def syllable_sample(midi, syllable=DEFAULT_SYLLABLE):
    """
    El audio de `syllable` (romaji, hiragana o katakana) cantada en la
    nota `midi`, como AudioSample del formato del proyecto.

    "か" y "ka" son la misma sílaba: se pasa a romaji antes de mirar la
    memoria para no sintetizarla dos veces.
    """

    return _synthesize(midi, normalize_syllable(syllable or DEFAULT_SYLLABLE))


@lru_cache(maxsize=CACHE_SIZE)
def _synthesize(midi, syllable):
    consonant, vowel = parse_syllable(syllable)

    mono = make_syllable_note(midi, consonant, vowel)

    audio = np.repeat(mono[:, None], PROJECT_CHANNELS, axis=1)
    name = f"voz_{syllable}_{note_name(midi)}"

    return AudioSample(
        name=name,
        path=Path(name + ".wav"),
        audio=audio,
        sample_rate=SAMPLE_RATE,
        channels=PROJECT_CHANNELS,
        frames=len(audio),
        duration=len(audio) / SAMPLE_RATE
    )


def syllable_lead(syllable):
    """Segundos hasta la vocal de la sílaba (ver voice_synth.lead_seconds)."""

    consonant, vowel = parse_syllable(syllable)

    return lead_seconds(consonant, vowel)


def default_catalog():
    """
    El instrumento "de voz" tal y como lo ve el pad: la vocal "a" en
    cada nota. Es lo que suena cuando una nota no lleva sílaba.
    """

    catalog = []

    for midi in range(LOWEST_MIDI, HIGHEST_MIDI + 1):
        sample = syllable_sample(midi, DEFAULT_SYLLABLE)
        name = note_name(midi)

        catalog.append({
            "sample": sample,
            "name": sample.name,
            "note": name[:-1],
            "octave": int(name[-1]),
            "frequency": midi_to_frequency(midi),
            "cents": 0
        })

    return catalog
