
import logging
import os
import sys

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QListWidget,
    QFrame,
    QFileDialog,
    QMessageBox,
    QSlider,
    QTabWidget,
)
from PySide6.QtCore import Qt
from src.pattern_studio import PatternStudio
from src.sample_manager import (
    PROJECT_CHANNELS,
    PROJECT_SAMPLE_RATE,
    load_sample
)
from src.sample_processor import trim_sample
from src.waveform import WaveformWidget
from src.audio_engine import AudioEngine
from pathlib import Path
from src.instrument_banks import InstrumentBanks
from src.instrument_library import discover_instruments
from src.app_info import APP_NAME, APP_VERSION
from src.paths import PROJECT_ROOT, SAMPLES_DIR
from src.sample_pad import SamplePad
from src.piano_roll import PianoRoll
from src.sound_lab_theme import apply_sound_lab_theme

class SoundLab(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(1200, 750)

        # Biblioteca de samples.
        self.samples = []

        # Sample actualmente seleccionado.
        self.current_sample = None

        # Motor de reproducción.
        self.audio_engine = AudioEngine()

        self.create_interface()
        self.apply_style()

    def create_interface(self):

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        # Pestaña del editor.
        editor_tab = QWidget()
        self.tabs.addTab(editor_tab, "SAMPLE EDITOR")

        main_layout = QVBoxLayout(editor_tab)
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(12)

        # -------------------------------------------------
        # CABECERA
        # -------------------------------------------------

        header = QLabel(APP_NAME)
        header.setObjectName("header")

        main_layout.addWidget(header)

        content = QHBoxLayout()

        # -------------------------------------------------
        # BIBLIOTECA DE SAMPLES
        # -------------------------------------------------

        library_frame = QFrame()
        library_frame.setObjectName("panel")

        library_layout = QVBoxLayout(library_frame)

        library_title = QLabel("SAMPLE LIBRARY")
        library_title.setObjectName("section_title")

        self.import_button = QPushButton("＋ IMPORT SAMPLE")
        self.import_button.clicked.connect(
            self.import_sample
        )

        self.sample_list = QListWidget()

        # Cuando seleccionamos un sample de la lista,
        # actualizamos el visualizador.
        self.sample_list.currentRowChanged.connect(
            self.select_sample
        )

        library_layout.addWidget(library_title)
        library_layout.addWidget(self.import_button)
        library_layout.addWidget(self.sample_list)

        content.addWidget(library_frame, 1)

        # -------------------------------------------------
        # VISUALIZADOR DE ONDA
        # -------------------------------------------------

        waveform_frame = QFrame()
        waveform_frame.setObjectName("panel")

        waveform_layout = QVBoxLayout(waveform_frame)

        waveform_title = QLabel("WAVEFORM VIEWER")
        waveform_title.setObjectName("section_title")

        self.waveform = WaveformWidget()

        waveform_layout.addWidget(waveform_title)
        waveform_layout.addWidget(self.waveform, 1)

        content.addWidget(waveform_frame, 3)

        main_layout.addLayout(content, 1)

        # -------------------------------------------------
        # INFORMACIÓN DEL SAMPLE
        # -------------------------------------------------

        self.info_label = QLabel(
            "No hay ningún sample cargado."
        )

        self.info_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        main_layout.addWidget(self.info_label)

        # Información de la selección.
        self.selection_info_label = QLabel(
            "Selección: --"
        )

        self.selection_info_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        main_layout.addWidget(
            self.selection_info_label
        )

        # Actualizamos esta información cuando
        # el usuario mueve la región seleccionada.
        self.waveform.selection_region.sigRegionChanged.connect(
            self.update_selection_info
        )

        # -------------------------------------------------
        # CONTROLES DE REPRODUCCIÓN
        # -------------------------------------------------

        player_frame = QFrame()
        player_frame.setObjectName("panel")

        player_layout = QVBoxLayout(player_frame)

        buttons_layout = QHBoxLayout()

        self.play_button = QPushButton("▶ PLAY")
        self.pause_button = QPushButton("Ⅱ PAUSE")
        self.stop_button = QPushButton("■ STOP")

        self.play_selection_button = QPushButton(
            "▶ PLAY SELECTION"
        )

        self.create_sample_button = QPushButton(
            "＋ CREATE SAMPLE"
        )

        self.play_button.clicked.connect(
            self.play_audio
        )

        self.pause_button.clicked.connect(
            self.pause_audio
        )

        self.stop_button.clicked.connect(
            self.stop_audio
        )

        self.play_selection_button.clicked.connect(
            self.play_selection
        )

        self.create_sample_button.clicked.connect(
            self.create_sample
        )

        buttons_layout.addWidget(self.play_button)
        buttons_layout.addWidget(self.pause_button)
        buttons_layout.addWidget(self.stop_button)
        buttons_layout.addWidget(self.play_selection_button)
        buttons_layout.addWidget(self.create_sample_button)

        player_layout.addLayout(buttons_layout)

        # -------------------------------------------------
        # CONTROL DE VOLUMEN
        # -------------------------------------------------

        volume_layout = QHBoxLayout()

        volume_title = QLabel("MASTER VOLUME")
        volume_title.setObjectName("section_title")

        self.volume_slider = QSlider(
            Qt.Orientation.Horizontal
        )

        self.volume_slider.setMinimum(0)
        self.volume_slider.setMaximum(100)
        self.volume_slider.setValue(100)

        self.volume_label = QLabel("100%")
        self.volume_label.setMinimumWidth(45)

        self.volume_label.setAlignment(
            Qt.AlignmentFlag.AlignRight |
            Qt.AlignmentFlag.AlignVCenter
        )

        self.volume_slider.valueChanged.connect(
            self.change_volume
        )

        volume_layout.addWidget(volume_title)
        volume_layout.addWidget(self.volume_slider, 1)
        volume_layout.addWidget(self.volume_label)

        player_layout.addLayout(volume_layout)

        main_layout.addWidget(player_frame)

        # -------------------------------------------------
        # INSTRUMENTOS
        # -------------------------------------------------
        # Instrumentos disponibles (uno por carpeta de samples). Se cargan
        # cuando hacen falta: el del pad al arrancar y los demás al
        # elegirlos en el pad o en una pista. Pad y pistas comparten la
        # misma carga, así que cada instrumento se analiza una sola vez.
        library = discover_instruments(SAMPLES_DIR)

        self.banks = InstrumentBanks(library)

        default_name = self.banks.default_name

        instrument = (
            self.banks.catalog(default_name)
            if default_name is not None
            else []
        )

        self.sample_pad = SamplePad(
            instrument,
            self.audio_engine,
            library=library,
            current_name=default_name,
            loader=self.banks.catalog
        )

        # La pestaña no lleva el nombre de un instrumento concreto porque
        # contiene todos los que haya en samples/ (se elige dentro).
        self.tabs.addTab(
            self.sample_pad,
            "INSTRUMENTOS"
        )

        # -------------------------------------------------
        # PATTERN STUDIO
        # -------------------------------------------------

        self.pattern_studio = PatternStudio(
            self.audio_engine,
            self.banks
        )

        self.tabs.addTab(
            self.pattern_studio,
            "PATTERN STUDIO"
        )
        # -------------------------------------------------
        # PIANO ROLL
        # -------------------------------------------------

        self.piano_roll = PianoRoll(
            self.pattern_studio
        )

        self.tabs.addTab(
            self.piano_roll,
            "PIANO ROLL"
        )

        # -------------------------------------------------
        # GRABACIÓN: pad -> Piano Roll
        # -------------------------------------------------
        # El tempo del metrónomo del pad y el de la canción es el mismo.
        self.sample_pad.set_bpm(self.pattern_studio.bpm_spin.value())
        self.sample_pad.tempo_changed.connect(
            self.pattern_studio.bpm_spin.setValue
        )
        self.pattern_studio.bpm_spin.valueChanged.connect(
            self.sample_pad.set_bpm
        )
        self.sample_pad.send_to_piano_roll.connect(self.import_take)

    def import_take(self, take):
        """Lleva la grabación del pad al Piano Roll y lo muestra."""

        ok, message = self.pattern_studio.import_take(take)

        self.sample_pad.status.setText(message)

        if ok:
            # Una grabación ya pasada no se vuelve a pasar sin querer.
            self.sample_pad.send_button.setEnabled(False)
            self.tabs.setCurrentWidget(self.piano_roll)

    # -----------------------------------------------------
    # IMPORTAR SAMPLE
    # -----------------------------------------------------

    def import_sample(self):

        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar archivo de audio",
            "",
            "Archivos de audio (*.wav *.flac *.ogg *.aiff *.aif);;"
            "Todos los archivos (*.*)"
        )

        if not file_path:
            return

        try:

            self.audio_engine.stop()

            # Se lleva al formato interno para que encaje con el motor
            # y con el resto de samples, tenga el formato que tenga.
            sample = load_sample(
                file_path,
                PROJECT_SAMPLE_RATE,
                PROJECT_CHANNELS
            )

            # Añadimos el sample a nuestra biblioteca.
            self.samples.append(sample)

            self.sample_list.addItem(sample.name)

            # Seleccionamos el nuevo elemento.
            self.sample_list.setCurrentRow(
                len(self.samples) - 1
            )

        except Exception as error:

            QMessageBox.critical(
                self,
                "Error al importar audio",
                f"No se pudo importar el archivo:\n\n{error}"
            )

    # -----------------------------------------------------
    # SELECCIONAR SAMPLE DE LA BIBLIOTECA
    # -----------------------------------------------------

    def select_sample(self, row):

        if row < 0 or row >= len(self.samples):
            return

        self.audio_engine.stop()

        self.current_sample = self.samples[row]

        # Actualizamos el visualizador.
        self.waveform.set_sample(
            self.current_sample
        )

        self.update_sample_info()
        self.update_selection_info()

    # -----------------------------------------------------
    # INFORMACIÓN DEL SAMPLE
    # -----------------------------------------------------

    def update_sample_info(self):

        if self.current_sample is None:
            return

        sample = self.current_sample

        self.info_label.setText(
            f"Duración: {sample.duration:.2f} s   |   "
            f"Frecuencia: {sample.sample_rate} Hz   |   "
            f"Canales: {sample.channels}"
        )

    # -----------------------------------------------------
    # INFORMACIÓN DE LA SELECCIÓN
    # -----------------------------------------------------

    def update_selection_info(self):

        if self.current_sample is None:
            self.selection_info_label.setText(
                "Selección: --"
            )
            return

        start, end = self.waveform.get_selection()

        duration = end - start

        self.selection_info_label.setText(
            f"Selección: {start:.2f} s → {end:.2f} s   |   "
            f"Duración: {duration:.2f} s"
        )

    # -----------------------------------------------------
    # REPRODUCIR SELECCIÓN
    # -----------------------------------------------------

    def play_selection(self):

        if self.current_sample is None:

            QMessageBox.information(
                self,
                "Sin audio",
                "Primero debes importar un sample."
            )

            return

        try:

            start, end = self.waveform.get_selection()

            # Creamos un fragmento temporal.
            selected_sample = trim_sample(
                self.current_sample,
                start,
                end
            )

            # Lo reproducimos sin añadirlo
            # permanentemente a la biblioteca.
            self.audio_engine.play(
                selected_sample
            )

        except Exception as error:

            QMessageBox.critical(
                self,
                "Error de reproducción",
                str(error)
            )

    # -----------------------------------------------------
    # CREAR NUEVO SAMPLE
    # -----------------------------------------------------

    def create_sample(self):

        if self.current_sample is None:

            QMessageBox.information(
                self,
                "Sin audio",
                "Primero debes importar un sample."
            )

            return

        try:

            start, end = self.waveform.get_selection()

            # Creamos un nuevo objeto independiente.
            new_sample = trim_sample(
                self.current_sample,
                start,
                end
            )

            # Lo añadimos a la biblioteca.
            self.samples.append(new_sample)

            self.sample_list.addItem(
                new_sample.name
            )

            # Seleccionamos el nuevo sample.
            self.sample_list.setCurrentRow(
                len(self.samples) - 1
            )

        except Exception as error:

            QMessageBox.critical(
                self,
                "Error al crear sample",
                str(error)
            )

    # -----------------------------------------------------
    # CONTROL DE VOLUMEN
    # -----------------------------------------------------

    def change_volume(self, value):

        volume = value / 100.0

        self.audio_engine.set_volume(volume)

        self.volume_label.setText(
            f"{value}%"
        )

    # -----------------------------------------------------
    # REPRODUCIR SAMPLE COMPLETO
    # -----------------------------------------------------

    def play_audio(self):

        if self.current_sample is None:

            QMessageBox.information(
                self,
                "Sin audio",
                "Primero debes importar un sample."
            )

            return

        try:

            if self.audio_engine.paused:

                self.audio_engine.resume()

            else:

                self.audio_engine.play(
                    self.current_sample
                )

        except Exception as error:

            QMessageBox.critical(
                self,
                "Error de reproducción",
                str(error)
            )

    # -----------------------------------------------------
    # PAUSA
    # -----------------------------------------------------

    def pause_audio(self):

        try:
            self.audio_engine.pause()

        except Exception as error:

            QMessageBox.critical(
                self,
                "Error de audio",
                str(error)
            )

    # -----------------------------------------------------
    # DETENER
    # -----------------------------------------------------

    def stop_audio(self):

        try:
            self.audio_engine.stop()

        except Exception as error:

            QMessageBox.critical(
                self,
                "Error de audio",
                str(error)
            )

    # -----------------------------------------------------
    # ESTILO VISUAL
    # -----------------------------------------------------

    def apply_style(self):
        apply_sound_lab_theme(self)
    # -----------------------------------------------------
    # CIERRE SEGURO
    # -----------------------------------------------------

    def closeEvent(self, event):

        self.audio_engine.stop()

        event.accept()


# ---------------------------------------------------------
# PUNTO DE ENTRADA
# ---------------------------------------------------------

def enable_audio_debug_log():
    """
    Escribe en audio_debug.log lo que hace el motor de audio, si se
    arranca con la variable de entorno MI_SOUND_LAB_DEBUG_AUDIO.

    Sirve para diagnosticar notas que no suenan sin tocar el código: el
    archivo recoge cada pulsación, cuándo arranca el stream, los avisos de
    PortAudio y cualquier error del hilo de audio. Sin la variable no se
    escribe nada.
    """

    if not os.environ.get("MI_SOUND_LAB_DEBUG_AUDIO"):
        return

    handler = logging.FileHandler(
        PROJECT_ROOT / "audio_debug.log",
        mode="w",
        encoding="utf-8"
    )

    handler.setFormatter(
        logging.Formatter("%(asctime)s.%(msecs)03d  %(message)s", "%H:%M:%S")
    )

    audio_log = logging.getLogger("mi_sound_lab.audio")
    audio_log.setLevel(logging.DEBUG)
    audio_log.addHandler(handler)


if __name__ == "__main__":

    enable_audio_debug_log()

    app = QApplication(sys.argv)

    window = SoundLab()
    window.show()

    sys.exit(app.exec())
