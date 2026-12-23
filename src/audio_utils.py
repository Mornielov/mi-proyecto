
import numpy as np

try:
    import soxr
except ImportError:
    # Sin soxr se usa una interpolación lineal más sencilla (ver resample).
    soxr = None


# Fundido final que se aplica al recortar una nota por duración.
# Evita el "clic" que produciría un corte brusco.
RELEASE_SECONDS = 0.03

# Máximo de voces sonando a la vez. Lo comparten el motor en tiempo real
# y el exportador, para que lo que se exporta suene como lo que se oye.
MAX_SIMULTANEOUS_VOICES = 32


def gate_audio(audio, sample_rate, duration, release=RELEASE_SECONDS):
    """
    Recorta un bloque de audio (frames, canales) a `duration` segundos
    y aplica un fundido final corto.

    Devuelve una copia recortada. Si el audio ya es más corto que
    la duración pedida, lo devuelve sin modificar.
    """

    frames = max(1, round(duration * sample_rate))

    if frames >= len(audio):
        return audio

    gated = audio[:frames].copy()

    fade = min(len(gated), max(1, round(release * sample_rate)))

    gated[-fade:] *= np.linspace(
        1.0, 0.0, fade, dtype=np.float32
    )[:, None]

    return gated


def fade_tail(audio, position, sample_rate, release=RELEASE_SECONDS):
    """
    Devuelve lo que queda por sonar de una voz (desde `position`) con un
    fundido de salida de `release` segundos.

    Se usa para apagar la voz más antigua cuando se supera el límite de
    voces, sin el "clic" que produciría cortarla en seco. Si ya queda
    menos audio que el fundido, lo devuelve tal cual: terminará solo.
    """

    return gate_audio(
        audio[position:],
        sample_rate,
        release,
        release
    )


def make_loop(
    audio,
    sample_rate,
    start,
    end,
    crossfade=0.03,
    search=0.05
):
    """
    Prepara un trozo estable de una nota para repetirlo mientras se
    mantiene la tecla (flauta, órgano, armónica...).

    audio:  bloque (frames, canales). start/end: segundos que delimitan la
            parte estable (después del ataque y antes de la caída final).

    Devuelve (audio_con_bucle, inicio, fin) con inicio y fin en frames.
    Al llegar a `fin` basta con volver a `inicio` y el sonido sigue sin
    salto. Para conseguirlo:

    - El final real se busca (hasta `search` segundos alrededor de `end`)
      donde la onda se parece más a la que precede a `start`. Es
      imprescindible: si en el empalme las dos ondas están desfasadas,
      al mezclarlas se anulan en parte y se oye un bache de volumen en
      cada vuelta.
    - Los `crossfade` segundos previos al final se mezclan con los que
      preceden al inicio. Así, justo después del final, el audio empalma
      con el sample en `inicio`.

    No modifica el audio de entrada: devuelve una copia.
    """

    total = len(audio)

    start_frame = round(start * sample_rate)
    end_frame = round(end * sample_rate)
    fade = max(1, round(crossfade * sample_rate))
    reach = round(search * sample_rate)

    if start_frame < fade:
        raise ValueError("El bucle empieza demasiado pronto para el fundido.")

    if end_frame - start_frame <= 2 * fade or end_frame > total:
        raise ValueError("El bucle es demasiado corto o sale del sample.")

    mono = audio.mean(axis=1) if audio.ndim == 2 else audio

    # Candidatos a final: ventanas de `fade` frames que terminan en
    # lowest..highest. Se elige la que más se parece a la ventana previa
    # al inicio (correlación normalizada).
    lowest = max(start_frame + 2 * fade, end_frame - reach)
    highest = min(total, end_frame + reach)

    reference = mono[start_frame - fade:start_frame]

    region = mono[lowest - fade:highest]

    correlation = np.correlate(region, reference, mode="valid")

    energy = np.concatenate(([0.0], np.cumsum(region.astype(np.float64) ** 2)))
    window_energy = energy[fade:] - energy[:-fade]
    reference_energy = float(np.sum(reference.astype(np.float64) ** 2))

    score = correlation / np.sqrt(window_energy * reference_energy + 1e-12)

    end_frame = lowest + int(np.argmax(score))

    looped = audio.copy()

    ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)

    if audio.ndim == 2:
        ramp = ramp[:, None]

    looped[end_frame - fade:end_frame] = (
        audio[end_frame - fade:end_frame] * (1.0 - ramp)
        + audio[start_frame - fade:start_frame] * ramp
    )

    return looped, start_frame, end_frame


def held_note_audio(audio, sample_rate, hold, release, loop=None):
    """
    El audio de una nota mantenida `hold` segundos y soltada después.

    Es lo mismo que oye quien toca la nota en el motor en tiempo real
    (ver AudioEngine._mix_voice), pero calculado de una vez para el
    exportador: el sample suena, si tiene `loop` (inicio, fin en
    segundos) repite ese trozo mientras la nota se mantenga, y al soltar
    baja en línea recta a cero durante `release` segundos.

    Si el sample es más corto que la nota (y no tiene bucle) simplemente
    termina antes: no se alarga con silencio.
    """

    hold_frames = max(1, round(hold * sample_rate))
    release_frames = max(1, round(release * sample_rate))
    total = hold_frames + release_frames

    audio = np.asarray(audio, dtype=np.float32)

    if loop is not None:
        audio, loop_start, loop_end = make_loop(
            audio, sample_rate, loop[0], loop[1]
        )

        # Posición del sample que suena en cada instante: avanza hasta el
        # final del bucle y a partir de ahí da vueltas sobre él.
        index = np.arange(total)
        index = np.where(
            index < loop_end,
            index,
            loop_start + (index - loop_end) % (loop_end - loop_start)
        )

        body = audio[index]

    else:
        body = audio[:total].copy()

    if len(body) > hold_frames:
        count = min(release_frames, len(body) - hold_frames)

        body[hold_frames:hold_frames + count] *= np.linspace(
            1.0, 0.0, release_frames, endpoint=False, dtype=np.float32
        )[:count, None]

    return body


def convert_channels(audio, channels):
    """
    Cambia el número de canales de un bloque de audio (frames, canales).

    Solo se admite pasar a mono (promedio de los canales) o desde mono
    (el canal se duplica). Otras combinaciones, como 5.1 a estéreo,
    necesitan una mezcla que aquí no se decide por el usuario.
    """

    source = audio.shape[1]

    if channels == source:
        return audio

    if channels == 1:
        return audio.mean(axis=1, keepdims=True, dtype=np.float32)

    if source == 1:
        return np.repeat(audio, channels, axis=1)

    raise ValueError(
        f"No se puede convertir de {source} a {channels} canales: "
        "solo se admite pasar de o a mono."
    )


def resample(audio, source_rate, target_rate):
    """
    Cambia la frecuencia de muestreo de un bloque de audio.

    Usa soxr (alta calidad) si está instalada. Si no, interpola
    linealmente: funciona, pero con menos calidad, sobre todo al bajar
    la frecuencia. Por eso soxr figura en requirements.txt.
    """

    if source_rate == target_rate or len(audio) == 0:
        return audio

    if soxr is not None:
        return np.ascontiguousarray(
            soxr.resample(
                np.ascontiguousarray(audio),
                source_rate,
                target_rate,
                quality="HQ"
            ),
            dtype=np.float32
        )

    frames = max(1, round(len(audio) * target_rate / source_rate))

    old_times = np.arange(len(audio)) / source_rate
    new_times = np.arange(frames) / target_rate

    converted = np.empty((frames, audio.shape[1]), dtype=np.float32)

    for channel in range(audio.shape[1]):
        converted[:, channel] = np.interp(
            new_times,
            old_times,
            audio[:, channel]
        )

    return converted


def convert_audio(audio, source_rate, target_rate, channels):
    """
    Lleva un bloque de audio a la frecuencia y el número de canales
    indicados. Si ya los tiene, lo devuelve sin copiarlo.
    """

    if channels < audio.shape[1]:
        # Se reduce antes de remuestrear: hay menos datos que procesar.
        audio = convert_channels(audio, channels)
        audio = resample(audio, source_rate, target_rate)
    else:
        audio = resample(audio, source_rate, target_rate)
        audio = convert_channels(audio, channels)

    return audio


def normalize_peak(audio, ceiling=1.0):
    """
    Si el pico supera `ceiling`, baja el nivel de TODO el audio
    (en el propio array) para que el pico quede justo en `ceiling`.

    Si no lo supera, no toca nada. A diferencia de recortar los picos,
    no introduce distorsión.
    """

    if audio.size == 0:
        return audio

    peak = float(np.max(np.abs(audio)))

    if peak > ceiling:
        audio *= ceiling / peak

    return audio
