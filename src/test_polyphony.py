
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from src.sample_catalog import load_instrument
from src.audio_engine import AudioEngine
project_folder = Path(__file__).resolve().parent.parent
samples_folder = project_folder / "samples"
app = QApplication(sys.argv)
instrument = load_instrument(samples_folder)
engine = AudioEngine()

print("\nPRUEBA DE POLIFONÍA")
print("-------------------")

# Seleccionamos tres notas.
notes = ["C", "E", "G"]

selected = [
    item for item in instrument
    if item["note"] in notes
]

for item in selected:
    print(
        f"Añadiendo {item['note']}{item['octave']}"
    )
    engine.trigger(item["sample"])

print(f"\nVoces activas: {len(engine.voices)}")
print("Deberías escuchar las tres notas simultáneamente.")

input("\nPulsa ENTER para detener el audio...")

engine.stop()

print("Motor detenido correctamente.")

app.quit()
