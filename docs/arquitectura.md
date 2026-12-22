# Arquitectura de PILLDJ

Stack existente: Python 3.11+, PyQt6, numpy/scipy, soundfile, sounddevice, librosa,
pyqtgraph, mido/rtmidi e hidapi. Windows es el objetivo. La separación usa un
Python externo con torch/torchaudio y Demucs. No hay servicios remotos ni inferencia
en el proceso del reproductor.

```mermaid
flowchart TD
    CLIENT[Cliente separado, sin Qt] --> PIPE[Named pipe Win32 local]
    subgraph GUI[Proceso de la consola actual]
        UI[PyQt6: presentación] --> Q[Hilo coordinador, FIFO acotada]
        PIPE --> API[Hilo IPC y API JSON]
        API --> Q
        MIDI[MIDI verificado] --> ROUTE[Router de acciones extraídas]
        ROUTE --> Q
        UI --> NAV[Contexto de vista y selección canónica]
        NAV --> Q
        Q --> FEEDBACK[Último estado canónico]
        FEEDBACK --> IO[Worker de feedback y cierre MIDI]
        Q --> LOAD[Carga y resultados de análisis]
        LOAD --> Q
        Q --> BRIDGE[Adaptador privado del motor]
        Q --> SIGNAL[Señales Qt / valores sin reemitir]
        SIGNAL --> UI
    end
    LOAD --> ANALYSIS[Proceso de análisis local]
    ANALYSIS --> LOAD
    BRIDGE --> AUDIO[Proceso único de audio: Deck, DSP y mixer]
    AUDIO --> OUT[sounddevice OutputStream]
    AUDIO --> BRIDGE
    BRIDGE --> UI
```

El host opcional sin Qt aloja coordinador/API/servicios/MIDI extraído y abre su
motor hijo; el cliente visual nativo sigue pendiente. La consola actual permanece
integrada y no abre ese host adicional al arrancar. El PCM viaja por SharedMemory
privada del motor; el cliente externo recibe JSON y resúmenes de waveform.


## Identidad, recursos y configuración

- `branding.json`: nombre PILLDJ, subtítulo y nombres heredados de compatibilidad.
- `utils/resources.py`: recursos en fuentes o `_MEIPASS` de PyInstaller.
- `utils/identity.py`: identidad, variables preferidas/alias y carpeta de datos.
- `utils/config.py`: defaults JSON + merge recursivo del override. Audio inválido
  falla explícitamente. Reexporta `resource_path` para los consumidores existentes.
- `utils/migration.py`: copia aditiva de datos anteriores, sin sobrescribir datos
  PILLDJ ni borrar el origen. Omite enlaces/reparse points anidados.
- `ui/layout.py`: QSettings y copia de claves antiguas ausentes en el nuevo espacio.
- `PILLDJ.spec`: recursos, backend MIDI y metadatos de nombre del EXE Windows.

## Transporte y callback

`backend/service.py` es el propietario común de los servicios usados por PyQt.
Cada `backend/deck_service.py` coordina carga, análisis y controles del deck,
manteniendo las colas de resultados y la generación fuera del widget. El evento
de carga permite cancelar gestos de presentación/stems del widget; los resultados
se aplican antes de notificar a la vista. Los workers no modifican widgets.

Los servicios no importan Qt. `backend/coordinator.py` es un único hilo de control
con cola FIFO acotada; consume resultados aunque Qt no atienda eventos. En la
consola actual vive en el mismo proceso que Qt. `backend/api.py` ofrece once
órdenes sobre esos servicios. `backend/ipc.py` recibe JSON en otro hilo y lo
despacha al mismo coordinador; `protocol/client.py` permite clientes separados.
`protocol/windows_pipe.py` implementa bytes OVERLAPPED, primera instancia,
rechazo remoto y DACL de la sesión de inicio. Hay una conexión externa activa;
las sesiones/historias se retienen por límites y TTL para reconectar.

`backend/host.py` aloja opcionalmente los mismos servicios sin Qt y abre un solo
motor hijo. `backend/supervisor.py` se conecta al existente o inicia ese host con
ventana oculta. La pérdida del cliente no cierra el host; la parada explícita usa
un evento Win32 con la misma DACL y espera la salida real del PID. El endpoint
se reserva antes de audio/MIDI. La consola actual usa el host integrado y lo
cierra al salir; aún no es un frontend remoto completo. [Contrato y límites](design/2026-12-21-contrato-ui-local.md).

`create_audio_engine()` selecciona `ProcessAudioEngine` por defecto. El padre
conserva controles/datos de UI; `audio/remote_engine.py` abre un hijo Windows spawn
propietario de AudioEngine, Deck, DSP y PortAudio. Dos intérpretes separan GIL de
Qt y audio. Un hilo puente del padre intercambia controles y snapshots reales;
el hilo principal del hijo recibe IPC y publica en las deques locales del callback.
No hay fallback silencioso: `audio.execution_mode=in_process` es comparación explícita.

`audio/remote_protocol.py` comparte arrays inmutables mediante SharedMemory y
conserva identidad de AudioTrack/StemBank/BeatGrid/GestureToken entre mensajes.
Hay una copia inicial adicional de las muestras; no se copian pistas por bloque.
Los handles se cierran fuera del callback al retirarse arrays o parar el motor.
El pipe privado usa pickle únicamente entre nuestros procesos, nunca para leer
archivos externos ni tráfico de red. `audio/remote_state.py` aplica parámetros y
proyecta estado real en los decks de UI; no simula avance si se pierde el hijo.
Cambiar GAIN/EQ no vuelve a enviar un pitch anterior que deshaga SYNC.
Las colas notificadoras despiertan el puente al recibir transporte; MIDI y los
widgets notifican después de actualizar parámetros. Ese Event vive en el cliente,
nunca en el callback del hijo. `audio/timing.py` acota la petición WinMM Begin/End
a la vida del motor. El reloj de medidas/snapshots es QPC; GetTickCount64 de
monotonic en Python3.11 no sirve para resolver intervalos de pocos milisegundos.

`audio/engine.py` abre OutputStream. Antes de renderizar consume comandos de ambos
decks y las solicitudes SYNC, validando identidad de pistas. Mezcla y comprueba
finitud; ante error escribe silencio, conserva diagnóstico en memoria y aborta el
stream. La UI recoge/loguea ese contexto fuera del callback.

El DSP sigue siendo estéreo por defecto. El número de canales físicos del stream
puede ser mayor: `master_channels` enruta los canales de mezcla y el resto se
silencia. La selección de dispositivo prefiere entradas configuradas por nombre/API
antes del default del sistema. Con formato automático, prueba el número requerido
y luego la capacidad completa del dispositivo; esto permite WASAPI de cuatro
canales en la Inpulse 500 sin duplicar la mezcla en auriculares.

`audio/deck.py` prepara audio fuera del callback, mantiene datos inmutables e
interpola posiciones fraccionarias. CPython/deque conecta UI y audio: el callback
es el único consumidor y dueño de posición/estado de reproducción. Hot Cues usan
tokens y frames reales. Play/pause/seek/carga invalidan una escucha temporal según
su intención. Los puntos se restauran con la carga y los cambios por slot salen
del callback mediante una deque. Cada snapshot está asociado a su AudioTrack:
un callback de una pista anterior no publica puntos como si fueran de la nueva.
`JogGesture` guarda token, pista, objetivo de scratch, nudge con caducidad y
posición subyacente Slip. La interpolación usa índices válidos en ambos sentidos;
las transiciones entre estados mezclan brevemente con la última muestra real.
Los límites no envuelven la pista. SYNC rechaza gestos activos. La telemetría de
jog se toma en el callback y la verificación la lee después, sin I/O allí.
`utils/hotcues.py` identifica bytes SHA-256 en el worker de carga y mantiene
posiciones en segundos. Un worker único escribe JSON mediante temporal,
flush/fsync y reemplazo atómico. Qt solo recoge eventos y consulta memoria;
no hace I/O de cues en sus timers. El cierre detiene el stream, recoge los últimos
eventos y espera a las escrituras. No hay sincronización entre procesos.

`audio/mixer.py` publica estado inmutable de curva, asignación, inversión,
crossfade y master; interpola ganancias durante la rampa configurada.
`audio/effects.py` agrupa secciones SOS del EQ y filtra canales en una llamada;
mantiene delay con feedback y reverb. `audio/convolution.py` realiza convolución
FFT particionada con buffers preparados, cola continua y respaldo correcto ante
bloques variables. Se contrasta con convolución directa.
El estado FX activo/cantidad se publica en un snapshot, con rampas por efecto.
`audio/modulation.py` implementa Flanger, Tremolo, Gate y Crusher, con fase/historial
continuos entre buffers y reseteo al cargar pista. El catálogo no acepta nombres
sin procesador. Los cuatro slots UI son una asignación de ese catálogo, no su tamaño.
`audio/stems.py` mezcla cuatro arrays de fuentes reales; no ejecuta modelos.
`audio/beatgrid.py` consulta fase entre beats detectados sin extrapolar.

**Callback: sin locks, I/O, logging, lectura de archivos, Qt ni análisis pesado.**
Se usan arrays numpy; no se garantiza un sistema de tiempo real duro ni ausencia
de underflows para cualquier driver/carga. No hay preservación tonal independiente.

## UI

- `ui/main_window.py`: ventana, decks, presentación de eventos de carga, acciones
  de controladora y timers. Carga/análisis y GAIN/EQ/volumen/pitch/transporte usan
  los servicios comunes. Los cambios del API se reflejan bloqueando señales y
  antes de reaplicar mandos al cargar; no se recentran los potenciómetros.
- `ui/performance_pads.py`: Hot Cues 2×4; SHIFT de un solo uso con ratón, también
  teclado; suelta eventos momentáneos al perder foco.
- `ui/fx_launcher.py`: cuatro slots reasignables de ocho efectos, mandos A/B y
  propietarios de pulsaciones separados para ratón/controladora.
- `ui/mixer_widget.py`: EQ por deck, Canal/FX/Mezcla, faders, medidores y crossfader.
- `ui/library.py`: modelo/proxy Qt, rutas estables, metadata con soundfile y carga A/B.
- `ui/library_overlay.py`: traslada esa misma biblioteca a una capa hija sobre la
  consola. Un panel conserva su espacio en el splitter; apertura/cierre mantienen
  geometría, modelos y selección. Sin otro motor ni trabajadores duplicados.
  La capa conserva ondas y transporte real A/B; no ejecuta audio ni análisis.
- `ui/waveform.py`: datos y beats reales, playhead y seek; vista temporal/overview.
- `ui/power_meters.py`: RMS dBFS, con dibujo segmentado QPainter.
- `ui/controls.py`, `ui/jog_wheel.py`: superficies físicas y entrada de controles.
- `ui/theme.py`, `ui/skins.py`, `themes/default.qss`: paleta/métricas configuradas.

La barra de estado se crea al construir la ventana para evitar crecimiento tardío.
No hay medidores simulados, pistas prefijadas ni bancos operativos inexistentes.
Los workers no modifican widgets directamente.

El rediseño usa `ui/hardware.py`: subclases Qt con pintura de metal, goma, neón y
faders. Los materiales estáticos de paneles, teclas y discos se guardan en caché;
las lecturas conservan su origen real. Se prepara el primer frame nativo antes
de abrir PortAudio. EQ y medidores permanecen en la consola; SETUP abre ajustes
de FX/mezcla en un diálogo. Textura local en `themes/assets/`; parámetros visuales
en `appearance.hardware`. Esta versión aún no se ha compilado.

El estado de botones controla su emisión: checked/down/stored/confirmed, sin
luces de actividad fabricadas. Los colores por Hot Cue se resuelven desde config.
`ui/fx_launcher.py` expone un combo por slot, sincronizado sin señales recursivas
al restaurar/intercambiar. El DSP y los números MIDI se reutilizan sin cambios.
`ui/branding.py` renderiza/cacha el SVG a varios tamaños antes del stream; main
fija la identidad Windows por proceso y el spec referencia el ICO futuro.

## Workers y controladoras

`audio/performance.py` calcula regiones desde la rejilla y ejecuta voces inmutables
del sampler. Deck consume comandos loop/Roll/Slicer/AUTOLOOP y es dueño de la posición, región
y timeline subyacente. El render aplica módulo dentro de los límites y rampas de
borde configuradas. SYNC restringe candidatos de fase al loop; Slicer permite
solo tempo. El sampler suma dos bancos al master después del crossfader, antes
del control de finitud/clipping. No cambia la ruta física/PFL existente.

`backend/performance_service.py` posee bancos, tokens de pads/jog y modos Vinyl/Slip.
Sus workers leen/remuestrean muestras mediante Deck.prepare; el coordinador descarta resultados obsoletos y
valida duración, memoria, float32 inmutable y finitud antes de publicar al audio.
`ui/performance_pads.py` transmite gestos y refleja el servicio. `backend/fx_service.py`
posee asignación/selección/cantidad/bypass y gestos FX; la vista bloquea señales al
reflejar cambios. El foco libera solo mouse; cargar otra pista libera gestos del deck.
En IPC el owner se asigna por conexión y no es un campo del cliente. El listener
retira sus gestos con un canal de lifecycle que no se pierde con la FIFO llena;
espera esa retirada antes de admitir otra conexión, con timeout explícito. Solo
hay una retirada pendiente como máximo. FX fijados y cantidades se conservan.
`backend/library_service.py` posee catálogo/MIX y workers de metadata, escaneo,
análisis y persistencia. El coordinador aplica sus resultados sin necesitar Qt.
`ui/library.py` refleja entries inmutables por lotes; `ui/file_workspace.py` conserva
QFileSystemModel/proxies/selección y delega operaciones. Actualizar metadata no
reordena MIX; refrescar orden remoto conserva selección/current por ID y filtro.
La colección no es una tabla persistente nueva: se mantiene en memoria por sesión;
MIX y análisis reutilizan las tablas existentes, sin migración de SQLite.

`library_query` consulta colección/carpeta/MIX desde datos preparados sin I/O,
con revisión, offset y límite de filas/bytes. Una página obsoleta se rechaza; el
cliente comienza otra consulta con request_id nuevo. La orden `library` comparte
operaciones de importación/análisis/MIX con la vista. Las mutaciones MIX necesitan
su revisión actual, independiente de revisiones de metadata/progreso. get_state
solo añade resumen y saved_mix_revision; accepted no confirma guardado.

La cola de guardado conserva el último snapshot pendiente, con un único escritor.
El cierre termina workers, cancela análisis y espera flush. Un fallo del último
write se conserva incluso tras cerrar el canal de resultados y se propaga; el
backend cierra cues y demás recursos en finally. Un MIX guardado inválido permanece
sin habilitar edición, sin sobrescribirlo silenciosamente. La importación continúa
ante entradas/subcarpetas ilegibles y conserva su contexto de error.

`utils/library_store.py` guarda análisis y MIX en SQLite local con consultas
parametrizadas y conexiones cerradas por operación. Caché: ruta/tamaño/mtime,
parámetros y versión de análisis; valida resultados antes de reutilizarlos.

`utils/analysis.py` coordina un proceso spawn para librosa/Numba. En Windows baja
la prioridad de nuestros hijos a BELOW_NORMAL; no cambia procesos externos. El
proceso se termina al cancelar. Un semáforo fuera del audio limita a un cálculo
global por vez; los cache hits no lanzan otro proceso. El motor de audio usa su
proceso independiente. `freeze_support()` permanece en main; el futuro EXE requiere
su propio build/verificación, todavía suspendido.

`utils/stems.py` serializa trabajos GPU dentro de una instancia y gestiona proceso,
cache key, cancelación y lectura validada. `utils/stems_worker.py` se distribuye
como recurso independiente y lo ejecuta `.venv-stems`. Carga el checkpoint oficial
con checksum y allowlist concreta conservando `weights_only`; la inferencia es
local y fuera del callback. Los manifiestos se publican al terminar.

`controllers/manager.py` valida/traduce mappings. `backend/controller.py` encola
PLAY/CUE/SYNC, GAIN/EQ, volumen/pitch/crossfade, AUTOLOOP, FX, jogs, Hot Cues,
Vinyl/Slip y Filter/FX al coordinador desde
el callback MIDI, sin esperar a Qt. La cola llena se informa sin reenviar por otra
ruta. Los widgets reflejan valores bloqueando señales. `backend/navigation.py`
conserva el orden real publicado por una vista y su selección canónica. La carga
MIDI usa ese contexto sin esperar Qt y resuelve nuevamente el ID MIX antes de
cargar. La UI no devuelve una selección vieja al reanudar; borrar una fila no
debe causar que LOAD elija otra. Browse conserva el comportamiento previo sobre
colección, aunque MIX sea la pestaña activa; el LOAD usa la selección de esa pestaña.

`backend/controller_runtime.py` es el único propietario de discovery/feedback/
cierre MIDI/HID, también en el host sin Qt. El coordinador publica un dict nuevo
de estado canónico; el worker lo copia sin esperar su cola y envía solo mappings
de feedback verificados con deduplicación. MIDI I/O nunca se ejecuta en el
callback DSP ni en el coordinador. Un error de envío no se guarda como enviado;
el cierre intenta todos los puertos/HID y propaga errores/timeouts. Main ya no
conecta una señal Qt al envío LED. El estado/errores del runtime se ven en get_state.
El host sin Qt anuncia solo las acciones extraídas y registra las no soportadas.
`midi_handler.py` conserva el puerto origen; `hid_handler.py` lee en hilo propio.
El perfil Inpulse 500 es parcial, con gating por binding, 14 bits, encoders
relativos y ambos flancos cuando corresponda. La UI recibe señales Qt; el feedback
de LEDs se envía al cambiar estado, fuera de audio. `controllers/capture.py` pone
eventos en una cola y escribe JSONL incremental en un worker. No se activa una
binding física sin evidencia; ver [formato JSON](../controllers/mappings/README.md).

El mixer conserva GAIN/HIGH/MID/LOW y sus posiciones entre modos; reaplica los
valores canónicos del servicio al DSP seleccionado y detalla funciones en tooltips. La
rejilla física contiene únicamente cuatro filas permanentes por deck. AUX está
en el diálogo SETUP → EQ adicional; se habilita en cuatro bandas/Stems, sin
mostrar/ocultar grupos del panel principal. `HardwareButton` distingue off/ready/active: la
disponibilidad no equivale a reproducción. `PerformancePads.refresh` incluye
beatgrid, reproducción, jog, muestras y elegibilidad de OUT en su caché. Los
halos de leyendas son efectos Qt estáticos, ajenos al callback de audio.

`EffectsChain.process` omite cada FX con destino e intensidad actual cero. Una
rampa de salida aún audible termina antes de limpiar su estado y suspenderlo;
ningún eco almacenado debe reaparecer al reactivar. `clear_state` conserva
parámetros/coeficientes e invalida únicamente memoria del procesador. EQ continúa
fuera de esa suspensión. La versión UI y `QApplication.applicationVersion`
proceden de `utils.identity.APP_VERSION`, derivada de `branding.binary_version`.
