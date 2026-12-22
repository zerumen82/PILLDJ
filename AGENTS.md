# PILLDJ — DJ App (Windows, Python 3.11+)

Directorio canónico actual: `D:\PROJECTS\PILLDJ`. Usar esa ruta para comandos,
edición y builds. La ruta anterior conserva enlaces de compatibilidad por el
bloqueo de la sesión; no usarla como otro proyecto independiente.


Lee y cumple `C:\Users\INdaHouse\.agents\AGENTS.md`.
El usuario dirige alcance, diseño, dependencias y prioridades. No instalar
paquetes, modelos o skills sin autorización explícita. Para funcionalidad nueva
no trivial, presentar un plan y obtener aprobación antes de implementarla.

## Estado y documentación

- Uso, configuración y límites: `README.md`; índice completo: `docs/README.md`.
- Identidad: `branding.json`; migración y compatibilidad: `docs/renombrado-pilldj.md`.
- Evidencia ejecutada y decisiones: `memory.md`.
- Deudas pendientes: `log.md`.
- Dependencias runtime: `requirements.txt`; versiones del entorno verificado:
  `requirements-lock.txt` (incluye herramientas de build ya instaladas).
- No hay CI. Sí hay regresiones automatizadas con unittest y Qt offscreen.

## Comandos (PowerShell, dependencias previamente instaladas)

```powershell
.\venv\Scripts\python.exe main.py
.\venv\Scripts\python.exe -m unittest discover -s tests -v
ruff check --no-cache main.py audio backend controllers protocol ui utils tests
ruff format --check main.py audio backend controllers protocol ui utils tests
.\venv\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe -m PyInstaller --noconfirm PILLDJ.spec
.\dist\PILLDJ.exe --verify verification\exe-runtime.json
```

La verificación abre salida física y puede reproducir un tono suave de prueba.
`QT_QPA_PLATFORM=offscreen` evita ventanas visibles, no sustituye el dispositivo
real de audio. `--verify` produce JSON, PNG y WAV de muestras de prueba.

## Referencia de interfaz vigente

El 20/12/2026 el usuario rechazó la UI anterior y suspendió la compilación.
Prioridad vigente: revisar la UI real de hardware negro/neón desde fuentes antes
de autorizar otro build. `docs/design/2026-12-20-hardware-neon.md` registra cambios,
capturas y pendientes. El EXE existente no contiene este rediseño.

El 21/12/2026 el usuario aceptó priorizar C++/Qt Quick y la propuesta de SDK/builds
limitados para esa muestra. `frontend-qt/` usa Qt 6.12.1 MSVC2022 instalado localmente
en `.tools/qt/6.12.1`; se permiten sus builds de desarrollo. Mantener suspendido
el build de distribución PILLDJ. Alcance, ejecución y evidencia en
`docs/design/2026-12-21-qt-quick-ejecucion.md`; no afirmar paridad completa ni
superioridad frente a PyQt/Rust sin comparación equivalente.

El usuario eligió explícitamente Hercules DJControl Inpulse 500 como referencia
principal para la organización de controles. Mantener tema oscuro, neón y acabado
físico aprobados. Separar sus ocho pads por deck de la zona central de cuatro
botones FX. Diseño y estado: `docs/design/2026-12-19-inpulse-500.md`.
La elección visual no valida hardware ni autoriza instalar drivers.

## Arquitectura

Stack: PyQt6 + sounddevice + soundfile + librosa + numpy/scipy + mido/rtmidi +
hidapi + pyqtgraph. Solo Windows. IA general pospuesta. Excepción autorizada: `.venv-stems`, torch/torchaudio
2.7.1, Demucs 4.0.1 y HTDemucs; no instalar en el venv del reproductor.

- `config.json`: parámetros locales de audio, DSP, análisis y límites.
  `utils/config.py` resuelve recursos tanto en fuentes como con PyInstaller.
  Permite JSON alternativo mediante `PILLDJ_CONFIG`.
- `audio/engine.py`: `sounddevice.OutputStream`, mezcla y medición de buffers.
  `create_audio_engine()` usa `audio/remote_engine.py` por defecto: motor/PortAudio
  en proceso Windows spawn separado de Qt. `remote_state.py` replica controles y
  telemetría real; `remote_protocol.py` conserva referencias y SharedMemory.
  IPC, preparación/retirada de memoria y logging siempre fuera del callback.
  Una caída se informa y silencia telemetría; no avanzar posiciones simuladas.
  Las colas notificadoras con Event son solo del cliente/UI. El callback del hijo
  usa deques locales normales sin locks. Medir latencias con perf_counter (QPC):
  monotonic tiene resolución de15,625ms en este Python3.11 de Windows.
  WindowsTimerResolution empareja Begin/End solo mientras el motor está abierto.
  Distingue canales DSP y físicos, enruta master y silencia salidas sin asignar.
  Preferencias de dispositivo/API y número de canales físicos van en config.
  El callback guarda diagnósticos en memoria; la UI los registra fuera del hilo
  de audio. Un fallo silencia y detiene el stream sin cerrar la aplicación.
- `audio/deck.py`: lectura con soundfile y remuestreo con scipy fuera del
  callback; datos inmutables de pista. Reproducción/interpolación vectorizada.
  Comandos UI→audio mediante deque de un consumidor bajo CPython; el callback
  es dueño de la posición y del estado de procesamiento. Pitch público en
  semitonos, posición fraccionaria interna y getter de frames entero.
  JogGesture implementa scratch bidireccional, nudge con timeout y timeline Slip;
  ratón/MIDI comparten tokens. Ninguna liberación antigua debe afectar otro gesto.
- `audio/stems.py`: bancos inmutables de fuentes reales y mezcla EZRemix/Modern/
  Stems. Modern es adaptación propia, no cinco fuentes independientes.
- `utils/stems.py`: cola de GPU, caché validada, cancelación y proceso externo.
  `utils/stems_worker.py` se distribuye como recurso y se ejecuta únicamente con
  `.venv-stems`; nunca importar torch dentro del callback/reproductor.
- `audio/beatgrid.py`: intervalos detectados, fase y beat cercano; no extrapola
  beats fuera del análisis. La cola SYNC del engine valida identidad de pistas.
- `audio/mixer.py`: curvas equal-power/Full/Cut/Scratch, inversión, asignación L/R/Thru
  y rampas de ganancia sin locks.
- `audio/effects.py`: EQ tradicional/isolator/cuatro bandas, LPF/HPF, delay con feedback y convolución FFT
  con cola entre bloques. Impulso de reverb algorítmico local, no medido en sala.
  FX con target/level cero no procesan. Completar release y limpiar memoria al
  dormir, conservando parámetros; no permitir colas antiguas al reactivar. EQ
  independiente del estado del launcher.
- `audio/modulation.py`: Flanger, Tremolo, Gate y Crusher continuos entre bloques.
- `audio/performance.py`: loops sobre beats detectados, ventanas Slicer y sampler
  one-shot. Los comandos de Deck son dueños del loop/timeline. Sampler se suma al
  master después del crossfader; archivos y validación fuera del callback.
- `controllers/manager.py`: mappings JSON, descubrimiento y traducción de
  mensajes. Solo activa `verified: true`; no inventar bytes/máscaras/rangos.
  Descriptores y límites: `controllers/mappings/README.md`.
  Inpulse 500 es MIDI, no el HID heredado de Instinct. Perfil parcial en JSON,
  gating por control, 14 bits, encoders relativos y ambos flancos cuando proceda.
  Captura incremental en worker: `controllers/capture.py`; no reescribir todo el
  historial por cada evento ni confundir una replay con una prueba física en vivo.
- `controllers/midi_handler.py`: una conexión por puerto, conserva origen.
  `controllers/hid_handler.py`: lectura HID en hilo propio y cierre con señal.
- `backend/service.py`, `backend/deck_service.py`: servicios comunes sin Qt para
  carga/análisis, generaciones, Hot Cues y GAIN/EQ/volumen/pitch/transporte. PyQt
  usa los mismos servicios. `backend/coordinator.py` es el único hilo de control,
  con FIFO acotada y polling independiente de Qt. Workers preparan/publican;
  el coordinador aplica resultados y descarta generaciones obsoletas.
- `backend/fx_service.py`: propietario de selección/asignación/cantidad/bypass y
  gestos FX. `backend/performance_service.py`: Vinyl/Slip, jogs, bancos/pads/loops
  y workers de muestras. Gestos separados por fuente/token; carga libera gestos
  del deck, foco Qt solo los del ratón. Tick del coordinador aplica resultados y
  timeout de nudge sin Qt; callbacks conservan posiciones y render.
- `backend/library_service.py`: autoridad única del catálogo en memoria y MIX.
  Metadatos/escaneo/análisis/SQLite van en workers; coordinador aplica resultados
  sin Qt. MIX conserva IDs, duplicados y orden; revisiones impiden ordenar una
  lista obsoleta. Cola de guardado conserva último snapshot pendiente; cierre
  espera flush o informa fallo real, sin impedir cierre de los demás recursos.
  Colección general sigue por sesión; solo MIX/análisis se persisten.
- `backend/navigation.py`: conserva selección canónica y orden real publicado
  por una vista propietaria. Publicar contexto no restaura selección Qt antigua.
  LOAD vuelve a resolver path/ID MIX; no elegir otra fila si la seleccionada fue
  retirada. Se conserva browse sobre colección y LOAD sobre la pestaña activa.
  El encoder físico browse sigue desactivado sin evidencia de su mapping.
- `backend/controller_runtime.py`: hilo dueño de discovery, feedback y cierre
  MIDI/HID, sin Qt ni I/O en coordinador/DSP. Lee snapshot canónico reemplazado
  por coordinador, deduplica solo mensajes verificados y apaga LEDs al cerrar.
  Cierre intenta todos los puertos/HID y propaga error/timeout, sin éxitos ficticios.
- `backend/api.py`, `protocol/framing.py`: once órdenes JSON con framing acotado,
  IDs y copia de respuestas en una historia limitada. Solo `accepted`, no `applied`
  por petición; consultar estado renderizado asociado a la pista. Todas las
  solicitudes pasan por el coordinador, nunca por el callback DSP.
  `fx` y `performance` publican acciones extraídas. El servidor asigna el owner
  por conexión, exige tokens en releases y retira sus gestos al desconectar por
  un canal de lifecycle independiente de la FIFO. FX fijados/mandos permanecen.
  `library_query` consulta estado ya preparado, paginado por revisión y limitado
  por bytes; `library` comparte importación, análisis y mutaciones MIX con Qt.
  get_state publica resumen y checkpoint de guardado, no la lista completa.
  `navigation` publica contexto/selección y permite browse/load sin Qt. Un cliente
  no reemplaza contexto de otro owner; desconectar retira solo su contexto.
- `backend/ipc.py`, `protocol/client.py`, `protocol/windows_pipe.py`: named pipe
  local de bytes/JSON, una conexión externa activa, DACL de SID de inicio de sesión,
  rechazo remoto y primera instancia antes de abrir dispositivos. I/O OVERLAPPED:
  cancelar y esperar finalización antes de liberar buffers/eventos. Historia/TTL
  limitados; un timeout puede dejar ejecución desconocida, sin reenvíos ciegos.
- `backend/host.py`, `backend/supervisor.py`: host opcional sin Qt, adhesión al PID
  existente y parada explícita por evento Win32 con la misma DACL. Un cliente
  perdido no lo cierra. La consola actual usa host integrado y se cierra con él;
  no tratarla todavía como frontend remoto completo. No iniciar otro motor/puerto
  para atender un cliente. Modos sin audio/MIDI son diagnóstico explícito.
- `backend/controller.py`: MIDI de PLAY/CUE/SYNC, GAIN/EQ, volumen/pitch/crossfade
  y AUTOLOOP, FX, jogs, Hot Cues, Vinyl/Slip y Filter/FX va al coordinador sin
  esperar a Qt, también navegación/carga. Saturación se informa sin alternativa.
  Runtime separado envía feedback; host usa el mismo servicio. Mappings intactos.
- `ui/main_window.py`: widgets, timers, presentación de eventos de los servicios
  y señales Qt para presentación y acciones aún no extraídas. Ningún widget se
  modifica desde workers; reflejar parámetros canónicos bloqueando señales y
  conservar esos valores al publicar una pista, sin releer mandos viejos.
- `utils/analysis.py`: BPM con beat_track y clase de altura dominante con chroma,
  sobre muestras reales. Coordinador en hilo de carga y cálculo CPU en un proceso
  local spawn; en Windows, prioridad BELOW_NORMAL configurable para el hijo.
  El proceso se cierra al cancelar. `freeze_support()` es necesario
  en el punto de entrada para el EXE. SYNC usa resultados
  ya calculados. Beats detectados conservados y convertidos al rate del motor.
  SYNC aplica tempo/fase una vez en el callback; fuera de cobertura, solo tempo.
- `ui/waveform.py`: pyqtgraph real, playhead y búsqueda por clic. Al cerrar,
  retirar items y cerrar ViewBox/plots antes de destruir wrappers Qt; detener
  polling tardío. No dejar InfiniteLine registrada en una escena ya destruida.
- `ui/power_meters.py`: RMS dBFS segmentado, QPainter.
- `ui/library.py`: modelo/proxy con rutas estables, búsqueda y metadata real.
  Cache de presentación de entries inmutables del servicio; aplica lotes en Qt.
- `ui/mixer_widget.py`: controles DSP y curvas conectados al motor.
  GAIN/HIGH/MID/LOW son referencias físicas estables, también en Isolator. El
  selector cambia respuesta/función sin recentrar, añadir, ocultar ni recolocar
  los cuatro mandos. AUX vive en SETUP → EQ adicional, nunca en el panel físico;
  funciones de fuentes en tooltips, sin renombrar controles físicos.
- `ui/performance_pads.py`: ocho Hot Cues reales por deck, SHIFT para borrar;
  presentación delegada al servicio, callback dueño de puntos/render y tokens
  para no pausar una pista nueva al soltar.
  Cuatro bancos aprobados: HOT CUE/LOOP/SLICER/SAMPLER; muestras cargadas por worker.
  No confundir los bancos nuevos del ratón con validación MIDI todavía pendiente.
  LOOP celeste y SLICER azul violeta por precisión del usuario. Ocho pads de banco
  retroiluminados; color distinto al mantener un gesto válido. Los inválidos no
  ejecutan audio. HOT CUE vacío/SAMPLER sin muestra permanecen apagados. No usar la
  retroiluminación como medidor simulado ni inventar mensajes RGB de hardware.
- `utils/hotcues.py`: persistencia local por contenido SHA-256 y segundos;
  worker de JSON atómico, eventos por slot fuera del callback y flush al cierre.
  No sincroniza pads ya cargados ni coordina varias instancias.
- `ui/file_workspace.py`: discos/carpetas y modelos de presentación; delega reglas
  al servicio, conserva selección/current por ID al reflejar orden MIX remoto.
  `utils/library_store.py`: SQLite local, validación e
  invalidación de caché por archivo/parámetros; nunca desde audio. Un análisis
  CPU por vez fuera del proceso de audio; lectura/guardado en workers.
- `ui/fx_launcher.py`: cuatro selectores FX centrales, dos mandos Filter/FX A/B,
  latch/momentáneo y OFF global.
  La cadena FX usa estado inmutable y rampas; por defecto los cuatro están off.
  Un combo visible por slot reasigna el efecto; el botón separado activa/mantiene.
  Reasignación duplicada intercambia slots; refrescos deben bloquear señales.
- `ui/branding.py`: píldora SVG cacheada en QIcon multirresolución. Assets y tamaños
  en branding.json; ICO preparado, sin compilar hasta nueva autorización.
  Versión visible desde utils.identity.APP_VERSION, derivada de binary_version;
  no inventar números ni mantener una versión aparte en la UI.
- `ui/layout.py`: QSettings para ventana, splitters y cabecera de biblioteca.
- `ui/theme.py`, `ui/skins.py`: paleta configurable y `themes/default.qss`.
- `utils/logging_setup.py`: log rotativo en LOCALAPPDATA/PILLDJ;
  `PILLDJ_DATA_DIR` permite cambiar su carpeta.
- `utils/verification.py`: comprobación explícita de runtime y artefactos de
  evidencia, con fixture de prueba identificada como tal.

## Reglas críticas

- **NO HARDCODE / NO STUB / NO FAKE / LOCAL-FIRST**. BPM, waveform y medidores
  salen de datos reales. Las señales generadas pertenecen solo a pruebas y a
  `--verify`; no introducir resultados prefijados en producción.
- **Audio thread:** sin locks, I/O, logging ni análisis de archivos en el
  callback. Los efectos deben respetar tamaño de buffer, continuidad y latencia.
- Hercules Instinct permanece como borrador desactivado sin evidencia física.
  Inpulse 500 tiene evidencia física acotada; no afirmar paridad de toda la mesa.
  Automap/sysex, encoders relativos y ejes HID multibyte están pendientes.
- Solo se muestra el modo global Manual/Club; no introducir modos ficticios. Los botones CUE/SYNC de cada deck tienen el comportamiento
  documentado. La nota dominante no equivale a tonalidad mayor/menor fiable.
- Cambios de DSP/estado/carga/controladores requieren regresiones significativas
  y verificación real. No certificar ASIO ni hardware que no se haya probado.
- "Listo" requiere lint verde, build verde, pruebas/evidencia real, ausencia de
  regresiones y review independiente del reviewer con APPROVE.
  Dejar explícita cualquier verificación pendiente.
- Bitácora fechada en `memory.md`; deudas/fallos pendientes en `log.md`.

## Convenciones

Python 3.11+, type hints y formato Ruff (88 columnas). Imports relativos dentro
de cada paquete. Los errores deben conservar contexto de deck, archivo y posición;
no usar print como sustituto del log persistente ni bloquear Qt con análisis.
