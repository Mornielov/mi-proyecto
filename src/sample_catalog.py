
from pathlib import Path

from sample_manager import load_sample
from sample_analyzer import analyze_sample
from src.sample_manager import load_sample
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

        sample = load_sample(file_path)
        analysis = analyze_sample(sample)

        instrument.append({
            "sample": sample,
            "name": sample.name,
            "note": analysis["note"],
            "octave": analysis["octave"],
            "frequency": analysis["dominant_frequency"],
            "cents": analysis["cents"]
        })

    return instrument
