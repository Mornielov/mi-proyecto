// Service worker: deja la aplicación funcionar sin conexión.
//
// `__VERSION__` lo pone tools/construir_web.py. Al cambiar la versión se
// descarga todo de nuevo y se borra lo antiguo.
//
// - Los samples nunca cambian bajo el mismo nombre dentro de una versión:
//   primero la copia guardada (así un instrumento ya usado carga al
//   instante y sin datos).
// - La página, el JS y el JSON: primero la red (para recibir las
//   actualizaciones en cuanto hay conexión) y, si no hay, la copia.

const CACHE = "mi-sound-lab-__VERSION__";

const SHELL = [
  "./", "index.html", "style.css", "app.js", "engine.js",
  "instrumentos.json", "manifest.webmanifest",
  "favicon.ico", "icons/icon-192.png", "icons/icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);

  if (request.method !== "GET" || url.origin !== location.origin) {
    return;
  }

  if (url.pathname.includes("/samples/")) {
    event.respondWith(
      caches.match(request).then((cached) => cached || fetch(request).then(
        (response) => {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(request, copy));
          return response;
        }
      ))
    );
    return;
  }

  event.respondWith(
    fetch(request).then((response) => {
      const copy = response.clone();
      caches.open(CACHE).then((cache) => cache.put(request, copy));
      return response;
    }).catch(() => caches.match(request))
  );
});
