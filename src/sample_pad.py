
from PySide6.QtWidgets import (
    QWidget,
    QGridLayout,
    QPushButton,
    QLabel,
    QVBoxLayout
)


class SamplePad(QWidget):
    """
    Instrumento virtual basado en botones.

    Cada botón reproduce un AudioSample
    mediante el motor de audio.
    """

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

        self.buttons = []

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
