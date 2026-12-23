"""
Pruebas de la grabación: ajuste a la rejilla, metrónomo, grabar en el pad
y pasar la grabación al Piano Roll.

Corren sin pantalla (Qt "offscreen") y sin tarjeta de sonido:

    python -m pytest tests/test_recording.py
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

pytest.importorskip("PySide6")

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import src.sample_pad as sample_pad  # noqa: E402
from src.instrument_banks import InstrumentBanks  # noqa: E402
from src.instrument_library import discover_instruments  # noqa: E402
from src.metronome import Metronome  # noqa: E402
from src.paths import SAMPLES_DIR  # noqa: E402
from src.pattern import NoteEvent  # noqa: E402
from src.pattern_studio import PatternStudio  # noqa: E402
from src.recorder import RecordedNote, Take, quantize, split_into_bars  # noqa: E402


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
        self.triggers.append((sample, options))

        return len(self.triggers)

    def release(self, voice_id):
        self.releases.append(voice_id)

        return True

    def stop(self):
        pass


# --- Ajuste a la rejilla (sin Qt) -------------------------------------------

BPM = 120                  # una semicorchea dura 0,125 s
UNIT = 0.125


def take(*notes, metronome=True):
    return Take(
        [RecordedNote(n, s, e) for n, s, e in notes],
        bpm=BPM, instrument=None, metronome=metronome
    )


def simple(events):
    return [(e.note, e.start, e.duration) for e in events]


def test_notes_snap_to_the_nearest_sixteenth():
    events = quantize(take(
        ("C4", 0.02, 0.24),             # un poco tarde, dura ~2
        ("E4", 0.51, 0.76),             # 4,08 unidades, dura ~2
    ))

    assert simple(events) == [("C4", 0, 2), ("E4", 4, 2)]


def test_a_note_played_a_little_early_snaps_forward():
    # 0,24 s son 1,92 unidades: la nota era del paso 2, no del 1.
    assert simple(quantize(take(("C4", 0.24, 0.5)))) == [("C4", 2, 2)]


def test_a_very_short_tap_lasts_one_unit():
    assert simple(quantize(take(("C4", 0.5, 0.52)))) == [("C4", 4, 1)]


def test_a_note_just_before_the_first_beat_counts_as_the_first_beat():
    assert simple(quantize(take(("C4", -0.05, 0.2)))) == [("C4", 0, 2)]


def test_a_note_played_during_the_count_in_is_dropped():
    events = quantize(take(("C4", -1.0, -0.8), ("D4", 0.0, 0.2)))

    assert [e.note for e in events] == ["D4"]


def test_without_metronome_the_first_note_is_the_start():
    events = quantize(take(
        ("C4", 3.0, 3.25), ("D4", 3.5, 3.75), metronome=False
    ))

    assert simple(events) == [("C4", 0, 2), ("D4", 4, 2)]


def test_the_same_note_never_overlaps_itself_after_snapping():
    events = quantize(take(
        ("C4", 0.0, 0.40),              # acaba en la unidad 3,2 -> 3
        ("C4", 0.40, 0.60),             # empieza en la 3,2 -> 3
    ))

    for a, b in zip(events, events[1:]):
        assert a.start + a.duration <= b.start


def test_an_empty_take_has_no_events():
    assert quantize(take()) == []


def test_events_are_split_by_bar_and_clipped_at_the_barline():
    events = [
        NoteEvent("C4", 0, 4),
        NoteEvent("D4", 14, 6),         # cruza la barra del compás 1
        NoteEvent("E4", 20, 2),         # en el compás 2
    ]

    bars = split_into_bars(events, 16)

    assert [simple(b) for b in bars] == [
        [("C4", 0, 4), ("D4", 14, 2)],
        [("E4", 4, 2)],
    ]


def test_there_is_always_at_least_one_bar():
    assert split_into_bars([], 16) == [[]]


# --- Metrónomo --------------------------------------------------------------

def test_metronome_counts_beats_and_accents_the_first_of_each_bar(app):
    engine = FakeEngine()
    metronome = Metronome(engine)
    beats = []

    metronome.beat.connect(lambda n, deadline: beats.append(n))

    metronome.start(bpm=600, beats_per_bar=2)     # un pulso cada 0,1 s
    QTest.qWait(330)
    metronome.stop()

    assert beats[:4] == [0, 1, 2, 3]

    accent, normal = metronome._accent, metronome._normal

    played = [sample for sample, _ in engine.triggers]
    assert played[0] is accent and played[1] is normal
    assert played[2] is accent and played[3] is normal

    count = len(beats)
    QTest.qWait(250)
    assert len(beats) == count, "parado, no debe seguir sonando"


def test_metronome_deadlines_are_exact_multiples_of_a_beat(app):
    metronome = Metronome(FakeEngine())
    deadlines = []

    metronome.beat.connect(lambda n, deadline: deadlines.append(deadline))

    metronome.start(bpm=600)
    QTest.qWait(330)
    metronome.stop()

    gaps = [b - a for a, b in zip(deadlines, deadlines[1:])]

    assert all(abs(gap - 0.1) < 1e-9 for gap in gaps)


# --- Grabar en el pad -------------------------------------------------------

class Clock:
    """Reloj inventado: la prueba decide qué hora es."""

    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def pad(app, banks, monkeypatch):
    clock = Clock()
    monkeypatch.setattr(sample_pad, "_now", clock)

    engine = FakeEngine()
    name = "Marimba"

    widget = sample_pad.SamplePad(
        banks.catalog(name),
        engine,
        library=banks.library,
        current_name=name,
        loader=banks.catalog
    )
    widget.clock = clock
    widget.engine = engine
    widget.metronome_check.setChecked(False)
    widget.bpm_spin.setValue(BPM)
    widget.show()
    app.processEvents()

    yield widget

    widget.stop_recording()
    widget.hide()


def tap(pad, index, at, length):
    pad.clock.now = pad.clock.now if at is None else at
    pad.press_note(index)
    pad.clock.now = at + length
    pad.release_note(index)


def test_notes_played_while_recording_become_a_take(pad):
    pad.clock.now = 100.0
    pad.start_recording()

    tap(pad, 0, 100.5, 0.25)
    tap(pad, 1, 101.0, 0.25)

    pad.clock.now = 102.0
    pad.stop_recording()

    assert pad.take is not None
    assert len(pad.take.notes) == 2
    assert pad.send_button.isEnabled()
    assert pad.take.instrument == "Marimba"

    first = pad.take.notes[0]
    assert first.start == pytest.approx(0.5)
    assert first.end == pytest.approx(0.75)


def test_nothing_is_recorded_when_not_recording(pad):
    tap(pad, 0, 100.5, 0.25)

    assert pad.take is None
    assert not pad.send_button.isEnabled()


def test_a_note_still_held_when_you_stop_ends_at_the_stop(pad):
    pad.clock.now = 100.0
    pad.start_recording()

    pad.clock.now = 100.5
    pad.press_note(0)

    pad.clock.now = 101.5
    pad.stop_recording()

    note = pad.take.notes[0]
    assert (note.start, note.end) == (pytest.approx(0.5), pytest.approx(1.5))


def test_controls_are_locked_while_recording(pad):
    pad.start_recording()

    assert not pad.instrument_box.isEnabled()
    assert not pad.bpm_spin.isEnabled()

    pad.stop_recording()

    assert pad.instrument_box.isEnabled() and pad.bpm_spin.isEnabled()


def test_with_metronome_the_count_in_is_not_recorded(pad):
    pad.metronome_check.setChecked(True)
    pad.bpm_spin.setValue(300)                  # pulso = 0,2 s

    pad.start_recording()
    assert pad._rec_state == "counting"

    tap(pad, 0, pad.clock.now, 0.05)            # durante la cuenta atrás

    QTest.qWait(1100)                           # 4 pulsos: ~0,8 s
    assert pad._rec_state == "recording"

    tap(pad, 1, pad._rec_t0 + 0.2, 0.2)
    pad.clock.now = pad._rec_t0 + 1.0
    pad.stop_recording()

    assert [n.note for n in pad.take.notes] == [pad._note_name(1)]
    assert pad.take.notes[0].start == pytest.approx(0.2)


def test_stopping_during_the_count_in_cancels(pad):
    pad.metronome_check.setChecked(True)
    pad.start_recording()
    pad.stop_recording()

    assert pad.take is None
    assert not pad.metronome.running


def test_leaving_the_tab_stops_the_recording(pad):
    pad.start_recording()
    tap(pad, 0, 100.5, 0.2)

    pad.hide()

    assert pad._rec_state == "idle"
    assert pad.take is not None


# --- Pasar al Piano Roll ----------------------------------------------------

@pytest.fixture
def studio(app, banks):
    return PatternStudio(FakeEngine(), banks)


def recorded(instrument="Marimba", bars=1.5):
    notes = [
        ("C4", 0.0, 0.25), ("E4", 0.5, 0.75), ("G4", 1.0, 1.25),
    ]

    if bars > 1:
        notes.append(("C5", 2.5, 3.0))           # cae en el compás 2

    return Take(
        [RecordedNote(*n) for n in notes], bpm=BPM,
        instrument=instrument, metronome=True
    )


def test_a_take_becomes_a_new_track_and_new_patterns(studio):
    patterns_before = set(studio.song.patterns)
    events_before = {
        name: list(p.events) for name, p in studio.song.patterns.items()
    }
    arrangement_before = list(studio.song.arrangement)

    ok, message = studio.import_take(recorded())

    assert ok, message

    new = set(studio.song.patterns) - patterns_before
    assert len(new) == 2                          # dos compases

    track = len(studio.song.tracks) - 1
    assert studio.song.tracks[track].instrument == "Marimba"
    assert studio.active_track == track

    # Lo que ya había no se toca.
    for name, events in events_before.items():
        assert studio.song.patterns[name].events == events

    assert studio.song.arrangement[:len(arrangement_before)] == (
        arrangement_before
    )
    assert set(studio.song.arrangement[len(arrangement_before):]) == new

    notes = sorted(
        (e.note, e.start, e.track)
        for name in new
        for e in studio.song.patterns[name].events
    )

    assert notes == [
        ("C4", 0, track), ("C5", 4, track), ("E4", 4, track),
        ("G4", 8, track)
    ]


def test_the_imported_song_still_plays_and_exports(studio):
    from src.audio_exporter import render_song

    ok, _ = studio.import_take(recorded())
    assert ok

    audio, _rate = render_song(studio.song, studio.banks)

    assert len(audio) > 0 and abs(audio).max() > 0.01


def test_nothing_changes_when_there_is_no_room(studio):
    studio.song.patterns.update({
        letter: studio.song.patterns["A"].__class__(
            letter, [[] for _ in range(8)]
        )
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    })

    tracks = len(studio.song.tracks)

    ok, message = studio.import_take(recorded())

    assert not ok and "patrón" in message
    assert len(studio.song.tracks) == tracks


def test_an_empty_take_is_refused(studio):
    ok, _ = studio.import_take(Take([], bpm=BPM))

    assert not ok
