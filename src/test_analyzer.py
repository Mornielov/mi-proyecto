
from pathlib import Path

from src.sample_analyzer import analyze_folder


project_folder = Path(__file__).resolve().parent.parent
samples_folder = project_folder / "samples"

results = analyze_folder(samples_folder)

print(f"\nSAMPLES ANALIZADOS: {len(results)}\n")

for result in results:
    print("-" * 55)
    print(f"Archivo: {result['name']}")
    print(f"Nota estimada: {result['note']}{result['octave']}")
    print(
        f"Frecuencia detectada: "
        f"{result['dominant_frequency']:.2f} Hz"
    )
    print(
        f"Frecuencia de afinación: "
        f"{result['note_frequency']:.2f} Hz"
    )
    print(f"Desviación: {result['cents']:+.2f} cents")
    print(f"Duración: {result['duration']:.2f} s")
