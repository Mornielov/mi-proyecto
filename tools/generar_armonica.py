"""
Genera desde cero los samples de una armónica, sin grabar nada.

Para volver a crearlos (o cambiar el sonido), desde la raíz del proyecto:

    python -m tools.generar_armonica

Escribe un WAV por nota en samples/armonica/, de C4 a C6 (todos los
semitonos, 25 notas). Cada WAV se llama `Armonica_C4.wav`, etc., y el
programa detecta su nota analizando el audio, igual que con cualquier
otro instrumento.

CÓMO SE CONSTRUYE EL SONIDO
---------------------------
Una armónica suena por lengüetas metálicas que vibran con el aire. Se
imitan esos rasgos, cada uno por una razón audible:

- Timbre rico en armónicos: la lengüeta da una onda casi en diente de
  sierra. Se suman los armónicos con amplitud 1/n elevada a un exponente
  y se realzan los de la zona de 1,5 a 3 kHz, donde la caja de la
  armónica y la boca dan ese carácter nasal.
- Dos lengüetas por nota, ligeramente desafinadas entre sí (unos 5
  cents). Las armónicas de verdad llevan dos por agujero; la diferencia
  produce un batido lento que da calidez y es lo que distingue una
  armónica de un sonido electrónico plano.
- Ataque con soplido: un golpe corto de ruido filtrado al empezar y un
  poco de aire constante, porque la nota no aparece de golpe.
- Afinación que "sube" al empezar: la lengüeta arranca unos cents por
  debajo y se estabiliza en milisegundos.
- Respiración y vibrato suaves: la intensidad y la afinación ondulan muy
  poco, y el vibrato entra tras un instante, como al tocar con las manos.
- Final con caída: la nota termina en silencio para que no haya un clic
  al acabar el sample.

Todo el azar usa una semilla fija: ejecutar el script dos veces da
exactamente los mismos archivos.
"""

import numpy as np
import soundfile as sf

from src.paths import SAMPLES_DIR

SAMPLE_RATE = 44100
DURATION = 1.8          # segundos por nota
LOWEST_MIDI = 60        # C4
HIGHEST_MIDI = 84       # C6

# Los nombres usan bemoles, igual que el analizador de samples.
NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]


def midi_to_frequency(midi):
    """Afinación estándar, A4 = 440 Hz."""
    return 440.0 * 2 ** ((midi - 69) / 12)


def note_name(midi):
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


def reed(frequency, t, rng, detune_cents):
    """
    Una lengüeta: serie de armónicos con la forma de espectro de arriba.

    La frecuencia puede variar en el tiempo (ataque y vibrato), así que
    se integra para obtener la fase en lugar de usar sin(2*pi*f*t).
    """

    cents = detune_cents + frequency_modulation_cents(t)
    inst_freq = frequency * 2 ** (cents / 1200)

    phase = 2 * np.pi * np.cumsum(inst_freq) / SAMPLE_RATE

    signal = np.zeros_like(t)

    n = 1
    while n * frequency < 16000:
        # Caída natural de una onda de diente de sierra.
        amplitude = n ** -1.05

        # Realce de la zona del carácter nasal (1,5 a 3 kHz).
        amplitude *= 1 + 1.6 * np.exp(
            -((n * frequency - 2200.0) / 900.0) ** 2
        )

        signal += amplitude * np.sin(n * phase + rng.uniform(0, 2 * np.pi))
        n += 1

    return signal


def frequency_modulation_cents(t):
    """
    Desviación de afinación, en cents, a lo largo de la nota.

    - Al empezar arranca 28 cents por debajo y sube en unos 45 ms.
    - A partir de 0,35 s entra un vibrato suave de 5,3 Hz y 4 cents.
    """

    rise = -28 * np.exp(-t / 0.018)

    vibrato_depth = 4.0 * np.clip((t - 0.35) / 0.4, 0, 1)
    vibrato = vibrato_depth * np.sin(2 * np.pi * 5.3 * t)

    return rise + vibrato


def envelope(t):
    """Intensidad: ataque rápido, soplido de arranque, respiración y caída."""

    attack = 1 - np.exp(-t / 0.035)

    # Un pequeño pico al arrancar, como el golpe de aire.
    onset = 1 + 0.35 * np.exp(-t / 0.06)

    # Ondulación lenta de la respiración.
    breath = 1 + 0.035 * np.sin(2 * np.pi * 4.1 * t + 0.7)

    # Caída final hasta el silencio total.
    release_start = DURATION - 0.35
    release = np.clip((DURATION - t) / (DURATION - release_start), 0, 1)
    release = release ** 1.5

    return attack * onset * breath * release


def breath_noise(t, rng):
    """Aire del soplido: ruido sin graves, fuerte al empezar y muy bajo después."""

    noise = rng.standard_normal(len(t))

    # Quita los graves restando una versión suavizada (filtro paso alto simple).
    kernel = np.ones(24) / 24
    noise -= np.convolve(noise, kernel, mode="same")

    return noise * (0.012 + 0.05 * np.exp(-t / 0.05))


def make_note(midi):
    """Devuelve el audio (mono, float, pico 0.8) de una nota."""

    frequency = midi_to_frequency(midi)

    # Semilla fija por nota: mismo resultado en cada ejecución.
    rng = np.random.default_rng(midi)

    t = np.arange(int(SAMPLE_RATE * DURATION)) / SAMPLE_RATE

    # Dos lengüetas desafinadas entre sí, centradas en la nota para que
    # la afinación media sea la exacta.
    audio = (
        reed(frequency, t, rng, -2.5)
        + 0.9 * reed(frequency, t, rng, +2.5)
    )

    audio = audio * envelope(t)
    audio = audio + breath_noise(t, rng) * envelope(t) ** 0.5

    # Misma sonoridad en todas las notas: sin esto las graves, que
    # tienen más energía en armónicos, sonarían más fuertes que las agudas.
    rms = np.sqrt(np.mean(audio ** 2))
    audio = audio * (0.16 / rms)

    peak = np.max(np.abs(audio))

    if peak > 0.8:
        audio = audio * (0.8 / peak)

    return audio.astype(np.float32)


def main():
    folder = SAMPLES_DIR / "armonica"
    folder.mkdir(parents=True, exist_ok=True)

    for midi in range(LOWEST_MIDI, HIGHEST_MIDI + 1):
        path = folder / f"Armonica_{note_name(midi)}.wav"

        sf.write(path, make_note(midi), SAMPLE_RATE, subtype="PCM_16")

    print(f"{HIGHEST_MIDI - LOWEST_MIDI + 1} notas en {folder}")


if __name__ == "__main__":
    main()
