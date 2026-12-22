# Selectores de pads y menús de archivos — bloque aprobado e implementado

## Petición del usuario

Siempre maximizada, más oscura y más parecida al hardware. Faltan los botones
de colores sobre los pads para seleccionar opciones. Optimizar el espacio para
menús de archivos. Se mantiene suspendida la compilación.

## Cambios de presentación autorizados

- Abrir con `showMaximized()` después de restaurar ajustes, antes del stream.
- Usar el espacio de la pantalla disponible, evitando reducir el diseño a una
  ventana fija 1280×720. La vista compacta queda como comprobación secundaria.
- Chasis más negro, reflejos de los jogs más contenidos, teclas y transporte de
  forma/acabado físico. Mantener etiquetas claras y estados de datos reales.
- Reservar la franja encima de cada banco 2×4 para los selectores de banco, y una
  zona de biblioteca/menús que no robe espacio a los mandos principales.

## Funcionalidad aprobada

El usuario respondió: «Sí: los cuatro bancos y el menú Archivo». Aprobación
explícita recibida el 20/12/2026. No volver a pedir autorización para este bloque.

El manual oficial distingue cuatro selectores por deck: HOT CUE, LOOP, SLICER y
SAMPLER. Al aprobar este bloque solo existía el motor HOT CUE; los cuatro bancos
ya están implementados. Mostrar nombres no implementa su función: no activar
selectores sin motor ni cambiarles el significado.

1. HOT CUE: conservar los ocho puntos, SHIFT, escucha momentánea y persistencia.
2. LOOP: bucles reales en el transporte, IN/OUT/salida y longitudes basadas en
   beats analizados. Desactivar acciones basadas en beat si no hay rejilla válida.
3. SLICER: ocho fragmentos de una ventana musical calculada desde la rejilla,
   disparo momentáneo y vuelta al timeline musical. Sin rejilla no hay Slicer.
4. SAMPLER: ocho slots que cargan archivos locales, reproducen muestras reales y
   mezclan con el master. Carga/lectura fuera del callback; límites y niveles en config.
5. Archivo: añadir archivos, importar carpeta de audio en worker, cargar A/B y
   salir. Menú y botones llaman las mismas acciones. La biblioteca debe conservar
   rutas correctas tras búsqueda/ordenación y descartar duplicados.

No se propone instalar paquetes/modelos, añadir servicios de red ni cambiar
drivers. MIDI de cada banco solo se activa con bytes/protocolo y validación
correspondientes; no se presume captura física ya existente para esos modos.

## Aceptación

Regresiones por banco, límites, interacción entre seek/SYNC/jog/Slip/cambio de
pista, continuidad y coste del callback. Lectura de archivos fuera de audio;
prueba real de los bancos, captura maximizada, lint y bitácora. Compilar solo
cuando el usuario vuelva a autorizarlo. Review independiente APPROVE pendiente.

Fuente: [manual oficial Inpulse 500](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse500/DJControl_Inpulse_500_User_Manual_EN.pdf),
especificaciones y descripción de decks/pads. La función depende del software;
PILLDJ debe documentar su propio comportamiento y límites.

## Cumplimiento e impacto

AGENTS.md exige plan aprobado, NO FAKE, parámetros configurables, cómputo local
y callback sin I/O/locks. La aprobación anterior cubre el bloque. Los bancos
usarán samples y beats reales; carga/importación en workers. Se conservan Hot Cues,
scratch/Slip, MIDI actual y FX. Beneficio: selectores y archivos operativos en la UI
hardware que pidió el usuario; regresiones protegen los flujos existentes.

## Seguimiento de implementación

No hay herramienta de tareas CLI disponible; esta lista mantiene el seguimiento.

- [x] Aprobación de los cuatro bancos y Archivo; apertura maximizada.
- [x] Rojo: transporte loop/slicer, sampler y biblioteca con archivos reales.
- [x] Verde: `audio/performance.py`, `audio/deck.py`, `audio/engine.py`, configuración.
- [x] UI: `ui/performance_pads.py`, `ui/main_window.py`, menús/importación en `ui/library.py`.
- [x] Regresiones completas, lint, ejecución maximizada y evidencia de audio.
- [x] Documentación, bitácora y límites MIDI.
- [ ] Build suspendido por el usuario; review independiente APPROVE pendiente.


## Implementación y límites actuales

`audio/performance.py` y comandos de Deck implementan regiones, timeline Slicer y
voces one-shot. Los bancos del ratón y Archivo están conectados; las muestras se
cargan en worker y la carpeta se importa por lotes. La referencia primaria es la
ventana maximizada del monitor disponible, no una captura recortada a 1280×720.

150 regresiones verdes y Ruff/format verdes (73 archivos). Evidencia ejecutada:
[reporte nativo](../../verification/banks-native.json),
[captura real maximizada](../../verification/banks-native.png) y
[menú Archivo real](../../verification/banks-native-archivo.png).
El audio nativo usa Realtek; los controles MIDI nuevos de banco/loop aún no se
han capturado/certificado. Biblioteca y muestras son de sesión; cues persisten.
No se compiló este bloque. No se afirma review APPROVE.
