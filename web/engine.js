// Motor de audio de la versión web.
//
// Hace en el navegador lo mismo que src/audio_engine.py en escritorio,
// con tres comportamientos según el instrumento (ver instrumento.json):
//
//   percusivo  la nota suena entera; soltar la tecla no la afecta.
//   apagable   al soltar baja a cero en `liberacion` segundos.
//   sostenido  mientras la tecla sigue pulsada repite el trozo de bucle
//              (los puntos los calcula tools/construir_web.py, con el
//              empalme ya hecho en el WAV) y al soltar baja a cero.
//
// Todas las funciones aceptan `when` (hora del AudioContext) en vez de
// "ahora": así sirven igual para tocar en directo que para programar
// notas con precisión (un secuenciador) o para renderizar sin sonar (las
// pruebas, con un OfflineAudioContext).

const MAX_VOICES = 32;

// Un robo de voz se apaga en este tiempo, para que no suene un chasquido.
const STEAL_FADE = 0.03;

export class SoundEngine {
  constructor(context = new AudioContext()) {
    this.context = context;
    this.voices = new Set();

    // El compresor evita que varias notas a la vez saturen la salida.
    this.master = context.createGain();
    this.master.gain.value = 0.9;

    this.compressor = context.createDynamicsCompressor();
    this.master.connect(this.compressor);
    this.compressor.connect(context.destination);
  }

  // Descarga y decodifica todas las notas de un instrumento (una vez).
  async load(instrument, onProgress = () => {}) {
    if (instrument.buffers) {
      return;
    }

    let done = 0;

    const buffers = await Promise.all(
      instrument.notas.map(async (note) => {
        const response = await fetch(note.archivo);

        if (!response.ok) {
          throw new Error(`No se pudo descargar ${note.archivo}`);
        }

        const data = await response.arrayBuffer();
        const buffer = await this.context.decodeAudioData(data);

        onProgress(++done, instrument.notas.length);

        return buffer;
      })
    );

    instrument.buffers = buffers;
  }

  // Empieza una nota. Devuelve la voz, que hay que pasar a noteOff.
  noteOn(instrument, index, { velocity = 1, when = null } = {}) {
    const note = instrument.notas[index];
    const buffer = instrument.buffers[index];
    const start = when ?? this.context.currentTime;

    this._makeRoom(start);

    const source = this.context.createBufferSource();
    source.buffer = buffer;

    if (instrument.modo === "sostenido" && note.bucle) {
      source.loop = true;
      source.loopStart = note.bucle[0];
      source.loopEnd = note.bucle[1];
    }

    const gain = this.context.createGain();
    gain.gain.value = velocity;

    source.connect(gain);
    gain.connect(this.master);
    source.start(start);

    const voice = {
      source,
      gain,
      velocity,
      mode: instrument.modo,
      release: instrument.liberacion,
      releasing: false,
    };

    source.onended = () => {
      this.voices.delete(voice);
      source.disconnect();
      gain.disconnect();
    };

    this.voices.add(voice);

    return voice;
  }

  // Suelta una nota. En los percusivos no hace nada: suenan enteros.
  noteOff(voice, when = null) {
    if (!voice || voice.mode === "percusivo" || voice.releasing) {
      return false;
    }

    const at = when ?? this.context.currentTime;

    voice.releasing = true;

    voice.gain.gain.cancelScheduledValues(at);
    voice.gain.gain.setValueAtTime(voice.velocity, at);
    voice.gain.gain.linearRampToValueAtTime(0, at + voice.release);

    voice.source.stop(at + voice.release + 0.02);

    return true;
  }

  // Con el límite de voces lleno, la más antigua se apaga con un fundido.
  _makeRoom(at) {
    if (this.voices.size < MAX_VOICES) {
      return;
    }

    for (const voice of this.voices) {
      if (voice.releasing) {
        continue;
      }

      voice.releasing = true;

      voice.gain.gain.cancelScheduledValues(at);
      voice.gain.gain.setValueAtTime(voice.velocity, at);
      voice.gain.gain.linearRampToValueAtTime(0, at + STEAL_FADE);
      voice.source.stop(at + STEAL_FADE + 0.01);

      return;
    }
  }
}
