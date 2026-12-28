
import json
from pathlib import Path
from src.audio_exporter import export_song
from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QSpinBox, QTableWidget, QTableWidgetItem,
    QListWidget, QListWidgetItem, QFileDialog, QMessageBox,
    QFrame, QHeaderView, QAbstractItemView, QApplication
)
from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtGui import QColor
from src.pattern import (
    MAX_TRACKS, Pattern, Song, NoteEvent, Track, create_small_orbits_song
)
from src.instrument_banks import InstrumentBanks, note_to_midi
from src.instrument_library import RENAMED_INSTRUMENTS
from src.recorder import quantize, split_into_bars
from src.accompaniment import STYLES, generate_backing
from src.feel import SWING_MAX, SWING_MIN
from src.backing_dialog import BackingDialog
from src.pattern_player import PatternPlayer
from src.app_info import APP_NAME
from src.paths import PROJECTS_DIR


class PatternStudio(QWidget):
    """Editor de patrones y arreglos."""

    pattern_changed = Signal(str)
    song_replaced = Signal()

    # Cambió la pista activa, sus instrumentos o cuántas pistas hay.
    tracks_changed = Signal()

    def __init__(self, audio_engine, banks, parent=None):
        super().__init__(parent)

        self.audio_engine = audio_engine

        if not isinstance(banks, InstrumentBanks):
            banks = InstrumentBanks.from_samples(banks)

        self.banks = banks
        self.song = create_small_orbits_song()

        # Pista que se edita en la cuadrícula y en el Piano Roll.
        self.active_track = 0
        self.load_warnings = []

        # Pattern ya convierte los pasos antiguos en eventos al crearse;
        # aquí solo hace falta dejar la cuadrícula en sintonía con ellos.
        for pattern in self.song.patterns.values():
            self.sync_steps_from_events(pattern, refresh=False)

        self.player = PatternPlayer(audio_engine, banks)
        self.current_pattern = "A"
        self.current_step = None
        self.project_dir = PROJECTS_DIR
        self.project_dir.mkdir(parents=True, exist_ok=True)

        self.note_order = self.compute_note_order()

        self._build_interface()
        self._connect_signals()
        self.refresh_tracks()
        self.refresh_arrangement()
        self.player.position_changed.connect(self.update_playhead)
        self.player.finished.connect(self.on_playback_finished)

    # ---------------------------------------------------------
    # PISTAS
    # ---------------------------------------------------------

    def instrument_of(self, track_index):
        """Nombre del instrumento de una pista (nunca None)."""

        track = self.song.tracks[track_index]

        return self.banks.canonical(track.instrument)

    def compute_note_order(self):
        """
        Las filas de la cuadrícula y del Piano Roll, de grave a aguda: las
        notas de los instrumentos de todas las pistas y las de cualquier
        nota que ya esté escrita. Así una pista grave y otra aguda caben
        en la misma pantalla y ninguna nota queda oculta.
        """

        notes = set()

        for index in range(len(self.song.tracks)):
            notes.update(self.banks.notes(self.instrument_of(index)))

        for pattern in self.song.patterns.values():
            notes.update(event.note for event in pattern.events)

        return sorted(notes, key=note_to_midi)

    def playable_notes(self):
        """Las notas que el instrumento de la pista activa tiene."""

        return set(self.banks.notes(self.instrument_of(self.active_track)))

    def track_label(self, index):
        return (
            f"{index + 1} · {self.song.tracks[index].name}"
            f" ({self.instrument_of(index) or 'sin instrumento'})"
        )

    def refresh_tracks(self, rebuild_grid=True):
        """Pone al día los desplegables de pistas y las filas de notas."""

        # Cargar un instrumento por primera vez tarda un poco.
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        try:
            self.note_order = self.compute_note_order()

        finally:
            QApplication.restoreOverrideCursor()

        blocker = QSignalBlocker(self.track_selector)
        self.track_selector.clear()

        for index in range(len(self.song.tracks)):
            self.track_selector.addItem(self.track_label(index))

        self.track_selector.setCurrentIndex(self.active_track)
        del blocker

        blocker = QSignalBlocker(self.instrument_selector)
        self.instrument_selector.setCurrentText(
            self.instrument_of(self.active_track) or ""
        )
        del blocker

        self.remove_track_button.setEnabled(len(self.song.tracks) > 1)
        self.add_track_button.setEnabled(
            len(self.song.tracks) < MAX_TRACKS
        )

        if rebuild_grid:
            self.refresh_grid()

        self.tracks_changed.emit()

    def select_track(self, index):
        if not 0 <= index < len(self.song.tracks):
            return

        self.active_track = index
        self.refresh_tracks()

    def add_track(self):
        if len(self.song.tracks) >= MAX_TRACKS:
            return

        number = len(self.song.tracks) + 1

        self.song.tracks.append(
            Track(f"Pista {number}", self.banks.default_name)
        )
        self.active_track = len(self.song.tracks) - 1
        self.refresh_tracks()

        self.status_label.setText(
            f"Pista {number} creada. Elige su instrumento arriba."
        )

    def remove_track(self, ask=True):
        """
        Quita la pista activa y las notas que tenía. Las pistas de después
        suben un puesto, y con ellas sus notas.
        """

        if len(self.song.tracks) <= 1:
            return

        index = self.active_track

        count = sum(
            1
            for pattern in self.song.patterns.values()
            for event in pattern.events
            if event.track == index
        )

        if ask and count:
            answer = QMessageBox.question(
                self,
                "Quitar pista",
                f"La pista tiene {count} notas, que se borrarán. ¿Seguro?"
            )

            if answer != QMessageBox.StandardButton.Yes:
                return

        self.player.stop()

        for pattern in self.song.patterns.values():
            pattern.events = [
                event for event in pattern.events if event.track != index
            ]

            for event in pattern.events:
                if event.track > index:
                    event.track -= 1

            self.sync_steps_from_events(pattern, refresh=False)

        del self.song.tracks[index]

        self.active_track = min(index, len(self.song.tracks) - 1)
        self.refresh_tracks()
        self.song_replaced.emit()

    def import_take(self, take):
        """
        Pasa una grabación del pad a la canción: una pista nueva con el
        instrumento con el que se grabó y, al final del arreglo, un patrón
        nuevo por cada compás grabado. Devuelve (ok, mensaje).

        Va en pistas y patrones nuevos, sin tocar lo que ya había: grabar
        no puede estropear una canción. Si no cabe (sin pistas o sin
        nombres de patrón libres), no cambia nada y lo explica.
        """

        events = quantize(take)

        if not events:
            return False, "La grabación no tiene notas."

        units = self.song.steps_per_bar * 2
        bars = split_into_bars(events, units)

        free = [
            letter for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            if letter not in self.song.patterns
        ]

        if len(bars) > len(free):
            return False, (
                f"La grabación ocupa {len(bars)} compases y solo quedan "
                f"{len(free)} nombres de patrón libres."
            )

        if len(self.song.tracks) >= MAX_TRACKS:
            return False, (
                f"Ya hay {MAX_TRACKS} pistas; quita una para añadir "
                f"la grabación."
            )

        instrument = (
            take.instrument if take.instrument in self.banks.names()
            else self.banks.default_name
        )

        self.player.stop()

        track_index = len(self.song.tracks)
        recordings = sum(
            1 for track in self.song.tracks
            if track.name.startswith("Grabación")
        )

        self.song.tracks.append(
            Track(f"Grabación {recordings + 1}", instrument)
        )

        steps = self.song.steps_per_bar

        for name, bar in zip(free, bars):
            for event in bar:
                event.track = track_index

            pattern = Pattern(
                name=name, steps=[[] for _ in range(steps)], events=bar
            )
            self.sync_steps_from_events(pattern, refresh=False)

            self.song.patterns[name] = pattern
            self.song.arrangement.append(name)
            self.pattern_selector.addItem(name)

        self.active_track = track_index
        self.refresh_arrangement()
        self.refresh_tracks(rebuild_grid=False)
        self.select_pattern(free[0])

        return True, (
            f"Grabación pasada al Piano Roll: {len(events)} notas en "
            f"{len(bars)} compases (patrones {', '.join(free[:len(bars)])}), "
            f"pista {track_index + 1} · {instrument}."
        )

    # Instrumentos de las pistas de una base generada, en el orden de las
    # pistas de generate_backing (batería, bajo, acordes). Los dos primeros
    # los crea `python -m tools.generar_base`.
    BACKING_INSTRUMENTS = ("Batería", "Bajo", "Piano eléctrico")
    BACKING_TRACK_NAMES = ("Batería", "Bajo", "Acordes")

    def open_backing_dialog(self):
        dialog = BackingDialog(self.bpm_spin.value(), self)

        if dialog.exec() != BackingDialog.DialogCode.Accepted:
            return

        ok, message = self.generate_backing(**dialog.values())

        if not ok:
            QMessageBox.warning(self, "Generar base", message)

    def generate_backing(
        self, style, key, mode, bars, repeats, bpm, seed,
        swing=None, humanize=None
    ):
        """
        Añade a la canción una base generada: tres pistas nuevas (batería,
        bajo y acordes) y un patrón por compás, repetidos `repeats` veces
        al final del arreglo. Devuelve (ok, mensaje). Si no cabe, no
        cambia nada.
        """

        names = self.banks.names()

        for needed in self.BACKING_INSTRUMENTS[:2]:
            if needed not in names:
                return False, (
                    f"Falta el instrumento «{needed}». Créalo con "
                    f"`python -m tools.generar_base` y reinicia."
                )

        free = [
            letter for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
            if letter not in self.song.patterns
        ]

        if bars > len(free):
            return False, (
                f"La base necesita {bars} patrones y solo quedan "
                f"{len(free)} nombres libres."
            )

        if len(self.song.tracks) + 3 > MAX_TRACKS:
            return False, (
                f"La base necesita 3 pistas y no caben: el máximo es "
                f"{MAX_TRACKS}."
            )

        generated = generate_backing(style, key, mode, bars, seed)

        self.player.stop()

        first_track = len(self.song.tracks)

        for track_name, instrument in zip(
            self.BACKING_TRACK_NAMES, self.BACKING_INSTRUMENTS
        ):
            self.song.tracks.append(
                Track(
                    track_name,
                    instrument if instrument in names
                    else self.banks.default_name
                )
            )

        steps = self.song.steps_per_bar
        created = []

        for name, events in zip(free, generated):
            for event in events:
                event.track += first_track

            pattern = Pattern(
                name=name, steps=[[] for _ in range(steps)], events=events
            )
            self.sync_steps_from_events(pattern, refresh=False)

            self.song.patterns[name] = pattern
            self.pattern_selector.addItem(name)
            created.append(name)

        self.song.arrangement.extend(created * repeats)

        self.bpm_spin.setValue(bpm)

        # El swing y la humanización son de toda la canción. Sin pedirlos,
        # la base usa los que suelen llevar su estilo.
        self.swing_spin.setValue(
            STYLES[style].swing if swing is None else swing
        )
        self.humanize_spin.setValue(round(
            (STYLES[style].humanize if humanize is None else humanize) * 100
        ))

        self.active_track = first_track
        self.refresh_arrangement()
        self.refresh_tracks(rebuild_grid=False)
        self.select_pattern(created[0])

        message = (
            f"Base {STYLES[style].label} en {key} {mode}, {bpm} BPM, "
            f"swing {self.swing_spin.value()} %: "
            f"{bars} compases × {repeats} (patrones {', '.join(created)}), "
            f"pistas {first_track + 1}-{first_track + 3}."
        )

        self.status_label.setText(message)

        return True, message

    def change_track_instrument(self, name):
        if name not in self.banks.names():
            return

        track = self.song.tracks[self.active_track]
        previous = track.instrument
        track.instrument = name

        try:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

            try:
                self.banks.notes(name)

            finally:
                QApplication.restoreOverrideCursor()

        except Exception as error:
            # Un WAV ilegible no debe dejar la pista sin instrumento.
            track.instrument = previous
            self.refresh_tracks()
            self.status_label.setText(
                f"No se pudo cargar {name}: {error}"
            )
            return

        # Las notas que el nuevo instrumento no tiene siguen sonando, en
        # otra octava (ver InstrumentBanks.resolve_note); se avisa.
        missing = [
            event
            for pattern in self.song.patterns.values()
            for event in pattern.events
            if event.track == self.active_track
            and event.note not in self.banks.notes(name)
        ]

        self.refresh_tracks()

        if missing:
            silent = sum(
                1 for event in missing
                if self.banks.resolve_note(name, event.note) is None
            )

            text = (
                f"{len(missing)} notas están fuera del rango de {name} "
                f"y suenan en otra octava"
            )

            if silent:
                text += f" ({silent} no existen en ninguna y no sonarán)"

            self.status_label.setText(text + ".")

        else:
            self.status_label.setText(
                f"Pista {self.active_track + 1}: {name}."
            )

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

        header.addWidget(QLabel("SWING"))
        self.swing_spin = QSpinBox()
        self.swing_spin.setRange(SWING_MIN, SWING_MAX)
        self.swing_spin.setSuffix(" %")
        self.swing_spin.setValue(self.song.swing)
        self.swing_spin.setToolTip(
            "Retrasa las semicorcheas pares: 50 % recto, 67 % tresillo. "
            "El lofi y el boom bap suelen estar entre 54 y 62 %."
        )
        header.addWidget(self.swing_spin)

        header.addWidget(QLabel("HUMANIZAR"))
        self.humanize_spin = QSpinBox()
        self.humanize_spin.setRange(0, 100)
        self.humanize_spin.setSuffix(" %")
        self.humanize_spin.setValue(round(self.song.humanize * 100))
        self.humanize_spin.setToolTip(
            "Cada nota cae unos milisegundos tarde y suena un poco más "
            "suave, de forma distinta en cada compás. Las notas guardadas "
            "no cambian."
        )
        header.addWidget(self.humanize_spin)
        root.addLayout(header)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("PATRÓN"))

        self.pattern_selector = QComboBox()
        self.pattern_selector.addItems(sorted(self.song.patterns))
        controls.addWidget(self.pattern_selector)

        self.new_pattern_button = QPushButton("＋ NUEVO")
        controls.addWidget(self.new_pattern_button)

        self.backing_button = QPushButton("✦ GENERAR BASE")
        self.backing_button.setToolTip(
            "Crea batería, bajo y acordes para un estilo y una tonalidad"
        )
        controls.addWidget(self.backing_button)
        controls.addStretch()

        self.play_button = QPushButton("▶ PLAY")
        self.pause_button = QPushButton("Ⅱ PAUSE")
        self.stop_button = QPushButton("■ STOP")

        controls.addWidget(self.play_button)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.stop_button)
        root.addLayout(controls)

        tracks_bar = QHBoxLayout()
        tracks_bar.addWidget(QLabel("PISTA"))

        self.track_selector = QComboBox()
        self.track_selector.setMinimumWidth(240)
        tracks_bar.addWidget(self.track_selector)

        tracks_bar.addWidget(QLabel("INSTRUMENTO"))

        self.instrument_selector = QComboBox()
        self.instrument_selector.addItems(self.banks.names())
        tracks_bar.addWidget(self.instrument_selector)

        self.add_track_button = QPushButton("＋ PISTA")
        self.remove_track_button = QPushButton("－ PISTA")
        tracks_bar.addWidget(self.add_track_button)
        tracks_bar.addWidget(self.remove_track_button)
        tracks_bar.addStretch()
        root.addLayout(tracks_bar)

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
        self.track_selector.currentIndexChanged.connect(self.select_track)
        self.instrument_selector.textActivated.connect(
            self.change_track_instrument
        )
        self.add_track_button.clicked.connect(self.add_track)
        self.remove_track_button.clicked.connect(self.remove_track)
        self.grid.cellClicked.connect(self.edit_step)
        self.bpm_spin.valueChanged.connect(self.change_bpm)
        self.swing_spin.valueChanged.connect(self.change_swing)
        self.humanize_spin.valueChanged.connect(self.change_humanize)
        self.new_pattern_button.clicked.connect(self.create_pattern)
        self.backing_button.clicked.connect(self.open_backing_dialog)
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
                self.banks,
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

    def _toggle_step_event(self, pattern, note, column, track=None):
        """
        Activa o desactiva una nota de una pista en un paso de dos
        unidades (por defecto, la pista activa).

        Si hay eventos que atraviesan el paso, conserva sus partes
        exteriores y elimina solamente el fragmento correspondiente.
        """
        if track is None:
            track = self.active_track

        target_start = column * 2
        target_end = target_start + 2

        overlapping_events = []
        remaining_events = []

        for event in pattern.events:
            event_start = event.start
            event_end = event.start + event.duration

            overlaps = (
                event.note == note
                and event.track == track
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
                        event.velocity,
                        event.track,
                        event.lyric
                    )
                )

            # Conserva la parte posterior al paso seleccionado.
            if event_end > target_end:
                remaining_events.append(
                    NoteEvent(
                        event.note,
                        target_end,
                        event_end - target_end,
                        event.velocity,
                        event.track,
                        event.lyric
                    )
                )

        if not overlapping_events:
            remaining_events.append(
                NoteEvent(note, target_start, 2, 1.0, track)
            )

        remaining_events.sort(
            key=lambda event: (event.start, event.track, event.note)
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

        # Se marcan solo las notas de la pista activa; las notas que su
        # instrumento no tiene se ven más oscuras y no se pueden añadir.
        track_steps = self._track_steps(pattern)
        playable = self.playable_notes()

        for row, note in enumerate(self.note_order):
            for col, notes in enumerate(track_steps):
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
                    if note not in playable:
                        background = "#0c1511"
                    elif row % 2 == 0:
                        background = "#14251e"
                    else:
                        background = "#192c24"

                    item.setBackground(QColor(background))
                    item.setForeground(QColor("#dce9e2"))

                self.grid.setItem(row, col, item)

                if col == self.current_step:
                    self.grid.setItemDelegateForRow(
                        row,
                        self.grid.itemDelegate()
                    )

    def _track_steps(self, pattern):
        """Las notas de la pista activa en cada paso del patrón."""

        steps = [set() for _ in pattern.steps]

        for event in pattern.events:
            if event.track != self.active_track:
                continue

            for index in range(len(steps)):
                step_start = index * 2

                if (
                    event.start < step_start + 2
                    and event.start + event.duration > step_start
                ):
                    steps[index].add(event.note)

        return steps

    def edit_step(self, row, column):
        if row >= len(self.note_order):
            return

        note = self.note_order[row]
        pattern = self.song.patterns[self.current_pattern]

        if column >= len(pattern.steps):
            return

        already_there = note in self._track_steps(pattern)[column]

        if not already_there and note not in self.playable_notes():
            self.status_label.setText(
                f"{self.instrument_of(self.active_track)} no tiene la "
                f"nota {note}; elige otra fila."
            )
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

    def change_swing(self, value):
        self.song.swing = value

    def change_humanize(self, value):
        self.song.humanize = value / 100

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
            "version": 3,
            "title": self.song.title,
            "tracks": [
                {"name": track.name, "instrument": track.instrument}
                for track in self.song.tracks
            ],
            "bpm": self.song.bpm,
            "swing": self.song.swing,
            "humanize": self.song.humanize,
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
                            "velocity": event.velocity,
                            "track": event.track,
                            # Solo si la hay: los proyectos sin voz
                            # quedan igual que antes.
                            **(
                                {"lyric": event.lyric}
                                if event.lyric else {}
                            )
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
            self.active_track = 0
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
            self.swing_spin.setValue(self.song.swing)
            self.humanize_spin.setValue(round(self.song.humanize * 100))
            self.refresh_tracks()
            self.refresh_arrangement()
            self.song_replaced.emit()

            text = f"Proyecto cargado: {Path(file_path).name}"

            if self.load_warnings:
                text += " · " + " ".join(self.load_warnings)

            self.status_label.setText(text)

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

        # Avisos que no impiden cargar (se enseñan al terminar).
        self.load_warnings = []

        if version not in (1, 2, 3):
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

        tracks = self._tracks_from_data(data.get("tracks"))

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
                    self._check_note_name(note)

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
                    lyric = raw_event.get("lyric", "")

                    if not isinstance(lyric, str):
                        raise ValueError(
                            "La letra de una nota no es válida."
                        )

                    self._check_note_name(note)

                    track = raw_event.get("track", 0)

                    if (
                        isinstance(track, bool)
                        or not isinstance(track, int)
                        or not 0 <= track < len(tracks)
                    ):
                        raise ValueError(
                            "Una nota pertenece a una pista inexistente."
                        )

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
                            float(velocity),
                            track,
                            lyric
                        )
                    )

            # En versión 2, los eventos son la fuente principal y los pasos
            # se calculan a partir de ellos (más abajo). Se crean vacíos
            # para que Pattern no los convierta de nuevo en eventos.
            pattern = Pattern(
                name=name,
                steps=(
                    [[] for _ in clean_steps]
                    if version >= 2
                    else clean_steps
                ),
                events=events
            )

            if version >= 2:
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

        # Swing y humanización son opcionales: los proyectos anteriores a
        # estas opciones se cargan rectos y sin humanizar, como sonaban.
        swing = data.get("swing", 50)
        humanize = data.get("humanize", 0.0)

        if (
            isinstance(swing, bool)
            or not isinstance(swing, int)
            or not SWING_MIN <= swing <= SWING_MAX
        ):
            raise ValueError("El swing del proyecto no es válido.")

        if (
            isinstance(humanize, bool)
            or not isinstance(humanize, (int, float))
            or not 0 <= humanize <= 1
        ):
            raise ValueError("La humanización del proyecto no es válida.")

        return Song(
            title=title,
            bpm=bpm,
            patterns=patterns,
            arrangement=arrangement,
            steps_per_beat=steps_per_beat,
            tracks=tracks,
            swing=swing,
            humanize=float(humanize)
        )

    @staticmethod
    def _check_note_name(note):
        """Una nota guardada tiene que ser un nombre de nota válido."""

        try:
            note_to_midi(note)

        except ValueError:
            raise ValueError(f"Nota no válida: {note!r}") from None

    def _tracks_from_data(self, raw_tracks):
        """
        Las pistas de un proyecto. Los proyectos antiguos no tenían: se
        cargan con una sola pista y el instrumento predeterminado, que
        es con lo que sonaban. Un instrumento que ya no existe en la
        carpeta de samples se cambia por el predeterminado y se avisa.
        """

        if raw_tracks is None:
            return [Track("Pista 1")]

        if (
            not isinstance(raw_tracks, list)
            or not 1 <= len(raw_tracks) <= MAX_TRACKS
        ):
            raise ValueError("Las pistas del proyecto no son válidas.")

        tracks = []

        for number, raw in enumerate(raw_tracks, start=1):
            if not isinstance(raw, dict):
                raise ValueError("Hay una pista no válida.")

            name = raw.get("name")

            if not isinstance(name, str) or not name.strip():
                name = f"Pista {number}"

            instrument = raw.get("instrument")
            instrument = RENAMED_INSTRUMENTS.get(instrument, instrument)

            if instrument is not None and (
                not isinstance(instrument, str)
                or instrument not in self.banks.names()
            ):
                self.load_warnings.append(
                    f"El instrumento {instrument!r} de la pista {number} "
                    f"no está en esta instalación; suena "
                    f"{self.banks.default_name}."
                )
                instrument = None

            tracks.append(Track(name.strip(), instrument))

        return tracks
