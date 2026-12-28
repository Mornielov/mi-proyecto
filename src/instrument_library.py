"""
Descubre los instrumentos que hay en la carpeta de samples.

CÓMO SE ORGANIZAN LOS SAMPLES
-----------------------------
- Los WAV sueltos dentro de `samples/` forman el instrumento original
  (Steel Tongue Drum). Así los proyectos y las carpetas de antes siguen
  funcionando sin mover nada.
- Cada subcarpeta de `samples/` con WAV dentro es otro instrumento, y su
  nombre es el de la carpeta (`samples/ukelele/` -> "ukelele"). Si la
  carpeta tiene un archivo `nombre.txt`, su primera línea es el nombre
  que se muestra: sirve para poner tildes y espacios que en el nombre de
  una carpeta serían incómodos ("Caja de música").
- Una carpeta puede llevar también un `instrumento.json` con su nombre y
  cómo se comporta al soltar la tecla (ver load_instrument_config). Si lo
  tiene, el nombre del json manda sobre nombre.txt.

Para añadir un instrumento basta con crear una carpeta y soltar ahí sus
WAV: no hay que tocar el código. Esta función solo mira qué carpetas
existen y NO carga el audio; cargarlo (y analizar la nota de cada WAV)
es lo lento, y se hace cuando alguien elige el instrumento, para que la
aplicación arranque igual de rápido por muchos instrumentos que haya.
"""

import json
from pathlib import Path


# Nombre del instrumento formado por los WAV sueltos de `samples/`.
DEFAULT_INSTRUMENT_NAME = "Steel Tongue Drum"


def _has_wavs(folder):
    # Una carpeta de voz no lleva WAV: se sintetiza (ver voice_bank.py).
    return any(folder.glob("*.wav")) or is_voice_folder(folder)


# Qué hace una nota al soltar la tecla (ver AudioEngine.trigger):
#   percusivo: nada, suena entera (kalimba, marimba, steel drum).
#   apagable:  se apaga con una caída corta (como un apagador de piano).
#   sostenido: aguanta mientras la tecla siga pulsada y se apaga al soltar.
MODES = ("percusivo", "apagable", "sostenido")

DEFAULT_RELEASE_SECONDS = 0.12


# Instrumentos que cambiaron de nombre: los proyectos guardados con el
# nombre viejo siguen cargando, ahora con el nuevo. La voz se llamó "Voz"
# hasta que se le puso nombre.
RENAMED_INSTRUMENTS = {"Voz": "Nemu"}


def is_voice_folder(folder):
    """True si `instrumento.json` dice {"voz": true} (voz sintetizada)."""

    return _read_json(Path(folder)).get("voz") is True


def _read_json(folder):
    """El contenido de `instrumento.json`, o {} si falta o está mal."""

    config_file = folder / "instrumento.json"

    if not config_file.is_file():
        return {}

    try:
        data = json.loads(config_file.read_text(encoding="utf-8"))

    except (OSError, UnicodeDecodeError, ValueError):
        # Un json roto no debe impedir tocar el instrumento.
        return {}

    return data if isinstance(data, dict) else {}


def load_instrument_config(folder):
    """
    Cómo se comporta un instrumento al soltar la tecla.

    Lee `instrumento.json` de su carpeta:

        {"nombre": "Flauta", "modo": "sostenido",
         "bucle": [0.6, 1.7], "liberacion": 0.15}

    - modo:       percusivo (por defecto), apagable o sostenido.
    - bucle:      [inicio, fin] en segundos del trozo estable que se repite
                  mientras se mantiene la tecla; solo con "sostenido".
    - liberacion: segundos que dura la caída al soltar.

    Devuelve siempre un diccionario completo y válido
    {"modo", "bucle", "liberacion"}: lo que falte o esté mal se sustituye
    por el valor seguro. Un "sostenido" sin bucle válido pasa a
    "apagable", y un modo desconocido a "percusivo", porque equivocarse
    en esa dirección solo quita sostenido y nunca deja una nota sonando
    para siempre.
    """

    data = _read_json(Path(folder))

    mode = data.get("modo", "percusivo")

    if mode not in MODES:
        mode = "percusivo"

    loop = data.get("bucle")

    try:
        start, end = (float(value) for value in loop)

        if not 0 <= start < end:
            raise ValueError

        loop = (start, end)

    except (TypeError, ValueError):
        loop = None

    if mode == "sostenido" and loop is None:
        mode = "apagable"

    if mode != "sostenido":
        loop = None

    try:
        release = float(data.get("liberacion", DEFAULT_RELEASE_SECONDS))

    except (TypeError, ValueError):
        release = DEFAULT_RELEASE_SECONDS

    release = min(2.0, max(0.01, release))

    return {"modo": mode, "bucle": loop, "liberacion": release}


_FLATS = {"C#": "Db", "D#": "Eb", "F#": "Gb", "G#": "Ab", "A#": "Bb"}
_NATURALS_AND_FLATS = (
    "C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"
)


def split_note_name(text):
    """
    "Gb2" -> ("Gb", 2). Acepta sostenidos ("F#2" -> ("Gb", 2)). Devuelve
    None si el texto no es una nota.
    """

    if not isinstance(text, str) or len(text) < 2:
        return None

    pitch = text[:2] if text[1] in ("#", "b") else text[:1]
    pitch = _FLATS.get(pitch, pitch)

    if pitch not in _NATURALS_AND_FLATS:
        return None

    try:
        return pitch, int(text[len(pitch):])

    except ValueError:
        return None


def load_note_overrides(folder):
    """
    Las notas que `instrumento.json` fija a mano en su campo "notas":

        {"notas": {"bombo.wav": "C2", "caja.wav": "D2"}}

    {nombre de archivo: (nota, octava)}. Sirve para sonidos sin altura
    (una batería), donde analizar el audio no encontraría ninguna nota.
    Una entrada que no es una nota válida se ignora.
    """

    raw = _read_json(Path(folder)).get("notas")

    if not isinstance(raw, dict):
        return {}

    overrides = {}

    for filename, text in raw.items():
        parsed = split_note_name(text)

        if isinstance(filename, str) and parsed is not None:
            overrides[filename] = parsed

    return overrides


def _display_name(folder):
    """
    Nombre visible de un instrumento: el de `instrumento.json`, si no el
    de `nombre.txt`, y si no el de la carpeta con los guiones bajos como
    espacios. Un nombre vacío o ilegible se salta al siguiente.
    """

    json_name = _read_json(folder).get("nombre")

    if isinstance(json_name, str) and json_name.strip():
        return json_name.strip()

    name_file = folder / "nombre.txt"

    if name_file.is_file():
        try:
            for line in name_file.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    return line.strip()

        except (OSError, UnicodeDecodeError):
            # Un nombre.txt ilegible no debe impedir tocar el instrumento.
            pass

    return folder.name.replace("_", " ")


def discover_instruments(samples_dir):
    """
    Devuelve {nombre: carpeta} con los instrumentos encontrados, en este
    orden: primero el de los WAV sueltos y luego las subcarpetas por
    orden alfabético (para que el orden no cambie de un equipo a otro).

    Si la carpeta no existe devuelve un diccionario vacío; quien llama
    decide qué hacer sin instrumentos.
    """

    root = Path(samples_dir)

    if not root.is_dir():
        return {}

    instruments = {}

    if _has_wavs(root):
        instruments[DEFAULT_INSTRUMENT_NAME] = root

    for folder in sorted(root.iterdir(), key=lambda p: p.name.lower()):

        # Las carpetas ocultas (.git, .DS_Store...) no son instrumentos.
        if not folder.is_dir() or folder.name.startswith("."):
            continue

        if _has_wavs(folder):
            name = _display_name(folder)

            # Dos carpetas con el mismo nombre visible se pisarían y una
            # desaparecería del desplegable; la segunda usa su carpeta.
            if name in instruments:
                name = folder.name.replace("_", " ")

            instruments[name] = folder

    return instruments
