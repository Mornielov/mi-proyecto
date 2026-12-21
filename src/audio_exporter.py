from pathlib import Path

import numpy as np
import soundfile as sf

from src.audio_utils import gate_audio, normalize_peak


def render_song(song, sample_bank, volume=1.0, gate_by_duration=False):
    """
    Genera el audio completo de una canción en memoria.

    Cada nota se escala por su velocity. Si gate_by_duration es True,
    además se corta cuando termina su duración (con un fundido corto);
    con False, cada sample suena entero.
    """

    volume = max(0.0, min(1.0, float(volume)))

    timeline = []

    pattern_length = len(
        song.patterns[song.arrangement[0]].steps
    )

    pattern_duration = (
        pattern_length * song.step_duration
    )

    for arrangement_index, pattern_name in enumerate(
        song.arrangement
    ):

        pattern = song.patterns[pattern_name]

        pattern_start = (
            arrangement_index * pattern_duration
        )

        if pattern.events:

            for event in pattern.events:

                sample = sample_bank.get(event.note)

                if sample is None:
                    continue

                event_time = (
                    pattern_start
                    + event.start * song.step_duration / 2
                )

                if gate_by_duration:
                    # Una unidad de duración equivale a una semicorchea.
                    duration = event.duration * song.step_duration / 2
                else:
                    duration = None

                timeline.append(
                    (event_time, sample, event.velocity, duration)
                )

        else:

            for step_index, notes in enumerate(pattern.steps):

                event_time = (
                    pattern_start
                    + step_index * song.step_duration
                )

                for note in notes:

                    sample = sample_bank.get(note)

                    if sample is not None:
                        timeline.append(
                            (event_time, sample, 1.0, None)
                        )

    if not timeline:
        raise ValueError(
            "No hay samples válidos para exportar."
        )

    timeline.sort(key=lambda item: item[0])

    first_sample = timeline[0][1]


    sample_rate = first_sample.sample_rate
    channels = first_sample.channels

    # Preparamos cada nota: posición de inicio y audio ya recortado.
    prepared = []

    for event_time, sample, velocity, duration in timeline:

        if sample.sample_rate != sample_rate:
            raise ValueError(
                "Los samples tienen distintas frecuencias."
            )

        if sample.channels != channels:
            raise ValueError(
                "Los samples tienen distinto número de canales."
            )

        audio = np.asarray(
            sample.audio,
            dtype=np.float32
        )

        if duration is not None:
            audio = gate_audio(audio, sample_rate, duration)

        prepared.append(
            (round(event_time * sample_rate), audio, velocity)
        )

    total_frames = max(
        start + len(audio)
        for start, audio, _ in prepared
    )

    output = np.zeros(
        (total_frames, channels),
        dtype=np.float32
    )

    for start, audio, velocity in prepared:

        end = start + len(audio)

        output[start:end] += audio * velocity

    output *= volume

    # Si la mezcla supera el máximo digital, se baja el nivel de toda
    # la canción en lugar de recortar los picos (el recorte distorsiona).
    # Si no lo supera, el audio queda exactamente igual.
    normalize_peak(output)

    # Seguridad ante redondeos de coma flotante.
    np.clip(
        output,
        -1.0,
        1.0,
        out=output
    )

    return output, sample_rate


def export_song(
    song,
    sample_bank,
    output_path,
    volume=1.0,
    gate_by_duration=False
):
    """
    Renderiza una canción y la guarda como archivo WAV.
    """

    output_path = Path(output_path)

    if output_path.suffix.lower() != ".wav":
        output_path = output_path.with_suffix(".wav")

    audio, sample_rate = render_song(
        song,
        sample_bank,
        volume=volume,
        gate_by_duration=gate_by_duration
    )

    sf.write(
        str(output_path),
        audio,
        sample_rate,
        subtype="PCM_16"
    )

    return output_path