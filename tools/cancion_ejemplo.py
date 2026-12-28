"""
Genera `projects/Hola-Hola.json`: una canción original, con letra en
japonés, para oír la voz cantando.

    python -m tools.cancion_ejemplo

La melodía y la letra son de este proyecto (no de ninguna canción
existente). Tema: una voz sintética que nace de noche en la ciudad y
canta hasta que amanece.

    Verso      yo-ru no ma-chi ni / hi-ka-ri ga to-mo-ru
               chi-i-sa-na ko-e ga / u-ma-re-ta yo-ru
               (en la ciudad de noche se encienden las luces; una vocecita
                nació esa noche)
    Estribillo ha-ro-o ha-ro-o ki-ko-e-te-ru
               bo-ku wa u-ta-u a-sa ga ku-ru ma-de
               (hola, hola, ¿me oyes? cantaré hasta que llegue la mañana)

CÓMO ESTÁ ESCRITA
    La base es la del generador (lofi, La menor); la melodía cae en
    notas del acorde que suena en cada compás, sobre todo en los tiempos
    fuertes, para que encaje sin chocar. En el estribillo una segunda voz
    canta lo mismo una tercera por encima (dentro de la escala), un poco
    más baja de volumen: es el truco más barato para que suene "grande".
"""

import json
from pathlib import Path

from src.accompaniment import STYLES, generate_backing

OUT = Path(__file__).resolve().parent.parent / "projects" / "Hola-Hola.json"

STYLE = "lofi"
UNITS_PER_BAR = 16

# Las notas naturales de la escala de La menor (todas las teclas
# blancas), de grave a agudo. Subir una tercera es avanzar dos puestos.
SCALE_NOTES = [
    f"{name}{octave}"
    for octave in range(2, 7)
    for name in ("C", "D", "E", "F", "G", "A", "B")
]

# Cada compás: lista de (sílaba, nota, duración en unidades). Lo que no
# llena el compás es silencio (un respiro).
VERSE = [
    [("yo", "E4", 4), ("ru", "E4", 4), ("no", "D4", 4), ("ma", "C4", 4)],
    [("chi", "D4", 4), ("ni", "G4", 12)],
    [("hi", "E4", 4), ("ka", "A4", 4), ("ri", "C5", 4), ("ga", "A4", 4)],
    [("to", "B4", 4), ("mo", "G4", 4), ("ru", "E4", 8)],
    [("chi", "E4", 4), ("i", "G4", 4), ("sa", "A4", 4), ("na", "C5", 4)],
    [("ko", "B4", 4), ("e", "A4", 4), ("ga", "G4", 8)],
    [("u", "A4", 4), ("ma", "C5", 4), ("re", "A4", 4), ("ta", "G4", 4)],
    [("yo", "B4", 6), ("ru", "G4", 10)],
]

CHORUS = [
    [("ha", "A4", 4), ("ro", "C5", 4), ("o", "C5", 8)],
    [("ha", "B4", 4), ("ro", "D5", 4), ("o", "D5", 8)],
    [("ki", "E5", 4), ("ko", "C5", 4), ("e", "A4", 4), ("te", "C5", 4)],
    [("ru", "B4", 16)],
    [("bo", "E4", 4), ("ku", "A4", 4), ("wa", "C5", 4), ("u", "E5", 4)],
    [("ta", "D5", 4), ("u", "B4", 12)],
    [("a", "A4", 4), ("sa", "C5", 4), ("ga", "E5", 4), ("ku", "C5", 4)],
    [("ru", "B4", 4), ("ma", "G4", 4), ("de", "E4", 8)],
]

OUTRO = [
    [("ra", "A4", 16)],
]

# (sección, compases, melodía por compás, con armonía)
SECTIONS = [
    ("INTRO", 4, [], False),
    ("VERSO", 8, VERSE, False),
    ("ESTRIBILLO", 8, CHORUS, True),
    ("FINAL", 1, OUTRO, True),
]


def third_above(note):
    """La nota dos grados más arriba dentro de La menor natural."""

    return SCALE_NOTES[SCALE_NOTES.index(note) + 2]


def event(note, start, duration, velocity, track, lyric=""):
    item = {
        "note": note, "start": start, "duration": duration,
        "velocity": velocity, "track": track
    }

    if lyric:
        item["lyric"] = lyric

    return item


def main():
    style = STYLES[STYLE]

    # 8 compases de base que se repiten: el ciclo de acordes es de 4.
    backing = generate_backing(STYLE, "A", "menor", 8, 3)

    # En este programa un patrón es un compás (16 unidades) y la canción
    # es la lista de patrones en orden, así que cada compás tiene el suyo.
    patterns = {}
    arrangement = []
    bar_counter = 0

    for section, bars, melody, harmony in SECTIONS:
        for bar in range(bars):
            events = [
                event(base.note, base.start, base.duration, base.velocity,
                      base.track)
                for base in backing[bar_counter % 8]
            ]

            position = 0

            for syllable, note, duration in (
                melody[bar] if bar < len(melody) else []
            ):
                events.append(event(
                    note, position, duration, 1.0, 3, syllable
                ))

                if harmony:
                    events.append(event(
                        third_above(note), position, duration, 0.55, 4,
                        syllable
                    ))

                position += duration

            name = f"{section[:3]}{bar + 1}"
            patterns[name] = {
                "steps": [[] for _ in range(UNITS_PER_BAR // 2)],
                "events": events
            }
            arrangement.append(name)
            bar_counter += 1

    project = {
        "version": 3,
        "title": "ハロー (canción original)",
        "tracks": [
            {"name": "Batería", "instrument": "Batería"},
            {"name": "Bajo", "instrument": "Bajo"},
            {"name": "Acordes", "instrument": "Piano eléctrico"},
            {"name": "Nemu", "instrument": "Nemu"},
            {"name": "Armonía", "instrument": "Nemu"},
        ],
        "bpm": style.bpm,
        "swing": style.swing,
        "humanize": style.humanize,
        "steps_per_beat": 2,
        "arrangement": arrangement,
        "patterns": patterns,
    }

    OUT.write_text(
        json.dumps(project, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )

    print(f"Escrito {OUT}")


if __name__ == "__main__":
    main()
