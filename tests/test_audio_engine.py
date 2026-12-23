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


def test_stream_stays_running_and_outputs_silence_when_idle(monkeypatch):
    """
    Al acabar las notas el stream no se para: sigue abierto y emite
    silencio, y una nota nueva suena sin tener que reiniciarlo.
    """

    monkeypatch.setattr(audio_engine, "sd", FakeSoundDevice)

    engine = audio_engine.AudioEngine()
    engine.trigger(make_sample(0.2))

    stream = engine.stream
    starts = []
    original_start = stream.start

    def counting_start():
        starts.append(1)
        original_start()

    stream.start = counting_start

    while engine.voices:
        time.sleep(0.002)

    time.sleep(0.4)

    assert stream.active, "el stream no debe pararse al quedar sin voces"

    block = np.ones((512, 2), np.float32)
    engine._audio_callback(block, 512, None, None)
    assert not block.any(), "sin voces tiene que salir silencio"

    engine.trigger(make_sample(0.2))
    time.sleep(0.05)

    assert starts == [], "no debía hacer falta reiniciar el stream"
    assert engine.voices

    engine.stop()


def test_pause_freezes_voices_and_resume_continues(monkeypatch):
    monkeypatch.setattr(audio_engine, "sd", FakeSoundDevice)

    engine = audio_engine.AudioEngine()
    engine.trigger(make_sample(1.0))
    time.sleep(0.1)

    engine.pause()
    assert engine.paused

    position = engine.voices[0]["position"]
    time.sleep(0.2)

    assert engine.voices[0]["position"] == position

    engine.resume()
    time.sleep(0.1)

    assert not engine.paused
    assert engine.voices[0]["position"] > position

    engine.stop()


def test_pause_with_nothing_playing_does_not_stay_paused(monkeypatch):
    monkeypatch.setattr(audio_engine, "sd", FakeSoundDevice)

    engine = audio_engine.AudioEngine()
    engine.trigger(make_sample(0.1))

    while engine.voices:
        time.sleep(0.002)

    engine.pause()

    assert not engine.paused

    engine.stop()


# ---------------------------------------------------------
# NOTAS SOSTENIDAS: bucle y caída al soltar
# ---------------------------------------------------------

class ManualSoundDevice:
    """
    sounddevice falso sin hilo de audio: la prueba llama al callback ella
    misma, bloque a bloque, así el resultado es exacto y no depende del
    reloj.
    """

    CallbackStop = FakeSoundDevice.CallbackStop
    PortAudioError = FakeSoundDevice.PortAudioError

    class OutputStream:
        def __init__(self, samplerate, channels, dtype, callback):
            self.active = False

        def start(self):
            self.active = True

        def stop(self):
            self.active = False

        def close(self):
            pass


def render(engine, seconds, block=512):
    """Saca `seconds` de audio del motor, bloque a bloque."""

    blocks = []

    for _ in range(int(seconds * RATE / block)):
        out = np.zeros((block, 2), np.float32)
        engine._audio_callback(out, block, None, None)
        blocks.append(out)

    return np.concatenate(blocks)[:, 0]


def make_steady_sample(frequency=330.0, seconds=2.0):
    """Nota con ataque, tramo estable con vibrato lento y caída final."""

    t = np.arange(int(RATE * seconds)) / RATE

    cents = 6 * np.sin(2 * np.pi * 5.0 * t) * np.clip((t - 0.3) / 0.3, 0, 1)
    phase = 2 * np.pi * np.cumsum(frequency * 2 ** (cents / 1200)) / RATE

    tone = (
        np.sin(phase) + 0.4 * np.sin(2 * phase) + 0.15 * np.sin(3 * phase)
    ) * 0.25

    envelope = (1 - np.exp(-t / 0.05)) * np.clip((seconds - t) / 0.3, 0, 1)

    tone = (tone * envelope).astype(np.float32)

    return AudioSample(
        name="sostenido.wav",
        path=Path("sostenido.wav"),
        audio=np.column_stack([tone, tone]),
        sample_rate=RATE,
        channels=2,
        frames=len(tone),
        duration=seconds
    )


def new_engine(monkeypatch):
    monkeypatch.setattr(audio_engine, "sd", ManualSoundDevice)

    return audio_engine.AudioEngine()


def test_held_note_outlasts_the_sample_without_clicks_or_dips(monkeypatch):
    engine = new_engine(monkeypatch)
    sample = make_steady_sample()

    engine.trigger(sample, mode="sostenido", loop=(0.5, 1.43))

    audio = render(engine, 6.0)       # el sample dura 2 s

    held = audio[int(2.2 * RATE):]    # solo lo que viene después de él

    assert len(engine.voices) == 1, "la voz debía seguir sonando"
    assert abs(held).max() > 0.2

    # Sin bache de volumen en los empalmes: el pico por ventana de 20 ms
    # se mantiene dentro de un margen estrecho.
    window = int(0.02 * RATE)
    peaks = np.array([
        abs(held[i:i + window]).max()
        for i in range(0, len(held) - window, window)
    ])

    assert peaks.min() > 0.97 * peaks.max(), (peaks.min(), peaks.max())

    # Sin chasquidos: ningún salto entre muestras vecinas es mucho mayor
    # que el de la propia onda.
    jumps = abs(np.diff(held))
    typical = np.percentile(jumps, 99)

    assert jumps.max() < 2.0 * typical, (jumps.max(), typical)


def test_release_fades_to_silence_and_removes_the_voice(monkeypatch):
    engine = new_engine(monkeypatch)

    voice_id = engine.trigger(
        make_steady_sample(),
        mode="sostenido",
        loop=(0.5, 1.43),
        release_seconds=0.1
    )

    render(engine, 3.0)

    assert engine.release(voice_id) is True

    tail = render(engine, 0.3)

    start = abs(tail[:256]).max()

    assert start > 0.1, "la caída no debe cortar el sonido de golpe"
    assert abs(tail[int(0.12 * RATE):]).max() == 0.0, (
        "pasada la caída tiene que quedar silencio"
    )
    assert engine.voices == []

    # Soltar de nuevo, o una voz que ya no existe, no hace nada.
    assert engine.release(voice_id) is False


def test_percussive_notes_ignore_release(monkeypatch):
    engine = new_engine(monkeypatch)

    voice_id = engine.trigger(make_steady_sample(seconds=1.0))

    render(engine, 0.2)

    assert engine.release(voice_id) is False

    audio = render(engine, 0.5)

    assert abs(audio[:2048]).max() > 0.1, "debía seguir sonando entera"


def test_apagable_notes_fade_on_release_without_a_loop(monkeypatch):
    engine = new_engine(monkeypatch)

    voice_id = engine.trigger(
        make_steady_sample(),
        mode="apagable",
        release_seconds=0.1
    )

    render(engine, 0.5)

    assert engine.release(voice_id) is True

    render(engine, 0.2)

    assert engine.voices == []


def test_sustained_without_a_loop_behaves_as_apagable(monkeypatch):
    engine = new_engine(monkeypatch)

    voice_id = engine.trigger(make_steady_sample(), mode="sostenido")

    assert engine.voices[0]["loop"] is None
    assert engine.release(voice_id) is True


def test_voice_ids_are_unique(monkeypatch):
    engine = new_engine(monkeypatch)
    sample = make_steady_sample(seconds=0.5)

    ids = {engine.trigger(sample) for _ in range(5)}

    assert len(ids) == 5
