# Mi Sound Lab

Editor de audio y entorno de experimentación musical.

> El nombre es provisional. Está definido en un único sitio,
> `src/app_info.py`, junto con la versión actual.

## Versión

La versión actual está en `src/app_info.py` y el historial de cambios
en [`CHANGELOG.md`](CHANGELOG.md).

## Tecnologías

- Python
- PySide6
- NumPy
- SoundDevice
- SoundFile
- PyQtGraph

## Cómo ejecutarlo

Desde la carpeta raíz del proyecto:

```
python -m venv .venv
.venv\Scripts\activate        # En Linux o macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m src.main
```

Hay que lanzarlo con `python -m src.main` (y no `python src/main.py`)
para que los imports `src.…` funcionen.

## Si una nota no suena

El motor puede anotar en `audio_debug.log` lo que hace en cada pulsación.
En PowerShell:

```
$env:MI_SOUND_LAB_DEBUG_AUDIO = 1
python -m src.main
```

Toca hasta que falle, cierra el programa y revisa o envía `audio_debug.log`.
Sin esa variable no se escribe nada.

## Tocar con el teclado

En la pestaña STEEL TONGUE PAD cada nota tiene una letra (se ve en la
esquina de su botón), repartidas de grave a agudo: `Q W E R T Y U I O P`
y después `A S D F ...`. Los instrumentos futuros pueden reutilizar el
mismo reparto con `bind_keys` de `src/keyboard_map.py`.

## Añadir un instrumento

Crea una carpeta dentro de `samples/` y pon ahí sus WAV (por ejemplo
`samples/ukelele/`). Aparece sola en el desplegable del pad; el nombre
es el de la carpeta. La nota de cada WAV se detecta analizando el audio.
Los WAV sueltos en `samples/` forman el Steel Tongue Drum.

Los samples de la armónica se generan por código, sin grabaciones:
`python -m tools.generar_armonica` los crea de nuevo en `samples/armonica/`.

## Estructura

- `src/`: código de la aplicación.
- `samples/`: samples de audio del instrumento.
- `projects/`: proyectos guardados (`.json`) y sus exportaciones.
- `assets/`: imágenes del tema visual.
- `tests/`: pruebas.
- `tools/`: scripts auxiliares (por ejemplo, el generador de la armónica).
