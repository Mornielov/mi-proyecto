
from src.paths import SAMPLES_DIR
from src.sample_manager import load_sample

sample = load_sample(
    SAMPLES_DIR / "Steel_Tongue_Drum_SFX_03-2.wav"
)

print("Nombre:", sample.name)
print("Duración:", sample.duration)
print("Frecuencia:", sample.sample_rate)
print("Canales:", sample.channels)
print("Frames:", sample.frames)
print("Forma de los datos:", sample.audio.shape)
