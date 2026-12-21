
import time

from src.audio_engine import AudioEngine
from src.app_info import APP_NAME
from src.paths import SAMPLES_DIR
from src.sample_catalog import load_instrument
from src.sample_processor import trim_sample


BPM = 108
NOTE_LENGTH = 1.7

# Cargamos nuestro instrumento.
instrument = load_instrument(SAMPLES_DIR)

# Creamos un banco de notas.
bank = {}

for item in instrument:
    key = (item["note"], item["octave"])
    bank[key[0] + str(key[1])] = trim_sample(
        item["sample"],
        0,
        min(NOTE_LENGTH, item["sample"].duration)
    )

# Cada compás tiene ocho posiciones (corcheas).
A = [
    ["C4", "G4"], ["Eb4"], ["G4", "Bb4"], ["C5"],
    ["Bb3", "F4"], ["G4"], ["Eb4", "G4"], ["D4"]
]

B = [
    ["C4", "Eb4", "G4"], [], ["Bb4"], ["G4"],
    ["Ab4", "C5"], ["Bb4"], ["G4"], ["Eb4"]
]

C = [
    ["F4", "C5"], ["D5"], ["C5", "Ab4"], ["G4"],
    ["Eb4", "Bb4"], ["G4"], ["F4", "Ab4"], ["G4"]
]

D = [
    ["C4", "G4", "C5"], [], ["Bb4"], ["Ab4"],
    ["G4", "Eb4"], ["D4"], ["C4", "Eb4", "G4"], []
]

# Estructura de la canción.
song = [
    A, B,                  # Introducción
    A, B, C, D,            # Primera sección
    A, B, C, D,            # Repetición
    C, D,                  # Cierre
    A, B                   # Outro
]

engine = AudioEngine()

step_duration = 60 / BPM / 2

print(APP_NAME)
print("Playing: Pequeñas órbitas")
print(f"BPM: {BPM}")

try:
    for bar_number, bar in enumerate(song, start=1):
        print(f"Compás {bar_number}/{len(song)}")

        for step in bar:
            for note in step:
                if note in bank:
                    engine.trigger(bank[note])
                else:
                    print(f"Nota no encontrada: {note}")

            time.sleep(step_duration)

    # Dejamos terminar las últimas notas.
    time.sleep(NOTE_LENGTH + 0.3)

finally:
    engine.stop()

print("Fin de la canción.")
