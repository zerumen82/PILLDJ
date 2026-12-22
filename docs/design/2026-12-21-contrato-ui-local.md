# Contrato local de UI: servicios, coordinador y transporte Win32

Fecha: 21/12/2026. Deriva del [plan aprobado](2026-12-21-ui-nativa-y-biblioteca.md).
**Codec/API, named pipe, cliente Python y host opcional implementados. El cliente
visual nativo C++/Qt Quick existe como muestra limitada.** PyQt usa los servicios comunes y conserva su diseño.
La comunicación con el proceso de audio mantiene su puente Python privado.

## Estado ejecutable del bloque

- [protocol/framing.py](../../protocol/framing.py): framing little endian de
  32 bits, UTF-8/JSON incremental, límites configurados, EOF parcial rechazado y
  error terminal. Rechaza duplicados, versiones incompatibles y números no finitos.
- [backend/deck_service.py](../../backend/deck_service.py): carga/preparación y
  análisis en workers, descarte de generaciones antiguas, publicación y controles
  GAIN/EQ/volumen/pitch/transporte. No importa Qt y se prueba en intérprete separado.
- [backend/service.py](../../backend/service.py): propietario común de los dos
  servicios y del almacén de Hot Cues. La UI y el API operan sobre los mismos objetos.
- [backend/api.py](../../backend/api.py): `hello`, `get_state`, `load_track`,
  `set_control`, `transport`, `get_waveform`, `fx`, `performance`, `library_query` y
  `library` y `navigation` reales, sobre la misma cola de control.
- [FX](../../backend/fx_service.py) y [performance](../../backend/performance_service.py):
  asignación/cantidad/bypass/gestos, bancos/pads/loops/Vinyl/Slip/jogs y muestras
  sin Qt; los widgets delegan al mismo propietario.
- [Biblioteca/MIX](../../backend/library_service.py): catálogo en memoria,
  metadatos/escaneo/análisis y MIX con IDs/duplicados/orden persistido. La UI
  refleja el servicio; workers hacen disco y coordinador aplica resultados.

- [backend/coordinator.py](../../backend/coordinator.py): hilo único, FIFO acotada,
  timeout/cierre explícitos y aplicación de resultados independiente del polling Qt.
- [backend/controller.py](../../backend/controller.py): PLAY/CUE/SYNC, GAIN/EQ,
  pitch/volumen/crossfade, AUTOLOOP, FX, jogs, Hot Cues, Vinyl/Slip y Filter/FX
  MIDI a ese hilo sin esperar al event loop, también browse y LOAD.
- [Navegación](../../backend/navigation.py) conserva selección/orden de una vista
  propietaria. [Runtime MIDI](../../backend/controller_runtime.py) posee I/O y
  feedback en hilo propio; no depende del polling Qt.
- [backend/ipc.py](../../backend/ipc.py) y [cliente](../../protocol/client.py):
  JSON real entre procesos, una conexión externa activa, sesiones/reintentos acotados.
- [transporte Win32](../../protocol/windows_pipe.py),
  [host](../../backend/host.py) y [supervisor](../../backend/supervisor.py):
  reserva de endpoint antes de abrir dispositivos y parada explícita con evento local.

La consola actual conserva el backend en su proceso y se cierra con él. El hilo
coordinador es independiente de Qt. El host separado no importa Qt y sobrevive a
la pérdida del cliente. Carga/navegación y LEDs ya usan servicios sin Qt; la
presentación, preferencias visuales y consola remota nativa siguen por integrar.
Las acciones sin ruta extraída se registran en el host, nunca se anuncian como implementadas.

## Frontera y propiedad

El backend será propietario de motor, carga, análisis, catálogo, MIX, Hot Cues,
estado de FX y puerto MIDI. El frontend poseerá presentación, selección de filas,
foco y disposición de ventanas. Tener dos vistas no abrirá otro motor/puerto.

La named pipe local usa DACL del SID de inicio de sesión, rechazo remoto,
primera instancia y un máximo de una instancia. Se ha verificado acceso denegado
con un token que tiene deshabilitado ese grupo. No protege frente a procesos con
privilegios de administrador sobre la sesión. Los clientes usan derechos concretos
de lectura/escritura, sin GENERIC_WRITE. Ningún mensaje se procesa en el callback.
Fuentes: [seguridad de named pipes](https://learn.microsoft.com/en-us/windows/win32/ipc/named-pipe-security-and-access-rights),
[CreateNamedPipeW](https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-createnamedpipew).

El transporte usa I/O OVERLAPPED y espera la finalización de la cancelación antes
de liberar buffers/eventos. Una finalización que gana a la cancelación conserva
sus bytes; no se descarta para desincronizar el decoder.
[CancelIoEx](https://learn.microsoft.com/en-us/windows/win32/fileio/cancelioex-func).

Cada trama tiene una longitud de 32 bits little endian y JSON UTF-8. El límite
de mensaje y los tiempos están en configuración, con lectura incremental y rechazo
antes de reservar un tamaño no permitido. No se transfiere `pickle` al frontend.
La versión implementada es 1, con rechazo explícito de versiones incompatibles.

## Identidad y órdenes

Los mensajes usan `version`, `session_id`, `request_id`, `kind` y `payload`.
Una orden que actúe sobre una pista incluye `deck`, `track_id` y `generation`.
`track_id` es identidad de la carga en ejecución; no sustituye al hash persistente
de Hot Cues ni a los IDs de las entradas de MIX.

Una nueva solicitud de carga incrementa la generación del deck incluso cuando
se vuelve a cargar el mismo archivo. Un release antiguo nunca cambia una carga
nueva. Las pulsaciones momentáneas añaden un token y un propietario de gesto:
ratón, teclado o puerto/control MIDI verificado.

El estado separa `load.generation` —última petición— de `generation` y `track_id`
de la pista publicada. Mientras se prepara otra canción, la actual conserva su
identidad. Cambiar controles de canal no necesita una pista: GAIN/EQ/volumen/pitch
pueden ajustarse antes de cargar, y sus valores se conservan al publicar audio.

| Orden inicial | Semántica y conexión con código existente |
|---|---|
| `hello` | Identidad/versión desde branding, once capacidades reales, límites de biblioteca, rangos, modo integrado/separado y acciones MIDI extraídas. |
| `get_state` | Audio, carga/controles/FX/performance y resumen de biblioteca/progreso/checkpoint de MIX. Listas completas se consultan por páginas. |
| `transport` | Play/pause/seek/CUE según métodos reales de Deck; seek en segundos con validación y conversión al rate del motor. |
| `set_control` | Valores absolutos de controles con unidad y rango publicados por el backend. No recentra otros controles ni vuelve a enviar un pitch obsoleto. |
| `load_track` | Ruta local, deck y generación nueva. Prepara fuera del callback y conserva valores actuales de GAIN/EQ/volumen/FX aplicables. |
| `get_waveform` | Resumen real de la pista actual, duración y máximo de puntos. Rango temporal/beatgrid por esta orden siguen pendientes; no envía PCM por frame. |
| `fx` | Modo, asignación, cantidad A/B, bypass, press/release con token y OFF. |
| `performance` | Bancos, modos Vinyl/Slip, pads/jogs con token, loops y carga/retirada de muestras en worker. |
| `library_query` | Página de colección/carpeta/MIX desde datos reales ya preparados, sin I/O; revisión, búsqueda y límites por filas/bytes. |
| `library` | Importar/navegar carpeta, analizar/pausar/cancelar y añadir/mover/quitar MIX mediante los mismos servicios que usa Qt. |
| `navigation` | Publicar contexto de vista, seleccionar referencia y browse/LOAD sobre selección canónica. |

La superficie extraída incluye jogs/pads/asignación FX y biblioteca/MIX.
La onda publicada es el resumen
preparado del archivo, reducido como máximo a `deck.waveform_points`; el API no
recorre el PCM completo ni hace lectura de disco para atender `get_waveform`.

## Recepción, aplicación y errores

`accepted` significa validado y encolado. `applied` exige observación real del
estado aplicado por audio, con revisión/generación y marca temporal. La respuesta
actual del puente Python no basta por sí sola para afirmar que un callback ya
consumió una orden. El adaptador necesita demostrar esa correspondencia.

La capacidad `applied_ack` es **false** en este bloque. Las órdenes mutables
responden `accepted`; una consulta nueva obtiene el estado observado.
`requested_controls` son los valores solicitados al adaptador del motor, no
confirmaciones por petición. `requested_playing` conserva el getter de intención
del deck existente. `rendered_playing`, posición y RMS solo se publican cuando el
snapshot renderizado corresponde a la pista actual; antes son `null`.
`audio.running` informa por separado de la salida física.

Reutilizar un ID de petición con igual contenido devuelve su respuesta guardada
sin repetir la carga. Si cambia el contenido, devuelve `request_id_conflict`.
La historia está acotada por `backend.request_history_size` por sesión; no promete
idempotencia fuera de esa ventana. El cliente usa un ID nuevo para cada consulta
de estado. La caché copia respuestas para que el cliente no altere las guardadas.

La carga responde con estados separados de preparación, publicación, análisis y
fallo. Preparar audio no equivale a disponer de BPM/beatgrid. Un resultado de
análisis anterior se descarta sin sobrescribir la pista actual.

Los errores incluyen código estable, mensaje, request/deck/ruta/generación cuando
proceda. Un archivo ausente, datos no finitos, dispositivo inválido, cola llena o
versión incompatible no se convierten en éxito. No hay fallback silencioso a
otro dispositivo o a un motor dentro del proceso visual.

## Colas, refresco y memoria

Separar cola fiable de órdenes y canal de último estado. Press/release, pasos de
encoder y cargas conservan orden; los valores absolutos solo se pueden sustituir
antes de una barrera de gesto/carga. Saturación se informa y reconcilia, sin
retener gestos indefinidamente ni bloquear el callback esperando al frontend.

La UI recibe posición/estado con reloj de audio y revisión. Una sesión perdida
invalida la telemetría y debe mostrarse como desconectada, sin avance inventado.
Las ondas se cachean por carga/rango/resolución; no viajan otra vez sin cambios en
cada snapshot. Si JSON no basta, añadir buffer binario con formato y propiedad
explícitos, después de medir. SharedMemory PCM existente permanece privada del backend.

El backend conserva una sola autoridad sobre MIX, FX y catálogo. La colección
general está en memoria del servicio y Qt conserva una cache de presentación de
entries inmutables. SQLite guarda análisis/MIX, sin nueva tabla de colección.

## Compatibilidad y secuencia de implementación

1. Implementado y probado codec/validación incremental con librería estándar,
   límites, UTF-8 y mensajes truncados; ninguna dependencia instalada.
2. Extraídos carga, estado y controles sobre el motor actual. Probadas generación,
   cancelación y conservación de controles; confirmación por petición aún pendiente.
3. Conectadas las acciones extraídas de PyQt al mismo servicio; los cambios del API
   se reflejan en mandos sin reenviar valores viejos al cargar.
4. Implementada la ruta MIDI de las acciones extraídas y reflejo sin señales.
   FX/jogs/pads/Vinyl/Slip/Filter extraídos en la continuación; LEDs y navegación siguen en Qt.
5. Implementados transporte, cliente y supervisor. Probados bloqueo de Qt, cierre
   de cliente abrupto, reconexión, primera instancia, permisos, cola llena y cierre
   real del host/hijos. La continuación retira gestos momentáneos por conexión perdida.
6. Candidato C++/Qt Quick aceptado y conectado mediante HANDLE con derechos
   concretos, codec estricto y worker de control. [Alcance de la muestra](../../frontend-qt/README.md).
   Rust y migración completa siguen pendientes.

Esta especificación no amplía DSP, efectos, drivers ni dispositivos. Sus criterios
de aceptación y reversión siguen siendo los del plan principal.

## Evidencia del núcleo anterior (antes de añadir IPC)

- 236 tests verdes en 146,673 s:
  [suite completa](../../verification/2026-12-21-backend-full-suite.log).
- Pruebas de codec, carga real sin Qt, cancelación, controles preservados,
  versiones/Unicode/fragmentación, generación obsoleta, reintentos y reflejo en UI.
- [Verificación nativa final](../../verification/2026-12-21-backend-api-native-final.json):
  11 intercambios JSON enmarcados **dentro del proceso**, con salida física en el
  motor hijo. 1.356 callbacks, cero underflows; callback p95 2,362 ms y controles
  p95 7,546 ms. GAIN de B conserva 0,65 / +3,6 dB después de cambiar de canción;
  el motor devuelve reproducción real de la nueva generación y posición >0.
- La biblioteca sigue ofreciendo capacidad de 3→22 filas y geometría idéntica.
  [Captura](../../verification/2026-12-21-backend-api-native-final-overlay.png).

Ese ensayo anterior era interno al proceso. El bloque siguiente acredita IPC
entre procesos; cliente C++/Rust, nuevos mensajes físicos y build siguen pendientes.

## IPC y ciclo de vida verificados

- [Ensayo nativo final](../../verification/2026-12-21-ipc-native-final-v2.json):
  14 intercambios JSON por named pipe con cliente separado; 1.533 callbacks sin
  underflows. Callback p95 2,405 ms, controles→callback p95 5,095 ms y salida
  reportada por driver 23,492 ms. Son medidas diferentes; no se suman como garantía.
- RTT de peticiones del cliente por pipe: p95 1,239 ms, máximo 1,494 ms en esta
  muestra corta. `accepted` confirma recepción en control, no aplicación por petición.
- Pausa deliberada de Qt de 350,724 ms: el cliente completó tres órdenes mientras
  Qt estaba detenido, hubo 59 callbacks y posición real >0. El lote de 102,350 ms
  incluye 100 ms de espera intencional de QA; no es una latencia de transporte.
- Carga nueva de B conserva GAIN +3,6 dB, generación 2 y reproducción observada.
  Biblioteca 3→22 filas y coordenadas iguales antes/abierta/cerrada.
  [Captura](../../verification/2026-12-21-ipc-native-final-v2.png).
- [Host sin Qt con audio real](../../verification/2026-12-21-host-native-final.json):
  un cliente que termina de golpe no detiene la reproducción. Se reconecta al mismo
  PID 39516; posición 0,313→1,364 s y RMS real >0. Parada explícita en 0,282 s,
  exitcode 0 y salida comprobada de sus hijos de audio/análisis. MIDI no se abrió
  para conservar los puertos de la sesión del usuario.
- La primera prueba del host descubrió desconexión antes de ConnectNamedPipe.
  [Fallo conservado](../../verification/2026-12-21-host-native.json),
  [regresión roja](../../verification/2026-12-21-early-disconnect-red.log) y
  [corrección verde](../../verification/2026-12-21-early-disconnect-green.log).

La consola Qt conserva su UI y se cierra con su host integrado. El host opcional
no ofrece aún todos los controles de la mesa ni feedback LED independiente.
No se han instalado SDKs/paquetes ni compilado el EXE. La comparación C++/QML o
Rust/Slint, review independiente APPROVE, ASIO y sesión musical larga siguen pendientes.

El cierre de la consola retira los items de waveform y cierra sus plots antes de
su destrucción por Qt/GC. Una pasada completa detectó InfiniteLine ya destruida;
[log](../../verification/2026-12-21-ipc-full-suite-final.log),
[regresión de cierre](../../verification/2026-12-21-waveform-close-green.log).
No se cambia el render ni el aspecto de ondas durante reproducción.

Cierre de regresiones: **261 tests verdes en 153,742 s**,
[log completo final](../../verification/2026-12-21-ipc-full-suite-final-v2.log).
Ruff check/format:118archivos verdes; pip check sin dependencias rotas.

[Resumen de verificación y huellas de fuentes](../../verification/2026-12-21-ipc-summary.json).


## Continuación autorizada: FX, jogs y pads en servicios

El usuario indica «CONTINUA» tras presentar los pendientes del bloque anterior.
Se aplica el plan de extracción aprobado, conservando DSP y diseño:

1. Extraer selección/asignación/cantidad y gestos FX a servicio sin Qt; todos los
   selectores, bypass y parámetros actuales delegan al mismo propietario.
2. Extraer estado Vinyl/Slip, jogs y timeout de nudge; tokens por fuente y liberación
   antes de una carga. La vista solo refleja estado y transmite gestos del ratón.
3. Extraer bancos/gestos y carga de muestras del sampler; resultados aplicados en
   coordinador y flancos con identidad de gesto/pista. MIDI Hot Cue conserva su
   banco físico verificado, sin inventar bindings de LOOP/SLICER/SAMPLER.
4. Publicar las capacidades extraídas por JSON y liberar únicamente gestos de la
   conexión perdida. FX fijados/mandos permanecen; gestos momentáneos terminan.
5. Probar sin Qt, conservar regresiones de UI y verificar audio real/geometría.
   No instalar SDKs, añadir FX ni compilar el EXE. Mantener la sesión del usuario.

La extracción y conexión al protocolo están implementadas en fuentes. No se han
instalado SDKs, añadido efectos ni compilado el EXE. La consola visual sigue PyQt.

## Acciones FX y performance disponibles

Las dos órdenes nuevas usan `operation`, además de los campos indicados. Se
rechazan campos adicionales, booleanos en slots/números, bancos desconocidos y
tokens vacíos. `owner` no es un campo admitido; lo asigna el servidor por conexión.

| Orden / operation | Campos adicionales |
|---|---|
| `fx / mode` | `mode`: `hold` o `toggle` |
| `fx / assign` | `slot` desde 0 y `effect` del catálogo local; duplicados intercambian slots |
| `fx / amount` | `deck`, `value` normalizado 0–1 |
| `fx / bypass` | `deck`, `enabled` booleano |
| `fx / button` | `slot`, `pressed`; press devuelve `gesture_id`, release exige ese token |
| `fx / off` | Sin campos adicionales; conserva el comportamiento OFF actual |
| `performance / bank` | `deck`, `bank`: hotcue/loop/slicer/sampler |
| `performance / modes` | `deck` y al menos uno de `vinyl`, `slip`, booleanos |
| `performance / pad_press` | `deck`, `bank`, `slot`, opcional `clear`; Hot Cue/Loop/Slicer exigen `track_id` y `generation`; Sampler admite deck sin pista |
| `performance / pad_release` | `deck`, `slot`, `gesture_id` |
| `performance / jog_begin` | `deck`, `track_id`, `generation`, opcional `platter` booleano; devuelve token |
| `performance / jog_move` | Misma identidad, `gesture_id`, `turns` finito |
| `performance / jog_release` | `deck`, `gesture_id` |
| `performance / loop` | Identidad de pista y `command`: in/out/exit/toggle/step; step exige `delta` entero |
| `performance / load_sample` | `deck`, `slot`, `path` absoluta; devuelve `sample_generation` |
| `performance / clear_sample` | `deck`, `slot` |
| `performance / stop_sampler` | `deck` |

El banco de `pad_press` debe coincidir con el banco canónico del servicio.
Para Sampler, si se envía identidad de pista, se valida la pareja completa.
Un pad inválido puede no crear gesto: devuelve `gesture_id: null`; una muestra
vacía devuelve `needs_sample: true`, sin abrir diálogos desde el backend.
Toggle FX devuelve token nulo; su release no es necesario. Para un nuevo gesto
se usa otro request_id; repetir una petición retenida devuelve la respuesta
anterior y no reactiva un press que fue liberado por desconexión.

`get_state.fx` publica asignaciones, modo, selección, cantidades y bypass.
`decks[A/B].performance` publica banco/modos, slots pulsados, muestras cargadas,
generaciones, errores/cargas y voces observadas. `rendered_performance` contiene
Hot Cues en segundos, loop y flags jog/Roll/Slicer solo cuando el snapshot de audio
corresponde a la pista actual; antes es null. Estos getters no son ACK por petición.

El EOF, cierre o timeout de conexión retira sus gestos momentáneos en coordinador.
Un canal de lifecycle separado impide perder la retirada con la FIFO llena. El
listener espera su finalización antes de admitir otra conexión; el timeout deja
error explícito y la retirada pendiente, sin afirmar éxito. Los mandos y FX
fijados permanecen; nunca se liberan gestos de otra fuente. Cargar pista retira
gestos del deck; perder foco Qt limpia únicamente mouse y SHIFT visual.

Revisión de fuentes [APPROVE](../../verification/2026-12-21-gestures-review.md).
Las pruebas y límites finales figuran en [verificación](../verificacion.md).

Cierre: **278 tests verdes en 137,516 s**, Ruff check/format 119 archivos verdes,
pip check sin roturas. [Nativa final](../../verification/2026-12-21-gestures-native-final.json):
65 intercambios JSON, 154 callbacks sin underflows, geometría idéntica y todos
los checks de gestos/reconexión pasando. [Resumen y huellas](../../verification/2026-12-21-gestures-summary.json).
La primera suite encontró SHIFT marcado al perder foco; se conserva el fallo y
el ajuste tiene APPROVE suplementario. No hay build nuevo ni frontend nativo.

## Continuación autorizada: catálogo y MIX sin Qt

Tras «sigue», se ejecuta el siguiente bloque de extracción del plan aprobado.
Biblioteca/MIX comparten propietario con PyQt; el árbol, los proxies, la búsqueda
y selección siguen siendo presentación. Los resultados se reflejan por lotes;
orden remoto conserva selección/current por ID, incluso con filtro activo.
La colección es por sesión; solo MIX/análisis se guardan en SQLite como antes.

`library_query` acepta opcionalmente `scope` (collection/folder/mix), `text`,
`offset` entero no negativo, `limit` hasta library.query_page_size y `revision`.
Devuelve revision, mix_revision, scope, offset, next_offset, total y rows.
Cada fila tiene path/name/duration en segundos/bpm/note/status/error; MIX añade
id y order. Las rutas y valores proceden del catálogo preparado, sin leer disco.
Una revisión distinta devuelve stale_revision; repetir consulta requiere un
request_id nuevo. Si la página excede el límite real de trama, se acorta y ajusta
next_offset; si no cabe una sola fila devuelve response_too_large.

`library` usa operation y los campos de esta tabla:

| operation | Campos |
|---|---|
| add_files | paths: lote de rutas absolutas |
| import_folder | path: carpeta absoluta; escaneo recursivo en worker |
| browse_folder | path: carpeta absoluta; recursive booleano opcional |
| analyze | scope: collection/folder/mix |
| pause | paused booleano; termina el archivo en curso antes de pausar el siguiente |
| cancel | Sin campos adicionales; cancela proceso de análisis actual |
| mix_add | paths, mix_revision; destination opcional en orden canónico |
| mix_move | ids, destination en orden canónico, mix_revision |
| mix_remove | ids, mix_revision; no borra archivos físicos |

Los lotes JSON están limitados por scan_batch_size. Una mutación MIX necesita
revisión actual, IDs existentes y sin duplicados; la propia lista sí admite
varias filas para el mismo archivo, con IDs distintos. Los campos adicionales o
tipos inválidos se rechazan. La saturación del escáner devuelve busy sin cambiar
carpeta/generación/contador pendiente; errores de disco llegan por estado.

get_state.library informa progreso/generaciones, conteos, error, mix_revision y
saved_mix_revision. accepted confirma la operación de control; el checkpoint
observado confirma guardado. Un único escritor conserva el último snapshot
pendiente y el cierre espera flush o informa fallo, conservando el cierre de cues
y demás recursos. Una muerte abrupta del backend puede perder lo aún no guardado.

Cierre: **295 tests verdes en 130,720 s**, lint/format 122 archivos verdes,
pip check verde y [APPROVE](../../verification/2026-12-21-library-review.md).
[Nativa](../../verification/2026-12-21-library-native-v3.json): 137 intercambios,
1.625 callbacks/cero underflows; Qt detenido 1,388 s permite 240 callbacks y
MIX movido/restaurado/guardado. Flush de SQLite observado de 1,181 s: se mide
separado de RTT; no se promete guardado instantáneo. Biblioteca 3→22 filas y
geometría idéntica. [Resumen/huellas](../../verification/2026-12-21-library-summary.json).
Sin build ni SDK nuevos; navegación MIDI/carga por hardware y LEDs siguen en Qt.

## Continuación autorizada: navegación, LOAD y runtime MIDI

El bloque posterior extrae navegación/carga y feedback. Qt publica el orden real
de sus vistas y refleja la selección canónica. La publicación no reenvía índices
antiguos cuando Qt reanuda. Se conserva el comportamiento previo: browse mueve
colección y LOAD usa la pestaña activa. Cambiar MIX revalida el ID antes de cargar;
si falta, devuelve error, sin saltar a otra fila. El mapping del encoder físico
browse sigue sin verificar y no se activa.

La orden `navigation` admite estas operaciones:

| operation | Campos |
|---|---|
| publish | collection: rutas conocidas en orden visible; mix: IDs conocidos en orden visible; active: collection/mix |
| select | scope: collection/mix; key: referencia publicada o null |
| browse | delta entero; conserva límites de la vista de colección |
| load | deck A/B; devuelve la carga/generación aceptada o load:null sin selección |

No admite owner en el payload. El servidor usa el owner de conexión; no puede
reemplazar una vista de otro propietario. Desconectar retira solo su contexto.
La publicación es atómica; el conjunto completo debe caber en el límite de trama.
Para vistas nativas que lo superen falta diseñar publicación incremental, sin
convertir una página parcial en una lista completa. Qt publica localmente al
coordinador y no tiene ese transporte intermedio.

get_state añade navigation (selección/revisión/conteos/última carga) y controllers
(puertos conocidos, ciclos, hilo, errores y cierre). Runtime MIDI lee el último
snapshot canónico sin esperar la FIFO; discovery/send/shutdown ocurre en su hilo
I/O. Solo envía las rutas de feedback verificadas y deduplica tras envío exitoso.
Un bloqueo de driver no bloquea el coordinador/DSP; cierre informa error/timeout.
Esta capacidad semántica no certifica controles físicos no capturados.

Cierre: 306 tests verdes y [APPROVE](../../verification/2026-12-21-controller-review.md).
[Nativa final](../../verification/2026-12-21-controller-native-final.json) con
1.474 callbacks sin underflows, replay LOAD/FX procesado con Qt detenido y trece
mensajes recibidos en un sumidero mido de QA, incluidos OFF de cierre. No nueva
prueba física MIDI ni build EXE. [Huellas/resumen](../../verification/2026-12-21-controller-summary.json).
