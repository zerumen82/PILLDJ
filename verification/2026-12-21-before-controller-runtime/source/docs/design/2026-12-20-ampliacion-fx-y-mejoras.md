# Más efectos y mejoras — propuesta pendiente de aprobación

## 1. Contexto y estado

El usuario aprueba el aspecto actual, pide más FX y un análisis de mejoras.
Durante la revisión pide además que los FX apagados dejen de procesar y que el
número de versión sea visible. Estas dos correcciones están autorizadas y se
realizan en este bloque. Los nuevos efectos y flujos siguientes son propuestas.

La consola mantiene cuatro botones FX asignables, Filter/FX A/B y los cuatro
mandos físicos GAIN/HIGH/MID/LOW. Los detalles van en SETUP y en la selección
existente; ampliar catálogo no añade potenciómetros al panel principal.

## 2. Cumplimiento de las reglas

- AGENTS.md: «Para funcionalidad nueva no trivial, presentar un plan y obtener
  aprobación antes de implementarla». Este documento permite aprobar un alcance
  concreto; todavía no autoriza ocho efectos nuevos ni otras áreas del roadmap.
- Configuración local para parámetros, límites, divisiones y nombres. Estado
  de usuario en QSettings; nada de BPM o audio prefijado en reproducción.
- NumPy/SciPy y librerías existentes, sin instalación ni nuevos modelos.
- Callback sin archivos, logging, Qt, locks ni análisis. Buffers acotados y
  preparados fuera del callback. Efectos inactivos sin procesar muestras.
- Bitácora y evidencia ejecutada; compilación suspendida por el usuario.
  Revisión independiente APPROVE pendiente, sin atribuirse esa aprobación.

## 3. Hallazgos del código y comprobación actual

El catálogo real tiene ocho efectos: Delay, Reverb, LPF, HPF, Flanger, Tremolo,
Gate y Crusher. Los cuatro botones ya permiten escogerlos e intercambiarlos.

| Hallazgo | Evidencia y consecuencia |
|---|---|
| Se calculaban los ocho FX incluso apagados | `EffectsChain.process` llamaba a todos antes de calcular su contribución. La medición previa de dos cadenas apagadas fue de 11,14 ms de mediana por bloque. |
| Corrección autorizada: omitir FX inactivos | Solo se procesa un efecto audible o que termina su rampa; al llegar a cero se limpia su memoria y duerme. Mediana posterior: 0,68 ms. No confundir con CPU total de la aplicación. |
| Falta sincronía musical de FX | Tremolo/Gate/Flanger usan Hz de configuración y Delay segundos; no consumen BPM ni fase. |
| Selección compartida entre decks | Los cuatro slots y su selección son comunes; A/B tienen distinta cantidad. Hay que comunicarlo al usuario antes de proponer selección independiente. |
| Cantidad común por deck | El mismo valor controla todos los FX seleccionados. Ajustes por efecto pueden quedar en SETUP sin añadir mandos físicos. |
| Cola al apagar | La salida del FX se retira mediante rampa. Esto no es un modo de dejar sonar la cola completa de un eco/reverb. |
| FX antes de crossfader | La mezcla atenúa también la salida procesada de ese deck; una cola que sobreviva al crossfader requiere un retorno separado. |
| Capacidad de Delay limitada | El máximo actual es 1 s. Una división musical que exceda el buffer necesita límite explícito o una capacidad configurable mayor; no simularla en pantalla. |

Medición reproducible: `verification/profile_fx_idle.py`, informes
`fx-idle-before.json` y `fx-idle-after.json`. Fixture sintética identificada,
44,1 kHz, bloques de 1024, dos cadenas estéreo, 64 mediciones tras calentamiento.
El bloque dura 23,22 ms. Son mediciones offline, no una prueba de underflows ni
del callback completo. La corrección deja el EQ físico operativo.

## 4. Referencias de producto consultadas

- VirtualDJ permite selección de FX, vistas con varios slots, listas organizadas
  y parámetros adicionales. Su manual también distingue usos pre/post-fader y
  aplicación a stems. La referencia útil es separar acceso rápido y ajustes
  detallados, manteniendo nuestra geometría aprobada.
  [Manual oficial de efectos](https://virtualdj.com/manuals/virtualdj/interface/decks/decksadvanced/effects.html).
- Serato documenta Phaser, Ping Pong Delay, Distortion y efectos de repetición;
  la disponibilidad depende de producto/licencia. Su multiplicador de beats
  ajusta tiempos con el BPM. Se estudia el comportamiento, sin copiar algoritmos
  propietarios ni prometer compatibilidad de plugins.
  [Catálogo oficial](https://support.serato.com/hc/en-us/articles/10271055029263-DJ-FX-Channel-FX-list),
  [control y sincronización](https://support.serato.com/hc/en-us/articles/360000067836-DJ-FX).
- DJUCED describe Chorus/Phaser, efectos sincronizados y combinaciones Filter/FX
  de un mando. Es una referencia apropiada para la organización Hercules elegida.
  [Manual oficial](https://www.djuced.com/user-manual/).

## 5. Alcance recomendado: ocho FX nuevos, en dos etapas

| Etapa | Efecto nuevo | Comportamiento propuesto |
|---|---|---|
| A | Ping-Pong | Repeticiones alternadas izquierda/derecha con realimentación cruzada; conserva funcionamiento en mono. |
| A | Chorus | Varias voces con pequeños retardos modulados para dar amplitud y grosor; distinto ajuste y resultado del Flanger. |
| A | Phaser | Movimiento de fase mediante etapas all-pass moduladas; límites de realimentación y nivel. |
| A | Drive | Saturación progresiva con compensación de nivel y tratamiento del aliasing validado por medición/escucha. |
| B | Auto Pan | Movimiento estéreo con ley de ganancia definida; no duplica el Tremolo de amplitud común. |
| B | Roll | Captura/repite una ventana real por división de beat; el transporte de la canción continúa por debajo. |
| B | Brake | Frenada temporal del fragmento procesado, con duración acotada y liberación suave. |
| B | Reverse | Reproducción inversa de una ventana capturada real, sin corromper posición, loop ni gestos del deck. |

Etapa A: de 8 a 12 FX. Etapa B: de 12 a 16. Echo sincronizado será una mejora
del Delay existente, no un duplicado contado como algoritmo nuevo. Echo Out sería
un comportamiento/macro con política de colas, tampoco un nuevo procesador por
cambiar el nombre. No se incluyen Noise, VST ni pitch shifting en este bloque.

Funciones comunes propuestas: tiempo libre o divisiones de beat para los FX
temporales/modulados; tempo efectivo del deck, incluido pitch; sin análisis
válido, tiempo manual indicado y sin inventar BPM. Roll cuantizado exige ventana
de beats válida. Parámetros en SETUP y catálogo agrupado por familia. Presets
locales guardan las cuatro asignaciones y parámetros; cargar uno libera gestos
anteriores y aplica rampas. Se conserva el manejo físico FX1–FX4 verificado.

## 6. Pasos y archivos previstos tras aprobar

- [x] Revisar referencias oficiales, código y deuda existente.
- [x] Medir el procesamiento seco y corregir el coste autorizado por el usuario.
- [x] Añadir versión visible desde `branding.json`, sin inventar otro número.
- [ ] Aprobar alcance de ampliación: etapa A sola o A+B con funciones comunes.
- [ ] Regresiones DSP/estado: `tests/test_extended_fx.py`, nuevo módulo de pruebas
  de FX creativos y `tests/test_fx_selection_ui.py`.
- [ ] Implementar etapa A: `audio/modulation.py` y un módulo DSP nuevo si mejora
  legibilidad; integrar en `audio/effects.py`. Configurar/validar en `config.json`
  y `utils/config.py`; ampliar catálogo solo al existir sus procesadores reales.
- [ ] Tiempo musical: contexto inmutable desde `audio/deck.py`/`audio/engine.py`,
  aplicado a FX sin análisis/Qt ni búsquedas de archivos en el callback.
- [ ] Parámetros/selección/presets: `ui/fx_launcher.py`, `ui/mixer_widget.py`,
  `ui/layout.py`; preservar densidad, controles físicos y bindings MIDI.
- [ ] Verificar etapa A antes de avanzar. Si se autoriza B, añadir buffers de
  ventanas y su ciclo de vida en DSP, sin sustituir el transporte del deck.
- [ ] Actualizar uso, arquitectura, configuración, `memory.md` y límites.

## 7. Otras mejoras con mayor utilidad práctica

Estas recomendaciones requieren bloques de aprobación propios; no forman parte
automática de añadir FX.

| Prioridad propuesta | Mejora | Beneficio y condición |
|---|---|---|
| Alta | Soft takeover de mandos MIDI | Evitar saltos cuando el valor de software difiere del mando físico. Estado de espera visible y validación por cada control. |
| Alta | Preescucha PFL | Escuchar A/B en auriculares antes de mezclar. Las salidas 3–4 actuales están silenciosas; necesita ruta y prueba física, no otro botón decorativo. |
| Alta | Corregir beatgrid y cuantización | Tap/edición manual con procedencia clara y cuantización opcional; favorece loops, Roll y FX rítmicos. |
| Media | Persistir biblioteca y sampler | Recuperar archivos, asignaciones y muestras al iniciar; gestionar rutas que falten sin bloquear audio. |
| Media | Echo Out y colas naturales | Retorno separado y opción explícita para conservar cola al bajar fader/crossfader; OFF de emergencia sigue siendo inmediato con rampa. |
| Media | Medición de carga y margen de audio | Diagnóstico real de duración/carga, clipping y errores; no animaciones ni porcentajes estimados. |
| Posterior | Key lock y mejoras de SYNC | Requieren análisis de calidad, CPU, algoritmos y posibles dependencias antes de prometerlos. |

## 8. Riesgos, impacto y verificación

La ampliación aporta nuevas texturas y transiciones usando los mismos controles.
Etapas pequeñas y pruebas permiten mantener el desarrollo de biblioteca/PFL
independiente. No se puede garantizar deuda cero: se acota con límites de memoria,
interfaces pequeñas y criterios de aceptación medidos. Selección independiente
A/B, orden de cadena y FX por stem quedan para decisión posterior.

Riesgos principales: clics al cambiar tiempos, feedback excesivo, aliasing en
Drive, buffers incompletos y colas antiguas al reactivar, y coste de múltiples FX.
Se validarán valores finitos, continuidad entre bloques, reset por pista y
transiciones off/centro/bypass. Los ocho FX nuevos se entregan por fases, sin
enviar mappings no capturados ni instalar librerías/modelos.

Aceptación: unittest del proyecto; lint/format verdes; comparación offline de
coste con FX apagados y cuatro activos; audio WAV con duración y pico medidos;
prueba nativa con dispositivo real y cero underflows observados; selección de
cada FX desde UI y cuatro botones físicos donde ya existe evidencia. Geometría
GAIN/HIGH/MID/LOW idéntica en todos los modos. No sustituir escucha musical ni
review independiente. Build únicamente cuando el usuario levante su suspensión.
