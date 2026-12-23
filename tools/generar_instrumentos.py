"""
Genera desde cero los samples de varios instrumentos, sin grabar nada.

Desde la raíz del proyecto:

    python -m tools.generar_instrumentos              # todos
    python -m tools.generar_instrumentos kalimba      # solo uno

Cada instrumento se escribe en su carpeta de samples/ (una nota por WAV
y un nombre.txt con el nombre para el desplegable). La armónica tiene su
propio script: `python -m tools.generar_armonica`.

NOTAS GENERALES DE DISEÑO
-------------------------
- Cada instrumento mezcla parciales (sinusoides) con su propia envolvente.
  Lo que distingue un instrumento de otro es sobre todo QUÉ parciales
  tiene (armónicos exactos como en una flauta, o inarmónicos como en una
  barra de madera o metal) y CÓMO se apagan cada uno (los agudos mueren
  antes, y por eso la nota se "redondea" mientras suena).
- Los parciales de las barras y lengüetas fijas (kalimba, caja de
  música) siguen la física de una barra empotrada por un extremo: sus
  frecuencias son 1, 6,27 y 17,55 veces la fundamental, no múltiplos
  enteros. Por eso suenan a metal o madera y no a un órgano.
- Todo el azar usa semillas fijas: ejecutar el script dos veces da
  exactamente los mismos archivos.
- Los instrumentos percusivos (kalimba, marimba, caja de música) duran
  un tiempo fijo y se apagan solos. Los sostenidos (flauta, órgano,
  armónica) llevan además un trozo estable que el motor repite mientras
  la tecla sigue pulsada, y se apagan al soltarla; el piano eléctrico se
  apaga al soltar, como con un apagador. Todo eso se escribe en el
  `instrumento.json` de cada carpeta.
"""

import sys

import numpy as np

from tools.sintesis import (
    MAX_PARTIAL_HZ,
    SAMPLE_RATE,
    finish,
    lowpass,
    midi_to_frequency,
    time_axis,
    write_instrument
)

TWO_PI = 2 * np.pi

# Frecuencias relativas de los parciales de una barra empotrada por un
# extremo (la lengüeta de una kalimba o de una caja de música).
CANTILEVER = (1.0, 6.267, 17.55)


# ---------------------------------------------------------
# PIEZAS COMUNES
# ---------------------------------------------------------

def decay(t, tau):
    """Caída exponencial: 1 al empezar, 1/e cada `tau` segundos."""
    return np.exp(-t / tau)


def attack(t, seconds):
    """Subida suave de 0 a 1; evita el clic de empezar en seco."""
    return 1 - np.exp(-t / seconds)


def taper(t, duration, seconds):
    """Caída final hasta el silencio total, para que no haya clic al acabar."""

    release = np.clip((duration - t) / seconds, 0, 1)

    return release ** 1.5


def soft_start(audio):
    """
    Sube el volumen de 0 a 1 en los primeros 0,5 ms.

    Los golpes de ruido (pulgar, maza, púa) empiezan con un valor
    distinto de cero, y un WAV que arranca con un salto suena como un
    chasquido digital. Esta rampa es tan corta que no se oye como un
    fundido: solo quita el salto del primer sample.
    """

    count = int(SAMPLE_RATE * 0.0005)
    audio[:count] *= np.linspace(0.0, 1.0, count)

    return audio


def partial(frequency, t, rng):
    """Una sinusoide con fase inicial al azar (no todas empiezan en cero)."""
    return np.sin(TWO_PI * frequency * t + rng.uniform(0, TWO_PI))


def burst(t, rng, seconds, cutoff_hz, amplitude):
    """
    Ruido corto y apagado: el golpe del pulgar, la maza o el martillo.

    Solo se calcula en los primeros milisegundos, que es lo que dura.
    """

    count = int(SAMPLE_RATE * seconds * 6)
    out = np.zeros_like(t)

    noise = lowpass(rng.standard_normal(count), cutoff_hz)

    out[:count] = noise * decay(t[:count], seconds) * amplitude

    return out


# ---------------------------------------------------------
# KALIMBA
# ---------------------------------------------------------

def kalimba(midi):
    """
    Lengüeta de metal sobre una caja de madera, tocada con el pulgar.

    - Parciales de barra empotrada (1, 6,27 y 17,55); los agudos se apagan
      mucho antes que la fundamental, que es lo que da el "plink" seguido
      de un sonido limpio.
    - Un golpe de pulgar muy corto y la resonancia grave de la caja de
      madera (unos 180 Hz, 40 ms), que da el cuerpo cálido.
    """

    duration = 1.8
    f = midi_to_frequency(midi)
    t = time_axis(duration)
    rng = np.random.default_rng(2000 + midi)

    # Las notas agudas suenan menos tiempo.
    tau = 1.15 * (262.0 / f) ** 0.3

    levels = (1.0, 0.22, 0.05)
    tau_factor = (1.0, 0.12, 0.04)

    audio = np.zeros_like(t)

    for ratio, level, factor in zip(CANTILEVER, levels, tau_factor):
        if ratio * f < MAX_PARTIAL_HZ:
            audio += level * partial(ratio * f, t, rng) * decay(t, tau * factor)

    audio *= attack(t, 0.0012)

    audio += 0.12 * np.sin(TWO_PI * 180 * t) * decay(t, 0.04)
    audio += burst(t, rng, 0.003, 4500, 0.35)

    return finish(soft_start(audio * taper(t, duration, 0.3)), rms_window=0.5)


# ---------------------------------------------------------
# MARIMBA
# ---------------------------------------------------------

def marimba(midi):
    """
    Barras de madera afinadas, tocadas con una maza blanda.

    - La barra está tallada para que su segundo parcial caiga justo dos
      octavas por encima (4 veces la fundamental) y el tercero a unas
      3 octavas y media (10 veces): por eso suena afinada y "redonda".
    - Las notas graves resuenan más tiempo que las agudas.
    - Golpe sordo de la maza al empezar.
    """

    duration = 2.0
    f = midi_to_frequency(midi)
    t = time_axis(duration)
    rng = np.random.default_rng(3000 + midi)

    tau = float(np.clip(1.4 * (262.0 / f) ** 0.5, 0.35, 2.0))

    audio = (
        partial(f, t, rng) * decay(t, tau)
        + 0.30 * partial(4 * f, t, rng) * decay(t, tau * 0.30)
        + 0.07 * partial(10 * f, t, rng) * decay(t, tau * 0.10)
    )

    audio *= attack(t, 0.0015)

    audio += burst(t, rng, 0.004, 1500, 0.28)

    return finish(soft_start(audio * taper(t, duration, 0.35)), rms_window=0.5)


# ---------------------------------------------------------
# CAJA DE MÚSICA
# ---------------------------------------------------------

def music_box(midi):
    """
    Peine de láminas metálicas pulsadas por las púas de un cilindro.

    - Láminas pequeñas y rígidas: parciales metálicos de campana
      (2,76 y 5,40 veces la fundamental) y una nota larga y brillante.
    - Cada lámina vibra con un segundo modo desafinado una fracción de
      cent y mucho más débil: da un ligero brillo que "tiembla" al
      apagarse, sin que el volumen suba y baje de forma evidente.
    - Un chasquido agudo y seco, la púa soltando la lámina.
    """

    duration = 2.2
    f = midi_to_frequency(midi)
    t = time_axis(duration)
    rng = np.random.default_rng(4000 + midi)

    tau = 1.25 * (1046.0 / f) ** 0.4

    audio = (
        partial(f, t, rng) * decay(t, tau)
        + 0.20 * partial(f * 1.0008, t, rng) * decay(t, tau * 0.9)
        + 0.25 * partial(2.756 * f, t, rng) * decay(t, tau * 0.25)
        + 0.12 * partial(5.404 * f, t, rng) * decay(t, tau * 0.08)
    )

    audio *= attack(t, 0.0008)

    # Chasquido: ruido sin graves (ruido menos su versión suavizada).
    count = int(SAMPLE_RATE * 0.02)
    noise = rng.standard_normal(count)
    noise -= lowpass(noise, 3000)
    audio[:count] += noise * decay(t[:count], 0.002) * 0.25

    return finish(soft_start(audio * taper(t, duration, 0.4)), rms_window=0.5)


# ---------------------------------------------------------
# PIANO ELÉCTRICO
# ---------------------------------------------------------

def electric_piano(midi):
    """
    Piano eléctrico de láminas (tipo Rhodes) con modulación de frecuencia.

    - Una sinusoide modulada por otra de la misma frecuencia: el índice
      de modulación empieza alto y baja con el tiempo, así el ataque es
      brillante y metálico ("ladrido") y luego se redondea a un sonido
      limpio, que es lo característico de este instrumento.
    - El ladrido es más fuerte en las notas graves.
    - Envolvente de dos tiempos (caída rápida y luego lenta), un temblor
      suave de volumen y el golpe sordo del martillo.
    """

    duration = 2.2
    f = midi_to_frequency(midi)
    t = time_axis(duration)
    rng = np.random.default_rng(5000 + midi)

    index = (1.15 * decay(t, 0.45) + 0.14) * (262.0 / f) ** 0.2

    phase = TWO_PI * f * t
    audio = np.sin(phase + index * np.sin(phase))

    # Campanilla de la lengüeta: un parcial agudo que se apaga enseguida.
    if 7 * f < MAX_PARTIAL_HZ:
        audio += 0.07 * partial(7 * f, t, rng) * decay(t, 0.06)

    tau_slow = 1.9 * (262.0 / f) ** 0.25
    envelope = 0.35 * decay(t, 0.22) + 0.65 * decay(t, tau_slow)

    audio *= envelope * attack(t, 0.004)
    audio *= 1 + 0.04 * np.sin(TWO_PI * 4.8 * t)

    audio += burst(t, rng, 0.005, 800, 0.16)

    return finish(soft_start(audio * taper(t, duration, 0.4)), rms_window=0.6)


# ---------------------------------------------------------
# FLAUTA
# ---------------------------------------------------------

def flute(midi):
    """
    Flauta travesera.

    - Casi una sinusoide: pocos armónicos, y menos aún en las notas
      agudas.
    - Soplido: ruido de banda media constante y bajo, más fuerte en el
      arranque ("chiff").
    - Ataque suave, afinación que sube un poco al empezar y vibrato que
      entra tras un instante.
    """

    duration = 2.2
    f = midi_to_frequency(midi)
    t = time_axis(duration)
    rng = np.random.default_rng(6000 + midi)

    cents = -10 * decay(t, 0.04)
    cents += 6.0 * np.clip((t - 0.35) / 0.5, 0, 1) * np.sin(TWO_PI * 5.3 * t)

    inst_freq = f * 2 ** (cents / 1200)
    phase = TWO_PI * np.cumsum(inst_freq) / SAMPLE_RATE

    brightness = min(1.0, 900.0 / f)

    audio = np.zeros_like(t)

    for n, level in enumerate((1.0, 0.30, 0.12, 0.05), start=1):
        if n * f < MAX_PARTIAL_HZ:
            weight = level if n == 1 else level * brightness
            audio += weight * np.sin(n * phase + rng.uniform(0, TWO_PI))

    # Soplido: ruido entre ~1,2 y 4 kHz (dos filtros paso bajo restados).
    noise = rng.standard_normal(len(t))
    air = lowpass(noise, 4000) - lowpass(noise, 1200)
    audio += air * (0.045 + 0.30 * decay(t, 0.08))

    envelope = attack(t, 0.05) * (1 + 0.04 * np.sin(TWO_PI * 4.2 * t + 0.5))

    return finish(soft_start(audio * envelope * taper(t, duration, 0.4)))


# ---------------------------------------------------------
# ÓRGANO
# ---------------------------------------------------------

def organ(midi):
    """
    Órgano de barras de armónicos (tipo Hammond).

    - Se suman armónicos exactos con los niveles de unas barras típicas:
      fundamental, octava, quinta de la octava, doble octava y dos más
      agudos.
    - Intensidad casi constante (un órgano no se apaga solo), con el
      leve temblor del altavoz giratorio.
    - Un clic muy corto al pulsar la tecla, que es parte de su carácter.
    """

    duration = 2.2
    f = midi_to_frequency(midi)
    t = time_axis(duration)
    rng = np.random.default_rng(7000 + midi)

    drawbars = {1: 1.0, 2: 0.55, 3: 0.40, 4: 0.30, 6: 0.12, 8: 0.08}

    audio = np.zeros_like(t)

    for n, level in drawbars.items():
        if n * f < MAX_PARTIAL_HZ:
            audio += level * partial(n * f, t, rng)

    audio *= attack(t, 0.012)
    audio *= 1 + 0.05 * np.sin(TWO_PI * 6.2 * t)

    count = int(SAMPLE_RATE * 0.02)
    noise = rng.standard_normal(count)
    noise -= lowpass(noise, 2500)
    audio[:count] += noise * decay(t[:count], 0.003) * 0.22

    return finish(soft_start(audio * taper(t, duration, 0.18)))


# ---------------------------------------------------------
# CATÁLOGO
# ---------------------------------------------------------

# nombre de carpeta: (nombre visible, prefijo de archivo, nota MIDI
# inicial, nota MIDI final, función, comportamiento al soltar la tecla).
# Todos tienen 25 notas como máximo, que es lo que caben en las letras
# del teclado (26).
#
# El comportamiento es un diccionario con `mode` (percusivo, apagable o
# sostenido) y, según el caso, `loop` (segundos del trozo estable que se
# repite) y `release` (caída al soltar). Los bucles caen siempre tras el
# ataque y antes de la caída final de cada instrumento.
INSTRUMENTS = {
    "kalimba": (
        "Kalimba", "Kalimba", 60, 84, kalimba,                     # C4-C6
        {"mode": "percusivo"}
    ),
    "marimba": (
        "Marimba", "Marimba", 48, 72, marimba,                     # C3-C5
        {"mode": "percusivo"}
    ),
    "caja_de_musica": (
        "Caja de música", "CajaDeMusica", 72, 96, music_box,       # C5-C7
        {"mode": "percusivo"}
    ),
    "piano_electrico": (
        "Piano eléctrico", "PianoElectrico", 48, 72, electric_piano,
        {"mode": "apagable", "release": 0.2}                       # C3-C5
    ),
    "flauta": (
        "Flauta", "Flauta", 60, 84, flute,                         # C4-C6
        {"mode": "sostenido", "loop": (0.6, 1.7), "release": 0.15}
    ),
    "organo": (
        "Órgano", "Organo", 48, 72, organ,                         # C3-C5
        {"mode": "sostenido", "loop": (0.3, 1.85), "release": 0.06}
    ),
}


def main(names):
    unknown = [name for name in names if name not in INSTRUMENTS]

    if unknown:
        raise SystemExit(
            f"Instrumento desconocido: {', '.join(unknown)}. "
            f"Disponibles: {', '.join(INSTRUMENTS)}"
        )

    for folder in names or INSTRUMENTS:
        display, prefix, first, last, make_note, behavior = INSTRUMENTS[folder]

        write_instrument(
            folder, display, prefix, first, last, make_note, **behavior
        )


if __name__ == "__main__":
    main(sys.argv[1:])
