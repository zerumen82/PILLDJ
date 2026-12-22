# Estado y hoja de ruta de PILLDJ

Corte: 20/12/2026. El usuario rechazó la UI anterior y suspendió la compilación.
Se está revisando el [rediseño de hardware negro y neón](design/2026-12-20-hardware-neon.md)
desde fuentes Python, manteniendo la referencia Inpulse 500. El EXE existente
conserva la UI anterior. Resultados y límites: [memory.md](../memory.md).

Revisión posterior, 21/12/2026: [lenguajes de UI y biblioteca desplegable](design/2026-12-21-ui-nativa-y-biblioteca.md).
El usuario aprueba el plan y ordena empezar. El primer bloque implementa una
biblioteca ampliable con Ctrl+L, conservando geometría y datos de consola.
La elección final de frontend nativo depende de una comparación; dependencias y
compilaciones mantienen sus autorizaciones separadas. Evidencia del bloque en el
plan y en la bitácora.

## Implementado

El núcleo de carga/análisis y controles de deck se ha extraído a servicios sin
Qt y se comparte con la UI. Un hilo coordinador aplica carga y controles sin
esperar a Qt. Hay API JSON de once órdenes, named pipe restringida a la sesión de
Windows, cliente y supervisor de un host opcional sin Qt. PLAY/CUE/SYNC, GAIN/EQ,
pitch/faders, AUTOLOOP, FX, jogs, Hot Cues, Vinyl/Slip y Filter/FX MIDI usan ese
coordinador. Bancos/muestras y catálogo/MIX/importación/análisis son servicios sin
Qt. API con consulta paginada por revisión. Carga/navegación tiene selección
canónica y LEDs usan worker propio. La UI nativa sigue pendiente. La extracción
no activa el encoder físico browse, cuyo mapping aún no está verificado.
La consola actual usa el host integrado y se cierra con él. El host separado es
una base para el futuro frontend, con capacidades parciales anunciadas; no abre
una segunda copia de la consola ni sustituye aún todas sus funciones.
[Contrato y evidencia](design/2026-12-21-contrato-ui-local.md). Último bloque:
306 tests verdes, lint/format verdes, APPROVE independiente y nativa con
1.474 callbacks sin underflows; mensajes MIDI verificados en sumidero QA,
sin nueva validación física. Build suspendido y frontend nativo pendiente.

Dos decks, carga en segundo plano, lectura/remuestreo, pitch, ganancia/volumen,
seek, CUE desde inicio, PLAY/PAUSE, ocho Hot Cues por deck, borrado y escucha
momentánea, con guardado local y recuperación entre cargas/reinicios. Mezcla con
curvas, inversión, asignación y suavizado.
EQ tradicional/Isolator/cuatro bandas. Cuatro selectores FX centrales y cantidad
independiente. Waveforms, beats, RMS reales y biblioteca con identidad estable.
SYNC puntual tempo/fase. Separación HTDemucs externa y modos EZRemix, Modern
adaptado y Stems. UI oscura neón con geometría/divisores/columnas persistidos.
Identidad PILLDJ, variables nuevas con alias y migración local de datos/ajustes.
Scratch bidireccional, nudge temporal y Slip; cuatro slots reasignables de ocho FX.
Cuatro bancos reales por deck: Hot Cue, pads Loop Roll, AUTOLOOP separado hasta
32 beats o IN/OUT, Slicer con vuelta
al timeline y Sampler one-shot local sumado al master. Selectores de color sobre
los pads, transporte circular, acabado más negro y apertura siempre maximizada.
Archivo permite navegar discos/carpetas, importar, analizar en cola y cargar A/B.
MIX guarda orden manual, duplicados y reordenación con arrastrar; se restaura al
reiniciar. Metadatos/beatgrid se conservan en caché SQLite local.
El audio usa un proceso dedicado, reverb particionada, bloque256 y petición low.
SETUP → Audio muestra medidas reales; son resultados en Realtek WASAPI, no una
certificación de latencia cero, Hercules/ASIO ni sesiones largas.
Perfil MIDI Inpulse 500 parcial, con captura física y prueba de cuatro botones FX
sobre su salida WASAPI de cuatro canales. Master estéreo por 1–2; 3–4 silenciosos.
Último ajuste: píldora y EQ con más neón, chasis oscurecido y bancos LOOP celeste /
SLICER azul violeta. Los ocho pads de estos bancos conservan su retroiluminación;
el gesto activo cambia de color y los inválidos no disparan audio. Las
referencias GAIN/HIGH/MID/LOW y sus valores se conservan al cambiar de modo EQ.
El número, tamaño y posición de los cuatro mandos son permanentes; AUX está
apartado en SETUP → EQ adicional, sin alterar el panel físico.
Versión visible junto a la marca, sincronizada con branding. FX apagados, secos o
en bypass suspenden cálculo tras su rampa; se borra estado para evitar audio viejo.
La ampliación a más FX está [propuesta para aprobación](design/2026-12-20-ampliacion-fx-y-mejoras.md).

## Límites abiertos

| Área | Pendiente o límite |
|---|---|
| Hot Cues | Sin sincronización visual en directo entre decks; edición con una sola instancia. Cambiar bytes/etiquetas crea otra identidad. |
| Jog/transporte | Cuantización general, inercia física avanzada y tacto musical prolongado por evaluar. |
| Performance | MIDI de bancos/loop nuevos sin captura específica; muestras por sesión, sin sincronización/time stretch del sampler. |
| Automix | Planificador, seis tipos de transición, precarga y toma manual. |
| Auriculares | Bus PFL independiente y ensayo/Sandbox. La escucha Hot Cue actual pasa por master. |
| Análisis | Nota dominante, no key mayor/menor fiable; exactitud de BPM/beats dependiente del material. |
| SYNC | No es bloqueo continuo/downbeat sync; fuera de cobertura solo tempo y puede derivar con tempo variable. |
| Audio | Sin key lock ni certificación ASIO/otros dispositivos/sesiones prolongadas. |
| Carga del sistema | El proceso protege el audio del GIL de Qt; el análisis de prioridad inferior puede esperar con CPU externa saturada. No es tiempo real duro ni garantía de refresco de50Hz. |
| Stems | Calidad musical por escuchar; coste RAM/disco, sin cuota/limpieza UI ni streaming. Cola GPU por instancia. |
| Hardware | Perfil Inpulse parcial: bindings sin captura permanecen desactivadas; Automap/sysex y HID multibyte pendientes. No hotplug de audio ni soft takeover. |
| Calidad | Extracción FX/jogs/pads con revisión APPROVE; build suspendido y escucha musical pendientes; sin CI/Git configurados. |

## Secuencia aprobada

Consola/mezcla manual y stems ya tienen evidencia. Se continúa con transporte y
performance, después Automix y preescucha/ensayo, y ampliaciones por bloques
verificados. El usuario dirige cambios de prioridad, diseño y dependencias.
No se instalarán paquetes/modelos/drivers nuevos sin su autorización.

Los puntos abiertos se detallan en [log.md](../log.md). El catálogo investigado de
VirtualDJ es una referencia de funciones, no una afirmación de paridad actual.

## Evidencia del renombrado

86 pruebas verdes. Consola y stems del EXE PILLDJ pasaron en Windows con cero
underflows. Identidad, migraciones y huella: [resumen](../verification/final-pilldj-summary.json).

## Etapa de persistencia

95 pruebas verdes, lint y comprobación de dependencias verdes en ambos entornos.
El EXE recuperó los 16 puntos exactos en dos comparaciones entre procesos, con
106/108 callbacks y cero underflows; stems también pasó. Ventana nativa1280×720.
Detalle de ejecución nativa y build en [resumen de Hot Cues](../verification/final-hotcues-summary.json).
Esa etapa no tuvo revisión independiente. El APPROVE actual cubre la extracción
FX/jogs/pads en fuentes; no certifica el EXE histórico.
