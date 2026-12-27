"""
Pruebas de la versión web: la construcción de web/ y, con un navegador
real (Chromium con Playwright), la página y su motor de audio.

    python -m pytest tests/test_web.py

Las de navegador se saltan solas si Playwright o Chromium no están
instalados.
"""

import functools
import json
import shutil
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pytest
import soundfile as sf

from src.app_info import APP_VERSION
from src.paths import PROJECT_ROOT
from tools.construir_web import MAX_SECONDS, build, slugify

SOURCES = (
    "index.html", "style.css", "app.js", "engine.js",
    "manifest.webmanifest", "sw.template.js",
)

ONLY = ["Flauta", "Marimba", "Batería", "Steel Tongue Drum"]


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp("web")

    for name in SOURCES:
        shutil.copy(PROJECT_ROOT / "web" / name, folder / name)

    build(folder, only=ONLY)

    return folder


def by_id(site):
    data = json.loads((site / "instrumentos.json").read_text("utf-8"))

    return data, {i["id"]: i for i in data["instrumentos"]}


# --- Construcción -----------------------------------------------------------

def test_slugify():
    assert slugify("Piano eléctrico") == "piano_electrico"
    assert slugify("Batería") == "bateria"
    assert slugify("???") == "instrumento"


def test_the_catalog_lists_instruments_with_their_behaviour(site):
    data, instruments = by_id(site)

    assert data["version"] == APP_VERSION
    assert set(instruments) == {
        "flauta", "marimba", "bateria", "steel_tongue_drum"
    }

    flute = instruments["flauta"]
    assert flute["modo"] == "sostenido" and len(flute["notas"]) == 25
    assert flute["notas"][0]["etiqueta"] == "C4"
    assert all(note["bucle"] for note in flute["notas"])

    assert instruments["marimba"]["modo"] == "percusivo"
    assert all(n["bucle"] is None for n in instruments["marimba"]["notas"])


def test_notes_are_ordered_from_low_to_high(site):
    from src.instrument_banks import note_to_midi

    _, instruments = by_id(site)

    for instrument in instruments.values():
        midis = [
            note_to_midi(n["etiqueta"].split(" ")[0])
            for n in instrument["notas"]
        ]

        assert midis == sorted(midis), instrument["id"]


def test_samples_are_mono_16_bit_and_exist(site):
    _, instruments = by_id(site)

    for instrument in instruments.values():
        for note in instrument["notas"]:
            info = sf.info(site / note["archivo"])

            assert info.channels == 1
            assert info.subtype == "PCM_16"


def test_loop_points_sit_inside_the_file_and_the_splice_is_seamless(site):
    _, instruments = by_id(site)

    for note in instruments["flauta"]["notas"]:
        audio, rate = sf.read(site / note["archivo"])
        start, end = note["bucle"]

        assert 0.5 < start < end <= len(audio) / rate

        # El empalme: al llegar al final se vuelve al inicio. La muestra
        # que sigue al final y la que sigue al inicio no pueden saltar
        # más de lo normal en el propio audio.
        a, b = round(start * rate), round(end * rate)
        jump = abs(audio[b - 1] - audio[a])
        typical = np.abs(np.diff(audio[a:b])).max()

        assert jump <= 1.5 * typical, note["etiqueta"]


def test_long_samples_are_capped(site):
    _, instruments = by_id(site)

    for note in instruments["steel_tongue_drum"]["notas"]:
        info = sf.info(site / note["archivo"])

        assert info.duration <= MAX_SECONDS + 1e-3


def test_drums_keep_their_fixed_notes(site):
    _, instruments = by_id(site)

    assert [n["etiqueta"] for n in instruments["bateria"]["notas"]] == [
        "C2", "D2", "Eb2", "Gb2", "Bb2"
    ]


def test_service_worker_gets_the_app_version_and_icons_exist(site):
    assert f'"mi-sound-lab-{APP_VERSION}"' in (
        (site / "sw.js").read_text("utf-8")
    )
    assert "__VERSION__" not in (site / "sw.js").read_text("utf-8")

    for size in (192, 512):
        assert sf is not None
        from PIL import Image

        assert Image.open(site / "icons" / f"icon-{size}.png").size == (
            size, size
        )


def test_the_favicon_exists_and_the_committed_icons_match_the_build(site):
    from PIL import Image

    assert Image.open(site / "favicon.ico").size[0] >= 16

    # Los iconos de git (web/icons) tienen que ser los que genera el
    # build: si se cambia el dibujo hay que volver a subirlos.
    for size in (192, 512):
        built = (site / "icons" / f"icon-{size}.png").read_bytes()
        committed = (
            PROJECT_ROOT / "web" / "icons" / f"icon-{size}.png"
        ).read_bytes()

        assert built == committed, "ejecuta python -m tools.construir_web"

    assert (PROJECT_ROOT / "web" / "favicon.ico").exists()


def test_the_manifest_points_to_icons_that_the_build_makes(site):
    manifest = json.loads((site / "manifest.webmanifest").read_text("utf-8"))

    assert manifest["display"] == "standalone"

    for icon in manifest["icons"]:
        assert (site / icon["src"]).exists()


# --- En el navegador --------------------------------------------------------

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def browser_page(site):
    handler = functools.partial(
        SimpleHTTPRequestHandler, directory=str(site)
    )
    handler.log_message = lambda *args, **kwargs: None

    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch(
                args=["--autoplay-policy=no-user-gesture-required"]
            )

        except Exception as error:
            server.shutdown()
            pytest.skip(f"Chromium no disponible: {error}")

        page = browser.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        page.goto(f"http://127.0.0.1:{server.server_address[1]}/")
        page.wait_for_selector(".key")

        page.errors = errors

        yield page

        browser.close()
        server.shutdown()


def test_the_page_loads_the_first_instrument_without_errors(browser_page):
    page = browser_page

    assert page.locator("#instrument option").count() == 4
    assert page.locator(".key").count() > 0
    assert page.errors == []


def test_the_keyboard_plays_and_releases_notes(browser_page):
    page = browser_page

    page.select_option("#instrument", "flauta")
    page.wait_for_function("document.querySelectorAll('.key').length === 25")

    page.keyboard.down("q")
    page.keyboard.down("w")

    assert page.evaluate("app.held.size") == 2
    assert page.locator(".key.down").count() == 2

    # Una tecla mantenida no se repite.
    page.keyboard.down("q")
    assert page.evaluate("app.engine.voices.size") == 2

    page.keyboard.up("q")
    page.keyboard.up("w")

    assert page.evaluate("app.held.size") == 0
    assert page.locator(".key.down").count() == 0


def test_the_mouse_plays_while_pressed(browser_page):
    page = browser_page

    box = page.locator(".key").nth(2).bounding_box()
    page.mouse.move(box["x"] + 20, box["y"] + 20)
    page.mouse.down()

    assert page.evaluate("app.held.size") == 1

    page.mouse.up()

    assert page.evaluate("app.held.size") == 0


def test_changing_instrument_releases_held_notes(browser_page):
    page = browser_page

    page.keyboard.down("e")
    assert page.evaluate("app.held.size") == 1

    page.select_option("#instrument", "marimba")
    page.wait_for_function("app.current.id === 'marimba'")

    assert page.evaluate("app.held.size") == 0
    page.keyboard.up("e")


def test_every_key_has_a_letter_badge_up_to_26(browser_page):
    page = browser_page

    page.select_option("#instrument", "flauta")
    page.wait_for_function("document.querySelectorAll('.key').length === 25")

    badges = page.eval_on_selector_all(
        ".key .badge", "els => els.map(e => e.textContent)"
    )

    assert badges[:10] == list("QWERTYUIOP")
    assert len(badges) == 25


RENDER = """
async ({id, index, holdAt, seconds, release}) => {
  const {SoundEngine} = await import('./engine.js');
  const rate = 44100;
  const context = new OfflineAudioContext(1, rate * seconds, rate);
  const engine = new SoundEngine(context);

  const data = await (await fetch('instrumentos.json')).json();
  const instrument = data.instrumentos.find(i => i.id === id);

  await engine.load(instrument);

  const voice = engine.noteOn(instrument, index, {when: 0});

  if (holdAt !== null) {
    engine.noteOff(voice, holdAt);
  }

  const out = await context.startRendering();

  return Array.from(out.getChannelData(0));
}
"""


def render(page, **options):
    options.setdefault("index", 0)
    options.setdefault("seconds", 5)
    options.setdefault("release", None)

    return np.array(page.evaluate(RENDER, options), dtype=np.float32)


def rms(signal, start, end, rate=44100):
    return float(np.sqrt(np.mean(signal[int(start * rate):int(end * rate)] ** 2)))


def test_a_held_sustained_note_outlasts_its_sample_and_then_releases(
    browser_page, site
):
    page = browser_page
    _, instruments = by_id(site)

    sample_seconds = sf.info(
        site / instruments["flauta"]["notas"][0]["archivo"]
    ).duration

    out = render(page, id="flauta", holdAt=3.5)

    assert 3.0 > sample_seconds - 0.5          # la nota sí dura más que el WAV
    assert rms(out, 0.8, 1.2) > 0.02

    # Sigue sonando mucho después de que el sample habría terminado, y sin
    # baches de volumen en cada vuelta del bucle.
    windows = [rms(out, t, t + 0.05) for t in np.arange(1.0, 3.4, 0.05)]

    assert min(windows) > 0.5 * max(windows)
    assert rms(out, 3.0, 3.4) > 0.5 * rms(out, 1.0, 1.4)

    # Soltada: cae a silencio en `liberacion` segundos.
    release = instruments["flauta"]["liberacion"]

    assert rms(out, 3.5 + release + 0.1, 4.5) < 1e-4


def test_a_sustained_note_without_release_keeps_going(browser_page):
    out = render(browser_page, id="flauta", holdAt=None, seconds=6)

    assert rms(out, 5.0, 5.9) > 0.02


def test_the_loop_has_no_clicks(browser_page):
    out = render(browser_page, id="flauta", holdAt=4.5, index=12, seconds=5)

    segment = out[int(1.0 * 44100):int(4.0 * 44100)]
    jumps = np.abs(np.diff(segment))

    assert jumps.max() < 6 * np.sqrt(np.mean(jumps ** 2))


def test_percussive_notes_ignore_release(browser_page):
    held = render(browser_page, id="marimba", holdAt=0.3, seconds=2)
    alone = render(browser_page, id="marimba", holdAt=None, seconds=2)

    assert np.array_equal(held, alone)
    assert rms(held, 0.5, 0.9) > 1e-3


def test_the_voice_limit_steals_instead_of_growing(browser_page):
    page = browser_page

    count = page.evaluate(
        """async () => {
          const inst = app.current;
          const voices = [];
          for (let i = 0; i < 40; i++) {
            voices.push(app.engine.noteOn(inst, i % inst.notas.length));
          }
          const active = [...app.engine.voices].filter(v => !v.releasing).length;
          voices.forEach(v => app.engine.noteOff(v));
          return active;
        }"""
    )

    # Como mucho 32 sonando de verdad; las robadas siguen un instante
    # apagándose (el fundido) y por eso no cuentan.
    assert count == 32
    page.wait_for_function("app.engine.voices.size === 0", timeout=5000)
