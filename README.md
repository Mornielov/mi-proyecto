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

## Estructura

- `src/`: código de la aplicación.
- `samples/`: samples de audio del instrumento.
- `projects/`: proyectos guardados (`.json`) y sus exportaciones.
- `assets/`: imágenes del tema visual.
- `tests/`: pruebas.
