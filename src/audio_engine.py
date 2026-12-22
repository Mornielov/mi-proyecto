
import logging
import sounddevice as sd
import numpy as np
import threading

from src.audio_utils import (
    MAX_SIMULTANEOUS_VOICES,
    fade_tail,
    gate_audio
)
from src.sample_manager import convert_sample


# Registro para diagnosticar problemas de sonido. No escribe nada hasta
# que main.py lo activa (ver MI_SOUND_LAB_DEBUG_AUDIO en el README).
log = logging.getLogger("mi_sound_lab.audio")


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

        # Hay DOS bloqueos, con funciones distintas:
        #
        # _stream_lock protege el ciclo de vida del stream: crearlo,
        # arrancarlo, pausarlo y cerrarlo (trigger, pause, resume, stop).
        # Sin él, un hilo podía cerrar el stream justo antes de que otro
        # lo arrancara, o dejarlo en None entre comprobar y usarlo. Es
        # reentrante para que play() pueda llamar a stop() y trigger().
        #
        # _lock protege las voces y el formato, que también lee el
        # callback de audio. El callback solo toma este, y se mantiene
        # muy breve: PortAudio espera a que termine el callback al parar
        # el stream, así que nunca se llama a stream.start/stop/close
        # con _lock tomado (sería un interbloqueo).
        #
        # Orden: si se necesitan los dos, primero _stream_lock y después
        # _lock, nunca al revés.
        self._stream_lock = threading.RLock()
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

        # Todo junto, para que otro hilo no pueda colarse entre medias.
        with self._stream_lock:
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

        with self._stream_lock:
            self._trigger_locked(sample, velocity, duration)

    def _trigger_locked(self, sample, velocity, duration):
        """Cuerpo de trigger(); se llama con _stream_lock tomado."""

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

            voices_now = len(self.voices)
            paused = self.paused

        log.debug(
            "trigger %s: voces=%d pausa=%s stream_activo=%s",
            sample.name, voices_now, paused, stream.active
        )

        # POR QUÉ EL STREAM NO SE PARA CUANDO NO HAY VOCES
        # ------------------------------------------------
        # Antes el callback paraba el stream al quedarse sin voces
        # (CallbackStop) y cada nota nueva lo arrancaba de nuevo. Ese
        # arranque y parada continuos son frágiles: PortAudio tarda en
        # dar el stream por parado, hay carreras entre la pulsación y el
        # final de la última nota, y según el dispositivo de Windows un
        # reinicio puede no producir sonido. El resultado eran notas que
        # no sonaban hasta pulsar Stop. Ahora el stream se abre y arranca
        # una sola vez, y el callback emite silencio mientras no haya
        # voces; solo se para en stop().
        #
        # Solo hace falta (re)arrancarlo si no está corriendo: la primera
        # vez, o si el dispositivo lo paró por su cuenta.
        if not stream.active:
            self._limiter_gain = 1.0
            log.debug("arrancando el stream")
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

        Corre en el hilo de audio, que no debe bloquearse ni fallar en
        silencio: cualquier excepción se anota en el registro antes de
        propagarse.
        """

        try:
            self._mix_block(outdata, frames, status)

        except Exception:
            log.exception("error en el callback de audio")
            raise

    def _mix_block(self, outdata, frames, status):

        if status:
            log.debug("estado de PortAudio: %s", status)

        outdata.fill(0)

        with self._lock:

            # En pausa se emite silencio y las voces no avanzan, así que
            # al reanudar continúan donde se quedaron.
            if self.paused:
                return

            if not self.voices:
                idle = True

            else:
                idle = False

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

        # Sin voces y con el limitador ya en reposo no hay nada que
        # limitar: es el caso habitual mientras el stream espera notas.
        if idle and self._limiter_gain == 1.0:
            return

        self._limit(outdata, frames)

        # Seguridad ante redondeos de coma flotante.
        np.clip(outdata, -1.0, 1.0, out=outdata)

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

        with self._stream_lock:
            with self._lock:
                # Solo hay algo que pausar si hay voces sonando; sin
                # ellas, "pausado" haría que el siguiente Play creyera
                # que tiene algo que reanudar.
                if self.stream is not None and self.voices:
                    self.paused = True

    def resume(self):
        """Reanuda todas las voces."""

        with self._stream_lock:
            with self._lock:
                if self.stream is not None and self.paused:
                    self.paused = False

    def stop(self):
        """Detiene todas las voces y libera el stream."""

        with self._stream_lock:
            stream = self.stream

            if stream is not None:

                try:
                    stream.stop()
                    stream.close()

                except sd.PortAudioError:
                    pass

            # El estado se limpia con el stream ya parado, así que el
            # callback no puede estar ejecutándose a la vez.
            with self._lock:
                self.stream = None
                self.voices.clear()
                self.sample_rate = None
                self.channels = None
                self._limiter_gain = 1.0

            self.paused = False
