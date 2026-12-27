"""Diálogo del generador de bases: estilo, tonalidad, tempo y compases."""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout
)

from src.accompaniment import KEYS, STYLES


class BackingDialog(QDialog):
    """Pide qué base generar. No genera nada: eso lo hace quien lo abre."""

    def __init__(self, bpm, parent=None):
        super().__init__(parent)

        self.setWindowTitle("Generar base")

        layout = QVBoxLayout(self)

        intro = QLabel(
            "Crea batería, bajo y acordes en pistas nuevas, que luego "
            "puedes editar en el Piano Roll. No toca lo que ya hay."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        layout.addLayout(form)

        self.style_box = QComboBox()

        for style in STYLES.values():
            self.style_box.addItem(style.label, style.key)

        form.addRow("Estilo", self.style_box)

        self.key_box = QComboBox()
        self.key_box.addItems(KEYS)
        self.key_box.setCurrentText("A")
        form.addRow("Tonalidad", self.key_box)

        self.mode_box = QComboBox()
        self.mode_box.addItems(["menor", "mayor"])
        form.addRow("Modo", self.mode_box)

        self.bars_spin = QSpinBox()
        self.bars_spin.setRange(1, 8)
        self.bars_spin.setValue(4)
        self.bars_spin.setToolTip("Compases distintos del bucle.")
        form.addRow("Compases del bucle", self.bars_spin)

        self.repeats_spin = QSpinBox()
        self.repeats_spin.setRange(1, 8)
        self.repeats_spin.setValue(2)
        self.repeats_spin.setToolTip("Veces que se repite el bucle.")
        form.addRow("Repeticiones", self.repeats_spin)

        self.bpm_spin = QSpinBox()
        self.bpm_spin.setRange(30, 300)
        self.bpm_spin.setValue(bpm)
        self.bpm_spin.setToolTip(
            "Cambia el tempo de toda la canción, no solo de la base."
        )
        form.addRow("BPM", self.bpm_spin)

        seed_row = QHBoxLayout()

        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(1, 999)
        self.seed_spin.setValue(1)
        seed_row.addWidget(self.seed_spin)

        other = QPushButton("Otra versión")

        # Un método y no una lambda: una lambda que guarda `self` crea un
        # ciclo de referencias que Python limpia al salir, cuando Qt ya se
        # ha cerrado, y eso bloquea el programa al terminar.
        other.clicked.connect(self._next_seed)
        seed_row.addWidget(other)

        form.addRow("Versión", seed_row)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Generar")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(
            "Cancelar"
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        # Cada estilo propone su tempo habitual. Se conecta al final para
        # que rellenar el desplegable no cambie el BPM que nos pasaron.
        self.style_box.currentIndexChanged.connect(self._propose_tempo)

    def _next_seed(self):
        self.seed_spin.setValue(self.seed_spin.value() % 999 + 1)

    def _propose_tempo(self):
        self.bpm_spin.setValue(STYLES[self.style_box.currentData()].bpm)

    def values(self):
        return {
            "style": self.style_box.currentData(),
            "key": self.key_box.currentText(),
            "mode": self.mode_box.currentText(),
            "bars": self.bars_spin.value(),
            "repeats": self.repeats_spin.value(),
            "bpm": self.bpm_spin.value(),
            "seed": self.seed_spin.value(),
        }
