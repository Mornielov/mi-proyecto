"""
Pruebas de la detección de la nota (fundamental) en sample_analyzer.

Usan sonidos generados aquí mismo, para que valgan en cualquier equipo
sin depender de ningún archivo de samples. Se ejecutan con:

    python -m pytest tests/test_fundamental.py
"""

from pathlib import Path

import numpy as np

from src.sample_analyzer import analyze_sample
from src.sample_manager import AudioSample

RATE = 44100


def make_sample(audio):
    return AudioSample(
        name="test.wav",
        path=Path("test.wav"),
        audio=np.column_stack([audio, audio]).astype(np.float32),
        sample_rate=RATE,
        channels=2,
        frames=len(audio),
        duration=len(audio) / RATE
    )


def harmonic_tone(f0, levels):
    """Nota con armónicos (1 f0, 2 f0, ...) de amplitudes `levels`."""

    t = np.arange(int(1.2 * RATE)) / RATE
    decay = np.exp(-3 * t)

    return sum(
        level * np.sin(2 * np.pi * f0 * (m + 1) * t)
        for m, level in enumerate(levels)
    ) * decay * 0.3


def test_dominant_third_harmonic_gives_the_real_note():
    # Como una cuerda de ukelele: el tercer armónico es el más fuerte.
    result = analyze_sample(
        make_sample(harmonic_tone(220.0, [0.4, 0.4, 1.0, 0.12]))
    )

    assert result["dominant_frequency"] > 600
    assert abs(result["fundamental_frequency"] - 220.0) < 2.0
    assert (result["note"], result["octave"]) == ("A", 3)


def test_dominant_second_harmonic_gives_the_real_note():
    result = analyze_sample(
        make_sample(harmonic_tone(261.63, [0.2, 1.0, 0.35, 0.1]))
    )

    assert (result["note"], result["octave"]) == ("C", 4)


def test_pure_tone_keeps_its_own_frequency():
    result = analyze_sample(
        make_sample(harmonic_tone(440.0, [1.0]))
    )

    assert (result["note"], result["octave"]) == ("A", 4)


def test_note_without_energy_below_is_not_moved_down():
    # Nada de energía en f0/2 ni f0/3: es la nota, no un armónico.
    result = analyze_sample(
        make_sample(harmonic_tone(659.26, [1.0, 0.2, 0.05]))
    )

    assert (result["note"], result["octave"]) == ("E", 5)


def test_inharmonic_partials_are_not_taken_for_a_series():
    # Parciales que no son múltiplos (como un steel tongue drum): se
    # queda con el pico más fuerte, sin inventar una nota más grave.
    t = np.arange(int(1.2 * RATE)) / RATE
    audio = 0.3 * np.exp(-3 * t) * (
        np.sin(2 * np.pi * 392.0 * t)
        + 0.08 * np.sin(2 * np.pi * 196.0 * t)
        + 0.3 * np.sin(2 * np.pi * 1017.0 * t)
    )

    result = analyze_sample(make_sample(audio))

    assert abs(result["fundamental_frequency"] - 392.0) < 2.0
    assert (result["note"], result["octave"]) == ("G", 4)


def test_silence_does_not_crash():
    result = analyze_sample(make_sample(np.zeros(RATE // 2)))

    assert result["fundamental_frequency"] == result["dominant_frequency"]
