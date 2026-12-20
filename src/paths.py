"""
Rutas del proyecto, calculadas a partir de la ubicación de este archivo.

Así funcionan igual en cualquier equipo y sistema operativo, y no
dependen de la carpeta desde la que se lance el programa.
"""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

SAMPLES_DIR = PROJECT_ROOT / "samples"
PROJECTS_DIR = PROJECT_ROOT / "projects"
ASSETS_DIR = PROJECT_ROOT / "assets"
