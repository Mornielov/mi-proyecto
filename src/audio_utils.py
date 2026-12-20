
import numpy as np


# Fundido final que se aplica al recortar una nota por duración.
# Evita el "clic" que produciría un corte brusco.
RELEASE_SECONDS = 0.03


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
