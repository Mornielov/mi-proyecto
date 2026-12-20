
from src.sample_manager import load_sample

sample = load_sample(
    r"C:\Users\morni\Downloads\SS_Tongue_Drum_SFX_CC0\SS_Tongue_Drum_SFX_CC0\Steel_Tongue_Drum_SFX_03-2.wav"

)

print("Nombre:", sample.name)
print("Duración:", sample.duration)
print("Frecuencia:", sample.sample_rate)
print("Canales:", sample.channels)
print("Frames:", sample.frames)
print("Forma de los datos:", sample.audio.shape)
