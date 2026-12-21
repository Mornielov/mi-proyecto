
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import soundfile as sf

from src.audio_utils import convert_audio


# Formato interno estándar. Los samples que se cargan para tocar, como el
# instrumento o los que se importan a mano, se llevan a este formato para
# que todos encajen en el motor y en el exportador, que mezclan audio con
# la misma frecuencia y el mismo número de canales. Es el formato de los
# samples incluidos en la carpeta samples/.
PROJECT_SAMPLE_RATE = 44100
PROJECT_CHANNELS = 2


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


def convert_sample(
    sample: AudioSample,
    sample_rate: int | None = None,
    channels: int | None = None
) -> AudioSample:
    """
    Devuelve el sample con la frecuencia y los canales indicados.

    Un valor None significa "dejarlo como está". Si no hay nada que
    cambiar, devuelve el mismo objeto. Si lo hay, crea uno nuevo y el
    original permanece intacto.
    """

    target_rate = sample_rate or sample.sample_rate
    target_channels = channels or sample.channels

    if (
        target_rate == sample.sample_rate
        and target_channels == sample.channels
    ):
        return sample

    audio = convert_audio(
        sample.audio,
        sample.sample_rate,
        target_rate,
        target_channels
    )

    return replace(
        sample,
        audio=audio,
        sample_rate=target_rate,
        channels=target_channels,
        frames=len(audio),
        duration=len(audio) / target_rate
    )


def load_sample(
    file_path: str | Path,
    sample_rate: int | None = None,
    channels: int | None = None
) -> AudioSample:
    """
    Carga un archivo de audio y devuelve sus datos.

    El archivo original no se modifica. Si se indican sample_rate o
    channels, el sample se convierte a ese formato al cargarlo.
    """

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo: {path}")

    if not path.is_file():
        raise ValueError(f"La ruta no es un archivo: {path}")

    # Leemos el audio como números decimales.
    # always_2d garantiza que siempre tengamos
    # una estructura de muestras y canales.
    audio, file_rate = sf.read(
        path,
        dtype="float32",
        always_2d=True
    )

    frames = len(audio)
    file_channels = audio.shape[1]
    duration = frames / file_rate

    sample = AudioSample(
        name=path.name,
        path=path,
        audio=audio,
        sample_rate=file_rate,
        channels=file_channels,
        frames=frames,
        duration=duration
    )

    return convert_sample(sample, sample_rate, channels)
