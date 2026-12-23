"""
Pruebas de los instrumentos por pista: nombres de nota, banco de
instrumentos, notas mantenidas del exportador y render de varias pistas.

    python -m pytest tests/test_instrument_banks.py
"""

import numpy as np
import pytest

from tests.test_audio_engine import (
    RATE, make_steady_sample, new_engine, render
)

from src.audio_utils import held_note_audio
from src.instrument_banks import InstrumentBanks, note_to_midi
from src.instrument_library import discover_instruments
from src.paths import SAMPLES_DIR


def test_note_names_become_semitones():
    assert note_to_midi("C4") == 60
    assert note_to_midi("A4") == 69
    assert note_to_midi("Eb4") == note_to_midi("D#4") == 63
    assert note_to_midi("C#5") == 73


@pytest.mark.parametrize("bad", ["", "H4", "C", "C#", "4", None, "Cx4"])
def test_bad_note_names_are_rejected(bad):
    with pytest.raises(ValueError):
        note_to_midi(bad)


def fake_bank(*notes):
    sample = make_steady_sample()

    return InstrumentBanks.from_samples({note: sample for note in notes})


def test_notes_are_sorted_from_low_to_high():
    banks = fake_bank("E4", "C3", "G#4", "Bb3")

    assert banks.notes(None) == ["C3", "Bb3", "E4", "G#4"]


def test_a_missing_note_plays_in_the_nearest_octave():
    banks = fake_bank("C4", "C5", "E4")

    assert banks.resolve_note(None, "C4") == "C4"
    assert banks.resolve_note(None, "C3") == "C4"      # única opción cercana
    assert banks.resolve_note(None, "C6") == "C5"
    assert banks.resolve_note(None, "E2") == "E4"


def test_equidistant_octaves_pick_the_lower_one():
    banks = fake_bank("C3", "C5")

    assert banks.resolve_note(None, "C4") == "C3"


def test_a_note_the_instrument_never_has_is_silent():
    banks = fake_bank("C4", "E4")

    assert banks.resolve_note(None, "D4") is None
    assert banks.voice(None, "D4") is None
    assert banks.resolve_note(None, "nota rara") is None


def test_the_legacy_dictionary_is_a_percussive_instrument():
    voice = fake_bank("C4").voice(None, "C4")

    assert voice.mode == "percusivo"
    assert voice.loop is None


# --- Con los instrumentos reales del repositorio ---------------------------

@pytest.fixture(scope="module")
def real_banks():
    return InstrumentBanks(discover_instruments(SAMPLES_DIR))


def test_real_instruments_know_their_behaviour(real_banks):
    assert {"Flauta", "Marimba"} <= set(real_banks.names())

    flute = real_banks.voice("Flauta", "C5")
    marimba = real_banks.voice("Marimba", "C4")

    assert flute.mode == "sostenido" and flute.loop is not None
    assert marimba.mode == "percusivo" and marimba.loop is None

    # Lo que aguanta conserva el sample entero (el bucle cae después de
    # 1,7 s); lo que no, se recorta como siempre.
    assert flute.sample.duration > 1.7
    assert marimba.sample.duration <= 1.7 + 1e-6


def test_an_unknown_instrument_falls_back_to_the_default(real_banks):
    assert real_banks.canonical("No existe") == real_banks.default_name
    assert real_banks.canonical(None) == real_banks.default_name


def test_switching_instrument_keeps_every_note_audible(real_banks):
    # El marimba llega a C3; la flauta empieza en C4.
    low = real_banks.voice("Flauta", "C3")

    assert low is not None and low.note == "C4"


# --- Notas mantenidas del exportador ---------------------------------------

def test_held_note_audio_matches_what_the_engine_plays(monkeypatch):
    sample = make_steady_sample()

    hold = 129 * 512 / RATE            # múltiplo del bloque del motor
    release = 0.1

    engine = new_engine(monkeypatch)
    voice_id = engine.trigger(
        sample, mode="sostenido", loop=(0.5, 1.43), release_seconds=release
    )

    heard = list(render(engine, hold))
    engine.release(voice_id)
    heard += list(render(engine, release + 0.05))
    heard = np.array(heard) / engine.volume

    exported = held_note_audio(
        sample.audio, RATE, hold, release, loop=(0.5, 1.43)
    )[:, 0]

    n = len(exported)

    assert abs(heard[:n] - exported).max() < 1e-4
    assert abs(heard[n:]).max() < 1e-6, "tras la caída no debe sonar nada"
    assert abs(exported[-1]) < 1e-3


def test_a_short_note_without_loop_just_ends_with_the_sample():
    sample = make_steady_sample(seconds=0.5)

    audio = held_note_audio(sample.audio, RATE, 2.0, 0.1)

    assert len(audio) == len(sample.audio)
    assert np.array_equal(audio, sample.audio)


def test_release_fade_is_a_straight_line_to_zero():
    audio = np.ones((RATE * 2, 2), np.float32)

    out = held_note_audio(audio, RATE, 1.0, 0.1)

    assert len(out) == RATE + int(0.1 * RATE)
    assert np.all(out[:RATE] == 1.0)
    assert out[RATE, 0] == pytest.approx(1.0)
    assert out[-1, 0] < 0.001
    assert np.all(np.diff(out[RATE:, 0]) < 0)
