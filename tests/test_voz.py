"""
Pruebas de la voz: el lector de letras, el sintetizador de vocales y
consonantes, y su integración como instrumento con letra por nota.

    python -m pytest tests/test_voz.py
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

from src.audio_exporter import render_song
from src.audio_utils import held_note_audio
from src.instrument_banks import InstrumentBanks
from src.instrument_library import discover_instruments
from src.lyrics import (
    assign_lyrics, normalize_syllable, parse_syllable, split_lyrics
)
from src.paths import SAMPLES_DIR
from src.pattern import NoteEvent, Pattern, Song, Track
from src.voice_bank import _synthesize, default_catalog, syllable_sample
from src.voice_synth import (
    lead_seconds,
    CONSONANTS,
    LOOP_END,
    LOOP_START,
    SAMPLE_RATE,
    VOWELS,
    make_syllable_note,
    make_vowel_note,
)


# --- Letras -----------------------------------------------------------------

def test_romaji_hiragana_and_katakana_give_the_same_syllable():
    assert normalize_syllable("ka") == "ka"
    assert normalize_syllable("か") == normalize_syllable("カ") == "ka"
    assert normalize_syllable("し") == "shi"
    assert normalize_syllable("si") == "shi"
    assert normalize_syllable("ツ") == "tsu"
    assert normalize_syllable("きゃ") == "kya"
    assert normalize_syllable("を") == "o"
    assert normalize_syllable("KA") == "ka"


def test_syllables_split_into_consonant_and_vowel():
    assert parse_syllable("a") == ("", "a")
    assert parse_syllable("ka") == ("k", "a")
    assert parse_syllable("shi") == ("sh", "i")
    assert parse_syllable("kyo") == ("ky", "o")
    assert parse_syllable("ん") == ("n", None)


@pytest.mark.parametrize("bad", ["", " ", "yi", "wu", "xa", "kk", "hola", "ぁ"])
def test_syllables_that_do_not_exist_are_rejected(bad):
    with pytest.raises(ValueError):
        normalize_syllable(bad)


def test_lyrics_are_split_from_spaces_or_from_kana():
    assert split_lyrics("ha ru no hi") == ["ha", "ru", "no", "hi"]
    assert split_lyrics("はるのひ") == ["ha", "ru", "no", "hi"]
    assert split_lyrics("きゃ しゅ") == ["kya", "shu"]
    assert split_lyrics("さくら sa ku ra") == ["sa", "ku", "ra"] * 2


def test_a_long_vowel_repeats_the_previous_vowel():
    assert split_lyrics("ka -") == ["ka", "a"]
    assert split_lyrics("かー") == ["ka", "a"]
    assert split_lyrics("shi ー ー") == ["shi", "i", "i"]

    with pytest.raises(ValueError):
        split_lyrics("- ka")


def test_assign_lyrics_goes_in_time_order_and_reports_what_is_left():
    events = [
        NoteEvent("E4", 4), NoteEvent("C4", 0), NoteEvent("D4", 2)
    ]

    assert assign_lyrics(events, ["ka", "shi"]) == (2, 1, 0)
    assert [(e.note, e.lyric) for e in events if e.lyric] == [
        ("C4", "ka"), ("D4", "shi")
    ]
    assert events[0].lyric == ""

    assert assign_lyrics(events, ["a", "i", "u", "e"]) == (3, 0, 1)


def test_a_note_keeps_its_lyric_in_canonical_form():
    assert NoteEvent("C4", 0, 1, 1.0, 0, "か").lyric == "ka"

    with pytest.raises(ValueError):
        NoteEvent("C4", 0, 1, 1.0, 0, "xyz")


# --- Sintetizador -----------------------------------------------------------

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


def band_db(audio, low, high, start=None, end=None):
    seg = steady(audio) if start is None else audio[
        int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)
    ]
    power = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2
    freqs = np.fft.rfftfreq(len(seg), 1 / SAMPLE_RATE)

    return 10 * np.log10(power[(freqs >= low) & (freqs < high)].sum() + 1e-9)


@pytest.mark.parametrize("midi", [48, 57, 60, 72, 84])
def test_every_note_has_its_pitch(midi):
    expected = 440 * 2 ** ((midi - 69) / 12)

    # El vibrato y el deslizamiento mueven la afinación unos cents, no
    # más de un cuarto de tono.
    assert frequency(make_vowel_note(midi)) == pytest.approx(
        expected, rel=0.015
    )


def test_a_consonant_does_not_change_the_pitch_of_the_vowel():
    assert frequency(make_syllable_note(60, "k", "a")) == pytest.approx(
        frequency(make_vowel_note(60)), rel=0.01
    )


def test_the_voice_is_deterministic():
    assert np.array_equal(make_vowel_note(60), make_vowel_note(60))
    assert np.array_equal(
        make_syllable_note(60, "sh", "i"), make_syllable_note(60, "sh", "i")
    )


def test_vowels_differ_where_their_formants_are():
    notes = {v: make_vowel_note(57, v) for v in VOWELS}

    def high_over_low(v):
        # Energía de F2 de la "i" frente a la de F1 de la "a".
        return band_db(notes[v], 1600, 2700) - band_db(notes[v], 450, 1000)

    assert high_over_low("i") > high_over_low("a") + 15
    assert high_over_low("i") > high_over_low("o") + 15
    assert high_over_low("e") > high_over_low("a")

    for v in ("i", "u"):
        low = band_db(notes[v], 200, 450) - band_db(notes[v], 450, 1000)
        a_low = (
            band_db(notes["a"], 200, 450) - band_db(notes["a"], 450, 1000)
        )

        assert low > a_low + 10

    assert band_db(notes["o"], 2700, 3500) < band_db(
        notes["o"], 450, 1000
    ) - 20


def test_the_same_vowel_follows_any_consonant():
    # Pasada la consonante, la vocal es la misma que sin ella.
    plain = make_vowel_note(57, "a")

    for consonant in ("k", "s", "m", "r", "ch"):
        sung = make_syllable_note(57, consonant, "a")

        for low, high in ((450, 1000), (1000, 1600)):
            assert band_db(sung, low, high) == pytest.approx(
                band_db(plain, low, high), abs=3
            )


def test_s_is_a_burst_of_treble_before_the_vowel():
    s = make_syllable_note(57, "s", "a")
    plain = make_vowel_note(57, "a")

    first = (0.02, 0.11)

    assert band_db(s, 5000, 9000, *first) > band_db(s, 300, 1000, *first) + 6
    assert band_db(s, 5000, 9000, *first) > band_db(
        plain, 5000, 9000, *first
    ) + 20


def test_voiceless_consonants_start_in_silence_and_voiced_ones_hum():
    def early_level(consonant, vowel="a"):
        audio = make_syllable_note(57, consonant, vowel)

        return np.sqrt(np.mean(audio[:int(0.025 * SAMPLE_RATE)] ** 2))

    # Una "k" empieza con el cierre de la boca (silencio); una "m" ya
    # suena porque lleva voz desde el primer instante.
    assert early_level("k") < 0.003
    assert early_level("m") > 0.01
    assert early_level("m") > 5 * early_level("k")


def test_the_nasal_alone_has_nothing_above_the_nasal_formants():
    n = make_syllable_note(57, "n", None)

    assert band_db(n, 200, 450) > band_db(n, 3000, 6000) + 25


def test_every_consonant_makes_clean_audio_in_every_register():
    for consonant in list(CONSONANTS) + ["ky", "ny"]:
        for midi in (48, 84):
            audio = make_syllable_note(midi, consonant, "o")

            assert np.isfinite(audio).all()
            assert np.abs(audio).max() <= 0.8 + 1e-6
            assert abs(audio[0]) < 0.05 and abs(audio[-1]) < 0.01
            assert np.sqrt(np.mean(steady(audio) ** 2)) == pytest.approx(
                0.16, rel=0.05
            )


def test_a_high_note_does_not_go_dull():
    audio = make_vowel_note(84)

    assert np.sqrt(np.mean(steady(audio) ** 2)) == pytest.approx(
        0.16, rel=0.05
    )


def test_the_steady_part_is_stable_so_holding_a_note_has_no_clicks():
    for consonant in ("", "k", "s"):
        audio = make_syllable_note(60, consonant, "a")
        start = int(LOOP_START * SAMPLE_RATE)
        end = int(LOOP_END * SAMPLE_RATE)

        # Mismo volumen al principio y al final del trozo que se repite,
        # para que el bucle no "respire".
        before = np.sqrt(np.mean(audio[start:start + 4000] ** 2))
        after = np.sqrt(np.mean(audio[end - 4000:end] ** 2))

        assert after == pytest.approx(before, rel=0.15)

        # Y mantenida mucho más tiempo que la nota, tal como la repite
        # el motor, no se oye ningún salto.
        held = held_note_audio(
            np.repeat(audio[:, None], 2, axis=1),
            SAMPLE_RATE, 6.0, 0.18, (LOOP_START, LOOP_END)
        )[:, 0]
        steps = np.abs(np.diff(held[SAMPLE_RATE:5 * SAMPLE_RATE]))

        assert steps.max() < 6 * steps.mean() + 0.02


# --- Instrumento ------------------------------------------------------------

@pytest.fixture(scope="module")
def banks():
    return InstrumentBanks(discover_instruments(SAMPLES_DIR))


def test_the_voice_is_a_sustained_instrument_without_wav_files(banks):
    assert "Nemu" in banks.names()
    assert banks.is_voice("Nemu") and not banks.is_voice("Flauta")

    folder = SAMPLES_DIR / "nemu"
    config = json.loads((folder / "instrumento.json").read_text("utf-8"))

    assert not list(folder.glob("*.wav"))
    assert config["modo"] == "sostenido"
    assert config["bucle"][0] == pytest.approx(LOOP_START, abs=1e-3)
    assert config["bucle"][1] == pytest.approx(LOOP_END, abs=1e-3)


def test_the_catalog_has_every_note_with_the_vowel_a():
    catalog = default_catalog()

    assert len(catalog) == 37
    assert catalog[0]["note"] == "C" and catalog[0]["octave"] == 3
    assert catalog[-1]["note"] == "C" and catalog[-1]["octave"] == 6
    assert catalog[0]["sample"].channels == 2


def test_a_note_with_lyric_gets_its_own_sample(banks):
    plain = banks.voice("Nemu", "C4")
    ka = banks.voice("Nemu", "C4", "か")
    ka_again = banks.voice("Nemu", "C4", "ka")

    assert plain.mode == ka.mode == "sostenido"
    assert ka.loop == plain.loop
    assert ka.sample is ka_again.sample                  # una sola vez
    assert not np.array_equal(plain.sample.audio, ka.sample.audio)


def test_other_instruments_ignore_the_lyric(banks):
    assert (
        banks.voice("Flauta", "C4", "ka").sample
        is banks.voice("Flauta", "C4").sample
    )


def test_a_song_with_lyrics_renders_the_syllables(banks):
    def render(lyric):
        pattern = Pattern(
            "A", [[] for _ in range(8)],
            events=[NoteEvent("C4", 0, 8, 1.0, 0, lyric)]
        )
        song = Song(
            "t", 120, {"A": pattern}, ["A"], tracks=[Track("Nemu", "Nemu")]
        )

        return render_song(song, banks)[0]

    a, shi = render(""), render("shi")

    def treble_early(audio):
        return band_db(audio[:, 0], 2500, 7000, 0.0, 0.12)

    # "shi" empieza con un siseo de agudos que la "a" sola no tiene.
    assert treble_early(shi) > treble_early(a) + 10


def test_the_synthesized_sample_is_cached():
    assert syllable_sample(60, "ka") is syllable_sample(60, "ka")


# --- Piano Roll, guardado y reproductor --------------------------------------

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

from src.pattern_player import PatternPlayer  # noqa: E402
from src.pattern_studio import PatternStudio  # noqa: E402
from src.piano_roll import PianoRoll  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class FakeEngine:
    def __init__(self):
        self.triggered = []

    def trigger(self, sample, velocity=1.0, duration=None, **options):
        self.triggered.append(sample.name)

        return len(self.triggered)

    def release(self, voice_id):
        return True

    def stop(self):
        pass


@pytest.fixture()
def studio(app, banks):
    studio = PatternStudio(FakeEngine(), banks)
    studio.change_track_instrument("Nemu")

    return studio


def add_notes(studio, notes):
    pattern = studio.song.patterns[studio.current_pattern]

    # El proyecto nuevo trae notas de ejemplo: se parte de un patrón
    # vacío para contar solo las del test.
    pattern.events.clear()

    for start, note in notes:
        pattern.events.append(
            NoteEvent(note, start, 2, 1.0, studio.active_track)
        )

    return pattern


def test_a_single_note_lyric_is_set_and_validated(app, studio):
    roll = PianoRoll(studio)
    pattern = add_notes(studio, [(0, "C4")])
    event = pattern.events[-1]

    assert roll.set_note_lyric(event, "しゃ") is None
    assert event.lyric == "sha"

    assert "no es una sílaba" in roll.set_note_lyric(event, "xyz")
    assert event.lyric == "sha"                    # no se pierde la anterior

    assert roll.set_note_lyric(event, "") is None
    assert event.lyric == ""


def test_the_lyrics_button_fills_the_active_track_in_order(app, studio):
    roll = PianoRoll(studio)
    roll.refresh()

    pattern = add_notes(studio, [(4, "E4"), (0, "C4"), (2, "D4")])
    other = NoteEvent("C4", 0, 2, 1.0, 1)             # otra pista
    pattern.events.append(other)

    message, ok = roll.apply_lyrics("ha ru no")

    assert ok and "3 sílabas" in message
    by_start = sorted(
        (e for e in pattern.events if e.track == studio.active_track),
        key=lambda e: e.start
    )
    assert [e.lyric for e in by_start] == ["ha", "ru", "no"]
    assert other.lyric == ""

    message, ok = roll.apply_lyrics("a i u e")
    assert ok and "Sobran 1" in message

    message, ok = roll.apply_lyrics("xyz")
    assert not ok


def test_the_lyric_is_saved_and_old_projects_load_without_it(
    app, studio, tmp_path, monkeypatch
):
    add_notes(studio, [(0, "C4")]).events[-1].lyric = "ka"

    path = str(tmp_path / "p.json")
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: (path, ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        lambda *a, **k: (path, ""))

    studio.save_project()

    saved = json.loads(open(path, encoding="utf-8").read())
    events = saved["patterns"][studio.current_pattern]["events"]

    assert {"note": "C4", "start": 0, "duration": 2, "velocity": 1.0,
            "track": studio.active_track, "lyric": "ka"} in events

    studio.song.patterns[studio.current_pattern].events.clear()
    studio.load_project()

    loaded = studio.song.patterns[studio.current_pattern].events
    assert [e.lyric for e in loaded] == ["ka"]

    # Una nota sin letra no escribe la clave: los proyectos sin voz
    # quedan exactamente como antes.
    loaded[0].lyric = ""
    studio.save_project()
    saved = json.loads(open(path, encoding="utf-8").read())

    assert all(
        "lyric" not in e
        for e in saved["patterns"][studio.current_pattern]["events"]
    )

    # Una letra rota en el archivo se rechaza.
    saved["patterns"][studio.current_pattern]["events"][0]["lyric"] = "xyz"

    with pytest.raises(ValueError):
        studio.build_song_from_data(saved)


def test_splitting_a_note_keeps_its_lyric(app, studio):
    pattern = add_notes(studio, [(0, "C4")])
    pattern.events[-1].duration = 8
    pattern.events[-1].lyric = "mi"

    # Quitar un paso del medio parte la nota en dos trozos.
    studio._toggle_step_event(pattern, "C4", 2)

    pieces = [e for e in pattern.events if e.note == "C4"]

    assert len(pieces) == 2
    assert all(e.lyric == "mi" for e in pieces)


def test_the_player_prepares_the_syllables_before_starting(app, studio):
    pattern = add_notes(studio, [(0, "C4"), (2, "D4")])
    pattern.events[-2].lyric = "ta"
    pattern.events[-1].lyric = "ko"

    engine = FakeEngine()
    player = PatternPlayer(engine, studio.banks)

    _synthesize.cache_clear()
    player.start(studio.song)

    # La segunda sílaba ya estaba sintetizada antes del primer tick: no
    # hay que esperar a media canción, que retrasaría las notas.
    assert _synthesize.cache_info().currsize == 2

    QTest.qWait(400)
    player.stop()

    assert any("ta" in name for name in engine.triggered)
    assert any("ko" in name for name in engine.triggered)


# --- Consonantes: timbre y adelanto -----------------------------------------

def centroid(audio, start, end):
    seg = audio[int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)]
    power = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2
    freqs = np.fft.rfftfreq(len(seg), 1 / SAMPLE_RATE)

    return float((freqs * power).sum() / power.sum())


def test_the_burst_of_a_k_follows_the_next_vowel():
    # Antes de "i" la ráfaga es más aguda que antes de "o": es la pista
    # con la que se distingue "ki" de "ko" aunque se oiga solo la ráfaga.
    ki = make_syllable_note(57, "k", "i")
    ko = make_syllable_note(57, "k", "o")

    assert centroid(ki, 0.030, 0.045) > centroid(ko, 0.030, 0.045) + 500


def test_nasals_and_voiced_stops_are_a_closed_mouth_hum():
    a = make_vowel_note(57, "a")

    for consonant in ("m", "n", "b", "d", "g"):
        syllable = make_syllable_note(57, consonant, "a")

        # Mientras la boca está cerrada casi no hay agudos: casi todo es
        # zumbido grave. Con la vocal abierta, no.
        closed = band_db(syllable, 100, 800, 0.003, 0.018) - band_db(
            syllable, 2500, 6000, 0.003, 0.018
        )
        open_mouth = band_db(a, 100, 800, 0.2, 0.215) - band_db(
            a, 2500, 6000, 0.2, 0.215
        )

        assert closed > open_mouth + 12, consonant


def test_the_nasal_has_a_gap_where_the_air_goes_through_the_nose():
    m = make_syllable_note(48, "m", "a")        # grave: hay armónicos
    n = make_syllable_note(48, "n", None)

    # La "m" tiene su hueco cerca de 1,1 kHz: ahí hay menos energía que
    # en los 400 Hz de debajo y que en los 800 Hz de encima de su
    # primer resonador... se compara con la misma banda de una "a".
    a = make_vowel_note(48, "a")

    assert band_db(m, 900, 1300, 0.01, 0.06) - band_db(
        m, 150, 450, 0.01, 0.06
    ) < band_db(a, 900, 1300, 0.2, 0.25) - band_db(
        a, 150, 450, 0.2, 0.25
    ) - 10
    assert n.shape == make_vowel_note(48, "a").shape


def test_each_syllable_knows_how_long_until_its_vowel():
    assert lead_seconds("", "a") == 0
    assert lead_seconds("n", None) == 0                # la ん suelta
    assert lead_seconds("k", "a") == pytest.approx(0.085)
    assert lead_seconds("s", "a") > lead_seconds("k", "a")
    assert lead_seconds("ky", "a") == pytest.approx(0.085 + 0.05)


def test_only_the_voice_with_a_syllable_has_a_lead(banks):
    assert banks.lead("Nemu", "sa") == pytest.approx(0.12)
    assert banks.lead("Nemu", "a") == 0
    assert banks.lead("Nemu", "") == 0
    assert banks.lead("Flauta", "sa") == 0


class TimedEngine(FakeEngine):
    """Anota cuándo suena y se suelta cada cosa."""

    def __init__(self):
        super().__init__()
        self.t0 = None
        self.times = {}
        self.releases = []

    def trigger(self, sample, velocity=1.0, duration=None, **options):
        import time

        self.times.setdefault(sample.name, time.perf_counter())

        return super().trigger(sample, velocity, duration, **options)

    def release(self, voice_id):
        import time

        self.releases.append((voice_id, time.perf_counter()))

        return True


def test_the_vowel_lands_on_the_beat_whatever_the_consonant(app, studio):
    # "sa" (consonante larga) y "a" (sin consonante) en el mismo tiempo:
    # la "s" empieza antes y las dos vocales llegan a la vez.
    studio.song.bpm = 120
    pattern = add_notes(studio, [(0, "C4"), (0, "E4")])
    pattern.events[-2].lyric = "sa"
    pattern.events[-1].lyric = "a"

    engine = TimedEngine()
    player = PatternPlayer(engine, studio.banks)
    player.start(studio.song)

    QTest.qWait(300)
    player.stop()

    sa = engine.times["voz_sa_C4"]
    a = engine.times["voz_a_E4"]

    assert a - sa == pytest.approx(0.12, abs=0.03)


def test_a_song_without_voice_is_not_delayed(app, banks):
    song = make_voice_free_song()
    engine = TimedEngine()
    player = PatternPlayer(engine, banks)

    import time

    banks.voice("Flauta", "C4")                  # carga lazy: fuera del reloj

    t0 = time.perf_counter()
    player.start(song)
    player.stop()

    assert engine.times and min(engine.times.values()) - t0 < 0.02


def make_voice_free_song():
    pattern = Pattern(
        "A", [[] for _ in range(8)], events=[NoteEvent("C4", 0, 2, 1.0, 0)]
    )

    return Song("t", 120, {"A": pattern}, ["A"],
                tracks=[Track("Flauta", "Flauta")])


def test_the_note_keeps_its_end_when_it_starts_early(app, studio):
    studio.song.bpm = 120
    pattern = add_notes(studio, [(0, "C4")])
    pattern.events[-1].lyric = "ka"
    pattern.events[-1].duration = 4                      # 0,5 s

    engine = TimedEngine()
    player = PatternPlayer(engine, studio.banks)
    player.start(studio.song)

    QTest.qWait(900)
    player.stop()

    started = engine.times["voz_ka_C4"]
    released = [t for _, t in engine.releases if t - started < 5]

    # La sílaba empezó 0,085 s antes del tiempo y la nota acaba donde
    # debe: suena duración + adelanto.
    assert released
    assert released[0] - started == pytest.approx(0.5 + 0.085, abs=0.04)


def onset_lag(first, second):
    """Muestras que `second` va retrasado respecto a `first` (FFT)."""

    n = 1 << 18
    a = first[:n, 0]
    b = second[:n, 0]
    spec = np.fft.rfft(a, 2 * n).conj() * np.fft.rfft(b, 2 * n)

    return int(np.argmax(np.fft.irfft(spec)))


def test_the_export_also_moves_the_vowel_onto_the_beat(banks):
    def render(events):
        pattern = Pattern("A", [[] for _ in range(8)], events=events)
        song = Song(
            "t", 120, {"A": pattern}, ["A"],
            tracks=[Track("Nemu", "Nemu"), Track("Nemu 2", "Nemu")]
        )

        return render_song(song, banks)[0]

    alone = render([NoteEvent("C4", 0, 4, 1.0, 0, "a")])

    # Con una "sa" casi muda al lado, todo se retrasa 0,12 s: la "a"
    # llega 0,12 s después, justo cuando la "s" deja paso a su vocal.
    with_sa = render([
        NoteEvent("C4", 0, 4, 1.0, 0, "a"),
        NoteEvent("E4", 0, 4, 0.001, 1, "sa"),
    ])

    assert onset_lag(alone, with_sa) == pytest.approx(
        0.12 * SAMPLE_RATE, abs=30
    )


def test_m_and_n_are_clearly_different_before_the_vowel():
    # Antes sonaban casi igual (zumbido grave en las dos). La "n" cierra
    # con la lengua, así que conserva agudos que la "m", de labios
    # cerrados, no tiene: se oye más brillante.
    def treble_over_hum(audio, start, end):
        return band_db(audio, 1500, 3200, start, end) - band_db(
            audio, 150, 500, start, end
        )

    for vowel in "aiuo":
        for midi in (52, 60):
            m = make_syllable_note(midi, "m", vowel)
            n = make_syllable_note(midi, "n", vowel)

            # En el zumbido la diferencia es grande; en la transición se
            # reduce porque las dos van hacia la misma vocal (y ante "i"
            # casi al mismo sitio), pero sigue ahí.
            for window, margin in (((0.02, 0.06), 8), ((0.07, 0.10), 4)):
                assert treble_over_hum(n, *window) > treble_over_hum(
                    m, *window
                ) + margin, (vowel, midi, window)


def test_projects_saved_with_the_old_name_load_with_the_new_one(
    app, banks
):
    # La voz se llamó "Voz" hasta tener nombre propio. Si no se
    # reconociera, esas pistas caerían al instrumento predeterminado y
    # la canción sonaría con otro timbre sin avisar.
    assert banks.canonical("Voz") == "Nemu"
    assert banks.is_voice("Voz")

    studio = PatternStudio(FakeEngine(), banks)
    song = studio.build_song_from_data({
        "version": 3, "title": "viejo", "bpm": 100,
        "tracks": [{"name": "Voz", "instrument": "Voz"}],
        "arrangement": ["A"],
        "patterns": {"A": {"steps": [[], []], "events": []}},
    })

    assert song.tracks[0].instrument == "Nemu"
