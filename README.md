# Mi Sound Lab

Editor de audio y entorno de experimentación musical.

> El nombre es provisional. Está definido en un único sitio,
> `src/app_info.py`, junto con la versión actual.

## Versión

La versión actual está en `src/app_info.py` y el historial de cambios
en [`CHANGELOG.md`](CHANGELOG.md).

## Tecnologías

- Python
- PySide6
- NumPy
- SoundDevice
- SoundFile
- PyQtGraph

## Cómo ejecutarlo

Desde la carpeta raíz del proyecto:

```
python -m venv .venv
.venv\Scripts\activate        # En Linux o macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m src.main
```

Hay que lanzarlo con `python -m src.main` (y no `python src/main.py`)
para que los imports `src.…` funcionen.

## Si una nota no suena

El motor puede anotar en `audio_debug.log` lo que hace en cada pulsación.
En PowerShell:

```
$env:MI_SOUND_LAB_DEBUG_AUDIO = 1
python -m src.main
```

Toca hasta que falle, cierra el programa y revisa o envía `audio_debug.log`.
Sin esa variable no se escribe nada.

## Tocar con el teclado

En la pestaña INSTRUMENTOS cada nota tiene una letra (se ve en la
esquina de su botón), repartidas de grave a agudo: `Q W E R T Y U I O P`
y después `A S D F ...`. Los instrumentos futuros pueden reutilizar el
mismo reparto con `bind_keys` de `src/keyboard_map.py`.

## Añadir un instrumento

Crea una carpeta dentro de `samples/` y pon ahí sus WAV (por ejemplo
`samples/ukelele/`). Aparece sola en el desplegable de la pestaña
INSTRUMENTOS; el nombre es el de la carpeta. Si quieres otro nombre (con
tildes o espacios), crea en esa carpeta un `nombre.txt` con el nombre en
la primera línea. La nota de cada WAV se detecta analizando el audio.
Los WAV sueltos en `samples/` forman el Steel Tongue Drum.

## Publicar en Cloudflare

`.github/workflows/web-cloudflare.yml` sube la carpeta `web/` a Cloudflare
Pages cada vez que se fusiona en `master` algo que la afecta. Se prepara
una sola vez:

1. **Token.** En Cloudflare: *Mi perfil → Tokens de API → Crear token →
   Crear token personalizado*. Permiso: *Cuenta → Cloudflare Pages →
   Editar*. Recursos de la cuenta: tu cuenta. Copia el token.
2. **ID de cuenta.** En el panel de Cloudflare, página principal de la
   cuenta: *Copiar ID de la cuenta* (o en la barra lateral de la derecha).
3. **En GitHub**, repositorio → *Settings → Secrets and variables →
   Actions*:
   - pestaña *Secrets* → *New repository secret*: nombre
     `CLOUDFLARE_API_TOKEN`, valor el token;
   - pestaña *Variables* → *New repository variable*: nombre
     `CLOUDFLARE_ACCOUNT_ID`, valor el ID.
4. *Actions → Publicar web en Cloudflare → Run workflow*. La primera vez
   crea el proyecto `musiclab`; la web queda en `musiclab.pages.dev`.
5. **Dominio propio.** En Cloudflare: *Workers y Pages → musiclab →
   Dominios personalizados → Configurar un dominio* y escribe
   `musiclab.<tu dominio>`. Si el dominio está en tu Cloudflare, el
   registro DNS se crea solo.

El token solo debe estar en los Secrets de GitHub: nunca en el código ni
en un chat.

## Voz: Nemu

**Nemu** (眠, «dormir») es la voz cantada sintética del proyecto. Canta
sílabas japonesas, de C3 a C6, y mantiene las notas mientras las tengas
pulsadas. (Se llamó «Voz» hasta que se le puso nombre; los proyectos
guardados con ese nombre siguen cargando.) No
usa grabaciones ni WAV: cada sílaba se sintetiza (vocal con sus
formantes, consonante con ruido y transiciones, vibrato, soplo) la
primera vez que suena y se guarda en memoria (`src/voice_synth.py`).

- Sin letra, una nota canta "a". En el pad, la voz es esa "a".
- En el Piano Roll, **doble clic en una nota** para escribirle su sílaba,
  o el botón **LETRA…** para escribir la letra entera de la pista: las
  sílabas se reparten por orden entre sus notas.
- Se escribe en romaji (`ha ru no hi`) o en kana (`はるのひ`, `カ`, `きゃ`).
  Una `ー` o un `-` repite la vocal anterior: `ka -` = `ka a`. La `n`
  suelta (ん) sostiene un sonido nasal.
- Están el silabario completo, las sonoras (が, ざ, だ, ば), las con
  `ぱ` y las combinadas (きゃ, しゅ, ちょ…).
- La letra se guarda con el proyecto y suena también al exportar. Antes
  de empezar a reproducir, la app prepara las sílabas que van a sonar
  (puede tardar unos segundos la primera vez).

Hay una canción de ejemplo original para probarla: abre
`projects/Hola-Hola.json` desde PATTERN STUDIO (la letra y la melodía son
de este proyecto, no de ninguna canción existente).

Cada sílaba empieza un poco **antes** del tiempo (lo que dura su
consonante: unos 0,08 s una "k", 0,12 s una "s") para que la vocal, que es
lo que se oye como "el ritmo", caiga justo en él. Si la canción tiene
voz, todo suena con ese retraso de menos de 0,2 s: es el precio de poder
adelantar la consonante sin salirse del segundo 0. La cabeza de
reproducción va ese poco por delante del sonido.

Límites: suena a voz sintética limpia, no a una persona real. Las
letras no cambian la duración de la sílaba: una nota más larga solo
mantiene la vocal.

## Instrumentos sintéticos

Armónica, kalimba, marimba, caja de música, piano eléctrico, flauta y
órgano se generan por código, sin grabaciones ni archivos de terceros.
Cada uno tiene 25 notas (dos octavas y una nota más), que son las que
caben en las letras del teclado.

```
python -m tools.generar_armonica
python -m tools.generar_instrumentos             # todos los demás
python -m tools.generar_instrumentos kalimba     # solo uno
```

Flauta, órgano y armónica aguantan mientras mantengas la tecla pulsada
y se apagan al soltarla; el piano eléctrico se apaga al soltar, y los
percusivos (kalimba, marimba, caja de música) suenan enteros.

Cómo se comporta cada instrumento se escribe en un `instrumento.json`
dentro de su carpeta:

```json
{
  "nombre": "Flauta",
  "modo": "sostenido",
  "bucle": [0.6, 1.7],
  "liberacion": 0.15
}
```

- `modo`: `percusivo` (por defecto), `apagable` o `sostenido`.
- `bucle`: segundos de un trozo estable de la nota, después del ataque y
  antes de la caída final. Solo con `sostenido`; el motor lo repite
  mientras la tecla siga pulsada.
- `liberacion`: segundos que dura la caída al soltar.

## Pistas con su propio instrumento

En PATTERN STUDIO y PIANO ROLL cada canción tiene hasta 8 pistas y cada
pista toca con el instrumento que elijas (desplegable INSTRUMENTO).

- `＋ PISTA` / `－ PISTA` añaden o quitan pistas. Quitar una pista borra
  sus notas.
- La cuadrícula y el Piano Roll editan la pista activa. En el Piano Roll
  las notas de las otras pistas se ven atenuadas, cada pista con su color.
- Las filas oscuras son notas que el instrumento de la pista no tiene: no
  se pueden añadir ahí.
- Si cambias el instrumento de una pista con notas fuera de su rango,
  suenan en la octava más cercana que tenga el instrumento, para que la
  canción no se quede muda.
- Las notas de flauta, órgano, armónica y piano eléctrico duran lo que
  dure la nota dibujada; las de kalimba, marimba y caja de música suenan
  enteras. La exportación a WAV suena igual que la reproducción.
- Los proyectos guardan las pistas (versión 3). Los antiguos se abren con
  una sola pista y el instrumento de siempre.

## Grabar lo que tocas

En la pestaña INSTRUMENTOS, bajo el nombre del instrumento:

1. Pulsa `● GRABAR`. Con el metrónomo activado hay un compás de cuenta
   atrás (4 clics) y la grabación empieza en el siguiente pulso; sin
   metrónomo empieza al instante y la primera nota que toques marca el
   inicio.
2. Toca con el teclado o el ratón. Pulsa `■ PARAR` al terminar. También
   se para si cambias de pestaña.
3. Pulsa `→ PASAR AL PIANO ROLL`. Las notas se ajustan a la semicorchea
   más cercana y se crea una pista nueva ("Grabación 1"…) con el
   instrumento con el que tocaste, más un patrón nuevo por compás, al
   final del arreglo. Lo que ya había no se toca.

El BPM del metrónomo es el de la canción: cambiarlo en un sitio lo cambia
en el otro. Una nota que cruza la barra de un compás se corta en ella.

## Generar una base

En PATTERN STUDIO, `✦ GENERAR BASE` pide estilo (lofi, boom bap o trap),
tonalidad y modo, compases del bucle, repeticiones, BPM y versión. Crea
tres pistas nuevas (Batería, Bajo y Acordes con el piano eléctrico) y un
patrón por compás, repetidos al final del arreglo. No toca lo que ya
había; todo se puede editar después en el Piano Roll. "Otra versión"
cambia las variaciones del ritmo y de la progresión de acordes sin
cambiar el estilo; la misma versión da siempre la misma base.

Necesita los instrumentos Batería y Bajo, que se generan con:

```
python -m tools.generar_base
```

Cada estilo propone también su **swing** (lofi 60 %, boom bap 58 %, trap
recto) y su **humanización**. El swing retrasa las semicorcheas impares
con la escala habitual de las MPC (50 % recto, 66,7 % tresillo, 75 %
máximo) y la humanización añade a cada nota un retraso de hasta 20 ms y
algo menos de fuerza, siempre igual para la misma nota (no cambia entre
reproducciones). Ambos están en la cabecera de PATTERN STUDIO, se guardan
con el proyecto y también cuentan al exportar el audio. Las notas
escritas no cambian: el efecto se aplica al sonar.

Límites: los acordes son siempre las séptimas de la escala (o tríadas en
el trap).

Los sonidos sin altura, como una batería, llevan sus notas escritas a
mano en `instrumento.json` (`"notas": {"bombo.wav": "C2"}`), porque
analizar el audio de un bombo no encontraría ninguna.

## Versión web (tablet, móvil, cualquier navegador)

La carpeta `web/` es una versión del pad que corre en el navegador y se
puede instalar como aplicación en Android, iPad o PC. Tiene los mismos
instrumentos y el mismo comportamiento de las notas (aguantan mientras
las mantienes pulsadas), con pantalla táctil, varios dedos a la vez y
teclado (Q W E R T Y…, de grave a agudo). `＋ Mis samples` carga
tus propios audios desde el dispositivo, sin subirlos a ningún sitio.

Por ahora es solo el pad: Pattern Studio, Piano Roll, grabación y
generador de bases siguen siendo de escritorio.

**Probarla en tu ordenador**

```powershell
python -m tools.construir_web
python -m http.server -d web 8000
```

y abre http://localhost:8000. `construir_web` convierte `samples/` para
el navegador (mono, 16 bits, notas sostenidas con el bucle ya empalmado)
y crea `web/instrumentos.json`, el service worker y los iconos; nada de
eso va a git.

**Probarla en la tablet sin publicarla:** con el servidor anterior en
marcha, abre en la tablet `http://<IP-de-tu-PC>:8000` (misma wifi). Suena y
se toca igual, pero Android solo deja "instalar" la aplicación desde una
dirección https, que es lo que da la publicación en GitHub Pages.

**Publicarla (una sola vez):**

1. En GitHub: repositorio > Settings > Pages > "Build and deployment" >
   Source: **GitHub Actions**.
2. Mezcla en master. `.github/workflows/web.yml` la construye y publica
   sola (pestaña Actions); tarda un par de minutos.
3. Queda en `https://<tu-usuario>.github.io/<repositorio>/`.
4. En la tablet, abre esa dirección en Chrome > menú ⋮ > "Instalar
   aplicación" (o "Añadir a la pantalla de inicio"). Después de usar un
   instrumento una vez, funciona sin conexión.

Solo se publican los samples que están en el repositorio.

## Estructura

- `src/`: código de la aplicación.
- `samples/`: samples de audio del instrumento.
- `projects/`: proyectos guardados (`.json`) y sus exportaciones.
- `assets/`: imágenes del tema visual.
- `tests/`: pruebas.
- `tools/`: scripts auxiliares (por ejemplo, el generador de la armónica).
