"""
Pruebas del pad de instrumentos: pulsar, mantener y soltar notas.

Corren sin pantalla (Qt "offscreen") y sin tarjeta de sonido:

    python -m pytest tests/test_sample_pad.py
"""

import os
import sys
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

try:
    import sounddevice  # noqa: F401
except OSError:
    # Sin PortAudio en esta máquina: un módulo vacío basta para importar
    # el motor; cada prueba pone el stream falso que necesita.
    sys.modules["sounddevice"] = types.ModuleType("sounddevice")

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QTabWidget, QWidget  # noqa: E402

import src.audio_engine as audio_engine  # noqa: E402
from src.instrument_library import discover_instruments  # noqa: E402
from src.paths import SAMPLES_DIR  # noqa: E402
from src.sample_catalog import load_instrument  # noqa: E402
from src.sample_pad import SamplePad  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def library():
    return discover_instruments(SAMPLES_DIR)


class FakeEngine:
    """Anota lo que el pad le pide, sin sonar."""

    def __init__(self):
        self.triggers = []
        self.releases = []
        self._next = 1

    def trigger(self, sample, velocity=1.0, duration=None, **options):
        voice_id = self._next
        self._next += 1

        self.triggers.append((sample, options, voice_id))

        return voice_id

    def release(self, voice_id):
        self.releases.append(voice_id)

        return True


class SilentStream:
    """Stream falso sin hilo: el callback lo llama la prueba."""

    def __init__(self, samplerate, channels, dtype, callback):
        self.active = False

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def close(self):
        pass


def make_pad(app, library, name, engine=None):
    engine = engine or FakeEngine()

    pad = SamplePad(
        load_instrument(library[name]),
        engine,
        library=library,
        current_name=name
    )

    tabs = QTabWidget()
    tabs.addTab(QWidget(), "otra")
    tabs.addTab(pad, "pad")
    tabs.resize(700, 500)
    tabs.show()
    tabs.setCurrentWidget(pad)
    tabs.activateWindow()
    QTest.qWaitForWindowActive(tabs)
    app.processEvents()

    return pad, tabs, engine


def test_sustained_note_is_released_when_the_key_is_lifted(app, library):
    pad, tabs, engine = make_pad(app, library, "Flauta")

    QTest.keyPress(tabs, Qt.Key_Q)

    assert len(engine.triggers) == 1
    options = engine.triggers[0][1]
    assert options["mode"] == "sostenido"
    assert options["loop"] is not None
    assert engine.releases == [], "no se suelta mientras la tecla sigue abajo"

    QTest.keyRelease(tabs, Qt.Key_Q)

    assert engine.releases == [engine.triggers[0][2]]


def test_percussive_instrument_sends_its_mode_to_the_engine(app, library):
    pad, tabs, engine = make_pad(app, library, "Kalimba")

    QTest.keyClick(tabs, Qt.Key_Q)

    assert engine.triggers[0][1]["mode"] == "percusivo"
    assert engine.triggers[0][1]["loop"] is None


def test_each_key_releases_its_own_voice(app, library):
    pad, tabs, engine = make_pad(app, library, "Flauta")

    QTest.keyPress(tabs, Qt.Key_Q)
    QTest.keyPress(tabs, Qt.Key_W)
    QTest.keyRelease(tabs, Qt.Key_Q)

    first, second = (trigger[2] for trigger in engine.triggers)

    assert engine.releases == [first]

    QTest.keyRelease(tabs, Qt.Key_W)

    assert engine.releases == [first, second]


def test_holding_a_key_does_not_retrigger(app, library):
    pad, tabs, engine = make_pad(app, library, "Flauta")

    QTest.keyPress(tabs, Qt.Key_Q)
    QTest.keyPress(tabs, Qt.Key_Q)
    QTest.keyPress(tabs, Qt.Key_Q)

    assert len(engine.triggers) == 1

    QTest.keyRelease(tabs, Qt.Key_Q)


def test_button_stays_down_while_the_key_is_held(app, library):
    pad, tabs, engine = make_pad(app, library, "Flauta")

    QTest.keyPress(tabs, Qt.Key_Q)
    QTest.qWait(250)

    assert pad.buttons[0].isDown()

    QTest.keyRelease(tabs, Qt.Key_Q)
    QTest.qWait(50)

    assert not pad.buttons[0].isDown()


def test_mouse_press_and_release(app, library):
    pad, tabs, engine = make_pad(app, library, "Flauta")

    QTest.mousePress(pad.buttons[2], Qt.LeftButton)

    assert len(engine.triggers) == 1
    assert engine.releases == []

    QTest.mouseRelease(pad.buttons[2], Qt.LeftButton)

    assert engine.releases == [engine.triggers[0][2]]


def test_changing_tab_releases_held_notes(app, library):
    pad, tabs, engine = make_pad(app, library, "Flauta")

    QTest.keyPress(tabs, Qt.Key_Q)

    tabs.setCurrentIndex(0)
    app.processEvents()

    assert engine.releases == [engine.triggers[0][2]]
    assert not pad._held and not pad._key_down


def test_changing_instrument_releases_held_notes(app, library):
    pad, tabs, engine = make_pad(app, library, "Flauta")

    QTest.keyPress(tabs, Qt.Key_Q)

    pad.instrument_box.setCurrentText("Kalimba")
    app.processEvents()

    assert engine.releases == [engine.triggers[0][2]]

    # La misma letra ahora toca la kalimba.
    QTest.keyClick(tabs, Qt.Key_Q)

    assert engine.triggers[-1][1]["mode"] == "percusivo"


def test_letters_do_not_play_on_other_tabs(app, library):
    pad, tabs, engine = make_pad(app, library, "Flauta")

    tabs.setCurrentIndex(0)
    app.processEvents()

    QTest.keyClick(tabs, Qt.Key_Q)

    assert engine.triggers == []


def test_with_the_real_engine_a_held_note_outlasts_its_sample(
    app, library, monkeypatch
):
    monkeypatch.setattr(audio_engine, "sd", types.SimpleNamespace(
        OutputStream=SilentStream,
        PortAudioError=Exception,
        CallbackStop=Exception
    ))

    engine = audio_engine.AudioEngine()
    pad, tabs, engine = make_pad(app, library, "Flauta", engine)

    QTest.keyPress(tabs, Qt.Key_Q)

    def render(seconds, block=512):
        for _ in range(int(seconds * 44100 / block)):
            engine._audio_callback(
                np.zeros((block, 2), np.float32), block, None, None
            )

    render(6.0)    # el sample de la flauta dura 2,2 s

    assert len(engine.voices) == 1, "la nota debía seguir sonando"

    QTest.keyRelease(tabs, Qt.Key_Q)

    render(0.5)

    assert engine.voices == [], "al soltar la nota tiene que apagarse"

    engine.stop()
