"""
Piezas comunes de los generadores de instrumentos sintéticos.

Cada instrumento (armónica, kalimba, marimba...) decide cómo suena una
nota; todo lo demás es igual para todos y vive aquí para no repetirlo:
la afinación, los nombres de nota, el ajuste de volumen y la escritura
de los WAV en su carpeta de `samples/`.
"""

import json

import numpy as np
import soundfile as sf

from src.paths import SAMPLES_DIR

SAMPLE_RATE = 44100

# Los nombres usan bemoles, igual que el analizador de samples.
NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

# Por encima de esto no se suman parciales: no aportan al timbre y están
# cerca de la frecuencia de Nyquist, donde producirían aliasing.
MAX_PARTIAL_HZ = 16000


def midi_to_frequency(midi):
    """Afinación estándar, A4 = 440 Hz."""
    return 440.0 * 2 ** ((midi - 69) / 12)


def note_name(midi):
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


def time_axis(duration):
    return np.arange(int(SAMPLE_RATE * duration)) / SAMPLE_RATE


def finish(audio, target_rms=0.16, peak_limit=0.8, rms_window=None):
    """
    Deja el audio a un volumen homogéneo y listo para guardar.

    Sin igualar volumen, las notas graves (con más energía) sonarían más
    fuertes que las agudas, y unos instrumentos más que otros.

    `rms_window` son los segundos iniciales con los que se mide el
    volumen. Los instrumentos percusivos (kalimba, marimba) se apagan
    enseguida: medirlos enteros los dejaría muy fuertes al principio, que
    es lo que se oye. Midiendo solo el arranque quedan al nivel de los
    sostenidos. Con None se mide la nota entera.
    """

    measured = audio

    if rms_window is not None:
        measured = audio[:int(rms_window * SAMPLE_RATE)]

    rms = np.sqrt(np.mean(measured ** 2))
    audio = audio * (target_rms / rms)

    peak = np.max(np.abs(audio))

    if peak > peak_limit:
        audio = audio * (peak_limit / peak)

    return audio.astype(np.float32)


def lowpass(signal, cutoff_hz):
    """Filtro paso bajo de un polo; suaviza ruido y clics sin dependencias."""

    alpha = 1 - np.exp(-2 * np.pi * cutoff_hz / SAMPLE_RATE)

    out = np.empty_like(signal)
    state = 0.0

    for i, value in enumerate(signal):
        state += alpha * (value - state)
        out[i] = state

    return out


def write_instrument(
    folder_name,
    display_name,
    file_prefix,
    first_midi,
    last_midi,
    make_note,
    mode="percusivo",
    loop=None,
    release=0.12
):
    """
    Genera `make_note(midi)` para cada nota y la guarda en
    samples/<folder_name>/<file_prefix>_<nota>.wav, junto con un
    instrumento.json que dice:

    - el nombre que verá la persona en el desplegable (con tildes y
      espacios, que en una carpeta serían incómodos);
    - cómo se comporta la nota al soltar la tecla: `mode` percusivo,
      apagable o sostenido, y para el sostenido el trozo estable `loop`
      (inicio, fin en segundos) que se repite mientras la tecla sigue
      pulsada. Ese trozo debe quedar tras el ataque y antes de la caída
      final de CADA nota del instrumento.
    """

    folder = SAMPLES_DIR / folder_name
    folder.mkdir(parents=True, exist_ok=True)

    for midi in range(first_midi, last_midi + 1):
        path = folder / f"{file_prefix}_{note_name(midi)}.wav"

        sf.write(path, make_note(midi), SAMPLE_RATE, subtype="PCM_16")

    config = {"nombre": display_name, "modo": mode}

    if loop is not None:
        config["bucle"] = list(loop)

    if mode != "percusivo":
        config["liberacion"] = release

    (folder / "instrumento.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )

    # El nombre.txt de versiones anteriores ya no hace falta.
    (folder / "nombre.txt").unlink(missing_ok=True)

    print(
        f"{display_name}: {last_midi - first_midi + 1} notas "
        f"({note_name(first_midi)} a {note_name(last_midi)}) en {folder}"
    )


def write_sounds(
    folder_name,
    display_name,
    sounds,
    mode="percusivo",
    release=0.12
):
    """
    Guarda sonidos sin altura (una batería) o con notas fijas.

    `sounds` es {nombre de archivo sin extensión: (nota, audio)}. La nota
    se escribe en el campo "notas" de instrumento.json, porque analizar
    el audio de un bombo no encontraría ninguna: es lo que permite
    ponerlos en el teclado y en el Piano Roll como cualquier otro
    instrumento.
    """

    folder = SAMPLES_DIR / folder_name
    folder.mkdir(parents=True, exist_ok=True)

    notes = {}

    for stem, (note, audio) in sounds.items():
        filename = f"{stem}.wav"

        sf.write(folder / filename, audio, SAMPLE_RATE, subtype="PCM_16")
        notes[filename] = note

    config = {"nombre": display_name, "modo": mode, "notas": notes}

    if mode != "percusivo":
        config["liberacion"] = release

    (folder / "instrumento.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )

    print(f"{display_name}: {len(sounds)} sonidos en {folder}")
