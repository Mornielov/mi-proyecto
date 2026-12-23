"""
Pruebas de las pistas: cada pista toca con su instrumento en el
reproductor, en la exportación y al guardar y cargar proyectos.

Corren sin pantalla (Qt "offscreen") y sin tarjeta de sonido:

    python -m pytest tests/test_tracks.py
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

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

from src.audio_exporter import render_song  # noqa: E402
from src.instrument_banks import InstrumentBanks  # noqa: E402
from src.instrument_library import discover_instruments  # noqa: E402
from src.paths import SAMPLES_DIR  # noqa: E402
from src.pattern import NoteEvent, Pattern, Song, Track  # noqa: E402
from src.pattern_player import PatternPlayer  # noqa: E402
from src.pattern_studio import PatternStudio  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def banks():
    return InstrumentBanks(discover_instruments(SAMPLES_DIR))


class FakeEngine:
    volume = 1.0

    def __init__(self):
        self.triggers = []
        self.releases = []

    def trigger(self, sample, velocity=1.0, duration=None, **options):
        voice_id = len(self.triggers) + 1
        self.triggers.append((sample, options, voice_id))

        return voice_id

    def release(self, voice_id):
        self.releases.append(voice_id)

        return True

    def stop(self):
        pass

    def pause(self):
        pass

    def resume(self):
        pass


def make_song(events, tracks, bars=8):
    pattern = Pattern(
        "A", [[] for _ in range(bars)], events=events
    )

    return Song("prueba", 120, {"A": pattern}, ["A"], tracks=tracks)


# --- Modelo -----------------------------------------------------------------

def test_a_note_on_a_missing_track_is_rejected():
    with pytest.raises(ValueError):
        make_song([NoteEvent("C4", 0, 2, 1.0, track=1)], [Track("Pista 1")])


def test_a_song_needs_at_least_one_track():
    with pytest.raises(ValueError):
        make_song([], [])


# --- Reproductor ------------------------------------------------------------

def tick(player, times):
    for _ in range(times):
        player._advance()


def test_each_track_plays_with_its_own_instrument(app, banks):
    song = make_song(
        [
            NoteEvent("C4", 0, 2, 1.0, track=0),
            NoteEvent("C4", 0, 2, 1.0, track=1),
        ],
        [Track("Pista 1", "Marimba"), Track("Pista 2", "Flauta")]
    )

    engine = FakeEngine()
    player = PatternPlayer(engine, banks)
    player.start(song)

    assert len(engine.triggers) == 2

    (marimba, marimba_opts, _), (flute, flute_opts, _) = engine.triggers

    assert marimba is banks.voice("Marimba", "C4").sample
    assert flute is banks.voice("Flauta", "C4").sample
    assert "mode" not in marimba_opts          # percusivo: suena entera
    assert flute_opts["mode"] == "sostenido"
    assert flute_opts["loop"] is not None

    player.stop()


def test_a_held_note_is_released_when_its_duration_ends(app, banks):
    song = make_song(
        [NoteEvent("C4", 0, 4, 1.0, track=0)], [Track("Pista 1", "Flauta")]
    )

    engine = FakeEngine()
    player = PatternPlayer(engine, banks)
    player.start(song)

    voice_id = engine.triggers[0][2]

    tick(player, 3)
    assert engine.releases == [], "todavía le quedan unidades"

    tick(player, 1)
    assert engine.releases == [voice_id]

    player.stop()


def test_percussive_notes_are_never_released(app, banks):
    song = make_song(
        [NoteEvent("C4", 0, 2, 1.0)], [Track("Pista 1", "Kalimba")]
    )

    engine = FakeEngine()
    player = PatternPlayer(engine, banks)
    player.start(song)
    tick(player, 4)

    assert engine.releases == []

    player.stop()


def test_notes_still_held_at_the_end_of_the_song_are_released(app, banks):
    song = make_song(
        [NoteEvent("C4", 14, 2, 1.0)], [Track("Pista 1", "Órgano")], bars=8
    )

    engine = FakeEngine()
    player = PatternPlayer(engine, banks)
    player.start(song)

    tick(player, 14)
    assert engine.triggers and engine.releases == []

    tick(player, 2)   # se acaba la canción
    assert engine.releases == [engine.triggers[0][2]]


def test_an_instrument_without_the_note_plays_it_in_another_octave(app, banks):
    song = make_song(
        [NoteEvent("C3", 0, 2)], [Track("Pista 1", "Flauta")]
    )

    engine = FakeEngine()
    player = PatternPlayer(engine, banks)
    player.start(song)

    assert engine.triggers[0][0] is banks.voice("Flauta", "C4").sample

    player.stop()


# --- Exportación ------------------------------------------------------------

def render_length(banks, instrument, duration):
    song = make_song(
        [NoteEvent("C4", 0, duration)], [Track("Pista 1", instrument)]
    )

    audio, _rate = render_song(song, banks)

    return len(audio)


def test_a_sustained_instrument_follows_the_note_duration(banks):
    short = render_length(banks, "Flauta", 2)
    long = render_length(banks, "Flauta", 12)

    assert long > short + 44100         # 10 unidades a 120 bpm: 0,625 s...
    assert long > 1.2 * short


def test_a_percussive_instrument_ignores_the_note_duration(banks):
    assert (
        render_length(banks, "Marimba", 2)
        == render_length(banks, "Marimba", 12)
    )


def test_two_tracks_are_mixed(banks):
    solo = make_song(
        [NoteEvent("C4", 0, 4, track=0)],
        [Track("Pista 1", "Marimba"), Track("Pista 2", "Flauta")]
    )
    both = make_song(
        [NoteEvent("C4", 0, 4, track=0), NoteEvent("E4", 0, 4, track=1)],
        [Track("Pista 1", "Marimba"), Track("Pista 2", "Flauta")]
    )

    a, _ = render_song(solo, banks)
    b, _ = render_song(both, banks)

    assert len(b) >= len(a)
    assert abs(b[:len(a)] - a[:len(b)]).max() > 0.05


# --- Pattern Studio ---------------------------------------------------------

@pytest.fixture
def studio(app, banks):
    return PatternStudio(FakeEngine(), banks)


def events_of(studio, track):
    return [
        (event.note, event.start)
        for pattern in studio.song.patterns.values()
        for event in pattern.events
        if event.track == track
    ]


def test_toggling_a_cell_only_touches_the_active_track(studio):
    studio.add_track()
    studio.change_track_instrument("Flauta")

    pattern = studio.song.patterns[studio.current_pattern]
    before = len(pattern.events)

    row = studio.note_order.index("C4")
    studio.edit_step(row, 7)

    assert len(pattern.events) == before + 1
    assert ("C4", 14) in events_of(studio, 1)
    assert ("C4", 14) not in events_of(studio, 0)

    studio.edit_step(row, 7)              # otra vez: la quita
    assert ("C4", 14) not in events_of(studio, 1)


def test_a_note_the_instrument_lacks_cannot_be_added(studio):
    # La flauta es cromática y el Steel Tongue Drum no: sus filas extra
    # aparecen en pantalla pero no se pueden usar en la pista 1.
    studio.add_track()
    studio.change_track_instrument("Flauta")
    studio.select_track(0)
    missing = [
        n for n in studio.note_order if n not in studio.playable_notes()
    ][0]
    pattern = studio.song.patterns[studio.current_pattern]
    before = len(pattern.events)

    studio.edit_step(studio.note_order.index(missing), 0)

    assert len(pattern.events) == before


def test_removing_a_track_removes_its_notes_and_renumbers_the_rest(studio):
    studio.add_track()
    studio.add_track()

    pattern = studio.song.patterns[studio.current_pattern]
    pattern.events.append(NoteEvent("C4", 0, 2, 1.0, track=1))
    pattern.events.append(NoteEvent("D4", 0, 2, 1.0, track=2))

    studio.select_track(1)
    studio.remove_track(ask=False)

    assert len(studio.song.tracks) == 2
    assert [e.note for e in pattern.events if e.track == 1] == ["D4"]
    assert all(e.track < 2 for e in pattern.events)


def test_the_last_track_cannot_be_removed(studio):
    studio.remove_track(ask=False)

    assert len(studio.song.tracks) == 1


# --- Guardar y cargar -------------------------------------------------------

def save_and_load(studio, tmp_path, monkeypatch):
    path = str(tmp_path / "p.json")

    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *a, **k: (path, "")
    )
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *a, **k: (path, "")
    )

    studio.save_project()
    studio.load_project()

    return json.loads(open(path, encoding="utf-8").read())


def test_tracks_survive_saving_and_loading(studio, tmp_path, monkeypatch):
    studio.add_track()
    studio.change_track_instrument("Flauta")
    studio.edit_step(studio.note_order.index("C5"), 3)

    saved = save_and_load(studio, tmp_path, monkeypatch)

    assert saved["version"] == 3
    assert [t["instrument"] for t in saved["tracks"]][1] == "Flauta"

    assert [t.instrument for t in studio.song.tracks][1] == "Flauta"
    assert ("C5", 6) in events_of(studio, 1)


def test_old_projects_load_with_one_default_track(studio):
    data = {
        "version": 2, "title": "viejo", "bpm": 100,
        "arrangement": ["A"],
        "patterns": {"A": {
            "steps": [["C4"], [], [], []],
            "events": [
                {"note": "C4", "start": 0, "duration": 2, "velocity": 1.0}
            ]
        }}
    }

    song = studio.build_song_from_data(data)

    assert len(song.tracks) == 1
    assert song.tracks[0].instrument is None
    assert song.patterns["A"].events[0].track == 0


def test_an_unknown_instrument_falls_back_with_a_warning(studio):
    data = {
        "version": 3, "title": "t", "bpm": 100, "arrangement": ["A"],
        "tracks": [{"name": "Pista 1", "instrument": "Arpa de oro"}],
        "patterns": {"A": {"steps": [[], []], "events": []}}
    }

    song = studio.build_song_from_data(data)

    assert song.tracks[0].instrument is None
    assert any("Arpa de oro" in text for text in studio.load_warnings)


def test_a_note_on_a_missing_track_is_a_load_error(studio):
    data = {
        "version": 3, "title": "t", "bpm": 100, "arrangement": ["A"],
        "tracks": [{"name": "Pista 1", "instrument": None}],
        "patterns": {"A": {"steps": [[], []], "events": [
            {"note": "C4", "start": 0, "duration": 1, "velocity": 1.0,
             "track": 3}
        ]}}
    }

    with pytest.raises(ValueError):
        studio.build_song_from_data(data)
