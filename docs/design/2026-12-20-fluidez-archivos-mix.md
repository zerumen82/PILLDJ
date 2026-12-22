# Fluidez de audio, archivos, análisis por carpeta y MIX — plan aprobado

Aprobación explícita: «Sí: primero fluidez/audio, después archivos y MIX
(recomendado)». Se implementa en ese orden, manteniendo suspendido el build.

## 1. Petición y criterios

El usuario exige respuesta muy fluida y ligera al pinchar; navegar por discos y
carpetas; listar los audios de la carpeta seleccionada; analizar una carpeta para
obtener BPM y demás datos; mantener los valores de los mandos al cargar un tema;
y una opción MIX donde arrastrar canciones y reordenarlas para preparar la sesión.

MIX es una lista manual ordenada de preparación. El diseño mantiene la consola
hardware aprobada, los cuatro mandos GAIN/HIGH/MID/LOW y Loop Roll/AUTOLOOP.
El bloque anterior de ocho FX sigue propuesto, sin aprobación implícita.

## 2. Reglas y alcance

AGENTS.md exige plan aprobado para funcionalidad nueva no trivial. El usuario
aprobó los bloques A/B/C en ese orden y después aprobó el aislamiento del motor
en otro proceso. El código descrito se ha implementado en fuentes; su evidencia
y los límites restantes se registran en docs/verificacion.md y memory.md.

Local-first, parámetros en config, sin instalaciones ni modelos nuevos. Usar
Python estándar, Qt, NumPy/SciPy y análisis ya disponibles. Callback sin I/O,
Qt, locks ni análisis; persistencia, decodificación y escaneo fuera de él.
Resultados reales y caché invalidada si cambia el archivo. Bitácora/evidencia,
review independiente pendiente; compilación suspendida hasta autorización.

## 3. Hallazgos verificados

- 1024 frames a 44,1 kHz equivalen a23,22ms por bloque. El stream no especifica
  `latency` y el entorno instalado devuelve `['high','high']` como defaults.
- En el sondeo actual no está enumerada la interfaz Hercules. Medir en Realtek
  no certifica el comportamiento de su driver ni de ASIO/WASAPI con la mesa.
- Ya se corrigió el cálculo de FX apagados: dos cadenas secas bajaron de11,14
  a0,68ms de mediana offline. Con cuatro FX activos seguían sobre10,54ms: una
  configuración de128frames no se puede prometer estable sin optimizar y medir.
- Reverb actual: convolución FFT del impulso completo en cada bloque. Evaluar
  particiones/buffers reutilizados si su coste limita los bloques pequeños.
- UI actual actualiza seguimiento cada50ms. Hay que medir la carga y latencia
  de interacción antes de aumentar frecuencia de waveforms/medidores.
- Biblioteca actual importa carpetas y lee duración en worker, pero no tiene
  árbol de discos, análisis masivo, caché persistente ni lista MIX.
- El análisis actual calcula BPM, beats, duración analizada y nota dominante.
  Esta última no es una tonalidad mayor/menor fiable; no cambiar su etiqueta.
- Carga desde Stems podía dejar EQ antigua bajo los mandos. Se reaplican los
  valores actuales de GAIN/EQ al mostrar nueva pista. Pitch, volumen y Filter/FX
  conservan valores. Son posiciones conocidas de UI/MIDI; no una lectura
  inventada de potenciómetros que todavía no hayan emitido datos.

## 4. Bloque A: fluidez y baja latencia medida

1. Instrumentar duración/carga del callback, underflows y latencia real reportada
   por el stream; presentar medidas reales en SETUP → Audio. Archivos:
   `audio/engine.py`, configuración/validación y `ui/mixer_widget.py`.
2. Separar petición de latencia (`low` o segundos) del tamaño de bloque. Probar
   512/256/128 y seleccionar un perfil estable en el dispositivo real. A44,1kHz,
   256frames son5,80ms y128 son2,90ms de bloque; no son latencia total ni garantía.
3. Medir costes con ambos decks, EQ/FX activos, sampler y operaciones de archivos.
   Preparar fuera del callback FFT/coefs/buffers; optimizar Reverb con convolución
   particionada si es necesaria, conservando cola, ganancia y muestras verificadas.
   Archivos: `audio/effects.py`, módulo DSP auxiliar si conviene, tests de audio.
4. Medir y ajustar refresco/repintado Qt; conservar superficies cacheadas y evitar
   tareas largas del intérprete en el hilo de UI. Archivos: `ui/main_window.py`,
   `ui/waveform.py`, `ui/power_meters.py`, config y verificación.
5. Prioridad de reproducción frente a escaneo/análisis. La cola de análisis se
   limita y permite pausar/cancelar. Sin cambiar drivers ni dependencias.

La latencia se acepta por medidas y estabilidad; no se mostrará «0ms» ni se
atribuirá una cifra de buffer a la respuesta total del hardware. Aplicar cambios
de dispositivo/buffer con un reinicio de audio explícito y verificado, preservando
la sesión. No reiniciar reproducción de forma oculta mientras el usuario mezcla.

## 5. Bloque B: discos, carpetas y análisis

- Navegador integrado en la región de biblioteca, con vistas Discos/Colección/MIX.
  Discos muestra unidades locales y carpetas mediante `QFileSystemModel` en
  lectura; la selección de carpeta lista sus audios a la derecha.
- La carpeta elegida se distingue de la colección acumulada. Incluir subcarpetas
  será una opción explícita; no rastrear un disco entero al abrir la aplicación.
  Respetar extensiones reales, rutas estables, permisos y puntos de reanálisis.
- Acción «Analizar carpeta»: cola cancelable/pausable con progreso, errores por
  archivo y actualización por lotes. Carga A/B y escucha siguen disponibles.
- Persistir metadatos/beatgrid en SQLite local (stdlib), con fingerprint de
  ruta/tamaño/mtime y versión/configuración del análisis. La base no se lee ni
  escribe desde audio. Un proceso de análisis de prioridad baja por vez; reutilizar
  el proceso por lote si reduce el coste de arranque y acotar su memoria.
- Reutilizar caché al cargar en decks. Cambios del archivo invalidan resultados;
  resultados de una carpeta/pista anterior no reemplazan la selección nueva.
- Mostrar BPM, duración, nota dominante y estado de análisis. Datos desconocidos
  siguen desconocidos. No deducir key mayor/menor ni escribir tags sin aprobación.

Archivos: ampliar `ui/library.py`; nuevo servicio de caché/cola en `utils/`;
integración con `utils/analysis.py`, carga de `ui/main_window.py` y persistencia
de `ui/layout.py`. Configurar lotes, concurrencia, caché y límites.

## 6. Bloque C: lista MIX

- Archivo → MIX abre/enfoca la vista MIX en la biblioteca, sin ocupar el área de
  decks. Arrastrar desde carpeta, colección o Explorador añade temas en orden.
- Reordenar filas mediante drag/drop y conservar orden manual al buscar/filtrar.
  Ruta e identidad de cada fila estables; permitir repetir un tema con entradas
  distintas. Cargar A/B desde MIX usa exactamente la canción seleccionada.
- Guardar/restaurar la lista y su orden localmente; archivos ausentes se indican
  y no se sustituyen. Quitar de MIX elimina la entrada, no el archivo de audio.
- BPM/duración/nota se reutilizan de la misma caché; el análisis no cambia el
  orden de la sesión. Guardado por worker/operaciones pequeñas fuera de audio.

Archivos: modelo/lista en `ui/` (separado de la tabla de colección), menú de
`ui/main_window.py`, integración `ui/library.py`, servicio de persistencia y tests.
No se añaden transiciones Automix a este bloque de preparación manual.

## 7. Impacto y riesgos

Se conserva el diseño aprobado y se aprovecha la región de archivos. Modelos y
servicios separados facilitan ampliar FX/PFL después sin acoplarlos a la lista.
El beneficio es reducir trabajo repetido, conservar el orden del set y priorizar
reproducción. La deuda se limita con fases y criterios medidos; no se promete
eliminar riesgos ni coste de mantenimiento.

Riesgos: latencia del driver y GIL, cambios de tamaño de bloque, nueva convolución,
discos lentos/desconectados, miles de archivos, errores de códec, caché obsoleta y
reordenación con selección múltiple/filtro. No instalaciones ni escaneo remoto;
rutas UNC o unidades remotas no se recorrerán automáticamente.

## 8. Verificación y secuencia propuesta

- [x] Requisito de posiciones de controles: regresión roja y corrección.
- [x] Revisar coste, defaults reales y biblioteca existente.
- [x] Aprobación del plan/orden de bloques A/B/C.
- [x] Rojo/verde de controles, transporte remoto, caché y modelos Qt.
- [x] Reverb: comparar convolución numérica y particiones entre bloques, cambio
  de pista/reset, silencio/colas y coste a tamaños pequeños.
- [x] Navegador/caché: carpeta real, subcarpetas, duplicados, cambios de
  selección y archivo, cancelación y metadatos reales persistidos/reutilizados.
- [x] MIX: archivos reales, drag externo/interno, duplicados,
  filtro, carga A/B, reinicio y rutas ausentes sin borrar archivos.
- [x] Prueba nativa Realtek durante reproducción con operaciones de biblioteca/
  análisis, latencia/carga reportadas y underflows medidos.
- [x] Lint/format, documentación y bitácora; suite de 201 más 32 dirigidas finales.
- [ ] Escucha musical larga y medición física con la Inpulse conectada.
- [ ] Review independiente con APPROVE. Build sigue suspendido por el usuario.

Orden aprobado y ejecutado: A, luego B y C. El aislamiento posterior está en
[su plan aprobado](2026-12-20-aislamiento-audio.md). Las pruebas iniciales con un
solo intérprete incumplieron el margen pese a cero underflows; el primer prototipo
separado pasó con p95 3,34ms, bloque5,80ms y driver23,49ms en Realtek WASAPI.
El driver sigue limitando la salida. No hay certificación Hercules/ASIO ni escucha
musical prolongada en esa cifra. El proceso de análisis puede esperar bajo una
carga externa de CPU muy alta cuando `background_priority=true`.

Referencias técnicas: [latencia y callback de sounddevice](https://python-sounddevice.readthedocs.io/en/latest/api/streams.html)
y [QFileSystemModel: carga en otro hilo](https://doc.qt.io/qt-6/qfilesystemmodel.html).
