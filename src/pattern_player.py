
from PySide6.QtCore import QObject, QTimer, Qt, Signal


class PatternPlayer(QObject):
    """
    Reproductor de patrones musicales.

    Reproduce eventos individuales en una rejilla de semicorcheas,
    delegando el sonido al AudioEngine.

    Mantiene la compatibilidad con el índice de pasos de Pattern Studio.
    """

    position_changed = Signal(int, int, str)
    tick_changed = Signal(int, str, int)
    finished = Signal()
    playback_stopped = Signal()

    def __init__(
        self,
        audio_engine,
        sample_bank,
        parent=None,
        gate_by_duration=False
    ):
        super().__init__(parent)

        self.audio_engine = audio_engine
        self.sample_bank = sample_bank

        # Si es True, cada nota se corta cuando termina su duración
        # (con un fundido corto). Con False, cada sample suena entero,
        # que es lo habitual en instrumentos percusivos.
        self.gate_by_duration = gate_by_duration

        # Tiempo que falta para el siguiente tick al pausar.
        self._remaining_ms = None

        self.song = None
        self.arrangement_index = 0

        # Posición interna: unidades de semicorchea.
        self.tick_index = 0

        # Posición compatible con el antiguo Pattern Studio.
        self.step_index = 0

        self.loop = False
        self.paused = False

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self._advance)

    def start(self, song, loop=False):
        self.stop()

        self.song = song
        self.loop = loop
        self.arrangement_index = 0
        self.tick_index = 0
        self.step_index = 0

        self._play_current_tick()

        self.timer.start(self._tick_interval_ms())

    def _tick_interval_ms(self):
        # Cada paso antiguo equivale a dos semicorcheas.
        return max(
            1,
            round(self.song.step_duration * 1000 / 2)
        )

    def _event_seconds(self, event):
        """Duración de una nota en segundos, o None si no se recorta."""

        if not self.gate_by_duration:
            return None

        # Una unidad de duración equivale a una semicorchea.
        return event.duration * self.song.step_duration / 2

    def _get_current_pattern(self):
        pattern_name = self.song.arrangement[
            self.arrangement_index
        ]

        return pattern_name, self.song.patterns[pattern_name]

    def _play_current_tick(self):
        pattern_name, pattern = self._get_current_pattern()

        self.step_index = self.tick_index // 2

        # Reproducción mediante eventos del Piano Roll.
        if pattern.events:
            for event in pattern.events:
                if event.start != self.tick_index:
                    continue

                sample = self.sample_bank.get(event.note)

                if sample is None:
                    print(f"Nota no encontrada: {event.note}")
                    continue

                self.audio_engine.trigger(
                    sample,
                    velocity=event.velocity,
                    duration=self._event_seconds(event)
                )

        # Compatibilidad con patrones antiguos que solo tienen steps.
        else:
            if self.tick_index % 2 == 0:
                notes = pattern.steps[self.step_index]

                for note in notes:
                    sample = self.sample_bank.get(note)

                    if sample is None:
                        print(f"Nota no encontrada: {note}")
                        continue

                    self.audio_engine.trigger(sample)

        self.position_changed.emit(
            self.arrangement_index,
            self.step_index,
            pattern_name
        )
        self.tick_changed.emit(
            self.arrangement_index,
            pattern_name,
            self.tick_index
        )

    def _advance(self):
        # Tras reanudar, el primer intervalo es el que faltaba;
        # a partir de aquí se recupera el intervalo normal.
        normal_interval = self._tick_interval_ms()

        if self.timer.interval() != normal_interval:
            self.timer.setInterval(normal_interval)

        self.tick_index += 1

        current_pattern_name = self.song.arrangement[
            self.arrangement_index
        ]

        current_pattern = self.song.patterns[
            current_pattern_name
        ]

        # Cada paso antiguo contiene dos unidades de semicorchea.
        total_ticks = len(current_pattern.steps) * 2

        if self.tick_index >= total_ticks:
            self.tick_index = 0
            self.arrangement_index += 1

            if self.arrangement_index >= len(
                self.song.arrangement
            ):
                if self.loop:
                    self.arrangement_index = 0

                else:
                    self.timer.stop()
                    self.finished.emit()
                    return

        self._play_current_tick()

    def pause(self):
        if self.timer.isActive():
            # Guardamos lo que faltaba para el siguiente tick.
            self._remaining_ms = max(1, self.timer.remainingTime())

            self.timer.stop()

            # Pausa el audio conservando las voces que estaban sonando.
            self.audio_engine.pause()
            self.paused = True

    def resume(self):
        if self.paused and self.song is not None:
            # El tick actual ya se tocó antes de pausar:
            # no se repite, se continúa donde se quedó.
            self.audio_engine.resume()

            self.timer.start(
                self._remaining_ms or self._tick_interval_ms()
            )

            self.paused = False

    def stop(self):
        self.timer.stop()

        self.arrangement_index = 0
        self.tick_index = 0
        self.step_index = 0

        self.paused = False
        self._remaining_ms = None
        self.song = None

        self.audio_engine.stop()
        self.playback_stopped.emit()
