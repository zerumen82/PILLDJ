# Bitácora de VIRTUALIADJ

## 2026-12-19 — Revisión y correcciones autorizadas

El usuario pidió revisar documentación y código; después autorizó solucionar los
problemas y actualizar la documentación. No existía una bitácora anterior.

### Diagnóstico ejecutado antes de cambiar código

- Python del entorno: 3.11.9. Sintaxis: 21 archivos / 1251 líneas, sin errores.
- `venv\Scripts\python.exe -m pip check`: sin incompatibilidades declaradas.
- `ruff check --no-cache --output-format concise main.py audio controllers ui utils`:
  22 errores (21 F401 y 1 F841). Ruff 0.8.0 ya estaba instalado globalmente.
- Arranque real de `main.py`, Qt offscreen, detenido por la auditoría a los 20 s:
  `Audio start error: Error opening Stream: Invalid number of channels
  [PaErrorCode -9998]` y error de conversión de `0x06f8` en el mapping HID.
- El dispositivo elegido tiene 0 entradas / 2 salidas. Un `sd.OutputStream`
  real en ese mismo dispositivo abrió y escribió 1024 muestras de silencio.
- `EffectsChain.process` y el callback fallan con bloques estéreo de 1024:
  `ValueError: operands could not be broadcast together with shapes (66150,)
  (1024,)`.
- Tras reproducir 1024 muestras, `position=1024.0` y `get_rms()` falla:
  `TypeError: slice indices must be integers or None or have an __index__ method`.
- La interfaz se crea y pinta. El jog falla con
  `AttributeError: 'Deck' object has no attribute 'get_pitch'`.
- WAV temporal real de prueba: 17720 bytes, 0.1 s, mono, 44100 Hz. Carga,
  duplicación estéreo y primer buffer coinciden con la señal escrita. La curva
  contiene datos del archivo; BPM y Key no se actualizan. WAV a 48000 Hz rechazado.
- Crossfader con B en silencio: ganancias de A 1, 0.70710678 y ~0 para 0/0.5/1.
- Reset de filtros cambia los atributos, pero conserva los coeficientes previos.
- No se detectaron entradas MIDI ni dispositivos Hercules USB en esta máquina.
- El EXE anterior no incluye JSON/QSS, backend MIDI rtmidi ni `ui.jog_wheel`.
  Los objetos de código empaquetados difieren de `audio.effects` y
  `ui.main_window` actuales. SHA256 anterior:
  `ef66c799d7389b9abedbc3a2c424e1d307737dc3dce59f956ed48360a416d588`.
- `git status` no reconoce esta carpeta como repositorio. `tests/` y `themes/`
  estaban vacíos; no había README ni configuración de lint/build documentada.

### Plan de trabajo

- [x] Regresiones con unittest, usando solo herramientas instaladas.
- [x] Corregir stream, DSP por bloques, RMS, pitch y acceso desde el callback.
- [x] Corregir carga/análisis en segundo plano e integración software de controladores.
- [x] Lint, pruebas, reconstrucción y verificación real.
- [x] Actualizar documentación y registrar límites verificables.
- [ ] Review independiente con APPROVE (autorización solicitada).
- [ ] Validación física de mappings/controladores (sin hardware conectado).

Se aplica la skill `fix`. No se instalarán paquetes, modelos ni skills.

### Correcciones y evidencia intermedia

- Rojo: 9 tests iniciales, 1 correcto / 8 fallos de regresión (6 errores y
  2 assertions). Capturaron bloque de reverb, coeficientes del reset, firma de
  salida, getter de pitch, remuestreo, RMS y máximo de puntos de waveform.
- Verde: esas 9 regresiones pasan después de corregir DSP y reproducción.
  Se amplió a 21 casos: continuidad entre bloques de distintos tamaños,
  feedback de delay, EOF/replay/seek, fallo de callback con contexto y silencio,
  widgets reales, análisis real y dispatch de eventos a través de Qt.
- Se eliminaron locks e I/O/logging del callback, se vectorizó reproducción y
  delay, se mantuvo la cola FFT de reverb y se corrigió el estado inicial de
  filtros (silencio de entrada deja de generar transitorios artificiales).
- Prueba inicial de salida real: dispositivo 1, 84 callbacks / 2 s, 0 underflows.
  Benchmark de 100 callbacks: p50 5.89 ms, p95 6.36 ms, máximo 6.47 ms frente a
  23.22 ms disponibles por bloque de 1024 a 44100 Hz. Medida puntual, no garantía
  para otras máquinas ni sesiones largas.
- Primera verificación Python integral: 86 callbacks de reproducción,
  0 underflows, BPM estimado 120.185 sobre fixture rítmica explícita de 120 BPM,
  nota dominante A, waveform real de 1000 puntos y snapshots WAV no nulos.
- Primer build terminó correctamente en ~154 s; incluyó JSON y rtmidi. La
  inspección comparó objetos de código y bytes de recursos con las fuentes.
- La primera ejecución del EXE descubrió underflows durante la compilación
  inicial de Numba, antes de reproducir. Aunque el criterio original de
  reproducción pasó, se amplió la comprobación al análisis y se aisló el cálculo
  en otro proceso local, coordinado desde el hilo de carga. No se dio ese primer
  resultado por cierre del trabajo.
- Con análisis aislado, las 21 pruebas pasan (6.79 s). Se mantiene cancelación y
  descarte de resultados obsoletos; no se instala ninguna dependencia adicional.
- El EXE original se copió, sin borrarlo, a
  `dist/VIRTUALIADJ.before-20261219.exe` antes de reconstruir.

### Verificación de la corrección del análisis

- Suite completa final: `venv\Scripts\python.exe -m unittest discover -s tests -v`:
  **23 tests OK**, 6.480 s. Añadidas cancelación previa y comunicación del error
  real de archivo inexistente desde el proceso de análisis.
- Ruff check: `All checks passed!`; Ruff format: 28 archivos ya formateados.
- Runtime Python aislado, Qt offscreen: **passed=true**, 86 callbacks de
  reproducción, **0 underflows durante análisis y reproducción**, BPM 120.1853,
  nota A y waveform de 1000 puntos. Evidencia: `verification/python-runtime.json`.
- Runtime Python nativo Windows: **passed=true**, 87 callbacks, **0 underflows
  durante análisis y reproducción**. `verification/native-runtime.json` y PNG.
  Se inspeccionó la captura real: textos legibles, dos decks, waveform de A y
  medidor procedentes de audio, B vacío y modos pendientes deshabilitados.
- Qt offscreen devuelve 0 familias de fuentes y su captura muestra cuadrados.
  No se cambió el diseño por esa limitación del backend de prueba; se comprobó
  el aspecto con Qt nativo, que sí renderiza los textos correctamente.
- Segundo build con aislamiento: finalizó correctamente en ~113 s. El spec no
  instala nada. Sus avisos sobre `tbb12.dll`, módulos pycparser y scipy se
  conservaron en `verification/build.log`; no se declara cobertura de rutas
  ajenas al runtime que se verifica.

### Resultado del EXE final y documentación

- `dist/VIRTUALIADJ.exe --verify verification/exe-runtime.json`, con Qt nativo
  de Windows y salida física Realtek: **exit code 0 / passed=true**.
  87 callbacks de reproducción, **0 underflows durante análisis y reproducción**,
  BPM real estimado de la fixture 120.1853, nota A, waveform 1000 puntos.
  El análisis aislado está registrado con su PID en
  `verification/exe-final-logs/error.log`. El informe tarda 31.657 s desde el
  arranque de la comprobación; 38.3 s incluyendo extracción/inicio del EXE.
- `verification/exe-runtime_snapshots.wav`: 262232 bytes, 32768 frames estéreo,
  44100 Hz, 0.7430385 s, muestras no nulas. Es un conjunto de fragmentos tomados
  del master, no grabación continua. Entrada de prueba: WAV generado explícito
  de 8 s. Comprobados archivos reales con `soundfile.info/read` y guardados en
  `verification/evidence.json`.
- `verification/archive-check.json`: los 17 módulos de aplicación empaquetados
  y el punto de entrada `main` coinciden con los objetos de código compilados
  de sus fuentes; config y JSON
  coinciden byte a byte; rtmidi/backend MIDI incluidos. `utils.bpm` es una API
  auxiliar sin uso desde la UI actual y no se incluye como módulo no utilizado.
- EXE final: **142068262 bytes**, SHA256
  `5211fe930e0cdd7918006d26f02a1d7225139c615de73d0b334de2375abfc01b`.
- Documentación actualizada: README, AGENTS, formato de mappings y log de
  limitaciones. Se conserva el borrador Hercules desactivado; no se declara
  validación física, Automap/sysex, Hot Cue ni beat/phase sync.
- No se instalaron dependencias ni se hicieron commits, resets o borrados.
- Revisión independiente aún **no ejecutada**: se solicitó autorización para
  lanzar un reviewer, porque esta sesión la exige para otro agente. No hay
  APPROVE y no se certifica el criterio global de «Listo» mientras siga pendiente.

## 2026-12-19 — Investigación UI de VirtualDJ y Serato

- Petición nueva: analizar ambas interfaces por Internet y preparar una
  dirección parecida para VIRTUALIADJ. Se aplicaron las skills plan y visualize.
- Navegación ejecutada en fuentes oficiales: galerías/manuales de VirtualDJ,
  Rhythm Wave, página Serato DJ Pro, Display Modes, Track Overview y biblioteca.
  Se guardaron los enlaces y se distinguieron observaciones documentadas de
  recomendaciones propias en `docs/design/2026-12-19-estudio-ui.md`.
- La descarga de imágenes desde Python/PowerShell falló con WinError 10013.
  Algunos enlaces CDN no fueron accesibles al lector web. No se afirma disponer
  de copias locales ni haber ejecutado VirtualDJ/Serato. Referencias conservadas
  en `docs/design/references/README.md`.
- Propuestas: Equilibrada (recomendada), Mesa clásica y Ondas. La recomendación
  todavía no constituye elección del usuario. Se preguntó uso principal y
  resolución; sus respuestas y la aprobación del alcance siguen pendientes.
- `docs/design/propuesta-ui.html` es una propuesta para ver en conversación,
  sin reproducción ni conexión al motor. Solo utiliza la fixture real anterior
  de 8 segundos; B vacío, BPM estimado 120.1853 y nota A. No hay canciones,
  carátulas, beatgrids, hardware ni medidores simulados en producción.
- Se generaron picos de 128 segmentos a partir del WAV real. Cada variante dibuja
  256 rectángulos porque incluye vista compartida y vista local alternativa,
  con su visibilidad determinada por la distribución.
- Verificación real de la propuesta: validador estático visualize correcto,
  `node --check` correcto y Chrome headless ya instalado ejecutó cada diseño.
  Los tres tienen 1024×724 px de superficie, sin desbordamientos detectados.
  También se comprobó un contenedor estrecho de 288 px, reflujo y captura
  inspeccionada; su altura es 1224 px. Evidencia: `verification/design-check.json`
  y `verification/dj-*.png`.
- La inspección visual estrecha detectó proximidad entre etiquetas EQ y knobs;
  se corrigió la distribución estrecha a tres columnas y se volvió a verificar.
  No se afirma que la validación local ejercite las funciones del visor anfitrión
  (carrusel/Tweak); se comprobó el contenido que este mostrará.
- El estudio incluye contexto, reglas, archivos previstos, riesgos, impacto,
  criterios de aceptación y límites para una primera fase. Onda de detalle,
  colores espectrales, beatgrids, loops, Hot Cues y preescucha requieren otra
  aceptación. IA/stems sigue fuera de alcance.
- No se modificó el runtime, no se recompiló el EXE ni se instalaron paquetes.
  README enlaza el estudio. Implementación bloqueada hasta elección/aprobación,
  según AGENTS.md y la instrucción explícita de la skill plan.

## 2026-12-19 — Dirección VirtualDJ, neón y ampliación de modos

- El usuario eligió VirtualDJ como referencia principal y pidió una UI de mayor
  realismo, con neón y tema oscuro. Confirmó que los decks también deben tener
  ese acabado. Estas preferencias visuales quedan confirmadas y sustituyen la
  recomendación inicial Equilibrada.
- Se preparó primero `propuesta-virtualdj.html` y después la propuesta vigente
  `docs/design/propuesta-neon.html`: grafito, materiales metálicos, surcos,
  pantallas hundidas, anillos cian/violeta y faders/potenciómetros con relieve.
- La propuesta vigente está pausada y usa la fixture real anterior; no hay
  música, medidores ni hardware inventados. Intensidad del resplandor y colores
  de A/B pueden explorarse en el visor. No se conectó al motor ni se instaló nada.
- Validación ejecutada: visualize static check correcto, node --check correcto,
  Chrome headless renderiza 1024×845.1875 y contenedor estrecho de 288×1456.375,
  ambos sin desbordamientos detectados. Dos polígonos procedentes de picos
  medidos del WAV, botones de reproducción deshabilitados y una fila real.
  Evidencia: `verification/neon-check.json` y capturas neon-desktop/narrow.
- Se inspeccionó la captura desktop: decks grandes, bordes y surcos metálicos,
  EQ central, displays legibles y brillo cian/violeta. Es un estudio visual,
  no certificación del runtime ni afirmación comparativa de superioridad.
- Nueva petición: revisar los modos de mezcla de VirtualDJ porque quiere esos
  y ampliaciones. Navegación oficial ejecutada en mixer/audio, controles de
  deck, Automix, editor, loops y Sandbox; enlaces guardados en
  `docs/design/2026-12-19-modos-mezcla.md`.
- Se verificaron los seis tipos documentados de Automix, CD/nudge, vinyl/scratch,
  slip, ayudas SYNC, curvas Smooth/Full/Cut/Scratch, inversión, EQ avanzados,
  Mix FX y ensayo por PFL. Se distingue cada familia de una propuesta propia
  de seis modos globales para VIRTUALIADJ.
- Ampliaciones propuestas: transiciones por compases, intercambio de graves
  mediante EQ, curvas editables, escenas, editor, toma manual y registro de
  sesión. No se afirma que sean exclusivas o inexistentes en VirtualDJ.
- El plan identifica contratos y pruebas por bloque. Scratch, beatgrid, slip,
  Automix y preescucha no existen todavía en el motor actual. Stems/ModernEQ/
  EZRemix quedan condicionados a separación de fuentes y a revisar la regla de
  IA pospuesta/dependencias antes de implementar.
- README y estudio previo apuntan a la dirección vigente. No se modificó código
  de la aplicación ni el EXE. Alcance, orden y dependencias de los bloques
  funcionales siguen pendientes de aprobación; no se presupone autorización
  para instalar paquetes/modelos ni para activar funciones inexistentes.

## 2026-12-19 — Aprobación del usuario y comienzo de implementación

- El usuario aprobó expresamente: «apruebo, documéntalo y continúa».
  Dirección visual y orden registrados en `docs/design/2026-12-19-aprobacion.md`.
- Se autoriza continuar con la consola y mezcla manual, después sincronización/
  scratch y luego Automix/performance/preescucha. No volver a preguntar por esa
  aprobación. Instalar paquetes/modelos e IA siguen requiriendo decisión expresa.
- Preguntó por una forma de pinchar «moderna»: se explicó que probablemente
  se refiere a ModernEQ, con EZRemix/stems como posibilidades relacionadas, sin
  afirmar certeza ni instalar nada. Se continúa el bloque ya autorizado.

### Autorización explícita de separación local

- Respuesta a la pregunta concreta: «Sí, autorizar el entorno de separación y
  HTDemucs». Se autoriza `.venv-stems`, PyTorch/TorchAudio 2.7.1, Demucs 4.0.1
  y HTDemucs. El entorno del reproductor se mantiene independiente.
- Se comprobó GPU real con nvidia-smi: RTX 3060 Ti, 8192 MiB. RAM:
  34302353408 bytes. No se habían instalado dependencias de separación en venv.

## 2026-12-19 — Consola neón y mezcla manual implementadas

- Decks metálicos cian/violeta, QSS/paleta configurables, mixer central con EQ,
  ganancia/filtro/FX, medidores RMS dBFS, waveform real con playhead y seek.
- Curvas Suave/Full/Cut/Scratch, Hamster, asignación L/R/Thru y rampa de 3 ms
  configurable. Scratch es una curva; el jog aún ajusta pitch.
- Isolator con corte total y EQ de cuatro bandas añadidos al tradicional.
  Sin fuentes separadas, no se ofrecen ModernEQ/EZRemix ficticios.
- Biblioteca con rutas estables al buscar/ordenar, carga A/B y metadata real;
  QSettings conserva divisores y columnas. Overrides heredan nuevos defaults.
- 40 unittest OK (9.864 s), evidencia `verification/tests-neon.log`. Ruff check
  verde; se corrigió el formato pendiente de test_config antes de repetir.
- Build PyInstaller verde: `verification/build-neon.log`. EXE SHA256
  943feb8e0e550ba5a2fa8bd3aac10ccd2304ee1cf57fba99a33dbe5e46dad703.
- Fuente nativa: `neon-python.json` pasó con 86 callbacks y cero underflows;
  dos decks y cruce A→B: `neon-dual.json`, 87 callbacks, cero underflows,
  ambos BPM 120.1853, notas A/E, dos archivos reales en biblioteca.
- EXE nativo: `neon-exe.json` pasó, 86 callbacks, cero underflows tanto en
  análisis como reproducción, 1000 puntos, snapshots 0.743 s y PNG.
- Respaldos: `verification/source-before-neon.zip` y
  `dist/VIRTUALIADJ.before-neon.exe`. Review independiente APPROVE pendiente.

### Instalación autorizada en curso

- Descarga oficial CUDA12.6 de torch 2.7.1 (~2717 MB) en `.venv-stems`.
- Un intento de resolver Demucs antes de terminar el primer pip intentó elegir
  torch más reciente; se detuvo antes de instalación y se usarán pines explícitos
  en requirements-stems.txt. No se autoriza actualizar versiones por accidente.

## 2026-12-19 — Separación local y EQ por fuentes implementados

- Instalación autorizada completada: `.venv-stems` contiene torch/torchaudio
  2.7.1+cu126, Demucs 4.0.1 y dependencias; pip check verde en ambos entornos.
  Versiones en requirements-stems-lock.txt. El venv del reproductor sigue sin
  torch/torchaudio/demucs (find_spec devuelve False para los tres).
- Modelo HTDemucs oficial, 84141911 bytes, SHA256
  8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4.
  Verificación de checksum y carga weights_only conservada: allowlist concreta
  HTDemucs/Fraction/tipos NumPy del checkpoint. No se instaló otro modelo.
- `stems-setup.json`: CUDA, RTX3060Ti, cuatro fuentes. Inferencia real:
  `stems-inference/manifest.json`, cuatro WAV FLOAT, 352800 frames, 5.359 s,
  máximo GPU asignado 577916416 bytes. Residuo asignado a otros, error máximo
  de suma 2.794e-9. La fixture verifica recorrido, no calidad de separación musical.
- Nuevo audio/stems.py: EZRemix agrupa batería/voz/instrumentos; Modern adapta
  bajo/bombo, voz/melodía y agudos de batería; Stems controla cuatro fuentes.
  No se afirma paridad exacta con VirtualDJ ni extracción IA de cinco fuentes.
- Botón Stems real por deck; worker externo cancelable, caché de contenido/
  parámetros con checksum de WAV y validación de rutas/forma. Modos avanzados
  aparecen solo con fuentes preparadas, independientemente en cada deck.
  Cargar otra pista invalida disponibilidad; se conserva transporte/pitch.
- `utils/stems_worker.py` va como recurso en el EXE; se ejecuta con el Python
  externo. No hay inferencia, I/O ni locks añadidos al callback de audio.
- Pruebas rojo/verde iniciales en stems-tests-red.log. Suite final: 52 unittest
  OK, 9.381 s (`verification/tests-stems.log`). Ruff check/format verdes.
  Regresiones cubren cortes de fuentes, neutro, pitch/seek, cambio de archivo,
  controles A/B independientes, caché 48k→44.1k, corrupción/rutas y cancelación.
- Cancelación real: `verification/stems-cancel.json`, proceso terminado y sin
  worker huérfano detectado mediante Win32_Process.
- UI nativa: `stems-python.json`, 86 callbacks, cero underflows en análisis/
  separación con reproducción activa y en reproducción posterior; tres modos.
  Reconstrucción neutra tras remuestreo: error máximo 1.863e-9, captura PNG y WAV.
- Build PyInstaller verde: build-stems.log (113.455 s). EXE 142120917 bytes;
  SHA256 c659b3698f14c63c1623ceb7eeead03447bd073b351f2aa70f9bb80980244783.
  Respaldo anterior: dist/VIRTUALIADJ.before-stems.exe.
- EXE nativo con caché: stems-exe.json pasó, 88 callbacks, cero underflows,
  tres modos, 0.743 s de snapshots y recurso worker presente.
- Documentados uso/límites en README, AGENTS, diseño de separación y log.md.
  Quedan escucha musical, revisión independiente APPROVE y demás bloques del
  plan (beatgrid/scratch/Automix/preescucha); no se presentan como terminados.

- EXE con entrada nueva de 443 Hz (override de fixture) también pasó:
  stems-exe-fresh.json, 88 callbacks, cero underflows y tres modos.
  La caché contiene un manifiesto nuevo con ese archivo de origen y CUDA;
  evidencia de ejecución del worker externo empaquetado en
  stems-exe-fresh-worker.json. No se limitó a reutilizar el resultado anterior.

## 2026-12-19 — Continuación: beats/SYNC y pads FX tipo Hercules

- El usuario indicó «sigue» y pidió efectos/botones «como en la Hercules» «para
  lanzar efectos». Se mantiene el plan aprobado; se añade la botonera visible.
  Preguntado el modelo, se usa por ahora referencia genérica sin mapping supuesto.
- Referencia oficial consultada: producto y manual Hercules Inpulse500; enlaces
  en docs/design/2026-12-19-botonera-fx.md. No se afirma hardware identificado.
- Cuatro pads por deck: delay/reverb/LPF/HPF, colores configurados, latch/hold,
  nivel común y OFF. Liberación al soltar, ocultar/desactivar/cerrar ventana.
  Activación quita bypass y sincroniza checkbox; estados independientes A/B.
- FX inicialmente off; EQ sigue activo. Rampa 5 ms/15 ms configurable, snapshot
  inmutable UI→audio, sin locks/I/O/Qt en callback. El release atenúa la cola.
- Se conservan beats y cobertura del análisis real, se convierten al rate del
  motor y se pintan en waveforms. Vista temporal de 12 s configurable y overview
  completo. Sin beats extrapolados ni downbeats inventados.
- SYNC mediante cola validada por identidad de pista: consumo de comandos de
  ambos decks y alineación de tempo/fase en el mismo bloque. Tempo-only fuera de
  cobertura, estados visibles y rechazo de pitch fuera de rango/cargas obsoletas.
  No es bloqueo continuo. get_buffer conserva API pública por defecto.
- Corregidos separadores UTF-8 dañados en config.json. Se mantienen los tres EQ
  tradicionales y los modos por fuentes existentes, sin nuevas instalaciones.
- Rojo documentado: beatgrid-tests-red.log y fx-tests-red.log. Suite final:
  65 unittest OK en 11.277 s, tests-fx-beatgrid.log; Ruff check/format verdes y
  pip check verde en ambos entornos. Una prueba detectó ancho mínimo 1976 px:
  corregido con políticas de tamaño de pads/selector; 1280×720 vuelve a pasar.
- Verificación nativa de fuente: fx-python.json pasó con 86 callbacks y cero
  underflows. Beats detectados 15/16; fase A/B al inicio del bloque SYNC idéntica
  0.1832303779. Se recorrieron seco, cuatro pads, OFF y delay+reverb. Se generaron
  captura PNG y 0.673 s de fragmentos master, pico 0.033647.
- Build PyInstaller verde: build-fx.log, 117.358 s. EXE SHA256
  06f4f49cb46678f0b0bb986c6679fd1d054f659472d4303e4fb871bda20b5314.
  Respaldo anterior dist/VIRTUALIADJ.before-fx.exe. Documentación actualizada.
- Siguen pendientes revisión independiente APPROVE, validación/escucha musical
  y siguientes bloques: scratch/slip/loops, Automix y preescucha.

### Ajuste de layout tras la primera prueba del EXE

- El primer EXE FX pasó audio/pads/SYNC, pero Windows exigió 733 px de alto para
  la configuración de 720. Evidencia conservada en fx-exe-before-layout.json/png.
  La prueba offscreen previa no había detectado esa diferencia de estilo nativo.
- Márgenes/espacios del deck ahora configurados en deck_padding/deck_spacing.
  Prueba Qt nativa ejecutada: mínimo 868×692 y ventana real 1280×720. La
  verificación FX ahora falla si la ventana supera las dimensiones configuradas.
- Se reconstruye el EXE con el ajuste; su SHA anterior se sustituye por el de
  la compilación final que se registre debajo. No se oculta la incidencia.

### Verificación estricta y prioridad del análisis

- La segunda pasada de EXE quedó en 1280×721 y omitió una etapa del test por
  retraso de repintado: fx-exe-before-sequence.json conserva ese resultado fallido.
  El protocolo ahora espera el tiempo de cada etapa secuencialmente; no salta
  pads al demorarse Qt. Espacios finales del deck: padding 6, spacing 3 en config.
- Fuente nativa 1280×720 correcta; se registraron dos underflows al iniciar el
  análisis. Evidencia conservada: fx-python-720-before-priority.json. No se
  descartó ese fallo ni se relajó el criterio de ausencia de underflows.
- Se baja únicamente la prioridad de nuestros hijos de análisis a BELOW_NORMAL
  mediante SetPriorityClass de Windows, antes de sus imports. Configurable en
  analysis.background_priority; no se modifica la prioridad de la UI/audio ni de
  procesos externos. Clase observada en logs: 16384/0x4000 para ambos workers.
- Test real Win32 nuevo: crea hijo spawn, cambia y lee su clase de prioridad.
  Las tres pruebas de análisis pasan. API contrastada con documentación Microsoft:
  https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setpriorityclass
- Nueva fuente nativa completa: fx-python-720.json pasó, 1280×720, 98 callbacks,
  cero underflows y siete etapas de pads; 15/16 beats y misma fase exacta al
  inicio del bloque SYNC. Snapshots 0.743 s. Se reconstruye para validar el EXE.

### Resultado del binario final

- Suite final: 66 unittest OK, 12.360 s. Lint/formato y pip check de ambos
  entornos en verde. Build final build-fx.log: 157.530 s.
- EXE 142144338 bytes, SHA256 b98f0c8c51eef7bbe108f76a05f36df86c819147c63658075f66526f7fdc1d36.
- fx-exe.json: pasó en 1280×720, 98 callbacks, cero underflows, siete estados
  de pads y fase alineada con beats reales de ambos WAV. PNG inspeccionado.
- Regresión del mismo EXE: stems-after-fx.json pasó, 89 callbacks, cero
  underflows durante análisis/reproducción y recorrido EZRemix/Modern/Stems.
- Resumen legible por máquina en verification/final-fx-summary.json.
  Documentación y bitácora actualizadas; no hay nuevos paquetes/modelos.
- Pendientes explícitos: review independiente APPROVE y escucha musical.
  Siguientes bloques aprobados: scratch/slip/loops, Automix y preescucha.

## 2026-12-19 — Referencia de UI confirmada: DJControl Inpulse 500

- El usuario indica explícitamente que la UI se basará en Hercules DJControl
  Inpulse 500. Se resuelve la consulta del modelo y sustituye la referencia
  genérica. Se conservan tema oscuro, neón cian/violeta y acabado físico.
- Consultados nuevamente producto y manual oficiales: ocho pads por deck,
  cuatro botones FX centrales y dos mandos Filter/FX; se distinguen ambas zonas.
  Fuentes y distribución en docs/design/2026-12-19-inpulse-500.md.
- Actualizados AGENTS, README, aprobación, estudio previo, catálogo de modos,
  documento de botonera y log para que la nueva referencia sea consistente.
- Esta intervención registra diseño/dirección; no cambia el runtime ni el EXE
  verificado. La adaptación de distribución sigue pendiente, igual que las
  funciones de performance aún no implementadas. No se declaran ocho pads
  funcionales ni compatibilidad física. No hay instalaciones nuevas.

## 2026-12-19 — Implementación de la primera distribución Inpulse 500

- El usuario indica «SIGUE» tras documentarse la distribución Inpulse 500. Se
  continúa el plan aprobado: ocho pads reales por deck y zona Filter/FX central.
- Audio: ocho Hot Cues con posición tomada en el callback. Un vacío guarda,
  guardado salta durante playback; desde pausa preescucha mientras se mantiene,
  release retorna/pausa, PLAY toma el control. Tokens evitan que releases viejos
  detengan otra preescucha o pista. Seek/borrado cancelan la escucha temporal.
- UI: banco 2×4 por deck separado de cuatro selectores FX centrales. Dos mandos
  A/B, centro seco; selección compartida y cantidad independiente. FX OFF centra
  ambos. Sin selección, filtro bipolar. Giro en A preserva bypass de B.
- Transporte adaptado: SHIFT, PLAY/PAUSE, CUE y SYNC. EQ, biblioteca y stems
  conservados. Estado FX publicado de forma atómica; no hay I/O/locks nuevos
  en el callback. Solo se repinta el pad cuyo valor cambió.
- Hot Cues son de la carga actual; su persistencia queda declarada en log/README.
- Rojo inicial real: inpulse-hotcues-red.log. Suite actual: 80 unittest OK,
  18.486 s; tests-inpulse.log. Ruff check/format verdes, pip check verde.
- Primeras pruebas de fuente fallaron solo por altura nativa 734/725: evidencias
  inpulse-python-before-layout.json y before-status-layout.json. La barra de
  estado se creaba tarde; ahora se inicializa al construir la ventana. Márgenes,
  pads, faders y meter ajustados mediante configuración.
- Fuente nativa inpulse-python.json pasó, 1280×720, 101 callbacks, cero underflows,
  16 Hot Cues, cuatro selectores FX, B con cantidad 0 y fase alineada con 15/16
  beats detectados. Snapshots 0.743 s. Se compila y verifica el EXE a continuación.
- Respaldo: dist/VIRTUALIADJ.before-inpulse.exe. No se han instalado paquetes,
  modelos ni drivers nuevos. Review independiente APPROVE sigue pendiente.

### Refinamiento de SHIFT y transporte

- PLAY/PAUSE consolidado en un botón; MIDI play_pause usa la misma acción. La
  regresión de stems no vuelve a pulsar PLAY si ya está reproduciendo, evitando
  que el nuevo toggle pause la prueba tras preparar fuentes.
- Se detectó que un modificador solo momentáneo no era cómodo con un ratón. Test
  rojo real en inpulse-shift-red.log; SHIFT ahora arma el próximo borrado por
  clic, se consume al pulsar el pad y se limpia al desactivar ventana. La tecla
  Shift sigue disponible. No se alteró el resto del transporte para esta mejora.
- Suite final de código: 81 unittest OK, 24.112 s; tests-inpulse.log. Ruff y pip
  check de ambos entornos verdes. Se compila el EXE final con este ajuste.

### Resultado del EXE Inpulse 500

- Build final verde: build-inpulse.log, 127.324 s. Binario 142151579 bytes,
  SHA256 2862de69ea68b92cd8c0b0863747929ce910f8b6cbc17a42c62fe76b6fa079fe.
- inpulse-exe.json pasó: 1280×720, 106 callbacks, cero underflows, 16 Hot Cues
  reales guardados, cuatro selectores FX, cantidad B=0 y SYNC de fase verificado.
  Captura inpulse-exe.png inspeccionada: bancos 2×4, FX central y transporte
  SHIFT/PLAY-PAUSE/CUE/SYNC. Snapshots reales 0.720 s.
- Regresión del mismo EXE: inpulse-stems.json pasó, 87 callbacks y cero
  underflows durante análisis/reproducción; EZRemix/Modern/Stems recorridos.
- 81 pruebas verdes (24.112 s), Ruff check/format verdes y pip check verde en
  los dos entornos. Resumen verificable en final-inpulse-summary.json.
- Documentación actualizada. Persistencia de Hot Cues y review independiente
  APPROVE pendientes. No se afirma integración con hardware físico.

## 2026-12-19 — Renombrado autorizado a PILLDJ y documentación consolidada

- El usuario pide documentarlo todo y cambiar el nombre del proyecto y de todo
  a PILLDJ. Alcance ejecutado: UI/Qt, ejecutable/spec, variables, rutas, datos,
  ajustes, documentación y carpeta canónica. Sin nuevas funciones de audio.
- Identidad central en branding.json; utils/identity.py comparte nombre/aliases.
  Recursos desacoplados en utils/resources.py y config mantiene su API de recurso.
  PILLDJ_* gana sobre los aliases anteriores para configuración/mappings/logs.
- Migración de datos aditiva y QSettings: no sobrescribir valores PILLDJ nuevos
  ni borrar origen. Tests reales de copia byte a byte/INI, identidad visible y
  prioridad de variables. Rojo inicial en pilldj-identity-red.log.
- Windows bloqueó renombrar la raíz por un handle abierto. No se cerraron apps.
  Rutas absolutas verificadas dentro de D:/PROJECTS antes del traslado: se movieron
  28 elementos a D:/PROJECTS/PILLDJ y se dejaron junctions/hardlinks de compatibilidad
  en la raíz antigua. Detalle: pilldj-folder-migration.json. Editar solo la ruta
  canónica para evitar trabajar por accesos heredados.
- Metadatos de venv/activación ajustados al nuevo directorio; pip funciona desde
  PILLDJ y pip check verde en ambos entornos. No se reinstalan paquetes/modelos.
- Datos reales copiados: 46 archivos, 151898507 bytes; modelo HTDemucs conservado
  con SHA256 8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4.
  Nuevas rutas de modelo/caché/Python y checksum en pilldj-data-migration.json.
- Suite tras traslado: 86 unittest OK, 18.431 s, tests-pilldj.log; Ruff verde.
- README reescrito e índice docs/README.md: uso, arquitectura, configuración
  completa (152 parámetros), estado/pendientes, verificación y guía de renombrado.
  Historial memory/JSON/WAV/PNG/ZIP previos conservado. Marcas externas no cambian.
- PILLDJ.spec incluye branding y nombre de producto Windows. Se detectó que
  FileVersionInfo de .NET omitía los nombres sin cadenas FileVersion/ProductVersion;
  se añaden desde binary_version=[0,0,0,0] de branding, valor técnico sin release
  semántico publicado. Se contrasta el comportamiento con fuente Microsoft y se
  verifica el resultado nativo al terminar el build.
- Los EXE antiguos se archivan como históricos en verification/legacy-dist,
  preservando sus nombres/bytes. Solo dist/PILLDJ.exe será la entrega activa.
- Review independiente APPROVE y demás límites previos siguen pendientes.

### Resultado del renombrado PILLDJ

- Build final verde: build-pilldj.log, 162.113 s. Binario 142156381 bytes,
  SHA256 318026b79ebc74824915f5786a8a9565bb48ebcdba55dd9fcc4c739add353b07. Metadatos nativos Windows ProductName,
  FileDescription e InternalName PILLDJ; OriginalFilename PILLDJ.exe.
- pilldj-console.json pasó: marca/ventana PILLDJ, 1280×720, 108 callbacks,
  cero underflows; captura pilldj-console.png inspeccionada.
- pilldj-stems.json pasó: 87 callbacks, cero underflows y tres modos por fuentes.
  Worker real con entrada nueva de 449 Hz: CUDA, RTX3060Ti, 11.5 s,
  577916416 bytes de GPU máxima, modelo con checksum conservado. Evidencia en
  pilldj-fresh-worker.json y su manifiesto de caché bajo LOCALAPPDATA/PILLDJ.
- Primera ejecución migró dos claves QSettings reales. Migración de archivos
  idempotente: la siguiente ejecución copió cero porque ya estaban disponibles.
- 86 unittest OK; pip check verde en ambos entornos trasladados. CLI --help
  PILLDJ verificada. dist contiene solo PILLDJ.exe; seis binarios previos se
  conservan en verification/legacy-dist. Vínculos superiores comprobados con
  samefile: main, spec, branding, README y AGENTS apuntan al mismo archivo.
- Documentación consolidada y enlaces locales verificados. Resumen de cierre:
  verification/final-pilldj-summary.json. No se instalaron paquetes/modelos.
- Se preservan historia/aliases; review independiente APPROVE y demás límites
  anteriores siguen explícitamente pendientes.

## 2026-12-19 — Hot Cues persistentes, continuación aprobada

- Usuario: «SIGUE» tras señalar persistencia como siguiente bloque. Plan y
  criterios en docs/design/2026-12-19-hotcues-persistentes.md. Sin dependencias.
- Rojo: test_hotcue_store falló por módulo inexistente. Verde inicial: cinco
  pruebas con WAV/JSON reales; ampliadas a siete y una prueba Qt de reapertura.
- AudioTrack conserva identidad de contenido/restauración. Callback dueño del
  snapshot asociado a pista; emite cambios de slot/segundos en deque, sin I/O ni
  locks. Los eventos sobreviven a cambiar de pista antes del siguiente poll.
- HotCueStore usa SHA-256 de bytes completos, carpeta configurable local, caché
  protegida solo fuera de audio, worker serial y temporal/fsync/os.replace.
  Renombrar/mover conserva; cambiar bytes/etiquetas crea otra identidad. Corruptos
  se conservan con aviso; errores de escritura se notifican y permiten reintento.
- Integración Qt: restauración previa a la carga, refresco de memoria al aceptarla,
  recogida de cambios de ambos decks y cierre tras parar el productor de audio.
- Primer pase completo (tests-hotcues-final.log) falló: WinError32 al cerrar Qt
  durante análisis y liberar la fixture. Se rastrean/cancelan/esperan coordinadores;
  el hijo deja de mantener SoundFile abierto durante librosa y se termina al
  cancelar. Test conserva el cierre antes del poll y verifica hilo finalizado.
- Repetición corregida: 94 unittest OK, 28.398 s (tests-hotcues-corrected.log).
  Ruff check/format verdes, 56 archivos. pip check verde en ambos entornos.
- Fuente con salida física pasó: cues-python.json, 131 callbacks, cero underflows,
  16 puntos y JSON en disco coincidente, ventana1280×720. Metadatos de fixtures
  aislados en hotcues-verification-20261219. Se amplía --verify-fx para comparar
  restauración en otro proceso, sin inventar puntos.
- Documentación de uso, arquitectura, configuración, estado, diseño y deudas
  actualizada. Binario anterior preservado en legacy-dist/PILLDJ-before-hotcues.exe.
  Build y prueba nativa de recuperación en curso; no se declara APPROVE.
- Límites explícitos: pads cargados sin sincronización en directo, sin coordinación
  entre instancias; cierres forzados pueden perder pendientes. Review independiente
  APPROVE y escucha musical siguen pendientes.

### Ajustes de cierre y evidencia de identidad

- El cierre detiene el stream antes de esperar a los workers, para silenciar
  inmediatamente y después recoger/confirmar los cues ya ejecutados.
- Verificación encontró PEAK en WAV FLOAT: su timestamp cambia al regenerar la
  misma señal. La identidad por bytes distingue correctamente esos archivos.
  Para probar recuperación real se reutilizan copias byte a byte; el verificador
  comprueba muestras/rate exactos antes de aceptar la reutilización. No se toca
  el archivo musical del usuario ni se prefijan cues para hacer pasar la prueba.
- verification.reuse_fixture_files=false por defecto; true solo en el JSON de
  esta prueba. Regresión nueva exige conservar los bytes y rechazar fixtures con
  muestras/rate distintos. Suite final: 95 OK, 24.471 s; lint/format verdes.
- Scripts reproducibles: verification/run_hotcue_native.ps1 y compare_hotcues.py.
  El segundo falla si las claves o los 16 frames restaurados difieren entre
  procesos. Nuevo build con ese verificador en curso.

### Resultado nativo final de Hot Cues persistentes

- Build release verde, 126.375 s, sin cambios de código durante empaquetado.
  dist/PILLDJ.exe: 142165570 bytes, SHA256
  e3a36abfa113f344f14ac8c08f1f5d12488208ea8e20adca8f405601d4c487b0.
  Identidad Windows ProductName/FileDescription PILLDJ, OriginalFilename PILLDJ.exe.
- Primera ejecución nativa: cues-exe-first.json, 106 callbacks, cero underflows.
  Recuperó exactamente los 16 frames guardados en la ejecución de fuentes.
- Segundo proceso nativo: cues-exe-restart.json, 108 callbacks, cero underflows.
  Recuperó exactamente los 16 frames guardados por el primer EXE. Rutas de entrada
  distintas con bytes idénticos comprobados por SHA-256; guardado por acciones reales.
- Ambos verificaron JSON de disco coincidente con los puntos del callback y ventana
  1280×720. Captura cues-exe-first.png inspeccionada: marca PILLDJ y 16 pads llenos.
- cues-stems.json pasó sobre el mismo EXE. Comparación automatizada completa pasó
  (run_hotcue_native.ps1 + compare_hotcues.py), resumen final en
  verification/final-hotcues-summary.json. No se instalaron paquetes/modelos.
- Suite release 95 OK (24.471 s), lint/format verdes, pip check verde en ambos
  entornos. Enlaces de compatibilidad principales siguen samefile=true.
- Documentación y deudas actualizadas; revisión independiente APPROVE y escucha
  musical humana pendientes. No se declara paridad de hardware ni sincronización
  visual en vivo de los cues de una misma pista en ambos decks.

- Detalle stems final: 87 callbacks, cero underflows durante análisis y playback;
  EZRemix/Modern/Stems ejercitados, error máximo de reconstrucción 1.86e-9.
- Snapshot local verification/source-hotcues.zip y manifiesto SHA-256 de 90
  archivos de fuentes/config/docs/scripts. Comprobados 17 Markdown: cero enlaces
  locales rotos. Artefactos permanecen locales; ninguna revisión APPROVE implícita.

## 2026-12-20 — Inpulse 500 física, FX y transporte en curso

- «SIGUE» continúa el bloque aprobado; usuario exige compatibilidad física con
  DJControl Inpulse 500, SYNC y más FX asignables. Plan actualizado en
  docs/design/2026-12-20-inpulse-midi-fx-jog.md. Sin nuevas instalaciones.
- Se detectaron entrada MIDI DJControl Inpulse 500 0, salida 500 1 y dispositivo
  WASAPI de cuatro salidas a 44100 Hz. Tras el cambio de día dejó de estar presente;
  se pidió reconectarlo para prueba en vivo. La petición no es otra aprobación.
- Captura inicial limitada; segunda captura recibió 8676 eventos en 15 minutos.
  Registró SYNC A/B, PLAY, touch/rotación, varios pads/faders/EQ/Filter. No todos los
  FX llegaron al archivo: escritura O(N²) retrasó el consumidor y al acabar quedó
  cola pendiente. El último evento procesado pertenecía a t=295 s, no a t=900 s.
  Usuario confirmó LEDs FX1-4 encendidos por mensajes MIDI de prueba documentados.
- Se sustituye diagnóstico por controllers/capture.py: JSONL incremental/worker,
  sin I/O en callback. Regresión de 10000 eventos pasó en 0.290 s sin perder cola.
- MIDI genérico ampliado: prefix de modelo exacto con sufijo Windows, 14 bits,
  center/deadband, ambos flancos, args declarativos, encoders two's complement,
  validación individual y salida/feedback sin escrituras desde audio.
- FX nuevos reales: Flanger, Tremolo, Gate y Crusher; cuatro slots reasignables,
  swap de duplicados, liberación segura y guardado QSettings. Pruebas de samples,
  continuidad por partición, dry/amount0 y ownership de pulsaciones en verde.
- Rojo de jog: cinco AttributeError por API ausente; verde: scratch positivo/
  negativo, nudge con timeout sin cambiar pitch, Slip, límites y tokens obsoletos.
  UI circular, VINYL/SLIP, ratón y ruta MIDI en implementación/verificación.
- Suite intermedia 103 OK en 27.072 s antes de integrar jog; resultados finales,
  build, hardware y documentación de entrega todavía pendientes. No APPROVE.

### Verificación física y correcciones de esta etapa

- Usuario reconectó la mesa. WASAPI/44100 rechazó canales=2 (PaError -9998) y
  aceptó canales=4; MME/DirectSound también aceptaron dos. La primera llamada
  dependiente a lanzar verificación tras fallar el preflight no encontró su JSON
  de config; no produjo un resultado válido y se conserva su stderr de diagnóstico.
- Se distingue canales DSP/físicos, enrutado master configurable y silencio para
  salidas sin ruta. Formato automático prueba requerido y capacidad completa.
  Rojo: dos CallbackAbort al dar sink de cuatro columnas; verde: master correcto,
  canales extra a cero y orden de ruta preservado. Preferencia por dispositivo/API
  en config; Inpulse 500 por WASAPI si está presente, sin cambiar defaults Windows.
- Prueba física PILLDJ fuente: inpulse-controller-live.json PASSED; usuario pulsó
  FX1-4 y Flanger/Tremolo/Gate/Crusher llegaron al DSP por MIDI real. 1613 callbacks,
  cero underflows, 14.071 s de snapshots y 2193 mensajes JSONL. La prueba terminó
  tras el último press; se capturó release de FX4 aparte (2 mensajes, PASSED).
- Las sondas preliminares de LED/captura terminaron con exit1 al revisar sesiones;
  su motivo final no quedó guardado como stderr. No se etiquetan como pruebas
  completas: se conserva solo mensajes enviados, observación del usuario y datos
  capturados. La prueba física posterior sí devolvió exit0 con informe PASSED.
- Decoder/UI: bytes físicos seleccionados para regresiones de SYNC A/B con fase,
  hold/release de cuatro FX reasignados, scratch/touch y pad momentáneo. 43 bindings
  activas, 27 pendientes. Rotación positiva CC10 del jog B tiene cobertura del
  decoder/protocolo pero falta la captura específica; se documenta ese alcance.
- Prueba automática fuente inpulse-performance-python.json PASSED: ocho FX,
  16 cues, SYNC, scratch inverso, nudge1.2 y Slip que vuelve al timeline real;
  186 callbacks de reproducción y cero underflows, ventana1280x720.
- Primer pase final de 122 tests falló en pérdida de foco del jog: changeEvent no
  recibía WindowDeactivate. Se pasa a event; caso de ratón/MIDI verde y repetición
  completa: 122 OK en 41.451 s. Ruff/format verdes, 66 archivos; pip check verde
  en ambos entornos. No se instalaron paquetes/modelos.
- Mantener conserva propietarios por fuente. Asignaciones duplicadas intercambian
  slots, apagan FX y centran UI; QSettings real conserva el banco. Mejorados labels
  y estado VINYL/SLIP; la prueba fuente física fue maximizada por el usuario y
  no se usa esa captura como comprobación del tamaño nativo1280x720.
- Build en curso, binario anterior conservado en legacy-dist/PILLDJ-before-inpulse-midi-fx.exe.
  Docs actualizadas con los 193 parámetros actuales, perfil parcial y límites.
  Revisión independiente APPROVE, ASIO, PFL y calidad musical humana pendientes.


## 20/12/2026 — UI rechazada: compilación suspendida y rediseño hardware

- El usuario cancela la compilación y pide UI mucho más oscura, visual y neón,
  con controles que parezcan hardware. No se inicia otro PyInstaller. La compilación
  anterior ya había terminado en 247.673 s al llegar la cancelación; su EXE conserva
  la UI rechazada. Performance EXE pasó; stems EXE falló por análisis sin resultado
  (inpulse-stems-exe.json). Esa entrega no se certifica.
- Referencia Inpulse 500 mantenida. Widgets Qt reales: chasis texturado/tornillos,
  jogs metálicos grandes, perillas estriadas, pads de goma cian/violeta, PLAY verde,
  EQ visible y tres medidores LED A/master/B, cuatro botones FX con número/nombre,
  faders metálicos, biblioteca OLED y ajustes avanzados en SETUP. Mismos handlers
  de transporte/MIDI/DSP; no se generan BPM, waveforms ni niveles ficticios.
- imagegen produjo un concepto y textura anodizada. Concepto solo ilustrativo en
  docs/design/assets/pilldj-hardware-concept.png; textura local distribuida en
  themes/assets/black-anodized.png. Sin instalar paquetes/fuentes/modelos nuevos.
- Configuración appearance.hardware y métricas adaptables; catálogo documental
  regenerado con 215 parámetros. Documentos de estado, uso, arquitectura, verificación,
  README/AGENTS y diseño actualizados. Se retiran referencias a un resumen final
  que no se había generado. La aprobación visual y review APPROVE siguen pendientes.
- Qt offscreen no descubre fuentes Windows en esta máquina: capturas con cuadrados.
  Se contrasta usando Qt nativo, con fuentes existentes y sin instalarlas. Capturas
  reales de fuentes 1600x1000 y 1280x720 en verification/hardware-ui-playing-*.png.
  Los WAV son fixtures de prueba explícitas, analizadas por librosa y reproducidas.
- Primera prueba del script de captura usó is_playing en vez de playing; error
  corregido y log conservado en hardware-ui-first-preview-error.log. Primer pase
  funcional nativo: 122 tests OK en 96.043 s; Ruff/format verdes, 67 archivos.
- Render nativo inicial produjo 62 underflows; caché de discos redujo a 14, paneles/
  teclas a 8 y preparación del primer frame/capturas fuera del stream a 4. No son
  pases de audio aprobados. Se conservan JSON/logs por etapa, sin cambiar sus resultados.
  Perfil de UI registra un paint de botón de 908 ms y 2 underflows en reproducción;
  se sustituye el glifo de confirmación SYNC por luz de estado para evitar búsqueda
  tardía de fuentes. El último resultado debe comprobarse, no se presupone verde.
- Se guarda solo el último estado real después de parar PortAudio para generar PNG;
  ningún resize/grab/compresión de la vista previa se ejecuta en el callback de audio.


### 20/12/2026 — ampliación aprobada por el usuario

- El usuario indica que faltan elementos: selectores de colores encima de los pads,
  aspecto todavía más negro/físico, optimizar pantalla y añadir menús de archivos.
  Exige siempre maximizada. main.py ahora abre maximizado tras restaurar QSettings.
- Aprueba explícitamente el plan docs/design/2026-12-20-bancos-y-archivos.md:
  «Sí: los cuatro bancos y el menú Archivo». Autoriza HOT CUE/LOOP/SLICER/SAMPLER
  reales e importación local de carpetas. No volver a solicitar ese permiso.
- Oscurecidos chasis/jogs; PLAY y CUE pasan a teclas circulares; color de deck B
  aplicado a sus botones. Compilación sigue suspendida.
- Antes de este bloque, suite 122 OK en 69.719 s, Ruff/format verdes (67 archivos).
  hardware-ui-performance.json pasó en ventana fija1280x720:159callbacks,0underflows.
  Otro pase maximizado1920x1009 registró2underflows: aún no se certifica audio
  maximizado ni redimensionar durante reproducción. Informes preservados.


### 20/12/2026 — bancos reales, Archivo y verificación

- Implementados comandos Loop (beats detectados e IN/OUT/EXIT), Slicer momentáneo
  con timeline/token y Sampler one-shot independiente de decks/crossfader. Regiones
  sin extrapolación, rampas de borde, arrays inmutables y límites de archivo/RAM.
  UI con cuatro selectores RGB sobre pads, carga de muestras en worker y descarte
  por generación; cierres liberan tokens/cancelan resultados sin tocar Qt desde workers.
- Archivo añade archivos/carpeta recursiva, carga A/B y salir con atajos. Un lote
  por tick Qt, deduplicación por ruta, lectura de metadata fuera de audio. Se omiten
  symlinks/junctions por defecto y se evitan ciclos al seguir enlaces. Todos los
  filtros de archivos proceden de library.extensions, no listas distintas por diálogo.
- Rojo inicial:11 tests transporte y módulo Sampler inexistente. Verde: pruebas de
  repetición de región, pitch, seek, track change, Slicer con retorno y tokens, voces
  simultáneas, límites y master real independiente. Un test UI EXIT necesitó el tick
  de refresh tras el callback antes de pulsar el botón; no se ocultó el fallo.
- Se detectó fuga de3samples del fade anterior al cargar pista durante Slicer:
  rojo capturado en banks-slicer-new-track-red.log; load/stop/pause limpian la rampa
  y el ancla. Regresión verde. SYNC de loop subbeat reportaba fase imposible tras
  envolver posición: rojo banks-subbeat-sync-red.log; BeatGrid ahora filtra candidatos
  dentro de límites y conserva solo tempo si no hay fase compatible. Regresión verde.
- Suite150 OK en70.219s (banks-release-source-tests.log), Ruff/format verdes73archivos.
  Tras los últimos ajustes de arranque/layout se repitieron7tests de consola y4UI
  de bancos: verdes. No se repiten checks DSP ajenos a esos cambios por rutina.
- banks-native.json pasó por los cuatro bancos,16HotCues reales, loop, Slicer,
  Sampler con decks pausados, STOP, tres archivos y Archivo, en Realtek física.
  196callbacks y0underflows. Capturas después de parar stream, WAV de snapshots.
  Primer pase falló al buscar Slicer en frame0 anterior al primer beat: corregida
  la secuencia de prueba para buscar el primer beat detectado y esperar al callback.
- Monitores: pasadas maximizadas1920x1129 dentro de1920x1152 y1920x1009 dentro de
  1920x1032. No se confunde otro monitor/área de trabajo con ventana fuera de pantalla.
- Diagnóstico final: main aplicaba tema dos veces. El segundo load_skin reducía
  PLAY56x56 a56x34 y pads48 a34; evidencia banks-double-theme-diagnostic.log.
  MainWindow ya aplica tema: retirado el segundo aplicado en main. El verificador
  ahora comprueba geometría circular. Escala de referencia ajustada a1600x1100 y
  biblioteca reserva tres filas visibles; altura auxiliar fija alinea ambos jogs.
- Biblioteca y muestras son de sesión. MIDI de bancos/loop nuevos no validado;
  perfil previo43bindings activas se conserva. No se instalaron dependencias ni se
  compiló. Review APPROVE, aprobación visual, PFL/ASIO y fallo de stems del EXE
  anterior siguen pendientes. Documentación de uso/arquitectura/config/estado actualizada.


### Cierre de la verificación de fuentes — 20/12/2026

- Retirado el segundo aplicado del tema en main, conservando el de MainWindow.
  Prueba nativa final pasa con controles circulares A/B51x51, pads44px y fuente10pt
  a1920x1009 dentro de1920x1032 disponibles. Tres filas reales de tabla visibles.
- banks-native.json PASSED:196callbacks,0underflows,1.718s de snapshots WAV,
  pico0.0252391147.16HotCues,loop1beat(22528–44544frames),Slicer slot2 con retorno,
  Sampler audible con ambos decks pausados, STOP y3archivos recursivos sin duplicar.
  Captura banks-native.png y menú real banks-native-archivo.png inspeccionados.
-150tests completos OK y después11regresiones de UI/layout OK tras el ajuste de
  escala/arranque. Ruff/format verdes73archivos. Catálogo242parámetros documentados.
- Este resultado es Python/Qt nativo, no nuevo EXE ni certificación de todos los
  controles físicos. Compilación suspendida, aprobación visual/review APPROVE
  pendientes. Los reportes fallidos anteriores se conservaron con nombres propios.

- Resumen con hashes de fuentes/artefactos: verification/final-banks-source-summary.json.
  Se abrió main.py con pythonw para revisión interactiva; estado real de ventana
  en verification/live-preview-window.json. No es el EXE antiguo ni un nuevo build.


## 20/12/2026 — pulido solicitado, FX directos y marca

- Usuario confirma: ondas juntas arriba, platos en extremos; colores de Hot Cue
  como VirtualDJ. B se refleja sin cambiar asignación de deck, numeración ni DSP.
- Revisadas fuentes oficiales de VirtualDJ: selector Simple con hex y manual de
  nonColoredPOI. Secuencia por cue citada en foro oficial2024: rojo/rosa/azul/
  amarillo/verde/magenta/cian/violeta; no se presenta como única configuración universal.
  Referencias y alcance en docs/design/2026-12-20-pulido-luces-fx.md.
- Banco apagado neutro; seleccionado rellena membrana. Cues guardados usan RGB
  por slot, vacíos apagados; borrado apaga. Contraste automático en colores claros,
  leyendas Bahnschrift, números/captions jerarquizados. Sin animaciones de actividad
  ficticia ni nuevos mensajes RGB MIDI. Parámetros visuales en config.
- Cada FX tiene combo visible y flecha, más tecla separada ON/OFF. Se reutiliza
  assign_effect, intercambio de duplicados, reseteo seguro y QSettings. La rueda
  sobre combo cerrado se ignora.4tests nuevos fallaron al faltar combos/paleta;
  pasan tras implementar. Icono null falló y ahora pasa en test de identidad.
- SVG propio de píldora neón: ui/branding.py lo renderiza/cacha. Icono en ventana,
  marca y AppUserModelID Windows por proceso; ICO7tamaños reales y PNG exportados
  con Qt/struct, sin paquetes nuevos. Spec preparado, sin ejecutar PyInstaller.
- 154tests OK en71.122s (polish-full-tests.log).7tests consola y4UI del pulido
  verdes tras ajuste final. Ruff/format verdes75archivos. No subagentes/reviewAPPROVE.
- Medición real del combo: campo48px, FLANGER53px, Flanger40px; se usa título legible
  en listas. Etiquetas largas de EQ ahora aprovechan ancho del grupo junto al knob.
- polish-native.json PASSED:196callbacks,0underflows,1.718s de snapshots reales,
  ventana1920x1009 maximizada,16cuesRGB,4bancos,Sampler/STOP y Flanger seleccionado
  desde combo0, activo en DSP. PNG de consola, rack, lista y cues inspeccionados.
- La instancia anterior ya no estaba abierta al revisar procesos; no se forzó su
  cierre ni se alteró una sesión ajena. Se prepara nueva apertura desde fuentes.
- Compilación sigue suspendida. Perfil MIDI previo se conserva; iluminación RGB
  física/nuevos bancos y revisión independiente continúan sin certificar.

- Resumen final del pulido: verification/final-polish-source-summary.json, con
  hashes de fuentes/artefactos y comprobación de que el reporte es posterior al
  último cambio de código/config. App reabierta desde main.py con pythonw;
  ventana nativa visible/maximizada y WM_GETICON no nulo, evidencia en
  verification/polish-live-window.json. No se recompiló el ejecutable.

### 20/12/2026 — Píldora, EQ y retroiluminación de bancos

- Usuario confirma GAIN/HIGH/MID/LOW fijos aunque cambie modo; solicita chasis
  más negro, píldora iluminada, neón EQ y arreglar luz en Slicer y otros bancos.
  Precisa LOOP celeste y SLICER azul oscuro/morado: UI usa #39D8FF / #6545FF.
- Neón y oscuridad configurables, SVG más luminoso y PNG/ICO reexportados con
  Qt ya instalado. No PyInstaller ni dependencias nuevas. Compilación suspendida.
- Pads/bancos tienen estados off/ready/active derivados de beatgrid, transporte,
  gesto y muestra real. Hot Cues vacíos y samples sin cargar apagados. No MIDI
  nuevo ni afirmación de iluminación física validada.
- Regresiones iniciales rojas (neon-red-tests.log): faltaban luz de disponibilidad,
  colores y referencias/valores fijos de EQ. Implementado sin recentrar mandos;
  funciones del modo aparte en tooltips. 14 pruebas dirigidas verdes; después
  157 pruebas completas verdes en 76.591s (neon-full-tests.log).
- Al ampliar estados se detectaron dos omisiones de caché: jog inmóvil dejaba
  Slicer disponible y OUT seguía deshabilitado tras avanzar desde IN sin rejilla.
  Dos regresiones rojas reales en neon-cache-red-tests.log. Se incluye ese estado
  en el refresco. Un primer borrador de test usó frames=0 durante scratch y
  quedó mal ubicado; corregido a buffer positivo y métodos separados antes del
  rojo reproducible. El callback físico siempre usa frames positivos.
- Cierre de este ajuste: 19 tests dirigidos bancos/EQ/config verdes en13.528s,
  Ruff check/format verdes75archivos (neon-final-lint.log). Catálogo regenerado
  desde config con278parámetros; uso/arquitectura/estado/Inpulse/diseño actualizados.
- neon-native.json PASSED:197callbacks,0underflows,1.718s de snapshots reales,
  Realtek estéreo,1920x1009 maximizada. Estados capturados tras parar PortAudio:
  LOOPceleste activo/disponible/no disponible, Slicerazulvioleta pulsado/soltado/
  pausa y Sampler cargado/activo/STOP/vacío. Pico offline sampler0.009999998.
  PNGs de consola, loop-slicer y slicer-ready inspeccionados visualmente.
- No había instancia PILLDJ al comprobar procesos; se abrió main.py con pythonw
  sin cerrar sesiones. Ventana nativa visible/maximizada e icono presentes:
  verification/neon-live-window.json,PID37192. Compilación sigue suspendida,
  review independiente APPROVE y nuevas luces físicas siguen pendientes.

### 20/12/2026 — Número y geometría permanentes de mandos EQ

- Usuario detecta que cambiar modo aún añade/quita potenciómetros. Causa: AUX
  seguía en la rejilla, con visibilidad variable; la prueba anterior solo cubría
  texto/valor. Se reconoce y corrige ese límite, sin ampliar DSP ni mappings.
- Panel principal de cuatro filas permanentes: GAIN/HIGH/MID/LOW por deck. AUX
  trasladado a SETUP → EQ adicional, visible y habilitado en cuatro bandas/Stems,
  deshabilitado en los demás; conserva valor y callback real.
- Nueva regresión roja en fixed-eq-red-tests.log. Tras cambio, se espera al
  asentamiento inicial de Qt para medir baseline; nueve tests de consola verdes
  en4.526s, con conteo de ocho mandos y coordenadas/tamaños idénticos en seis
  modos de ambos decks. Prueba de SETUP ampliada para acceso y DSP de AUX.
- La prueba combinada aún detectó movimiento inicial por maximizado Windows;
  la regresión usa una ventana compacta fija, geometría relativa al mixer y
  tamaño de ventana constante. La prueba nativa verifica maximizado por separado.
  Resultado final:25 tests verdes en20.720s (fixed-eq-targeted-tests.log),
  Ruff/format verdes75archivos (fixed-eq-lint.log).
- fixed-eq-native.json PASSED:194callbacks,0underflows,1920x1129 maximizada.
  Capturas de cuatro bandas/Isolator/Tradicional:8mandos de60x60 en las mismas
  coordenadas. Dos capturas inspeccionadas. Sin cambios en audio/controladores
  ni nuevas dependencias. Se reabre main.py tras comprobar que no había otra
  sesión PILLDJ. Compilación suspendida y review independiente pendientes.

### 20/12/2026 — Análisis FX, suspensión en seco y versión visible

- Usuario aprueba UI y pide más FX/análisis. Después autoriza corregir cálculo
  de FX apagados y pide versión visible. Nuevos FX requieren plan aprobado;
  se aplica skill plan, respetando comandos y reglas Python de este proyecto.
- Referencias oficiales consultadas: manual FX VirtualDJ; catálogo y control
  musical Serato; manual DJUCED. Plan concreto: ocho FX en dos etapas, BPM y
  presets, más prioridades separadas de PFL/soft takeover/persistencia/beatgrid.
  docs/design/2026-12-20-ampliacion-fx-y-mejoras.md. Aprobación solicitada; no
  instalar nada ni activar efectos/mappings nuevos durante la propuesta.
- Rojo: fx-idle-version-red.log registra falta de suspensión/limpieza y versión.
  Verde: efectos sin contribución omiten process; al terminar release se limpia
  su memoria, manteniendo parámetros. Se comprueba no reaparición de audio viejo
  por selección/cantidad/bypass, y EQ independiente. Versión v0.0.0.0 desde
  branding.binary_version, visible junto a la marca y en metadatos Qt.
- Benchmark reproducible offline profile_fx_idle.py: dos cadenas estéreo,
  44100/1024,64mediciones. Seco p50:11.14375→0.68245ms (~93.88% menos);
  cuatro activos después p50:10.53635ms. No CPU global ni garantía real-time.
  fx-idle-before.json/fx-idle-after.json incluyen hash de código para comparar.
- 29pruebas dirigidas y165 completas verdes (82.294s); prueba nativa PASSED con
  196callbacks,0underflows,versión Qt/UI coincidente. Captura inspeccionada;
  geometría física estable en tres modos. Fuentes siguen sin compilar y review
  independiente APPROVE pendiente. No nuevas dependencias/modelos.
- Ruff/format verdes76archivos. App reabierta desde fuentes sin otra sesión
  PILLDJ abierta; ventana visible/maximizada,PID21372. Resumen con hashes y
  comprobación de reporte posterior a fuentes: final-fx-idle-version-summary.json.

### 20/12/2026 — Loop Roll y AUTOLOOP (en curso)

- Usuario corrige luces de banco e indica «lo quiero como looproll los pads».
  Confirmación posterior: AUTOLOOP separado, girar mitad/doble, pulsar conmuta,
  recuerda última talla por deck, hasta32beats. Plan documentado y aprobado en
  docs/design/2026-12-20-looproll-autoloop.md. No aprobar por extensión nuevos FX.
- Manuales Hercules/Serato y mapeo oficial VirtualDJ revisados por web: pads
  Roll momentáneos y encoder independiente. HTTP403 al descargar PDF directamente;
  no se afirma inspección local de tablas RGB. Sin instalaciones.
- Implementado gesto temporal PadGesture compartido por Roll/Slicer, identidad
  de pista/tokens, timeline y pitch reales. Roll al mantener/soltar, SYNC solo
  tempo durante gesto, cancelación por seek/pausa/jog/carga. Luz de banco de ocho
  pads independiente de disponibilidad; color de pulsación configurable.
- Encoder Qt incremental pulsable, separado del EQ y siempre visible con IN/OUT;
  tamaños1/32…32beats, default4, resize anclado, no expansión de beats no detectados,
  selección por deck guardada en QSettings, sin reactivar puntos antiguos.
- Rojo: looproll-red-tests.log y autoloop-red-tests.log. Verdes:27regresiones de
  transporte/bancos y24DSP incluyendoAUTOLOOP;24de UI/consola en14.113s.
  Se amplían pruebas de rueda/arrastre/pulsación, persistencia y replay MIDI.
- Captura controls ya guardada demuestra CC14 +/- en ambos decks; se habilitan
  dos bindings de giro con prueba de replay. Note44 pulsación no encontrado:
  dos bindings documentadas pero desactivadas. Perfil45activas29pendientes.
  Pendiente cerrar pruebas/lint/verificación nativa y documentación final.

### 20/12/2026 — Fluidez, discos, análisis y MIX: aprobación y ejecución en curso

- Usuario autoriza: «Sí: primero fluidez/audio, después archivos y MIX
  (recomendado)». Plan docs/design/2026-12-20-fluidez-archivos-mix.md aprobado.
  Nuevos FX permanecen sin aprobación. Build continúa suspendido.
- Loop/AUTOLOOP:181tests completos verdes91.824s,23dirigidos19.352s. Nativa
  looproll-autoloop-native.json PASSED262callbacks0underflows,32beats reales,
  resize a1beat anclado,Roll/Slicer mantienen/soltar yMIDI giro45activas29pendientes.
  Detectado texto viejo de HotCue en bancoLoop en captura y corregido conregresión.
- Carga nueva desdeStems dejaba EQ antigua bajo los mandos. Rojo/verde registrados
  load-channel-controls-*.log. `_display_track` reaplica GAIN/EQ reales actuales;
  pitch/volumen/FilterFX se conservan.15tests UI/consola verdes20.382s.
- StreamingConvolver particionado implementado en audio/convolution.py; compara
  contra np.convolve con bloques fijos/variables/reset,2tests verdes. Integrado
  enReverb, FFT/buffers preparados fuera del callback.20regresionesDSP verdes.
- Config default256frames/44100,latencylow,refrescoQt20ms. Paired WASAPI elige la
  misma salida física que el default; autoConvert Windows habilita44100sobre
  endpoint48000. No cambia a otro altavoz. Fuente de params enconfig.
  SETUP→Audio muestra latencia real y p95/underflows. Último probe físico:
  wasapi-low-latency-probe.json346callbacks0underflows,p95 2.7474ms,driver23.492ms.
  MME anterior reportaba104.49ms. No son0ms ni se certificaHercules desconectada.
- Microbenchmark256:dos cadenas4FX p50 1.86255ms,p95 2.30303ms,antes10.53635ms.
- Nuevos ui/file_workspace.py y utils/library_store.py: árbol QFileSystemModel,
  carpeta con filtros,análisis encola pausables/cancelables, cachéSQLite usada por
  decks y biblioteca. Un proceso de análisis global(Semaphore fuera del audio).
  Un worker SFmetadata y actualizaciones Qt acotadas. TablaMIX conIDs únicos,
  drag externo/interno,orden manual,duplicados,cargaA/B,SQLite y worker flush.
- MenúArchivo añade Explorar,Analizar carpeta,MIX. Se congela rutaDB por workspace
  para evitar cambios de entorno entreworkers. Env PILLDJ_LIBRARY_DB permiteQA
  aislada. Corrigidas conexionesSQLite que no cerraban(WinError32 enprimeros
  tests),persistencia/ruta, evento de análisisviejo y orden de drag desdeproxy.
- Tests nuevos FileWorkspace+FolderAnalysis prueban archivos reales, cachehit
  con proceso real único,invalidación por cambio de bytes,orden/duplicados y
  cargaMIXfiltrado. Primer full188 encontró API de missingfile:FileNotFound vs
  RuntimeError;corregido conservando contrato y probado en10dirigidasverdes.
- Próximos pasos:ejecutar verification/verify_library_session.py con salida
  física mientras analiza/reordena/carga desdeMIX,inspeccionarcapturas;fullsuite
  final,límites/latencia/documentación y resumen dehashes. No subagentes.

## 20/12/2026 — margen de audio y aislamiento aprobado (en curso)

- La prueba nativa de archivos/MIX ejecutó análisis real, caché y orden persistido,
  pero el criterio antiguo de cero underflows era insuficiente. Se conservan las
  pasadas fallidas: con UI activa p95 superaba el bloque de 5,805 ms. El guard
  ahora comprueba p95 y carga menores que audio.max_callback_utilization=0,85.
- Diagnóstico UI estática: p95 2,799 ms, carga 0,405; no acredita UI animada.
  Cambiar intervalos del intérprete/temporizadores y cachear pintura no resolvió
  el margen. La pasada a128frames agotó el análisis y también falló el presupuesto.
  No se ocultan fallos ni se atribuye cero latencia a cero underflows.
- EQ agrupa SOS/canales y reverb particionada conserva muestras verificadas.
  Medidores/platos cachean material; overview min/max evita alias de tonos reales.
  Suite previa al aislamiento:193 pruebas verdes146.949s, log final-tests.
- El usuario aprobó expresamente aislar audio en otro proceso local. Plan:
  docs/design/2026-12-20-aislamiento-audio.md. Sin nuevas dependencias/build.
- ProcessAudioEngine implementa puente de comandos/snapshots fuera del callback
  y SharedMemory para pistas/stems. ObjectChannel conserva identidad entre
  mensajes (incluida BeatGrid, necesaria para validar Roll/AUTOLOOP).
  GestureToken mantiene identidad estable entre procesos. Cuatro regresiones
  nuevas cubren Roll/tokens obsoletos, HotCue, gain contra SYNC y stems/sampler.
  43 controles/DSP dirigidos verdes0.162s (remote-controls-targeted.log).
- Primer prototipo nativo PASSED: files-mix-process-prototype.json, UI animada,
  cuatro FX en ambos decks, análisis real/MIX/carga de caché. p95 3,33655ms,
  máximo4,0572ms, carga0,4627 y cero underflows; driverRealtek WASAPI23,492ms.
  No se confunde esa cifra con latencia extremo a extremo ni con Hercules/ASIO.
- Pendiente: QA completa de bancos/transporte, fallos y cierre/reinicio del hijo,
  suite/lint final, inspección de capturas y documentación consolidada.

## 20/12/2026 — controles remotos, ciclo de vida y cierre de QA

- Corregido arranque remoto: sembrar Hot Cues después de todos los comandos
  borraba puntos recién pulsados. Se restaura al cargar y luego se consumen
  pulsaciones en orden. Prueba startup/restart añadida; fallo nativo conservado.
- Banco nativo process-banks-debug PASSED:16cues,AUTOLOOP32,resize1beat,
  Roll/Slicer mantienen/soltar,Sampler y reasignaciónFX. El ensayo previo de Slicer
  falló; el helper ahora estabiliza layout antes de enviar clic y valida el slot
  realmente activado, además de registrar estado de entrada si falla.
- SYNC/FX/jogs: process-performance-qt-ready PASSED,cero underflows; fase exacta,
  ochoFX,16cues persistidos,scratch inverso,nudge ySlip. Se activa/estabiliza Qt
  antes de QTest, con comprobación explícita de que la pulsación llegó al widget.
  El ensayo anterior no registró el primer gesto; sus fallos se conservan.
- La primera prueba ampliada con análisis BELOW_NORMAL agotó90s esperando BPM
  mientras el sistema registró91%CPU por trabajo externo. La pasada funcional
  usa analysis.background_priority=false solo en su JSON de QA; default no cambia.
- files-mix-process-final PASSED con default de prioridad inferior:3736callbacks,
  p953,3955ms,max7,0649ms,carga0,4508,driver23,492ms,IPC→callbackp955,599ms,
  cero underflows;cachedload0,172s,cierre0,188s,exitcode0. Bajo carga externa el
  análisis tardó:elapsed90,344s. UIp9547ms; se ajustan timersQt a PreciseTimer.
  Hay pico de callback mayor al bloque; no se promete tiempo real duro ni0latencia.
- El hijo no aborta porque el padre vivo se demore. EOF/propietario muerto sí
  cierra; el puente comunica fallos, deja RMS/snapshots a cero y no simula avance.
- SETUP→Audio incorpora Reiniciar audio. Preserva posición/cues/mandos,AUTOLOOP y
  loop fijo; voces y gestos temporales paran. Pruebas evitan que cambiarGAIN
  reenvíe pitch viejo y deshagaSYNC; manualpitch sí vuelve estadoSYNC aidle.
- audio-process-restart-loop-final PASSED:reinicio real por botón,conservación de
  loop/size16,cues/GAIN/posición; bloqueo GIL del padre6,25s con1083callbacks del
  hijo adicionales y0underflows; caída forzada del hijo detectada,recuperación,
  salida inexistente rechazada,cierre0,156s y mappings de SharedMemory liberados.
- ImportsQt de main se difieren para no cargarlos en hijos Windows spawn.
  SharedMemory se retira fuera del callback y solo el propietario hace unlink.
- 14tests dirigidos finales de protocolo/config/archivos verdes7,530s. Se añaden
  pruebas reales de pausa/cancelación activa y archivoMIXausente; ahora en curso
  en verification/folder-pause-cancel-missing-tests.log. Pendiente fullsuite final,
  QA del refresco preciso,capturas y syncfinal de documentación/config/evidencia.
- Compilación suspendida por el usuario; review independiente APPROVE pendiente.

## 20/12/2026 — cierre del bloque aprobado en fuentes

- Implementados fluidez/audio, discos/carpetas/análisis/caché y MIX, con el
  aislamiento del motor aprobado posteriormente. Sin instalar paquetes/modelos.
- Suite completa:201pruebas verdes149,368s (process-files-mix-full-tests.log).
  Después de la guarda de WAV floatNaN/Inf y logs con deck/archivo/posición:
  32dirigidas verdes17,995s (final-audio-ui-regressions.log). Rojo real guardado
  en invalid-audio-red.log. Los errores se detectan antes de preparar onda/UI.
- Arrastre externo corregido y probado con QDropEvent que proponía MOVE: siempre
  COPY para importar/cargar; origen conservado. InternoMIX mantiene reordenación.
  8tests postacabado verdes1,711s. Pausa/cancelación activa y ausentes:9verdes17,396s.
- Medidas refinadas con perf_counter/QPC (1e-7s); monotonic/GetTickCount64 tiene
  resolución15,625ms en este Python. No confundir antiguos timersUI con medidas finas.
  Colas notifican transporte y controlesMIDI/widgets; Event solo en cliente,
  callbackhijo conserva deques normales. WinMM Begin/End acotado y configurable1ms,
  sin prometer que el planificador cumpla el intervalo pedido ni audioa1ms.
- Cinco nativas finales PASSED:audio-process-final,pilldj-banks-final,
  pilldj-performance-final,pilldj-files-mix-final,pilldj-source-final. Cobertura:
  16cues,AUTOLOOP32/resize/Roll,Slicer,Sampler,SYNCfase,ochoFX,jogs/Slip;
  reinicio de posición/GAIN/cues/loop/size16, bloqueoGILpadre6,25s con audio vivo,
  caída/recuperación del hijo, salida inexistente rechazada y SharedMemory cerrada.
- Última source-final:2277callbacks,0underflows,bloque5,805ms,p953,831ms,
  máximo5,486ms,cargastream0,455,controlencolado→callbackp9515,085ms,
  driverRealtekWASAPI23,492ms,cachedload0,356s,cierre0,194s,exitcode0.
  Pasada anterior:1624callbacks,p952,676ms y control4,887ms; conservar variación.
  UI bajo cargaexterna:p9576,60ms en última. No se certifica50Hz ni latenciacero.
- Defaultanalysis BELOW_NORMAL se mantiene. QA final usa prioridadnormal solo en
  analysis-normal-priority-config.json; defaultanterior también pasó, aunque
  tardó90s y hubo pico7,065ms. Fallos/picos anteriores conservados y documentados.
- Ruffcheck/format verdes90archivos; pipcheck sin dependenciasrotas. Catálogo de
  docs/configuracion.md sincronizado con306parámetros;26documentos sin enlaces
  localesrotos. Resumen y103hashesfuente:verification/2026-12-20-fluidez-mix-summary.json.
- CapturasfinalesMIX/Discos inspeccionadas:letras,botoneshardware de archivo,
  BPMseleccionado sin recorte y consolaoscura/neón. Activos de UI conservados.
- Sondeo UTC22:45:35:sin entradasMIDI/salidasHercules y sin errores de sondeo.
  No afirmar nueva validación de pushAUTOLOOPNote44/bancos/LEDs ni ASIO.
- PILLDJ abierto desdefuentes tras las pruebas. Win32 verifica ventana visible y
  maximizada1920x1009,pid42224;verification/pilldj-live-source.json. No se cerró
  ninguna sesión del usuario ni se tocaron procesos ajenos.
- Build sigue suspendido por orden del usuario. ReviewindependienteAPPROVE,
  escucha musical larga y medición física con Inpulse/ASIO quedan pendientes de
  certificar una entrega. OchoFXadicionales continúan propuestos, no implementados.

## 21/12/2026 — revisión de lenguajes/UI y plan de biblioteca

- Petición: revisar a fondo alternativas más ligeras a PyQt y ampliar el listado
  sin encoger la consola. Aplicada skill plan; sin cambios de código productivo.
- Usuario confirma biblioteca desplegable que cubre temporalmente controles y
  devuelve la consola exactamente a su tamaño/posición al cerrar. Esta decisión
  visual no aprueba reescritura, SDKs/dependencias ni nuevas compilaciones.
- Revisados UI, FX, biblioteca, MIDI, QSettings, aislamiento de audio y protocolo:
  pickle/identidad Python requieren adaptador/API para un frontend C++ o Rust;
  MIDI aún entra por Qt y reglas funcionales siguen en widgets. No basta portar pintura.
- Inventario real: pantallas 1920x1080@60 y 1920x1200@59,885, Qt runtime6.11.2,
  Rust estable/MSVC, CMake, Build Tools2019/2022 y SDK.NET9.0.302 presentes.
  Huellas/inventario: verification/2026-12-21-ui-review-inventory.json.
- Consulta de documentación oficial QtQuick, Slint, JUCE, WinUI3 y Tauri. Propuesta:
  baseline PyQt y muestra C++/QML; comparación Rust/Slint opcional por aprobar,
  mismo backend y datos. Elegir un solo frontend tras medir, conservando retorno.
- Plan, archivos/fases, riesgos, dependencias, métricas y decisiones pendientes:
  docs/design/2026-12-21-ui-nativa-y-biblioteca.md; enlazado desde docs/README.md.
- Los p95UI76,605ms,callback3,831ms/control15,085ms y salida23,492ms son históricos
  del20/12, no nuevas pruebas ni comparación nativa. No se inició PILLDJ, no hubo
  reproducción, instalación o build. Compilación sigue suspendida.
- El plan separa la mejora inmediata de biblioteca en PyQt del cambio de lenguaje;
  contrato mínimo antes de comparar y extracción completa solo si se elige migrar.
  Verificación documental:42enlaces locales comprobados,sin rotos;JSON inventario
  válido y huellas de los12archivos revisados sin cambios. No equivale a QA/build
  del producto ni a aprobación de implementación.

## 21/12/2026 — plan aprobado y biblioteca desplegable en fuentes

- Usuario: «ME PARECE BIEN. EL PLAN. EMPIEZA» y «SIGUE». Aprobado avanzar por
  fases; no se vuelve a pedir permiso para la biblioteca o preparación del backend.
  Instalar SDKs/paquetes y compilar conserva las autorizaciones separadas del plan.
- Copia previa de102archivos, huellas comprobadas, en
  verification/2026-12-21-ui-before-overlay/source/ y manifest.json. Sin Git/CI.
- Baseline real antes de editar:ui-baseline.json PASSED,1633callbacks,0underflows,
  callbackp952,747ms,controlp958,995ms,timerUIp9546,963ms. Análisis a prioridad
  normal por override de QA; no es una comparación de FPS ni de lenguajes.
- ui/library_overlay.py reutiliza la misma biblioteca y conserva espacio del
  splitter; Ctrl+L/botón/Vista, CERRAR/COMPACTAR, Escape contextual y preferencia
  cerrar al enviar al deck. Modelos,búsqueda,selección y ordenMIX conservados.
  Barra única, acciones menos frecuentes en ARCHIVO y FX/SETUP arriba.
- Separada la liberación de gestos del ratón de los MIDI. Tests con Hot Cue real
  y hit test; resize1280x720, menús, atajo y guardado/restauración de preferencias.
- TDD:6fallos esperados antes de implementar (overlay-red.log), luego verdes;
  ampliados a9tests.52regresiones dirigidas verdes95,392s. Suite completa final:
  211verdes137,753s (2026-12-21-overlay-full-suite.log). Ruffcheck/format93verdes;
  pipcheck sin dependencias rotas. No se instaló nada.
- Primera nativa falló comparando un cambio de pestaña sin estabilizar layout;
  segunda contaba un viewport de tamaño anterior sin recortar por sus padres.
  Ambos fallos se conservan. Se corrige el método de medición sin tolerar cambios
  geométricos; corregido pie de estado que tomaba altura útil a la tabla.
- overlay-native-v3 PASSED:1428callbacks,0underflows,capacidad3→22filas,
  geometría exacta antes/durante/después. Captura inspeccionada visualmente.
- Última con defaults BELOW_NORMAL y cuesQAaislados:overlay-default-final PASSED,
  1566callbacks,0underflows,callbackp952,490ms/max3,490ms,controlp956,666ms,
  timerUIp9534,403ms,driverRealtekWASAPI23,492ms.3→22filas a1920x1009. No mide
  presentación de frames,CPU/RAMtotal,ASIO ni nuevos mensajes físicos de Inpulse.
- Preparación de siguiente fase en docs/design/2026-12-21-contrato-ui-local.md:
  frontera/propiedad, framingJSON, generations, accepted≠applied, colas, catálogo
  real y lifecycle. Es especificación; no hay servidor/cliente nativo aún.
- Actualizados uso, arquitectura, configuración5parámetros nuevos, estado, plan,
  README, índice y verificación. Build suspendido, reviewAPPROVEindependiente y
  sesión musical larga pendientes; no se presenta como entrega certificada.
- Cierre documental:88enlaces locales sin rotos y311parámetros documentados.
  Resumen/huellas/checks:verification/2026-12-21-overlay-summary.json. Los archivos
  de audio/DSP conservan las huellas previas; cambios concentrados en UI/config.
- PILLDJ abierto desde fuentes para revisión. Win32 confirma ventana visible y
  maximizada,pid34648;verification/2026-12-21-overlay-live.json. Sin cerrar sesiones
  ajenas ni duplicar una instancia previa. Ctrl+L abre el listado ampliado.

## 21/12/2026 — servicios de backend y contrato JSON ejecutable

- Usuario validó la UI («PERFECT») y pidió «SIGURE». Se continúa el plan aprobado
  sin reabrir el diseño. Aplicada skill refactor: extracción primero, API después,
  con regresiones por paso. Sin nuevas dependencias/modelos/SDKs ni compilación.
- Copia inicial104archivos y huellas verificadas en
  verification/2026-12-21-before-backend/manifest.json y source/. AGENTS previo
  conservado aparte en verification/2026-12-21-backend-AGENTS-before.md.
- protocol/framing.py: envelopev1,length32LE,UTF8/JSON incremental,fragmentos
  acotados,EOFparcial/error terminal,IDs/versiones/duplicados/NaN/Inf rechazados.
  Límites enconfig.backend.protocol; no parámetros duplicados como defaults de código.
- backend/deck_service.py y service.py extraen carga/análisis/cancelación/cues y
  GAIN/EQ/volumen/pitch/transporte. Reutilizados por PyQt; mismos objetos/valores.
  Generaciones y track_id distinguen carga pendiente, pista publicada y render.
  Los workers no tocan widgets y los servicios se prueban sin importar Qt.
- backend/api.py:hello,get_state,load_track,set_control,transport,get_waveform;
  historia acotada, reintento sin repetir carga, conflicto deID,scope de pista,
  errores reales y solo capacidades implementadas. accepted≠applied; no listener,
  servidor,pipe o nuevo proceso de backend. Coordinador y MIDI aún en Qt.
- Onda solo desde resumen real ya preparado; una solicitud no recorre PCM ni hace
  I/O de disco. Reflejo de valores API en mandos Qt sin señales de vuelta; unGAIN
  recibido durante carga prevalece al publicar la nueva pista. Geometría intacta.
- TDDrojos:protocol-red,backend-red y backend-api-red antes de crear módulos.
  Codec/config12verdes0,082s;servicios/codec15verdes17,308s;GUIextraída37verdes64,166s;
  API/codec/servicios23verdes17,678s;regresionesAPI+UI44verdes47,381s.
- Suite completa final236tests verdes146,673s:2026-12-21-backend-full-suite.log.
- Nativa inicialPASSED(1365callbacks,0underflows), pero el helper solo verificaba
  carga/GAIN y podía interpretar playing anterior al cambiarB. Se conserva esa
  evidencia; helper ahora pidePLAY explícito para la nueva identidad y exige
  rendered_playing/posición reales, sin modificar DSP para hacer pasar la prueba.
- Nativa finalPASSED:verification/2026-12-21-backend-api-native-final.json:
  11intercambiosJSON enmarcados dentro del proceso;1356callbacks,0underflows,
  callbackp952,362ms/max3,627ms,controlp957,546ms,salida informada23,492ms,
  timerUIp9528,962ms,cierre0,127s. BELOW_NORMALdefault,GAINB+3,6dB conservado,
  generación2reproduciendo conposición>0. Capacidad3→22filas/geometríaidéntica.
  Captura inspeccionada. No acreditaIPCJSON,ASIO,nuevoMIDI ni FPS/CPU/RAMtotal.
- Documentación/AGENTS actualizados con arquitectura, órdenes, límites y comandos
  lint que incluyen backend/protocol. Pendientes: transporte/supervisor, MIDI
  fuera de Qt, FX/biblioteca/pads en servicios y cliente nativo; build/reviewAPPROVE
  continúan pendientes. La apariencia y el DSP no se han modificado en este bloque.
- Cierre:ruffcheck/format103archivos verdes,pipcheckverde;103enlaces locales
  comprobados sin rotos y316parámetros documentados. Huellas/resumen en
  verification/2026-12-21-backend-summary.json; DSP, assets/paleta y mappings sin cambios.
- PILLDJ abierto desde las fuentes actuales. Win32 verifica ventana visible y
  maximizada,pid43696;verification/2026-12-21-backend-live.json. No había otra
  instancia de PILLDJ que cerrar; ninguna sesión ajena detenida.


## 21/12/2026 — continuación aprobada: coordinador, MIDI extraído e IPC

- «SIGUE»: continuar contrato/plan aprobado, sin otra decisión visual ni installs.
  Skill refactor aplicada al plan vigente. No subagentes ni reviewer inventado.
- Backup previo verificado:115 archivos, SHA256 correcto en
  verification/2026-12-21-before-ipc/{source,manifest.json}. Directorio canónico
  D:\PROJECTS\PILLDJ; alias anterior no se trata como otra instancia.
- backend/coordinator.py: propietario único en hilo propio, FIFO acotada, futures,
  timeout/cancelación pendiente, saturación explícita, tick y finalización propios.
  Servicios/API/cargas se aplican ahí; resultados de workers no tocan Qt.
- Señal Qt para notificar cargas, presentación en Qt y reflejo sin reemitir.
  GAIN/EQ canónicos prevalecen al publicar carga o cambiar Isolator. Se preserva
  resolución anterior de volumen/crossfade vía config, y pitch/tooltip reflejados.
  Un test de UI asumía notificación inmediata:Cargando; ahora espera señal/evento
  y publicación real del mando, sin tolerar pérdida del GAIN. Fallos conservados.
- backend/controller.py: PLAY/CUE/SYNC, GAIN/EQ, volumen/pitch/crossfade y AUTOLOOP
  directamente al coordinador desde MIDI. No esperan Qt ni se reenvían ante cola
  llena. Se conserva fallback explícito de FX/jogs/pads/Vinyl/Slip/Filter/navegación.
  Feedback LED sigue en Qt. Mapping JSON inalterado; replay no se llama hardware.
- protocol/windows_pipe.py: Win32 byte pipe OVERLAPPED, permisos de SID de inicio
  de sesión, rechazo remoto, primera instancia y máximo una instancia. Derechos
  concretos de cliente. CancelIoEx seguido de finalización antes de liberar buffer.
  Token real con grupo de logon deshabilitado:acceso denegado(5). No pickle nuevo.
- backend/ipc.py y protocol/client.py: una conexión externa, hello por conexión,
  sesiones TTL/LRU e historia limitada, IDs/reintentos, EOF parcial/versiones/
  Unicode/fragmentación, busy/closing/timeout sin éxitos ficticios. accepted≠applied.
- backend/host.py y supervisor.py: host opcional sin Qt, endpoint reservado antes
  de audio/MIDI, cliente perdido no lo termina; evento local con misma DACL para
  parada explícita y espera del PID. La consola actual usa backend integrado,
  conserva todas sus funciones y se cierra con él. No es aún frontend remoto.
- TDD:coordinator-red→9verdes;controller-owner-red→15verdes;pipe-red→3verdes;
  IPC/host rojos→10verdes incluidos permisos, childclient real sinQt/otroengine.
  Primera suite completa:257verdes155,928s(ipc-full-suite.log).
- Nativa IPC inicial PASSED; helper contaba11 órdenes orquestadas sin las3 del
  probe. Se conserva, se corrige recuento y se añaden RTT de pipe. Final:
  verification/2026-12-21-ipc-native-final.json:14 intercambios,1436callbacks,
  0underflows,callbackp952,372ms/max3,171ms,control→callbackp959,212ms,
  salida23,492ms,pipeRTTp951,196ms/max1,428ms. UI timer29,376ms≠FPS.
  Qt bloqueado350,330ms:61callbacks y3órdenes terminan; lote102,339ms incluye
  espera intencional de100ms de QA. GAINB+3,6dB y generación2 reproduciendo.
  Biblioteca3→22 y geometríaidéntica, capturas inspeccionadas. Aislamiento de
  eventos Qt demostrado, no elimina GIL en el host integrado ni certifica ASIO.
- Host físico inicial falla al salir cliente antes de ConnectNamedPipe durante
  apertura de audio:log/JSON conservados. Regresión roja reproduce; listener
  ahora desconecta esa conexión abortada y sigue aceptando. 16dirigidasverdes.
  Host final PASSED:PID39516 conservado tras cliente abrupto,posición0,313→1,364s,
  RMSreal>0,audioabierto;stop0,282s,exit0 ytodos sus hijos(audio/análisis) salidos.
  No abrir MIDI en ese ensayo para conservar puertos de la sesión del usuario.
- Ampliadas fronteras:sesionesmáximas/TTL,fragmentación real y busy sin tocarGAIN;
  configinválida de coordinador/IPC/resolución rechazada. 11dirigidasverdes.
- Repetición completa abortada por InfiniteLine C++ ya destruida tras cerrar
  ventanas(log ipc-full-suite-final). No se cuenta como suite verde. Regresión
  waveform-close-red; se retiran items y se cierran plots/ViewBox antes del GC,
  se ignora polling tardío tras cierre. Ocho dirigidasverdes; suite repetida v2.
- No paquetes/SDKs/modelos instalados, ni build EXE. Ruff se usa desde instalación
  global existente; venv no contiene módulo ruff. Checks actualizados incluyen
  backend/protocol. Dependencias pip check verdes. Review APPROVE pendiente.
- Documentación/AGENTS actualizados: arquitectura real, capacidades parciales,
  límites, seguridad Win32 y331parámetros.160enlaceslocales comprobados sinrotos.
  DSP/audio,gruposvisual/DSP y mappings sin cambios respecto al backup.
- Sesión del usuario PID43696 verificada visible/maximizada y sin reiniciar:
  verification/2026-12-21-ipc-live.json. Ensayos aislados ya terminados; sin host,
  actor cliente ni proceso de QA residual en la comprobación Win32.

- Suite v2 final completa:261tests verdes153,742s; log
  verification/2026-12-21-ipc-full-suite-final-v2.log. Ruffcheck/format118archivos
  verdes, pipchecksinroturas. Sin fallos de unittest ni abortos Qt; traceback esperado de missing.wav en la prueba de error.

- Nativa de cierre v2 PASSED tras el fix de plots:
  verification/2026-12-21-ipc-native-final-v2.json,1533callbacks,0underflows,
  callbackp952,405ms/max2,778ms,control→callbackp955,095ms,pipeRTTp951,239ms/
  max1,494ms.14intercambios;Qtpausado350,724ms con59callbacks y3órdenes
  completadas;UI timerp9531,369ms,cierre0,135s/workerexit0. GAINB+3,6dB,
  generación2reproduciendo;geometríaintacta/capacidad3→22. Documentación principal
  enlaza esa pasada final; informes/fallos anteriores se conservan.

- Cierre documentado:verification/2026-12-21-ipc-summary.json con huellas de fuentes,
  backup115validado,331parámetros cubiertos y165enlaceslocales sinrotos. Captura
  finalv2 inspeccionada. Sin cambios de DSP/paleta/branding/mappings. Build EXE y
  review independiente APPROVE pendientes; la UI nativa aún no implementada.

## 21/12/2026 — continuación de FX, jogs y pads en backend

- «sigueç»: retomado bloque interrumpido ya autorizado en contrato-ui-local.
  Skill refactor, sin ampliar DSP/diseño, instalar dependencias ni compilar EXE.
  Recuperado contexto del hilo anterior y backup before-performance-backend.
- Extraídos FxService y PerformanceService; UI delega asignación/cantidad/bypass,
  gestos FX, Vinyl/Slip, jogs, bancos/pads/loops y carga de muestras. Workers
  preparan; coordinador aplica resultados/generaciones y timeout de nudge sin Qt.
  El callback conserva render/posición. MIDI Hot Cue conserva su banco físico.
- MIDI FX/jogs/Hot Cue/Vinyl/Slip/Filter/FX usa el coordinador. Navegación/carga
  desde hardware, catálogo/MIX y feedback LED siguen en Qt; no inventar paridad.
- API añade fx/performance: ocho órdenes reales; validación estricta, tokens en
  releases y deck/generación/track_id para acciones sobre pistas. Sampler funciona
  sin pista de deck. Estado solicitado separado de rendered_performance ligado
  a identidad de carga; muestras/cargas/errores del sampler visibles.
- Owner RPC asignado por conexión, no por payload/session_id del cliente.
  Desconexión retira solo sus gestos; FX fijados/cantidades permanecen. Canal de
  lifecycle independiente de FIFO con como máximo una retirada pendiente: antes
  de aceptar otro cliente espera retirada o informa timeout. Reintento de press
  guardado devuelve respuesta anterior sin reactivar gesto ya retirado.
- Foco Qt libera solo mouse; no suelta MIDI/RPC. Ajustada regresión antigua que
  esperaba cancelar el jog MIDI al desactivar, conforme separación de fuentes.
- Rojos previos FX/performance conservados; API nueva: 13tests/11fallos esperados
  antes de implementar (gestures-api-red.log). API/IPC 21verdes; integración
  54verdes31,877s, incluidos proceso hijo os._exit, replay/token obsoleto,
  saturación, muestra ausente (error esperado) y reflejo Qt sin señales de vuelta.
- Reviewer independiente /root/reviewer: APPROVE. 51tests23,220s y 26tests3,005s;
  Ruffcheck/format119verdes. Detectó lectura doble de loop_region durante callback;
  corregida capturando referencia local única, confirmada por reviewer.
  Alcance/límites: verification/2026-12-21-gestures-review.md.
- Primer helper nativo falló por consultar Deck.beat_times inexistente antes de
  abrir audio; fallo conservado en gestures-native.json/log. Corregido helper a
  beatgrid.frames y apertura explícita de engine, sin cambiar producción.
- Nativa v2 PASSED:67intercambios,159callbacks,0underflows,callbackp950,751ms,
  control→callbackp959,344ms,pipeRTTp951,160ms (excluye probe con esperas QA),
  salidaRealtekWASAPI23,492ms. Qt sin eventos85,107ms:15callbacks y gestos jog
  aplicados/retirados. HotCue/Loop/Slicer reales, samplerBsinpista, cierre abrupto
  libera jog/FX, token antiguo no libera nuevo y FX fijado sobrevive reconexión.
  Geometría idéntica y captura inspeccionada; parada0,122s/hijoexit0.
- Helper ajustado para guardar solo snapshots distintos mientras audio funciona;
  WAV es concatenación de fragmentos del master, nunca grabación continua.
  Últimos checks globales:Ruffcheck/format119verdes,pipchecksinroturas.
  Suite completa y nativa final se registran al terminar. Build sigue suspendido;
  no se ha cerrado/reiniciado sesión del usuario ni abierto MIDI físico de QA.
- Primera suite completa:278tests146,100s,1fallo real de regresión: al perder foco
  SHIFT quedaba marcado. Log conservado gestures-full-suite.log. Corregido
  release_mouse_held para limpiar down/checked del modificador visual sin liberar
  MIDI/RPC; dirigidas y suitev2 en ejecución. Reviewer informado del ajuste final.
- Ajuste de foco:19dirigidasverdes17,156s; reviewerAPPROVEsuplementario,2regresiones
  independientesverdes1,019s. Suite completa v2:278verdes137,516s, sin abortos Qt
  ni fallos unittest. Missing.wav/absent.wav son errores intencionales de tests.
- Nativa final PASSED:verification/2026-12-21-gestures-native-final.json,
  65intercambios,154callbacks,0underflows,callbackp950,874ms/max1,016ms,
  control→callbackp959,686ms,RTTp951,148ms (excluye probeQA). Qt sin eventos
  85,208ms:15callbacks y jog aplicado/retirado. Driver23,492ms;parada0,122s,
  hijoexit0. HotCue/Loop/Slicer/sampler sin pista, foco, muerte abrupta/reconexión,
  FXfijados/mandos y token antiguo pasan; geometría exacta. Captura inspeccionada.
  WAV0,180s de snapshots distintos/pico0,0116; no grabación continua ni de sala.
- Cierre de fuentes:Ruffcheck/format119verdes,pipcheckverde,compileallsinerrores.
  Backup123archivos validado y25deaudio/config/visual/mappings sin cambios.
  Documentación/AGENTS actualizados; huellas,regresiones,review y límites en
  verification/2026-12-21-gestures-summary.json. No SDK/modelo/paquete instalado,
  ni buildEXE, ni procesos QA conservados. Catálogo/MIX,navegaciónhardware,LEDs y
  frontendnativo siguen pendientes; no afirmar paridadMIDI,ASIO ni sesiónlarga.

## 21/12/2026 — catálogo y MIX extraídos a servicios

- «sigue»: siguiente bloque del plan aprobado, catálogo/MIX antes de navegación
  MIDI/LEDs/frontend. Skill refactor, sin diseño/DSP nuevos ni installs/buildEXE.
  Backup155archivos con copia/huellas verificadas en before-library-backend.
- LibraryService sin Qt: autoridad del catálogo en memoria, IDs/duplicados/orden
  MIX y workers de metadatos/escaneo/análisis/SQLite. Coordinador aplica resultados
  y errores; vista solo conserva caches/proxies/selección, por lotes. Carga/análisis
  de decks actualiza catálogo sin depender de señales Qt. Persistencia/esquema
  existentes; colección general sigue por sesión. No hay migración de DB.
- API añade library_query y library (diez órdenes), consulta por revisión/páginas
  sin I/O, filas/bytes acotados, mutation MIX exige mix_revision. accepted no es
  guardado: consultar saved_mix_revision. Reflejo UI conserva filtro/IDseleccionado.
  Nuevos parámetros library.job_queue_size/query_page_size, ambos64/configurables.
- TDDservicio: importrojo por módulo inexistente conservado;7testsverdes1,190s.
  Primera UI:29tests con1error por test de vieja cola Qt y1fallo cancelación:
  clicked(bool) entraba al método decorado sin argumentos. Corregida conexión
  lambda; regresión obsoleta inyecta ahora en el servicio propietario.
  UI/servicios31verdes24,491s;API/IPC/UI29verdes4,311s;integración31verdes15,193s.
- Reviewer detectó pérdida del error del flush durante close y escaneo que
  abortaba al fallar una entrada. Corregidos con regresiones: checkpoint/error
  persistente fuera de canal cancelable y os.walk con errores por entrada.
  Backend cierra cues en finally incluso al fallar el flush. APPROVEindependiente:
  25testsverdes3,577s,Ruffcheck/format97archivos;library-review.md guarda alcance.
- Error de aislamiento en nuevo testIPC: escribió2IDsQA en MIXdefault vacío.
  Retirados solo3abe4d8c8b7f4b55a9613e90697fbd7c/7f0edd6e16f14c6ab27eae86850ec88a,
  comprobadas rutas exactas y restaurado MIXanterior vacío; ningún otroID borrado.
  Audit:library-test-isolation-repair.json. setUpIPCahoraDBtemporal heredada porhijo.
- Nativa inicial yv2/diagnóstico fallan al exigir flushSQLite<200/700ms durante
  pausaQt; fallos conservados. Stacks/trace muestran commit() de disco, no Qt.
  Helper ahora espera checkpoint real con plazo del cliente y mide duración,
  sin cambiar producción ni presentar accepted como persistido.
- Nativav3 PASSED:137intercambios,1625callbacks,0underflows. Qt sin eventos
  1,388s:240callbacks yMIXmovido/restaurado/guardado conrevision4. Flush observado
  1,181s y0,092s; latencia deI/O, no delpipe. Callbackp952,277ms/max2,710ms,
  control→callbackp9510,849ms,RTTp951,332ms,driver23,492ms;parada0,121s/hijoexit0.
  Biblioteca3→22filas/geometríaidéntica;capturaoverlayinspeccionada. NoMIDIabierto.
- Bordes adicionales:26testsverdes3,771s, incluyencolallena sinmutación,páginas
  acotadasporbytes ymetadataantigua que no sobrescribe análisisnuevo. Suite
  completa en ejecución; build sigue suspendido y no certifica ASIO/sesiónlarga.
- Cierre:295testsverdes130,720s en library-full-suite.log, sin fallos unittest ni
  abortosQt. Ruffcheck/format122verdes,pipcheckverde,compileallsinerrores. Fuentes
  sin cambios adicionales tras nativav3; no se repiten pruebas sin motivo nuevo.
- Backup155validado y23archivosaudio/visual/mappings sin cambios; config anterior
  intacta salvo dos límites nuevos de biblioteca.333parámetros documentados y
  172enlaceslocales sinrotos. Resumen/huellas:library-summary.json. IDsQA retirados
  siguen ausentes en MIXdefault; CIM confirma ningún procesoQA residual. No se
  cerró sesión ajena ni se instaló/compiló nada. NavegaciónMIDI/LEDs/frontend y
  certificación de distribución siguen pendientes con sus autorizaciones vigentes.

## 21/12/2026 — navegación/carga y feedback fuera de Qt

- «sigue»: siguiente bloque autorizado del plan; skill refactor. Backup158archivos
  con huellas verificadas en before-controller-runtime. Sin installs/buildEXE.
- NavigationService guarda orden real publicado por vista/owner y selección
  canónica; load revalida path/ID MIX. Republicar contexto no reenvía selección
  Qt vieja tras pausa. Se conserva browse→colección y LOAD→pestañaactiva, sin
  cambiar UX: encoder físico browse sigue verifiedfalse. Mappings JSON intactos.
- ControllerRuntime posee discovery/feedback/cierre MIDI/HID en hilo propio,
  main/host usan el mismo. Snapshot canónico del coordinador reemplazado completo,
  sin esperar FIFO ni hacer I/O desde Qt/control/DSP. Dedup solo mensajes
  verificados; fallos no se guardan como enviados. Cierre intenta todos recursos
  y propaga errores. Config añade controllers.feedback_seconds0,02/startup_seconds15.
- API navigation (once órdenes), contexto por owner y retirada propia al perder
  cliente; get_state incluye selección y estado/errores de runtime. UI refleja
  selección y notifica carga sin reejecutarla. Helper --verify-controller observa
  acciones traducidas por cola y no las ejecuta otra vez en widgets.
- TDDrojos:4errores por navegación inexistente y runtime módulo ausente. Nav/router
  11verdes1,008s;runtime/nav7verdes0,827s. UIinicial falla selección MIX al abrir
  overlay: separada publicación/reflejo para no borrar selección explícita.
  16dirigidasverdes11,032s;API/UI/host/config/MIDI27verdes7,306s.
- ReviewerAPPROVE:21testsverdes3,977s yRuff108archivos. Detectó error cierre
  silenciado/recursos saltados; corregido con 4testsruntime0,376s incluidos fallos
  de envío/cierre y segundo puerto cerrado. Runtime no certifica LED físico.
- Nativa inicial PASSED:1764callbacks/0underflows,81intercambios,RTTp951,322ms,
  callbackp952,226ms/max2,624ms,controlp9511,364ms,salida23,492ms. Qt detenido
  21,094ms:3callbacks y replay real capturado FX/LOAD carga Bgeneración2/filaMIX
  correcta.13mensajes en sumideroQA mido, todos en hiloI/O;4off finales. No puertos
  MIDI físicos abiertos. Geometría idéntica y captura inspeccionada.
- Captura detectó etiqueta «Cargando» atrasada aunque pista lista. Regresión roja
  consume resultados antes de notificación encolada y reproduce fallo; evento
  presentado ahora marca generación antes de pintar.6verdes4,872s y reviewerAPPROVE
  suplementario. Suite previa en curso se repetirá con este fix; nativa final
  pendiente. No presentar resultado anterior como suite final del fix.
- Cierre final:306testsverdes900,039s (controller-full-suite-final.log), contra
  305verdes883,725s de la pasada previa. SQLitefinalaislado en TEMP; ruta en
  controller-suite-isolation.json. Duración elevada registrada como deuda de
  perfilado/comparación, sin atribución causal ni repetir más suites sin cambios.
- Nativa final PASSED:1474callbacks/0underflows,82intercambios,callbackp952,415ms/
  max3,388ms,control→callbackp955,911ms,RTTp951,373ms,driver23,492ms. Qt detenido
  31,360ms:7callbacks yLOADB2/filaMIXcorrecta/FXoff.13mensajesQA todosenI/O,
  cuatroOFFfinales; sin puertosMIDI físicos. Cierre0,136s/hijoexit0,biblioteca3→22
  ygeometríaidéntica. Captura final inspeccionada: etiqueta Cargando ya corregida.
- Checks finales:Ruffcheck/format126verdes,pipcheckverde,compileallsinerrores.
  Backup158validado,23archivosaudio/visual/mappings sin cambios, configuración
  intacta salvo dos tiempos nuevos de controllers. Resumen/huellas en
  controller-summary.json. No SDK/modelo/paquete instalado ni buildEXE.
- Inventario nativo de solo lectura: Qt del venv sin headers/libs C++, sin SDKQt
  localizado en raíces habituales/PATH; vswhere confirma BuildTools2019/2022.
  CMake/Rust ya enPATH. Evidencias native-sdk-inventory.json/native-msvc-inventory.json.
  Preparada decisión del paso4 en docs/design/2026-12-21-prototipo-nativo-pendiente.md;
  elección de comparación, SDKs exactos y builds siguen sujetos a aprobación explícita.

### 21/12/2026 — Comparación elegida C++/QML frente a Rust/Slint

- Usuario «comnpara con rust»: resuelta elección del paso4, ambos candidatos.
  Investigación/propuesta en docs/design/2026-12-21-comparacion-qt-rust.md;
  contrato visual/backend conservado. Elección no equivale a instalar ni compilar.
- Fuentes oficiales y metadatos: Qt6.12.1 MSVC2022, Slint/slint-build1.19.1
  (MSRV1.95), toolchain estable1.100.1; localrust1.94 insuficiente. CMake4.3.3,
  MSVC14.44, rustup/7Zip disponibles; QtC++ no hallado en raíces ya consultadas.
  Metadatos de crates/Qt/toolchain en verification/2026-12-21-*-package-metadata.*
  y rust-stable-channel.toml. No SDK/crate instalado, sin cambios de venv.
- Revisión fuentes Qt/Tokio confirma apertura genérica; cliente actual usa
  0x00100003 OVERLAPPED. Propuesta adopción de HANDLE con derechos concretos,
  pendiente prueba real; no relajar DACL. Plan incluye parser estricto y pérdida
  de cliente, mismos datos/diseño, recursos de todos los procesos y audio físico.
- Propuesta estructurada native-comparison-proposal.json marca benchmark not_run,
  instalación/builds no autorizados y distribución suspendida. No se ha escrito
  UI nativa ni se declaran mejoras de RAM/CPU/FPS; aprobación técnica pendiente.
- Verificación documental ejecutada:128fuentes conservan huellas del cierre
  controller,72enlaces locales válidos, versiones/features contrastadas con
  metadatos y pinRust con canal oficial. Evidencia native-comparison-document-checks.json.
  Sin repetir suite/lint/build del runtime porque solo cambian documentación y
  evidencias de investigación; resultados de prototipo permanecen not_run.

### 21/12/2026 — Aceptación y arranque del candidato Qt Quick

- Usuario «acepto» tras recomendación de priorizar C++/Qt Quick y propuesta de
  SDKs/builds de desarrollo. Se ejecuta candidato Qt6.12.1 MSVC2022x64 con módulos
  ya detallados; Rust como contraste posterior. No levantar build de distribución.
- Plan/seguimiento en docs/design/2026-12-21-qt-quick-ejecucion.md; skill plan
  aplicada sobre plan aprobado. CMake/MSVC/7Zip existentes, SDKWindows locales
  10.0.10240.0/19041.0/26100.0. Instalación SDKQt local y primer cliente nativo
  pendientes; venv/DSP intactos. Se registrarán resultados ejecutados.
- SDKQt6.12.1 local extraído: qtbase/qtdeclarative/qtsvg/qttools/qtshadertools,
  hashes oficiales de archivos verificados y SHA256 registrados en
  verification/2026-12-21-qt-sdk-install.json. CMake usa SDKWindows26100/MSVC14.44.
- ClienteC++ implementado: framing/JSON estricto y adopción HANDLE0x00100003.
  Primera revisión CHANGES_REQUESTED por versiones1.0/1e0 e ID con LF; corregido,
  codec18verdes. Integración real sin audio: hello/estado/control/error/reconexión
  al mismo host pasan (qt-real-host.log); SQLite y HotCues aislados, sin MIDI.
- Primer arranque QML con host produjo AV. Depurador local cdb encontró
  QJsonValueRef temporal de oldRevision; ahora QJsonValue copiado con value().
  Nueva ventana completa captura, aunque QA no encontró FX por buscar árbol
  QObject en vez de árbol visual; corregido helper. Evidencia fallida conservada
  en verification/qt-native-*; no convertir esa corrida en validación final.
- Review detectó canal de estado sin coalescing, consulta vieja y dos bibliotecas;
  corregidos con mailbox de último estado, comparación de revisión y una vista
  reparentada al overlay. Pads inválidos no iluminan por down. Tokens locales
  únicos conservan press/release/press antes del primer ACK. Orden bancos en
  frontend-qt/settings.json. Ondas autoescalan según pico real del resumen,
  independiente de RMS absoluto. Recompilación/verificación/re-review pendientes.

## 2026-12-22 — Baseline de fuentes (opción 1)

- Solicitud del usuario: "revisa documentacion y continua" y luego "sigue con el 1" (baseline fresco de fuentes, sin instalar nada, sin build).
- Revisión documental: README/docs/AGENTS/memory/log/branding/config consistentes con el estado vigente (build de distribución suspendido, sin certificación ASIO/sesión larga/nueva validación física MIDI, Qt Quick muestra incompleta, APPROVEs de bloques en fuentes pero no certificación global de entrega). Sin cambios de código.
- Evidencia ejecutada desde D:\PROJECTS\PILLDJ:
  - .\venv\Scripts\python.exe -m pip check → No broken requirements found. (erification/2026-12-22-pip-check.log).
  - uff check --no-cache main.py audio backend controllers protocol ui utils tests → All checks passed! (erification/2026-12-22-ruff-check.log).
  - uff format --check main.py audio backend controllers protocol ui utils tests → 126 files already formatted (erification/2026-12-22-ruff-format.log).
  - .\venv\Scripts\python.exe -m unittest discover -s tests -v → **306 tests OK en 975.778s** (erification/2026-12-22-full-suite.log).
- Resultado: baseline verde en fuentes. No se ejecutó build, no se instaló nada, no se abrió UI adicional ni hardware. Pendientes previos siguen abiertos (build suspendido, revisión visual PyQt, validación física/ASIO/sesión larga, migración Qt Quick, etc.).

## 2026-12-22 — Revisión nativa de UI (continuación)

- Solicitud del usuario: "sigue" tras baseline verde.
- Acción: verificación nativa de fuentes PyQt/Windows con salida física Realtek (prioridad vigente AGENTS: revisar UI hardware negro/neón desde fuentes; sin build).
- Comando: $env:QT_QPA_PLATFORM='windows'; .\venv\Scripts\python.exe main.py --verify-banks verification\2026-12-22-banks-ui-review.json (desde D:\PROJECTS\PILLDJ).
- Resultado: **PASSED**, 998 callbacks, 0 underflows, 1920x1009 maximizada, 44100 Hz / 2 canales físicos, snapshots 1.678 s, elapsed 53.344 s. Errores reportados: ninguno.
- Artefactos: erification/2026-12-22-banks-ui-review.json/.png/.wav y capturas *-hotcues/loop-slicer/slicer-ready/slicer-paused/sampler-active/autoloop-32/eq-*/fx-rack/fx-menu/archivo.png.
- Nota: no pude inspeccionar visualmente los PNG en esta sesión (el modelo no admite entrada de imagen). Las capturas quedan para revisión visual del usuario. x-menu.png (2380 B) y rchivo.png (5457 B) son notablemente pequeños; conviene abrirlos para confirmar que capturaron el contenido esperado.
- Sin cambios de código, sin instalación, sin build.

## 2026-12-22 — Confirmación visual del usuario

- El usuario revisó las capturas nativas generadas (erification/2026-12-22-banks-ui-review*.png) y confirmó: "están bien las capturas".
- Esto es una confirmación visual del usuario sobre esas capturas; no autoriza build de distribución ni certifica hardware/ASIO/sesión larga.

## 2026-12-22 — Qt Quick: verificación de desarrollo (continuación opción 1)

- Solicitud del usuario: continuar con Qt Quick (opción 1).
- Build de desarrollo (autorizado): cmake --build frontend-qt/build --config Release --parallel 4 → compiló OK (MSVC 17.14.14, targets pilldj_protocol/codec_tests/pipe_probe/controller_tests/pilldj_quick). No es build de distribución PILLDJ.
- Pruebas C++: ctest --test-dir frontend-qt/build -C Release --output-on-failure → **2/2 PASS** (codec, controller, 0.87 s total). Log: erification/2026-12-22-qt-ctest.log.
- QML lint target: cmake --build frontend-qt/build --config Release --target pilldj_quick_qmllint → build OK (erification/2026-12-22-qt-qmllint.log).
- Verificación nativa host real + GUI + audio físico: .\venv\Scripts\python.exe frontend-qt\tests\native_check.py --gui --audio → **PASSED**. Reporte: erification/2026-12-22-qt-native-check.json (copia fechada; el script también escribió nombres fijos 2026-12-21). Log: erification/2026-12-22-qt-native-check.log.
  - Resultados clave: 4262 callbacks, 0 underflows, GUI exit 0, console_geometry_preserved_with_overlay=true, oth_decks_rendered_playing=true, econnected_same_host=true, udio_stopped_after_cleanup=true.
  - Audio: block 5.805 ms, salida reportada 23.492 ms, callback p95 1.354 ms / max 1.917 ms, control→callback p95 14.608 ms, ipc→callback p95 11.864 ms, bridge p95 3.288 ms. Muestras: peak 0.01461 (fixture de prueba). UI pause 358.96 ms con 52 callbacks observados durante la pausa (audio siguió).
  - Aislamiento QA: SQLite/hotcues/logs en temp de verification; endpoint QA único; sin MIDI (midi_opened=false).
- Artefactos: erification/2026-12-22-qt-quick-native.png, *-overlay.png, *-restored.png, *-narrow.png, *-sampled.wav.
- No ejecutado en esta pasada: reviewer independiente APPROVE, comparación de recursos con PyQt/Rust, sesión larga, validación física MIDI/ASIO. Build de distribución sigue suspendido.

## 2026-12-22 — Qt Quick: AUTOLOOP como encoder (cambio UI aprobado)

- Pedido del usuario: "el autoloop debe ser un poitenciometro..." y "hazlo" (plan corto aprobado: solo frontend-qt).
- Cambio: rontend-qt/qml/LoopEncoder.qml nuevo control giratorio neón (arrastre/rueda = step, clic = toggle, lectura de beats, halo activo en loop). rontend-qt/qml/DeckPanel.qml usa LoopEncoder en lugar de botón toggle. rontend-qt/CMakeLists.txt registra el QML.
- Sin cambios en backend/protocolo/PyQt/deps. Reutiliza comando existente performance loop (step/	oggle).
- Verificación: build Release dev OK; ctest 2/2 PASS (codec,controller); 
ative_check.py --gui --audio PASS (erification/2026-12-22-qt-native-check-autoloop.log/json): 6992 callbacks, 0 underflows, GUI exit 0, overlay geometry preservada, ambos decks reproduciendo, reconexión al mismo host.
- Captura abierta al usuario: erification/2026-12-22-autoloop-qt-quick-native.png.
- Límite: no inspección visual por modelo; validación visual queda en el usuario. No build distribución / no APPROVE independiente.

## 2026-12-22 — Captura AUTOLOOP hardware (Inpulse 500)

- Usuario conectó la Inpulse 500 y pidió captura/mapeo del AUTOLOOP desde hardware.
- Captura real MIDI (DJControl Inpulse 500 0, mido, sin audio): erification/2026-12-22-autoloop-capture.json (45s, 360 eventos; sin CC14/note44, solo otros CC) y erification/2026-12-22-autoloop-capture-2.json (45s, 26 eventos; contiene los controles objetivo).
- Evidencia observada (capture-2): A push note 44 ch1 press/release (vel 127/0) x2; A turn CC14 ch1 valores 1 y 127 (-1 twos complement) x2; B push note 44 ch2 press/release x2; B turn CC14 ch2 valores 1 y 127.
- Cambio de mapping basado en evidencia: controllers/mappings/hercules_djcontrol_inpulse_500.json marca utoloop_push_A/B como erified:true con referencia a la captura; actualiza alidation.autoloop_scope. No se inventaron bytes; coinciden con el mapping existente.
- Tests: 	ests.test_midi_protocol + 	ests.test_controllers → 8 OK.
- Límite: no se ejecutó sesión completa de mezcla con la mesa; solo captura de mensajes MIDI y validación de mapping/tests. Push Note44 antes estaba documentado pero desactivado por falta de observación.

## 2026-12-22 — Suite tras cambio de mapping AUTOLOOP

- Cambio previo: solo controllers/mappings/hercules_djcontrol_inpulse_500.json (autoloop_push verificado por captura) + frontend-qt (sin efecto en tests Python).
- Suite completa: erification/2026-12-22-full-suite-after-autoloop.log → **305 OK, 1 FAIL** en 1055.350s.
- Fallo: 	est_controller_runtime.ControllerRuntimeTests.test_output_failure_is_reported_without_claiming_sent_state (No llegó feedback real...). No relacionado con mapping AUTOLOOP.
- Reproducción aislada: el mismo test pasó al rerun individual (0.255s, OK) y 	ests.test_controller_runtime completo pasó (4 tests, 0.486s, OK). Indicio de flake/timing bajo carga de suite larga; no se ocultó el fallo.

## 2026-12-22 — Rerun completo suite (confirmación)

- Rerun completo: erification/2026-12-22-full-suite-rerun.log → **303 OK, 3 FAIL** en 1145.000s.
- Fallos: 	est_deck_service.DeckServiceTests (	est_failed_load_preserves_existing_track_and_reports_real_error, 	est_new_generation_discards_old_prepared_track_and_analysis, 	est_real_background_load_analysis_and_transport_work_without_qt) con timeout No terminó el trabajo real del servicio.
- Aislamiento: 	ests.test_deck_service completo pasó al rerun (6/6 OK, 18.767s). Los fallos son distintos al flake anterior de controller_runtime; ambos grupos pasan aislados. No hay evidencia de regresión por los cambios de esta sesión (mapping JSON + QML frontend-qt). Indicio de sensibilidad a carga/timing en suite larga en esta máquina.

## 2026-12-22 — Hardening de flakes de tests (carga de suite)

- Cambio mínimo (solo tests): 	ests/test_deck_service.py timeout de espera 30s→60s; 	ests/test_controller_runtime.py espera de estado 5s→10s. Sin cambios de producción.
- Dirigidos: 	ests.test_deck_service + 	ests.test_controller_runtime → 10/10 OK (19.622s).
- Suite completa final: erification/2026-12-22-full-suite-after-flake-fix.log → **306 tests OK en 1061.559s**.

## 2026-12-22 — Revisión independiente solicitada

- Se lanzó subagent general para revisión independiente de cambios de hoy (Qt Quick AUTOLOOP encoder, mapping autoloop_push verificado por captura, hardening de timeouts en tests). Pendiente verdict.

## 2026-12-22 — Fix post-review mapping

- Corregida inconsistencia señalada por reviewer: utoloop_push_A/B movidos de alidation.pending_controls a alidation.enabled_controls en controllers/mappings/hercules_djcontrol_inpulse_500.json (pending 27, enabled 47). Flags verified/captura intactos.
- 	ests.test_midi_protocol + 	ests.test_controllers = 8 OK. Re-review solicitado.

## 2026-12-22 — Review independiente: APPROVE

- Reviewer independiente (subagent) re-review: APPROVE tras corregir metadata pending/enabled de autoloop_push_A/B.
- Alcance aprobado: cambios de hoy (Qt Quick LoopEncoder/DeckPanel/CMake, mapping autoloop_push verificado por captura + metadata corregida, hardening de timeouts en tests) con evidencia citada. No es certificación de release/ASIO/hardware completo/build distribución.

## 2026-12-22 — Qt Quick: crossfader + SYNC (plan 1)

- Cambio (aprobado): añadido mixer (set_crossfader 0..1) y sync (deck) a API/commands (ackend/api.py), mixer.crossfade y sync_status en snapshots (ackend/service.py, ackend/deck_service.py), métodos C++ setCrossfade/syncDeck (rontend-qt/src/console_controller.*), slider crossfader real en MixerPanel.qml y botón SYNC por deck en DeckPanel.qml.
- Tests: 	ests.test_backend_api 15/15 OK (incluye test nuevo mixer/sync). Build dev Qt OK, ctest 2/2 PASS.
- Native check GUI+audio: PASS (erification/2026-12-22-qt-native-check-crossfader.log/json), 3553 callbacks, 0 underflows.
- Sin cambios DSP/callback; sin installs/build distribución.

## 2026-12-22 — Qt Quick: navegación/contexto (plan 2, mínimo)

- Cambio (aprobado): Qt Quick publica contexto de navegación (
avigation.publish) al recibir página de biblioteca y envía 
avigation.select al cargar fila; usa claves reales (path en colección/folder, id en MIX). Cambios en rontend-qt/src/console_controller.* solamente.
- Limitación: publica solo filas visibles de la página actual (no catálogo completo); no refleja en UI Qt Quick eventos browse/load MIDI externos. Sin activar encoder browse físico.
- Verificación: build dev OK, ctest 2/2 PASS, native_check GUI+audio PASS (erification/2026-12-22-qt-native-check-nav.log/json, 3783 callbacks, 0 underflows). Sin cambios backend/PyQt.

## 2026-12-22 — Qt Quick: reflejo navegación (plan 2b)

- Cambio (aprobado): LibraryPanel.qml escucha Backend.state.navigation y selecciona fila por id/path cuando la selección canónica cambia (si está en la página actual).
- Verificación: build dev OK, ctest 2/2 PASS, native_check GUI+audio PASS (erification/2026-12-22-qt-native-check-nav2.log, 0 underflows).
- Limitaciones: solo selecciona si la clave está en la página/filas visibles; no cambia de página ni maneja vista folder distinta de collection/mix; no arrastre/árbol.

## 2026-12-22 — Qt Quick: navegación completa (alcance MIDI/selección)

- Cambio (aprobado): rontend-qt/src/console_controller.* construye listas completas de colección/MIX por paginación library_query al cambiar revisión; publica 
avigation.publish con listas completas; al cambiar 
avigation.snapshot externo salta a la página que contiene la selección canónica.
- Verificación: build dev OK, ctest 2/2 PASS, native_check GUI+audio PASS (erification/2026-12-22-qt-native-check-navfull.log, 0 underflows).
- Limitaciones: no árbol/drag; vista folder no se publica como contexto separado; si el filtro activo oculta la clave, la navegación externa fuerza scope/offset sin filtro; no validación MIDI física nueva.

## 2026-12-22 — Qt Quick árbol/drag (parcial)

- C++: añadidos drives(), listFolders(path), isDir(path) en console_controller para soporte de árbol/drop.
- QML: DropArea en LibraryPanel acepta drop externo (ile:///) y enruta carpetas a import_folder, archivos a dd_files o mix_add según scope.
- Pendiente del plan: UI de árbol de discos/carpetas en panel, drag interno de filas a MIX/reordenación.
- Build dev + ctest 2/2 PASS. Falta native_check y verificación de este parcial.

## 2026-12-22 — Qt Quick árbol/drag (cierre práctico)

- rontend-qt/qml/LibraryPanel.qml: añadido panel "Discos" (selector de unidad, navegar carpetas, Ver carpeta en colección, importar carpeta por clic derecho). Drop externo desde Windows sobre la tabla: carpetas -> import_folder, archivos -> dd_files o mix_add según scope MIX/colección. Drag interno básico: reordenar MIX dentro de vista MIX y añadir fila a MIX al soltar en vista MIX.
- C++: Backend.drives/listFolders/isDir para navegador de carpetas.
- Verificación: build dev OK, ctest 2/2 PASS, native_check GUI+audio PASS (erification/2026-12-22-qt-native-check-tree-drop.log, 0 underflows). Capturas erification/2026-12-22-tree-drop-*.png.
- Límites: no es árbol expandible completo (lista de carpetas por nivel), drag interno no soporta arrastrar desde colección a MIX sin estar en vista MIX, no hay indicador visual de drop target, encoder browse físico sigue sin evidencia.

## 2026-12-22 — Qt Quick drop externo a MIX (mejora)

- LibraryPanel.qml: drop externo funciona sobre tabla y también soltando sobre el botón MIX (cambia a MIX y hace mix_add). Indicador visual de drop ("Soltar para añadir a MIX/importar"). Refactor del manejo de drop externo a función común.
- Verificación: build dev OK, ctest 2/2 PASS, native_check GUI+audio PASS (erification/2026-12-22-qt-native-check-drop2.log, 0 underflows).

## 2026-12-22 — Qt Quick drag interno a MIX

- LibraryPanel.qml: arrastrar una fila desde Colección y soltarla sobre el botón MIX la añade a MIX (mix_add) y cambia a la vista MIX. Mantiene también drop externo sobre botón MIX.
- Verificación: build dev OK, ctest 2/2 PASS, native_check GUI+audio PASS (0 underflows).

## 2026-12-22 — Qt Quick árbol expandible simple + lanzamiento validación

- LibraryPanel.qml: navegador de discos cambiado a árbol simple expandible inline (▸/▾ por carpeta, carga hijos al expandir, indentación). Clic derecho importa carpeta; Ver muestra carpeta en colección.
- Verificación: build dev OK, ctest 2/2 PASS, native_check GUI+audio PASS.
- Lanzado rontend-qt/build/Release/pilldj_quick.exe para validación manual del usuario (drag&drop externo/MIX y árbol).

## 2026-12-22 — Qt Quick mixer/jog fixes (validación manual)

- Mixer Qt Quick: faders de volumen A/B juntos al centro; medidor+FILTER/FX a los lados.
- Jog: jog_begin acepta gesture_id del cliente (API/service) y Qt Quick lo genera al inicio para enviar moves sin esperar round-trip (mejora parcial latencia).
- Pads: no envía pad_press sin pista cargada (excepto sampler); stale_track no se muestra como error visible.
- Verificación: 	ests.test_backend_api 15/15 OK, ctest 2/2 PASS, 
ative_check --gui --audio PASS tras cambios.
