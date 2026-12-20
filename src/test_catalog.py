
from pathlib import Path

from src.sample_catalog import load_instrument


project_folder = Path(__file__).resolve().parent.parent
samples_folder = project_folder / "samples"

instrument = load_instrument(samples_folder)

print(f"\nINSTRUMENTO CARGADO: {len(instrument)} samples\n")

for item in instrument:
    print(
        f"{item['note']}{item['octave']} "
        f"-> {item['name']} "
        f"({item['frequency']:.2f} Hz)"
    )
