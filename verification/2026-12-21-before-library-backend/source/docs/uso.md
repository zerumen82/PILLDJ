# Uso de PILLDJ

La marca central muestra la versión del proyecto, leída de `branding.json`.
Actualmente figura `v0.0.0.0`; mostrarla no modifica el número ni recompila el EXE.

## Cargar y reproducir

Ejecutar `venv\Scripts\python.exe main.py` o `dist\PILLDJ.exe` desde el proyecto.
Cargar desde el botón de un deck, Archivo o la biblioteca; también se admiten
URLs de archivos arrastradas. La tabla permite búsqueda y ordenación sin cambiar
el archivo asociado a la fila. Cargar A/B elige el destino; doble clic usa el primer
deck vacío y después B.

La lectura/remuestreo y el análisis se ejecutan fuera del callback. Una carga
posterior invalida resultados anteriores. Mono se duplica; con más canales se usan
los primeros canales del motor. El formato objetivo se define en `audio`.

PLAY/PAUSE alterna transporte y reinicia al reproducir después del final. CUE
reinicia desde el principio. Pitch se expresa en semitonos; afecta velocidad y
altura a la vez. El jog actúa sobre el transporte sin cambiar el pitch guardado.
Un clic en waveform hace seek; la vista temporal sigue el playhead y el overview
muestra la pista completa. Los divisores y columnas se conservan con QSettings.

## Jog, VINYL/CD y Slip

VINYL encendido permite sujetar y arrastrar circularmente el plato en ambos
sentidos. En pausa se escucha el movimiento y al soltar continúa en pausa. En
reproducción se retiene el transporte mientras se toca y se reanuda al soltar.
Un plato inmóvil se silencia con transición corta; no repite indefinidamente una
muestra como señal DC. No hay inercia física ni certificación de tacto turntablista.

El borde y el modo CD aplican un nudge temporal: acelera/frena mientras giras y
vuelve a la velocidad guardada al soltar o agotarse el timeout. El slider de pitch
permanece igual. SLIP conserva por debajo el avance de una canción en reproducción
durante el scratch y vuelve a esa posición al soltar. En pausa no hay avance oculto.

Los botones VINYL/CD y SLIP indican su estado con color. Cambiar modo, buscar,
play/pause, cargar o perder foco cancela gestos anteriores con tokens. Soltar un
gesto antiguo no puede alterar otro nuevo. Para SYNC, suelta primero los jogs.
Parámetros y límites están en `transport`; el movimiento real alimenta waveform,
playhead, medidores y lectura bidireccional de la pista/fuentes disponibles.

## Mezcla y EQ

Cada deck tiene ganancia y volumen; el mixer mezcla dos canales. Curvas Suave
(equal-power), Full, Cut y Scratch son implementaciones propias. La curva llamada
Scratch no añade lectura bidireccional al jog. Hamster invierte el crossfader;
L/R/Thru cambia la asignación del canal. Los cambios de mezcla se suavizan según
configuración. El master recorta muestras fuera de [-1,1]; no es un limitador
musical ni una garantía de ausencia de distorsión.

GAIN/HIGH/MID/LOW conservan etiqueta, posición y valor al elegir otro modo. HIGH
son agudos, MID medios y LOW graves; Isolator cambia la respuesta y permite corte
total. Tradicional usa filtros peaking y cuatro bandas separa medios. El panel
principal muestra siempre esos cuatro mandos por deck, con la misma geometría;
AUX queda en SETUP → EQ adicional. Allí controla medios altos en cuatro bandas
u otros en Stems; en los demás modos permanece visible y deshabilitado. Los
modos de fuentes conservan las referencias físicas;
sus funciones se detallan en el tooltip del selector y de cada mando. El modo se
muestra en su selector. Canal y FX contienen ajustes adicionales.
Los medidores muestran RMS dBFS calculado del audio procesado, incluidas colas.

## Hot Cues y SHIFT

Cada deck tiene ocho pads en dos filas de cuatro. Un vacío guarda la posición en
el callback sin arrancar playback. Durante reproducción, un punto guardado hace
salto y continúa. Desde pausa, mantenerlo reproduce temporalmente desde ese punto;
al soltar vuelve al cue y pausa. PLAY/PAUSE durante la escucha permite continuar.

Para borrar con ratón, pulsar SHIFT y después el pad. SHIFT se consume en esa
acción. También sirve mantener la tecla Shift. Al perder foco/ocultar/cerrar se
liberan las escuchas temporales y el modificador. Los tokens protegen contra una
liberación antigua después de cambiar de pad o pista.

Los puntos y sus borrados se guardan automáticamente en segundo plano y se
recuperan al volver a cargar la pista, también tras cerrar la aplicación. La
carpeta predeterminada es LOCALAPPDATA/PILLDJ/hotcues. Renombrar o mover un archivo
conserva sus puntos; modificar sus bytes, incluidas las etiquetas, crea otra
identidad. Los archivos musicales no se modifican. Las posiciones se guardan en
segundos y se adaptan a la frecuencia de audio del motor.

Al cargar en ambos decks se recuperan los mismos puntos. Los pads de una pista
ya cargada no se sincronizan en directo con los del otro deck: para refrescarlos,
recarga la pista. Los cambios se guardan por slot; si ambos editan el mismo, gana
el último recogido por la UI. Usar una sola instancia de PILLDJ para editar cues.
Un aviso en la barra de estado/log indica errores de guardado o recuperación;
los metadatos dañados se conservan sin sobrescribir. El cierre normal confirma
las escrituras; un cierre forzado puede perder cambios aún no recogidos.

La escucha temporal pasa por el deck/mixer/master; no sale por un bus PFL
independiente. No hay bancos Loop/Sampler ficticios ni Hot Cues prefijados.

## Filter/FX central

Por defecto FX1=Delay, FX2=Reverb, FX3=LPF y FX4=HPF. **Asignar FX** permite elegir
cualquiera de los ocho efectos para cada botón. Asignar uno ya usado intercambia
sus slots. La asignación se conserva con QSettings al cerrar normalmente.
Reasignar apaga los FX y centra los mandos de software. Coloca también los mandos
físicos en el centro antes de reaplicar; todavía no hay soft takeover.

Flanger mezcla una copia con retardo corto modulado; Tremolo modula amplitud;
Gate abre/cierra con bordes suavizados y Crusher reduce resolución/retiene muestras.
Sus velocidades y parámetros están en `effects.modulation`. Los LFO usan los Hz
configurados y no se sincronizan automáticamente al BPM.

La selección es compartida y la cantidad
A/B independiente. Con selección, el centro del mando es seco y ambos sentidos
aumentan la contribución procesada. Sin selección, izquierda=LPF, centro neutro,
derecha=HPF. Fijar conmuta con clic; Mantener selecciona mientras se pulsa.

Al soltar el último selector se vuelve al filtro en la posición del mando. FX OFF
quita la selección y centra ambos mandos. El bypass por canal se ve en su etiqueta;
una operación explícita sobre ese canal vuelve a aplicarlo. Girar A no quita bypass
a B. Tiempo, feedback y mezcla de delay/reverb están en la pestaña FX. La cantidad
se aplica sobre esas mezclas, no sustituye todos sus parámetros.

La activación/desactivación usa rampas. Al apagar se atenúa el efecto; no se
promete que toda la cola siga audible. La reverb usa un impulso algorítmico local,
no una respuesta medida en una sala física.
Cuando la rampa termina, el FX deja de procesar y su memoria se limpia; al
reactivarlo empieza desde el audio nuevo. La misma política se aplica a cantidad
cero y bypass. El EQ del canal sigue trabajando aunque todos los FX estén secos.

## BPM, beats y SYNC

BPM y posiciones de beats proceden de librosa. Nota es clase de altura dominante,
no tonalidad mayor/menor fiable. No hay valores musicales prefijados. El análisis
se limita a `analysis.max_seconds`; fuera de su cobertura no se inventan beats.

SYNC toma al otro deck como referencia y ajusta tempo/fase una vez al inicio del
mismo bloque de audio. TEMPO indica solo ajuste de velocidad al faltar cobertura;
LÍMITE indica pitch fuera del rango. No es bloqueo continuo ni alineación de
primer tiempo de compás. El material variable o un análisis erróneo puede derivar.

## Stems locales

Cargar una pista y pulsar Stems. Se prepara en proceso externo y se puede seguir
reproduciendo. La GPU procesa un trabajo por vez dentro de una instancia. Al estar
listo, el selector del deck añade EZRemix, Modern adaptado y Stems.

| Modo | Controles de abajo arriba |
|---|---|
| EZRemix | Batería; voz; instrumentos (bajo+otros). |
| Modern adaptado | Bajo+graves de batería; voz+otros+batería residual; agudos de batería. |
| Stems | Bajo; voz; batería; otros (cuarto control). |

HTDemucs extrae cuatro fuentes, no cinco instrumentos independientes. Modern es
una adaptación propia. Centro=unidad, mínimo=corte, máximo=ganancia configurada.
Todas las fuentes comparten pitch y posición. El residuo se asigna a otros para
reconstrucción neutra, también tras remuestrear. Cargar otra pista invalida sus
fuentes; trabajos obsoletos se cancelan/descartan.

El modelo ya preparado se lee localmente. El uso normal no instala ni descarga.
Los WAV de caché se validan por hash, forma y ruta. La caché ocupa disco; las cuatro
fuentes y la pista ocupan RAM. Ver [configuración](configuracion.md) y
[separación local](design/2026-12-19-separacion-local.md).

## Audio y controladoras

El motor usa un proceso local separado de Qt. SETUP → Audio muestra el bloque,
latencia de salida reportada por driver, coste p95 del callback y underflows.
«IPC → callback» mide desde el envío del puente hasta el bloque que consume el
comando; no incluye la latencia física completa de tecla/controladora/altavoz.
El driver sigue limitando la respuesta: no se anuncia latencia cero.
Si se pierde el motor se muestra el error y los niveles dejan de indicar actividad;
las posiciones no avanzan de forma simulada. «Reiniciar audio» vuelve a abrir la
salida conservando mandos, posición y cues. Gestos momentáneos/voces del sampler
se detienen al reiniciar.
También se conservan longitud AUTOLOOP y loop fijo. «Control encolado → callback»
mide desde la cola de transporte de la app; excluye USB y latencia del driver.

La salida se selecciona con `audio.output_device`. Listar con
`venv\Scripts\python.exe -m sounddevice`. Ante fallo de audio se guarda contexto,
se silencia/detiene el stream y la UI permanece abierta con diagnóstico.

La referencia visual Inpulse 500 no implica conexión física. Los mappings JSON
solo se activan con `verified: true` y evidencia real. El borrador Hercules Instinct
sigue desactivado; Automap/sysex y validación física están pendientes.

## UI de hardware en revisión (20/12/2026)

La versión de fuentes muestra chasis negro, jogs metálicos y botones neón.
La luz de un pad indica Hot Cue guardado o pulsación real; la luz FX muestra su
selección. Los tres medidores centrales corresponden a A, master y B. SETUP abre
ajustes de FX y mezcla; los modos EQ siguen encima de los mandos centrales.
El EXE existente usa la UI anterior: la compilación está suspendida por el usuario.


La aplicación abre siempre maximizada después de recuperar ajustes. Los cuatro
selectores de color encima de los pads eligen HOT CUE, LOOP, SLICER y SAMPLER.
Los jogs conservan su alineación al cambiar de banco; el área auxiliar tiene altura
estable. Los botones CUE y PLAY tienen forma circular y acabado físico.

## Bancos de pads

- **HOT CUE:** conserva los ocho puntos y su guardado por contenido. Vacío guarda;
  guardado salta o escucha mientras se mantiene desde pausa. SHIFT borra.
- **LOOP ROLL:** mantener un pad repite su longitud (por defecto 1/8, 1/4,
  1/2, 1, 2, 4, 8 y 16 beats). Al soltar vuelve al punto donde estaría el tema
  sin la repetición. Requiere reproducción y cobertura real de beats.
  Los ocho pads tienen retroiluminación celeste; el mantenido cambia de color.
- **AUTOLOOP:** encoder separado de los pads. Pulsar activa/sale del loop fijo;
  girar divide/duplica entre 1/32 y 32 beats. Recuerda la longitud por deck y
  conserva el inicio al redimensionar cuando hay cobertura suficiente.
  IN fija el inicio; OUT fija un final posterior y activa un loop manual; EXIT sale.
  Estos tres botones están disponibles en todos los bancos.
- **SLICER:** ocho fragmentos de una ventana detectada, por defecto un beat cada
  uno. Requiere reproducción y una ventana completa. Mantén un pad para repetir
  su fragmento; al soltar vuelve al timeline musical que siguió avanzando. La
  ventana queda fija durante el gesto. Cambiar de banco o perder foco libera el
  gesto. Seek, cambio de pista y pausa cancelan la reproducción temporal.
- **SAMPLER:** pulsa un pad vacío para cargar un archivo local en segundo plano.
  Otro clic dispara/reinicia una voz one-shot. El botón derecho permite cambiar
  archivo o quitarlo; SHIFT + pad quita y detiene esa muestra. STOP SAMPLER detiene
  el banco. Las voces se suman al master, independientes de play/pitch/volumen de
  los decks y del crossfader; el medidor master incluye sus muestras reales.

Los loops se cancelan al hacer seek, cargar otra pista o iniciar scratch/Slicer;
la pausa conserva un loop para reanudarlo. SLICER tiene prioridad al dispararlo.
SYNC durante Slicer o Roll ajusta solo tempo. Dentro de un loop solo alinea fase si esa
fase existe dentro de su región; de lo contrario muestra TEMPO y conserva el loop.

El sampler usa la ganancia y límites de configuración: por defecto 30 s por muestra,
128 MiB por banco y ganancia 0.5. Las muestras y la colección son de la sesión;
Hot Cues, análisis y lista MIX persisten. No hay time stretch ni sincronización automática del sampler.
Estas acciones nuevas se verificaron en software con audio físico; los botones de
banco/loop de la Hercules aún necesitan mapeo/captura específicos. Las bindings
MIDI existentes de Hot Cue conservan ese banco, aunque se hubiese elegido otro
con el ratón. No se declaran los bancos nuevos certificados en hardware.

LOOP usa celeste y SLICER azul violeta, según la referencia indicada por el usuario.
Los selectores tienen luz tenue y el elegido brilla más. Los ocho pads LOOP/SLICER
conservan el color de su banco incluso sin pista; esta retroiluminación no promete
que el gesto esté disponible. La pulsación válida cambia el color. Una muestra
cargada se ilumina; los Hot Cues
vacíos y las muestras sin cargar quedan apagados. Estas luces describen la UI;
no son una nueva comprobación de los LEDs MIDI de la mesa.

## Archivo y carpetas

**BIBLIOTECA**, Vista → Biblioteca ampliada o **Ctrl+L** abre la lista sobre la
consola, sin cambiar el tamaño/posición de decks y mandos. CERRAR, COMPACTAR o
Ctrl+L vuelve a la lista inferior. Escape primero limpia una búsqueda activa;
otro Escape cierra la capa. Un menú abierto consume su propio Escape.

La misma biblioteca conserva búsqueda, selección, carpeta y orden de MIX al
ampliar/compactar. Las ondas y el transporte A/B quedan visibles; «Cerrar al
cargar» permite cerrar la capa al enviar una canción seleccionada al deck y se
guarda con las preferencias. No implica que haya terminado el análisis/carga.
Los controles del ratón que se estaban manteniendo se liberan al abrir; los
gestos MIDI siguen su pulsación/soltado. La capa intercepta clics sobre la zona
cubierta para no disparar mandos que quedan detrás.

La barra única contiene Discos/Colección/MIX, búsqueda, carga A/B, + MIX/Quitar y
Analizar. Su menú ARCHIVO incluye añadir/importar, subcarpetas, pausar/reanudar y
cancelar análisis. Modo FX, Asignar FX, FX OFF y SETUP están arriba a la derecha.

Archivo → Añadir archivos (Ctrl+O) añade a la biblioteca. Importar carpeta
(Ctrl+Shift+O), también disponible en CARPETA, busca audio recursivamente en un
worker. Procesa lotes en Qt, conserva rutas al ordenar/filtrar y omite duplicados.
No sigue enlaces simbólicos por defecto. Se pueden arrastrar archivos o carpetas.
La biblioteca muestra errores reales de lectura; cargar una carpeta no analiza
automáticamente el BPM de todos sus archivos. Cargar deck A/B abre el selector
correspondiente. Archivo → Salir (Ctrl+Q) cierra workers y salida de audio.

Archivo → Explorar discos y carpetas (Ctrl+E) abre **Discos**: selecciona una
unidad/carpeta en el árbol para listar sus audios. «Subcarpetas» amplía ese listado;
la vista **Colección** reúne lo añadido durante la sesión. Escaneo y metadata se
leen en segundo plano, sin modificar los archivos.

Archivo → Analizar carpeta (Ctrl+Shift+A) o el botón de análisis inicia la cola.
Muestra progreso, BPM, duración, nota dominante y errores. Pausar espera al archivo
actual; Cancelar detiene el análisis. No bloquea cargar A/B. Los resultados válidos
se guardan en SQLite local y se reutilizan al cargar. Si cambian tamaño/fecha del
archivo o parámetros del análisis, se vuelven a calcular. No modifica etiquetas.

Archivo → **MIX** (Ctrl+M) muestra tu orden manual. Arrastra temas desde la tabla
o el Explorador, o usa «Añadir a MIX». Reordena filas arrastrándolas; puedes repetir
una canción. Buscar filtra la vista sin ordenar tu sesión. Cargar A/B respeta la
fila seleccionada. Quitar elimina la entrada de MIX; el archivo se conserva.
La lista y su orden se recuperan al reiniciar; las rutas ausentes muestran error.
El arrastre externo se acepta como copia incluso si el origen propone mover;
importar a colección/MIX o cargar un deck conserva los archivos de origen.

Al cargar un tema nuevo se conservan las posiciones conocidas de GAIN, HIGH, MID,
LOW, pitch, volumen y Filter/FX, también al salir de Stems. La aplicación no puede
leer posiciones de hardware que la controladora todavía no haya enviado.

## Luces, platos y cambio directo de FX

El plato A queda en el extremo izquierdo y el B en el derecho, con el mezclador
en el centro. El deck B refleja la disposición del A. Las ondas se mantienen
juntas arriba para compararlas; no se invierten numeración ni acciones MIDI.

Elige un efecto en la lista situada encima de cada tecla FX1–FX4 y actívalo con
la tecla correspondiente. ON/OFF y luz indican selección real. Las listas ofrecen
los ocho procesadores implementados; no son nombres decorativos ni plugins que
haya que instalar. La rueda sobre una lista cerrada no cambia el efecto.

Al cambiar asignación se apagan los efectos y se centran los mandos. Si eliges uno
ya asignado a otro slot, ambos intercambian su asignación y las listas se actualizan.
QSettings conserva los cuatro efectos entre sesiones. El menú Asignar FX sigue
disponible como acceso adicional. Fijar/Mantener y cantidad A/B conservan su función.

Los bancos apagados son negros/neutros; el seleccionado ilumina la membrana de
su tecla. Los pads Hot Cue vacíos no emiten color. Al guardar se iluminan rojo,
rosa, azul, amarillo, verde, magenta, cian y violeta según slot; borrar los apaga.
El texto cambia de contraste en colores claros. No se simulan destellos de BPM.
Esto cambia la UI: no acredita control RGB físico de los pads de la Hercules.

La píldora neón se integra en la marca y el icono de aplicación. SVG e ICO de
varios tamaños están en themes/assets. El EXE anterior conserva sus recursos:
la compilación de esta revisión sigue suspendida.
