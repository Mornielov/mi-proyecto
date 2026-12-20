from pathlib import Path

import numpy as np
import soundfile as sf

def render_song(song, sample_bank, volume=1.0):
    """
    Genera el audio completo de una canción en memoria.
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

                timeline.append((event_time, sample))

        else:

            for step_index, notes in enumerate(pattern.steps):

                event_time = (
                    pattern_start
                    + step_index * song.step_duration
                )

                for note in notes:

                    sample = sample_bank.get(note)

                    if sample is not None:
                        timeline.append((event_time, sample))

    if not timeline:
        raise ValueError(
            "No hay samples válidos para exportar."
        )

    timeline.sort(key=lambda item: item[0])

    first_sample = timeline[0][1]

    sample_rate = first_sample.sample_rate
    channels = first_sample.channels

    for _, sample in timeline:

        if sample.sample_rate != sample_rate:
            raise ValueError(
                "Los samples tienen distintas frecuencias."
            )

        if sample.channels != channels:
            raise ValueError(
                "Los samples tienen distinto número de canales."
            )

    total_frames = max(
        round(event_time * sample_rate) + sample.frames
        for event_time, sample in timeline
    )

    output = np.zeros(
        (total_frames, channels),
        dtype=np.float32
    )

    for event_time, sample in timeline:

        start = round(event_time * sample_rate)

        audio = np.asarray(
            sample.audio,
            dtype=np.float32
        )

        end = start + len(audio)

        output[start:end] += audio

    output *= volume

    np.clip(
        output,
        -1.0,
        1.0,
        out=output
    )

    return output, sample_rate


def export_song(song, sample_bank, output_path, volume=1.0):
    """
    Renderiza una canción y la guarda como archivo WAV.
    """

    output_path = Path(output_path)

    if output_path.suffix.lower() != ".wav":
        output_path = output_path.with_suffix(".wav")

    audio, sample_rate = render_song(
        song,
        sample_bank,
        volume=volume
    )

    sf.write(
        str(output_path),
        audio,
        sample_rate,
        subtype="PCM_16"
    )

    return output_path