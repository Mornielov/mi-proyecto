
import time

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtWidgets import QApplication


from src.feel import humanize, swing_delay
from src.instrument_banks import InstrumentBanks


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
        banks,
        parent=None,
        gate_by_duration=False
    ):
        """
        banks: InstrumentBanks con los instrumentos de las pistas. Por
        compatibilidad también vale un diccionario {nota: sample}, que se
        trata como un único instrumento percusivo.
        """

        super().__init__(parent)

        self.audio_engine = audio_engine

        if not isinstance(banks, InstrumentBanks):
            banks = InstrumentBanks.from_samples(banks)

        self.banks = banks

        # Si es True, cada nota se corta cuando termina su duración
        # (con un fundido corto), también en los instrumentos percusivos.
        # Con False, los percusivos suenan enteros; los que aguantan o se
        # apagan (flauta, órgano, piano eléctrico) siguen su duración
        # siempre, porque no tendría sentido que una nota sostenida no
        # terminara nunca.
        self.gate_by_duration = gate_by_duration

        # Notas que hay que soltar: (tick en el que se sueltan, voz).
        # Los ticks se cuentan sin parar, a través de las repeticiones.
        self._absolute_tick = 0
        self._pending_releases = []

        # Notas que ningún instrumento puede tocar, para avisar una vez.
        self._warned_missing = set()

        # Cambia al empezar y al parar: las notas con retraso que aún no
        # han sonado comprueban que siguen siendo de esta reproducción.
        self._generation = 0
        self._later = {}
        self._shift = 0.0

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

    def _warm_up(self, song):
        """
        Prepara las sílabas cantadas antes de que empiece la música.

        La voz se sintetiza la primera vez que suena cada pareja de
        sílaba y nota (~0,15 s). Hacerlo en pleno compás retrasaría
        notas y haría tartamudear el tempo, así que se hace todo antes.
        """

        needed = set()
        self._shift = 0.0

        for name in set(song.arrangement):
            for event in song.patterns[name].events:
                if event.lyric and event.track < len(song.tracks):
                    instrument = song.tracks[event.track].instrument

                    needed.add((instrument, event.note, event.lyric))

                    # El retraso general: ver _play_event.
                    self._shift = max(
                        self._shift, self.banks.lead(instrument, event.lyric)
                    )

        if not needed:
            return

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)

        try:
            for instrument, note, lyric in needed:
                self.banks.voice(instrument, note, lyric)

        finally:
            QApplication.restoreOverrideCursor()

    def start(self, song, loop=False):
        self.stop()
        self._generation += 1

        self._warm_up(song)

        self.song = song
        self.loop = loop
        self.arrangement_index = 0
        self.tick_index = 0
        self.step_index = 0
        self._absolute_tick = 0
        self._pending_releases = []

        self._running = True

        started = time.perf_counter()

        self._play_current_tick()

        if not self._running:
            # Algún receptor de las señales paró la reproducción.
            return

        self._next_deadline = started + self._tick_seconds()
        self._schedule()

    def _tick_seconds(self):
        """
        Segundos desde el tick actual hasta el siguiente.

        Sin swing todos duran lo mismo (una semicorchea). Con swing las
        semicorcheas se agrupan por parejas: de la primera a la segunda
        pasa un poco más y de la segunda a la primera de la pareja
        siguiente, un poco menos (ver feel.py). La pareja entera dura
        siempre lo mismo, así que el tempo no cambia.
        """

        unit = self.song.step_duration / 2
        delay = swing_delay(self.song.swing)

        return unit * (1 + delay if self.tick_index % 2 == 0 else 1 - delay)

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

    def _release_due_notes(self):
        """Suelta las notas cuya duración termina en este tick."""

        if not self._pending_releases:
            return

        still_held = []

        for due_tick, voice_id in self._pending_releases:
            if due_tick <= self._absolute_tick:
                # Si todo suena con retraso (ver _play_event), la
                # suelta también.
                if self._shift >= 0.002:
                    self._call_later(
                        self._shift, self.audio_engine.release, voice_id
                    )
                else:
                    self.audio_engine.release(voice_id)
            else:
                still_held.append((due_tick, voice_id))

        self._pending_releases = still_held

    def _release_all_notes(self):
        for _due, voice_id in self._pending_releases:
            self.audio_engine.release(voice_id)

        self._pending_releases = []

    def _call_later(self, seconds, callback, *args):
        """
        Llama a `callback(*args)` dentro de `seconds` segundos.

        PySide no permite elegir el tipo de temporizador junto con una
        función, así que se crea el QTimer a mano: con el tipo "preciso"
        el retraso no se redondea a 5 ms como en el temporizador grueso.
        Se guarda en una lista para que no lo recoja el recolector antes
        de dispararse, y se cancela al parar (ver stop).
        """

        timer = QTimer(self)
        timer.setTimerType(Qt.TimerType.PreciseTimer)
        timer.setSingleShot(True)

        # Se conecta un método (no una función que lleve el temporizador
        # dentro): así no hay ciclo de referencias temporizador -> función
        # -> temporizador, que Python liberaría en cualquier momento,
        # incluso con Qt ocupado en otra cosa, y acabaría en un cierre
        # brusco. Lo que hay que hacer se guarda en un diccionario.
        self._later[timer] = (self._generation, callback, args)
        timer.timeout.connect(self._on_later_timeout)
        timer.start(round(seconds * 1000))

    def _on_later_timeout(self):
        timer = self.sender()
        entry = self._later.pop(timer, None)

        timer.deleteLater()

        if entry is None:
            return

        generation, callback, args = entry

        # La reproducción pudo pararse (o reiniciarse) mientras esperaba.
        if generation == self._generation and self._running:
            callback(*args)

    def _play_event(self, event, pattern_name=None):
        delay, softer = humanize(
            pattern_name, self.arrangement_index, event, self.song.humanize
        )

        due = self._absolute_tick + event.duration

        # La voz empieza la sílaba antes del tiempo para que la vocal
        # caiga en él (la consonante va delante). No se puede tocar antes
        # de que llegue el tick, así que si hay voz en la canción TODO se
        # retrasa lo que dura la consonante más larga (self._shift), y
        # cada sílaba se adelanta lo suyo sobre ese retraso general.
        track = (
            self.song.tracks[event.track]
            if event.track < len(self.song.tracks) else None
        )
        lead = self.banks.lead(
            track.instrument if track is not None else None, event.lyric
        )

        delay += self._shift - lead

        # Un temporizador de Qt no es tan preciso, así que los retrasos
        # imperceptibles (menos de 2 ms) se tocan en el momento.
        if delay >= 0.002:
            self._call_later(
                delay, self._play_event_now, event, softer, due,
                self._generation
            )
            return

        self._play_event_now(event, softer, due, self._generation)

    def _play_event_now(self, event, softer, due_tick, generation):
        # La reproducción pudo pararse (o reiniciarse) mientras esperaba.
        if generation != self._generation or not self._running:
            return

        tracks = self.song.tracks

        track = tracks[event.track] if event.track < len(tracks) else None
        instrument = track.instrument if track is not None else None

        voice = self.banks.voice(instrument, event.note, event.lyric)

        if voice is None:
            key = (instrument, event.note)

            if key not in self._warned_missing:
                self._warned_missing.add(key)
                print(
                    f"Nota no encontrada: {event.note} "
                    f"({instrument or 'instrumento predeterminado'})"
                )

            return

        if voice.mode == "percusivo":
            # Suena entera, salvo que se pida cortarla por duración.
            self.audio_engine.trigger(
                voice.sample,
                velocity=event.velocity * softer,
                duration=self._event_seconds(event)
            )

            return

        voice_id = self.audio_engine.trigger(
            voice.sample,
            velocity=event.velocity * softer,
            mode=voice.mode,
            loop=voice.loop,
            release_seconds=voice.release
        )

        if voice_id is not None:
            self._pending_releases.append((due_tick, voice_id))

    def _get_current_pattern(self):
        pattern_name = self.song.arrangement[
            self.arrangement_index
        ]

        return pattern_name, self.song.patterns[pattern_name]

    def _play_current_tick(self):
        pattern_name, pattern = self._get_current_pattern()

        self.step_index = self.tick_index // 2

        self._release_due_notes()

        # Solo se leen los eventos: son la única fuente de verdad del
        # patrón (ver Pattern). Los patrones antiguos, que solo tenían
        # steps, ya se convirtieron en eventos al crearse.
        for event in pattern.events:
            if event.start != self.tick_index:
                continue

            self._play_event(event, pattern_name)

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
        self._absolute_tick += 1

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
                    self._release_all_notes()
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
        self._generation += 1

        # Las notas retrasadas que aún no sonaron se cancelan con la
        # parada; el contador de generación es la red de seguridad.
        for delayed in self._later:
            delayed.stop()
            delayed.deleteLater()

        self._later = {}

        self._running = False
        self._remaining_s = None
        self._pending_releases = []
        self._absolute_tick = 0

        self.arrangement_index = 0
        self.tick_index = 0
        self.step_index = 0

        self.paused = False
        self.song = None

        self.audio_engine.stop()
        self.playback_stopped.emit()
