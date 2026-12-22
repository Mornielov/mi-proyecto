"""
Reparto de teclas del ordenador entre las notas de un instrumento.

POR QUÉ ESTÁ EN UN MÓDULO APARTE
--------------------------------
Todos los instrumentos de la pestaña INSTRUMENTOS se tocan con el
teclado con este mismo reparto. Empezó con el Steel Tongue Drum, el
primero, y cualquier instrumento nuevo lo reutiliza. Si el reparto de
letras viviera dentro de sample_pad.py, cada instrumento nuevo tendría
que copiarlo y acabarían distintos entre sí. Aquí está en un solo
sitio: un instrumento solo tiene que pasar sus notas ordenadas de grave
a agudo y recibe las letras ya asignadas.

EL ORDEN
--------
Las letras se reparten recorriendo el teclado como se lee: primero la fila
"qwertyuiop", luego "asdfghjkl" y luego "zxcvbnm". La nota más grave se
queda con la primera letra y la más aguda con la última, así que al
pulsar de izquierda a derecha el sonido sube. Ese orden lo pone quien
llama (quien ordena las notas); este módulo solo reparte las letras.

LAS LETRAS SON LÓGICAS, NO FÍSICAS
----------------------------------
Qt reconoce la letra que produce la tecla según la distribución del
teclado del sistema, no su posición física. En un teclado QWERTY
(español incluido) la fila superior es "qwertyuiop". En otras
distribuciones (AZERTY, Dvorak) la letra "q" estará en otro sitio, pero
seguirá sonando la misma nota al pulsar esa letra.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut


# Filas en el orden en que se van repartiendo.
KEY_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")

ALL_KEYS = "".join(KEY_ROWS)


def keys_for(count):
    """
    Devuelve una lista de `count` elementos, uno por nota (de grave a
    agudo), con la letra que le toca a cada una.

    Si hay más notas que letras (más de 26), las que sobran reciben None
    en lugar de repetir una letra: dos notas en la misma tecla no se
    podrían tocar por separado, y es mejor que esas notas solo respondan
    al ratón.
    """

    if count < 0:
        raise ValueError("count no puede ser negativo")

    return [
        ALL_KEYS[index] if index < len(ALL_KEYS) else None
        for index in range(count)
    ]


def bind_keys(parent, callbacks):
    """
    Crea un atajo de teclado por cada función de `callbacks`.

    `callbacks` va ordenada de grave a agudo: la primera función se
    asocia a la primera letra, y así sucesivamente.

    Devuelve (letras, atajos): la letra de cada nota (None si no le tocó
    ninguna) y los QShortcut creados, en el mismo orden que `callbacks`
    (None donde no hay atajo).

    Detalles que importan al tocar:

    - Contexto WindowShortcut: la letra suena aunque el foco esté en otro
      widget de la ventana (por ejemplo, tras hacer clic en un botón). Con
      el contexto por defecto solo respondería con el foco dentro del
      propio widget y fallaría sin motivo aparente.
    - Qt solo activa el atajo mientras `parent` está visible. Al cambiar
      a otra pestaña las letras dejan de sonar y no estorban en el resto
      de la aplicación.
    - Sin repetición automática: mantener una tecla pulsada no debe
      redisparar la nota, igual que al mantener el ratón.
    """

    letters = keys_for(len(callbacks))
    shortcuts = []

    for letter, callback in zip(letters, callbacks):
        if letter is None:
            shortcuts.append(None)
            continue

        shortcut = QShortcut(QKeySequence(letter), parent)
        shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        shortcut.setAutoRepeat(False)
        shortcut.activated.connect(callback)
        shortcuts.append(shortcut)

    return letters, shortcuts
