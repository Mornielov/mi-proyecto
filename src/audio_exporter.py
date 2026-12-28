from pathlib import Path

import numpy as np
import soundfile as sf

from src.audio_utils import (
    MAX_SIMULTANEOUS_VOICES,
    fade_tail,
    gate_audio,
    held_note_audio,
    normalize_peak
)
from src.feel import humanize, unit_time
from src.instrument_banks import InstrumentBanks
from src.sample_manager import convert_sample


def _limit_voices(voices, sample_rate):
    """
    Aplica al render el mismo límite de voces simultáneas que el motor.

    `voices` son diccionarios con "start" (frame de inicio) y "audio",
    ordenados por inicio. Cuando una voz nueva empieza y ya hay
    MAX_SIMULTANEOUS_VOICES sonando, la más antigua se apaga con un
    fundido corto. Las voces que ya se están apagando no cuentan.
    """

    active = []

    for voice in voices:

        active = [
            other for other in active
            if other["start"] + len(other["audio"]) > voice["start"]
        ]

        sounding = [
            other for other in active
            if not other["fading"]
        ]

        if len(sounding) >= MAX_SIMULTANEOUS_VOICES:

            oldest = sounding[0]

            position = voice["start"] - oldest["start"]

            oldest["audio"] = np.concatenate([
                oldest["audio"][:position],
                fade_tail(oldest["audio"], position, sample_rate)
            ])

            oldest["fading"] = True

        voice["fading"] = False

        active.append(voice)


def render_song(song, banks, volume=1.0, gate_by_duration=False):
    """
    Genera el audio completo de una canción en memoria.

    banks: InstrumentBanks con los instrumentos de las pistas (también
    vale un diccionario {nota: sample}, como antes).

    Cada nota se escala por su velocity y suena con el instrumento de su
    pista. Los instrumentos percusivos suenan enteros (o cortados por
    duración si gate_by_duration es True); los que aguantan o se apagan
    siguen la duración de la nota, igual que al reproducir.
    """

    if not isinstance(banks, InstrumentBanks):
        banks = InstrumentBanks.from_samples(banks)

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

        # Solo se leen los eventos: son la única fuente de verdad del
        # patrón (ver Pattern).
        for event in pattern.events:

            track = (
                song.tracks[event.track]
                if event.track < len(song.tracks)
                else None
            )

            voice = banks.voice(
                track.instrument if track is not None else None,
                event.note,
                event.lyric
            )

            if voice is None:
                continue

            # Una unidad de duración equivale a una semicorchea. El swing
            # retrasa las impares; el final de la nota también cae en su
            # sitio con swing, así que la duración sale de la resta.
            unit = song.step_duration / 2

            begin = unit_time(event.start, unit, song.swing)
            end = unit_time(event.start + event.duration, unit, song.swing)

            delay, softer = humanize(
                pattern_name, arrangement_index, event, song.humanize
            )

            event_time = pattern_start + begin + delay
            duration = end - begin

            if voice.mode == "percusivo" and not gate_by_duration:
                duration = None

            # La sílaba cantada empieza antes del tiempo para que su
            # vocal caiga en él; se aparta lo que dura (ver más abajo).
            lead = banks.lead(
                track.instrument if track is not None else None,
                event.lyric
            )

            timeline.append(
                (event_time, voice, event.velocity * softer, duration, lead)
            )

    if not timeline:
        raise ValueError(
            "No hay samples válidos para exportar."
        )

    # Nada puede sonar antes del segundo 0, así que, si hay voz, todo se
    # retrasa lo que dura la consonante más larga y cada sílaba se
    # adelanta lo suyo sobre ese retraso (igual que el reproductor). La
    # nota mantiene su final: dura lo que la sílaba se adelantó de más.
    shift = max(item[4] for item in timeline)

    timeline = [
        (
            time + shift - lead,
            voice,
            velocity,
            None if duration is None else duration + lead
        )
        for time, voice, velocity, duration, lead in timeline
    ]

    timeline.sort(key=lambda item: item[0])

    # El primer sample define el formato de la mezcla; los que tengan otra
    # frecuencia o número de canales se convierten (una vez por sample).
    first_sample = timeline[0][1].sample

    sample_rate = first_sample.sample_rate
    channels = first_sample.channels

    converted = {}

    # Preparamos cada nota: posición de inicio y audio ya recortado.
    prepared = []

    for event_time, voice, velocity, duration in timeline:

        sample = voice.sample

        if id(sample) not in converted:
            converted[id(sample)] = convert_sample(
                sample,
                sample_rate,
                channels
            )

        sample = converted[id(sample)]

        audio = np.asarray(
            sample.audio,
            dtype=np.float32
        )

        if duration is None:
            pass

        elif voice.mode == "percusivo":
            audio = gate_audio(audio, sample_rate, duration)

        else:
            audio = held_note_audio(
                audio,
                sample_rate,
                duration,
                voice.release,
                loop=voice.loop
            )

        prepared.append({
            "start": round(event_time * sample_rate),
            "audio": audio,
            "velocity": velocity
        })

    prepared.sort(key=lambda voice: voice["start"])

    _limit_voices(prepared, sample_rate)

    total_frames = max(
        voice["start"] + len(voice["audio"])
        for voice in prepared
    )

    output = np.zeros(
        (total_frames, channels),
        dtype=np.float32
    )

    for voice in prepared:

        start = voice["start"]
        end = start + len(voice["audio"])

        output[start:end] += voice["audio"] * voice["velocity"]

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
    banks,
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
        banks,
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