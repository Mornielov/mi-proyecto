"""
Genera desde cero un instrumento de voz cantada: "Voz A". No usa
grabaciones ni archivos de terceros.

    python -m tools.generar_voz

CÓMO SE HACE UNA VOCAL
    Una voz humana son dos cosas separadas (modelo fuente-filtro):
      - la FUENTE: las cuerdas vocales vibran y producen un tono con
        muchos armónicos, cada vez más débiles hacia los agudos;
      - el FILTRO: la garganta y la boca resuenan en unas frecuencias
        fijas (los FORMANTES) y eso es lo que distingue una "a" de una
        "i": la fuente es la misma, cambian los formantes.

    Aquí la fuente se construye sumando armónicos (síntesis aditiva), no
    con un filtro sobre un tren de pulsos. Así no hay aliasing y cada
    armónico recibe exactamente la ganancia del filtro en su frecuencia,
    aunque la afinación se mueva por el vibrato.

LO QUE LA HACE SONAR A CANTO Y NO A ROBOT
    Un tono perfectamente estable con formantes fijos suena a órgano
    con vocal. Lo que hace que se oiga una persona son detalles pequeños:
      - vibrato que entra tarde (la voz sostiene recta y luego ondula);
      - un deslizamiento corto desde algo más grave al empezar la nota;
      - micro-variaciones aleatorias de afinación y de formantes;
      - soplo (aire) en el ataque y un poco durante toda la nota,
        filtrado por los mismos formantes que la voz;
      - "formante del cantante": un refuerzo cerca de 3 kHz que permite
        a un cantante destacar sobre una orquesta y da brillo moderno;
      - en notas agudas el primer formante sube siguiendo al tono, como
        hacen las sopranos; si no, la "a" aguda se apagaría.

LÍMITES QUE CONVIENE SABER
    Sigue siendo síntesis por reglas: suena a voz sintética limpia, no a
    una persona real ni a un Vocaloid comercial (esos usan grabaciones).
    Por ahora solo se genera la "a"; la tabla ya tiene las otras cuatro
    vocales para las siguientes fases.

Todo el azar usa semillas fijas: ejecutar el script dos veces da
exactamente los mismos archivos.
"""

import numpy as np

from tools.sintesis import (
    MAX_PARTIAL_HZ,
    SAMPLE_RATE,
    midi_to_frequency,
    write_instrument
)

# Formantes F1..F5 en Hz de cada vocal (japonesas, voz media). Las
# diferencias entre vocales son pequeñas en papel y enormes al oído.
VOWELS = {
    "a": (800, 1250, 2800, 3400, 4500),
    "i": (300, 2300, 3000, 3500, 4500),
    "u": (350, 1300, 2400, 3300, 4500),
    "e": (500, 1900, 2600, 3400, 4500),
    "o": (500, 900, 2500, 3400, 4500),
}

# Anchura de banda de cada formante: cuanto más estrecho, más marcada la
# resonancia. Los agudos son más anchos porque se amortiguan antes.
BANDWIDTHS = (80, 90, 120, 130, 140)

LOWEST_MIDI = 48     # C3
HIGHEST_MIDI = 84    # C6

# Vibrato: 5,5 Hz es lo habitual al cantar. La longitud del bucle es un
# número entero de ciclos de vibrato para que, al repetirse mientras se
# mantiene la tecla, la afinación enlace sin saltos.
VIBRATO_HZ = 5.5
VIBRATO_CENTS = 35
LOOP_CYCLES = 6

# El vibrato empieza a los 0,3 s y llega a su fuerza completa a los
# 0,8 s; el bucle empieza después, cuando la nota ya es estable.
LOOP_START = 0.9
LOOP_END = LOOP_START + LOOP_CYCLES / VIBRATO_HZ
TAIL_SECONDS = 0.4
DURATION = LOOP_END + 0.06 + TAIL_SECONDS

# Cada cuántas muestras se recalculan las ganancias de los armónicos.
# Cambian despacio (vibrato, micro-variaciones), así que 1,5 ms basta.
CONTROL_HOP = 64


def _resonance(freq, centers, bandwidths):
    """
    Ganancia combinada de los formantes en `freq`.

    `freq` y `centers` se combinan por broadcasting. Es la respuesta de
    un resonador de dos polos: vale ~1 lejos de la resonancia y sube
    hasta centro/anchura en ella.
    """

    gain = np.ones(np.broadcast(freq, centers[0]).shape)

    for center, width in zip(centers, bandwidths):
        gain = gain / np.sqrt(
            (1 - (freq / center) ** 2) ** 2
            + (freq * width / center ** 2) ** 2
        )

    return gain


def _singer_formant(freq):
    """Refuerzo ancho alrededor de 2,9 kHz (ver el docstring)."""

    return 1 + 1.6 / (1 + ((freq - 2900) / 400) ** 2)


def _smooth_noise(rng, count, wander_hz, control_rate):
    """Variación lenta y suave (±1) para las micro-variaciones."""

    noise = rng.standard_normal(count)

    # Media móvil con una ventana de ~1/wander_hz s: deja solo lo lento.
    window = max(1, int(control_rate / wander_hz))
    smooth = np.convolve(noise, np.ones(window) / window, mode="same")

    return smooth / (np.max(np.abs(smooth)) + 1e-12)


def make_vowel_note(midi, vowel="a", duration=DURATION):
    """Devuelve el audio (mono, float, RMS estable ~0,16) de una vocal."""

    f_nominal = midi_to_frequency(midi)
    rng = np.random.default_rng(midi * 31 + ord(vowel))

    n = int(SAMPLE_RATE * duration)

    control_t = np.arange(0, n + CONTROL_HOP, CONTROL_HOP) / SAMPLE_RATE
    control_rate = SAMPLE_RATE / CONTROL_HOP
    t = np.arange(n) / SAMPLE_RATE

    # --- Afinación a lo largo de la nota (en semitonos) ---------------

    vibrato_depth = np.clip((control_t - 0.3) / 0.5, 0, 1)
    vibrato = (
        vibrato_depth * VIBRATO_CENTS / 100
        * np.sin(2 * np.pi * VIBRATO_HZ * control_t)
    )
    scoop = -0.5 * np.exp(-control_t / 0.05)
    jitter = 0.05 * _smooth_noise(rng, len(control_t), 12, control_rate)

    f0_control = f_nominal * 2 ** ((vibrato + scoop + jitter) / 12)

    f0 = np.interp(t, control_t, f0_control)
    phase = 2 * np.pi * np.cumsum(f0) / SAMPLE_RATE

    # --- Formantes a lo largo de la nota ------------------------------

    base = np.array(VOWELS[vowel], dtype=float)
    centers = np.tile(base[:, None], (1, len(control_t)))

    # Primer formante siguiendo al tono en las notas agudas.
    centers[0] = np.where(
        f0_control > 0.8 * base[0],
        np.maximum(base[0], 0.95 * f0_control),
        base[0]
    )

    # Micro-variaciones de ±1,5 % en cada formante, independientes.
    for row in range(len(centers)):
        centers[row] *= 1 + 0.015 * _smooth_noise(
            rng, len(control_t), 6, control_rate
        )

    # --- Volumen a lo largo de la nota --------------------------------

    attack = np.clip(t / 0.04, 0, 1)
    attack = attack * attack * (3 - 2 * attack)            # sin clic

    tail_start = duration - TAIL_SECONDS
    tail = np.clip((duration - t) / TAIL_SECONDS, 0, 1)
    tail = np.where(t < tail_start, 1.0, np.sin(tail * np.pi / 2) ** 2)

    envelope = attack * tail

    # --- Suma de armónicos --------------------------------------------

    voiced = np.zeros(n)

    for k in range(1, int(MAX_PARTIAL_HZ / f_nominal) + 1):
        freq = k * f0_control

        # Fuente: caída de unos 6 dB por octava (-12 dB de la onda
        # glótica y +6 dB de la radiación por los labios).
        gain = 1 / (1 + freq / 700)
        gain = gain * _resonance(freq, centers, BANDWIDTHS)
        gain = gain * _singer_formant(freq)

        # Corte suave de los últimos armónicos para no dejar un escalón.
        gain = gain * np.clip((MAX_PARTIAL_HZ - freq) / 2000, 0, 1)

        voiced += np.interp(t, control_t, gain) * np.sin(k * phase)

    voiced *= envelope

    # --- Soplo ---------------------------------------------------------

    spectrum = np.fft.rfft(rng.standard_normal(n))
    bins = np.fft.rfftfreq(n, 1 / SAMPLE_RATE)

    shape = _resonance(
        bins[:, None], base[:, None], BANDWIDTHS
    )[:, 0]
    shape = shape * (bins / (bins + 1500))                 # sin graves

    breath = np.fft.irfft(spectrum * shape, n)
    breath /= np.sqrt(np.mean(breath ** 2)) + 1e-12

    steady = (t >= LOOP_START) & (t <= LOOP_END)
    voiced_rms = np.sqrt(np.mean(voiced[steady] ** 2))

    breath_level = 0.05 + 0.35 * np.exp(-t / 0.05)
    audio = voiced + breath * breath_level * voiced_rms * envelope

    # --- Volumen final -------------------------------------------------

    # Se mide en el trozo estable (el que se repite al mantener la
    # tecla) para que todas las notas suenen igual de fuertes.
    rms = np.sqrt(np.mean(audio[steady] ** 2))
    audio = audio * (0.16 / rms)

    peak = np.max(np.abs(audio))

    if peak > 0.8:
        audio = audio * (0.8 / peak)

    return audio.astype(np.float32)


def main():
    write_instrument(
        folder_name="voz_a",
        display_name="Voz A",
        file_prefix="VozA",
        first_midi=LOWEST_MIDI,
        last_midi=HIGHEST_MIDI,
        make_note=lambda midi: make_vowel_note(midi, "a"),
        mode="sostenido",
        loop=(round(LOOP_START, 4), round(LOOP_END, 4)),
        release=0.18
    )


if __name__ == "__main__":
    main()
