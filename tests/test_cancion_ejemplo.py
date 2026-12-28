"""
La canción de ejemplo (projects/Hola-Hola.json) y el script que la crea.

    python -m pytest tests/test_cancion_ejemplo.py
"""

import json
import os
import sys
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

try:
    import sounddevice  # noqa: F401
except OSError:
    sys.modules["sounddevice"] = types.ModuleType("sounddevice")

from PySide6.QtWidgets import QApplication

from src.instrument_banks import InstrumentBanks
from src.instrument_library import discover_instruments
from src.lyrics import normalize_syllable
from src.paths import SAMPLES_DIR
from src.pattern_studio import PatternStudio
from tools import cancion_ejemplo

PROJECT = cancion_ejemplo.OUT


class FakeEngine:
    def trigger(self, *args, **kwargs):
        return 1

    def release(self, voice_id):
        return True

    def stop(self):
        pass


@pytest.fixture(scope="module")
def song():
    app = QApplication.instance() or QApplication([])
    banks = InstrumentBanks(discover_instruments(SAMPLES_DIR))
    studio = PatternStudio(FakeEngine(), banks)

    data = json.loads(PROJECT.read_text(encoding="utf-8"))

    song = studio.build_song_from_data(data)
    song.app = app

    return song


def test_the_project_matches_its_generator(tmp_path, monkeypatch):
    # Si alguien retoca la melodía en el script y olvida regenerar el
    # JSON (o al revés), la canción que se abre no sería la del código.
    monkeypatch.setattr(cancion_ejemplo, "OUT", tmp_path / "x.json")
    cancion_ejemplo.main()

    assert (tmp_path / "x.json").read_text("utf-8") == PROJECT.read_text(
        "utf-8"
    )


def test_the_song_loads_with_its_five_tracks_and_21_bars(song):
    assert [t.instrument for t in song.tracks] == [
        "Batería", "Bajo", "Piano eléctrico", "Nemu", "Nemu"
    ]
    assert len(song.arrangement) == 21
    assert song.swing > 50 and song.humanize > 0


def test_every_sung_note_has_a_valid_syllable_in_the_voice_range(song):
    from src.voice_synth import HIGHEST_MIDI, LOWEST_MIDI
    from src.instrument_banks import note_to_midi

    sung = [
        event
        for name in song.arrangement
        for event in song.patterns[name].events
        if event.track in (3, 4)
    ]

    assert len(sung) > 60

    for event in sung:
        assert event.lyric and normalize_syllable(event.lyric) == event.lyric
        assert LOWEST_MIDI <= note_to_midi(event.note) <= HIGHEST_MIDI


def test_the_melody_lands_on_chord_tones_on_the_beat(song):
    # Una melodía que cae sobre el acorde en los tiempos fuertes suena
    # "bien" sin esfuerzo; si se cambia una nota, esto avisa de si deja
    # de encajar con la base.
    def pitch_class(note):
        return note[:-1]

    on_beat = off = 0

    for name in song.arrangement:
        events = song.patterns[name].events
        chord = {pitch_class(e.note) for e in events if e.track == 2}

        for event in events:
            if event.track == 3 and event.start % 4 == 0:
                if pitch_class(event.note) in chord:
                    on_beat += 1
                else:
                    off += 1

    assert on_beat / (on_beat + off) >= 0.8


def test_the_harmony_is_a_third_above_inside_the_scale():
    assert cancion_ejemplo.third_above("A4") == "C5"
    assert cancion_ejemplo.third_above("B4") == "D5"
    assert cancion_ejemplo.third_above("G4") == "B4"
    assert cancion_ejemplo.third_above("E5") == "G5"
