"""
Pruebas de make_loop (bucle de las notas sostenidas).

    python -m pytest tests/test_make_loop.py
"""

import numpy as np
import pytest

from src.audio_utils import make_loop

RATE = 44100
FREQUENCY = 330.0
PERIOD = RATE / FREQUENCY      # 133,6 frames por ciclo


def pure_tone(seconds=2.0):
    t = np.arange(int(RATE * seconds)) / RATE
    tone = (0.5 * np.sin(2 * np.pi * FREQUENCY * t)).astype(np.float32)

    return np.column_stack([tone, tone])


def loop_dip(looped, start, end, turns=3):
    """
    Cuánto baja el volumen en la repetición: pico mínimo / pico máximo
    por ventanas de 20 ms. 1.0 = ninguna bajada; cerca de 0 = hueco.
    """

    segment = np.concatenate([looped[start:end, 0]] * turns)
    window = int(0.02 * RATE)

    peaks = np.array([
        abs(segment[i:i + window]).max()
        for i in range(0, len(segment) - window, window)
    ])

    return peaks.min() / peaks.max()


def test_splice_is_seamless_even_when_the_requested_end_is_out_of_phase():
    # Un final pedido a media onda de la fase del inicio: sin ajustar,
    # el empalme mezclaría dos ondas opuestas y se anularían.
    audio = pure_tone()

    start = 0.5
    end = (0.5 * RATE + 100 * PERIOD + PERIOD / 2) / RATE

    looped, a, b = make_loop(audio, RATE, start, end)

    assert loop_dip(looped, a, b) > 0.99


def test_without_the_alignment_search_the_same_splice_has_a_dip():
    # Documenta por qué existe la búsqueda: sin ella la prueba anterior
    # fallaría.
    audio = pure_tone()

    start = 0.5
    end = (0.5 * RATE + 100 * PERIOD + PERIOD / 2) / RATE

    looped, a, b = make_loop(audio, RATE, start, end, search=0.0)

    assert loop_dip(looped, a, b) < 0.8


def test_no_jump_where_the_loop_wraps():
    audio = pure_tone()

    looped, a, b = make_loop(audio, RATE, 0.5, 1.43)

    # Lo que suena al volver al inicio: ... looped[b-1], looped[a] ...
    step = abs(looped[a, 0] - looped[b - 1, 0])
    typical = abs(np.diff(looped[a:b, 0])).max()

    assert step <= 1.05 * typical


def test_input_is_not_modified():
    audio = pure_tone()
    original = audio.copy()

    make_loop(audio, RATE, 0.5, 1.43)

    assert np.array_equal(audio, original)


def test_mono_audio_is_supported():
    looped, a, b = make_loop(pure_tone()[:, 0], RATE, 0.5, 1.43)

    assert looped.ndim == 1
    assert b - a > RATE // 2


@pytest.mark.parametrize("start,end", [
    (0.01, 1.0),     # no hay sitio para el fundido antes del inicio
    (0.5, 0.52),     # bucle más corto que dos fundidos
    (0.5, 5.0),      # termina después del final del sample
])
def test_invalid_loops_are_rejected(start, end):
    with pytest.raises(ValueError):
        make_loop(pure_tone(), RATE, start, end)
