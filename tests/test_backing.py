"""
Pruebas del generador de bases: teoría musical, rangos de los
instrumentos, determinismo, la integración en Pattern Studio y las notas
fijas de la batería.

    python -m pytest tests/test_backing.py
"""

import os
import sys
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

try:
    import sounddevice  # noqa: F401
except OSError:
    sys.modules["sounddevice"] = types.ModuleType("sounddevice")

from src.accompaniment import (
    CLAP, HAT, KEYS, KICK, OPEN_HAT, SCALES, SNARE, STYLES,
    TRACK_BASS, TRACK_CHORDS, TRACK_DRUMS,
    chord_pitches, generate_backing, scale_pitches, voice_chord
)
from src.instrument_banks import InstrumentBanks, note_to_midi
from src.instrument_library import (
    discover_instruments, load_note_overrides, split_note_name
)
from src.paths import SAMPLES_DIR


@pytest.fixture(scope="module")
def banks():
    return InstrumentBanks(discover_instruments(SAMPLES_DIR))


# --- Teoría -----------------------------------------------------------------

def test_seventh_chords_of_a_minor():
    A, C, D, E, F, G = 9, 0, 2, 4, 5, 7

    assert chord_pitches(A, "menor", 0) == [A, C, E, G]          # Am7
    assert chord_pitches(A, "menor", 5) == [F, A, C, E]          # Fmaj7
    assert chord_pitches(A, "menor", 6) == [G, 11, D, F]         # G7
    assert chord_pitches(A, "menor", 0, seventh=False) == [A, C, E]


def test_major_chords_are_built_from_the_major_scale():
    C, E, G, B = 0, 4, 7, 11

    assert chord_pitches(C, "mayor", 0) == [C, E, G, B]          # Cmaj7
    assert chord_pitches(C, "mayor", 4) == [7, 11, 2, 5]         # G7


def test_chords_are_voiced_in_the_keyboard_range_from_low_to_high():
    for pitches in ([9, 0, 4, 7], [7, 11, 2, 5], [0, 4, 7]):
        notes = voice_chord(pitches)

        assert notes == sorted(notes)
        assert notes[0] % 12 == pitches[0]
        assert [n % 12 for n in notes] == pitches
        assert 48 <= notes[0] and notes[-1] <= 72


# --- Lo generado ------------------------------------------------------------

COMBINATIONS = [
    (style, key, mode, seed)
    for style in STYLES
    for key in KEYS
    for mode in SCALES
    for seed in (1, 2)
]


def all_events(bars):
    return [e for bar in bars for e in bar]


@pytest.fixture(scope="module")
def ranges(banks):
    return {
        TRACK_DRUMS: {note_to_midi(n) for n in banks.notes("Batería")},
        TRACK_BASS: {note_to_midi(n) for n in banks.notes("Bajo")},
        TRACK_CHORDS: {
            note_to_midi(n) for n in banks.notes("Piano eléctrico")
        },
    }


def test_every_note_exists_in_its_instrument_and_belongs_to_the_key(ranges):
    for style, key, mode, seed in COMBINATIONS:
        bars = generate_backing(style, key, mode, bars=4, seed=seed)
        scale = set(scale_pitches(KEYS.index(key), mode))

        for event in all_events(bars):
            midi = note_to_midi(event.note)
            where = (style, key, mode, seed, event.note)

            assert midi in ranges[event.track], where

            if event.track != TRACK_DRUMS:
                assert midi % 12 in scale, where


def test_events_fit_in_the_bar_and_never_overlap_themselves():
    for style, key, mode, seed in COMBINATIONS[::7]:
        for bar in generate_backing(style, key, mode, bars=4, seed=seed):
            seen = {}

            for event in sorted(bar, key=lambda e: e.start):
                assert 0 <= event.start and event.start + event.duration <= 16
                assert 0.0 < event.velocity <= 1.0

                slot = (event.track, event.note)
                assert seen.get(slot, 0) <= event.start, (style, event)
                seen[slot] = event.start + event.duration


def test_the_same_request_gives_the_same_base():
    def snapshot(seed):
        return [
            [(e.track, e.note, e.start, e.duration, e.velocity) for e in bar]
            for bar in generate_backing("lofi", "A", "menor", 4, seed)
        ]

    assert snapshot(3) == snapshot(3)
    assert any(snapshot(s) != snapshot(1) for s in range(2, 12))


def test_each_style_has_its_own_character():
    def hits(style, note):
        bars = generate_backing(style, "A", "menor", 4, 1)

        return [
            sum(1 for e in bar if e.track == TRACK_DRUMS and e.note == note)
            for bar in bars
        ]

    # Trap: hi-hat en cada semicorchea. Lofi y boom bap: en cada corchea,
    # más algunas semicorcheas fantasma muy suaves (las que el swing
    # retrasa).
    assert hits("trap", HAT)[0] == 16

    for style in ("lofi", "boom bap"):
        for bar in generate_backing(style, "A", "menor", 4, 1):
            hats = [e for e in bar if e.note == HAT]

            assert sum(1 for e in hats if e.start % 2 == 0) == 8
            assert all(e.velocity <= 0.25 for e in hats if e.start % 2)

    ghosts = sum(
        1
        for bar in generate_backing("boom bap", "A", "menor", 4, 1)
        for e in bar if e.note == HAT and e.start % 2
    )
    assert ghosts > 0

    # Caja en el 2 y el 4 (unidades 4 y 12), o en el 3 en el trap.
    for style in ("lofi", "boom bap"):
        bar = generate_backing(style, "A", "menor", 4, 1)[0]
        snares = {e.start for e in bar if e.note == SNARE}
        assert {4, 12} <= snares

    trap = generate_backing("trap", "A", "menor", 4, 1)[0]
    assert {e.start for e in trap if e.note == SNARE} == {8}
    assert any(e.note == CLAP and e.start == 8 for e in trap)

    # Siempre hay un bombo en el primer tiempo.
    for style in STYLES:
        bar = generate_backing(style, "A", "menor", 4, 1)[0]
        assert any(e.note == KICK and e.start == 0 for e in bar)


def test_the_last_bar_has_a_fill():
    for style in STYLES:
        bars = generate_backing(style, "A", "menor", 4, 1)
        snares = lambda bar: sum(
            1 for e in bar if e.note == SNARE and e.start >= 12
        )

        assert snares(bars[-1]) > snares(bars[0])


def test_the_bass_follows_the_chord_root():
    bars = generate_backing("boom bap", "A", "menor", 4, 1)

    for bar in bars:
        first = min(
            (e for e in bar if e.track == TRACK_BASS), key=lambda e: e.start
        )
        chord = [note_to_midi(e.note) for e in bar if e.track == TRACK_CHORDS]

        # Los acordes están en posición fundamental: la nota más grave
        # del acorde es su fundamental, y el bajo toca esa.
        assert note_to_midi(first.note) % 12 == min(chord) % 12


def test_bad_requests_are_rejected():
    for args in (
        ("jazz", "A", "menor"), ("lofi", "H", "menor"),
        ("lofi", "A", "dórico"),
    ):
        with pytest.raises(ValueError):
            generate_backing(*args)

    with pytest.raises(ValueError):
        generate_backing("lofi", "A", "menor", bars=0)


# --- Instrumentos nuevos ----------------------------------------------------

def test_split_note_name():
    assert split_note_name("Gb2") == ("Gb", 2)
    assert split_note_name("F#2") == ("Gb", 2)
    assert split_note_name("nota") is None
    assert split_note_name(None) is None


def test_the_drum_kit_has_its_fixed_notes(banks):
    overrides = load_note_overrides(SAMPLES_DIR / "bateria")

    assert overrides["bombo.wav"] == ("C", 2)

    assert set(banks.notes("Batería")) == {KICK, SNARE, CLAP, HAT, OPEN_HAT}

    voice = banks.voice("Batería", KICK)
    assert voice.mode == "percusivo"
    assert voice.sample.duration > 0.3


def test_the_bass_covers_three_octaves_in_tune(banks):
    notes = banks.notes("Bajo")

    assert notes[0] == "C1" and notes[-1] == "C3" and len(notes) == 25


# --- En Pattern Studio ------------------------------------------------------

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from src.audio_exporter import render_song  # noqa: E402
from src.backing_dialog import BackingDialog  # noqa: E402
from src.pattern import MAX_TRACKS, Track  # noqa: E402
from src.pattern_studio import PatternStudio  # noqa: E402


class FakeEngine:
    volume = 1.0

    def trigger(self, *args, **options):
        return 1

    def release(self, voice_id):
        return True

    def stop(self):
        pass


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def studio(app, banks):
    return PatternStudio(FakeEngine(), banks)


ARGS = dict(
    style="lofi", key="A", mode="menor",
    bars=4, repeats=2, bpm=80, seed=1
)


def test_a_base_adds_three_tracks_and_repeating_patterns(studio):
    old_arrangement = list(studio.song.arrangement)
    old_patterns = set(studio.song.patterns)
    old_events = {
        n: list(p.events) for n, p in studio.song.patterns.items()
    }

    ok, message = studio.generate_backing(**ARGS)

    assert ok, message
    assert [t.name for t in studio.song.tracks][-3:] == [
        "Batería", "Bajo", "Acordes"
    ]
    assert [t.instrument for t in studio.song.tracks][-3:] == [
        "Batería", "Bajo", "Piano eléctrico"
    ]

    new = set(studio.song.patterns) - old_patterns
    assert len(new) == 4

    added = studio.song.arrangement[len(old_arrangement):]
    assert len(added) == 8 and set(added) == new
    assert added[:4] == added[4:]

    assert studio.song.arrangement[:len(old_arrangement)] == old_arrangement
    assert studio.bpm_spin.value() == 80 and studio.song.bpm == 80

    for name, events in old_events.items():
        assert studio.song.patterns[name].events == events

    tracks = {
        e.track for n in new for e in studio.song.patterns[n].events
    }
    assert tracks == {1, 2, 3}                      # tras la pista original


def test_the_song_with_a_base_renders_with_every_track_audible(studio):
    ok, _ = studio.generate_backing(**ARGS)
    assert ok

    audio, rate = render_song(studio.song, studio.banks)
    assert abs(audio).max() > 0.05 and abs(audio).max() <= 1.0

    # Cada pista, sola, suena.
    for index in (1, 2, 3):
        song = studio.song
        keep = {
            name: [e for e in p.events if e.track == index]
            for name, p in song.patterns.items()
        }
        saved = {name: p.events for name, p in song.patterns.items()}

        try:
            for name, p in song.patterns.items():
                p.events = keep[name]

            alone, _ = render_song(song, studio.banks)

        finally:
            for name, p in song.patterns.items():
                p.events = saved[name]

        assert abs(alone).max() > 0.02, f"la pista {index} no suena"


def test_nothing_changes_when_the_base_does_not_fit(studio):
    while len(studio.song.tracks) < MAX_TRACKS - 2:
        studio.song.tracks.append(Track("x"))

    tracks = len(studio.song.tracks)
    patterns = set(studio.song.patterns)

    ok, message = studio.generate_backing(**ARGS)

    assert not ok and "pistas" in message
    assert len(studio.song.tracks) == tracks
    assert set(studio.song.patterns) == patterns


def test_a_missing_instrument_explains_how_to_create_it(studio, monkeypatch):
    monkeypatch.setattr(
        studio.banks, "names",
        lambda: [n for n in studio.banks.library if n != "Bajo"]
    )

    ok, message = studio.generate_backing(**ARGS)

    assert not ok and "tools.generar_base" in message


def test_the_dialog_proposes_each_styles_tempo(app):
    dialog = BackingDialog(100)

    assert dialog.values()["bpm"] == 100

    dialog.style_box.setCurrentIndex(
        dialog.style_box.findData("trap")
    )

    assert dialog.values()["bpm"] == STYLES["trap"].bpm
    assert dialog.values()["style"] == "trap"
    assert dialog.values()["swing"] == STYLES["trap"].swing
    assert dialog.values()["humanize"] == STYLES["trap"].humanize


def test_the_base_sets_the_songs_feel(studio):
    ok, _ = studio.generate_backing(**{**ARGS, "style": "lofi"})
    assert ok
    assert studio.song.swing == STYLES["lofi"].swing
    assert studio.swing_spin.value() == STYLES["lofi"].swing
    assert studio.song.humanize == pytest.approx(STYLES["lofi"].humanize)

    ok, _ = studio.generate_backing(**ARGS, swing=55, humanize=0.0)
    assert ok
    assert studio.song.swing == 55 and studio.song.humanize == 0.0
