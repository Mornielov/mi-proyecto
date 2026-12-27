"""
Pruebas del swing y la humanización: la cuenta (sin Qt), el reproductor,
la exportación y el guardado.

    python -m pytest tests/test_feel.py
"""

import json
import os
import sys
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

try:
    import sounddevice  # noqa: F401
except OSError:
    sys.modules["sounddevice"] = types.ModuleType("sounddevice")

from src.feel import (
    MAX_DELAY_SECONDS, MAX_SOFTER, humanize, swing_delay, unit_time
)
from src.pattern import NoteEvent, Pattern, Song, Track


# --- La cuenta --------------------------------------------------------------

def test_swing_delay_matches_the_mpc_percentages():
    assert swing_delay(50) == 0
    assert swing_delay(75) == pytest.approx(0.5)
    assert swing_delay(200 / 3) == pytest.approx(1 / 3)      # tresillo


def test_swing_only_delays_odd_sixteenths_and_keeps_the_pairs_length():
    unit = 0.125

    for swing in (50, 58, 67, 75):
        assert unit_time(0, unit, swing) == 0
        assert unit_time(2, unit, swing) == pytest.approx(2 * unit)
        assert unit_time(16, unit, swing) == pytest.approx(16 * unit)

        assert unit_time(1, unit, swing) >= unit

        # Cada pareja dura lo mismo con y sin swing: el tempo no cambia.
        assert unit_time(7, unit, swing) - unit_time(6, unit, swing) <= (
            2 * unit
        )

    assert unit_time(1, unit, 50) == unit
    assert unit_time(1, unit, 75) == pytest.approx(1.5 * unit)


def event(note="C4", start=0, track=0):
    return NoteEvent(note, start, 1, 1.0, track)


def test_no_humanization_changes_nothing():
    assert humanize("A", 0, event(), 0.0) == (0.0, 1.0)


def test_humanization_is_deterministic_and_bounded():
    for amount in (0.2, 1.0):
        for start in range(16):
            delay, factor = humanize("A", 3, event(start=start), amount)

            assert humanize("A", 3, event(start=start), amount) == (
                delay, factor
            )
            assert 0 <= delay <= amount * MAX_DELAY_SECONDS
            assert 1 - amount * MAX_SOFTER <= factor <= 1.0


def test_a_repeated_pattern_does_not_sound_identical():
    first = [humanize("A", 0, event(start=s), 1.0) for s in range(16)]
    second = [humanize("A", 1, event(start=s), 1.0) for s in range(16)]

    assert first != second
    # y hay variación dentro del compás
    assert len({delay for delay, _ in first}) > 8


# --- Modelo -----------------------------------------------------------------

def make_song(events, swing=50, humanize_amount=0.0, bpm=120):
    pattern = Pattern("A", [[] for _ in range(8)], events=events)

    return Song(
        "t", bpm, {"A": pattern}, ["A"], tracks=[Track("Pista 1")],
        swing=swing, humanize=humanize_amount
    )


def test_swing_and_humanize_are_validated():
    for bad in ({"swing": 49}, {"swing": 80}, {"humanize_amount": 1.5},
                {"humanize_amount": -0.1}):
        with pytest.raises(ValueError):
            make_song([], **bad)


# --- Exportación ------------------------------------------------------------

from src.audio_exporter import render_song  # noqa: E402
from src.instrument_banks import InstrumentBanks  # noqa: E402


def click_bank():
    from src.sample_manager import AudioSample
    from pathlib import Path

    audio = np.zeros((2205, 2), np.float32)
    audio[:50] = 0.5

    sample = AudioSample(
        name="c.wav", path=Path("c.wav"), audio=audio, sample_rate=44100,
        channels=2, frames=len(audio), duration=0.05
    )

    return InstrumentBanks.from_samples({"C4": sample})


def onsets(audio):
    mono = np.abs(audio[:, 0]) if audio.ndim == 2 else np.abs(audio)
    above = np.where(mono > 1e-6)[0]

    if not len(above):
        return []

    starts = [above[0]]

    for a, b in zip(above, above[1:]):
        if b - a > 1000:
            starts.append(b)

    return [s / 44100 for s in starts]


def test_exported_odd_notes_fall_late_by_the_swing(monkeypatch):
    unit = 60 / 120 / 2 / 2                        # 0,125 s a 120 bpm

    song = make_song([NoteEvent("C4", 0), NoteEvent("C4", 1),
                      NoteEvent("C4", 2)], swing=66)

    audio, _ = render_song(song, click_bank())
    times = onsets(audio)

    assert len(times) == 3
    assert times[0] == pytest.approx(0, abs=1e-3)
    assert times[1] == pytest.approx(unit * (1 + 0.32), abs=1e-3)
    assert times[2] == pytest.approx(2 * unit, abs=1e-3)


def test_exported_straight_song_is_unchanged_by_the_new_options():
    song = make_song([NoteEvent("C4", 0), NoteEvent("C4", 1)])

    audio, _ = render_song(song, click_bank())

    assert onsets(audio)[1] == pytest.approx(0.125, abs=1e-3)


def test_exported_humanization_moves_notes_late_and_softer():
    events = [NoteEvent("C4", s * 2) for s in range(8)]

    straight, _ = render_song(make_song(events), click_bank())
    human, _ = render_song(make_song(events, humanize_amount=1.0),
                           click_bank())

    a, b = onsets(straight), onsets(human)

    assert len(a) == len(b) == 8
    assert all(0 <= later - earlier <= MAX_DELAY_SECONDS + 1e-3
               for earlier, later in zip(a, b))
    assert any(later - earlier > 0.002 for earlier, later in zip(a, b))
    assert abs(human).max() <= abs(straight).max()


# --- Reproductor ------------------------------------------------------------

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from src.pattern_player import PatternPlayer  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class FakeEngine:
    def __init__(self):
        self.triggers = []

    def trigger(self, sample, velocity=1.0, duration=None, **options):
        self.triggers.append(velocity)

        return len(self.triggers)

    def release(self, voice_id):
        return True

    def stop(self):
        pass


def test_the_player_alternates_long_and_short_ticks_with_swing(app):
    player = PatternPlayer(FakeEngine(), click_bank())
    player.song = make_song([], swing=66, bpm=120)

    unit = 0.125
    delay = swing_delay(66)

    player.tick_index = 0
    even = player._tick_seconds()
    player.tick_index = 1
    odd = player._tick_seconds()

    assert even == pytest.approx(unit * (1 + delay))
    assert odd == pytest.approx(unit * (1 - delay))
    assert even + odd == pytest.approx(2 * unit)

    player.song = make_song([], swing=50)
    assert player._tick_seconds() == pytest.approx(unit)


def test_the_player_softens_and_delays_humanized_notes(app):
    song = make_song([NoteEvent("C4", 0)], humanize_amount=1.0)

    delay, factor = humanize("A", 0, song.patterns["A"].events[0], 1.0)
    engine = FakeEngine()

    player = PatternPlayer(engine, click_bank())
    player.start(song)

    QTest.qWait(60)

    assert len(engine.triggers) == 1
    assert engine.triggers[0] == pytest.approx(factor)

    player.stop()


def test_a_delayed_note_does_not_sound_after_stop(app):
    # Busca un evento cuyo retraso sea claramente audible (>10 ms).
    song = None

    for start in range(0, 16, 2):
        candidate = make_song([NoteEvent("C4", start)],
                              humanize_amount=1.0)

        if humanize("A", 0, candidate.patterns["A"].events[0], 1.0)[0] > 0.01:
            song = candidate
            break

    assert song is not None

    engine = FakeEngine()
    player = PatternPlayer(engine, click_bank())

    # Empieza en el tick 0: la nota de la prueba cae más tarde. Parar
    # antes de que suene la cancela.
    player.start(make_song([NoteEvent("C4", 0)], humanize_amount=1.0)
                 if humanize("A", 0, NoteEvent("C4", 0), 1.0)[0] > 0.01
                 else song)
    player.stop()

    QTest.qWait(80)

    assert engine.triggers == []


# --- Guardar y cargar -------------------------------------------------------

from PySide6.QtWidgets import QFileDialog  # noqa: E402

from src.instrument_library import discover_instruments  # noqa: E402
from src.paths import SAMPLES_DIR  # noqa: E402
from src.pattern_studio import PatternStudio  # noqa: E402


@pytest.fixture(scope="module")
def banks():
    return InstrumentBanks(discover_instruments(SAMPLES_DIR))


def test_swing_and_humanize_survive_saving_and_loading(
    app, banks, tmp_path, monkeypatch
):
    studio = PatternStudio(FakeEngine(), banks)
    studio.swing_spin.setValue(61)
    studio.humanize_spin.setValue(40)

    path = str(tmp_path / "p.json")
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: (path, ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        lambda *a, **k: (path, ""))

    studio.save_project()

    saved = json.loads(open(path, encoding="utf-8").read())
    assert saved["swing"] == 61 and saved["humanize"] == pytest.approx(0.4)

    studio.swing_spin.setValue(50)
    studio.humanize_spin.setValue(0)
    studio.load_project()

    assert studio.song.swing == 61
    assert studio.swing_spin.value() == 61
    assert studio.song.humanize == pytest.approx(0.4)
    assert studio.humanize_spin.value() == 40


def test_old_projects_load_straight(app, banks):
    studio = PatternStudio(FakeEngine(), banks)

    song = studio.build_song_from_data({
        "version": 3, "title": "viejo", "bpm": 100, "arrangement": ["A"],
        "patterns": {"A": {"steps": [[], []], "events": []}},
    })

    assert song.swing == 50 and song.humanize == 0.0


def test_invalid_feel_in_a_project_is_rejected(app, banks):
    studio = PatternStudio(FakeEngine(), banks)

    base = {
        "version": 3, "title": "t", "bpm": 100, "arrangement": ["A"],
        "patterns": {"A": {"steps": [[], []], "events": []}},
    }

    for bad in ({"swing": 99}, {"swing": "mucho"}, {"humanize": 2}):
        with pytest.raises(ValueError):
            studio.build_song_from_data({**base, **bad})
