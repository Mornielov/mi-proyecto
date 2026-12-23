import time

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget
)

from src.keyboard_map import bind_keys
from src.metronome import Metronome
from src.recorder import RecordedNote, Take
from src.instrument_library import load_instrument_config
from src.sample_catalog import load_instrument

# Reloj de la grabación. Es una variable del módulo para que las pruebas
# puedan sustituirlo por uno inventado.
_now = time.perf_counter

# Pulsos de cuenta atrás antes de empezar a grabar con metrónomo: un compás.
COUNT_IN_BEATS = 4

# Orden musical de las notas dentro de una octava.
NOTE_ORDER = {
    "C": 0, "Db": 1, "D": 2, "Eb": 3,
    "E": 4, "F": 5, "Gb": 6, "G": 7,
    "Ab": 8, "A": 9, "Bb": 10, "B": 11
}


def order_instrument(instrument):
    """
    Ordena las notas de grave a agudo.

    Un sample sin nota reconocible (por ejemplo, uno en silencio) no tiene
    octava ni nombre de nota; se coloca al final en lugar de romper la
    ordenación, y así no se cuela entre las notas ni les quita letra.
    Entre dos notas iguales manda la frecuencia medida y luego el nombre
    del archivo, para que el orden sea siempre el mismo.
    """

    def sort_key(item):
        octave = item["octave"]
        note = NOTE_ORDER.get(item["note"])

        if octave is None or note is None:
            return (1, 0, 0, item["frequency"], item["name"])

        return (0, octave, note, item["frequency"], item["name"])

    return sorted(instrument, key=sort_key)


def note_label(item):
    """Texto del botón: la nota, o el nombre del archivo si no tiene."""

    if item["octave"] is None or item["note"] not in NOTE_ORDER:
        return item["name"]

    return f"{item['note']}{item['octave']}"


class SamplePad(QWidget):
    """
    Instrumento virtual basado en botones.

    Cada botón reproduce un AudioSample
    mediante el motor de audio.

    También se toca con el teclado: una letra por nota, repartidas de
    grave a agudo (ver keyboard_map.py).

    Cada nota empieza al PULSAR la tecla o el botón y termina al SOLTAR:
    en los instrumentos sostenidos (flauta, órgano, armónica) la nota
    aguanta mientras se mantiene y se apaga al soltar; en los percusivos
    (kalimba, marimba) suena entera aunque se suelte enseguida.

    Puede tener varios instrumentos (cada uno en su carpeta de samples);
    un desplegable permite cambiar entre ellos.
    """

    # Cuánto se queda "hundido" el botón al tocar con una tecla. Con el
    # ratón Qt ya lo hace solo mientras se mantiene el clic; con el
    # teclado no hay botón físico, así que se simula un toque corto para
    # ver qué nota ha sonado.
    KEY_FLASH_MS = 120

    BUTTON_STYLE = """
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
    """

    # El usuario pidió pasar la grabación al Piano Roll (lleva un Take).
    send_to_piano_roll = Signal(object)

    # Cambió el tempo del metrónomo (para mantenerlo igual que el de la
    # canción).
    tempo_changed = Signal(int)

    def __init__(
        self,
        instrument,
        audio_engine,
        parent=None,
        *,
        library=None,
        current_name=None,
        loader=None
    ):
        """
        instrument:   notas del instrumento con el que se abre el pad.
        library:      {nombre: carpeta} de los instrumentos disponibles
                      (ver instrument_library.py). Sin él, el pad tiene
                      un único instrumento y no muestra el desplegable.
        current_name: nombre, dentro de `library`, del `instrument` dado.
        loader:       función nombre -> instrumento cargado. Permite
                      compartir la carga con otras partes de la aplicación
                      (las pistas del Pattern Studio); sin ella el pad
                      carga cada carpeta él mismo.
        """

        super().__init__(parent)

        self.audio_engine = audio_engine

        self.library = dict(library or {})
        self._loader = loader

        # Los instrumentos ya cargados: analizar los WAV es lo lento, así
        # que cada uno se hace una sola vez, la primera vez que se elige.
        self._loaded = {}

        if current_name is not None:
            self._loaded[current_name] = instrument

        # Cómo se comporta cada instrumento al soltar la tecla; se lee de
        # su instrumento.json la primera vez que se necesita.
        self._configs = {}
        self._config = self._config_for(current_name)

        # Notas que se están manteniendo ahora: índice -> (id de voz en el
        # motor, instante de la pulsación). Sirve para soltar la voz
        # correcta y para no repetir una nota que ya está pulsada.
        self._held = {}

        # Teclas del ordenador que están pulsadas: índice -> instante.
        # Es aparte de _held porque el botón se hunde aunque el motor no
        # haya podido tocar la nota, y hay que levantarlo igualmente.
        self._key_down = {}

        self.current_name = current_name

        self.setWindowTitle("INSTRUMENTOS")

        main_layout = QVBoxLayout(self)

        header = QHBoxLayout()

        self.title = QLabel("INSTRUMENTOS")
        self.title.setStyleSheet(
            "font-size: 20px; font-weight: bold; color: #36d6c5;"
        )

        header.addWidget(self.title)
        header.addStretch(1)

        self.instrument_box = QComboBox()
        self.instrument_box.setToolTip("Instrumento")

        for name in self.library:
            self.instrument_box.addItem(name)

        # Con un solo instrumento no hay nada que elegir.
        self.instrument_box.setVisible(len(self.library) > 1)

        if current_name in self.library:
            self.instrument_box.setCurrentText(current_name)

        header.addWidget(self.instrument_box)

        self.status = QLabel("Selecciona una nota para reproducirla")

        main_layout.addLayout(header)
        main_layout.addWidget(self.status)

        self._build_recording_bar(main_layout)

        # Los botones van en un área con scroll: un instrumento con muchas
        # notas (una guitarra, un ukelele) no cabe en la ventana.
        self.grid_holder = QWidget()
        self.grid = QGridLayout(self.grid_holder)
        self.grid.setSpacing(10)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.grid_holder)

        main_layout.addWidget(scroll)

        self.ordered_instrument = []
        self.buttons = []
        self.key_labels = []
        self.key_letters = []
        self.shortcuts = []

        self._show_instrument(instrument)

        # Se conecta al final para que rellenar el desplegable de arriba
        # no dispare un cambio de instrumento.
        self.instrument_box.currentTextChanged.connect(
            self.select_instrument
        )

    # -----------------------------------------------------
    # CAMBIO DE INSTRUMENTO
    # -----------------------------------------------------

    def select_instrument(self, name):
        """
        Cambia el instrumento mostrado, cargándolo si hace falta.

        Si la carga falla, se queda el instrumento anterior y se avisa
        en el texto de estado, en lugar de dejar el pad vacío.
        """

        if name == self.current_name or name not in self.library:
            return

        try:
            instrument = self._loaded.get(name)

            if instrument is None:
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

                try:
                    instrument = (
                        self._loader(name)
                        if self._loader is not None
                        else load_instrument(self.library[name])
                    )
                finally:
                    QApplication.restoreOverrideCursor()

                self._loaded[name] = instrument

        except Exception as error:
            self.status.setText(f"No se pudo cargar {name}: {error}")

            # El desplegable vuelve al instrumento que sigue activo.
            self.instrument_box.blockSignals(True)
            self.instrument_box.setCurrentText(self.current_name or "")
            self.instrument_box.blockSignals(False)
            return

        # Lo que esté sonando se suelta antes de cambiar: si no, la tecla
        # que se levantara después ya no correspondería a ninguna nota.
        self.release_all()

        self.current_name = name
        self._config = self._config_for(name)
        self._show_instrument(instrument)

        self.status.setText(
            f"{name}: {len(self.ordered_instrument)} notas"
        )

    def _show_instrument(self, instrument):
        """
        Dibuja los botones y las teclas de un instrumento, quitando los
        del anterior.
        """

        # Los atajos viejos se desactivan YA: borrarlos (deleteLater) no
        # es inmediato, y si siguieran activos unos instantes, la misma
        # letra estaría repetida y Qt no dispararía ninguna de las dos.
        for shortcut in self.shortcuts:
            if shortcut is not None:
                shortcut.setEnabled(False)
                shortcut.deleteLater()

        for button in self.buttons:
            self.grid.removeWidget(button)
            button.deleteLater()

        self.ordered_instrument = order_instrument(instrument)

        self.buttons = []
        self.key_labels = []

        # Si dos samples tienen la misma nota (en el ukelele la misma
        # nota sale en cuerdas distintas) se numeran, para poder
        # distinguir los botones.
        seen = {}

        for index, item in enumerate(self.ordered_instrument):

            label = note_label(item)

            seen[label] = seen.get(label, 0) + 1

            if seen[label] > 1:
                label = f"{label} ·{seen[label]}"

            button = QPushButton(label)
            button.setMinimumSize(100, 85)
            button.setStyleSheet(self.BUTTON_STYLE)

            # Con el ratón la nota empieza al pulsar y se suelta al
            # levantar. (`released` también se emite si el puntero se sale
            # del botón con el clic apretado, así que no quedan notas
            # colgadas.)
            button.pressed.connect(
                lambda index=index: self._start_note(index)
            )
            button.released.connect(
                lambda index=index: self._stop_note(index)
            )

            self.grid.addWidget(button, index // 4, index % 4)

            self.buttons.append(button)

        # Teclado: la nota número i (de grave a agudo) responde a la
        # letra número i de keyboard_map.
        self.key_letters, self.shortcuts = bind_keys(
            self,
            [
                lambda index=index: self.press_note(index)
                for index in range(len(self.ordered_instrument))
            ]
        )

        self._index_by_letter = {
            letter: index
            for index, letter in enumerate(self.key_letters)
            if letter is not None
        }

        for button, letter, item in zip(
            self.buttons, self.key_letters, self.ordered_instrument
        ):
            self.key_labels.append(
                self._add_key_badge(button, letter, item)
            )

    def _add_key_badge(self, button, letter, item):
        """
        Dibuja la letra en la esquina del botón y la añade al tooltip.

        Es un QLabel hijo del botón, transparente al ratón, para que los
        clics sigan llegando al botón y no haya que cambiar su texto (que
        es el nombre de la nota). Tiene fondo propio para leerse igual con
        el botón normal que pulsado, donde cambian los colores.
        """

        # El tooltip lleva también el archivo: con notas repetidas es la
        # forma de saber de qué sample se trata.
        tip = f"{button.text()}  ·  {item['name']}"

        if letter is None:
            button.setToolTip(tip)
            return None

        button.setToolTip(f"{tip}  ·  tecla {letter.upper()}")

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

    # -----------------------------------------------------
    # REPRODUCCIÓN
    # -----------------------------------------------------

    def press_note(self, index):
        """
        Empieza la nota número `index` (de grave a agudo) desde el teclado.

        Hace lo mismo que pulsar su botón con el ratón y además lo hunde
        mientras la tecla siga pulsada.
        """

        if index in self._key_down:
            return

        self._key_down[index] = time.monotonic()

        self.buttons[index].setDown(True)

        self._start_note(index)

    def release_note(self, index):
        """
        Termina la nota `index` al levantar la tecla.

        El botón se queda hundido al menos KEY_FLASH_MS en total: un
        toque muy rápido, si no, se soltaría antes de que diera tiempo a
        verlo.
        """

        pressed_at = self._key_down.pop(index, None)

        if pressed_at is None:
            return

        elapsed_ms = (time.monotonic() - pressed_at) * 1000

        self._stop_note(index)

        button = self.buttons[index]

        QTimer.singleShot(
            max(0, int(self.KEY_FLASH_MS - elapsed_ms)),
            lambda: self._release_visual(index, button)
        )

    def release_all(self):
        """Suelta todas las notas que se estén manteniendo."""

        for index in set(self._held) | set(self._key_down):

            if index in self._key_down:
                self.release_note(index)

            else:
                self._stop_note(index)

    def _start_note(self, index):
        """Empieza una nota (con ratón o teclado) y recuerda su voz."""

        self._record_note_on(index)

        if index in self._held:
            return

        voice_id = self.play_sample(self.ordered_instrument[index])

        if voice_id is not None:
            self._held[index] = (voice_id, time.monotonic())

    def _stop_note(self, index):
        """Suelta la voz de una nota: en los sostenidos empieza a apagarse."""

        self._record_note_off(index)

        held = self._held.pop(index, None)

        if held is None:
            return

        try:
            self.audio_engine.release(held[0])

        except Exception as error:
            self.status.setText(f"Error de reproducción: {error}")

    def _release_visual(self, index, button):
        """
        Levanta el botón tras el toque corto.

        Si en ese tiempo la nota se volvió a pulsar no se toca, o se
        "levantaría" una pulsación nueva. Si la ventana se cierra durante
        esos milisegundos, o se cambia de instrumento, el botón ya no
        existe y Qt lanza RuntimeError al tocarlo; no hay nada que soltar.
        """

        if (
            index in self._key_down
            and index < len(self.buttons)
            and self.buttons[index] is button
        ):
            return

        try:
            button.setDown(False)
        except RuntimeError:
            pass

    # -----------------------------------------------------
    # TECLADO: SOLTAR TECLAS
    # -----------------------------------------------------

    # Qt avisa de que se ha PULSADO una letra con el atajo (QShortcut),
    # pero un atajo no tiene noción de "soltar". Para saber cuándo se
    # levanta la tecla se escuchan los eventos de teclado de toda la
    # aplicación mientras el pad está visible: no basta con
    # keyReleaseEvent, que solo llega al widget con el foco y aquí las
    # letras suenan con el foco en cualquier sitio de la ventana.

    def showEvent(self, event):
        super().showEvent(event)

        QApplication.instance().installEventFilter(self)

    def hideEvent(self, event):
        super().hideEvent(event)

        QApplication.instance().removeEventFilter(self)

        # Al cambiar de pestaña no llegará el "soltar" de lo que estuviera
        # pulsado: se suelta aquí para que no quede una nota colgada.
        self.release_all()

        # Tampoco se sigue grabando en otra pestaña: el metrónomo seguiría
        # sonando sin nadie tocando.
        self.stop_recording()

    def eventFilter(self, watched, event):
        kind = event.type()

        if kind == QEvent.Type.KeyRelease:

            # Las repeticiones automáticas del teclado no son soltar.
            if not event.isAutoRepeat():
                index = self._index_by_letter.get(self._letter_of(event))

                if index is not None:
                    self.release_note(index)

        elif kind in (
            QEvent.Type.ApplicationDeactivate,
            QEvent.Type.WindowDeactivate
        ):
            # Si se pierde el foco con una tecla pulsada, el "soltar" lo
            # recibirá otra ventana y esta se quedaría con la nota sonando.
            self.release_all()

        # Nunca se consume el evento: solo se observa.
        return False

    @staticmethod
    def _letter_of(event):
        """La letra (minúscula) de una tecla, o None si no es una letra."""

        key = event.key()

        if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            return chr(key).lower()

        return None

    # -----------------------------------------------------
    # GRABACIÓN
    # -----------------------------------------------------

    def _build_recording_bar(self, layout):
        # Estado de la grabación: "idle" (parado), "counting" (cuenta atrás
        # del metrónomo) o "recording".
        self._rec_state = "idle"
        self._rec_notes = []
        self._rec_open = {}
        self._rec_t0 = 0.0
        self.take = None

        self.metronome = Metronome(self.audio_engine, self)
        self.metronome.beat.connect(self._on_beat)

        bar = QHBoxLayout()

        self.rec_button = QPushButton("● GRABAR")
        self.rec_button.setToolTip(
            "Graba lo que toques. Con el metrónomo activado hay un compás "
            "de cuenta atrás antes de empezar."
        )

        self.metronome_check = QCheckBox("Metrónomo")
        self.metronome_check.setChecked(True)

        self.bpm_spin = QSpinBox()
        self.bpm_spin.setRange(30, 300)
        self.bpm_spin.setValue(108)
        self.bpm_spin.setSuffix(" BPM")

        self.send_button = QPushButton("→ PASAR AL PIANO ROLL")
        self.send_button.setEnabled(False)

        # Ninguno de estos controles debe quedarse con el foco del
        # teclado: con el foco en un botón, la barra espaciadora lo
        # pulsaría en mitad de una canción.
        for widget in (
            self.rec_button,
            self.metronome_check,
            self.bpm_spin,
            self.send_button
        ):
            widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        bar.addWidget(self.rec_button)
        bar.addWidget(self.metronome_check)
        bar.addWidget(self.bpm_spin)
        bar.addStretch(1)
        bar.addWidget(self.send_button)

        layout.addLayout(bar)

        self.rec_button.clicked.connect(self.toggle_recording)
        self.bpm_spin.valueChanged.connect(self.tempo_changed)
        self.send_button.clicked.connect(self._send_take)

    def set_bpm(self, bpm):
        """Pone el tempo sin avisar (lo usa quien lo cambia desde fuera)."""

        self.bpm_spin.blockSignals(True)
        self.bpm_spin.setValue(bpm)
        self.bpm_spin.blockSignals(False)

    def toggle_recording(self):
        if self._rec_state == "idle":
            self.start_recording()

        else:
            self.stop_recording()

    def _set_recording_controls(self, recording):
        self.rec_button.setText("■ PARAR" if recording else "● GRABAR")

        for widget in (
            self.instrument_box, self.metronome_check, self.bpm_spin
        ):
            widget.setEnabled(not recording)

    def start_recording(self):
        self.take = None
        self.send_button.setEnabled(False)

        self._rec_notes = []
        self._rec_open = {}

        self._set_recording_controls(True)

        if self.metronome_check.isChecked():
            self._rec_state = "counting"

            # El primer pulso suena (y llega a _on_beat) dentro de start().
            self.metronome.start(self.bpm_spin.value(), COUNT_IN_BEATS)

        else:
            self._rec_state = "recording"
            self._rec_t0 = _now()
            self.status.setText("Grabando… toca; pulsa PARAR al terminar.")

    def _on_beat(self, number, deadline):
        if self._rec_state == "counting":

            if number < COUNT_IN_BEATS:
                self.status.setText(
                    f"Cuenta atrás: {COUNT_IN_BEATS - number}"
                )

            else:
                # El primer pulso tras la cuenta atrás es el inicio de la
                # grabación; se usa su hora exacta, no la de este aviso.
                self._rec_state = "recording"
                self._rec_t0 = deadline
                self.status.setText("Grabando… toca; pulsa PARAR al terminar.")

    def stop_recording(self):
        state = self._rec_state

        if state == "idle":
            return

        self.metronome.stop()

        end = _now() - self._rec_t0

        if state == "recording":
            # Las notas que siguen pulsadas terminan ahora.
            for note, start in self._rec_open.values():
                self._rec_notes.append(RecordedNote(note, start, end))

        self._rec_open = {}
        self._rec_state = "idle"

        self._set_recording_controls(False)

        notes = self._rec_notes
        self._rec_notes = []

        if state == "counting":
            self.status.setText("Grabación cancelada.")

        elif not notes:
            self.status.setText("No se grabó ninguna nota.")

        else:
            self.take = Take(
                notes,
                self.bpm_spin.value(),
                self.current_name,
                self.metronome_check.isChecked()
            )
            self.send_button.setEnabled(True)
            self.status.setText(
                f"Grabadas {len(notes)} notas. Pulsa «PASAR AL PIANO "
                f"ROLL» para editarlas, o graba otra vez."
            )

    def _note_name(self, index):
        """El nombre de la nota de un botón ("C4"), o None si no tiene."""

        item = self.ordered_instrument[index]

        if item["octave"] is None or item["note"] not in NOTE_ORDER:
            return None

        return f"{item['note']}{item['octave']}"

    def _record_note_on(self, index):
        if self._rec_state != "recording" or index in self._rec_open:
            return

        name = self._note_name(index)

        if name is not None:
            self._rec_open[index] = (name, _now() - self._rec_t0)

    def _record_note_off(self, index):
        opened = self._rec_open.pop(index, None)

        if opened is not None and self._rec_state == "recording":
            self._rec_notes.append(
                RecordedNote(opened[0], opened[1], _now() - self._rec_t0)
            )

    def _send_take(self):
        if self.take is not None:
            self.send_to_piano_roll.emit(self.take)

    def _config_for(self, name):
        """Comportamiento al soltar del instrumento `name` (con caché)."""

        if name not in self._configs:
            folder = self.library.get(name)

            self._configs[name] = (
                load_instrument_config(folder)
                if folder is not None
                else {"modo": "percusivo", "bucle": None, "liberacion": 0.12}
            )

        return self._configs[name]

    # -----------------------------------------------------
    # REPRODUCCIÓN
    # -----------------------------------------------------

    def play_sample(self, item):
        """
        Reproduce el sample asociado al botón.

        Devuelve el identificador de la voz en el motor (para soltarla
        después), o None si no se pudo reproducir.
        """

        config = self._config

        try:
            voice_id = self.audio_engine.trigger(
                item["sample"],
                mode=config["modo"],
                loop=config["bucle"],
                release_seconds=config["liberacion"]
            )

            self.status.setText(
                f"Reproduciendo: {note_label(item)}"
            )

            return voice_id

        except Exception as error:
            self.status.setText(
                f"Error de reproducción: {error}"
            )

            return None
