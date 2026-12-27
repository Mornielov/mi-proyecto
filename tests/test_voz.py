"""
Pruebas de la voz sintética: afinación, que cada vocal tenga sus
formantes, que el bucle enlace y que el instrumento generado se cargue.

    python -m pytest tests/test_voz.py
"""

import json

import numpy as np
import pytest

from src.instrument_library import discover_instruments
from src.paths import SAMPLES_DIR
from tools.generar_voz import (
    HIGHEST_MIDI,
    LOOP_END,
    LOOP_START,
    LOWEST_MIDI,
    SAMPLE_RATE,
    VOWELS,
    make_vowel_note,
)


def steady(audio):
    return audio[int(LOOP_START * SAMPLE_RATE):int(LOOP_END * SAMPLE_RATE)]


def frequency(audio):
    """Afinación por autocorrelación del trozo estable."""

    x = steady(audio)[:20000]
    x = x - x.mean()
    ac = np.correlate(x, x, "full")[len(x) - 1:]

    # Primer máximo claro: busca el pico más alto por encima del primer
    # cruce por cero, para no confundir el tono con su octava.
    start = np.argmax(ac < 0)
    lag = start + np.argmax(ac[start:start + 2000])

    return SAMPLE_RATE / lag


def band_db(audio, low, high):
    seg = steady(audio)
    power = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2
    freqs = np.fft.rfftfreq(len(seg), 1 / SAMPLE_RATE)

    return 10 * np.log10(power[(freqs >= low) & (freqs < high)].sum())


@pytest.mark.parametrize("midi", [48, 57, 60, 72, 84])
def test_every_note_has_its_pitch(midi):
    expected = 440 * 2 ** ((midi - 69) / 12)

    # El vibrato y el deslizamiento mueven la afinación unos cents, no
    # más de un cuarto de tono.
    assert frequency(make_vowel_note(midi)) == pytest.approx(
        expected, rel=0.015
    )


def test_the_voice_is_deterministic():
    assert np.array_equal(make_vowel_note(60), make_vowel_note(60))


def test_vowels_differ_where_their_formants_are():
    notes = {v: make_vowel_note(57, v) for v in VOWELS}

    def high_over_low(v):
        # Energía de F2 de la "i" frente a la de F1 de la "a".
        return band_db(notes[v], 1600, 2700) - band_db(notes[v], 450, 1000)

    # La "i" tiene un F2 muy alto y un F1 muy bajo; la "a" y la "o",
    # justo lo contrario.
    assert high_over_low("i") > high_over_low("a") + 15
    assert high_over_low("i") > high_over_low("o") + 15
    assert high_over_low("e") > high_over_low("a")

    # La "i" y la "u" tienen el primer formante abajo (~300 Hz): más
    # energía grave que la "a".
    for v in ("i", "u"):
        low = band_db(notes[v], 200, 450) - band_db(notes[v], 450, 1000)
        a_low = (
            band_db(notes["a"], 200, 450) - band_db(notes["a"], 450, 1000)
        )

        assert low > a_low + 10

    # La "o" y la "u" no tienen nada por encima de ~2,5 kHz que se oiga.
    assert band_db(notes["o"], 2700, 3500) < band_db(
        notes["o"], 450, 1000
    ) - 20


def test_a_high_note_does_not_go_dull():
    # Con el primer formante fijo en 800 Hz, una "a" de 1 kHz perdería
    # su armónico fundamental. Debe seguir sonando fuerte.
    audio = make_vowel_note(84)

    assert np.sqrt(np.mean(steady(audio) ** 2)) == pytest.approx(
        0.16, rel=0.05
    )
    assert np.abs(audio).max() <= 0.8


def test_all_notes_are_equally_loud():
    levels = [
        np.sqrt(np.mean(steady(make_vowel_note(m)) ** 2))
        for m in (48, 60, 72, 84)
    ]

    assert max(levels) / min(levels) < 1.1


def test_the_loop_joins_without_a_jump():
    audio = make_vowel_note(60)
    start = int(LOOP_START * SAMPLE_RATE)
    end = int(LOOP_END * SAMPLE_RATE)

    # Al repetir el bucle se salta de `end` a `start`: el escalón no
    # debe ser mucho mayor que el cambio normal entre muestras.
    typical = np.abs(np.diff(audio[start:end])).mean()

    assert abs(audio[end] - audio[start]) < 4 * typical

    # Y el volumen a ambos lados es el mismo (sin entrada ni caída).
    before = np.sqrt(np.mean(audio[start - 2000:start] ** 2))
    after = np.sqrt(np.mean(audio[end - 2000:end] ** 2))

    assert after == pytest.approx(before, rel=0.1)


def test_the_note_starts_and_ends_in_silence():
    audio = make_vowel_note(60)

    assert abs(audio[0]) < 0.01
    assert abs(audio[-1]) < 0.01


def test_the_generated_instrument_is_in_the_library():
    instruments = discover_instruments(SAMPLES_DIR)

    assert "Voz A" in instruments

    config = json.loads(
        (SAMPLES_DIR / "voz_a" / "instrumento.json").read_text("utf-8")
    )

    assert config["modo"] == "sostenido"
    assert config["bucle"][0] == pytest.approx(LOOP_START, abs=1e-3)
    assert config["bucle"][1] == pytest.approx(LOOP_END, abs=1e-3)

    files = list((SAMPLES_DIR / "voz_a").glob("VozA_*.wav"))

    assert len(files) == HIGHEST_MIDI - LOWEST_MIDI + 1
