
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
