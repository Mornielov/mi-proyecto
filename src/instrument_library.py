"""
Descubre los instrumentos que hay en la carpeta de samples.

CÓMO SE ORGANIZAN LOS SAMPLES
-----------------------------
- Los WAV sueltos dentro de `samples/` forman el instrumento original
  (Steel Tongue Drum). Así los proyectos y las carpetas de antes siguen
  funcionando sin mover nada.
- Cada subcarpeta de `samples/` con WAV dentro es otro instrumento, y su
  nombre es el de la carpeta (`samples/ukelele/` -> "ukelele").

Para añadir un instrumento basta con crear una carpeta y soltar ahí sus
WAV: no hay que tocar el código. Esta función solo mira qué carpetas
existen y NO carga el audio; cargarlo (y analizar la nota de cada WAV)
es lo lento, y se hace cuando alguien elige el instrumento, para que la
aplicación arranque igual de rápido por muchos instrumentos que haya.
"""

from pathlib import Path


# Nombre del instrumento formado por los WAV sueltos de `samples/`.
DEFAULT_INSTRUMENT_NAME = "Steel Tongue Drum"


def _has_wavs(folder):
    return any(folder.glob("*.wav"))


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
            instruments[folder.name.replace("_", " ")] = folder

    return instruments
