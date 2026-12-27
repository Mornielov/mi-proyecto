
from pathlib import Path

from src.sample_manager import (
    PROJECT_CHANNELS,
    PROJECT_SAMPLE_RATE,
    load_sample
)
from src.sample_analyzer import analyze_sample
from src.instrument_library import is_voice_folder, load_note_overrides

_SEMITONE = {
    "C": 0, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5,
    "Gb": 6, "G": 7, "Ab": 8, "A": 9, "Bb": 10, "B": 11
}


def load_instrument(folder_path):
    """
    Carga los WAV de una carpeta y genera
    un catálogo de samples con sus notas.
    """

    folder = Path(folder_path)

    if not folder.exists():
        raise FileNotFoundError(
            f"No existe la carpeta: {folder}"
        )

    # La voz no tiene WAV: se sintetiza (ver voice_bank.py). Se importa
    # aquí para que quien no usa la voz no cargue el sintetizador.
    if is_voice_folder(folder):
        from src.voice_bank import default_catalog

        return default_catalog()

    instrument = []

    # Notas fijadas a mano en instrumento.json (sonidos sin altura, como
    # una batería): mandan sobre lo que diga el análisis.
    overrides = load_note_overrides(folder)

    for file_path in sorted(folder.glob("*.wav")):

        sample = load_sample(
            file_path,
            PROJECT_SAMPLE_RATE,
            PROJECT_CHANNELS
        )
        analysis = analyze_sample(sample)

        if file_path.name in overrides:
            note, octave = overrides[file_path.name]

            analysis["note"] = note
            analysis["octave"] = octave
            analysis["cents"] = 0
            analysis["fundamental_frequency"] = (
                440.0 * 2 ** (((octave + 1) * 12 + _SEMITONE[note] - 69) / 12)
            )

        instrument.append({
            "sample": sample,
            "name": sample.name,
            "note": analysis["note"],
            "octave": analysis["octave"],
            "frequency": analysis["fundamental_frequency"],
            "cents": analysis["cents"]
        })

    return instrument
