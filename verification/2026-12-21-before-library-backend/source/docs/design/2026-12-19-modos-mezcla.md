# Modos de mezcla y consola neón

Fecha: 19/12/2026. Catálogo investigado y plan aprobado.
Implementados: consola, mezcla manual, EQ por fuentes, beats detectados, SYNC de
fase puntual y botonera FX. Pendientes: scratch/slip/loops, Automix, performance
avanzado y preescucha. La lista de VirtualDJ describe referencias, no paridad.

## Dirección visual confirmada por el usuario

El usuario prefiere VirtualDJ como referencia principal y pide mejorar el
acabado con tema oscuro, neón y mayor realismo, incluidos los decks.
La propuesta vigente es `propuesta-neon.html`: superficies grafito, platos con
surcos y aro metálico, anillos cian/violeta, displays hundidos, potenciómetros
con relieve y faders físicos. Los colores identifican A/B; el resplandor es
ajustable y los datos permanecen legibles.

Esta elección estética se registra como preferencia confirmada. La petición
«quiero esos y más» amplía los requisitos que se estudian; no determina por sí
sola la arquitectura, dependencias, prioridades o criterios de cada bloque.

La referencia física de UI más reciente es **Hercules DJControl Inpulse 500**,
confirmada por el usuario. Se mantienen los requisitos funcionales de este
catálogo y el acabado neón. Ver [distribución vigente](2026-12-19-inpulse-500.md).

## Qué ofrece VirtualDJ según su documentación oficial

Las siguientes opciones pertenecen a distintas partes del programa. La
organización en seis modos globales que se propone más abajo es propia de
PILLDJ.

### Decks y sincronización

CD usa el jog para nudge; Vinyl permite scratch. Slip mantiene una posición de
reproducción subyacente mientras se realizan acciones temporales. SYNC considera
tempo y rejilla de beats. Hay ayudas de arranque, coincidencia de BPM y bloqueo
conjunto del pitch.
[Fuente: controles de deck](https://virtualdj.com/manuals/virtualdj/interface/decks/deckbasics.html).

### Mixer

- Curvas: Smooth, Full, Cut y Scratch; también inversión Hamster.
- EQ tradicional por frecuencia y alternativas EZRemix, ModernEQ y Stems.
- Mix FX ligados al crossfader: Filter, Echo, Reverb, Loop Roll, Noise y Echo Out.
- PFL envía un canal a preescucha.

[Fuente: mixer de audio](https://virtualdj.com/manuals/virtualdj/interface/mixer/audio.html).
Las alternativas de EQ avanzadas trabajan con componentes separados de la
pista; no equivalen a cambiar los cortes de un EQ convencional.

### Automix

| Tipo documentado | Comportamiento resumido |
|---|---|
| Smart | Estima puntos de mezcla atendiendo a entrada y salida de pistas. |
| Fade, retirar intro/outro | Cruce usando puntos estimados de entrada/salida. |
| Fade, retirar silencio | Omite silencios de los extremos y cruza pistas. |
| Fade, conservar todo | Cruza conservando el material completo. |
| Fade out / cut in | Desvanece la saliente y entra la siguiente al nivel previsto. |
| Back-to-back | Reproduce consecutivamente sin transición solapada. |

El programa permite editar transiciones por parejas y configurar reproducción
automática con uno o dos decks.
[Automix](https://virtualdj.com/manuals/virtualdj/interface/browser/sideview/automix.html),
[editor](https://virtualdj.com/manuals/virtualdj/editors/automixeditor.html).
Las duraciones y los puntos de transición son decisiones del modo; no deben
confundirse con una rejilla válida para todas las canciones.

### Performance y ensayo

Loops, cuantización y rolls permiten actuaciones temporales sobre la pista.
[Fuente: loops](https://virtualdj.com/manuals/virtualdj/interface/decks/decksadvanced/loops.html).
Sandbox permite probar una próxima mezcla por PFL preservando el master; tiene
condiciones de uso, entre ellas disponer de master y auriculares.
[Fuente: Sandbox](https://virtualdj.com/manuals/virtualdj/interface/topsection/appcontrols/sandbox.html).

## Propuesta de organización para PILLDJ

| Modo propuesto | Función | Trabajo necesario respecto al estado actual |
|---|---|---|
| Manual / Club | Mezcla A/B, EQ, filtros, curvas y ganancia. | Ya existe la base; faltan curvas elegibles, presentación y controles de FX. |
| Asistido | Igualar tempo, alinear beats y lanzar sobre rejilla. | El SYNC actual solo ajusta tempo. Retener beats del análisis y verificar posiciones. |
| Vinilo / Battle | Scratch, nudge, curvas de corte e inversión. | El jog actual cambia pitch; falta transporte bidireccional y respuesta suave. |
| Performance | Hot Cues, loops, rolls, slip y escenas. | Posiciones guardadas, cuantización y timeline subyacente. |
| Automix / Radio | Cola y transiciones configurables, incluida reproducción consecutiva. | Planificador, precarga y automatización verificable de niveles/FX. |
| Ensayo | Probar cambios por auriculares preservando master. | Buses master/cue independientes y configuración física de salidas. |

No se reutilizará el antiguo selector Normal/Cue/Sync/Hot Cue como si ya
implementase estas capacidades. CUE y SYNC conservan su condición de acciones.
Los modos de producto solo aparecerán operativos al existir el comportamiento
que anuncian.

## Ampliaciones propias propuestas

Estas son opciones de alcance para nuestro producto, no afirmaciones de
exclusividad o de ausencia en otras aplicaciones:

1. **Transiciones por compases:** duración musical configurable y puntos
   observados de entrada/salida, con vista previa y alternativa temporal cuando
   no haya rejilla fiable.
2. **Intercambio de graves:** automatizar la banda grave durante un cruce para
   reducir acumulación. Actúa sobre EQ, sin presentarlo como aislamiento de stems.
3. **Curvas editables:** respuesta del crossfader personalizable, asignación de
   canales y presets guardados localmente.
4. **Escenas de mezcla:** guardar parámetros de canales/FX y recuperar valores
   mediante transiciones suaves, con cambios identificables en pantalla.
5. **Editor de transiciones:** puntos de entrada/salida y automatización por
   pareja de archivos, con recuperación de la configuración local.
6. **Toma manual inmediata:** interrumpir una automatización conservando los
   valores audibles, sin saltos bruscos al cambiar de control.
7. **Sesión reproducible:** registrar acciones y posiciones para revisar una
   transición, separando el registro de la ruta del callback.

La selección y prioridad de estas ampliaciones corresponden al usuario.

## Límites técnicos que condicionan el plan

- La nota dominante actual no acredita una tonalidad fiable. Mezcla armónica y
  key-match exigen análisis tonal y control independiente de tempo/tono.
- Echo Out necesita comprobar el recorrido de la cola de efectos; disponer del
  delay actual no acredita la transición completa. El crossfader actual puede
  silenciar también la cola.
- Scratch exige lectura bidireccional e interpolación suave; cambiar solo el
  aspecto o el sentido del dibujo del jog no lo implementa.
- Slip requiere conservar el timeline virtual; no se obtiene de un seek normal.
- Smart Automix necesita analizar límites y estructura. La detección debe
  informar ausencia de datos y usar un comportamiento alternativo explícito.
- Sandbox/preescucha necesitan otra ruta de audio; el stream estéreo actual
  representa únicamente el master.
- EZRemix/ModernEQ/Stems requieren separación de fuentes. El usuario autorizó el
  entorno externo HTDemucs; implementación y evidencia en
  [separación local](2026-12-19-separacion-local.md). La IA ajena a ese bloque
  sigue pospuesta.
- No se afirma paridad completa con VirtualDJ ni validación de hardware.

## Plan de implementación propuesto

El usuario aprobó la dirección y el orden del plan. La consola/mezcla manual
y los EQ por fuentes ya están implementados; los demás bloques siguen en curso.

| Bloque propuesto | Archivos o áreas | Criterio observable |
|---|---|---|
| Consola neón y biblioteca | UI, QSS, parámetros visuales, QPainter, QSettings | Controles reales, identidad de pista estable y escalado legible. |
| Manual completo | `audio/mixer.py`, controles y configuración | Curvas/ganancias medidas, inversión y asignación correctas. |
| Timeline y rejilla | `audio/deck.py`, análisis y waveform | Beats obtenidos de audio y posiciones consistentes con sample rate/pitch. |
| Vinilo y performance | Transporte, jog, comandos y eventos | Scratch/nudge/slip/loops con resultados auditables y sin I/O en callback. |
| Automix y transiciones | Planificador fuera del callback, precarga, automatización | Tipos definidos, cancelación/toma manual y continuidad entre archivos. |
| Preescucha y ensayo | Enrutado master/cue y ajuste de dispositivos | PFL independiente y master preservado durante ensayo. |
| Ampliaciones y stems | Escenas/editor; separación de fuentes si se autoriza | Cada función pasa sus pruebas, incluido coste y latencia reales. |

Son bloques de trabajo, no una promesa de completarlos con un cambio de tema.
El catálogo de presets residirá en configuración local y las acciones de
controladoras seguirán usando JSON.

### Verificación prevista

- Regresiones existentes y pruebas nuevas de transporte, curvas, límites,
  prioridades de comandos y automatización.
- Señales y archivos conocidos para medir ganancias, colas, clipping,
  continuidad y posiciones; comparación con los valores esperados.
- Timeline/beatgrid contrastados con audio; evitar valores de tempo o cuadrículas
  prefijadas en producción.
- Salida física, prueba de preescucha cuando exista y medición de callbacks.
- Lint y build en verde, EXE nativo probado, evidencia en memory.md y reviewer
  independiente con APPROVE para el bloque que se dé por terminado.

## Evidencia del trabajo de diseño e investigación

Se consultaron las páginas oficiales citadas. La propuesta neón se ejecutó en
Chrome ya instalado y pasó validación estática/JavaScript. Evidencia local:
`verification/neon-check.json`, `neon-desktop.png` y `neon-narrow.png`.
El contenido utiliza la fixture real anterior de ocho segundos, permanece
pausado y no ejecuta el motor. Consola y mezcla manual ya funcionan en la aplicación. La separación local
y sus EQ tienen evidencia propia; scratch, Automix y preescucha
siguen pendientes. Beats/SYNC y pads FX tienen evidencia de ejecución propia.
