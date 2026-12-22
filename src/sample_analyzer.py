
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


# Cuánta energía debe tener un posible armónico, comparada con el pico
# más fuerte del espectro, para darlo por presente.
MIN_HARMONIC_LEVEL = 0.05

# Cuántas veces más grave que el pico dominante puede estar la nota real.
MAX_SUBMULTIPLE = 4

# Por debajo de esto no se busca: es ruido de fondo, no una nota.
MIN_FUNDAMENTAL_HZ = 50.0


def _level_near(frequencies, spectrum, hz, top):
    """
    Energía del espectro cerca de `hz`, relativa al pico más fuerte.

    Se mira una franja del 1,5 % en lugar de un único punto porque la
    frecuencia de un armónico no cae exactamente en una muestra de la FFT.
    """

    band = (frequencies > hz * 0.985) & (frequencies < hz * 1.015)

    if not band.any():
        return 0.0

    return float(spectrum[band].max() / top)


def find_fundamental(mono, sample_rate, dominant_frequency):
    """
    Devuelve la frecuencia de la nota (la fundamental) de un sonido.

    POR QUÉ NO BASTA CON EL PICO MÁS FUERTE
    ---------------------------------------
    En muchos instrumentos el pico más fuerte no es la nota que oímos
    sino uno de sus armónicos (múltiplos de su frecuencia). Una cuerda de
    ukelele de 217 Hz suele tener su máximo en 651 Hz, el tercer armónico;
    quedarse con ese pico da una nota una octava y media más aguda.

    CÓMO SE DECIDE
    --------------
    Se prueba si el pico dominante es el armónico número k de una nota
    más grave (dominante / k). Esa nota es real solo si el espectro tiene
    energía en ella y en sus armónicos más bajos (1, 2 y 3 veces su
    frecuencia): una nota de verdad deja toda su serie, mientras que una
    frecuencia inventada deja huecos. Se elige la más grave que lo
    cumpla; si ninguna, el pico dominante era la nota.

    El steel tongue drum y las notas puras no tienen esa serie (sus
    parciales no son múltiplos), así que se quedan con su pico, como antes.

    Las energías se miden con una ventana de Hann: la FFT sin ventana
    reparte el pico fuerte por todo el espectro ("fuga"), y esa fuga
    puede tapar la fundamental cuando es débil, que en un ukelele es lo
    normal. El valor devuelto sale de `dominant_frequency` / k, no de la
    ventana, para que las notas que no cambian den exactamente la
    misma frecuencia que antes.
    """

    spectrum = np.abs(
        np.fft.rfft(mono * np.hanning(len(mono)))
    )

    frequencies = np.fft.rfftfreq(len(mono), d=1 / sample_rate)

    spectrum[0] = 0

    top = float(spectrum.max())

    if top <= 0:
        return dominant_frequency

    for k in range(MAX_SUBMULTIPLE, 1, -1):

        candidate = dominant_frequency / k

        if candidate < MIN_FUNDAMENTAL_HZ:
            continue

        # El armónico número k es el propio pico dominante: se salta.
        harmonics = [m for m in (1, 2, 3) if m != k]

        if all(
            _level_near(frequencies, spectrum, candidate * m, top)
            >= MIN_HARMONIC_LEVEL
            for m in harmonics
        ):
            return candidate

    return dominant_frequency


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

    # La nota es la fundamental, que no siempre es el pico más fuerte
    # (ver find_fundamental).
    fundamental_frequency = find_fundamental(
        mono,
        sample.sample_rate,
        dominant_frequency
    )

    # Convertimos la frecuencia en nota musical.
    musical_note = frequency_to_note(
        fundamental_frequency
    )

    return {
        "name": sample.name,
        "duration": sample.duration,
        "sample_rate": sample.sample_rate,
        "channels": sample.channels,
        "peak": peak,
        "rms": rms,
        "dominant_frequency": dominant_frequency,
        "fundamental_frequency": fundamental_frequency,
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
