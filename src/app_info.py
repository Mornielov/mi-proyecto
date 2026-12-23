"""
Datos generales de la aplicación: nombre y versión.

POR QUÉ ESTÁN AQUÍ, EN UN SOLO SITIO
------------------------------------
El nombre del proyecto es provisional y se muestra en varios lugares
(título de la ventana, encabezado, textos de consola, diálogos de
guardar y cargar). Si estuviera escrito a mano en cada uno, renombrar
el proyecto obligaría a buscar y reemplazar en todos los archivos, y es
fácil olvidarse de alguno.

Con estas constantes, el resto del código importa APP_NAME y APP_VERSION
en lugar de repetir el texto. Para cambiar el nombre definitivo, o subir
de versión, basta con editar este archivo.

Los textos de ayuda del código (docstrings y comentarios) evitan
mencionar el nombre a propósito: así tampoco hay que mantenerlos.

La versión se sube cada vez que se cierra un conjunto de cambios y se
anota en CHANGELOG.md. No confundir con la "version" que llevan dentro
los archivos de proyecto (.json): esa es la del formato del archivo y
solo cambia cuando cambia la forma de guardar los datos.
"""

APP_NAME = "Mi Sound Lab"

APP_VERSION = "0.11.0"
