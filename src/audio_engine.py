
import sounddevice as sd
import numpy as np
import threading

from src.audio_utils import (
    MAX_SIMULTANEOUS_VOICES,
    fade_tail,
    gate_audio
)
from src.sample_manager import convert_sample


class AudioEngine:
    """
    Motor de audio polifónico.

    Permite reproducir múltiples AudioSample simultáneamente.
    Cada voz mantiene su propia posición de reproducción.
    """

    MAX_VOICES = MAX_SIMULTANEOUS_VOICES

    # Tiempo que tarda el limitador en volver al nivel normal
    # después de haber bajado la ganancia por un pico.
    LIMITER_RELEASE_SECONDS = 0.25

    def __init__(self):
        self.voices = []

        # Ganancia actual del limitador (1.0 = sin reducción).
        self._limiter_gain = 1.0

        self.sample_rate = None
        self.channels = None

        self.stream = None
        self.paused = False
        self.volume = 1.0

        self._lock = threading.Lock()

        # Samples ya convertidos al formato del stream (ver _match_format).
        self._converted = {}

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

        # Si el sample no tiene el formato del stream, se convierte aquí,
        # fuera del bloqueo, para no frenar el callback de audio.
        sample = self._match_format(sample)

        audio = sample.audio.astype(np.float32, copy=False)

        if duration is not None:
            audio = gate_audio(
                audio,
                sample.sample_rate,
                duration
            )

        with self._lock:

            # Red de seguridad: _match_format ya adaptó el sample, pero el
            # stream pudo cambiar de formato entre esa llamada y este punto
            # (por ejemplo, si otro hilo llamó a stop()).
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

            # Si alcanzamos el límite, la voz más antigua se apaga con un
            # fundido corto (cortarla en seco haría "clic"). Las voces que
            # ya se están apagando no cuentan para el límite.
            sounding = [
                voice for voice in self.voices
                if not voice["fading"]
            ]

            if len(sounding) >= self.MAX_VOICES:
                oldest = sounding[0]

                oldest["audio"] = fade_tail(
                    oldest["audio"],
                    oldest["position"],
                    self.sample_rate
                )
                oldest["position"] = 0
                oldest["fading"] = True

            self.voices.append({
                "audio": audio,
                "position": 0,
                "gain": velocity,
                "fading": False
            })

            stream = self.stream

        # Iniciamos o reanudamos el stream si corresponde.
        if not self.paused and not stream.active:
            self._limiter_gain = 1.0
            stream.start()

    def _match_format(self, sample):
        """
        Devuelve el sample en el formato del stream abierto.

        Si todavía no hay stream, este sample define el formato. Si tiene
        otra frecuencia o número de canales, se convierte (y se recuerda
        el resultado, para no repetir la conversión en cada nota).
        """

        with self._lock:
            rate, channels = self.sample_rate, self.channels

        if rate is None:
            return sample

        if sample.sample_rate == rate and sample.channels == channels:
            return sample

        key = (id(sample), rate, channels)

        cached = self._converted.get(key)

        # Se guarda también el sample original: así su id no se reutiliza
        # por otro objeto mientras la entrada siga en la caché.
        if cached is not None and cached[0] is sample:
            return cached[1]

        converted = convert_sample(sample, rate, channels)

        self._converted[key] = (sample, converted)

        return converted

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

            finished = not self.voices

        self._limit(outdata, frames)

        # Seguridad ante redondeos de coma flotante.
        np.clip(outdata, -1.0, 1.0, out=outdata)

        # Sin voces, el stream se detiene tras este último bloque
        # (que así también pasa por el limitador).
        if finished:
            raise sd.CallbackStop

    def _limit(self, outdata, frames):
        """
        Limitador: evita que muchas voces simultáneas saturen la salida.

        Si el bloque supera el máximo digital, baja la ganancia de golpe
        lo justo para que el pico quede en 1.0 (ataque). Después la va
        subiendo poco a poco hasta recuperar el nivel normal (liberación).
        Mientras la mezcla no supere 1.0, no modifica el audio.
        """

        peak = float(np.max(np.abs(outdata))) if frames else 0.0
        needed = 1.0 / peak if peak > 1.0 else 1.0

        if needed < self._limiter_gain:
            # Ataque.
            outdata *= needed
            self._limiter_gain = needed
            return

        # Liberación: la ganancia sube sin pasar de lo que este bloque
        # permite, para no volver a saturar.
        sample_rate = self.sample_rate or 44100

        step = frames / (sample_rate * self.LIMITER_RELEASE_SECONDS)

        target = min(needed, self._limiter_gain + step)

        if self._limiter_gain != 1.0 or target != 1.0:
            outdata *= np.linspace(
                self._limiter_gain,
                target,
                frames,
                dtype=np.float32
            )[:, None]

        self._limiter_gain = target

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
        self._limiter_gain = 1.0
