
from dataclasses import replace


def trim_sample(sample, start_seconds, end_seconds):
    """
    Crea un nuevo AudioSample utilizando únicamente
    el fragmento comprendido entre inicio y final.

    El sample original permanece intacto.

    start_seconds: instante inicial en segundos.
    end_seconds: instante final en segundos.
    """

    # Comprobamos que los límites sean válidos.
    if start_seconds < 0:
        raise ValueError(
            "El inicio no puede ser negativo."
        )

    if end_seconds <= start_seconds:
        raise ValueError(
            "El final debe ser posterior al inicio."
        )

    if end_seconds > sample.duration:
        raise ValueError(
            "El final supera la duración del sample."
        )

    # Convertimos segundos a posiciones de muestras.
    start_frame = round(
        start_seconds * sample.sample_rate
    )

    end_frame = round(
        end_seconds * sample.sample_rate
    )

    # Extraemos el fragmento y creamos una copia.
    trimmed_audio = sample.audio[
        start_frame:end_frame
    ].copy()

    # Calculamos la nueva duración.
    new_frames = len(trimmed_audio)

    new_duration = (
        new_frames / sample.sample_rate
    )

    # Creamos un nuevo objeto AudioSample.
    # El original no se modifica.
    trimmed_sample = replace(
        sample,
        name=f"{sample.name} [recortado]",
        audio=trimmed_audio,
        frames=new_frames,
        duration=new_duration
    )

    return trimmed_sample
