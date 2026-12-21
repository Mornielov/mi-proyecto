
import sys

from PySide6.QtCore import QCoreApplication, QTimer

from src.app_info import APP_NAME
from src.audio_engine import AudioEngine
from src.paths import SAMPLES_DIR
from src.sample_catalog import load_instrument
from src.sample_processor import trim_sample
from src.pattern import create_small_orbits_song
from src.pattern_player import PatternPlayer


def main():

    app = QCoreApplication(sys.argv)

    # Cargar instrumento.
    instrument = load_instrument(SAMPLES_DIR)

    # Preparar banco de muestras.
    bank = {}

    for item in instrument:
        note_name = item["note"] + str(item["octave"])

        bank[note_name] = trim_sample(
            item["sample"],
            0,
            min(1.7, item["sample"].duration)
        )

    # Crear canción.
    song = create_small_orbits_song()

    # Crear motor y reproductor.
    engine = AudioEngine()

    player = PatternPlayer(
        audio_engine=engine,
        sample_bank=bank
    )

    # Mostrar progreso.
    player.position_changed.connect(
        lambda bar, step, name: print(
            f"Compás {bar + 1}/{len(song.arrangement)} "
            f"| Patrón {name} "
            f"| Paso {step + 1}/{song.steps_per_bar}"
        )
    )

    player.finished.connect(
        lambda: QTimer.singleShot(1800, app.quit)
    )

    print(APP_NAME)
    print(f"Playing: {song.title}")
    print(f"BPM: {song.bpm}")
    print(f"Compases: {len(song.arrangement)}")
    print("")

    player.start(song)

    app.exec()

    engine.stop()

    print("\nFin de la canción.")


if __name__ == "__main__":
    main()
