
from src.paths import SAMPLES_DIR
from src.sample_manager import load_sample
from src.sample_processor import trim_sample


sample = load_sample(
    SAMPLES_DIR / "Steel_Tongue_Drum_SFX_03-2.wav"
)

trimmed = trim_sample(
    sample,
    11.5,
    13.0
)

print("SAMPLE ORIGINAL")
print("Duración:", sample.duration)
print("Frames:", sample.frames)

print("\nSAMPLE RECORTADO")
print("Duración:", trimmed.duration)
print("Frames:", trimmed.frames)

print("\n¿Son objetos diferentes?")
print(sample is not trimmed)

print("\n¿El original conserva su duración?")
print(sample.duration == 35.69090702947846)
