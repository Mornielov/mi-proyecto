"""
Sintetizador de voz cantada: sílabas japonesas, desde cero y sin
grabaciones ni archivos de terceros.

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

CÓMO SE HACE UNA CONSONANTE
    Cada consonante es una pequeña receta (tabla CONSONANTS) con tres
    ingredientes:
      - RUIDO: un golpe de aire filtrado. Una "s" es ruido de agudos; una
        "k" es una ráfaga breve de medios más aire; una "h" es soplo
        filtrado por la vocal que viene detrás;
      - VOZ DURANTE LA CONSONANTE: las sordas (k, s, t, p, h) no llevan
        voz; las sonoras (g, z, d, b) llevan un poco; las nasales (m, n)
        y los deslizamientos (y, w, r) llevan bastante;
      - LOCUS: desde dónde arrancan los formantes. Al pasar de "m" a "a"
        la boca se abre y los formantes se deslizan desde su posición
        de "m" hasta la de la "a"; esa transición es lo que el oído usa
        para reconocer la consonante.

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
    La consonante cae donde empieza la nota, así que la vocal llega unas
    centésimas de segundo después del tiempo: en un canto rápido se nota.

No usa Qt. Todo el azar usa semillas fijas: la misma sílaba y la misma
nota dan siempre exactamente el mismo audio.
"""

import numpy as np

SAMPLE_RATE = 44100

LOWEST_MIDI = 48     # C3
HIGHEST_MIDI = 84    # C6

# Por encima de esto no se suman armónicos: no aportan al timbre y
# están cerca de Nyquist.
MAX_PARTIAL_HZ = 16000

# Formantes F1..F5 en Hz de cada vocal (japonesas, voz media). Las
# diferencias entre vocales son pequeñas en papel y enormes al oído.
VOWELS = {
    "a": (800, 1250, 2800, 3400, 4500),
    "i": (300, 2300, 3000, 3500, 4500),
    "u": (350, 1300, 2400, 3300, 4500),
    "e": (500, 1900, 2600, 3400, 4500),
    "o": (500, 900, 2500, 3400, 4500),
}

# La "n" suelta (ん): boca cerrada y sonido por la nariz, que apaga los
# agudos.
NASAL = (250, 1000, 2300, 3300, 4500)

# Anchura de banda de cada formante: cuanto más estrecho, más marcada la
# resonancia. Los agudos son más anchos porque se amortiguan antes.
BANDWIDTHS = (80, 90, 120, 130, 140)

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

# Segundos que tardan los formantes en pasar de la consonante a la vocal.
GLIDE_SECONDS = 0.06

# Deslizamiento extra hacia la "i" de las sílabas palatalizadas (kya,
# nyu...): la lengua pasa por la posición de la "i" antes de la vocal.
PALATAL_LOCUS = (300, 2300, 3000)
PALATAL_SECONDS = 0.05

# Receta de cada consonante.
#   on:     segundos hasta que empieza la vocal.
#   voice:  nivel de voz (0 a 1) mientras dura la consonante.
#   locus:  F1, F2 y F3 desde los que arrancan los formantes.
#   noise:  tramos de ruido (inicio, fin, banda, nivel). La banda es
#           (grave, agudo) en Hz o "vowel" para filtrar con la vocal; el
#           nivel es relativo al volumen de la vocal.
#   dip:    solo la "r": cuánto cae la voz en medio (un golpe de lengua).
#   glide:  segundos de la transición a la vocal (por defecto
#           GLIDE_SECONDS). Las nasales la alargan: su transición es lo
#           que más delata si es "m" o "n".
#   murmur: frecuencia (Hz) por encima de la cual se apaga la voz mientras
#           dura la consonante: boca cerrada, solo se oye el zumbido
#           grave que se escapa por la garganta o la nariz.
#   zero:   solo las nasales: frecuencia del "antiformante", el hueco que
#           deja el aire al repartirse entre la boca cerrada y la nariz.
#
# La banda de ruido "f2" sigue a la vocal siguiente: la ráfaga de una
# "k" suena en el segundo formante de la vocal (más aguda antes de "i"
# que antes de "o"), lo que el oído usa para reconocerla.
CONSONANTS = {
    "k": dict(on=0.085, voice=0.0, locus=(300, 1900, 2700), noise=(
        (0.030, 0.045, "f2", 0.8),
        (0.045, 0.085, "vowel", 0.35),
    )),
    "g": dict(on=0.060, voice=0.35, locus=(300, 1900, 2700), noise=(
        (0.020, 0.032, "f2", 0.35),
    ), murmur=700),
    "t": dict(on=0.080, voice=0.0, locus=(300, 1700, 2600), noise=(
        (0.030, 0.042, (3500, 8000), 0.7),
        (0.042, 0.080, "vowel", 0.30),
    )),
    "d": dict(on=0.060, voice=0.35, locus=(300, 1700, 2600), noise=(
        (0.020, 0.030, (3500, 8000), 0.3),
    ), murmur=700),
    "p": dict(on=0.080, voice=0.0, locus=(300, 900, 2200), noise=(
        (0.030, 0.040, (300, 2500), 0.5),
        (0.040, 0.080, "vowel", 0.30),
    )),
    "b": dict(on=0.060, voice=0.35, locus=(300, 900, 2200), noise=(
        (0.020, 0.030, (300, 2500), 0.25),
    ), murmur=700),
    "s": dict(on=0.120, voice=0.0, locus=(300, 1700, 2600), noise=(
        (0.000, 0.120, (4500, 9500), 0.55),
    )),
    "z": dict(on=0.090, voice=0.30, locus=(300, 1700, 2600), noise=(
        (0.000, 0.090, (4500, 9500), 0.30),
    )),
    "sh": dict(on=0.130, voice=0.0, locus=(300, 2000, 2600), noise=(
        (0.000, 0.130, (2500, 7000), 0.60),
    )),
    "j": dict(on=0.100, voice=0.25, locus=(300, 2000, 2600), noise=(
        (0.030, 0.100, (2500, 7000), 0.35),
    )),
    "ch": dict(on=0.130, voice=0.0, locus=(300, 2000, 2600), noise=(
        (0.030, 0.130, (2500, 7000), 0.60),
    )),
    "ts": dict(on=0.130, voice=0.0, locus=(300, 1700, 2600), noise=(
        (0.030, 0.130, (4500, 9500), 0.55),
    )),
    "h": dict(on=0.075, voice=0.0, locus=(300, 1700, 2600), noise=(
        (0.000, 0.075, "vowel", 0.45),
    )),
    "f": dict(on=0.090, voice=0.0, locus=(300, 900, 2200), noise=(
        (0.000, 0.090, (1000, 7000), 0.30),
    )),
    # m y n se distinguen por dónde se cierra la boca: la "m" con los
    # labios (el segundo formante arranca muy abajo y su hueco nasal
    # está cerca de 1 kHz) y la "n" con la lengua (arranca arriba, cerca
    # de 1,8 kHz, y el hueco está más arriba). Con el zumbido grave
    # igual en las dos, solo eso las separa; por eso `murmur` es alto:
    # si apagara todo lo que pasa de 1 kHz, las dos sonarían igual.
    "n": dict(on=0.075, voice=0.85, locus=(250, 1800, 2700), noise=(
        (0.062, 0.078, (2500, 5500), 0.12),                 # suelta la lengua
    ), murmur=3000, zero=1900, glide=0.10),
    "m": dict(on=0.075, voice=0.85, locus=(250, 800, 2000), noise=(
        (0.062, 0.078, (150, 1200), 0.18),                  # abre los labios
    ), murmur=2600, zero=1000, glide=0.10),
    "r": dict(on=0.050, voice=0.80, locus=(400, 1450, 1900), noise=(),
              dip=0.7),
    "y": dict(on=0.060, voice=0.90, locus=(300, 2300, 3000), noise=()),
    "w": dict(on=0.060, voice=0.90, locus=(300, 700, 2200), noise=()),
}

# Las consonantes con "y" (kya, nyu...) son la consonante base más el
# deslizamiento por la "i".
_PALATAL_BASE = {
    "ky": "k", "gy": "g", "ny": "n", "hy": "h", "my": "m", "ry": "r",
    "by": "b", "py": "p",
}


def midi_to_frequency(midi):
    """Afinación estándar, A4 = 440 Hz."""
    return 440.0 * 2 ** ((midi - 69) / 12)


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


def _closed_mouth(freq, weight, murmur, zero):
    """
    Cómo suena una voz con la boca cerrada (m, n, g, d, b).

    Solo pasa un zumbido grave (`murmur`: por encima de esa frecuencia
    se apaga) y, en las nasales, hay un hueco (`zero`) donde el aire que
    sale por la nariz anula al que saldría por la boca. `weight` va de 1
    (boca cerrada) a 0 (abierta: no cambia nada).
    """

    gain = np.ones_like(freq)

    if murmur:
        gain = gain / (1 + weight * (freq / murmur) ** 2)

    if zero:
        gain = gain * (1 - 0.8 * weight / (1 + ((freq - zero) / 350) ** 2))

    return gain


def lead_seconds(consonant, vowel, palatal=False):
    """
    Segundos que la sílaba tarda en llegar a la vocal.

    La vocal es lo que se oye "en el tiempo" de la nota, así que quien
    reproduce debe empezar la sílaba esos segundos antes. Sin consonante
    (o en la "n" suelta, que ya es la propia nota) es 0.
    """

    if consonant in _PALATAL_BASE:
        consonant = _PALATAL_BASE[consonant]
        palatal = True

    recipe = CONSONANTS.get(consonant)

    if recipe is None or vowel is None:
        return 0.0

    return recipe["on"] + (PALATAL_SECONDS if palatal else 0.0)


def _smooth_noise(rng, count, wander_hz, control_rate):
    """Variación lenta y suave (±1) para las micro-variaciones."""

    noise = rng.standard_normal(count)

    # Media móvil con una ventana de ~1/wander_hz s: deja solo lo lento.
    window = max(1, int(control_rate / wander_hz))
    smooth = np.convolve(noise, np.ones(window) / window, mode="same")

    return smooth / (np.max(np.abs(smooth)) + 1e-12)


def _smoothstep(x):
    x = np.clip(x, 0.0, 1.0)

    return x * x * (3 - 2 * x)


def _band_noise(rng, n, shape, vowel_formants):
    """Ruido blanco filtrado en una banda (o por una vocal), de RMS 1."""

    spectrum = np.fft.rfft(rng.standard_normal(n))
    bins = np.fft.rfftfreq(n, 1 / SAMPLE_RATE)

    if isinstance(shape, str):
        mask = _resonance(bins[:, None], vowel_formants[:, None],
                          BANDWIDTHS)[:, 0]
        mask = mask * (bins / (bins + 1500))             # sin graves

    else:
        low, high = shape

        # Bordes suaves (de ±15 % del límite) para no sonar a corte.
        mask = (
            _smoothstep((bins - 0.85 * low) / (0.3 * low))
            * (1 - _smoothstep((bins - 0.85 * high) / (0.3 * high)))
        )

    noise = np.fft.irfft(spectrum * mask, n)

    return noise / (np.sqrt(np.mean(noise ** 2)) + 1e-12)


def make_syllable_note(
    midi, consonant="", vowel="a", palatal=False, duration=DURATION
):
    """
    Devuelve el audio (mono, float32, RMS estable ~0,16) de una sílaba
    cantada en la nota `midi`.

    consonant: clave de CONSONANTS ("" = sin consonante). Admite las
               palatalizadas ("ky"; se indica así o con palatal=True).
    vowel:     "a", "i", "u", "e" o "o"; None para la "n" suelta (ん).
    """

    if consonant in _PALATAL_BASE:
        consonant = _PALATAL_BASE[consonant]
        palatal = True

    recipe = CONSONANTS.get(consonant)

    if consonant and recipe is None:
        raise ValueError(f"Consonante no válida: {consonant!r}")

    if vowel is None:
        # La "n" suelta es solo la nasal, sostenida.
        recipe = None
        base = np.array(NASAL, dtype=float)

    else:
        base = np.array(VOWELS[vowel], dtype=float)

    f_nominal = midi_to_frequency(midi)
    rng = np.random.default_rng(
        midi * 31 + ord(vowel or "n") + 7 * sum(map(ord, consonant))
    )

    n = int(SAMPLE_RATE * duration)

    control_t = np.arange(0, n + CONTROL_HOP, CONTROL_HOP) / SAMPLE_RATE
    control_rate = SAMPLE_RATE / CONTROL_HOP
    t = np.arange(n) / SAMPLE_RATE

    # Cuándo empieza la vocal y cuánta voz hay antes.
    onset = recipe["on"] if recipe else 0.0
    voice_before = recipe["voice"] if recipe else 1.0

    if palatal and recipe:
        onset += PALATAL_SECONDS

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

    centers = np.tile(base[:, None], (1, len(control_t)))

    if recipe:
        # Del locus de la consonante a la vocal; con "y", pasando antes
        # por la posición de la "i".
        locus = np.array(recipe["locus"], dtype=float)
        start_glide = onset - 0.015

        for row in range(3):
            from_locus = locus[row]

            if palatal:
                through = _smoothstep(
                    (control_t - (recipe["on"] - 0.015)) / PALATAL_SECONDS
                )
                from_locus = (
                    locus[row] * (1 - through)
                    + PALATAL_LOCUS[row] * through
                )

            blend = _smoothstep(
                (control_t - start_glide) / recipe.get("glide", GLIDE_SECONDS)
            )
            centers[row] = from_locus * (1 - blend) + base[row] * blend

    # Primer formante siguiendo al tono en las notas agudas.
    centers[0] = np.where(
        f0_control > 0.8 * centers[0],
        np.maximum(centers[0], 0.95 * f0_control),
        centers[0]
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

    # Nivel de voz: el de la consonante hasta que entra la vocal.
    voicing = voice_before + (1 - voice_before) * _smoothstep(
        (t - (onset - 0.015)) / 0.03
    )

    if recipe and "dip" in recipe:
        # El golpe de lengua de la "r": un hueco breve en la voz.
        centre = 0.5 * onset
        voicing = voicing * (
            1 - recipe["dip"] * np.exp(-((t - centre) / 0.012) ** 2)
        )

    if recipe and voice_before == 0.0:
        # Sin voz: que no suene ni el ataque suave de la vocal antes.
        attack = np.ones_like(t)

    envelope = attack * tail

    # Cuánto manda la boca cerrada en cada instante: 1 durante la
    # consonante y 0 cuando la vocal ya está abierta.
    consonant_weight = None

    if recipe and (recipe.get("murmur") or recipe.get("zero")):
        consonant_weight = 1 - _smoothstep(
            (control_t - (onset - 0.015)) / GLIDE_SECONDS
        )

    # --- Suma de armónicos --------------------------------------------

    voiced = np.zeros(n)

    for k in range(1, int(MAX_PARTIAL_HZ / f_nominal) + 1):
        freq = k * f0_control

        # Fuente: caída de unos 6 dB por octava (-12 dB de la onda
        # glótica y +6 dB de la radiación por los labios).
        gain = 1 / (1 + freq / 700)
        gain = gain * _resonance(freq, centers, BANDWIDTHS)
        gain = gain * _singer_formant(freq)

        if consonant_weight is not None:
            gain = gain * _closed_mouth(
                freq, consonant_weight, recipe.get("murmur", 0),
                recipe.get("zero", 0)
            )

        # Corte suave de los últimos armónicos para no dejar un escalón.
        gain = gain * np.clip((MAX_PARTIAL_HZ - freq) / 2000, 0, 1)

        voiced += np.interp(t, control_t, gain) * np.sin(k * phase)

    voiced *= envelope

    steady = (t >= LOOP_START) & (t <= LOOP_END)
    voiced_rms = np.sqrt(np.mean(voiced[steady] ** 2))

    voiced *= voicing

    # --- Soplo de la vocal ---------------------------------------------

    breath = _band_noise(rng, n, "vowel", base)

    breath_level = 0.05 + 0.35 * np.exp(-t / 0.05)

    if recipe:
        # Con consonante, el soplo del ataque lo pone ella; el de la
        # vocal solo entra con la vocal (si no, taparía el silencio de
        # la boca cerrada de una "k" o una "t").
        breath_level = 0.05 * _smoothstep((t - (onset - 0.015)) / 0.03)

    audio = voiced + breath * breath_level * voiced_rms * envelope

    # --- Ruido de la consonante ----------------------------------------

    if recipe:
        for start, end, shape, level in recipe["noise"]:
            if shape == "f2":
                shape = (0.8 * base[1], 1.6 * base[1])

            segment = _band_noise(rng, n, shape, base)

            # Entrada y salida suaves del tramo (hasta 6 ms).
            fade = min(0.006, (end - start) / 3)
            window = (
                _smoothstep((t - start) / fade)
                * (1 - _smoothstep((t - (end - fade)) / fade))
            )

            audio = audio + segment * window * level * voiced_rms

    # --- Volumen final -------------------------------------------------

    # Se mide en el trozo estable (el que se repite al mantener la
    # tecla) para que todas las notas suenen igual de fuertes.
    rms = np.sqrt(np.mean(audio[steady] ** 2))
    audio = audio * (0.16 / rms)

    # Limitador suave: las ráfagas de una "k" o una "t" son mucho más
    # fuertes que la vocal. Bajar toda la nota para que quepan dejaría
    # esa sílaba más baja que las demás; así solo se aplasta la ráfaga y
    # la vocal (por debajo de 0,6) no se toca.
    over = np.abs(audio) > 0.6
    audio = np.where(
        over,
        np.sign(audio) * (0.6 + 0.2 * np.tanh((np.abs(audio) - 0.6) / 0.2)),
        audio
    )

    return audio.astype(np.float32)


def make_vowel_note(midi, vowel="a", duration=DURATION):
    """Una vocal sola: ver make_syllable_note."""

    return make_syllable_note(midi, "", vowel, duration=duration)
