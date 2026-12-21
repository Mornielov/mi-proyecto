# Historial de cambios

La versión actual se define en `src/app_info.py`. Se sube cuando se cierra
un conjunto de cambios, y cada subida se anota aquí.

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
