
from pathlib import Path
import numpy as np

from src.sample_manager import load_sample
from src.sample_manager import load_sample

# Nombres de las notas musicales.
# Utilizamos bemoles para facilitar la lectura
# de nuestra colección de Steel Tongue Drum.
NOTE_NAMES = [
    "C", "Db", "D", "Eb", "E", "F",
    "Gb", "G", "Ab", "A", "Bb", "B"
]


def frequency_to_note(frequency):
    """
    Convierte una frecuencia en una nota musical
    utilizando la afinación estándar A4 = 440 Hz.

    Devuelve nombre, octava, frecuencia ideal
    y desviación en cents.
    """

    if frequency <= 0:
        return {
            "note": "Desconocida",
            "octave": None,
            "note_frequency": 0.0,
            "cents": 0.0
        }

    # Calculamos el número de nota MIDI más cercano.
    midi_number = round(
        69 + 12 * np.log2(frequency / 440.0)
    )

    note_index = midi_number % 12
    octave = midi_number // 12 - 1

    note_name = NOTE_NAMES[note_index]

    # Frecuencia exacta de la nota según afinación estándar.
    note_frequency = 440.0 * (
        2 ** ((midi_number - 69) / 12)
    )

    # Diferencia de afinación en cents.
    cents = 1200 * np.log2(
        frequency / note_frequency
    )

    return {
        "note": note_name,
        "octave": octave,
        "note_frequency": note_frequency,
        "cents": cents
    }


def analyze_sample(sample):
    """
    Analiza las características básicas de un AudioSample.
    No modifica el audio original.
    """

    audio = sample.audio

    # Convertimos el audio estéreo a mono.
    mono = np.mean(audio, axis=1)

    # Pico máximo de amplitud.
    peak = float(np.max(np.abs(mono)))

    # Volumen RMS.
    rms = float(np.sqrt(np.mean(mono ** 2)))

    # Análisis de frecuencias mediante FFT.
    spectrum = np.abs(np.fft.rfft(mono))

    frequencies = np.fft.rfftfreq(
        len(mono),
        d=1 / sample.sample_rate
    )

    # Ignoramos la frecuencia cero.
    spectrum[0] = 0

    dominant_index = int(np.argmax(spectrum))
    dominant_frequency = float(
        frequencies[dominant_index]
    )

    # Convertimos la frecuencia en nota musical.
    musical_note = frequency_to_note(
        dominant_frequency
    )

    return {
        "name": sample.name,
        "duration": sample.duration,
        "sample_rate": sample.sample_rate,
        "channels": sample.channels,
        "peak": peak,
        "rms": rms,
        "dominant_frequency": dominant_frequency,
        "note": musical_note["note"],
        "octave": musical_note["octave"],
        "note_frequency": musical_note["note_frequency"],
        "cents": musical_note["cents"]
    }


def analyze_folder(folder_path):
    """
    Analiza todos los archivos WAV de una carpeta.
    """

    folder = Path(folder_path)

    if not folder.exists():
        raise FileNotFoundError(
            f"No existe la carpeta: {folder}"
        )

    results = []

    for file_path in sorted(folder.glob("*.wav")):
        try:
            sample = load_sample(file_path)
            result = analyze_sample(sample)
            results.append(result)

        except Exception as error:
            print(
                f"Error analizando {file_path.name}: {error}"
            )

    return results
