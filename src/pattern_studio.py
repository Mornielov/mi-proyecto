
import json
from pathlib import Path
from src.audio_exporter import export_song
from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QSpinBox, QTableWidget, QTableWidgetItem,
    QListWidget, QListWidgetItem, QFileDialog, QMessageBox,
    QFrame, QHeaderView, QAbstractItemView
)
from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtGui import QColor
from src.pattern import Pattern, Song, NoteEvent, create_small_orbits_song
from src.pattern_player import PatternPlayer
from src.app_info import APP_NAME
from src.paths import PROJECTS_DIR


class PatternStudio(QWidget):
    """Editor de patrones y arreglos."""

    pattern_changed = Signal(str)
    song_replaced = Signal()

    def __init__(self, audio_engine, sample_bank, parent=None):
        super().__init__(parent)

        self.audio_engine = audio_engine
        self.sample_bank = sample_bank
        self.song = create_small_orbits_song()

        # Pattern ya convierte los pasos antiguos en eventos al crearse;
        # aquí solo hace falta dejar la cuadrícula en sintonía con ellos.
        for pattern in self.song.patterns.values():
            self.sync_steps_from_events(pattern, refresh=False)

        self.player = PatternPlayer(audio_engine, sample_bank)
        self.current_pattern = "A"
        self.current_step = None
        self.project_dir = PROJECTS_DIR
        self.project_dir.mkdir(parents=True, exist_ok=True)

        self.note_order = sorted(
            sample_bank.keys(),
            key=self._note_sort_key
        )

        self._build_interface()
        self._connect_signals()
        self.refresh_grid()
        self.refresh_arrangement()
        self.player.position_changed.connect(self.update_playhead)
        self.player.finished.connect(self.on_playback_finished)

    @staticmethod
    def _note_sort_key(note):
        names = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
        letter = note[0]
        accidental = 0

        if len(note) > 1 and note[1] in ("b", "#"):
            accidental = -1 if note[1] == "b" else 1
            octave = int(note[2:])
        else:
            octave = int(note[1:])

        return octave * 12 + names.get(letter, 0) + accidental

    def _build_interface(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("PATTERN STUDIO")
        title.setObjectName("header")
        header.addWidget(title)
        header.addStretch()

        header.addWidget(QLabel("BPM"))
        self.bpm_spin = QSpinBox()
        self.bpm_spin.setRange(30, 300)
        self.bpm_spin.setValue(self.song.bpm)
        header.addWidget(self.bpm_spin)
        root.addLayout(header)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("PATRÓN"))

        self.pattern_selector = QComboBox()
        self.pattern_selector.addItems(sorted(self.song.patterns))
        controls.addWidget(self.pattern_selector)

        self.new_pattern_button = QPushButton("＋ NUEVO")
        controls.addWidget(self.new_pattern_button)
        controls.addStretch()

        self.play_button = QPushButton("▶ PLAY")
        self.pause_button = QPushButton("Ⅱ PAUSE")
        self.stop_button = QPushButton("■ STOP")

        controls.addWidget(self.play_button)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.stop_button)
        root.addLayout(controls)

        self.grid = QTableWidget()
        self.grid.setRowCount(len(self.note_order))
        self.grid.setColumnCount(self.song.steps_per_bar)
        self.grid.setHorizontalHeaderLabels(
            [str(i + 1) for i in range(self.song.steps_per_bar)]
        )
        self.grid.setVerticalHeaderLabels(self.note_order)

        self.grid.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.grid.verticalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.grid.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection
        )
        self.grid.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.grid.setMinimumHeight(300)
        root.addWidget(self.grid, 1)

        self.status_label = QLabel(
            "Selecciona celdas para activar o desactivar notas."
        )
        self.status_label.setObjectName("section_title")
        root.addWidget(self.status_label)

        arrangement_frame = QFrame()
        arrangement_frame.setObjectName("panel")
        arrangement_layout = QVBoxLayout(arrangement_frame)

        arrangement_header = QHBoxLayout()
        arrangement_header.addWidget(QLabel("ARRANGEMENT"))
        arrangement_header.addStretch()

        self.add_arrangement_button = QPushButton("＋ AÑADIR")
        self.remove_arrangement_button = QPushButton("－ QUITAR")
        self.move_up_button = QPushButton("↑")
        self.move_down_button = QPushButton("↓")

        arrangement_header.addWidget(self.add_arrangement_button)
        arrangement_header.addWidget(self.remove_arrangement_button)
        arrangement_header.addWidget(self.move_up_button)
        arrangement_header.addWidget(self.move_down_button)
        arrangement_layout.addLayout(arrangement_header)

        self.arrangement_list = QListWidget()
        self.arrangement_list.setMaximumHeight(115)
        arrangement_layout.addWidget(self.arrangement_list)
        root.addWidget(arrangement_frame)

        file_controls = QHBoxLayout()

        self.save_button = QPushButton("💾 GUARDAR PROYECTO")
        self.load_button = QPushButton("📂 CARGAR PROYECTO")
        self.export_button = QPushButton("♫ EXPORT WAV")

        file_controls.addWidget(self.save_button)
        file_controls.addWidget(self.load_button)
        file_controls.addWidget(self.export_button)

        file_controls.addStretch()

        root.addLayout(file_controls)

    def _connect_signals(self):
        self.pattern_selector.currentTextChanged.connect(self.select_pattern)
        self.grid.cellClicked.connect(self.edit_step)
        self.bpm_spin.valueChanged.connect(self.change_bpm)
        self.new_pattern_button.clicked.connect(self.create_pattern)
        self.play_button.clicked.connect(self.play_song)
        self.pause_button.clicked.connect(self.pause_song)
        self.stop_button.clicked.connect(self.stop_song)
        self.add_arrangement_button.clicked.connect(self.add_arrangement_item)
        self.remove_arrangement_button.clicked.connect(self.remove_arrangement_item)
        self.move_up_button.clicked.connect(
            lambda: self.move_arrangement_item(-1)
        )
        self.move_down_button.clicked.connect(
            lambda: self.move_arrangement_item(1)
        )
        self.save_button.clicked.connect(self.save_project)
        self.load_button.clicked.connect(self.load_project)
        self.export_button.clicked.connect(self.export_wav)
    # ---------------------------------------------------------
    # SINCRONIZACIÓN PIANO ROLL <-> PATTERN STUDIO
    # ---------------------------------------------------------
    def export_wav(self):
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        output_path, _ = QFileDialog.getSaveFileName(
            self,
            "Exportar canción",
            str(self.project_dir / f"{self.song.title}.wav"),
            "Archivos WAV (*.wav)"
        )

        if not output_path:
            return

        try:
            export_song(
                self.song,
                self.sample_bank,
                output_path,
                volume=self.audio_engine.volume
            )

            QMessageBox.information(
                self,
                "Exportación completada",
                f"Canción exportada correctamente:\n{output_path}"
            )

        except Exception as error:

            QMessageBox.critical(
                self,
                "Error al exportar",
                f"No se pudo exportar la canción:\n{error}"
            )
    def sync_steps_from_events(self, pattern=None, refresh=True):
        """
        Actualiza la cuadrícula antigua a partir de los eventos.

        Cada paso de Pattern Studio representa dos unidades
        del Piano Roll.
        """
        if pattern is None:
            pattern = self.song.patterns[self.current_pattern]

        pattern.steps = [[] for _ in pattern.steps]

        for event in pattern.events:
            event_start = event.start
            event_end = event.start + event.duration

            for step_index in range(len(pattern.steps)):
                step_start = step_index * 2
                step_end = step_start + 2

                # ¿El evento ocupa alguna parte de este paso?
                overlaps = (
                    event_start < step_end
                    and event_end > step_start
                )

                if overlaps and event.note not in pattern.steps[step_index]:
                    pattern.steps[step_index].append(event.note)

        if refresh and pattern.name == self.current_pattern:
            self.refresh_grid()

    def on_piano_roll_events_changed(self, pattern):
        """Recibe los cambios realizados desde Piano Roll."""
        if pattern.name not in self.song.patterns:
            return

        if self.song.patterns[pattern.name] is not pattern:
            return

        self.sync_steps_from_events(pattern)

        self.status_label.setText(
            f"{pattern.name} · Eventos del Piano Roll sincronizados."
        )

    def _toggle_step_event(self, pattern, note, column):
        """
        Activa o desactiva una nota en un paso de dos unidades.

        Si hay eventos que atraviesan el paso, conserva sus partes
        exteriores y elimina solamente el fragmento correspondiente.
        """
        target_start = column * 2
        target_end = target_start + 2

        overlapping_events = []
        remaining_events = []

        for event in pattern.events:
            event_start = event.start
            event_end = event.start + event.duration

            overlaps = (
                event.note == note
                and event_start < target_end
                and event_end > target_start
            )

            if not overlaps:
                remaining_events.append(event)
                continue

            overlapping_events.append(event)

            # Conserva la parte anterior al paso seleccionado.
            if event_start < target_start:
                remaining_events.append(
                    NoteEvent(
                        event.note,
                        event_start,
                        target_start - event_start,
                        event.velocity
                    )
                )

            # Conserva la parte posterior al paso seleccionado.
            if event_end > target_end:
                remaining_events.append(
                    NoteEvent(
                        event.note,
                        target_end,
                        event_end - target_end,
                        event.velocity
                    )
                )

        if not overlapping_events:
            remaining_events.append(
                NoteEvent(note, target_start, 2, 1.0)
            )

        remaining_events.sort(
            key=lambda event: (event.start, event.note)
        )
        pattern.events = remaining_events

    # ---------------------------------------------------------
    # GRID Y PATRONES
    # ---------------------------------------------------------

    def refresh_grid(self):
        pattern = self.song.patterns[self.current_pattern]

        self.grid.clearContents()
        self.grid.setRowCount(len(self.note_order))
        self.grid.setColumnCount(len(pattern.steps))

        self.grid.setHorizontalHeaderLabels(
            [str(i + 1) for i in range(len(pattern.steps))]
        )
        self.grid.setVerticalHeaderLabels(self.note_order)

        for row, note in enumerate(self.note_order):
            for col, notes in enumerate(pattern.steps):
                item = QTableWidgetItem(
                    "●" if note in notes else ""
                )

                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setData(Qt.ItemDataRole.UserRole, note)

                # Colores de las celdas.
                if col == self.current_step:
                    item.setBackground(QColor("#302210"))
                    item.setForeground(QColor("#d49a4e"))
                    item.setData(
                        Qt.ItemDataRole.BackgroundRole,
                        QColor("#302210")
                    )
                    item.setData(
                        Qt.ItemDataRole.ForegroundRole,
                        QColor("#d49a4e")
                    )
                elif note in notes:
                    item.setBackground(QColor("#286b55"))
                    item.setForeground(QColor("#dce9e2"))
                else:
                    background = (
                        "#14251e" if row % 2 == 0 else "#192c24"
                    )
                    item.setBackground(QColor(background))
                    item.setForeground(QColor("#dce9e2"))

                self.grid.setItem(row, col, item)

                if col == self.current_step:
                    self.grid.setItemDelegateForRow(
                        row,
                        self.grid.itemDelegate()
                    )

    def edit_step(self, row, column):
        if row >= len(self.note_order):
            return

        note = self.note_order[row]
        pattern = self.song.patterns[self.current_pattern]

        if column >= len(pattern.steps):
            return

        self._toggle_step_event(pattern, note, column)
        self.sync_steps_from_events(pattern)

        self.status_label.setText(
            f"{self.current_pattern} · Paso {column + 1} · {note}"
        )

    def select_pattern(self, pattern_name):
        if pattern_name not in self.song.patterns:
            return

        self.current_pattern = pattern_name
        self.pattern_selector.setCurrentText(pattern_name)
        self.refresh_grid()
        self.pattern_changed.emit(pattern_name)

    def create_pattern(self):
        existing = set(self.song.patterns)

        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            if letter not in existing:
                name = letter
                break
        else:
            QMessageBox.warning(
                self,
                "Límite",
                "No quedan nombres de patrón disponibles."
            )
            return

        step_count = len(next(iter(self.song.patterns.values())).steps)

        self.song.patterns[name] = Pattern(
            name=name,
            steps=[[] for _ in range(step_count)]
        )

        self.pattern_selector.addItem(name)
        self.pattern_selector.setCurrentText(name)
        self.status_label.setText(f"Patrón {name} creado.")

    def change_bpm(self, value):
        self.song.bpm = value

    # ---------------------------------------------------------
    # ARRANGEMENT
    # ---------------------------------------------------------

    def refresh_arrangement(self):
        self.arrangement_list.clear()

        for index, name in enumerate(self.song.arrangement, start=1):
            self.arrangement_list.addItem(f"{index:02d}  ·  {name}")

    def add_arrangement_item(self):
        self.song.arrangement.append(self.current_pattern)
        self.refresh_arrangement()
        self.arrangement_list.setCurrentRow(
            len(self.song.arrangement) - 1
        )

    def remove_arrangement_item(self):
        row = self.arrangement_list.currentRow()

        if row < 0 or len(self.song.arrangement) <= 1:
            return

        self.song.arrangement.pop(row)
        self.refresh_arrangement()
        self.arrangement_list.setCurrentRow(
            min(row, len(self.song.arrangement) - 1)
        )

    def move_arrangement_item(self, direction):
        row = self.arrangement_list.currentRow()
        target = row + direction

        if (
            row < 0
            or target < 0
            or target >= len(self.song.arrangement)
        ):
            return

        self.song.arrangement[row], self.song.arrangement[target] = (
            self.song.arrangement[target],
            self.song.arrangement[row]
        )

        self.refresh_arrangement()
        self.arrangement_list.setCurrentRow(target)

    # ---------------------------------------------------------
    # REPRODUCCIÓN
    # ---------------------------------------------------------

    def play_song(self):
        self.song.bpm = self.bpm_spin.value()

        try:
            self.player.start(self.song, loop=False)
        except Exception as error:
            QMessageBox.critical(
                self,
                "Error de reproducción",
                str(error)
            )

    def pause_song(self):
        if self.player.paused:
            self.player.resume()
        else:
            self.player.pause()

    def stop_song(self):
        self.player.stop()
        self.current_step = None
        self.refresh_grid()

    def update_playhead(self, arrangement_index, step_index, pattern_name):
        self.current_pattern = pattern_name

        blocker = QSignalBlocker(self.pattern_selector)
        self.pattern_selector.setCurrentText(pattern_name)
        del blocker

        self.current_step = step_index
        print(
            f"[PATTERN STUDIO] Patrón: {pattern_name} | "
            f"Paso actual: {step_index}"
        )


        self.refresh_grid()
        self.pattern_changed.emit(pattern_name)

    def on_playback_finished(self):
        self.current_step = None
        self.refresh_grid()
        self.status_label.setText("Reproducción finalizada.")

    # ---------------------------------------------------------
    # GUARDAR Y CARGAR PROYECTOS
    # ---------------------------------------------------------

    def save_project(self):
        self.song.bpm = self.bpm_spin.value()

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar proyecto",
            str(self.project_dir / "proyecto.json"),
            f"Proyecto {APP_NAME} (*.json)"
        )

        if not file_path:
            return

        data = {
            "version": 2,
            "title": self.song.title,
            "bpm": self.song.bpm,
            "steps_per_beat": self.song.steps_per_beat,
            "arrangement": self.song.arrangement,
            "patterns": {
                name: {
                    "steps": pattern.steps,
                    "events": [
                        {
                            "note": event.note,
                            "start": event.start,
                            "duration": event.duration,
                            "velocity": event.velocity
                        }
                        for event in pattern.events
                    ]
                }
                for name, pattern in self.song.patterns.items()
            }
        }

        try:
            Path(file_path).write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            self.status_label.setText(
                f"Proyecto guardado: {Path(file_path).name}"
            )
        except Exception as error:
            QMessageBox.critical(
                self,
                "Error al guardar",
                str(error)
            )

    def load_project(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Cargar proyecto",
            str(self.project_dir),
            f"Proyecto {APP_NAME} (*.json)"
        )

        if not file_path:
            return

        try:
            data = json.loads(
                Path(file_path).read_text(encoding="utf-8")
            )
            new_song = self.build_song_from_data(data)

            self.player.stop()
            self.song = new_song
            self.current_pattern = next(iter(self.song.patterns))

            blocker = QSignalBlocker(self.pattern_selector)
            self.pattern_selector.clear()
            self.pattern_selector.addItems(
                sorted(self.song.patterns)
            )
            self.pattern_selector.setCurrentText(
                self.current_pattern
            )
            del blocker

            self.bpm_spin.setValue(self.song.bpm)
            self.refresh_grid()
            self.refresh_arrangement()
            self.song_replaced.emit()

            self.status_label.setText(
                f"Proyecto cargado: {Path(file_path).name}"
            )

        except Exception as error:
            QMessageBox.critical(
                self,
                "Error al cargar",
                str(error)
            )

    def build_song_from_data(self, data):
        if not isinstance(data, dict):
            raise ValueError(
                "El archivo no contiene un proyecto válido."
            )

        version = data.get("version")

        if version not in (1, 2):
            raise ValueError(
                "Versión de proyecto no compatible."
            )

        bpm = data.get("bpm")

        if (
            isinstance(bpm, bool)
            or not isinstance(bpm, int)
            or not 30 <= bpm <= 300
        ):
            raise ValueError(
                "El BPM del proyecto no es válido."
            )

        steps_per_beat = data.get("steps_per_beat", 2)

        if (
            isinstance(steps_per_beat, bool)
            or not isinstance(steps_per_beat, int)
            or steps_per_beat <= 0
        ):
            raise ValueError(
                "La división del pulso no es válida."
            )

        raw_patterns = data.get("patterns")

        if not isinstance(raw_patterns, dict) or not raw_patterns:
            raise ValueError(
                "El proyecto no contiene patrones."
            )

        patterns = {}

        for name, pattern_data in raw_patterns.items():
            if not isinstance(name, str) or not name:
                raise ValueError(
                    "Hay un nombre de patrón no válido."
                )

            if not isinstance(pattern_data, dict):
                raise ValueError(
                    f"El patrón {name} no es válido."
                )

            raw_steps = pattern_data.get("steps")

            if not isinstance(raw_steps, list) or not raw_steps:
                raise ValueError(
                    f"El patrón {name} no contiene pasos."
                )

            clean_steps = []

            for step in raw_steps:
                if not isinstance(step, list):
                    raise ValueError(
                        f"Hay un paso no válido en el patrón {name}."
                    )

                clean_step = []

                for note in step:
                    if (
                        not isinstance(note, str)
                        or note not in self.sample_bank
                    ):
                        raise ValueError(
                            f"Nota no disponible en el banco de samples: {note}"
                        )

                    if note not in clean_step:
                        clean_step.append(note)

                clean_steps.append(clean_step)

            events = []

            if version == 1:
                for step_index, step_notes in enumerate(clean_steps):
                    for note in step_notes:
                        events.append(
                            NoteEvent(note, step_index * 2, 2, 1.0)
                        )

            else:
                raw_events = pattern_data.get("events", [])

                if not isinstance(raw_events, list):
                    raise ValueError(
                        f"Los eventos del patrón {name} no son válidos."
                    )

                max_units = len(clean_steps) * 2

                for raw_event in raw_events:
                    if not isinstance(raw_event, dict):
                        raise ValueError(
                            "Se encontró un evento no válido."
                        )

                    note = raw_event.get("note")
                    start = raw_event.get("start")
                    duration = raw_event.get("duration")
                    velocity = raw_event.get("velocity", 1.0)

                    if (
                        not isinstance(note, str)
                        or note not in self.sample_bank
                    ):
                        raise ValueError(f"Nota no disponible: {note}")

                    if (
                        isinstance(start, bool)
                        or not isinstance(start, int)
                        or not 0 <= start < max_units
                    ):
                        raise ValueError(
                            "El inicio de una nota no es válido."
                        )

                    if (
                        isinstance(duration, bool)
                        or not isinstance(duration, int)
                        or duration <= 0
                    ):
                        raise ValueError(
                            "La duración de una nota no es válida."
                        )

                    if start + duration > max_units:
                        raise ValueError(
                            "Una nota excede el final del patrón."
                        )

                    if (
                        isinstance(velocity, bool)
                        or not isinstance(velocity, (int, float))
                        or not 0.0 <= velocity <= 1.0
                    ):
                        raise ValueError(
                            "La velocidad de una nota no es válida."
                        )

                    events.append(
                        NoteEvent(
                            note,
                            start,
                            duration,
                            float(velocity)
                        )
                    )

            # En versión 2, los eventos son la fuente principal y los pasos
            # se calculan a partir de ellos (más abajo). Se crean vacíos
            # para que Pattern no los convierta de nuevo en eventos.
            pattern = Pattern(
                name=name,
                steps=(
                    [[] for _ in clean_steps]
                    if version == 2
                    else clean_steps
                ),
                events=events
            )

            if version == 2:
                for event in events:
                    event_end = event.start + event.duration

                    for step_index in range(len(pattern.steps)):
                        step_start = step_index * 2
                        step_end = step_start + 2

                        if (
                            event.start < step_end
                            and event_end > step_start
                            and event.note not in pattern.steps[step_index]
                        ):
                            pattern.steps[step_index].append(event.note)

            patterns[name] = pattern

        arrangement = data.get("arrangement")

        if not isinstance(arrangement, list) or not arrangement:
            raise ValueError(
                "El arreglo de la canción está vacío."
            )

        if any(name not in patterns for name in arrangement):
            raise ValueError(
                "El arreglo hace referencia a un patrón inexistente."
            )

        title = data.get("title", "Proyecto sin título")

        if not isinstance(title, str) or not title.strip():
            title = "Proyecto sin título"

        return Song(
            title=title,
            bpm=bpm,
            patterns=patterns,
            arrangement=arrangement,
            steps_per_beat=steps_per_beat
        )
