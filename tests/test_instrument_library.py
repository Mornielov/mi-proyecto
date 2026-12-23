"""
Pruebas del descubrimiento de instrumentos en la carpeta de samples.

    python -m pytest tests/test_instrument_library.py
"""

import numpy as np
import pytest
import soundfile as sf

from src.instrument_library import (
    DEFAULT_INSTRUMENT_NAME,
    discover_instruments
)


def write_wav(path):
    sf.write(path, np.zeros(100, dtype=np.float32), 44100)


def test_loose_wavs_are_the_default_instrument(tmp_path):
    write_wav(tmp_path / "a.wav")

    assert list(discover_instruments(tmp_path)) == [DEFAULT_INSTRUMENT_NAME]


def test_each_folder_with_wavs_is_an_instrument_in_alphabetical_order(
    tmp_path
):
    for name in ("zeta", "alfa_beta"):
        (tmp_path / name).mkdir()
        write_wav(tmp_path / name / "n.wav")

    assert list(discover_instruments(tmp_path)) == ["alfa beta", "zeta"]


def test_nombre_txt_sets_the_visible_name(tmp_path):
    folder = tmp_path / "caja_de_musica"
    folder.mkdir()
    write_wav(folder / "n.wav")
    (folder / "nombre.txt").write_text(
        "\n  Caja de música  \nignorada\n", encoding="utf-8"
    )

    found = discover_instruments(tmp_path)

    assert list(found) == ["Caja de música"]
    assert found["Caja de música"] == folder


def test_empty_or_unreadable_nombre_txt_falls_back_to_folder_name(tmp_path):
    for name, content in (("vacio", b"\n \n"), ("roto", b"\xff\xfe\xfa")):
        folder = tmp_path / name
        folder.mkdir()
        write_wav(folder / "n.wav")
        (folder / "nombre.txt").write_bytes(content)

    assert list(discover_instruments(tmp_path)) == ["roto", "vacio"]


def test_two_folders_with_the_same_visible_name_do_not_overwrite(tmp_path):
    for name in ("uno", "dos"):
        folder = tmp_path / name
        folder.mkdir()
        write_wav(folder / "n.wav")
        (folder / "nombre.txt").write_text("Igual\n", encoding="utf-8")

    found = discover_instruments(tmp_path)

    assert len(found) == 2
    assert "Igual" in found


def test_hidden_empty_and_missing_folders_are_ignored(tmp_path):
    (tmp_path / ".oculta").mkdir()
    write_wav(tmp_path / ".oculta" / "n.wav")
    (tmp_path / "vacia").mkdir()

    assert discover_instruments(tmp_path) == {}
    assert discover_instruments(tmp_path / "no_existe") == {}


# ---------------------------------------------------------
# instrumento.json
# ---------------------------------------------------------

import json  # noqa: E402

from src.instrument_library import load_instrument_config  # noqa: E402


def make_instrument(tmp_path, config=None, raw=None):
    folder = tmp_path / "inst"
    folder.mkdir(exist_ok=True)
    write_wav(folder / "n.wav")

    if config is not None:
        (folder / "instrumento.json").write_text(
            json.dumps(config), encoding="utf-8"
        )

    if raw is not None:
        (folder / "instrumento.json").write_bytes(raw)

    return folder


def test_config_defaults_to_percussive(tmp_path):
    assert load_instrument_config(make_instrument(tmp_path)) == {
        "modo": "percusivo", "bucle": None, "liberacion": 0.12
    }


def test_sustained_config_is_read(tmp_path):
    folder = make_instrument(tmp_path, {
        "modo": "sostenido", "bucle": [0.5, 1.5], "liberacion": 0.2
    })

    assert load_instrument_config(folder) == {
        "modo": "sostenido", "bucle": (0.5, 1.5), "liberacion": 0.2
    }


@pytest.mark.parametrize("config,expected_mode", [
    ({"modo": "sostenido"}, "apagable"),                       # sin bucle
    ({"modo": "sostenido", "bucle": [2, 1]}, "apagable"),      # al revés
    ({"modo": "sostenido", "bucle": "abc"}, "apagable"),
    ({"modo": "sostenido", "bucle": [1]}, "apagable"),
    ({"modo": "volando"}, "percusivo"),                        # desconocido
    ({"modo": "apagable"}, "apagable"),
])
def test_invalid_or_incomplete_config_falls_back_safely(
    tmp_path, config, expected_mode
):
    result = load_instrument_config(make_instrument(tmp_path, config))

    assert result["modo"] == expected_mode
    assert result["bucle"] is None


def test_loop_is_dropped_when_the_mode_is_not_sustained(tmp_path):
    folder = make_instrument(
        tmp_path, {"modo": "apagable", "bucle": [0.5, 1.5]}
    )

    assert load_instrument_config(folder)["bucle"] is None


@pytest.mark.parametrize("value,expected", [
    (0.0, 0.01), (99, 2.0), ("x", 0.12), (None, 0.12)
])
def test_release_time_is_clamped(tmp_path, value, expected):
    folder = make_instrument(
        tmp_path, {"modo": "apagable", "liberacion": value}
    )

    assert load_instrument_config(folder)["liberacion"] == expected


@pytest.mark.parametrize("raw", [b"{no es json", b"\xff\xfe", b"[1, 2]"])
def test_broken_json_does_not_break_the_instrument(tmp_path, raw):
    folder = make_instrument(tmp_path, raw=raw)

    assert load_instrument_config(folder)["modo"] == "percusivo"
    assert list(discover_instruments(tmp_path)) == ["inst"]


def test_json_name_wins_over_nombre_txt(tmp_path):
    folder = make_instrument(tmp_path, {"nombre": "Desde json"})
    (folder / "nombre.txt").write_text("Desde txt\n", encoding="utf-8")

    assert list(discover_instruments(tmp_path)) == ["Desde json"]
