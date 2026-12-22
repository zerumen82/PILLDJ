# Desarrollo y verificación de PILLDJ

## Navegación/carga y feedback fuera de Qt: 21/12/2026

**306 tests verdes en 900,039 s**
([suite final](../verification/2026-12-21-controller-full-suite-final.log)).
La pasada previa pasó 305 tests en 883,725 s, antes de añadir la regresión de
notificación tardía. SQLite de la suite final usa una ruta temporal aislada:
[registro](../verification/2026-12-21-controller-suite-isolation.json).
No se atribuye la diferencia frente a otras suites a una causa sin medirla.
Ruff check/format: 126 archivos verdes; pip check verde y compileall sin errores.
[APPROVE independiente y suplementario](../verification/2026-12-21-controller-review.md).

```powershell
.\venv\Scripts\python.exe verification\verify_library_session.py verification\controller-check.json --overlay --library-api --controller-runtime
```

[Nativa final](../verification/2026-12-21-controller-native-final.json):
1.474 callbacks/cero underflows; callback p95 2,415 ms/máximo 3,388 ms,
control→callback p95 5,911 ms, RTT de pipe p95 1,373 ms sobre 82 intercambios.
Salida Realtek WASAPI informada 23,492 ms; cierre 0,136 s/hijo exit 0. Biblioteca
3→22 filas y consola de geometría idéntica. [Captura inspeccionada](../verification/2026-12-21-controller-native-final.png).

Con Qt sin eventos 31,360 ms, el replay de bytes capturados de FX/LOAD produjo
7 callbacks, cargó B generación 2 desde el ID MIX correcto y emitió feedback OFF.
Trece mensajes mido se recibieron en un sumidero de QA: todos desde el hilo I/O,
incluidos cuatro OFF al cerrar. **No se abrieron puertos MIDI físicos**; esto
verifica ruta/protocolo y no una nueva comprobación de luces o botones de la mesa.
El encoder browse permanece sin verificar y desactivado; mappings JSON intactos.

La captura anterior detectó «Cargando…» tras pista lista: una señal Qt encolada
llegaba después de presentar resultados. [Rojo determinista](../verification/2026-12-21-controller-late-load-red.log),
[seis regresiones verdes](../verification/2026-12-21-controller-late-load-green.log)
y aprobación suplementaria del reviewer. El evento presentado ahora registra su
generación y la señal tardía no modifica la etiqueta. Se conserva la
[pasada anterior](../verification/2026-12-21-controller-native.json).

Los tests también cubren envío bloqueado sin detener control, deduplicación,
fallo de envío sin falso ACK y cierre fallido intentando los demás puertos/HID.
El helper de verificación física observa por cola las acciones ya encoladas,
sin duplicarlas en Qt; su sesión física nueva queda pendiente. No ASIO ni sesión
musical larga certificados, ni nuevo SDK/build. El EXE continúa suspendido.

## Biblioteca y MIX en servicios sin Qt: 21/12/2026

**295 tests verdes en 130,720 s**
([suite completa](../verification/2026-12-21-library-full-suite.log)). Ruff check
y format: 122 archivos verdes; pip check sin dependencias rotas y compileall sin
errores. [Reviewer independiente: APPROVE](../verification/2026-12-21-library-review.md).

La prueba cubre metadata real sin Qt, páginas/revisiones y límites por bytes,
persistencia/orden/duplicados/MIX tras reinicio, errores de lectura/subcarpetas,
cola llena sin mutación, flush fallido al cerrar, cancelación real de análisis,
reflejo Qt con selección/current por ID y cliente separado usando SQLite temporal.
Logs de pasos: [31 UI/servicios](../verification/2026-12-21-library-ui-green-v2.log),
[31 integración](../verification/2026-12-21-library-integration.log) y
[26 fronteras](../verification/2026-12-21-library-boundaries.log).

```powershell
.\venv\Scripts\python.exe verification\verify_library_session.py verification\library-check.json --overlay --library-api
```

[Nativa final válida](../verification/2026-12-21-library-native-v3.json):
137 intercambios JSON entre procesos; catálogo, MIX y análisis usan API/servicio.
MIX conserva cuatro IDs y el duplicado; orden manual/API y persistencia coinciden.
Qt permanece sin eventos 1,388 s: 240 callbacks y MIX movido/restaurado/guardado
con checkpoint observado. Pasada completa: 1.625 callbacks/cero underflows,
callback p95 2,277 ms/máximo 2,710 ms, control→callback p95 10,849 ms,
RTT de peticiones p95 1,332 ms y driver 23,492 ms. Son medidas diferentes.
Cierre 0,121 s/hijo exit 0. Biblioteca 3→22 filas y coordenadas idénticas antes,
abierta/cerrada; [captura inspeccionada](../verification/2026-12-21-library-native-v3-overlay.png).

Los primeros ensayos imponían 200/700 ms al guardado y fallaron:
[inicial](../verification/2026-12-21-library-native.json),
[v2](../verification/2026-12-21-library-native-v2.json) y
[diagnóstico con stacks](../verification/2026-12-21-library-native-diagnostic.json).
El hilo estaba en sqlite3.commit, con API/audio activos. El helper final espera
el checkpoint dentro del plazo del cliente y mide el coste: flush observado
1,181 s y 0,092 s. Esto evidencia I/O lento, no una dependencia de Qt ni RTT de pipe.
`accepted` no confirma guardado; consultar saved_mix_revision. No se modificó
producción para hacer pasar el tiempo de QA.

Un nuevo test IPC escribió por error dos filas QA en MIX por defecto. Se retiraron
solo sus IDs/rutas exactos, restaurando el estado previo vacío; la prueba quedó
aislada antes de repetir: [auditoría](../verification/2026-12-21-library-test-isolation-repair.json).
Los fallos iniciales de test y conexión clicked(bool) se conservan en
[log inicial UI](../verification/2026-12-21-library-ui-green.log).

No se abrió MIDI ni se instaló/compiló nada. El ensayo usa salida física Realtek
WASAPI y WAV identificados de QA; no certifica ASIO, nueva captura MIDI, sesión
musical larga ni recursos totales/FPS. Navegación MIDI/LEDs y frontend nativo siguen
pendientes. La suspensión del build de distribución se mantiene.

## Servicios FX/performance y gestos por conexión: 21/12/2026

La continuación del [contrato](design/2026-12-21-contrato-ui-local.md) extrae
FX/jogs/pads/Vinyl/Slip/Filter y las muestras a servicios sin Qt, compartidos por
ratón, MIDI verificado y JSON. No se modifican DSP, paleta ni mappings físicos.

Integración: **54 pruebas verdes en 31,877 s**
([log](../verification/2026-12-21-gestures-integration.log)). Incluye muerte abrupta
de proceso cliente, identidad de pista/token, reconexión/replay, saturación,
sampler sin pista y errores asíncronos observables. La primera suite completa
encontró SHIFT marcado tras perder foco; el [fallo](../verification/2026-12-21-gestures-full-suite.log)
se conserva. Corregido sin liberar MIDI/RPC; **19 dirigidas verdes en 17,156 s**
([log](../verification/2026-12-21-gestures-focus-fix.log)).

[Reviewer independiente: APPROVE y aprobación suplementaria](../verification/2026-12-21-gestures-review.md).
Ejecutó 51 y 26 pruebas focalizadas más dos del ajuste final; lint y formato verdes.
La revisión corresponde al bloque de fuentes, sin certificar el EXE histórico.

Cierre tras corregir SHIFT: **278 pruebas verdes en 137,516 s**
([suite final](../verification/2026-12-21-gestures-full-suite-v2.log)). Ruff check
y format: 119 archivos verdes; pip check sin dependencias rotas y compileall sin
errores. [Resumen/huellas](../verification/2026-12-21-gestures-summary.json).

```powershell
.\venv\Scripts\python.exe verification\verify_performance_backend_session.py verification\gestures-check.json
```

Ejecuta Qt nativo maximizado y cliente separado por pipe con endpoint de QA.
Usa audio sintético identificado, análisis BPM/beats real, cues/SQLite aislados y
salida física; no abre MIDI. Comprueba Hot Cue, Loop Roll, Slicer, sampler en B sin
pista, flancos jog con Qt sin eventos, foco, caída del cliente y token obsoleto
tras reconexión. FX fijados/mandos permanecen; los gestos momentáneos terminan.
Compara geometría exacta y guarda PNG/JSON/WAV de fragmentos distintos del master,
sin atribuir al WAV una grabación continua ni medir audio captado de la sala.

Primera [pasada nativa válida](../verification/2026-12-21-gestures-native-v2.json):
67 intercambios, 159 callbacks y cero underflows; callback p95 0,751 ms,
control→callback p95 9,344 ms, RTT de peticiones p95 1,160 ms. El probe incluye
esperas deliberadas de QA y queda excluido del RTT: Qt sin eventos 85,107 ms,
15 callbacks y jog aplicado/retirado. Driver Realtek WASAPI informa 23,492 ms;
parada 0,122 s/hijo exit 0. Geometría idéntica, captura inspeccionada.

El [primer intento](../verification/2026-12-21-gestures-native.json) falló en el
helper al consultar un atributo inexistente antes de abrir audio. Se corrigió el
helper a beatgrid.frames y apertura explícita; no fue necesario modificar DSP.
Ninguna pasada certifica ASIO, nuevo MIDI físico, sesión musical larga, FPS o
recursos globales. Navegación/catálogo/MIX/LEDs y frontend nativo siguen pendientes.
El build de distribución permanece suspendido por el usuario.

[Nativa final](../verification/2026-12-21-gestures-native-final.json) tras el ajuste
de foco: 65 intercambios, 154 callbacks/cero underflows; callback p95 0,874 ms y
máximo 1,016 ms, control→callback p95 9,686 ms, RTT p95 1,148 ms (excluye probe).
Qt sin eventos 85,208 ms permite 15 callbacks y aplicar/retirar jog. Driver
23,492 ms; cierre 0,122 s/hijo exit 0. Todos los checks de gestos, reconexión,
sampler y geometría exacta pasan. WAV final: 0,180 s de fragmentos distintos del
master, con pico 0,0116; no es una grabación continua. [Captura final inspeccionada](../verification/2026-12-21-gestures-native-final.png).

## Coordinador, MIDI parcial e IPC Win32: 21/12/2026

Suite completa tras todas las correcciones: **261 tests verdes en 153,742 s**.
[Log final](../verification/2026-12-21-ipc-full-suite-final-v2.log).
Ruff check/format verdes en 118 archivos y pip check sin dependencias rotas.
[Resumen de fuentes, huellas y límites](../verification/2026-12-21-ipc-summary.json).

El [contrato actualizado](design/2026-12-21-contrato-ui-local.md) documenta el
hilo de control, cliente JSON separado, permisos por sesión y host opcional sin Qt.
La consola conserva el tema/geometría y las acciones aún alojadas en Qt.

```powershell
.\venv\Scripts\python.exe verification\verify_library_session.py verification\ipc-check.json --overlay --ipc
.\venv\Scripts\python.exe verification\verify_host_session.py verification\host-check.json verification\ipc-check-files\deck-A.wav
```

La segunda prueba no abre MIDI y usa una fixture identificada, sin tocar los
puertos de la sesión existente. El host reserva un endpoint de QA independiente.
[Ensayo IPC](../verification/2026-12-21-ipc-native-final-v2.json): 14 solicitudes
entre procesos; RTT de pipe p95 1,239 ms, máximo 1,494 ms en esta muestra. Un
bloqueo de Qt de 350,724 ms permite completar tres órdenes y 59 callbacks.
1.533 callbacks totales/cero underflows; callback p95 2,405 ms, control→callback
p95 5,095 ms y salida informada 23,492 ms. Las medidas del puente privado de audio
no equivalen al RTT de esta API. Timer UI p95 31,369 ms, sin acreditar FPS.
La biblioteca sigue 3→22 filas y la consola conserva sus coordenadas.

[Host con audio físico](../verification/2026-12-21-host-native-final.json):
misma instancia tras un cliente que termina abruptamente, audio/posición/RMS
reales, parada explícita 0,282 s, exitcode 0 y salida comprobada de sus hijos.
La primera pasada descubrió un cliente desconectado antes de ConnectNamedPipe:
[fallo](../verification/2026-12-21-host-native.json),
[regresión roja](../verification/2026-12-21-early-disconnect-red.log),
[verde](../verification/2026-12-21-early-disconnect-green.log).

Una pasada completa posterior encontró destrucción tardía de InfiniteLine en
ventanas cerradas; se conserva el [log abortado](../verification/2026-12-21-ipc-full-suite-final.log).
El cierre ahora retira items/cierra plots antes del GC y detiene polling tardío:
[rojo](../verification/2026-12-21-waveform-close-red.log),
[ocho regresiones verdes](../verification/2026-12-21-waveform-close-green.log).

No se ha instalado nada ni compilado el EXE. No acredita nuevo hardware MIDI,
ASIO, tiempo real duro, sesión larga ni frontend C++/Rust. FX/jogs/pads y LEDs aún
pasan por Qt; la consola integrada se cierra con su host, el host separado permanece
solo ante pérdida de su cliente. Review independiente APPROVE pendiente.

## Servicios y API del backend: 21/12/2026

Suite completa: **236 tests verdes en 146,673 s**
([log](../verification/2026-12-21-backend-full-suite.log)). Servicios y codec se
importan y ejecutan sin Qt; PyQt utiliza esos mismos servicios. La prueba incluye
cancelación de cargas, IDs/generaciones, reintentos, Unicode, límites de memoria,
GAIN durante carga y reflejo de valores sin señales que los sobrescriban.

```powershell
.\venv\Scripts\python.exe verification\verify_library_session.py verification\backend-check.json --overlay --backend-api
```

El parámetro `--backend-api` usa peticiones/respuestas JSON con framing real
**dentro del proceso**, sobre el mismo backend que la ventana. No abre un listener.
[Resultado final](../verification/2026-12-21-backend-api-native-final.json):
11 intercambios, 1.356 callbacks, cero underflows; callback p95 2,362 ms y controles
p95 7,546 ms. Después de cargar otra canción, B conserva GAIN +3,6 dB y el snapshot
confirma reproducción/posición de la nueva generación. La biblioteca conserva
capacidad de 3→22 filas y geometría idéntica. Análisis con defaults BELOW_NORMAL.

La primera pasada se conserva, pero solo comprobaba GAIN y no exigía reproducción
de la nueva B. El helper final solicita PLAY explícitamente: el getter previo puede
reflejar el estado de la carga anterior hasta recibir un snapshot del hijo.
La prueba final comprueba el estado renderizado asociado a la nueva identidad.

El timer UI p95 fue 28,962 ms; no acredita presentación de frames ni 60 Hz. No
certifica todavía JSON entre procesos, permisos de pipe, nuevo MIDI físico ni
ASIO. Se mantiene la suspensión de build y el review independiente pendiente.

## Biblioteca desplegable: 21/12/2026

El [plan aprobado](design/2026-12-21-ui-nativa-y-biblioteca.md) incorpora la capa
de biblioteca en la UI PyQt actual. Suite completa: **211 tests verdes en
137,753 s** ([log](../verification/2026-12-21-overlay-full-suite.log)); Ruff/check y
format verdes en 93 archivos; pip check sin dependencias rotas. Sin build nuevo.

```powershell
.\venv\Scripts\python.exe verification\verify_library_session.py verification\overlay-check.json --overlay
```

La prueba abre una ventana maximizada y salida física, reproduce señales suaves
identificadas como fixtures y usa SQLite/Hot Cues propios de QA. Comprueba carga,
análisis, caché, MIX y geometría exacta de consola antes/durante/después de abrir.
La capacidad se calcula sobre la superficie de tabla recortada por sus ancestros,
no sobre un viewport que pueda conservar temporalmente su tamaño anterior.

[Pasada final con defaults](../verification/2026-12-21-overlay-default-final.json):
1.566 callbacks, cero underflows, callback p95 2,490 ms; controles p95 6,666 ms;
capacidad de 3 a 22 filas a 1920×1009 y geometría idéntica. El timer UI p95 fue
34,403 ms; no es un dato de FPS ni una certificación de 60 Hz. La salida Realtek
WASAPI informa 23,492 ms. No certifica ASIO ni una nueva prueba física de MIDI.

Antes de cambiar código se guardaron 102 archivos con huellas verificadas en
`verification/2026-12-21-ui-before-overlay/`. El baseline de fuentes anteriores
está en [ui-baseline.json](../verification/2026-12-21-ui-baseline.json). Las dos
pasadas nativas fallidas se conservan; el detalle y la corrección de las medidas
figuran en el plan. Build y review independiente APPROVE continúan pendientes.

## Rediseño visual: compilación suspendida

El bloque de cuatro bancos tiene prueba nativa de fuente con
`python main.py --verify-banks verification/banks-native.json`. Analiza dos WAV
de prueba, registra 16 Hot Cues, repite loops, dispara/libera Slicer y reproduce
Sampler con ambos decks pausados; comprueba STOP, importación recursiva y la
ventana maximizada contra el área disponible de su monitor. Prepara los estados
visuales antes de abrir PortAudio y captura el último estado real después de
parar el stream. El WAV es de snapshots, no grabación continua.

`verification/banks-native.json` pasó: 196 callbacks, cero underflows, tres archivos
sin duplicados y ventana maximizada dentro del área disponible del monitor.
Se guardaron pasadas1920×1129/área1920×1152 y1920×1009/área1920×1032. El primer pase no pasó
Slicer porque se buscaba frame0 antes del primer beat detectado: se conserva y se
corrige la secuencia para buscar un beat real y esperar al callback, sin alterar
la rejilla ni prefijar resultados. La suite y lint finales quedan en la bitácora.

El usuario rechazó la UI anterior el 20/12/2026. La versión hardware negro/neón
se ejecuta desde Python; no compilar ni presentar el EXE anterior como esa UI.
Diseño, capturas y límites: [hardware/neón](design/2026-12-20-hardware-neon.md).
Las capturas actuales usan Qt nativo Windows. En esta máquina Qt offscreen no
descubre fuentes del sistema y dibuja cuadrados; esas imágenes no sirven para
evaluar tipografía ni legibilidad. No se instalaron fuentes para el diseño.

150 regresiones pasaron en Windows tras los cambios de bancos y distribución. Los primeros
pases visuales detectaron underflows y se conservaron; consultar el último informe
de performance antes de afirmar audio fluido. Lint no sustituye esa comprobación.

## Etapa Inpulse física, ocho FX y jog (20/12/2026)

La suite actual tiene 122 pruebas, incluyendo bytes físicos capturados aplicados
al decoder/Qt/audio, escritura incremental de 10000 eventos, continuidad DSP,
scratch fraccionario inverso, nudge, Slip, release al perder foco, fuentes y
enrutado de master estéreo sobre un stream de cuatro canales. El primer pase
de la prueba de foco falló: Qt entregaba WindowDeactivate a `event`, no a
`changeEvent`. Se corrigió el receptor y la repetición completa pasó.

Prueba física: `inpulse-controller-live.json` pasó sobre la salida WASAPI real
de la mesa con 1613 callbacks y cero underflows; el usuario pulsó FX1–FX4 y los
efectos nuevos llegaron al DSP. `inpulse-fx4-release.json` añade el último release.
Una replay posterior de bytes capturados se etiqueta como regresión software,
sin atribuirle otra pulsación física.

`--verify-performance` prueba automáticamente ocho FX y transporte; no arma MIDI
físico. `--verify-controller` es una prueba explícita guiada y registra JSONL en
worker. Usa el perfil declarado por `verification.controller_profile` y puede
armar provisionalmente botones documentados para contrastarlos, sin cambiar la
certificación del perfil distribuido. Su éxito requiere pulsar y soltar los
cuatro botones y que los efectos hayan sido procesados por audio.

```powershell
.\dist\PILLDJ.exe --verify-performance verification\inpulse-performance-exe.json
.\dist\PILLDJ.exe --verify-stems verification\inpulse-stems-exe.json
.\dist\PILLDJ.exe --verify-controller verification\inpulse-controller-recheck.json
```

La última orden es interactiva y requiere la mesa conectada y cuatro pulsaciones;
las primeras dos son automáticas. Revisar selección de dispositivo/configuración
antes de reproducir la señal de prueba. La pasada de performance del EXE anterior
pasó; su pasada de stems falló por proceso de análisis sin resultado. Informes:
`verification/inpulse-performance-exe.json` e `verification/inpulse-stems-exe.json`.
Los resultados anteriores se conservan como históricos y no validan el rediseño.

## Etapa anterior: Hot Cues persistentes

La suite de esta etapa tiene 95 pruebas: incluye WAV/JSON reales, recuperación
con otro rate y nombre, borrado persistente, corrupción protegida, fallo real de
escritura/reintento, cambios por slot desde dos decks y cierre/reapertura de Qt.
Una primera ejecución completa encontró un bloqueo de archivo al cancelar el
análisis; el cierre ahora cancela/espera a los coordinadores y libera el archivo
antes del cálculo de features. La repetición completa pasó: 95 OK.

Para verificar recuperación entre procesos nativos se usa `--verify-fx` dos
veces, con el mismo `PILLDJ_CONFIG` y contenido de fixture. El reporte conserva
`restored_hotcue_frames`, `hotcue_frames`, las claves y los segundos leídos del
JSON real. Antes de medir nuevas pulsaciones borra los puntos mediante SHIFT.
Los frames restaurados en el segundo proceso deben coincidir exactamente con
los guardados por el primero, aunque las rutas WAV sean distintas.

`verification/cues-verify-config.json` dirige los metadatos de estas fixtures a
una subcarpeta separada bajo LOCALAPPDATA/PILLDJ y ajusta la ventana a 1280×720.
Resultados, huella y límites: `verification/final-hotcues-summary.json`.
Los reportes de etapas anteriores se conservan con sus resultados originales.

Reproducción completa de la comparación, después de compilar el EXE:

```powershell
$env:PILLDJ_CONFIG = 'D:\PROJECTS\PILLDJ\verification\cues-verify-config.json'
.\venv\Scripts\python.exe main.py --verify-fx verification\cues-python.json
.\verification\run_hotcue_native.ps1
```

Se reutilizan/copían bytes de fixtures, no datos de cues: cada proceso lee sus
puntos del almacén generado por las pulsaciones del proceso anterior. La opción
de reutilización rechaza muestras o rate distintos, incluida una prueba dedicada.

## Entornos

Windows y Python 3.11+. Usar `venv\Scripts\python.exe` para el reproductor y
`.venv-stems\Scripts\python.exe` para separación. Las versiones verificadas están
en `requirements-lock.txt` y `requirements-stems-lock.txt`; los mínimos/pines del
bloque autorizado están en sus archivos `requirements*.txt` correspondientes.
La GPU comprobada es RTX 3060 Ti 8 GB. Demucs/torch no forman parte del EXE.

Preparar o cambiar dependencias requiere permiso explícito. El renombrado reutiliza
los entornos existentes: no ejecuta instalaciones ni descargas.

## Comandos desde el directorio canónico

```powershell
Set-Location D:\PROJECTS\PILLDJ
.\venv\Scripts\python.exe -m unittest discover -s tests -v
ruff check --no-cache main.py audio backend controllers protocol ui utils tests
ruff format --check main.py audio backend controllers protocol ui utils tests
.\venv\Scripts\python.exe -m pip check
.\.venv-stems\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe -m PyInstaller --noconfirm PILLDJ.spec
```

Se usa unittest; no hace falta pytest. Ruff y PyInstaller ya estaban instalados.
El spec incluye config, branding, mappings, QSS, worker externo y backend rtmidi.
Los metadatos Windows ProductName/FileDescription/InternalName identifican PILLDJ;
la versión técnica Windows es 0.0.0.0, sin release semántico publicado.

## Prueba real de fuente o EXE

```powershell
.\venv\Scripts\python.exe main.py --verify verification\pilldj-python.json
.\dist\PILLDJ.exe --verify-fx verification\pilldj-console.json
.\dist\PILLDJ.exe --verify-stems verification\pilldj-stems.json
```

`--verify` carga/analiza/reproduce una señal conocida y comprueba recursos, UI,
callbacks, muestras y underflows. `--verify-fx` usa dos WAV y recorre selectores,
OFF/combinación, 16 Hot Cues, SYNC y la resolución configurada. `--verify-stems`
prepara/lee fuentes reales y recorre los tres modos. Sus parámetros de señal
pertenecen a `verification` y no se usan como metadata musical en producción.

Cada prueba genera informe JSON, PNG, WAV de entrada y snapshots del master con
duración/peak medidos. Los snapshots son **fragmentos, no grabación continua**.
Se abre un dispositivo físico; no sustituye una escucha humana, una prueba de
hardware MIDI/HID, un test ASIO ni una sesión larga con música.

Qt offscreen sirve para regresiones, pero en este equipo no enumera bien fuentes
y no equivale al layout nativo. La aceptación de 1280×720 se verifica también en
Windows nativo. El proceso de análisis corre separado y con prioridad reducida.

## Evidencia, historial y cierre

Las pasadas antiguas se conservan; pueden contener nombres y rutas anteriores.
No se reescriben sus hashes, JSON, WAV ni capturas. `memory.md` registra incidencias
reales y correcciones. La etapa actual se describe en `design/2026-12-20-hardware-neon.md`;
`final-pilldj-summary.json` corresponde al renombrado y se conserva como histórico.
No se presenta el bloque como aprobado por un reviewer independiente: esa revisión
sigue pendiente. Los checks verdes acreditan las pasadas ejecutadas, no toda carga
posible de Windows. Ver [estado](estado.md) y [renombrado](renombrado-pilldj.md).

## Neón, referencias EQ y luces de bancos (20/12/2026)

157 tests completos verdes en 76.591 s; tras ampliar dos regresiones de refresco,
19 dirigidos de bancos/EQ/config también verdes. Ruff check y format verdes.
`neon-native.json` pasó con 197 callbacks, cero underflows y 1.718 s de snapshots
reales en Realtek estéreo. La ventana nativa de 1920×1009 cabe en su monitor.

```powershell
$env:QT_QPA_PLATFORM='windows'
$env:PILLDJ_CONFIG=(Resolve-Path verification\neon-native-config.json).Path
.\venv\Scripts\python.exe main.py --verify-banks verification\neon-native.json
```

El reporte distingue la prueba física de audio y las capturas adicionales:
estas se toman después de detener PortAudio para no provocar underflows por la
exportación PNG. Reutilizan pistas/beatgrid reales, comandos de transporte y
buffers DSP. Comprueban LOOP disponible/activo, Slicer pulsado/liberado/pausado
y Sampler cargado/activo/STOP/vacío. No validan luces MIDI nuevas.

[Consola Hot Cues](../verification/neon-native.png),
[LOOP y SLICER](../verification/neon-native-loop-slicer.png),
[Slicer disponible](../verification/neon-native-slicer-ready.png),
[Slicer pausado](../verification/neon-native-slicer-paused.png) y
[reporte](../verification/neon-native.json). Compilación suspendida y revisión
independiente APPROVE pendientes.

## Panel EQ permanente (20/12/2026)

`fixed-eq-targeted-tests.log`: 25 tests verdes en 20.720 s. La nueva regresión
cuenta ocho mandos físicos y compara tamaño/posición en seis modos de ambos
decks. Usa ventana compacta fija para evitar que la animación de maximizado de
Windows altere el baseline del test; también verifica tamaño de ventana constante.
AUX se comprueba accesible y funcional en SETUP, con estado habilitado correcto.

`fixed-eq-native.json`: prueba real maximizada de 1920×1129; 194 callbacks y cero
underflows. Las capturas de Tradicional/Isolator/cuatro bandas tienen ocho mandos
de 60×60 en coordenadas idénticas. Los cambios de modo/capturas se realizan tras
detener PortAudio, usando la UI y el DSP reales. [Captura Isolator](../verification/fixed-eq-native-eq-isolator.png).
Compilación suspendida y revisión independiente APPROVE aún pendientes.

## FX apagados y versión visible (20/12/2026)

165 pruebas completas verdes en 82.294 s. Cinco regresiones nuevas comprueban
que procesadores reales no se llaman en seco, solo corre el seleccionado,
termina la rampa, no reaparece audio viejo de Delay/Reverb y el EQ sigue activo.
Las observaciones de llamadas usan wrappers sobre DSP real, sin sustituir sus
muestras. La prueba de identidad compara la versión UI con `branding.json`.

Microbenchmark offline reproducible:

```powershell
.\venv\Scripts\python.exe verification\profile_fx_idle.py verification\fx-idle-after.json
```

Dos cadenas estéreo, 44,1 kHz/1024, 64 mediciones: mediana seca antes 11,14 ms,
después 0,68 ms (aprox. 94% menos). Cuatro FX activos: mediana 10,54 ms posterior;
no se promete ahorro con todos trabajando. No son porcentajes de CPU total ni
medidas de todo el callback. JSON before/after conserva el hash de su fuente.

`fx-idle-version-native.json` pasó: 196 callbacks, cero underflows y versión
`v0.0.0.0` visible, igual a la versión Qt. También repite comparación de los ocho
mandos físicos en tres modos, bancos y FX desde UI. [Captura real](../verification/fx-idle-version-native.png).
Las capturas se exportan después de detener el stream. Compilación suspendida;
revisión independiente APPROVE y ampliación FX siguen pendientes.

## Audio aislado, archivos y MIX (20/12/2026)

Implementación en fuentes Windows/Python3.11.9, Qt6.11.2, sin instalar paquetes.
Planes A/B/C y aislamiento aprobados por el usuario. Compilación suspendida.

- Suite completa: **201 pruebas verdes en 149,368 s**, `process-files-mix-full-tests.log`.
- Archivos tras el acabado visual: 8 pruebas verdes en 1,711 s, `files-style-final-tests.log`.
- Pausa/cancelación activa y archivos ausentes: 9 pruebas verdes en 17,396 s,
  `folder-pause-cancel-missing-tests.log`. Usa procesos de análisis reales; las
  observaciones de inicio no sustituyen el cálculo. Cancelar termina el hijo.
- Ruff check/format verdes y `pip check` sin dependencias rotas. No se ejecutó
  PyInstaller. La revisión independiente con APPROVE sigue pendiente.
- Tras esa suite se añadió rechazo de WAV float con NaN/Inf antes de preparar
  la onda y contexto de deck/archivo/posición en errores remotos. Las 32
  regresiones dirigidas finales pasaron en 17,995 s: `final-audio-ui-regressions.log`.

### Pruebas nativas finales

| Informe en verification | Resultado y cobertura |
|---|---|
| `audio-process-final.json` | PASSED: reinicio por botón; posición, GAIN, cues, AUTOLOOP de 16 beats y loop fijo conservados; GIL del padre bloqueado 6,25 s sin cortar audio; caída del hijo, recuperación, salida inexistente, cierre y SharedMemory. |
| `pilldj-banks-final.json` | PASSED: 1.006 callbacks, cero underflows; 16 cues, AUTOLOOP de 32 beats/resize, Roll, Slicer, Sampler, FX directo y ocho mandos EQ fijos. |
| `pilldj-performance-final.json` | PASSED: 622 callbacks, cero underflows; ocho FX, SYNC con fase exacta, scratch inverso, nudge, Slip y persistencia de 16 cues. |
| `pilldj-files-mix-final.json` | PASSED: 1.624 callbacks, cero underflows; dos decks/cuatro FX, discos/carpeta, análisis real, caché, carga nueva y orden MIX persistido con duplicados. |

En la prueba conjunta final: 256 frames/44.100 Hz, bloque de 5,805 ms; coste del
callback p95 de 2,676 ms, máximo de 3,856 ms y carga del stream de 0,353. Control
encolado→callback p95 de 4,887 ms; envío IPC→callback p95 de 4,239 ms. Salida
reportada por Realtek WASAPI: 23,492 ms. Carga desde caché: 0,491 s; cierre en
0,155 s y exitcode 0. Son magnitudes distintas, no latencia física completa.
Los controles del ensayo de performance tuvieron p95 de 8,692 ms; no se promete 0 ms.

La pasada posterior con la guarda de audio inválido, `pilldj-source-final.json`,
también pasó: 2.277 callbacks, cero underflows, coste p95 de 3,831 ms y máximo de
5,486 ms; carga del stream 0,455. Control encolado→callback p95 de 15,085 ms y
salida reportada de 23,492 ms. Carga desde caché: 0,356 s; cierre en 0,194 s y
exitcode 0. La variación entre pasadas se conserva, no se elige solo la menor.
El refresco de UI alcanzó p95 de 76,60 ms con carga externa; sigue siendo un límite
de la interfaz bajo esas condiciones, aunque el callback conserva su margen.

Las últimas pasadas usan `analysis-normal-priority-config.json`, con prioridad
normal solo para el análisis de QA bajo trabajo externo de CPU. El default de la
app permanece BELOW_NORMAL y tiene una pasada conjunta anterior aprobada:
`files-mix-process-final.json`: 3.736 callbacks, p95 de 3,395 ms y cero underflows;
el análisis tardó más y hubo un máximo de 7,065 ms, mayor que su bloque. No se oculta ese
pico ni se usa cero underflows como prueba suficiente de margen.

La UI final se inspeccionó en 1920×1009 maximizada. El timer de UI registró p95 de
45,84 ms bajo esa carga: no acredita 50 Hz sostenidos. El puente tiene notificación
inmediata de controles; su periodo configurado de 2 ms no es una cota del planificador.
Las medidas precisas usan QPC. Informes anteriores que usaban monotonic para UI
tenían resolución de 15,625 ms en este Python; no compararlos como medidas finas.

[MIX en la UI real](../verification/pilldj-files-mix-final.png) y
[discos/carpetas](../verification/pilldj-files-mix-final-discos.png).
Las capturas y WAV se exportan después de detener PortAudio. Los WAV contienen
fragmentos reales del master recogidos por el timer, no una grabación continua.
Las señales generadas están identificadas como fixtures; BPM/nota/ondas se calculan.

### Fallos conservados y límites

Las primeras pasadas en un intérprete superaron el presupuesto pese a cero
underflows. Una pasada a 128 frames agotó el análisis. El primer arranque remoto
borraba cues en cola; se corrigió y añadió regresión de inicio/reinicio. Ensayos
Qt previos no completaron Slicer/primer jog; los helpers estabilizan geometría,
activan la ventana y comprueban que el gesto enviado se registró. Sus informes
fallidos permanecen. La primera verificación ampliada agotó 90 s esperando análisis
de prioridad inferior con CPU del sistema al 91 %; la prioridad de producción no
se cambió para esconderlo.

Estas pruebas corresponden a Realtek WASAPI, fixtures y duraciones cortas.
No certifican ASIO, extremo a extremo, escucha musical prolongada ni toda la mesa.
Giro AUTOLOOP CC14: captura/replay existente; push Note44 y bancos/LEDs MIDI nuevos
siguen sin validar y desactivados donde corresponde. No nuevo EXE ni review APPROVE.
El sondeo final no enumeró entradas MIDI ni salidas Hercules, sin error de sondeo:
`hardware-availability-final.json`. Los 26 documentos revisados no tienen enlaces
locales rotos: `documentation-links-final.json`. El resumen de fuentes/artefactos
está en `2026-12-20-fluidez-mix-summary.json`.
