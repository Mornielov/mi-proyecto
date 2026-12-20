
import sounddevice as sd
import numpy as np
import threading

from src.audio_utils import gate_audio


class AudioEngine:
    """
    Motor de audio polifónico de MICELION SOUND LAB.

    Permite reproducir múltiples AudioSample simultáneamente.
    Cada voz mantiene su propia posición de reproducción.
    """

    MAX_VOICES = 32

    def __init__(self):
        self.voices = []

        self.sample_rate = None
        self.channels = None

        self.stream = None
        self.paused = False
        self.volume = 1.0

        self._lock = threading.Lock()

    def set_volume(self, volume):
        self.volume = max(0.0, min(1.0, float(volume)))

    def play(self, sample):
        """
        Reproduce un sample individual.
        Sustituye las voces que estuvieran sonando.
        """
        self.stop()
        self.trigger(sample)

    def trigger(self, sample, velocity=1.0, duration=None):
        """
        Añade una nueva voz sin interrumpir las anteriores.

        velocity: intensidad de la nota, entre 0.0 y 1.0.
        duration: si se indica (en segundos), la nota se corta
                  a esa duración con un fundido final corto.
                  Con None, el sample suena completo.
        """

        velocity = max(0.0, min(1.0, float(velocity)))

        audio = sample.audio.astype(np.float32, copy=False)

        if duration is not None:
            audio = gate_audio(
                audio,
                sample.sample_rate,
                duration
            )

        with self._lock:

            # Comprobamos compatibilidad de formato.
            if self.stream is not None:
                if sample.sample_rate != self.sample_rate:
                    raise ValueError(
                        "La frecuencia de muestreo no coincide."
                    )

                if sample.channels != self.channels:
                    raise ValueError(
                        "El número de canales no coincide."
                    )

            else:
                self.sample_rate = sample.sample_rate
                self.channels = sample.channels

                self.stream = sd.OutputStream(
                    samplerate=self.sample_rate,
                    channels=self.channels,
                    dtype="float32",
                    callback=self._audio_callback
                )

            # Si alcanzamos el límite, eliminamos la voz más antigua.
            if len(self.voices) >= self.MAX_VOICES:
                self.voices.pop(0)

            self.voices.append({
                "audio": audio,
                "position": 0,
                "gain": velocity
            })

            stream = self.stream

        # Iniciamos o reanudamos el stream si corresponde.
        if not self.paused and not stream.active:
            stream.start()

    def _audio_callback(self, outdata, frames, time, status):
        """
        Mezcla todas las voces activas en un único bloque.
        """

        outdata.fill(0)

        with self._lock:

            active_voices = []

            for voice in self.voices:

                audio = voice["audio"]
                position = voice["position"]

                remaining = len(audio) - position

                if remaining <= 0:
                    continue

                available = min(frames, remaining)

                audio_block = audio[
                    position:position + available
                ]

                outdata[:available] += (
                    audio_block * (self.volume * voice["gain"])
                )

                voice["position"] += available

                if voice["position"] < len(audio):
                    active_voices.append(voice)

            self.voices = active_voices

            if not self.voices:
                raise sd.CallbackStop

        # Evitamos saturación digital en la salida.
        np.clip(outdata, -1.0, 1.0, out=outdata)

    def pause(self):
        """Pausa todas las voces conservando sus posiciones."""

        if self.stream is not None and self.stream.active:
            self.stream.stop()
            self.paused = True

    def resume(self):
        """Reanuda todas las voces."""

        if self.stream is not None and self.paused:
            self.stream.start()
            self.paused = False

    def stop(self):
        """Detiene todas las voces y libera el stream."""

        if self.stream is not None:

            try:
                self.stream.stop()
                self.stream.close()

            except sd.PortAudioError:
                pass

            self.stream = None

        with self._lock:
            self.voices.clear()

        self.sample_rate = None
        self.channels = None
        self.paused = False
