"""
La letra de una canción cantada: sílabas japonesas.

Una nota de la voz lleva una sílaba. Se puede escribir en romaji ("ka",
"shi", "tsu") o en hiragana / katakana ("か", "し", "ツ"), y aquí se
convierte siempre a una forma única en romaji (Hepburn) para que el
resto del programa solo tenga que conocer una.

Cada sílaba es una consonante opcional más una vocal ("ka" = k + a),
salvo la "n" (ん) que suena sola. La consonante puede llevar una "y"
de palatalización ("kya" = ky + a).

No usa Qt ni audio, así que se prueba sin ventanas.
"""

import re

VOWELS = "aiueo"

# Hiragana -> romaji. Las sílabas con ゃゅょ (きゃ, しゅ...) se forman
# juntando el hiragana grande con el pequeño (ver _kana_to_romaji).
_HIRAGANA = {
    "あ": "a", "い": "i", "う": "u", "え": "e", "お": "o",
    "か": "ka", "き": "ki", "く": "ku", "け": "ke", "こ": "ko",
    "さ": "sa", "し": "shi", "す": "su", "せ": "se", "そ": "so",
    "た": "ta", "ち": "chi", "つ": "tsu", "て": "te", "と": "to",
    "な": "na", "に": "ni", "ぬ": "nu", "ね": "ne", "の": "no",
    "は": "ha", "ひ": "hi", "ふ": "fu", "へ": "he", "ほ": "ho",
    "ま": "ma", "み": "mi", "む": "mu", "め": "me", "も": "mo",
    "や": "ya", "ゆ": "yu", "よ": "yo",
    "ら": "ra", "り": "ri", "る": "ru", "れ": "re", "ろ": "ro",
    "わ": "wa", "を": "o", "ん": "n",
    "が": "ga", "ぎ": "gi", "ぐ": "gu", "げ": "ge", "ご": "go",
    "ざ": "za", "じ": "ji", "ず": "zu", "ぜ": "ze", "ぞ": "zo",
    "だ": "da", "ぢ": "ji", "づ": "zu", "で": "de", "ど": "do",
    "ば": "ba", "び": "bi", "ぶ": "bu", "べ": "be", "ぼ": "bo",
    "ぱ": "pa", "ぴ": "pi", "ぷ": "pu", "ぺ": "pe", "ぽ": "po",
}

_SMALL = {"ゃ": "a", "ゅ": "u", "ょ": "o"}

# Consonante de las sílabas con ゃゅょ: し+ゃ = sha, pero き+ゃ = kya.
_YOUON_BASE = {
    "ki": "ky", "gi": "gy", "ni": "ny", "hi": "hy", "mi": "my",
    "ri": "ry", "bi": "by", "pi": "py",
    "shi": "sh", "chi": "ch", "ji": "j",
}

# Otras formas de escribir lo mismo en romaji.
_ALIASES = {
    "si": "shi", "ti": "chi", "tu": "tsu", "hu": "fu", "zi": "ji",
    "wo": "o", "tya": "cha", "tyu": "chu", "tyo": "cho",
    "di": "ji", "du": "zu", "sya": "sha", "syu": "shu", "syo": "sho", "ja": "ja",
    "zya": "ja", "zyu": "ju", "zyo": "jo", "jya": "ja", "jyu": "ju",
    "jyo": "jo",
}

_SYLLABLE = re.compile(
    r"^(?:(ky|gy|ny|hy|my|ry|by|py|sh|ch|ts|[kgszjtdnhfbpmyrw]))?"
    r"([aiueo])$"
)

_PALATAL = ("ky", "gy", "ny", "hy", "my", "ry", "by", "py")


def parse_syllable(text):
    """
    La sílaba en romaji canónico, separada: (consonante, vocal).

    "ka" -> ("k", "a"); "kya" -> ("ky", "a"); "a" -> ("", "a");
    "n" -> ("n", None). Acepta romaji, hiragana y katakana. Lanza
    ValueError si no es una sílaba que el sintetizador sepa cantar.
    """

    canonical = normalize_syllable(text)

    if canonical == "n":
        return "n", None

    match = _SYLLABLE.match(canonical)

    if match is None:
        raise ValueError(f"Sílaba no válida: {text!r}")

    return match.group(1) or "", match.group(2)


def normalize_syllable(text):
    """La sílaba en romaji canónico, o ValueError si no existe."""

    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"Sílaba no válida: {text!r}")

    text = text.strip()
    romaji = _kana_to_romaji(text) if _is_kana(text[0]) else text.lower()
    romaji = _ALIASES.get(romaji, romaji)

    if romaji == "n":
        return romaji

    match = _SYLLABLE.match(romaji)

    if match is None:
        raise ValueError(f"Sílaba no válida: {text!r}")

    consonant = match.group(1) or ""
    # "yi", "wu"... no existen; "wa", "ya", "yu", "yo" y "wo" sí.
    if consonant == "y" and match.group(2) in "ie":
        raise ValueError(f"Sílaba no válida: {text!r}")

    if consonant == "w" and match.group(2) != "a":
        raise ValueError(f"Sílaba no válida: {text!r}")

    return romaji


def _is_kana(char):
    return "ぁ" <= char <= "ん" or "ァ" <= char <= "ン" or char == "ー"


def _to_hiragana(char):
    """El katakana equivalente en hiragana (están 0x60 puestos más allá)."""

    if "ァ" <= char <= "ン":
        return chr(ord(char) - 0x60)

    return char


def _kana_to_romaji(text):
    chars = [_to_hiragana(char) for char in text]

    if len(chars) == 1:
        base = _HIRAGANA.get(chars[0])

        if base is None:
            raise ValueError(f"Sílaba no válida: {text!r}")

        return base

    if len(chars) == 2 and chars[1] in _SMALL:
        base = _HIRAGANA.get(chars[0])
        vowel = _SMALL[chars[1]]

        if base not in _YOUON_BASE:
            raise ValueError(f"Sílaba no válida: {text!r}")

        return _YOUON_BASE[base] + vowel

    raise ValueError(f"Sílaba no válida: {text!r}")


def split_lyrics(text):
    """
    Una letra escrita de corrido -> lista de sílabas en romaji canónico.

    - El romaji se separa por espacios: "ha ru no hi".
    - El kana se separa solo: "はるのひ" (con ゃゅょ pegados a su sílaba).
    - "ー" o "-" repite la vocal de la sílaba anterior (una vocal larga
      que se canta en otra nota): "ka -" = "ka a".

    Lanza ValueError con la sílaba que falló.
    """

    tokens = []

    for word in text.split():
        buffer = ""

        for char in word:
            if char in ("ー", "-"):
                if buffer:
                    tokens.append(buffer)
                    buffer = ""

                tokens.append("-")

            elif _is_kana(char):
                if buffer and not _is_kana(buffer[0]):
                    tokens.append(buffer)
                    buffer = ""

                if _to_hiragana(char) in _SMALL:
                    # Las sílabas pequeñas se pegan a la anterior.
                    if tokens and _is_kana(tokens[-1][0]):
                        tokens[-1] += char
                        continue

                tokens.append(char)

            else:
                buffer += char

        if buffer:
            tokens.append(buffer)

    syllables = []

    for token in tokens:
        if token == "-":
            if not syllables:
                raise ValueError("La letra no puede empezar con una vocal larga.")

            vowel = parse_syllable(syllables[-1])[1]

            # Tras una "n" no hay vocal que alargar.
            syllables.append(vowel if vowel is not None else "n")

        else:
            syllables.append(normalize_syllable(token))

    return syllables


def is_palatal(consonant):
    return consonant in _PALATAL


def assign_lyrics(events, syllables):
    """
    Reparte las sílabas, en orden, entre las notas (también en orden de
    aparición: primero por inicio y, a igualdad, de grave a agudo).

    Cambia el `lyric` de los eventos. Devuelve (puestas, notas_sin_letra,
    sílabas_sobrantes): lo que no cabe no se pierde en silencio, quien
    llama lo cuenta al usuario.
    """

    ordered = sorted(events, key=lambda event: (event.start, event.note))

    for event, syllable in zip(ordered, syllables):
        event.lyric = syllable

    placed = min(len(ordered), len(syllables))

    return placed, len(ordered) - placed, len(syllables) - placed
