# Estudio de interfaz: VirtualDJ, Serato y PILLDJ

Consulta: 19/12/2026. Estado: propuesta para aprobación; no aplicada al runtime.
Petición: investigar ambas interfaces por Internet y hacer una interfaz parecida.

Actualización posterior del usuario: referencia principal VirtualDJ, acabado
físico para decks y controles, tema oscuro y neón. La propuesta Equilibrada de
este estudio queda como comparación inicial. Dirección vigente y ampliación
funcional: [consola neón y modos de mezcla](2026-12-19-modos-mezcla.md).

La decisión más reciente fija **Hercules DJControl Inpulse 500** como referencia
principal de distribución física de controles. VirtualDJ/Serato siguen siendo
referencias de software. Ver [dirección vigente](2026-12-19-inpulse-500.md).

## Fuentes oficiales y observaciones

**VirtualDJ.** Organiza decks, mixer, ondas y navegador, con varias distribuciones
en su galería. El manual diferencia señal, posición de reproducción y rejilla
de beats; la onda puede desplazarse bajo una referencia de posición.
[Interfaz](https://virtualdj.com/manuals/virtualdj/interface.html),
[galería](https://virtualdj.com/products/virtualdj/screenshot.html),
[onda rítmica](https://virtualdj.com/manuals/virtualdj/interface/topsection/rhythmwave.html).

**Serato.** Ofrece distintas prioridades de pantalla: ondas, datos de decks o
biblioteca. La onda completa y la de detalle cumplen funciones diferentes.
Sus colores espectrales expresan frecuencia. La biblioteca admite columnas
configurables, redimensionables y ordenables.
[Vistas](https://support.serato.com/hc/en-us/articles/225122768-Display-Modes),
[overview](https://support.serato.com/hc/en-us/articles/224969227-Track-Overview-Display),
[biblioteca](https://support.serato.com/hc/en-us/articles/14359483189135-Navigating-and-Managing-your-Library),
[galería y funciones](https://serato.com/dj/pro).

Estas fuentes describen opciones del producto público; la disponibilidad puede
depender de vista, hardware y edición. No se fija aquí un número de versión.
No se instalaron ni ejecutaron esos programas. URLs y límites de acceso a
imágenes: [references/README.md](references/README.md).

Mi valoración: la disposición de mesa facilita acceder con ratón a mezcla y
transporte; dar más espacio a ondas y biblioteca favorece observar la música y
elegir la siguiente pista. Son criterios propios para nuestro diseño, no una
atribución de un único layout a cada marca.

## Comparación para decidir

| Decisión | Enfoque de mesa | Enfoque de ondas | Recomendación propuesta |
|---|---|---|---|
| Área principal | Decks y mixer | Ondas y biblioteca | Dos decks compactos y mixer central. |
| Jog | Grande | Reducido | Tamaño medio y gesto actual de pitch. |
| Mezcla | Bloque central completo | Controles reducidos | EQ, volumen y crossfader agrupados. |
| Ondas | Junto a decks o banda compartida | Banda amplia | Banda compartida en la primera distribución. |
| Biblioteca | Parte inferior | Parte inferior ampliable | Tabla, búsqueda y divisor ajustable. |
| Identidad | Controles agrupados | Información musical destacada | Tema propio grafito y acentos A/B. |

## Distancia respecto al código actual

Se revisaron `ui/main_window.py`, `ui/waveform.py`, `ui/power_meters.py`,
`ui/layout.py` y la captura nativa `verification/exe-runtime.png`.

- A y B ya existen y los controles actúan sobre audio real.
- Volumen y EQ están dentro de cada deck; el crossfader ocupa otra fila.
- La waveform actual representa la pista completa; faltan detalle con
  desplazamiento, marcador móvil y rejilla de beats.
- El medidor actual es un historial RMS; puede presentarse como barra de nivel
  conservando el origen real de datos.
- La playlist es una lista de rutas, sin tabla ni búsqueda.
- Hay cargador QSS, pero falta un tema distribuido. QPainter utiliza colores
  que también habría que centralizar.
- QSettings conserva ventana; el diseño con divisores necesita guardar sus
  posiciones. La composición actual aprovecha poco las pantallas pequeñas.
- SYNC ajusta tempo estimado; no alinea beats. Hot Cue, loops y preescucha
  independiente requieren trabajo funcional específico.

El salto requiere reorganizar widgets y navegación, además de aplicar estilos.

## Tres distribuciones

1. **Equilibrada — recomendada.** Ondas compartidas arriba; A, mixer y B en el
   centro; biblioteca debajo. Punto de partida para uso mixto.
2. **Mesa clásica.** Jogs y controles más grandes; cada deck conserva su vista
   de pista. Orientada al manejo con ratón y teclado.
3. **Ondas.** Mayor protagonismo a ondas y biblioteca; decks compactos y menos
   controles. Tiene más sentido si se usa una controladora.

La propuesta visual usa solo la fixture real de ocho segundos de la verificación
anterior: BPM estimado 120.1853 y nota dominante A. B permanece vacío. Es una
vista pausada sin reproducción ni conexión al motor. No se fabrican canciones,
carátulas, beatgrids ni estados de hardware. No se incorporan logos, skins o
assets de las otras aplicaciones al producto.

## Plan propuesto, pendiente de aprobación

### Contexto y cumplimiento

Objetivo: interfaz DJ legible y coherente con el motor que funciona.
Se mantienen PyQt6, pyqtgraph y dependencias instaladas. NO FAKE exige que
metadatos ausentes se muestren como desconocidos y que cada control de la
aplicación actúe realmente. El callback conserva las restricciones de ausencia
de locks, I/O y análisis.

La skill [plan](C:/Users/INdaHouse/.agents/skills/plan/SKILL.md) exige:
«No implementes nada hasta que el usuario apruebe el plan».
Este estudio y su propuesta visual no modifican la aplicación ni constituyen
aprobación para implementarla.

### Primera fase

| Paso | Archivos previstos | Resultado verificable |
|---|---|---|
| Tema y medidas | `config.json`, `themes/default.qss`, `ui/skins.py`, `ui/jog_wheel.py`, controles QPainter | Paleta, tipografía, espaciado y acentos centralizados. |
| Distribución elegida | `ui/main_window.py`, posible `ui/mixer_widget.py` | Reorganizar controles existentes, agrupar mixer y retirar del flujo las opciones sin función. |
| Biblioteca básica | Nuevo `ui/library.py` y `ui/main_window.py` | Tabla de archivo/duración/BPM/nota, búsqueda y carga explícita en A/B. |
| Presentación de señal | `ui/waveform.py`, `ui/power_meters.py` | Vista completa con marcador de posición y barras RMS en dBFS sobre datos reales. |
| Adaptación y persistencia | `ui/layout.py`, `ui/main_window.py` | Divisores ajustables y restauración QSettings; pantalla acordada con el usuario. |
| Verificación y entrega | Tests, `utils/verification.py`, spec si procede, README/memory/log | Regresiones, lint, build, prueba nativa de EXE y capturas. |

La biblioteca presenta únicamente metadatos disponibles y análisis reales.
No presupone artista ni tonalidad fiable. La búsqueda inicial actúa sobre
archivos incorporados; catálogo persistente y escaneo masivo serían otro alcance.

### Ampliaciones para otra fase

- Onda de detalle con desplazamiento y escala ajustada al pitch.
- Colores espectrales calculados a partir de audio: un acento decorativo por
  deck no equivale a análisis de frecuencias.
- Beatgrid, edición de beats, sincronización de fase, loops y Hot Cues reales.
- Rack de FX conectado, preescucha por otra salida y validación de controladoras.
- IA/stems continúa fuera de alcance según AGENTS.md.

Estas ampliaciones requieren aceptación explícita. No se ofrecerán botones
operativos para funciones que todavía no existan.

### Impacto y riesgos

La propuesta reutiliza el motor corregido y concentra cambios en presentación,
selección de archivos y persistencia. Conservar los contratos de decks y acciones
reduce el riesgo para audio y controladores. Cambios pequeños y verificables
permiten avanzar sin añadir dependencias.

Riesgos: perder conexiones Qt al mover controles, mostrar datos de otro deck,
alterar la identidad del archivo al filtrar y recortar controles con escalado
Windows. Se cubrirán con pruebas y uso real. Prioridades y alcance finales
pertenecen al usuario.

### Verificación de la primera fase

- Distribución y pantalla elegidas por el usuario; se propone comprobar
  1280×720 y 1920×1080 con escalado Windows.
- Carga A/B, PLAY/PAUSE/CUE, pitch/jog, volumen/EQ y crossfader conservan su
  comportamiento y el deck correcto.
- Buscar y ordenar no cambia qué archivo se carga.
- Marcador y medidores corresponden al audio; vacío, error y análisis pendiente
  tienen estados visibles y honestos.
- Divisores y geometría restauran sin controles inaccesibles.
- Regresiones anteriores y nuevas significativas en verde, Ruff check/format,
  PyInstaller correcto, EXE con audio real sin errores/underflows en la prueba
  acordada y review independiente APPROVE antes de declarar «Listo».

## Verificación de este estudio

- Validador estático visualize y `node --check` correctos.
- Contenido de los tres diseños ejecutado en Chrome headless ya instalado.
  Los botones de reproducción permanecen deshabilitados en la propuesta.
- Geometría y capturas: `verification/design-check.json` y `verification/dj-*.png`.
- El carrusel y los controles de diseño pertenecen al visor de conversación;
  el navegador local comprobó el contenido de cada diseño.
- No se ejecutó otro build: no se modificó el runtime.

## Decisiones pendientes

Elegir distribución, uso principal (ratón/teclado o controladora), tamaño de
pantalla y aprobar el alcance de la primera fase. Una preferencia estética
no autoriza por sí sola las funciones de fases posteriores.
