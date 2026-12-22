# Deudas y límites conocidos

## 2026-12-21 — restricciones para una UI nativa

- El aislamiento actual de audio mantiene pickle, objetos Deck y campos privados.
  Codec JSON/API y servicios de carga/controles ya están implementados y usados
  por PyQt; el API se ha verificado dentro del proceso. Falta transporte JSON,
  permisos de named pipe, supervisor y host de backend independiente de la UI.
- MIDI sigue entregándose por Qt; FX/biblioteca/pads conservan coordinación en
  widgets. El API solo anuncia sus seis órdenes implementadas; no library_query.
  `applied_ack=false`: accepted no certifica aplicación de una orden por el callback.
- La captura final muestra unas tres filas; se ha aceptado una biblioteca
  desplegable que conserva la consola al cerrar. Bloque aprobado e implementado:
  nueva capacidad visible de22filas, geometría idéntica y211tests verdes. Evidencia
  nativa con defaults en verification/2026-12-21-overlay-default-final.json.
- [Revisión y plan](docs/design/2026-12-21-ui-nativa-y-biblioteca.md): primero
  validar listado en PyQt, luego contrato acotado y comparación antes de migrar.
  La UI sigue siendo PyQt; hay API ejecutable pero sin endpoint nuevo.236tests
  verdes y prueba nativa de11intercambios JSON/1356callbacks/cero underflows.
  No se ha instalado ni compilado. Build, reviewAPPROVE, métricas completas
  CPU/RAM/GPU y medición de fotogramas presentados siguen pendientes.

## 2026-12-19 — Estado después de las correcciones

Origen: revisión solicitada por el usuario y autorización posterior para
corregir los problemas. Evidencia y comandos en [memory.md](memory.md).

- **Hardware pendiente:** no se detectaron puertos MIDI ni dispositivos Hercules.
  Parser, normalización, dispatch Qt e identificadores se prueban en software;
  el mapping Hercules permanece desactivado y no se declara soporte físico.
  Para cerrarlo hacen falta mensajes/reports reales y comprobar cada acción.
- **Automap/sysex, encoders relativos y ejes HID multibyte:** sin protocolo
  verificado; no se añaden mappings supuestos.
- **Funcionalidad DJ pendiente:** Hot Cue, scratch, Automix y
  preescucha siguen pendientes. Solo se muestra el modo Manual/Club. CUE reinicia desde
  cero; SYNC ajusta tempo y fase una vez dentro de la rejilla detectada;
  fuera de cobertura conserva el ajuste solo de tempo.
- **Análisis:** chroma indica nota dominante, no tonalidad mayor/menor fiable.
  El BPM depende del material musical. La primera compilación local de librosa/
  Numba puede demorar el análisis. No hay resultados prefijados para pistas.
- **Audio Windows:** pruebas en la salida Realtek predeterminada de esta máquina.
  No se han certificado ASIO, otras tarjetas, cambio de dispositivo en caliente
  ni estabilidad en sesiones de muchas horas. El WAV de snapshots no acredita
  escucha humana ni una grabación continua.
- **Interfaz:** consola neón implementada con QSS, decks QPainter y
  persistencia de ventana/divisor/columnas; no hay paneles acoplables.
- **Entrega:** la carpeta no fue reconocida como repositorio Git y no hay CI.
  La revisión independiente con resultado APPROVE queda pendiente de ejecución;
  no se presenta la entrega como certificada por un reviewer.

Separación local autorizada el 19/12/2026: entorno externo torch/torchaudio
2.7.1, Demucs 4.0.1 y HTDemucs. La IA ajena a ese bloque sigue pospuesta.

## Separación local y EQ por fuentes

- Implementados HTDemucs externo, EZRemix, Modern adaptado y cuatro stems reales.
  La escucha y calidad con música del usuario siguen pendientes; la prueba con
  señal conocida acredita recorrido de audio, no calidad de separación musical.
- La caché usa disco adicional y se cargan cuatro fuentes float32 en RAM, además
  de la pista. No hay gestor gráfico de cuota/limpieza ni separación en streaming.
- La cola GPU serializa trabajos dentro de una instancia; no coordina varias
  instancias simultáneas. Cachés corruptas se rechazan con error; no se borran
  automáticamente. Las ganancias de stems no tienen todavía rampa entre cambios.
- La instalación/modelo son externos al EXE; distribuir el EXE solo no los copia.
- Sigue pendiente revisión independiente con APPROVE.

## Beats/SYNC y botonera FX

- Rejilla real y alineación de fase puntual implementadas. No hay detección de
  primer tiempo de compás, bloqueo continuo ni editor/corrección manual de grid.
  La exactitud depende de librosa/material. La fase usa los intervalos detectados;
  el pitch usa el BPM estimado global y puede derivar con tempo variable.
- SYNC mueve la posición: no garantiza una transición inaudible en cualquier
  material. Se rechazan ajustes fuera del rango, sin simular que coincidió.
- Pads UI verificados, sin validación de botones/LEDs HID/MIDI físicos Hercules.
  Modelo visual confirmado: DJControl Inpulse 500. Primera redistribución
  implementada con ocho Hot Cues por deck y Filter/FX central.
- Activación FX con rampas; al soltar/apagar se atenúa el efecto en el tiempo
  de release, sin preservar necesariamente toda la cola audible.
- Scratch, nudge y Slip implementados; loops, Automix y preescucha siguen pendientes.

## Hot Cues y primera distribución Inpulse 500

- Ocho puntos por deck implementados, con preescucha momentánea desde pausa,
  salto durante reproducción, borrado y protección por token/identidad de pista.
- Hot Cues persistidos localmente. Pendientes: sincronización visual en directo
  entre decks, coordinación de varias instancias y asociación tras cambiar bytes
  o etiquetas. Un cierre forzado puede perder eventos no recogidos; un archivo
  de cues dañado se conserva y bloquea su sobrescritura, con aviso explícito.
- La referencia de hardware no equivale a todas sus funciones: los únicos bancos
  de performance implementados ahora son Hot Cue. Loop/Slicer/Sampler y los modos
  pendientes del plan no se presentan como controles ficticios.
- La selección FX es compartida y la cantidad por deck independiente. Al soltar
  una selección momentánea vuelve el filtro bipolar en la posición del mando;
  FX OFF centra ambos mandos para dejar todos los FX apagados.

## Inpulse 500 física, FX y jog (20/12/2026)

- Perfil MIDI parcial: 43 bindings activas y 27 pendientes. No equivale a todos
  los controles ni a todas sus combinaciones SHIFT/modos. CUE B, algunos pads,
  agudos, VINYL A y navegación todavía tienen bindings sin captura completa.
- Rotación positiva del jog B por CC10 no tiene captura física específica;
  su dirección/decodificación sí está cubierta por protocolo y regresiones.
- Fijar FX se probó físicamente; Mantener se verificó con bytes físicos capturados
  por el mismo recorrido Qt/audio, no una nueva sesión humana con ese modo.
- Soft takeover, indicadores adicionales y cambio de audio en caliente pendientes.
  Reasignar/FX OFF centra UI: centrar también mandos físicos antes de reaplicar.
- Resolución del jog procede de referencia de interoperabilidad; sensibilidad
  musical y sesiones largas siguen por evaluar. No inercia avanzada ni key lock.
- Tremolo/Gate/Flanger usan Hz configurados, sin bloqueo de sus LFO al BPM.
- Master estéreo por 1–2 en stream de cuatro canales. 3–4 silenciosos; PFL/Sandbox
  sigue pendiente, igual que certificación ASIO. No instalar drivers sin permiso.
- Revisión independiente APPROVE y escucha humana musical siguen pendientes.

## Rediseño visual y entrega suspendida (20/12/2026)

- UI anterior rechazada por el usuario. Revisar visualmente el nuevo acabado
  hardware negro/neón antes de autorizar otra compilación. No hay EXE de esta UI.
- Primeros pases nativos detectaron underflows durante render/capturas. Evidencia
  conservada; materiales cacheados y capturas separadas del stream activo.
  Consultar el último informe hardware-ui-performance.json para el resultado actual.
- EXE anterior: performance pasó, pero inpulse-stems-exe.json falló por proceso
  de análisis sin resultado y sin separación verificada. Resolver antes de certificar
  nueva entrega; los pases históricos no sustituyen esa regresión.
- Revisión independiente APPROVE y aprobación visual del usuario pendientes.



## Cuatro bancos y Archivo (20/12/2026)

- Implementados en fuentes: HOT CUE/LOOP/SLICER/SAMPLER y carpeta recursiva. Se
  sustituyen aquí los pendientes históricos de esos bancos; Automix/PFL continúan.
- Muestras y biblioteca no se restauran entre sesiones. No time stretch/beat sync
  del sampler; las voces se suman al master sin pasar por el crossfader/EQ de decks.
- Slicer solo con reproducción y ventana de beats completa. Loops por beats sin
  extrapolar; IN/OUT funciona por posiciones reales sin requerir análisis.
- Botones MIDI nuevos de bancos y loop todavía sin captura/validación específica.
  Las bindings físicas actuales de Hot Cue conservan ese banco. No es paridad
  completa de la Inpulse; no pedir otra captura al usuario en este bloque visual.
- La prueba nativa de bancos pasó en Realtek maximizada con cero underflows; no
  certifica audio ASIO ni sesiones largas. Los fallos iniciales se conservan.
- Compilación sigue suspendida. El fallo de stems del EXE anterior y la revisión
  independiente APPROVE siguen abiertos antes de certificar una futura entrega.


## Pulido visual y FX directos (20/12/2026)

- Cerrada la falta de acceso directo: cada slot muestra su selector de efecto,
  con intercambio/restauración sincronizados y rueda accidental bloqueada.
- Píldora vectorial, icono Windows y estados iluminados RGB integrados en fuentes;
  los colores pertenecen a la UI, no a nueva validación de LEDs físicos Hercules.
- 154tests y prueba nativa de bancos + FX directo verdes; cero underflows en esa
  pasada. No equivalen a certificar toda sesión musical/ASIO/hardware.
- El EXE anterior y su fallo de stems permanecen históricos. Compilación por
  petición del usuario e independent review APPROVE siguen pendientes.

## Neón y disponibilidad de pads (20/12/2026)

- Corregidas luces de disponibilidad de Loop/Slicer/Sampler y caché de Slicer
  durante jog / OUT manual sin rejilla. Referencias y valores EQ se conservan
  entre modos. LOOP celeste y SLICER azul violeta responden a la precisión visual
  del usuario, sin ampliar validación MIDI.
- 157 pruebas completas más 19 dirigidas verdes; nueva pasada física de bancos
  con 197 callbacks y cero underflows. Capturas nativas inspeccionadas.
- Compilación permanece suspendida y revisión independiente APPROVE pendiente.

## Geometría EQ fija (20/12/2026)

- Corregida la aparición/desaparición de AUX en la consola: cuatro mandos
  permanentes por deck; ajuste adicional en SETUP. 25 pruebas y lint verdes.
- Evidencia nativa compara ocho mandos y coordenadas idénticas entre tres modos;
  194 callbacks de audio sin underflows. No nuevo build ni revisión independiente.

## Procesamiento FX y ampliación propuesta (20/12/2026)

- Corregido cálculo continuo de FX apagados, también a cantidad cero y bypass;
  termina la rampa y limpia estado. EQ conserva su función. Ahorro seco medido
  offline, sin atribuirlo a CPU total ni al coste con todos los FX activos.
- Versión visible usa metadata actual 0.0.0.0; definir otro número de versión
  corresponde a un cambio explícito de branding, no al texto de la UI.
- 165 pruebas y nativa con 196 callbacks/cero underflows; nuevos FX, BPM/presets
  y recomendaciones constan en plan pendiente de aprobación. Sin nuevo build.

## Fluidez, archivos y MIX — estado vigente20/12/2026

- Implementados y probados en fuentes: motor separado de Qt; FFT particionada;
  mandos actuales al cargar;Loop Roll/AUTOLOOP;discos/carpetas,análisis con pausa/
  cancelación,cachéSQLite y MIX persistente con duplicados/orden manual.
  Sustituye los pendientes históricos de estos bloques, no los de Automix/PFL.
- 201 pruebas completas, Ruff y dependencias verdes. Cuatro verificaciones nativas
  finales PASSED con salida Realtek, incluidos fallos/cierre/reinicio del hijo.
  Evidencia y medidas exactas:docs/verificacion.md.
- No se declara tiempo real duro ni0latencia: driver23,49ms,control p95aprox5–9ms;
  la UI no acredita50Hz sostenidos con CPU/GPU externos cargados. El análisis
  BELOW_NORMAL puede esperar; su flag es configurable y no se cambió el default.
- Hay una copia inicial adicional de muestras compartidas: coste RAM frente al
  motor de un proceso. Handles retirados fuera del callback y cierre verificado.
- Compilación continúa suspendida por petición del usuario. Revisión independiente
  APPROVE y escucha musical larga pendientes; no certificar entrega EXE/ASIO.
- Push AUTOLOOP Note44 y bancos/LEDs MIDI nuevos siguen pendientes de captura.
  GiroCC14 sí respaldado. No pedir otra captura como condición de este bloque.
- Ocho FX adicionales/presets/syncBPM siguen propuestos, sin aprobación implícita.

## Coordinador y transporte local — 21/12/2026

- Implementados hilo coordinador, MIDI de transporte/EQ/faders/AUTOLOOP, named
  pipe Win32/cliente y host opcional sin Qt. Sustituye el pendiente histórico de
  ausencia de listener; no sustituye la extracción pendiente de FX/jogs/pads,
  Vinyl/Slip, Filter/FX, navegación, catálogo/MIX y feedback LED.
- Consola actual = host integrado, mismo proceso/GIL que Qt para control y motor
  DSP hijo separado. El host opcional sí aísla control de la presentación y
  sobrevive al cliente; aún no ofrece la consola completa de forma remota.
- Corregida caída al desconectar un cliente antes de ConnectNamedPipe durante
  apertura de audio. Prueba real inicial fallida, regresión roja/verde y ensayo
  físico final conservados; no quedan procesos de ese ensayo activos.
- Quedan medición larga/recursos totales y comparación de frontends con SDK/build
  aprobados; no afirmar paridad de hardware, ASIO ni tiempo real duro. El ensayo
  de pausa Qt usa sleep: acredita independencia de eventos, no elimina el GIL.
- Build suspendido y review independiente APPROVE pendientes. No se ha reiniciado
  ni cerrado la sesión abierta del usuario para aplicar estas fuentes.

- La repetición completa detectó destrucción tardía de InfiniteLine tras cerrar
  ventanas. Corregida retirando items, cerrando plots y bloqueando polling tardío;
  regresión de cierre/GC y ocho pruebas dirigidas verdes. El log abortado queda
  conservado como fallo, sin contarlo como suite verde.

## Extracción FX/jogs/pads — 21/12/2026

- Implementados en fuentes servicios FX/performance y su API/MIDI sin Qt.
  Sustituye el pendiente anterior de esa extracción. Navegación/carga desde
  hardware, catálogo/MIX y feedback LED siguen en Qt; consola aún integrada.
- El cliente tiene owner por conexión y releases con token. Desconectar retira
  solo sus gestos; conserva FX fijados/mandos. La historia de reintentos puede
  devolver un press antiguo ya retirado sin reactivarlo: consultar estado y
  empezar nuevo gesto con ID nuevo. No es confirmación applied por petición.
- Hay APPROVE independiente para este bloque de fuentes. Build de distribución
  sigue suspendido y no certifica el EXE antiguo ni resuelve su fallo de stems.
  Sin nueva validación física MIDI/ASIO ni escucha musical larga.

## Catálogo/MIX compartidos — 21/12/2026

- Sustituido el pendiente de catálogo/MIX Qt: reglas, workers y persistencia en
  LibraryService sin Qt, API paginada por revisión y mismos modelos de presentación.
  La colección sigue por sesión; no se añadió biblioteca completa persistente.
- Guardado es asíncrono y solo saved_mix_revision observado confirma checkpoint.
  En QA local sobre D: hubo commit de SQLite de 1,181 s; no atribuir ese coste al
  pipe ni prometer guardado instantáneo. La cola conserva el último snapshot
  pendiente; el cierre espera flush o informa error real. No implica recuperar
  una mutación aún no guardada si se mata el proceso backend.
- Reviewer APPROVE y 295 tests verdes; nativa con 1.625 callbacks/cero underflows,
  MIX guardado con Qt detenido y consola intacta. Navegación/carga MIDI y LEDs
  siguen en Qt. Frontend nativo, builds y SDKs conservan sus autorizaciones.
- Incidente de aislamiento de test corregido/restaurado con auditoría; no quedan
  sus dos filas en MIX de usuario. Sin nueva certificación MIDI/ASIO/EXE ni escucha larga.

## Navegación/LOAD y feedback — 21/12/2026

- Sustituido el pendiente de ruta Qt: selección/orden canónicos en servicio y
  discovery/feedback/cierre MIDI/HID en worker. Se preserva browse sobre colección
  y LOAD sobre pestaña activa. Mejorar navegación MIX sería un cambio funcional
  aparte, no se ha introducido durante el refactor.
- Encoder físico browse sigue desactivado por falta de evidencia; mensajes de
  feedback actuales verificados solo en sumidero QA/replay en esta pasada. No
  afirmar nueva validación de la mesa ni añadir rutas LED inventadas.
- Navegación JSON publica contexto entero, con límite de trama. Publicación
  incremental de vistas nativas grandes sigue por diseñar si fuera necesaria.
- Suite final306verdes900,039s, frente a duraciones anteriores menores; falta
  comparación controlada/perfilado para atribuir ese coste. No se usa duración
  de unittest como medida de latencia musical ni para prometer ganancia de UI.
- Reviewer APPROVE y nativa1.474callbacks/cero underflows, sin build nuevo. SDK,
  comparación/migración de frontend y entrega de distribución mantienen sus
  decisiones/autorizaciones; ASIO, sesión larga y validación física nueva pendientes.

## Comparación Qt Quick / Rust Slint — 21/12/2026

- Usuario elige ambos candidatos. Dependencias/versiones y prueba equivalente en
  docs/design/2026-12-21-comparacion-qt-rust.md; instalación y builds limitados
  pendientes. Ningún benchmark de los prototipos ejecutado; no atribuir mejoras.
- Rust 1.94 local no cumple MSRV 1.95 de Slint 1.19.1; propuesta aislada 1.100.1.
  SDK Qt C++ no localizado en rutas comprobadas. No se instaló ninguno.
- Qt/Tokio abren normalmente con derechos genéricos incompatibles con la política
  concreta del cliente actual. Verificar apertura/adopción de HANDLE limitado,
  cancelación y framing estricto antes de la UI; conservar DACL y un solo motor.

## Muestra Qt Quick — 21/12/2026

- Candidato prioritario aceptado y muestra conectada al mismo host; Qt6.12.1 local,
  launcher/SDK/builds de desarrollo y pruebas nativas en frontend-qt/.
- Queda migración completa: crossfader/SYNC sin ruta de esa muestra, navegación
  MIDI de su vista, árbol/arrastre, ajustes avanzados y diálogos de sampler/stems.
  No reemplaza la consola PyQt; el acabado necesita evaluación del usuario.
- Rust/Slint no instalado ni medido. No hay benchmark equivalente PyQt/Qt/Rust
  de CPU/RAM/GPU de todos los procesos ni garantía de mejora/sesión larga.
- SDK y build autorizados solo para desarrollo. Distribución PILLDJ continúa
  suspendida; no hay nueva certificación MIDI física, ASIO ni EXE de distribución.
