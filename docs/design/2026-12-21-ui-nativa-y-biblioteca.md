# PILLDJ: revisión de UI, lenguajes y biblioteca

Fecha: 21/12/2026. **Plan aprobado por el usuario; implementación por fases.**

La revisión inicial usa código, documentación, capturas e informes locales y fuentes
oficiales consultadas por Internet. No se ha iniciado PILLDJ para esta revisión,
repetido una sesión de audio, instalado dependencias ni compilado durante esa
revisión. Tras «ME PARECE BIEN. EL PLAN. EMPIEZA», se implementan y verifican los
primeros bloques desde fuentes. Resultados nuevos al final de este documento.

## 1. Contexto y decisiones del usuario

Se pide conservar el acabado físico oscuro/neón de la Inpulse 500, evaluar una
UI más ligera y otros lenguajes, y hacer mucho más visible la lista de canciones
sin encoger ni redistribuir los mandos de la consola.

Durante esta revisión el usuario ha confirmado la siguiente opción:

> Sí; al cerrarla, la consola queda exactamente igual.

La confirmación responde a permitir que una biblioteca desplegable cubra
temporalmente parte de la consola. **Esta decisión visual está confirmada; no
equivale a aprobar una reescritura, dependencias o compilaciones.**

Se conservan los requisitos existentes:

- Ventana principal siempre maximizada; ondas juntas arriba; platos a los lados.
- Píldora iluminada, versión desde la identidad existente, materiales y neón.
- Los mismos cuatro mandos GAIN/HIGH/MID/LOW por deck en todos los modos EQ.
- Ocho pads por deck; Hot Cue de colores, LOOP celeste, SLICER azul violeta y
  SAMPLER según estado real. AUTOLOOP separado, hasta 32 beats.
- Cuatro botones FX centrales, efectos reasignables, mantener/fijar y OFF.
- Cargar otra canción conserva los valores de mezcla y las últimas posiciones
  recibidas de los potenciómetros; la UI no recentra ni cambia modos por cargar.
- Discos/carpetas, análisis real con caché, MIX persistente y orden manual.

La ruta canónica es `D:\PROJECTS\PILLDJ`. `VIRTUALIADJ` es compatibilidad histórica.

## 2. Cumplimiento de AGENTS.md

Reglas aplicables de [AGENTS.md](../../AGENTS.md) y de las
[reglas globales](C:/Users/INdaHouse/.agents/AGENTS.md):

> El usuario dirige alcance, diseño, dependencias y prioridades.

> Para funcionalidad nueva no trivial, presentar un plan y obtener aprobación
> antes de implementarla.

> No instalar paquetes, modelos o skills sin autorización explícita.

> Audio thread: sin locks, I/O, logging ni análisis de archivos en el callback.

El documento compara y recomienda; la selección final pertenece al usuario.
LOCAL-FIRST, NO FAKE y la bitácora siguen siendo obligatorios. Un prototipo visual
solo acreditará lo que conecte y verifique con datos reales. Las señales generadas
seguirán identificadas como fixtures de prueba, fuera de producción.

La compilación permanece suspendida. Una futura autorización debe distinguir
compilar un prototipo de desarrollo de generar/distribuir otro EXE de PILLDJ.
Este plan no levanta ninguna de las dos restricciones.

## 3. Hallazgos sobre el estado actual

### Código y límites arquitectónicos

| Área revisada | Hallazgo y consecuencia |
|---|---|
| `ui/main_window.py` | 1.099 líneas: ventana y también carga, resultados, controladores y coordinación. Cambiar solo el pintado no separa estas responsabilidades. |
| `ui/fx_launcher.py` | Posee reglas de asignación, intercambio de efectos, pulsaciones y cantidad. Es estado del producto que debe compartirse entre vistas, no duplicarse en cada frontend. |
| `audio/remote_engine.py` | El audio ya vive en otro proceso. El cliente hereda de `AudioEngine` y conserva Deck/DSP y referencias a las pistas; aún no es un cliente ligero independiente del lenguaje. |
| `audio/remote_protocol.py` | Usa `pickle`, clases Python, identidad de objetos y SharedMemory. C++ o Rust no pueden conectarse directamente como sustitutos de PyQt. |
| `audio/remote_state.py` | Proyecta estado sobre objetos Deck y accede a campos privados. Hace falta un contrato explícito de comandos y estado para desacoplarlo. |
| `main.py` y controladores | El MIDI entra por una señal Qt de la ventana. Una UI ocupada puede retrasar la entrega del gesto, aunque el proceso de audio siga reproduciendo. |
| `ui/library.py` / `ui/file_workspace.py` | Mezclan modelos Qt, navegación, coordinación de workers y persistencia. Los servicios deben poder funcionar sin widgets. |
| `ui/layout.py` | QSettings mezcla estado de presentación y preferencias funcionales. Exportar las preferencias sin depender de blobs de geometría de Qt. |
| Datos / recursos | Se pueden reutilizar caché SQLite, MIX, Hot Cues, mappings JSON, branding, paleta y assets. La pintura QPainter, widgets y QSS no se trasladan literalmente a QML o Slint. |

El protocolo actual es privado entre procesos propios: no se ha encontrado aquí
un requisito de exponerlo por red. El nuevo frontend tampoco necesita un servidor
HTTP ni enviar audio PCM continuamente para pintar.

La propiedad actual de las muestras produce una copia inicial para SharedMemory;
no se copian pistas completas por bloque. Sacar las muestras y las copias de
Deck/DSP de la futura UI puede reducir memoria, pero el ahorro real debe medirse
incluyendo backend, audio y análisis, sin contar dos veces páginas compartidas.

### Distribución y equipo detectados

La [captura final existente](../../verification/pilldj-source-final.png) muestra
solo unas tres filas completas. La consola, las dos barras de biblioteca, la
cabecera y comandos globales compiten por altura. Parte de los comandos FX/SETUP
está añadida a la barra de biblioteca aunque no pertenece al listado.

El inventario ejecutado el 21/12 detecta:

- `2470W`: 1920×1080; área disponible 1920×1032; 60 Hz informados.
- `22W_LCD_TV`: 1920×1200; área disponible 1920×1152; 59,885 Hz informados.
- PyQt 6.11.0, runtime Qt 6.11.2. La versión de compilación de Qt informada por
  PyQt es 6.11.0; no confundirla con la versión cargada en ejecución.
- Rust estable para Windows MSVC, Cargo, CMake, Build Tools de Visual Studio
  2019/2022 y SDK .NET 9.0.302 ya presentes.
- `cl`, `qmake`, `qml` y `ninja` no están en este PATH. Eso no demuestra que falte
  MSVC; sí falta comprobar el SDK nativo de Qt, módulos y entorno de compilación.

Evidencia reproducible de inventario y huellas de los archivos revisados:
[JSON de revisión](../../verification/2026-12-21-ui-review-inventory.json).
Detectar dos pantallas no implica que ambas estén libres o que el usuario quiera
dedicarlas a PILLDJ; no se moverán ventanas automáticamente.

### Medidas ya disponibles, no repetidas en esta revisión

Origen: [pilldj-source-final.json](../../verification/pilldj-source-final.json),
20/12/2026, salida física Realtek WASAPI y fixtures identificadas de prueba.

| Medida histórica | Resultado |
|---|---:|
| Bloque de audio | 256 frames / 5,805 ms |
| Callback p95 / máximo | 3,831 / 5,486 ms |
| Underflows en esa pasada | 0 sobre 2.277 callbacks |
| Control encolado → callback p95 | 15,085 ms |
| Ciclo del puente p95 | 15,616 ms |
| Temporizador UI p95 | 76,605 ms |
| Latencia de salida informada por el driver | 23,492 ms |

Otra pasada final tuvo callback p95 2,676 ms, controles 4,887 ms y temporizador
UI 45,84 ms. La carga externa y la variabilidad importan. La última prueba usa
prioridad normal para el análisis; producción conserva BELOW_NORMAL. No es una
comparación controlada entre lenguajes ni una medida de fotogramas presentados.

El perfil `files-mix-ui-profile.pstats` es anterior a las últimas optimizaciones:
orienta dónde investigar, pero no permite atribuir el retraso actual a un único
widget. Cambiar de UI tampoco elimina los 23,492 ms informados por ese driver.

Las últimas comprobaciones registradas son 201 tests completos y, tras cambios
posteriores, 32 dirigidos; no se han vuelto a ejecutar hoy. Sigue pendiente el
review independiente APPROVE y la certificación de escucha/hardware prolongada.

## 4. Opciones de lenguaje y framework

La ligereza depende del dibujo, cantidad de objetos, modelos, copias, frecuencia
de trabajo e IPC. No se puede prometer un porcentaje de RAM/CPU por cambiar de
lenguaje. Se compara siempre el conjunto completo de procesos y funciones.

| Opción | Lenguaje de lógica / UI | Ventaja para PILLDJ | Coste o límite | Papel propuesto |
|---|---|---|---|---|
| Mantener Widgets | Python / PyQt6 y QPainter | Máxima reutilización; sirve de referencia funcional | Continúan la coordinación y pintura Python que deben medirse | Baseline y alternativa si migrar no mejora lo suficiente |
| Qt Quick con host Python | Python / QML | Permite probar otro render sin cambiar todo el host | Sigue habiendo Python en frontend; separar servicios continúa siendo necesario | Paso intermedio opcional, no otra UI permanente |
| **Qt Quick con host C++** | **C++ / QML** | Buen encaje para conservar aspecto, modelos de tabla, ventanas y controles personalizados | Mantiene Qt, requiere SDK nativo y portar widgets; no garantiza menor distribución | **Candidato principal por equilibrio entre migración y resultado** |
| **Slint** | **Rust / lenguaje declarativo Slint** | Candidato para eliminar Qt/Python de la UI y controlar dependencias | Rehacer controles/modelos; demostrar tablas, arrastre, accesibilidad y varios monitores | **Comparación si reducir huella es prioridad** |
| JUCE | C++ / componentes JUCE | Entorno orientado a aplicaciones de audio y MIDI | Portado amplio de UI; más alcance si también se cambia el motor | Alternativa si se decide una etapa futura de audio nativo |
| WinUI 3 | C# o C++ / XAML | Integración nativa Windows | Rehacer el acabado físico; SDK/runtime y consumo por medir | Alternativa válida, fuera de la primera comparación |
| Tauri | Rust / HTML, CSS y TypeScript | Flexibilidad visual y herramientas web | En Windows usa WebView2; no elimina el motor web ni garantiza menor RAM | Menor prioridad para el objetivo actual |

Qt Quick tiene un scene graph acelerado y caminos de render con hilo dedicado;
QML describe la interfaz y C++ puede alojar su lógica sin intérprete Python en el
frontend. [Arquitectura de render de Qt Quick](https://doc.qt.io/qt-6/qtquick-visualcanvas-scenegraph.html).
La tabla permite reutilizar delegados visibles; disco, búsqueda y ordenación
seguirán necesitando trabajo acotado y asíncrono.
[TableView](https://doc.qt.io/qt-6/qml-qtquick-tableview.html).

El prototipo Qt debe abrir una ventana Quick completa. `QQuickWidget` añade una
pasada de render fuera de pantalla y deshabilita el render loop con hilo; no es
un atajo con las mismas propiedades de rendimiento.
[QQuickWidget](https://doc.qt.io/qt-6/qquickwidget.html).

Slint separa backend de ventana y renderer. Para evaluar una alternativa sin Qt
se seleccionará explícitamente Winit, evitando incluir el backend Qt. El renderer
GPU —por ejemplo FemtoVG sobre WGPU o Skia— se elegirá por compatibilidad y medida
en Windows, no por el nombre del framework.
[Backends](https://docs.slint.dev/latest/docs/slint/guide/backends-and-renderers/backends_and_renderers/),
[Winit y renderers](https://docs.slint.dev/latest/docs/slint/guide/backends-and-renderers/backend_winit/).

JUCE ofrece GUI, audio y MIDI en C++; su valor crece si se aprueba una evolución
del motor. No hace falta introducirlo para conservar el motor Python actual.
[Funciones de JUCE](https://juce.com/features/).
WinUI 3 admite C#/C++ y XAML sobre Windows App SDK.
[WinUI 3](https://learn.microsoft.com/en-us/windows/apps/winui/winui3/).
Tauri utiliza WebView2 basado en Chromium en Windows.
[Webviews de Tauri](https://tauri.app/reference/webview-versions/).

Antes de descargar cualquier SDK/crate: inventario exacto, versión, dependencias
transitivas, licencia y aprobación. Qt distingue licencias/módulos; Slint tiene
alternativas con condiciones de atribución. No asumir licencia única para toda
dependencia ni decidir el modelo de distribución de PILLDJ en esta revisión.
[Licencias Qt](https://doc.qt.io/qt-6/licensing.html),
[licencia Slint publicada](https://www.slint.dev/agreements/slint-royalty-free-license.pdf).

**Recomendación propuesta:** comparar la UI actual con una muestra funcional
equivalente de C++/QML. Si el usuario autoriza la comparación entre lenguajes,
añadir Rust/Slint sobre el mismo contrato. Elegir un solo frontend después de
medir; no mantener dos reescrituras completas ni cambiar audio y UI a la vez.
Si ambas alternativas no justifican su coste, conservar y optimizar PyQt.

## 5. Biblioteca más visible sin alterar la consola

### Opción principal: desplegable confirmada por el usuario

Una capa de biblioteca se abre dentro de la ventana maximizada mediante un botón
visible y un atajo configurable. Ocupa una parte amplia de la consola mientras
se busca o prepara el mix. Al cerrarla se revela la misma consola, con idéntica
geometría, valores, controles y estado. No se modifica el splitter para simular
que los decks conservan su tamaño.

Comportamiento propuesto para revisar antes de implementar:

- Barra única con búsqueda, Discos/Colección/MIX, análisis y carga A/B. Ajustes
  menos frecuentes en un menú, conservando accesos y estados existentes.
- Árbol de carpetas junto a una tabla amplia, con anchuras persistidas; nombres
  largos con elipsis y tooltip. Tamaño de letra legible sin reducirlo para ganar filas.
- Estado de transporte y destinos A/B visibles en la zona superior mientras la
  capa está abierta. El audio y el MIDI siguen activos.
- Botón claro para cerrar; Escape cuando no haya una operación de edición que
  deba cancelarse primero. Política de cierre tras cargar configurable y visible.
- Arrastrar a MIX copia la referencia, no mueve el archivo de disco. Reordenar
  MIX conserva IDs, duplicados y orden manual; ordenar una vista no destruye el mix.
- La capa captura sus clics: no debe activar por transparencia un pad o fader
  situado debajo. Foco/teclado no dejan un Roll, scratch o FX momentáneo retenido.
- La apertura es inmediata desde modelos existentes: no releer el disco ni
  reconstruir toda la colección en el gesto de abrir.

Esta opción cubre controles temporalmente; no promete que todos permanezcan
visibles a la vez. Es exactamente la concesión que el usuario ha aceptado.

**No depende de cambiar de lenguaje.** Tras aprobar el bloque de implementación,
se puede validar primero en la UI PyQt actual, reutilizando su biblioteca. Así se
resuelve la visibilidad y se comprueba la interacción antes de pagar el coste de
una migración. La capa es presentación; no debe duplicar modelos ni reglas de MIX.

### Alternativa opcional: biblioteca/MIX en la segunda pantalla

La misma biblioteca puede separarse en una ventana sin duplicar motor, puertos
MIDI, análisis ni modelo MIX. La consola principal continúa maximizada y todos
los controles se ven simultáneamente. Al desconectar la segunda pantalla,
reubicar únicamente la biblioteca dentro de una pantalla disponible.

La selección de pantalla y modo será explícita. Las frecuencias distintas de
ambos monitores deben entrar en la prueba de render; dos ventanas no garantizan
el mismo comportamiento de sincronización que una.

### Mejora de la franja compacta

Cuando la capa está cerrada puede mantenerse la lista inferior actual con una
sola barra, menos márgenes vacíos y comandos globales fuera de las filas de
archivos. No se suprimen funciones: FX/SETUP pueden accederse desde el menú
superior, dejando los cuatro selectores y mandos físicos en el mezclador.
El aumento de filas será moderado y se medirá; ampliar mucho un listado fijo en
la misma superficie exige cubrir, desplazar o reducir otra región.

## 6. Arquitectura propuesta antes de una UI nativa

```mermaid
flowchart LR
    M[Inpulse 500: mapping JSON verificado] --> B[Backend local Python: comandos y servicios]
    U[Frontend elegido: C++ QML o Rust Slint] <-->|Protocolo local versionado| B
    L[Biblioteca desplegable o segunda pantalla] --> U
    B --> W[Carga, análisis, caché y MIX]
    B --> P[Puente Python de audio existente]
    P --> A[Proceso de audio: Deck y DSP actuales]
    A --> O[Salida física]
    A -->|Estado real| P
    P --> B
```

No añadir un backend adicional redundante: extraer en un proceso local las
responsabilidades que hoy aloja el proceso de UI. El backend será propietario
del hijo de audio, la controladora y los servicios; el frontend no importará
numpy/scipy ni mantendrá otra copia de los Deck completos.

El contrato tendrá versión, capacidades, ID de solicitud, revisión de estado,
identidad/generación de pista y tokens de gestos. Distinguir recepción de comando
de aplicación confirmada por el motor. Rechazar mensajes inválidos y resultados
de cargas anteriores; conservar contexto de errores y cancelación.

Primera opción de transporte: conexión local privada o named pipe, con mensajes
de control JSON acotados y enmarcados. Definir permisos de usuario/sesión, límites,
validación y cierre. No publicar `pickle` a clientes externos. El protocolo Python
actual puede mantenerse temporalmente dentro del backend como adaptador privado.

Separar comandos fiables de telemetría que admite sustituirse por el último
estado. Pulsar/soltar, cargar, CUE y pasos de encoder conservan orden y no se
descartan silenciosamente. Solo coalescer valores absolutos cuando no atraviesen
una barrera de gesto/carga. No acumular snapshots viejos ni bloquear audio esperando UI.

El backend entrega metadatos, beatgrid real y ondas resumidas con niveles de
detalle; PCM/stems completos permanecen en sus propietarios de audio/carga.
Si se necesita memoria compartida de ondas, definir formato binario, revisión,
vida útil y confirmación de retirada. La UI pinta desde reloj y estado confirmados;
al perder conexión no inventa beats, medidores ni avance.

El MIDI irá a acciones semánticas del backend, no a cambios en widgets. La UI
reflejará el resultado, y ratón/teclado usarán las mismas acciones. Mantener una
única apertura por puerto y los mappings JSON verificados; un replay no acredita
una nueva prueba física. Sin mensaje real no se conoce mágicamente la posición
de un potenciómetro al conectar; se conservan los últimos valores conocidos.

Definir propietario/supervisor, reconexión y cierre antes de retirar Qt: una
vista bloqueada o cerrada por fallo no debe detener el audio accidentalmente ni
dejar procesos huérfanos. Cierre normal solicita parada y confirma liberación.
Evitar dos motores activos al cambiar de frontend; ensayar también la caída del
backend y liberación de gestos de una sesión anterior.

## 7. Implementación por fases y archivos afectados

El usuario ha aprobado el plan e indicado comenzar. Las fases funcionales siguen
el orden acordado; elegir frontend definitivo, descargar dependencias y compilar
mantiene las decisiones explícitas descritas abajo. Las carpetas nuevas son
propuestas mientras no se indique su implementación.

1. **Establecer baseline y restauración.** Registrar huellas, versiones, ajustes,
   MIDI disponible y copia de datos antes de cambiar código. Medir UI actual con
   los mismos archivos, FX, tamaño de colección, monitores y carga que usarán los
   candidatos. Separar carga normal, análisis y estrés externo.
   Archivos: `verification/`, `utils/verification.py`, `docs/verificacion.md`.
   Salida: informe comparable con coste por proceso y tiempos de cada tramo.

2. **Validar la biblioteca desplegable en PyQt.** Reutilizar la biblioteca y los
   modelos existentes dentro de una capa, sin redimensionar la consola. Consolidar
   las dos barras y probar foco, cierre, carga A/B, navegación y orden MIX. La
   ventana de segunda pantalla es opcional, no requisito de este primer bloque.
   Archivos: `ui/main_window.py`, `ui/library.py`, `ui/file_workspace.py`,
   `ui/layout.py`, `config.json`, regresiones de interacción y capturas.
   Salida: listado más visible y diseño validado aunque después no se migre.

3. **Definir contrato y extraer lo necesario para comparar.** Diseñar el contrato
   completo, pero implementar primero una superficie acotada: ciclo de vida,
   carga, transporte, estado/ondas reales, GAIN/FX representativos y consulta de
   biblioteca. Reutilizar DSP y persistencia. Extraer sus reglas de los widgets;
   no reescribir todo el backend antes de demostrar una mejora útil. Conectar las
   funciones migradas de PyQt al adaptador y mantener un único propietario.
   Archivos: nuevos `backend/` y `protocol/`; `main.py`, `ui/main_window.py`,
   `ui/fx_launcher.py`, `ui/file_workspace.py`,
   `ui/library.py`, `controllers/manager.py`, `audio/remote_engine.py`,
   `audio/remote_state.py`, `tests/`. Revisar el alcance exacto tras especificar la API.
   Salida: superficie funcional para comparar, con MIDI independiente de Qt para
   las acciones extraídas. El resto de acciones no se declara migrado todavía.

4. **Comparar una muestra funcional equivalente.** Tras aprobar herramientas,
   dependencias y compilación limitada, implementar C++/QML; añadir Rust/Slint si
   se aprueba el contraste. Dos ondas, dos decks, medidores, interacción de jog,
   un conjunto representativo de FX/pads y tabla con datos reales, sobre el mismo
   backend. Mantener dimensiones/materiales comparables: un mockup vacío no sirve.
   Archivos: propuesta `frontend-qt/`, opcional `frontend-slint/`, contratos y
   fixtures de QA identificados en `verification/`.
   Salida: informe medido y capturas; el usuario elige continuar, cambiar o conservar PyQt.

5. **Probar la biblioteca en el candidato elegido.** Trasladar el comportamiento
   ya revisado, añadir desplegable y validar
   que la consola no cambia; revisar barra compacta, foco, destinos A/B, MIX y
   tabla. La ventana separada es un subbloque opcional, sujeto a elección del usuario.
   Archivos: frontend elegido, servicios de biblioteca y preferencias de layout;
   `tests/` y evidencia `verification/`.
   Salida: validación visual y funcional antes del portado de toda la consola.

6. **Completar servicios y migrar la consola por bloques.** Extraer las reglas
   restantes con regresiones, evitando dos dueños del mismo estado.
   Transporte/ondas/jogs; GAIN/EQ/faders;
   Hot Cue/Loop Roll/AUTOLOOP/Slicer/Sampler; FX reasignables; análisis y gestión
   de archivos. Cada bloque conserva valores, identidad y comportamiento del motor.
   Portar materiales y paleta desde `themes/`, `branding.json` y `config.json`;
   conservar el origen único de versión e identidad en el backend.
   Archivos: frontend elegido, servicios, configuración, migración de preferencias
   y regresiones. No incorporar DSP nuevo dentro de una tarea de portado visual.

7. **Verificar, documentar y decidir la transición.** Probar carga/cierre/fallos,
   sesión musical, Inpulse conectada y pantallas. Mantener retorno a la UI anterior
   hasta superar criterios. Retirar experimentos descartados solo con autorización;
   evitar mantener indefinidamente dos implementaciones de reglas de negocio.
   Archivos: `README.md`, `docs/`, `memory.md`, `log.md`, evidencias y, únicamente
   cuando se autorice, configuración de build/distribución.
   Salida: revisión independiente y decisión de entrega; no declarar build certificado
   mientras la compilación continúe suspendida.

No se estiman días ni megabytes sin completar contrato y muestra funcional.
El mayor riesgo de alcance está en extraer las reglas y portar controles, no en
cambiar la extensión de los archivos de UI.

## 8. Verificación y criterios de aceptación propuestos

Los objetivos siguientes son criterios a aprobar, no resultados conseguidos.

| Área | Comprobación |
|---|---|
| Apariencia | Comparación de capturas a igual resolución/DPI. Píldora, letras, negros, neón y todos los controles; geometría idéntica de consola antes/después de abrir biblioteca y al cambiar EQ. |
| Lista | Contar filas completas y anchuras legibles con el mismo tamaño de letra. Buscar, navegar y arrastrar sin perder selección ni orden MIX. Tabla grande solo con elementos visibles y trabajo de datos por lotes. |
| Fluidez | Medir presentación de frames, además de timers y CPU. Objetivo inicial para pantalla de ~60 Hz: p95 ≤16,7 ms y p99 ≤33,3 ms en carga DJ normal definida. Si no se alcanza, registrar causa y revisar coste antes de migrar. |
| Entrada | Marcas temporales desde recepción UI/MIDI hasta aplicación en audio, separadas del driver. Sin pérdidas de flancos/gestos; comparar p95/p99 con baseline equivalente y separar ensayo físico de replay. |
| Audio | Sesión propuesta de al menos 30 minutos con reproducción, carga, búsqueda y FX; cero underflows en ese ensayo, buffers finitos y continuidad. Registrar máximos y carga: un ensayo sin fallos no garantiza tiempo real duro. |
| Memoria / consumo | CPU por proceso y total, private bytes, memoria compartida aparte, GPU/VRAM, reposo y reproducción. Considerar memoria del backend y HTDemucs cuando se use, no solo el EXE visual. |
| IPC | Órdenes repetidas, ráfagas de jog/pitch, carga seguida de release antiguo, cola saturada, reconexión y mensajes inválidos. Sin esperas o I/O nuevos en callback. |
| Datos | Hot Cues, caché, MIX con duplicados y preferencias sobreviven al cambio. Archivos ausentes/NaN/Inf/cancelación no dañan el estado ni el audio activo. No convertir QSettings opacos en preferencias inventadas. |
| Hardware | Probar Inpulse real: PLAY/CUE/SYNC, FX pulsar/soltar, filtros, pitch/faders/jogs y controles verificados. Los bancos/encoder sin captura específica siguen pendientes hasta evidencia real. |
| Ventanas | Dos pantallas actuales, frecuencias distintas, DPI 100/125/150 %, desconexión de la secundaria, foco y suspensión. Ninguna ventana inaccesible ni modificación involuntaria de consola. |
| Fallos | Bloquear/cerrar frontend, caída de audio/backend y reinicio; estado honesto, gestos liberados, recursos SharedMemory/puertos cerrados y ausencia de motores duplicados. |

Mantener la suite Python y el lint del proyecto. Añadir tests significativos al
contrato/servicios antes de cambiar su comportamiento. El frontend elegido tendrá
su propio lint/build/tests, con comandos fijados al escoger herramientas, sin
introducir dependencias de testing sin autorización.

Comandos Python existentes, para ejecutar durante la implementación autorizada:

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
ruff check --no-cache main.py audio controllers ui utils tests
ruff format --check main.py audio controllers ui utils tests
.\venv\Scripts\python.exe -m pip check
```

Ampliar la lista Ruff a los nuevos paquetes cuando existan. Las pruebas nativas
con salida de audio y la compilación se ejecutarán por separado con su aprobación.
No hay repositorio Git/CI configurado: la vuelta atrás debe apoyarse en copia
verificada de fuentes/config/datos, sin inicializar Git ni borrar archivos por este plan.

## 9. Riesgos, límites e impacto

- **GPU compartida:** Qt Quick/Slint compiten con HTDemucs u otras aplicaciones.
  Comparar carga normal y GPU ocupada; cachear materiales/glows estáticos, evitar
  blur de pantalla completa y no animar componentes ocultos o detenidos.
- **Portado visual real:** reusar paleta/assets no conserva automáticamente
  tipografía, tacto de jog, foco, drag/drop o accesibilidad. La validación es por bloque.
- **Transición de estado:** librería separada, consola y hardware no pueden tener
  tres propietarios distintos de FX, MIDI o MIX. Una única autoridad de backend.
- **Beneficio por demostrar:** mantener una API y un frontend nativo tiene coste.
  La muestra debe demostrar mejora útil de fluidez/consumo o una ventaja funcional
  clara; si no, detener el portado. No se promete deuda cero sin evidencia.
- **Límites DJ existentes:** PFL independiente, key lock, SYNC continuo,
  hotplug/soft takeover, Automix y mapeo completo de hardware no aparecen al
  cambiar de UI. Figuran en [estado](../estado.md) y [deudas](../../log.md).
- **Fuera de este bloque:** reescribir DSP en C++/Rust, nuevos FX, nuevos modelos,
  plugins VST, drivers, red/cloud y un nuevo instalador. Son decisiones separadas.

La propuesta protege lo ya aprobado mediante backend compartido, validación
incremental y retorno a PyQt. Amplía la arquitectura, por lo que su coste y
prioridad quedan aceptados al aprobar este plan. Las ampliaciones, dependencias
y entrega conservan sus propios puntos de decisión.

## 10. Autorizaciones y decisiones restantes

- [x] Revisión del código, documentos y evidencia existente; inventario local.
- [x] Investigación de lenguajes/frameworks y alternativas de biblioteca.
- [x] Decisión visual del usuario: capa desplegable con consola intacta al cerrar.
- [x] Aprobar baseline y bloque de biblioteca desplegable sobre PyQt.
- [x] Aprobar contrato/backend acotado para comparar frontends, con retorno a PyQt.
- [x] Codec JSON, servicios de deck y API en el proceso actual, con PyQt conectado.
- [x] Transporte JSON entre procesos y supervisor con host opcional sin Qt.
- [x] MIDI extraído a hilo coordinador: transporte, EQ, faders y AUTOLOOP.
- [x] Extraer FX/jogs/pads, bancos/muestras, Vinyl/Slip y Filter/FX.
- [x] Extraer catálogo/MIX, metadatos/importación/análisis y API paginada.
- [x] Extraer navegación/carga y feedback LED a servicios sin Qt, respetando gating físico.
- [x] Elegir comparación: C++/QML frente a Rust/Slint; usuario «comnpara con rust» el 21/12/2026.
- [x] Aceptar prioridad C++/Qt Quick y SDK/build limitado de ese candidato: usuario «acepto» el 21/12/2026. Rust queda como contraste posterior.
- [ ] Elegir candidato según capturas, medidas y coste de implementación.
- [ ] Aprobar migración completa y, opcionalmente, ventana de segunda pantalla.
- [ ] Levantar por separado la suspensión de build de distribución cuando corresponda.

La aprobación del plan autoriza avanzar en sus bloques, sin elegir por adelantado
al ganador de la comparación ni aprobar instalaciones o builds suspendidos.

## 11. Avance ejecutado: biblioteca PyQt y referencia de audio

- Copia previa verificada de 102 archivos en
  `verification/2026-12-21-ui-before-overlay/source/`; manifiesto con huellas en
  [manifest.json](../../verification/2026-12-21-ui-before-overlay/manifest.json).
- Baseline nuevo con fuentes anteriores:
  [2026-12-21-ui-baseline.json](../../verification/2026-12-21-ui-baseline.json).
  1.633 callbacks, cero underflows; callback p95 2,747 ms, controles p95 8,995 ms,
  temporizador UI p95 46,963 ms. No mide fotogramas presentados ni CPU/RAM total.
- Implementada la capa sobre la misma biblioteca: Ctrl+L, botón y menú Vista;
  búsqueda/selección/modelos/MIX conservados, barra única, Escape contextual y
  cierre al enviar al deck configurable. Comandos FX/SETUP en la barra superior.
- Liberación de gestos del ratón independiente de la controladora. Pruebas reales
  de tokens Hot Cue y del hit test que impide atravesar la capa con clics.
- Verificación nativa:
  [overlay-native-v3.json](../../verification/2026-12-21-overlay-native-v3.json),
  [captura ampliada](../../verification/2026-12-21-overlay-native-v3-overlay.png).
  Capacidad visible 3→22 filas a 1920×1009, con geometría idéntica en los tres
  estados. 1.428 callbacks, cero underflows; callback p95 2,325 ms y controles
  p95 5,165 ms. Temporizador UI p95 31,676 ms: no es una medida de FPS ni una
  garantía de mejora porcentual; las sesiones tienen duración/carga variables.
- Los dos primeros ensayos nativos se conservan: el primero comparaba antes de
  estabilizar el cambio de pestaña y detectó un píxel; el segundo contaba el tamaño
  obsoleto del viewport sin recortarlo por sus ancestros. Se corrigió el momento
  de comparación y la medida de superficie realmente visible, sin tolerar cambios
  de geometría. Además se corrigió el pie de estado que tomaba altura del listado.
- Pruebas dirigidas: 52 verdes. Suite completa final: **211 verdes en 137,753 s**,
  [log](../../verification/2026-12-21-overlay-full-suite.log). Ruff/check/format
  verdes para 93 archivos y pip check sin dependencias rotas.
- Pasada final con prioridad de análisis de producción BELOW_NORMAL y Hot Cues
  aislados en el directorio de QA:
  [overlay-default-final.json](../../verification/2026-12-21-overlay-default-final.json).
  1.566 callbacks, cero underflows; callback p95 2,490 ms, controles p95 6,666 ms,
  UI timer p95 34,403 ms. Capacidad 3→22 y geometría idéntica confirmadas otra vez.
  [Captura final](../../verification/2026-12-21-overlay-default-final-overlay.png).
- Preparada la [especificación del contrato local](2026-12-21-contrato-ui-local.md)
  en el cierre del bloque de biblioteca. Su implementación posterior se detalla
  en la sección siguiente; no debe confundirse con un servidor ya publicado.
- No se ha compilado ni instalado ninguna dependencia. Build de distribución y
  review independiente APPROVE siguen pendientes; no es una entrega certificada.

La UI sigue siendo PyQt; el trabajo posterior conserva este diseño como referencia.

## 12. Avance ejecutado: servicios comunes y contrato JSON

- Backend y protocolo implementados sin Qt, comprobado en intérprete separado.
  Carga/análisis, GAIN/EQ/volumen/pitch y transporte usan servicios comunes con
  PyQt. Sigue habiendo un solo motor de audio y un almacén de cues compartido.
- `BackendAPI` ejecuta seis órdenes reales, valida identidad/generación y evita
  repetir cargas dentro de la historia acotada de una sesión. `library_query`, FX
  y pads permanecen fuera de sus capacidades anunciadas. Responde `accepted`, no
  `applied`; el estado observado del motor se publica por separado.
- 236 tests verdes en 146,673 s:
  [log completo](../../verification/2026-12-21-backend-full-suite.log).
  Incluye versiones/Unicode/fragmentación/límites de mensajes, cancelación,
  generación obsoleta, GAIN durante carga y reflejo del API en controles Qt.
- [Prueba nativa final](../../verification/2026-12-21-backend-api-native-final.json):
  11 intercambios JSON enmarcados en el mismo proceso, salida física en el hijo de
  audio, análisis BELOW_NORMAL. 1.356 callbacks y cero underflows; callback p95
  2,362 ms, controles p95 7,546 ms. La nueva pista B confirma reproducción/posición
  real y conserva GAIN +3,6 dB. Biblioteca 3→22 con geometría idéntica.
- Timer UI p95 28,962 ms; no son FPS ni garantía de refresco. La latencia informada
  por salida continúa en 23,492 ms. No se midió aquí CPU/RAM/GPU total.
- [Contrato actualizado](2026-12-21-contrato-ui-local.md) con formato, propiedad,
  órdenes disponibles y límites. No hay listener named pipe, cliente nativo ni
  backend coordinador en proceso separado todavía. MIDI sigue llegando por Qt.
- DSP, apariencia, mappings, dependencias y compilación no se cambian en este bloque.
  Build y revisión independiente APPROVE siguen pendientes.

## 13. Avance ejecutado: coordinador, MIDI parcial e IPC Win32

Continuación autorizada mediante «SIGUE», dentro del contrato aprobado. No cambia
la elección visual ni añade dependencias. El host integrado usa un coordinador
propio; la UI recibe señales Qt y refleja controles sin reemitir valores antiguos.

Implementados named pipe de bytes/JSON con DACL de sesión, cliente separado y
supervisor de host opcional sin Qt. Primera instancia antes de audio/MIDI, una
conexión externa activa y caché de reintentos limitada por número/TTL/historia.
Se prueban permisos con token restringido, saturación, Unicode, fragmentación,
reintentos, cliente muerto, reconexión al mismo PID y cierre explícito de hijos.

[Ensayo nativo](../../verification/2026-12-21-ipc-native-final-v2.json): 1.533 callbacks,
0 underflows; Qt bloqueado 350 ms sin detener audio ni tres órdenes del cliente.
RTT de pipe p95 1,239 ms, callback p95 2,405 ms. Biblioteca 3→22 y consola intacta.
[Host separado con audio real](../../verification/2026-12-21-host-native-final.json):
reproducción continúa tras salida abrupta del cliente; reconexión al mismo proceso.

La consola todavía no es un frontend remoto: FX/jogs/pads, filtros, navegación y
LEDs mantienen su ruta Qt. El host separado declara esa superficie parcial.
SDKs y compilaciones de prototipos conservan su aprobación pendiente, como el
build de distribución y review APPROVE. Detalles y límites en el
[contrato actualizado](2026-12-21-contrato-ui-local.md).

Cierre de regresiones: **261 tests verdes en 153,742 s**,
[log completo final](../../verification/2026-12-21-ipc-full-suite-final-v2.log).
Ruff check/format:118archivos verdes; pip check sin dependencias rotas.

## 14. Avance ejecutado: FX, jogs y pads en servicios

Continuado el bloque aprobado: FX y performance comparten propietarios sin Qt,
con gestos separados por fuente/token, generaciones para muestras y nudge sin
polling de presentación. La UI conserva disposición/materiales; refleja controles
sin devolver señales. MIDI FX/jogs/Hot Cue/Vinyl/Slip/Filter usa el coordinador.

El contrato añade `fx` y `performance`. La retirada por conexión perdida conserva
FX fijados y cantidades, y no termina gestos ajenos. El foco Qt limpia solo el
ratón y su SHIFT. El sampler funciona por JSON incluso sin pista en el deck.
[Contrato y acciones](2026-12-21-contrato-ui-local.md).

Catálogo/MIX, navegación/carga desde hardware y feedback LED siguen por extraer.
La consola aún usa host integrado; frontend nativo y comparación de SDKs siguen
pendientes de autorización. [APPROVE de fuentes](../../verification/2026-12-21-gestures-review.md),
sin nueva compilación de distribución ni validación física MIDI/ASIO.

Cierre: 278 pruebas verdes, lint/format/pip check verdes y
[nativa final](../../verification/2026-12-21-gestures-native-final.json) con
154 callbacks/cero underflows y consola de geometría idéntica.

## 15. Avance ejecutado: catálogo/MIX y consulta paginada

LibraryService posee catálogo por sesión, importación/metadatos/análisis y MIX
persistente, sin Qt. Conserva IDs, duplicados, orden manual, cache y formato SQLite.
Qt refleja entries inmutables y mantiene selección/current por ID al cambiar MIX.
API añade library_query y library con páginas/revisiones y límites por bytes.

295 pruebas verdes, lint/format 122 archivos verdes, pip check verde y
[APPROVE de fuentes](../../verification/2026-12-21-library-review.md).
[Nativa válida](../../verification/2026-12-21-library-native-v3.json):
1.625 callbacks/cero underflows; MIX se mueve/restaura/guarda mientras Qt no
atiende eventos durante 1,388 s. La persistencia se observa por checkpoint,
sin confundir accepted con guardado ni latencia SQLite con RTT del pipe.
Biblioteca amplía de 3 a 22 filas con consola intacta. Fallos iniciales, incidente
de aislamiento de test corregido y límites constan en verificación/bitácora.

Navegación/carga MIDI y LEDs siguen en Qt; frontend nativo y aprobación de sus
SDKs/builds continúan pendientes. No se levanta la suspensión del EXE.

## 16. Avance ejecutado: navegación/carga y feedback

NavigationService conserva orden publicado/selección y LOAD vuelve a resolver el
ID actual. ControllerRuntime posee discovery, feedback y cierre MIDI/HID en hilo
propio, también en el host sin Qt. La consola refleja el estado sin reenviar
selección vieja ni ejecutar nuevamente una carga. Mappings físicos conservados;
el encoder browse aún no está verificado. La API ofrece once órdenes.

306 tests verdes, Ruff check/format 126 archivos verdes, pip check verde,
[APPROVE y suplemento](../../verification/2026-12-21-controller-review.md).
[Nativa final](../../verification/2026-12-21-controller-native-final.json):
1.474 callbacks/cero underflows y consola intacta. LOAD/FX desde replay capturado
funcionan con Qt sin eventos; mensajes LED se verifican en un sumidero QA, sin
nueva prueba física. Corregida etiqueta Cargando tardía con regresión real.

La comparación de frontend necesita la elección/autorización de SDKs y builds
limitados del paso 4. No se ha iniciado esa migración ni se ha compilado el EXE.

## 17. Comparación elegida: Qt Quick y Rust/Slint

El usuario elige comparar ambos. Preparada
[investigación y propuesta concreta](2026-12-21-comparacion-qt-rust.md), con
versiones, módulos, licencias y protocolo de medición sobre el mismo backend.
SDK Qt ausente en rutas comprobadas; Rust instalado 1.94 insuficiente para
Slint 1.19.1 (mínimo 1.95). Clientes estándar Qt/Tokio piden derechos genéricos;
primero verificar apertura/adopción con los derechos limitados existentes.
Instalación y builds limitados pendientes de aprobación explícita; no hay
resultados de RAM/CPU/FPS de los prototipos ni build nuevo de distribución.

## 18. Candidato C++/Qt Quick aceptado e implementado como muestra

El usuario acepta priorizar Qt Quick después de la propuesta de dependencias y
recomendación. SDK6.12.1 MSVC2022 local, frontend-qt/ y launcher al mismo host.
Consola QML con ondas QSG reales, estado/controles/gestos, cuatro FX y biblioteca
paginada. Overlay único conserva geometría y deja ondas/transporte A/B visibles.
El host continúa al cerrar la ventana y admite reconexión al mismo PID.

Checks, capturas, audio físico, review y límites en
[ejecución del candidato](2026-12-21-qt-quick-ejecucion.md). La muestra no reemplaza
PyQt ni acredita paridad: faltan rutas de crossfade/SYNC, navegación MIDI de esa
vista, árbol/arrastre y ajustes avanzados. Rust y benchmark equivalente pendientes.
No se ha levantado la suspensión de distribución.
