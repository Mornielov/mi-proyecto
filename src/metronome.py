"""
Metrónomo: un clic por pulso, con el primero de cada compás más agudo.

Cuenta los pulsos contra plazos absolutos (el anterior más un pulso
exacto), igual que PatternPlayer: un intervalo en milisegundos enteros
acumularía el redondeo y el tempo se iría quedando corto.
"""

import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QTimer, Qt, Signal

from src.sample_manager import AudioSample


CLICK_RATE = 44100
CLICK_SECONDS = 0.04


def make_click(accent=False):
    """Un clic corto: un tono con caída rápida, estéreo, a 44,1 kHz."""

    frequency = 1500.0 if accent else 1000.0
    t = np.arange(int(CLICK_RATE * CLICK_SECONDS)) / CLICK_RATE

    tone = (
        0.6 * np.sin(2 * np.pi * frequency * t) * np.exp(-t / 0.008)
    ).astype(np.float32)

    # Empieza y acaba en cero para que no chasquee.
    tone[-64:] *= np.linspace(1.0, 0.0, 64, dtype=np.float32)

    audio = np.column_stack([tone, tone])

    return AudioSample(
        name="clic.wav",
        path=Path("clic.wav"),
        audio=audio,
        sample_rate=CLICK_RATE,
        channels=2,
        frames=len(audio),
        duration=CLICK_SECONDS
    )


class Metronome(QObject):
    """
    beat(número, plazo): se emite en cada pulso, contando desde 0. El
    plazo es el instante exacto (time.perf_counter) en que tocaba, no el
    instante en que Qt llamó: es la referencia que usa quien graba.
    """

    beat = Signal(int, float)

    def __init__(self, audio_engine, parent=None):
        super().__init__(parent)

        self.audio_engine = audio_engine

        self._accent = make_click(accent=True)
        self._normal = make_click(accent=False)

        self._beat_seconds = 0.5
        self._beats_per_bar = 4
        self._sound = True
        self._next_beat = 0
        self._deadline = 0.0
        self.running = False

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)

    def start(self, bpm, beats_per_bar=4, sound=True):
        """Empieza con un pulso inmediato (el 0)."""

        self.stop()

        self._beat_seconds = 60.0 / bpm
        self._beats_per_bar = beats_per_bar
        self._sound = sound
        self._next_beat = 0
        self._deadline = time.perf_counter()
        self.running = True

        self._tick()

    def stop(self):
        self._timer.stop()
        self.running = False

    def _tick(self):
        if not self.running:
            return

        number = self._next_beat
        deadline = self._deadline

        self._next_beat += 1
        self._deadline = deadline + self._beat_seconds

        if self._sound:
            clic = (
                self._accent
                if number % self._beats_per_bar == 0
                else self._normal
            )

            try:
                self.audio_engine.trigger(clic, velocity=0.7)

            except Exception as error:
                print(f"Metrónomo: no se pudo sonar el clic: {error}")

        self.beat.emit(number, deadline)

        # Un receptor de la señal pudo parar el metrónomo.
        if not self.running:
            return

        remaining = self._deadline - time.perf_counter()

        # Si la aplicación se atascó, no se intenta recuperar los pulsos
        # perdidos: se sigue desde ahora.
        if remaining < -self._beat_seconds:
            self._deadline = time.perf_counter() + self._beat_seconds
            remaining = self._beat_seconds

        self._timer.start(max(0, round(remaining * 1000)))
