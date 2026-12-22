"""
Pruebas del descubrimiento de instrumentos en la carpeta de samples.

    python -m pytest tests/test_instrument_library.py
"""

import numpy as np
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
