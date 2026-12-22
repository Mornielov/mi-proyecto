
from pathlib import Path

from src.sample_manager import (
    PROJECT_CHANNELS,
    PROJECT_SAMPLE_RATE,
    load_sample
)
from src.sample_analyzer import analyze_sample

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

    instrument = []

    for file_path in sorted(folder.glob("*.wav")):

        sample = load_sample(
            file_path,
            PROJECT_SAMPLE_RATE,
            PROJECT_CHANNELS
        )
        analysis = analyze_sample(sample)

        instrument.append({
            "sample": sample,
            "name": sample.name,
            "note": analysis["note"],
            "octave": analysis["octave"],
            "frequency": analysis["fundamental_frequency"],
            "cents": analysis["cents"]
        })

    return instrument
