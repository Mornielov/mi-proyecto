// Pad de instrumentos: pantalla táctil y teclado.

import { SoundEngine } from "./engine.js";

// Una letra = una nota, de grave a agudo, empezando por qwertyuiop
// (igual que el pad de escritorio: src/keyboard_map.py).
const KEY_LETTERS = "qwertyuiopasdfghjklzxcvbnm";

const els = {
  select: document.getElementById("instrument"),
  pad: document.getElementById("pad"),
  status: document.getElementById("status"),
  own: document.getElementById("own-samples"),
  ownInput: document.getElementById("own-input"),
  install: document.getElementById("install"),
};

const engine = new SoundEngine();

let instruments = [];
let current = null;
let loading = 0;               // para ignorar cargas que ya no importan

// Notas que suenan ahora: índice del botón -> voz.
const held = new Map();

// Para pruebas y depuración desde la consola del navegador.
window.app = { engine, held, get current() { return current; } };

function setStatus(text) {
  els.status.textContent = text;
}

function unlockAudio() {
  // Los navegadores no dejan sonar hasta que la persona toca algo.
  if (engine.context.state !== "running") {
    engine.context.resume();
  }
}

function press(index, button) {
  if (!current || !current.buffers || held.has(index)) {
    return;
  }

  unlockAudio();

  held.set(index, engine.noteOn(current, index));
  button.classList.add("down");

  setStatus(`Reproduciendo: ${current.notas[index].etiqueta}`);
}

function release(index) {
  const voice = held.get(index);

  if (!held.delete(index)) {
    return;
  }

  engine.noteOff(voice);
  els.pad.children[index]?.classList.remove("down");
}

function releaseAll() {
  for (const index of [...held.keys()]) {
    release(index);
  }
}

function renderPad() {
  els.pad.replaceChildren();

  current.notas.forEach((note, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "key";

    const name = document.createElement("span");
    name.className = "note";
    name.textContent = note.etiqueta;
    button.append(name);

    if (index < KEY_LETTERS.length) {
      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = KEY_LETTERS[index].toUpperCase();
      button.append(badge);
    }

    // Eventos de puntero: valen para ratón, dedo y lápiz, y cada dedo
    // es independiente (se pueden tocar acordes).
    button.addEventListener("pointerdown", (event) => {
      event.preventDefault();
      press(index, button);
    });

    for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
      button.addEventListener(type, () => release(index));
    }

    // Sin menú contextual de pulsación larga.
    button.addEventListener("contextmenu", (event) => event.preventDefault());

    els.pad.append(button);
  });
}

async function selectInstrument(instrument) {
  releaseAll();

  const ticket = ++loading;
  current = instrument;

  els.select.value = instrument.id;
  els.pad.replaceChildren();
  els.pad.classList.add("loading");

  try {
    await engine.load(instrument, (done, total) => {
      if (ticket === loading) {
        setStatus(`Cargando ${instrument.nombre}… ${done}/${total}`);
      }
    });

  } catch (error) {
    if (ticket === loading) {
      setStatus(`No se pudo cargar ${instrument.nombre}: ${error.message}`);
    }

    return;
  }

  if (ticket !== loading) {
    return;
  }

  els.pad.classList.remove("loading");
  renderPad();

  setStatus(
    instrument.modo === "sostenido"
      ? `${instrument.nombre}: mantén pulsada la nota para que aguante`
      : `${instrument.nombre}: toca una nota`
  );
}

function fillSelect() {
  els.select.replaceChildren();

  for (const instrument of instruments) {
    const option = document.createElement("option");
    option.value = instrument.id;
    option.textContent = instrument.nombre;
    els.select.append(option);
  }
}

// ---------------------------------------------------------------- teclado

window.addEventListener("keydown", (event) => {
  if (event.repeat || event.ctrlKey || event.metaKey || event.altKey) {
    return;
  }

  const index = KEY_LETTERS.indexOf(event.key.toLowerCase());

  if (index < 0 || index >= els.pad.children.length) {
    return;
  }

  // Con el desplegable enfocado, las letras buscarían un instrumento.
  event.preventDefault();
  press(index, els.pad.children[index]);
});

window.addEventListener("keyup", (event) => {
  const index = KEY_LETTERS.indexOf(event.key.toLowerCase());

  if (index >= 0) {
    release(index);
  }
});

// Si la ventana pierde el foco con una tecla pulsada, el keyup no llega:
// se sueltan las notas para que no queden sonando.
window.addEventListener("blur", releaseAll);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    releaseAll();
  }
});

// ------------------------------------------------------------ mis samples

// Cada archivo de audio se convierte en una nota, por orden de nombre.
// (No se detecta su altura, como hace la versión de escritorio.)
els.own.addEventListener("click", () => els.ownInput.click());

els.ownInput.addEventListener("change", async () => {
  const files = [...els.ownInput.files].sort((a, b) =>
    a.name.localeCompare(b.name, undefined, { numeric: true })
  );

  els.ownInput.value = "";

  if (!files.length) {
    return;
  }

  releaseAll();
  setStatus(`Leyendo ${files.length} archivos…`);

  const notes = [];
  const buffers = [];

  for (const file of files) {
    try {
      buffers.push(
        await engine.context.decodeAudioData(await file.arrayBuffer())
      );
      notes.push({
        etiqueta: file.name.replace(/\.[^.]+$/, ""),
        bucle: null,
      });

    } catch {
      setStatus(`No se pudo leer ${file.name}; se omite.`);
    }
  }

  if (!notes.length) {
    return;
  }

  let own = instruments.find((i) => i.id === "mis_samples");

  if (!own) {
    own = { id: "mis_samples", nombre: "Mis samples", modo: "percusivo",
            liberacion: 0.12 };
    instruments.push(own);
    fillSelect();
  }

  own.notas = notes;
  own.buffers = buffers;

  selectInstrument(own);
});

// ---------------------------------------------------------------- instalar

let installPrompt = null;

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  els.install.hidden = false;
});

els.install.addEventListener("click", async () => {
  if (installPrompt) {
    installPrompt.prompt();
    installPrompt = null;
    els.install.hidden = true;
  }
});

// ------------------------------------------------------------------ inicio

els.select.addEventListener("change", () => {
  els.select.blur();
  selectInstrument(instruments.find((i) => i.id === els.select.value));
});

async function start() {
  try {
    const response = await fetch("instrumentos.json", { cache: "no-cache" });
    const data = await response.json();

    instruments = data.instrumentos;
    document.getElementById("version").textContent = `v${data.version}`;

  } catch {
    setStatus(
      "No se encontró instrumentos.json. Ejecuta " +
      "python -m tools.construir_web"
    );
    return;
  }

  fillSelect();
  await selectInstrument(instruments[0]);

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("sw.js").catch(() => {});
  }
}

start();
