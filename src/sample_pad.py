
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QWidget,
    QGridLayout,
    QPushButton,
    QLabel,
    QVBoxLayout
)

from src.keyboard_map import bind_keys


class SamplePad(QWidget):
    """
    Instrumento virtual basado en botones.

    Cada botón reproduce un AudioSample
    mediante el motor de audio.

    También se toca con el teclado: una letra por nota, repartidas de
    grave a agudo (ver keyboard_map.py).
    """

    # Cuánto se queda "hundido" el botón al tocar con una tecla. Con el
    # ratón Qt ya lo hace solo mientras se mantiene el clic; con el
    # teclado no hay botón físico, así que se simula un toque corto para
    # ver qué nota ha sonado.
    KEY_FLASH_MS = 120

    def __init__(self, instrument, audio_engine, parent=None):
        super().__init__(parent)

        self.instrument = instrument
        self.audio_engine = audio_engine

        self.setWindowTitle("STEEL TONGUE PAD")

        main_layout = QVBoxLayout(self)

        self.title = QLabel("STEEL TONGUE PAD")
        self.title.setStyleSheet(
            "font-size: 20px; font-weight: bold; color: #36d6c5;"
        )

        self.status = QLabel("Selecciona una nota para reproducirla")

        main_layout.addWidget(self.title)
        main_layout.addWidget(self.status)

        self.grid = QGridLayout()
        self.grid.setSpacing(10)

        # Orden musical: de grave a agudo.
        note_order = {
            "C": 0, "Db": 1, "D": 2, "Eb": 3,
            "E": 4, "F": 5, "Gb": 6, "G": 7,
            "Ab": 8, "A": 9, "Bb": 10, "B": 11
        }

        ordered_instrument = sorted(
            instrument,
            key=lambda item: (
                item["octave"],
                note_order[item["note"]]
            )
        )

        # Se guarda el orden usado: la posición de cada nota en esta lista
        # es la misma que la de su botón y la de su letra.
        self.ordered_instrument = ordered_instrument

        self.buttons = []
        self.key_labels = []

        for index, item in enumerate(ordered_instrument):

            note_name = f"{item['note']}{item['octave']}"

            button = QPushButton(note_name)
            button.setMinimumSize(100, 85)

            button.setStyleSheet("""
                QPushButton {
                    background-color: #252e38;
                    color: #36d6c5;
                    border: 2px solid #36d6c5;
                    border-radius: 12px;
                    font-size: 20px;
                    font-weight: bold;
                }

                QPushButton:hover {
                    background-color: #354451;
                }

                QPushButton:pressed {
                    background-color: #36d6c5;
                    color: #171c22;
                }
            """)

            button.clicked.connect(
                lambda checked=False, selected=item:
                self.play_sample(selected)
            )

            row = index // 4
            column = index % 4

            self.grid.addWidget(button, row, column)

            self.buttons.append(button)

        main_layout.addLayout(self.grid)

        # Teclado: la nota número i (de grave a agudo) responde a la
        # letra número i de keyboard_map.
        self.key_letters, self.shortcuts = bind_keys(
            self,
            [
                lambda index=index: self.press_note(index)
                for index in range(len(ordered_instrument))
            ]
        )

        for button, letter in zip(self.buttons, self.key_letters):
            self.key_labels.append(self._add_key_badge(button, letter))

    def _add_key_badge(self, button, letter):
        """
        Dibuja la letra en la esquina del botón y la añade al tooltip.

        Es un QLabel hijo del botón, transparente al ratón, para que los
        clics sigan llegando al botón y no haya que cambiar su texto (que
        es el nombre de la nota). Tiene fondo propio para leerse igual con
        el botón normal que pulsado, donde cambian los colores.
        """

        note_name = button.text()

        if letter is None:
            button.setToolTip(note_name)
            return None

        button.setToolTip(f"{note_name}  ·  tecla {letter.upper()}")

        badge = QLabel(letter.upper(), button)
        badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(20, 20)
        badge.move(8, 6)
        badge.setStyleSheet("""
            background-color: #171c22;
            color: #e6edf3;
            border-radius: 5px;
            font-size: 12px;
            font-weight: bold;
        """)
        badge.show()

        return badge

    def press_note(self, index):
        """
        Toca la nota número `index` (de grave a agudo) desde el teclado.

        Hace lo mismo que un clic en su botón y además lo hunde un
        momento para que se vea.
        """

        button = self.buttons[index]

        button.setDown(True)
        QTimer.singleShot(
            self.KEY_FLASH_MS,
            lambda: self._release_button(button)
        )

        self.play_sample(self.ordered_instrument[index])

    @staticmethod
    def _release_button(button):
        """
        Suelta el botón tras el toque corto.

        Si la ventana se cierra durante esos milisegundos el botón ya no
        existe y Qt lanza RuntimeError al tocarlo; no hay nada que soltar.
        """

        try:
            button.setDown(False)
        except RuntimeError:
            pass

    def play_sample(self, item):
        """
        Reproduce el sample asociado al botón.
        """

        try:
            self.audio_engine.trigger(item["sample"])
            note_name = f"{item['note']}{item['octave']}"

            self.status.setText(
                f"Reproduciendo: {note_name}"
            )

        except Exception as error:
            self.status.setText(
                f"Error de reproducción: {error}"
            )
