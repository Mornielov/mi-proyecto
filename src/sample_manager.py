
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf


@dataclass
class AudioSample:
    """Contiene los datos y la información de un sample."""

    name: str
    path: Path
    audio: np.ndarray
    sample_rate: int
    channels: int
    frames: int
    duration: float


def load_sample(file_path: str | Path) -> AudioSample:
    """
    Carga un archivo de audio y devuelve sus datos.

    El archivo original no se modifica.
    """

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo: {path}")

    if not path.is_file():
        raise ValueError(f"La ruta no es un archivo: {path}")

    # Leemos el audio como números decimales.
    # always_2d garantiza que siempre tengamos
    # una estructura de muestras y canales.
    audio, sample_rate = sf.read(
        path,
        dtype="float32",
        always_2d=True
    )

    frames = len(audio)
    channels = audio.shape[1]
    duration = frames / sample_rate

    return AudioSample(
        name=path.name,
        path=path,
        audio=audio,
        sample_rate=sample_rate,
        channels=channels,
        frames=frames,
        duration=duration
    )
