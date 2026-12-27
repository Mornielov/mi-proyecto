"""
Prepara la versión web (carpeta web/) a partir de samples/.

Desde la raíz del proyecto:

    python -m tools.construir_web

Genera, dentro de web/ (salvo los iconos, todo ello fuera de git: se rehace
cuando hace falta, y en GitHub lo hace la publicación automática):

- samples/<instrumento>/<nota>.wav: los samples listos para el navegador.
- instrumentos.json: qué instrumentos hay, su comportamiento y el
  archivo de cada nota.
- sw.js: el service worker (de sw.template.js, con la versión puesta).
- icons/ y favicon.ico: los iconos de la aplicación instalable. Estos
  SÍ van a git (son pequeños): si faltaran, el navegador daría un 404 en
  el favicon y el service worker no podría guardar la aplicación entera.

QUÉ SE CAMBIA RESPECTO A LOS SAMPLES DE ESCRITORIO, Y POR QUÉ
- Mono y 16 bits: la mitad de peso. Una tablet descarga cada instrumento
  por internet y los samples son lo único pesado de la aplicación.
- Las notas que no aguantan se recortan a MAX_SECONDS con un fundido: los
  samples largos (un steel drum de 30 s) pesarían decenas de MB por una
  cola que nadie oye.
- Las notas sostenidas (flauta, órgano, armónica) se escriben YA con el
  empalme del bucle hecho (make_loop, el mismo del motor de escritorio) y
  con los puntos exactos de bucle en el JSON. Así el navegador solo tiene
  que repetir ese trozo, sin chasquidos, y no hay que portar el cálculo.
"""

import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

from src.app_info import APP_NAME, APP_VERSION
from src.audio_utils import make_loop
from src.instrument_banks import note_to_midi
from src.instrument_library import discover_instruments, load_instrument_config
from src.paths import PROJECT_ROOT, SAMPLES_DIR
from src.sample_catalog import load_instrument

WEB_DIR = PROJECT_ROOT / "web"

# Duración máxima de una nota que no aguanta (ver el docstring).
MAX_SECONDS = 6.0
TAIL_FADE_SECONDS = 0.25


def slugify(text):
    """'Piano eléctrico' -> 'piano_electrico' (apto para nombres de archivo)."""

    plain = unicodedata.normalize("NFKD", text)
    plain = plain.encode("ascii", "ignore").decode()

    return re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_") or "instrumento"


def _trim(mono, sample_rate):
    limit = round(MAX_SECONDS * sample_rate)

    if len(mono) <= limit:
        return mono

    mono = mono[:limit].copy()
    fade = round(TAIL_FADE_SECONDS * sample_rate)
    mono[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)

    return mono


def build_instrument(name, folder, out_dir):
    """Escribe un instrumento y devuelve su descripción para el JSON."""

    config = load_instrument_config(folder)
    sustained = config["modo"] == "sostenido"

    slug = slugify(name)
    target = out_dir / "samples" / slug
    target.mkdir(parents=True, exist_ok=True)

    notes = []
    seen = {}

    items = [
        item for item in load_instrument(folder)
        if item["octave"] is not None
    ]
    items.sort(key=lambda item: note_to_midi(f"{item['note']}{item['octave']}"))

    for item in items:
        sample = item["sample"]
        label = f"{item['note']}{item['octave']}"

        # Una misma nota dos veces (dos tomas): la segunda se numera.
        seen[label] = seen.get(label, 0) + 1
        suffix = "" if seen[label] == 1 else f"_{seen[label]}"
        shown = label if seen[label] == 1 else f"{label} ·{seen[label]}"

        mono = sample.audio.mean(axis=1).astype(np.float32)
        loop = None

        if sustained:
            looped, start, end = make_loop(
                mono, sample.sample_rate, *config["bucle"]
            )
            mono = looped
            loop = [start / sample.sample_rate, end / sample.sample_rate]

        else:
            mono = _trim(mono, sample.sample_rate)

        filename = f"{label}{suffix}.wav"
        sf.write(target / filename, mono, sample.sample_rate,
                 subtype="PCM_16")

        notes.append({
            "etiqueta": shown,
            "archivo": f"samples/{slug}/{filename}",
            "bucle": loop,
        })

    return {
        "id": slug,
        "nombre": name,
        "modo": config["modo"],
        "liberacion": config["liberacion"],
        "notas": notes,
    }


def build_icons(out_dir):
    """Iconos de la aplicación: barras de sonido verdes sobre fondo oscuro."""

    from PIL import Image, ImageDraw

    icons = out_dir / "icons"
    icons.mkdir(parents=True, exist_ok=True)

    for size in (192, 512):
        image = Image.new("RGB", (size, size), "#0e1714")
        draw = ImageDraw.Draw(image)

        # Todo dentro del 60% central: el sistema recorta los iconos
        # "maskable" en círculos y esquinas redondeadas.
        heights = (0.30, 0.55, 0.80, 0.45, 0.65)
        width = size * 0.075
        gap = size * 0.045
        total = len(heights) * width + (len(heights) - 1) * gap
        left = (size - total) / 2

        for index, height in enumerate(heights):
            x = left + index * (width + gap)
            bar = size * 0.6 * height
            top = (size - bar) / 2

            draw.rounded_rectangle(
                (x, top, x + width, top + bar),
                radius=width / 2,
                fill="#35a987"
            )

        image.save(icons / f"icon-{size}.png")

        if size == 192:
            # Los navegadores piden /favicon.ico por su cuenta en cuanto la
            # página no lo declara o falla; con el archivo no hay 404.
            image.save(
                out_dir / "favicon.ico",
                sizes=[(16, 16), (32, 32), (48, 48)]
            )


def build(out_dir=WEB_DIR, only=None):
    """
    Construye la web en `out_dir`. `only`: nombres de los instrumentos a
    incluir (por defecto, todos); lo usan las pruebas para ir deprisa.
    """

    out_dir = Path(out_dir)

    shutil.rmtree(out_dir / "samples", ignore_errors=True)

    instruments = []

    for name, folder in discover_instruments(SAMPLES_DIR).items():
        if only is not None and name not in only:
            continue

        instruments.append(build_instrument(name, folder, out_dir))

    (out_dir / "instrumentos.json").write_text(
        json.dumps(
            {
                "app": APP_NAME,
                "version": APP_VERSION,
                "instrumentos": instruments,
            },
            ensure_ascii=False,
            indent=1
        ) + "\n",
        encoding="utf-8"
    )

    template = (out_dir / "sw.template.js").read_text(encoding="utf-8")
    (out_dir / "sw.js").write_text(
        template.replace("__VERSION__", APP_VERSION), encoding="utf-8"
    )

    build_icons(out_dir)

    return instruments


def main():
    instruments = build()

    notes = sum(len(i["notas"]) for i in instruments)
    megabytes = sum(
        f.stat().st_size for f in (WEB_DIR / "samples").rglob("*.wav")
    ) / 1e6

    print(f"{len(instruments)} instrumentos, {notes} notas, {megabytes:.1f} MB")
    print("Para probarlo:  python -m http.server -d web 8000")
    print("y abre http://localhost:8000")


if __name__ == "__main__":
    sys.exit(main())
