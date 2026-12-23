
import logging
import sounddevice as sd
import numpy as np
import threading

from src.audio_utils import (
    MAX_SIMULTANEOUS_VOICES,
    fade_tail,
    gate_audio,
    make_loop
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

        # Versiones con bucle de los samples sostenidos (ver _looped).
        self._loops = {}

        # Identificador de la próxima voz; permite soltar una nota
        # concreta con release().
        self._next_voice_id = 1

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

    def trigger(
        self,
        sample,
        velocity=1.0,
        duration=None,
        *,
        mode="percusivo",
        loop=None,
        release_seconds=0.12
    ):
        """
        Añade una nueva voz sin interrumpir las anteriores.

        velocity: intensidad de la nota, entre 0.0 y 1.0.
        duration: si se indica (en segundos), la nota se corta
                  a esa duración con un fundido final corto.
                  Con None, el sample suena completo.

        mode: qué pasa cuando se suelta la tecla (ver release()):
              "percusivo": nada, la nota suena entera (kalimba, marimba).
              "apagable":  la nota se apaga con una caída corta, como
                           el apagador de un piano.
              "sostenido": además, mientras no se suelte, se repite el
                           trozo `loop` y la nota aguanta (flauta, órgano).
        loop:     (inicio, fin) en segundos del trozo estable que se repite;
                  solo con mode="sostenido". Sin él, "sostenido" se
                  comporta como "apagable".
        release_seconds: duración de la caída al soltar.

        Devuelve el identificador de la voz, para pasárselo a release().
        """

        with self._stream_lock:
            return self._trigger_locked(
                sample,
                velocity,
                duration,
                mode,
                loop,
                release_seconds
            )

    def _trigger_locked(
        self,
        sample,
        velocity,
        duration,
        mode="percusivo",
        loop=None,
        release_seconds=0.12
    ):
        """Cuerpo de trigger(); se llama con _stream_lock tomado."""

        velocity = max(0.0, min(1.0, float(velocity)))

        # Si el sample no tiene el formato del stream, se convierte aquí,
        # fuera del bloqueo, para no frenar el callback de audio.
        sample = self._match_format(sample)

        audio = sample.audio.astype(np.float32, copy=False)

        loop_frames = None

        if duration is not None:
            audio = gate_audio(
                audio,
                sample.sample_rate,
                duration
            )

            # Una nota con duración fija es un toque: no aguanta ni se suelta.
            mode = "percusivo"

        elif mode == "sostenido":

            if loop is None:
                mode = "apagable"

            else:
                audio, loop_start, loop_end = self._looped(sample, loop)
                loop_frames = (loop_start, loop_end)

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
                if not voice["fading"] and not voice["releasing"]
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

                # fade_tail ya trae el fundido de salida: ya no se repite
                # ni se puede soltar.
                oldest["loop"] = None
                oldest["mode"] = "percusivo"

            voice_id = self._next_voice_id
            self._next_voice_id += 1

            release_frames = max(
                1, round(release_seconds * self.sample_rate)
            )

            self.voices.append({
                "id": voice_id,
                "audio": audio,
                "position": 0,
                "gain": velocity,
                "fading": False,
                "mode": mode,
                "loop": loop_frames,
                "releasing": False,
                "release_total": release_frames,
                "release_left": release_frames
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

        return voice_id

    def release(self, voice_id):
        """
        Suelta una nota (se ha levantado la tecla): empieza su caída.

        Solo afecta a las voces "apagable" y "sostenido"; las percusivas
        siguen hasta el final del sample. Si la voz ya terminó, o la
        habían apagado por falta de voces, no hace nada.

        Devuelve True si la voz empezó a apagarse.
        """

        with self._lock:
            for voice in self.voices:
                if voice["id"] != voice_id:
                    continue

                if voice["mode"] == "percusivo" or voice["releasing"]:
                    return False

                voice["releasing"] = True
                voice["loop"] = None

                return True

        return False

    def _looped(self, sample, loop):
        """
        Devuelve (audio, inicio, fin) con el bucle de `loop` aplicado al
        sample. Preparar un bucle busca el mejor empalme y cuesta algo, así
        que se hace una vez por sample y se recuerda.
        """

        key = (id(sample), tuple(loop))

        cached = self._loops.get(key)

        # Se guarda el sample original para que su id no se reutilice.
        if cached is not None and cached[0] is sample:
            return cached[1]

        result = make_loop(
            sample.audio.astype(np.float32, copy=False),
            sample.sample_rate,
            loop[0],
            loop[1]
        )

        self._loops[key] = (sample, result)

        return result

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
                    if self._mix_voice(voice, outdata, frames):
                        active_voices.append(voice)

                self.voices = active_voices

        # Sin voces y con el limitador ya en reposo no hay nada que
        # limitar: es el caso habitual mientras el stream espera notas.
        if idle and self._limiter_gain == 1.0:
            return

        self._limit(outdata, frames)

        # Seguridad ante redondeos de coma flotante.
        np.clip(outdata, -1.0, 1.0, out=outdata)

    def _mix_voice(self, voice, outdata, frames):
        """
        Suma `frames` frames de una voz en outdata (con _lock tomado).

        Devuelve True si la voz sigue sonando después de este bloque.

        Una voz con bucle, mientras no se suelte, no termina: al llegar al
        final del bucle vuelve a su inicio. Una voz soltada baja su
        volumen en línea recta hasta cero durante `release_total` frames
        y entonces desaparece.
        """

        audio = voice["audio"]
        gain = self.volume * voice["gain"]

        written = 0

        while written < frames:

            position = voice["position"]
            loop = voice["loop"]

            stop_at = loop[1] if loop is not None else len(audio)

            count = min(frames - written, stop_at - position)

            if voice["releasing"]:
                count = min(count, voice["release_left"])

            if count <= 0:
                break

            block = audio[position:position + count]

            if voice["releasing"]:
                total = voice["release_total"]
                left = voice["release_left"]

                ramp = np.linspace(
                    left / total,
                    (left - count) / total,
                    count,
                    endpoint=False,
                    dtype=np.float32
                )[:, None]

                block = block * ramp

                voice["release_left"] = left - count

            outdata[written:written + count] += block * gain

            written += count
            voice["position"] += count

            if loop is not None and voice["position"] >= loop[1]:
                voice["position"] = loop[0]

        if voice["releasing"] and voice["release_left"] <= 0:
            return False

        return voice["position"] < len(audio)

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
