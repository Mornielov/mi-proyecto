
import time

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

    # Si la aplicación se queda bloqueada más de este número de ticks
    # (por ejemplo, al arrastrar la ventana), el reproductor no intenta
    # recuperar el tiempo perdido tocando todo de golpe: sigue desde el
    # momento actual.
    MAX_CATCHUP_TICKS = 2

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

        self.song = None
        self.arrangement_index = 0

        # Posición interna: unidades de semicorchea.
        self.tick_index = 0

        # Posición compatible con el antiguo Pattern Studio.
        self.step_index = 0

        self.loop = False
        self.paused = False

        # Reloj: instante (en segundos, time.perf_counter) en el que toca
        # el siguiente tick, y tiempo que faltaba para él al pausar.
        self._running = False
        self._next_deadline = 0.0
        self._remaining_s = None

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)

        # El temporizador se dispara una sola vez cada vez: el siguiente
        # tick se programa a mano en _advance. Se cuenta siempre hasta un
        # plazo ABSOLUTO (el anterior más un tick exacto) en lugar de
        # repetir un intervalo en milisegundos enteros: así el redondeo
        # no se acumula tick tras tick y el tempo no se queda corto.
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._advance)

    def start(self, song, loop=False):
        self.stop()

        self.song = song
        self.loop = loop
        self.arrangement_index = 0
        self.tick_index = 0
        self.step_index = 0

        self._running = True

        started = time.perf_counter()

        self._play_current_tick()

        if not self._running:
            # Algún receptor de las señales paró la reproducción.
            return

        self._next_deadline = started + self._tick_seconds()
        self._schedule()

    def _tick_seconds(self):
        # Cada paso antiguo equivale a dos semicorcheas.
        return self.song.step_duration / 2

    def _schedule(self):
        """Programa el temporizador hasta el plazo del siguiente tick."""

        remaining = self._next_deadline - time.perf_counter()

        self.timer.start(max(0, round(remaining * 1000)))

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

        # Solo se leen los eventos: son la única fuente de verdad del
        # patrón (ver Pattern). Los patrones antiguos, que solo tenían
        # steps, ya se convirtieron en eventos al crearse.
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
        now = time.perf_counter()
        late = now - self._next_deadline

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
                    self._running = False
                    self.finished.emit()
                    return

        # El plazo del siguiente tick se fija ANTES de tocar este, para
        # que pausar desde un receptor de las señales calcule bien el
        # tiempo que falta.
        tick_seconds = self._tick_seconds()

        if late > self.MAX_CATCHUP_TICKS * tick_seconds:
            self._next_deadline = now + tick_seconds
        else:
            self._next_deadline += tick_seconds

        self._play_current_tick()

        if self._running and not self.paused:
            self._schedule()

    def pause(self):
        if self._running and not self.paused:
            # Guardamos lo que faltaba para el siguiente tick.
            self._remaining_s = max(
                0.0,
                self._next_deadline - time.perf_counter()
            )

            self.timer.stop()

            # Pausa el audio conservando las voces que estaban sonando.
            self.audio_engine.pause()
            self.paused = True

    def resume(self):
        if self.paused and self.song is not None:
            # El tick actual ya se tocó antes de pausar:
            # no se repite, se continúa donde se quedó.
            self.audio_engine.resume()

            remaining = (
                self._remaining_s
                if self._remaining_s is not None
                else self._tick_seconds()
            )

            self._next_deadline = time.perf_counter() + remaining
            self.paused = False

            self._schedule()

    def stop(self):
        self.timer.stop()

        self._running = False
        self._remaining_s = None

        self.arrangement_index = 0
        self.tick_index = 0
        self.step_index = 0

        self.paused = False
        self.song = None

        self.audio_engine.stop()
        self.playback_stopped.emit()
