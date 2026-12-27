from PySide6.QtGui import QPainter, QColor, QPen, QBrush

from src.lyrics import assign_lyrics, normalize_syllable, split_lyrics
from src.pattern import NoteEvent
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSlider,
    QScrollArea, QSizePolicy, QComboBox, QPushButton, QInputDialog,
    QMessageBox
)
from PySide6.QtCore import Qt, Signal, QSize, QSignalBlocker

# Color de las notas de cada pista (se repite si hay más pistas que colores).
TRACK_COLORS = (
    "#35a987", "#5b8def", "#d97bb6", "#e0a458",
    "#9b7be0", "#5fcfd6", "#d6d65f", "#e07b6b"
)


class PianoRollCanvas(QWidget):
    """Cuadrícula editable: cada columna representa una semicorchea."""

    changed = Signal()
    lyric_requested = Signal(object)

    LEFT_GUTTER = 58
    TOP_GUTTER = 28
    ROW_HEIGHT = 30

    def __init__(self, parent=None):
        super().__init__(parent)

        self.pattern = None
        self.note_order = []

        # La pista que se edita y las notas que su instrumento tiene. Las
        # notas de las demás pistas se ven atenuadas y no se tocan.
        self.active_track = 0
        self.playable = None

        self.cell_width = 42
        self.selected_event = None

        self.playback_tick = None
        self.playback_pattern_name = None

        self.drag_mode = None
        self.drag_origin_x = 0
        self.drag_origin_y = 0
        self.original_start = 0
        self.original_duration = 1
        self.original_note = ""
        self.new_event = False

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

    def set_pattern(
        self, pattern, note_order, active_track=0, playable=None
    ):
        self.pattern = pattern
        self.note_order = list(note_order)
        self.active_track = active_track
        self.playable = None if playable is None else set(playable)
        self.selected_event = None

        self.update_geometry()
        self.update()

    def set_zoom(self, value):
        self.cell_width = int(value)
        self.update_geometry()
        self.update()

    def set_playback_tick(self, pattern_name, tick_index):
        self.playback_pattern_name = pattern_name
        self.playback_tick = tick_index
        self.update()

    def clear_playback(self):
        self.playback_tick = None
        self.playback_pattern_name = None
        self.update()



    def update_geometry(self):
        steps = len(self.pattern.steps) if self.pattern else 8
        width = self.LEFT_GUTTER + steps * 2 * self.cell_width + 2
        height = self.TOP_GUTTER + len(self.note_order) * self.ROW_HEIGHT + 2
        self.setMinimumSize(width, height)
        self.resize(width, height)
        self.updateGeometry()

    def sizeHint(self):
        steps = len(self.pattern.steps) if self.pattern else 8
        return QSize(
            self.LEFT_GUTTER + steps * 2 * self.cell_width + 2,
            self.TOP_GUTTER + len(self.note_order) * self.ROW_HEIGHT + 2
        )

    def _event_rect(self, event):
        if event.note not in self.note_order:
            return None
        row = self.note_order.index(event.note)
        x = self.LEFT_GUTTER + event.start * self.cell_width
        y = self.TOP_GUTTER + row * self.ROW_HEIGHT + 4
        width = max(8, event.duration * self.cell_width - 3)
        return x, y, width, self.ROW_HEIGHT - 8

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#101c18"))

        if self.pattern is None:
            painter.end()
            return

        total_units = len(self.pattern.steps) * 2
        grid_width = total_units * self.cell_width
        grid_height = len(self.note_order) * self.ROW_HEIGHT

        # Cabecera: numeración de compases.
        for unit in range(total_units):
            x = self.LEFT_GUTTER + unit * self.cell_width

            if unit % 4 == 0:
                painter.setPen(QColor("#b7cbbd"))
                painter.drawText(x + 4, 19, str(unit // 4 + 1))

        # Filas: fondo, separadores y nombres de notas.
        for row, note in enumerate(self.note_order):
            y = self.TOP_GUTTER + row * self.ROW_HEIGHT

            if self.playable is not None and note not in self.playable:
                # Una nota que el instrumento de la pista no tiene.
                fill = "#0e1714"
            else:
                fill = "#1b3026" if row % 2 == 0 else "#172a22"
            painter.fillRect(
                self.LEFT_GUTTER,
                y,
                grid_width,
                self.ROW_HEIGHT,
                QColor(fill)
            )

            painter.setPen(QPen(QColor("#2b4537"), 1))
            painter.drawLine(
                self.LEFT_GUTTER,
                y,
                self.LEFT_GUTTER + grid_width,
                y
            )

            painter.setPen(QColor("#c7d9ca"))
            painter.drawText(5, y + 20, note)

        # Líneas verticales de la cuadrícula.
        for unit in range(total_units):
            x = self.LEFT_GUTTER + unit * self.cell_width

            if unit % 4 == 0:
                pen = QPen(QColor("#8fbd91"), 2)
            elif unit % 2 == 0:
                pen = QPen(QColor("#527d60"), 2)
            else:
                pen = QPen(QColor("#3b6049"), 1)

            painter.setPen(pen)
            painter.drawLine(
                x,
                self.TOP_GUTTER,
                x,
                self.TOP_GUTTER + grid_height
            )

        # Bordes de la cuadrícula.
        right = self.LEFT_GUTTER + grid_width
        bottom = self.TOP_GUTTER + grid_height

        painter.setPen(QPen(QColor("#547565"), 1))
        painter.drawLine(
            right,
            self.TOP_GUTTER,
            right,
            bottom
        )

        painter.setPen(QPen(QColor("#2b4537"), 1))
        painter.drawLine(
            self.LEFT_GUTTER,
            bottom,
            right,
            bottom
        )

        # Eventos musicales.
        for note_event in self.pattern.events:
            rect = self._event_rect(note_event)

            if rect is None:
                continue

            x, y, width, height = rect
            selected = note_event is self.selected_event
            is_active = note_event.track == self.active_track

            playing = (
                    self.playback_pattern_name == self.pattern.name
                    and self.playback_tick is not None
                    and note_event.start <= self.playback_tick
                    < note_event.start + note_event.duration
            )

            if playing:
                color = QColor("#f2b85b")
                border_color = QColor("#fff0c9")
            elif selected:
                color = QColor("#e6a653")
                border_color = QColor("#ffe0ad")
            else:
                color = QColor(
                    TRACK_COLORS[note_event.track % len(TRACK_COLORS)]
                )
                border_color = color.lighter(140)

                if not is_active:
                    # Otra pista: se ve, pero atenuada.
                    color.setAlpha(95)
                    border_color.setAlpha(120)

            painter.setBrush(QBrush(color))
            painter.setPen(QPen(border_color, 1))
            painter.drawRoundedRect(
                x,
                y,
                width,
                height,
                5,
                5
            )

            painter.setPen(QColor("#10212b"))

            if width > 34 and is_active:
                painter.drawText(
                    x + 5,
                    y + height - 6,
                    # Con letra se ve la sílaba, que es lo que importa
                    # al cantar; la altura ya la dice la fila.
                    note_event.lyric or note_event.note
                )

        painter.end()



    def _position_to_cell(self, x, y):
        unit = int((x - self.LEFT_GUTTER) / self.cell_width)
        row = int((y - self.TOP_GUTTER) / self.ROW_HEIGHT)
        total = len(self.pattern.steps) * 2
        if not (0 <= unit < total and 0 <= row < len(self.note_order)):
            return None
        return unit, row

    def _hit_test(self, x, y):
        for note_event in reversed(self.pattern.events):
            if note_event.track != self.active_track:
                continue

            rect = self._event_rect(note_event)
            if rect is None:
                continue
            rx, ry, rw, rh = rect
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                return note_event, x >= rx + rw - min(10, rw // 3)
        return None, False

    def mousePressEvent(self, event):
        if self.pattern is None or event.button() != Qt.MouseButton.LeftButton:
            return

        self.setFocus()
        x, y = int(event.position().x()), int(event.position().y())
        hit, on_edge = self._hit_test(x, y)

        self.drag_origin_x = x
        self.drag_origin_y = y

        if hit is not None:
            self.selected_event = hit
            self.original_start = hit.start
            self.original_duration = hit.duration
            self.original_note = hit.note
            self.drag_mode = "resize" if on_edge else "move"
        else:
            cell = self._position_to_cell(x, y)
            if cell is None:
                self.selected_event = None
                self.playback_tick = None
                self.playback_pattern_name = None
                self.drag_mode = None
                self.update()
                return
            unit, row = cell
            new_note = self.note_order[row]

            if self.playable is not None and new_note not in self.playable:
                # El instrumento de la pista no tiene esa nota.
                self.selected_event = None
                self.drag_mode = None
                self.update()
                return

            self.selected_event = NoteEvent(
                note=new_note, start=unit, duration=1, velocity=1.0,
                track=self.active_track
            )
            self.pattern.events.append(self.selected_event)
            self.original_start = unit
            self.original_duration = 1
            self.original_note = new_note
            self.drag_mode = "new"
            self.new_event = True

        self.update()

    def mouseDoubleClickEvent(self, event):
        if self.pattern is None or event.button() != Qt.MouseButton.LeftButton:
            return

        hit, _ = self._hit_test(
            int(event.position().x()), int(event.position().y())
        )

        if hit is not None:
            self.lyric_requested.emit(hit)

    def mouseMoveEvent(self, event):
        if self.pattern is None or self.drag_mode is None:
            return

        x, y = int(event.position().x()), int(event.position().y())
        total = len(self.pattern.steps) * 2
        delta_units = round((x - self.drag_origin_x) / self.cell_width)

        if self.drag_mode == "resize":
            end = self.original_start + self.original_duration - 1 + delta_units
            end = max(self.original_start, min(total - 1, end))
            self.selected_event.duration = end - self.original_start + 1

        elif self.drag_mode in ("move", "new"):
            if self.drag_mode == "new":
                end = round((x - self.LEFT_GUTTER) / self.cell_width)
                end = max(self.original_start, min(total - 1, end))
                self.selected_event.duration = end - self.original_start + 1
            else:
                new_start = max(0, min(total - self.original_duration,
                                       self.original_start + delta_units))
                self.selected_event.start = new_start

            row_delta = round((y - self.drag_origin_y) / self.ROW_HEIGHT)
            original_row = self.note_order.index(self.original_note)
            new_row = max(0, min(len(self.note_order) - 1,
                                 original_row + row_delta))
            target = self.note_order[new_row]

            # No se puede arrastrar una nota a una fila que el
            # instrumento no tiene: se queda en la última válida.
            if self.playable is None or target in self.playable:
                self.selected_event.note = target

        self.update()

    def mouseReleaseEvent(self, event):
        if self.drag_mode is not None:
            self.drag_mode = None
            self.changed.emit()
            self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            if self.selected_event in self.pattern.events:
                self.pattern.events.remove(self.selected_event)
                self.selected_event = None
                self.changed.emit()
                self.update()
                return
        super().keyPressEvent(event)


class PianoRoll(QWidget):
    """Editor gráfico de eventos compartidos con PatternStudio."""

    def __init__(self, pattern_studio, parent=None):
        super().__init__(parent)

        # Los instrumentos, las pistas y las filas de notas son los del
        # Pattern Studio: así los dos editores nunca se contradicen.
        self.pattern_studio = pattern_studio

        self.create_interface()
        self.refresh()

        self.pattern_studio.pattern_changed.connect(self.refresh)
        self.pattern_studio.song_replaced.connect(self.refresh)
        self.pattern_studio.tracks_changed.connect(self.refresh)

        self.pattern_studio.player.tick_changed.connect(
            self.on_playback_tick
        )

        self.pattern_studio.player.finished.connect(
            self.canvas.clear_playback
        )

        self.pattern_studio.player.playback_stopped.connect(
            self.canvas.clear_playback
        )

    def on_playback_tick(self, arrangement_index, pattern_name, tick_index):
        self.canvas.set_playback_tick(
            pattern_name,
            tick_index
        )

    @staticmethod
    def _note_sort_key(note):
        order = {
            "C": 0, "Db": 1, "C#": 1, "D": 2, "Eb": 3, "D#": 3,
            "E": 4, "F": 5, "Gb": 6, "F#": 6, "G": 7,
            "Ab": 8, "G#": 8, "A": 9, "Bb": 10, "A#": 10, "B": 11
        }
        pitch = note.rstrip("0123456789")
        octave = int(note[len(pitch):])
        return octave * 12 + order.get(pitch, 0)

    def create_interface(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        title = QLabel("PIANO ROLL")
        title.setStyleSheet(
            "color:#75d6a6;font-size:23px;font-weight:bold;"
        )
        layout.addWidget(title)

        subtitle = QLabel(
            "Dibuja, mueve y redimensiona notas. "
            "Cada columna equivale a una semicorchea."
        )
        subtitle.setStyleSheet("color:#a9c2b1;")
        layout.addWidget(subtitle)

        controls = QHBoxLayout()

        controls.addWidget(QLabel("PATRÓN"))

        self.pattern_selector = QComboBox()
        self.pattern_selector.currentTextChanged.connect(
            self.select_pattern
        )
        controls.addWidget(self.pattern_selector)

        controls.addWidget(QLabel("PISTA"))

        self.track_selector = QComboBox()
        self.track_selector.setMinimumWidth(240)
        self.track_selector.currentIndexChanged.connect(
            self.pattern_studio.select_track
        )
        controls.addWidget(self.track_selector)

        self.lyrics_button = QPushButton("LETRA…")
        self.lyrics_button.setToolTip(
            "Escribe la letra de la pista de voz: las sílabas se reparten "
            "por orden entre sus notas. También: doble clic en una nota."
        )
        self.lyrics_button.clicked.connect(self.ask_lyrics)
        controls.addWidget(self.lyrics_button)

        controls.addStretch()

        controls.addWidget(QLabel("ZOOM"))
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(28, 76)
        self.zoom_slider.setValue(42)
        self.zoom_slider.setMaximumWidth(180)
        self.zoom_slider.valueChanged.connect(self.canvas_zoom)
        controls.addWidget(self.zoom_slider)
        layout.addLayout(controls)

        self.canvas = PianoRollCanvas()
        self.canvas.changed.connect(self.on_events_changed)
        self.canvas.lyric_requested.connect(self.ask_note_lyric)

        self.scroll = QScrollArea()
        self.scroll.setWidget(self.canvas)
        self.scroll.setWidgetResizable(False)
        self.scroll.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )
        layout.addWidget(self.scroll, 1)

        self.help_label = QLabel(
            "Clic: crear nota  ·  Arrastrar: mover o alargar  ·  "
            "Arrastrar el borde derecho: cambiar duración  ·  Supr: eliminar  ·  "
            "Doble clic: sílaba de la voz  ·  "
            "Las notas atenuadas son de otras pistas"
        )
        self.help_label.setStyleSheet("color:#a9c2b1;padding:5px;")
        layout.addWidget(self.help_label)

    def current_pattern(self):
        return self.pattern_studio.song.patterns[
            self.pattern_studio.current_pattern
        ]

    def refresh(self, *_):
        pattern_name = self.pattern_studio.current_pattern

        # Referencia al patrón que estamos editando.
        self.pattern = self.current_pattern()

        # Actualizar el selector sin provocar señales recursivas.
        blocker = QSignalBlocker(self.pattern_selector)

        self.pattern_selector.clear()
        self.pattern_selector.addItems(
            sorted(self.pattern_studio.song.patterns)
        )
        self.pattern_selector.setCurrentText(pattern_name)

        del blocker

        studio = self.pattern_studio

        blocker = QSignalBlocker(self.track_selector)
        self.track_selector.clear()

        for index in range(len(studio.song.tracks)):
            self.track_selector.addItem(studio.track_label(index))

        self.track_selector.setCurrentIndex(studio.active_track)
        del blocker

        self.canvas.set_pattern(
            self.pattern,
            studio.note_order,
            studio.active_track,
            studio.playable_notes()
        )

    def select_pattern(self, pattern_name):
        if pattern_name not in self.pattern_studio.song.patterns:
            return

        self.pattern_studio.select_pattern(pattern_name)

    def canvas_zoom(self, value):
        self.canvas.set_zoom(value)


    # --- Letra de la voz --------------------------------------------

    def set_note_lyric(self, note_event, text):
        """
        Pone la sílaba de una nota (vacía la quita). Devuelve None si
        salió bien o el texto del error. Es la parte sin diálogos, para
        poder probarla.
        """

        text = text.strip()

        try:
            note_event.lyric = normalize_syllable(text) if text else ""

        except ValueError:
            return f"«{text}» no es una sílaba japonesa que sepa cantar."

        self.on_events_changed()
        self.canvas.update()

        return None

    def ask_note_lyric(self, note_event):
        text, accepted = QInputDialog.getText(
            self, "Sílaba",
            "Sílaba de esta nota (ka, shi, tsu, か, ん…; vacío = a):",
            text=note_event.lyric
        )

        if not accepted:
            return

        error = self.set_note_lyric(note_event, text)

        if error:
            QMessageBox.warning(self, "Letra", error)

    def apply_lyrics(self, text):
        """
        Reparte la letra entre las notas de la pista activa del patrón.
        Devuelve (mensaje, correcto) para mostrarlo.
        """

        if self.pattern is None:
            return "No hay patrón.", False

        try:
            syllables = split_lyrics(text)

        except ValueError as error:
            return str(error), False

        track = self.pattern_studio.active_track
        events = [e for e in self.pattern.events if e.track == track]

        placed, without, extra = assign_lyrics(events, syllables)

        self.on_events_changed()
        self.canvas.update()

        message = f"{placed} sílabas puestas."

        if without:
            message += f" Quedan {without} notas sin sílaba nueva."

        if extra:
            message += f" Sobran {extra} sílabas: faltan notas."

        return message, True

    def ask_lyrics(self):
        text, accepted = QInputDialog.getMultiLineText(
            self, "Letra",
            "Sílabas en romaji separadas por espacios, o en kana "
            "(はるのひ). Una «ー» o «-» alarga la vocal anterior:",
        )

        if not accepted or not text.strip():
            return

        message, ok = self.apply_lyrics(text)

        (QMessageBox.information if ok else QMessageBox.warning)(
            self, "Letra", message
        )

    def on_events_changed(self):
        if self.pattern is None:
            return

        self.pattern_studio.on_piano_roll_events_changed(
            self.pattern
        )

