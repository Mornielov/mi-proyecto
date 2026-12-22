"""
Pruebas del motor de audio con un stream falso, sin tarjeta de sonido.

El stream falso imita lo que importa de PortAudio: el callback corre en
otro hilo y, tras CallbackStop, el stream sigue "activo" un momento
mientras vacía sus buffers. Se ejecutan con:

    python -m pytest tests/test_audio_engine.py
"""

import sys
import threading
import time
from pathlib import Path

import numpy as np


RATE = 44100
DRAIN_SECONDS = 0.15


class FakeSoundDevice:
    """Hace de módulo `sounddevice`."""

    class CallbackStop(Exception):
        pass

    class PortAudioError(Exception):
        pass

    class OutputStream:
        def __init__(self, samplerate, channels, dtype, callback):
            self.callback = callback
            self.channels = channels
            self.running = False
            self.active_until = 0.0
            self.thread = None

        @property
        def active(self):
            return (
                self.running
                or time.perf_counter() < self.active_until
            )

        def start(self):
            # PortAudio rechaza arrancar un stream que sigue activo.
            if self.active:
                raise FakeSoundDevice.PortAudioError("stream activo")

            self.running = True
            self.thread = threading.Thread(
                target=self._loop,
                daemon=True
            )
            self.thread.start()

        def _loop(self):
            while self.running:
                block = np.zeros((512, self.channels), np.float32)

                try:
                    self.callback(block, 512, None, None)

                except FakeSoundDevice.CallbackStop:
                    self.running = False
                    self.active_until = (
                        time.perf_counter() + DRAIN_SECONDS
                    )
                    return

                time.sleep(512 / RATE)

        def stop(self):
            self.running = False

            if self.thread is not None:
                self.thread.join()

            while self.active:
                time.sleep(0.005)

        def close(self):
            pass


# Si esta máquina no tiene PortAudio (un servidor sin sonido, por
# ejemplo), importar sounddevice falla; el stream falso lo sustituye
# para poder importar el motor. Con PortAudio se usa el módulo real y la
# prueba solo cambia su `sd` por el falso.
try:
    import sounddevice  # noqa: F401
except OSError:
    sys.modules["sounddevice"] = FakeSoundDevice

import src.audio_engine as audio_engine  # noqa: E402
from src.sample_manager import AudioSample  # noqa: E402


def make_sample(seconds):
    t = np.arange(int(RATE * seconds)) / RATE
    tone = (0.3 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)

    return AudioSample(
        name="tono.wav",
        path=Path("tono.wav"),
        audio=np.column_stack([tone, tone]),
        sample_rate=RATE,
        channels=2,
        frames=len(tone),
        duration=seconds
    )


def test_note_pressed_while_the_stream_drains_is_played(monkeypatch):
    """
    Una nota pulsada justo cuando acaba la anterior (el stream aún está
    vaciando sus buffers) tiene que sonar, no quedarse esperando.
    """

    monkeypatch.setattr(audio_engine, "sd", FakeSoundDevice)

    sample = make_sample(0.3)

    for wait_after_end in (0.01, 0.05, 0.10, 0.30):

        engine = audio_engine.AudioEngine()
        engine.trigger(sample)

        while engine.voices:
            time.sleep(0.002)

        time.sleep(wait_after_end)

        engine.trigger(sample)

        # Tiempo de sobra para tocar la nota entera (0,3 s) y vaciar.
        time.sleep(0.9)

        assert engine.voices == [], (
            f"la nota pulsada {wait_after_end * 1000:.0f} ms después "
            "del final no llegó a sonar"
        )

        engine.stop()
