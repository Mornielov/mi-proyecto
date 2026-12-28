# Historial de cambios

La versión actual se define en `src/app_info.py`. Se sube cuando se cierra
un conjunto de cambios, y cada subida se anota aquí.

## 0.17.3

- Publicación de la web también en Cloudflare Pages
  (`.github/workflows/web-cloudflare.yml`), con dominio propio. Se salta
  sin fallar mientras no estén configurados el token y el ID de cuenta.

## 0.17.2

- La voz tiene nombre: **Nemu** (眠, «dormir»). El instrumento «Voz» pasa
  a llamarse Nemu (carpeta `samples/nemu`); los proyectos guardados con
  el nombre viejo cargan con el nuevo. La canción de ejemplo usa Nemu.

## 0.17.1

- Corregido: la "m" y la "n" sonaban casi igual. Ahora la "n" (lengua)
  conserva agudos que la "m" (labios) no tiene, con la transición a la
  vocal más larga, y cada una suelta su pequeño ruido al abrir la boca.

## 0.17.0

- Las consonantes se adelantan: la sílaba empieza antes del tiempo (lo
  que dura su consonante) para que la vocal caiga en él. Reproductor y
  exportación; con voz, todo se retrasa la consonante más larga (menos
  de 0,2 s) y la cabeza de reproducción va ese poco por delante.
- Timbre: la ráfaga de k/g sigue al segundo formante de la vocal
  (distinta en ki que en ko); m, n, b, d, g suenan con la boca cerrada
  (zumbido grave, sin agudos) y m/n con el hueco de la resonancia nasal.
- Corregido: los temporizadores de las notas retrasadas (humanización y
  adelanto) creaban un ciclo de referencias que podía cerrar la app de
  golpe; ahora se conectan por método.

## 0.16.1

- Canción de ejemplo original, «ハロー» (`projects/Hola-Hola.json`), con
  letra en japonés, base lofi y una segunda voz en el estribillo. Se
  abre desde PATTERN STUDIO; el script que la escribe es
  `python -m tools.cancion_ejemplo`.

## 0.16.0

- La voz canta sílabas: vocales, consonantes (silabario japonés completo,
  sonoras, semisonoras y combinadas como kya) y la "n" suelta. Cada
  nota puede llevar una sílaba (`NoteEvent.lyric`), escrita en romaji,
  hiragana o katakana. Se guarda en el proyecto (clave opcional) y suena
  al exportar.
- Piano Roll: doble clic en una nota para escribir su sílaba y botón
  LETRA… para repartir una letra entera por las notas de la pista. Las
  notas con letra muestran la sílaba.
- La voz ya no son WAV en el repositorio: se sintetiza al vuelo
  (`src/voice_synth.py`, `src/voice_bank.py`) y se guarda en memoria. El
  reproductor prepara las sílabas antes de empezar para no retrasar
  notas. Sustituye al instrumento "Voz A" de 0.15.0 (ahora, "Voz").
- `src/lyrics.py`: lector de letras (romaji, kana, vocales largas).

## 0.15.0

- Primer instrumento de voz: "Voz A" (C3 a C6, notas que se mantienen),
  generado por síntesis de formantes en `tools/generar_voz.py`, con
  vibrato tardío, soplo, deslizamiento al atacar y brillo de cantante.
  La tabla del sintetizador ya incluye las cinco vocales para las
  siguientes fases (todo el silabario, letra por nota).

## 0.14.0

- Swing y humanización en PATTERN STUDIO (escala MPC: 50 % recto, 75 %
  máximo; humanización de hasta 20 ms y menos fuerza). Se aplican al
  reproducir y al exportar, se guardan en el proyecto y los proyectos
  antiguos siguen sonando rectos.
- Las bases generadas proponen swing y humanización según el estilo
  (lofi, boom bap, trap) y el lofi y el boom bap llevan hi-hats fantasma.
- `src/feel.py`: la cuenta del swing y la humanización, sin Qt.

## 0.13.0

- Versión web del pad (`web/`): instrumentos, notas que aguantan,
  pantalla táctil con varios dedos, teclado, carga de tus propios samples
  y aplicación instalable (PWA) que funciona sin conexión.
- `web/engine.js`: motor de audio con Web Audio. Mismos tres modos que el
  de escritorio (percusivo, apagable, sostenido) y límite de 32 voces.
  Todo recibe la hora (`when`), así que servirá también para un
  secuenciador y se prueba renderizando sin sonar.
- `tools/construir_web.py`: convierte `samples/` para el navegador
  (mono, 16 bits, notas largas recortadas a 6 s, bucles ya empalmados con
  `make_loop`), y genera el catálogo, el service worker y los iconos.
- Publicación automática en GitHub Pages (`.github/workflows/web.yml`).
- Pruebas nuevas: `test_web.py`, incluida la comprobación en Chromium de
  que una nota sostenida dura más que su sample, sin baches ni clics, y
  cae a silencio al soltar.

## 0.12.0

- Generador de bases: `✦ GENERAR BASE` en Pattern Studio crea batería,
  bajo y acordes para un estilo (lofi, boom bap, trap), tonalidad y modo,
  en pistas y patrones nuevos, sin tocar lo existente. Determinista: la
  misma petición y versión dan la misma base.
- `src/accompaniment.py`: acordes de séptima construidos sobre la propia
  escala (siempre dentro de la tonalidad), colocados en el registro del
  piano eléctrico y encadenados por cercanía; bajo sobre la fundamental;
  batería y redoble en el último compás del bucle. Sin Qt.
- `src/backing_dialog.py`: diálogo con el tempo habitual de cada estilo.
- Nuevos instrumentos sintetizados (`python -m tools.generar_base`):
  Batería (bombo, caja, palmada, hi-hat cerrado y abierto) y Bajo
  (C1-C3, con más armónicos en los graves para que se oiga en altavoces
  pequeños).
- `instrumento.json` admite `"notas"` para fijar la nota de cada WAV a
  mano (necesario en una batería, que el análisis de audio no puede
  afinar).
- Límites conocidos: rejilla recta (sin swing) y un solo tipo de acorde
  por estilo.
- Pruebas nuevas: `test_backing.py` (teoría, rangos de los instrumentos,
  determinismo, integración y audio de cada pista).

## 0.11.0

- Grabación en el pad: botón `● GRABAR`, metrónomo opcional con un compás
  de cuenta atrás (clic más agudo en el primer pulso de cada compás) y
  BPM compartido con la canción.
- `→ PASAR AL PIANO ROLL`: las notas se ajustan a la semicorchea más
  cercana y se añaden como pista nueva (con el instrumento grabado) y un
  patrón nuevo por compás al final del arreglo, sin tocar lo existente.
  Si no caben (8 pistas o sin nombres de patrón libres) no se cambia
  nada y se explica por qué.
- Nuevos `src/recorder.py` (ajuste a la rejilla, sin Qt) y
  `src/metronome.py` (plazos absolutos, como el reproductor, para que el
  tempo no se quede corto). El metrónomo avisa de cada pulso con su hora
  exacta, que es la referencia de la grabación.
- Mientras se graba se bloquean el instrumento, el BPM y el metrónomo;
  los controles de grabación no cogen el foco del teclado para que la
  barra espaciadora no los pulse en mitad de una toma.
- Pruebas nuevas: `test_recording.py`.

## 0.10.0

- Pistas: cada canción tiene hasta 8 pistas y cada una toca con su
  instrumento, tanto en Pattern Studio como en Piano Roll. Antes todo
  sonaba con el primer instrumento.
- Selector de pista e instrumento y botones `＋ PISTA` / `－ PISTA` en
  Pattern Studio; selector de pista en Piano Roll, donde cada pista tiene
  su color y las que no se editan se ven atenuadas.
- Las notas siguen la duración dibujada en los instrumentos que aguantan
  (flauta, órgano, armónica) o se apagan (piano eléctrico): el
  reproductor suelta la nota cuando termina. Los percusivos suenan
  enteros, como siempre. La exportación a WAV hace lo mismo
  (`held_note_audio`, comprobado contra el motor en tiempo real).
- Una nota que el instrumento no tiene suena en la octava más cercana
  que sí tenga (`InstrumentBanks.resolve_note`), y las filas que el
  instrumento no tiene se muestran oscuras y no se pueden añadir.
- Proyectos versión 3 con las pistas y la pista de cada nota. Los
  proyectos 1 y 2 se cargan con una pista. Si un proyecto usa un
  instrumento que no está instalado, suena el predeterminado y se avisa.
- Nuevo `src/instrument_banks.py` (instrumentos bajo demanda, compartidos
  entre el pad y las pistas, sin analizar dos veces el mismo). `PatternPlayer`,
  `render_song` y `export_song` reciben `InstrumentBanks`; un diccionario
  `{nota: sample}` sigue valiendo.
- Pruebas nuevas: `test_instrument_banks.py` y `test_tracks.py`.

## 0.9.0

- Notas que aguantan: en la flauta, el órgano y la armónica la nota
  suena mientras mantengas la tecla (o el botón del ratón) y se apaga
  con una caída corta al soltar. Antes todas sonaban solo unos 2
  segundos. El piano eléctrico se apaga al soltar, como con un apagador;
  la kalimba, la marimba, la caja de música, el steel drum y el ukelele
  siguen sonando enteros aunque sueltes enseguida.
- Cada nota empieza al PULSAR (no al levantar el clic del ratón), lo que
  también hace más ágil tocar.
- Cómo se hace: el motor repite un trozo estable de la nota mientras
  siga pulsada. El empalme se busca donde la onda coincide en fase con el
  inicio y se mezcla con un fundido, para que no haya chasquidos ni
  baches de volumen en cada vuelta (`make_loop` en `audio_utils.py`).
- Si se cambia de pestaña, de instrumento o de ventana con una tecla
  pulsada, las notas se sueltan solas; no se quedan sonando.
- Nuevo `instrumento.json` en la carpeta de cada instrumento: nombre,
  `modo` (percusivo, apagable o sostenido), `bucle` (segundos del
  trozo que se repite) y `liberacion` (duración de la caída). Sustituye a
  `nombre.txt`, que se sigue leyendo si no hay json. Un json roto o
  incompleto nunca impide tocar: se usa el modo más seguro. Los
  instrumentos sintetizados lo traen ya escrito.
- `AudioEngine.trigger` devuelve ahora un identificador de voz y hay
  `AudioEngine.release(id)`. Las llamadas anteriores siguen valiendo.
- Armónica: el batido entre sus dos lengüetas era demasiado profundo (el
  volumen se hundía a la mitad varias veces por segundo) y en una nota
  mantenida sonaba a pulsación. Ahora es mucho más suave. Los samples de
  la armónica cambian ligeramente; sus notas y afinación, no.
- Pruebas con pytest del bucle, del motor, del pad y de la configuración
  de instrumentos.

## 0.8.0

- Seis instrumentos nuevos, sintetizados desde cero (sin grabaciones ni
  archivos de terceros), cada uno con 25 notas para que quepan en las
  letras del teclado: kalimba (C4-C6), marimba (C3-C5), caja de música
  (C5-C7), piano eléctrico (C3-C5), flauta (C4-C6) y órgano (C3-C5).
  Con la armónica y el steel drum, ya son ocho. Se generan con
  `python -m tools.generar_instrumentos`, que da siempre los mismos
  archivos.
- La pestaña STEEL TONGUE PAD ahora se llama INSTRUMENTOS (y el título
  del pad igual), porque contiene todos los instrumentos de `samples/`.
- Una carpeta de instrumento puede llevar un `nombre.txt` con el nombre
  que se muestra en el desplegable, para tildes y espacios ("Caja de
  música", "Armónica"). Sin él se usa el nombre de la carpeta.
- Nuevo `tools/sintesis.py` con las piezas comunes de los generadores; la
  armónica usa ahora esas piezas y sus samples no cambian.
- Pruebas con pytest del descubrimiento de instrumentos.

## 0.7.0

- Nuevo instrumento: armónica, con 25 notas de C4 a C6 (todos los
  semitonos), en `samples/armonica/`. Aparece en el desplegable del pad y
  sus 25 notas caben en las letras del teclado, de la Q a la N.
- Sus samples están sintetizados desde cero, sin grabaciones ni
  archivos de terceros: lengüetas dobles ligeramente desafinadas, soplido
  de ataque, vibrato y respiración suaves.
  `python -m tools.generar_armonica` los vuelve a generar idénticos.
- Nueva carpeta `tools/` para scripts auxiliares.

## 0.6.3

- Motor de audio: el stream de salida ya no se para cuando se acaban las
  notas ni se vuelve a arrancar con cada pulsación. Se abre una vez y
  emite silencio mientras no hay voces; solo se cierra con Stop. Esa
  parada y arranque continuos eran la parte más frágil del motor
  (carreras con el final de la última nota y reinicios que en algunos
  dispositivos de Windows no producían sonido), y provocaban notas que no
  sonaban hasta pulsar Stop. La pausa ahora silencia el stream sin
  pararlo, y al reanudar las notas siguen donde estaban.
- Registro opcional de diagnóstico: con la variable de entorno
  `MI_SOUND_LAB_DEBUG_AUDIO=1` el motor escribe `audio_debug.log` (pulsaciones,
  arranques, avisos de PortAudio y errores del hilo de audio). Ver el
  README.

## 0.6.2

- Motor de audio: una nota pulsada justo cuando acababa la anterior podía
  no sonar. Al quedarse sin voces, el motor pide parar el stream, pero
  este sigue activo unos milisegundos vaciando sus buffers; una nota que
  llegaba en ese intervalo se añadía a la lista pero no arrancaba nada,
  y esperaba hasta la siguiente pulsación. Ahora, si el stream estaba
  terminando, se reinicia y la nota suena desde el principio. Pasaba
  sobre todo al tocar frases con pausas.
- Prueba automática con pytest (`tests/test_audio_engine.py`) con un
  stream que imita ese vaciado; falla con el motor anterior y pasa con
  este.

## 0.6.1

- Detección de notas: ahora busca la nota real (la fundamental) y no
  solo el pico más fuerte del sonido. En instrumentos como el ukelele el
  pico más fuerte suele ser un armónico, y la nota salía una o dos
  octavas más aguda de lo que era. Con 20 samples reales de ukelele, antes
  casi todos salían mal; ahora salen de A3 a E5 como escala cromática sin
  huecos.
- El Steel Tongue Drum da exactamente las mismas notas y frecuencias que
  antes.
- Nueva clave `fundamental_frequency` en el análisis de un sample;
  `dominant_frequency` sigue siendo el pico más fuerte.
- Primeras pruebas con pytest (`tests/test_fundamental.py`), con sonidos
  generados, sin depender de archivos de samples.

## 0.6.0

- Varios instrumentos en el pad: cada subcarpeta de `samples/` con WAV
  es un instrumento (`samples/ukelele/` aparece como "ukelele"). Se
  elige en un desplegable arriba a la derecha del pad, que solo se
  muestra si hay más de uno. Los WAV sueltos de `samples/` siguen siendo
  el Steel Tongue Drum, así que nada de lo anterior hay que moverlo.
- Cada instrumento se carga la primera vez que se elige, no al arrancar,
  para que la aplicación no tarde más por tener muchos.
- El teclado se reparte de nuevo con cada instrumento: la nota más grave
  es la Q y van subiendo. Con más de 26 notas, las que sobran se tocan
  con el ratón.
- Los botones van en un área con scroll para instrumentos con muchas
  notas.
- Si dos samples dan la misma nota (en un ukelele sale en cuerdas
  distintas) se numeran ("E4", "E4 ·2") y el tooltip dice de qué archivo
  es. Un sample sin nota reconocible se muestra al final con el nombre
  del archivo, en lugar de romper el pad.
- Pattern Studio y el Piano Roll siguen usando solo el Steel Tongue Drum.
- Nuevo `src/instrument_library.py`, que busca los instrumentos.

## 0.5.0

- Steel Tongue Pad: ahora se toca con el teclado, una letra por nota.
  Las letras recorren el teclado empezando por la fila `qwertyuiop` y
  siguen por `asdfghjkl` y `zxcvbnm`; la nota más grave se queda con la
  primera. Con las 11 notas actuales: Q W E R T Y U I O P y A, de
  grave a agudo. La letra aparece en la esquina de cada botón y en su
  tooltip, y el botón se hunde un instante al tocarlo con el teclado.
- Las letras suenan aunque el foco esté en otro elemento de la ventana,
  pero solo mientras la pestaña del pad está visible, para no estorbar
  al escribir en el resto de la aplicación. Mantener una tecla pulsada
  no repite la nota.
- Con más de 26 notas, las que sobran se tocan solo con el ratón en
  lugar de repetir letras.
- Nuevo `src/keyboard_map.py`: el reparto de letras vive aparte para que
  cualquier instrumento futuro lo reutilice con `bind_keys`.

## 0.4.0

- Nuevo nombre provisional, **Mi Sound Lab**, definido en una sola
  constante (`APP_NAME`) para poder cambiarlo en un único sitio.
- La versión (`APP_VERSION`) también vive en `src/app_info.py`. Antes
  el README decía v0.1 y la ventana v0.2.
- README actualizado, con instrucciones para ejecutar el proyecto.
- Pattern Studio: se quita una llamada repetida a `setItem` en `refresh_grid`
  que Qt rechazaba y generaba 88 avisos por consola en cada refresco.
- Patrones: `events` pasa a ser la única fuente de verdad de lo que suena
  y `steps` queda solo como vista para la cuadrícula. Antes, vaciar
  `events` sin actualizar `steps` (por ejemplo con `clear_notes()`) hacía
  sonar de nuevo las notas antiguas. El audio de los proyectos existentes
  no cambia.
- Reproductor: el reloj cuenta hasta plazos absolutos en lugar de repetir
  un intervalo en milisegundos enteros. A 101 bpm el último de 48 ticks
  llegaba 24 ms tarde porque el redondeo se acumulaba; ahora llega a
  menos de 1 ms. Pausar y reanudar conservan el tiempo que faltaba para
  el siguiente tick, y si la aplicación se bloquea más de 2 ticks el
  reproductor continúa desde ese momento, sin tocar todo de golpe.
  Sigue usando el reloj de la aplicación y no el de la tarjeta de sonido,
  así que pueden quedar pocos milisegundos de variación entre ticks.
- El límite de 32 voces simultáneas se aplica también al exportar, de
  modo que el motor y el exportador producen la misma mezcla. La voz
  más antigua se apaga con un fundido de 30 ms; antes el motor la
  cortaba en seco y se oía un clic.
- Samples de cualquier formato: al cargar un sample (el instrumento o uno
  importado a mano) se lleva a 44,1 kHz estéreo, que es el formato de los
  samples incluidos. Antes, uno de otra frecuencia o mono hacía fallar el
  motor o la exportación con un error. El motor y el exportador también
  convierten por sí mismos si reciben un sample en otro formato.
  Solo se admite cambiar de o a mono; otras combinaciones, como 5.1 a
  estéreo, dan un error claro.
- Nueva dependencia, `soxr`, para remuestrear con alta calidad. Si no
  está instalada la aplicación sigue funcionando con una interpolación
  más sencilla y de menor calidad. Hay que ejecutar de nuevo
  `pip install -r requirements.txt`.
- Motor de audio seguro entre hilos: arrancar, pausar y cerrar el stream
  tiene su propio bloqueo, separado del que usa el callback de audio.
  Antes, un `stop()` simultáneo a un `trigger()` desde otro hilo podía
  dejar un stream abierto con el formato borrado, y todos los disparos
  siguientes fallaban hasta el siguiente `stop()`. Hoy la interfaz usa
  un solo hilo, así que no se daba en la práctica; es una protección
  para cuando se añadan hilos.

## 0.3.0

Audio y rutas (PR #1).

- Todos los imports usan el prefijo `src.`, así que el proyecto funciona
  desde una terminal y no solo desde el IDE.
- Rutas portables (`src/paths.py`) y limpieza de rutas personales.
- Pausa y reanudar sin cortar las voces ni repetir notas.
- La `velocity` de cada nota se aplica al reproducir y al exportar. La
  duración es opcional (`gate_by_duration`).
- Antisaturación: normalización al exportar y limitador en tiempo real.

## 0.2.0 y anteriores

Anteriores a este registro.
