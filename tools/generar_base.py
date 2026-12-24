"""
Genera desde cero los instrumentos del generador de bases: una batería
y un bajo. No usa grabaciones ni archivos de terceros.

    python -m tools.generar_base

BATERÍA (carpeta samples/bateria/)
    Cinco sonidos, cada uno en una nota fija (ver DRUM_NOTES) para que se
    puedan escribir en el Piano Roll y tocar con el teclado:
    bombo C2, caja D2, palmada Eb2, hi-hat cerrado Gb2 y abierto Bb2.
    Se hacen con lo mínimo que tiene el sonido real de cada uno:
      - bombo: un seno que cae en frecuencia (de ~150 a ~45 Hz) más un
        clic breve de ruido que da el ataque;
      - caja: un seno medio (cuerpo) más ruido sin graves (el "chasquido");
      - palmada: varias ráfagas de ruido casi seguidas;
      - hi-hats: ruido solo de agudos con caída muy rápida (cerrado) o
        lenta (abierto).

BAJO (carpeta samples/bajo/)
    25 notas de C1 a C3. Un seno con segundo y tercer armónico más
    fuertes cuanto más grave es la nota: un seno de 33 Hz puro no se oye
    en un portátil ni en unos auriculares pequeños, y los armónicos hacen
    que se reconozca la nota aunque no se reproduzca el fundamental.

Todo el azar usa semillas fijas: ejecutar el script dos veces da
exactamente los mismos archivos.
"""

import numpy as np

from tools.sintesis import (
    SAMPLE_RATE,
    finish,
    lowpass,
    midi_to_frequency,
    time_axis,
    write_instrument,
    write_sounds
)

# Nota fija de cada sonido de la batería (la usa el generador de bases).
DRUM_NOTES = {
    "bombo": "C2",
    "caja": "D2",
    "palmada": "Eb2",
    "hihat_cerrado": "Gb2",
    "hihat_abierto": "Bb2",
}


def _noise(seconds, seed):
    return np.random.default_rng(seed).uniform(
        -1.0, 1.0, int(SAMPLE_RATE * seconds)
    )


def _highpass(signal, cutoff_hz):
    return signal - lowpass(signal, cutoff_hz)


def _steep_lowpass(signal, cutoff_hz, passes=4):
    """
    Paso bajo de pendiente fuerte (un polo por pasada). Con una sola
    pasada el ruido blanco apenas se atenúa por encima del corte y el
    sonido sigue siseando.
    """

    for _ in range(passes):
        signal = lowpass(signal, cutoff_hz)

    return signal


def _stereo(mono, peak):
    """Estéreo con el pico en `peak` y un fundido final contra clics."""

    mono = np.asarray(mono, dtype=np.float64)
    mono = mono * (peak / np.max(np.abs(mono)))

    fade = int(0.004 * SAMPLE_RATE)
    mono[-fade:] *= np.linspace(1.0, 0.0, fade)

    mono = mono.astype(np.float32)

    return np.column_stack([mono, mono])


def kick():
    t = time_axis(0.55)

    frequency = 45.0 + 105.0 * np.exp(-t / 0.035)
    phase = 2 * np.pi * np.cumsum(frequency) / SAMPLE_RATE

    body = np.sin(phase) * np.exp(-t / 0.16)

    # El clic va sin agudos extremos: un bombo con mucho ruido agudo
    # suena a chasquido y no a golpe.
    click = _steep_lowpass(_noise(0.55, 1), 2500) * np.exp(-t / 0.003) * 0.6

    return _stereo(np.tanh(1.3 * (body + click)), 0.95)


def snare():
    t = time_axis(0.35)

    body = np.sin(2 * np.pi * 185 * t) * np.exp(-t / 0.05)
    # Ruido entre ~1,8 y 7 kHz: el ruido blanco entero suena a siseo.
    snap = _steep_lowpass(_highpass(_noise(0.35, 2), 1800), 6000)
    snap = snap * np.exp(-t / 0.09)

    return _stereo(0.6 * body + snap, 0.85)


def clap():
    t = time_axis(0.30)
    noise = _steep_lowpass(_highpass(_noise(0.30, 3), 900), 4500)

    envelope = np.zeros_like(t)

    # Tres golpes casi seguidos y una cola: eso es lo que hace que suene
    # a manos y no a una caja.
    for start in (0.0, 0.011, 0.023):
        local = np.clip(t - start, 0, None)
        envelope += np.where(t >= start, np.exp(-local / 0.004), 0.0)

    envelope += np.where(t >= 0.034, np.exp(-(t - 0.034) / 0.07), 0.0)

    return _stereo(noise * envelope, 0.8)


def hihat(seconds, tau, seed):
    t = time_axis(seconds)
    noise = _steep_lowpass(_highpass(_noise(seconds, seed), 6500), 9500, 3)

    return _stereo(noise * np.exp(-t / tau), 0.55)


def bass_note(midi):
    frequency = midi_to_frequency(midi)
    t = time_axis(2.2)

    # Más armónicos en las notas graves (ver el docstring del módulo).
    low = float(np.clip((midi_to_frequency(48) - frequency) / 60.0, 0.0, 1.0))

    phase = 2 * np.pi * frequency * t

    wave = (
        np.sin(phase)
        + (0.30 + 0.35 * low) * np.sin(2 * phase)
        + (0.12 + 0.20 * low) * np.sin(3 * phase)
    )

    attack = np.clip(t / 0.006, 0.0, 1.0)
    envelope = attack * np.exp(-t / 1.1) * np.clip((2.2 - t) / 0.15, 0, 1)

    audio = np.tanh(1.5 * wave) * envelope

    audio = finish(audio, target_rms=0.18, peak_limit=0.85, rms_window=0.5)

    return np.column_stack([audio, audio])


def main():
    write_sounds(
        "bateria",
        "Batería",
        {
            "bombo": (DRUM_NOTES["bombo"], kick()),
            "caja": (DRUM_NOTES["caja"], snare()),
            "palmada": (DRUM_NOTES["palmada"], clap()),
            "hihat_cerrado": (
                DRUM_NOTES["hihat_cerrado"], hihat(0.12, 0.02, 4)
            ),
            "hihat_abierto": (
                DRUM_NOTES["hihat_abierto"], hihat(0.55, 0.12, 5)
            ),
        }
    )

    write_instrument(
        "bajo",
        "Bajo",
        "bajo",
        24,
        48,
        bass_note,
        mode="apagable",
        release=0.1
    )


if __name__ == "__main__":
    main()
