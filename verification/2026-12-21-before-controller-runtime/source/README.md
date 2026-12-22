# PILLDJ

Consola DJ local para Windows, Python 3.11+ y PyQt6. Su UI se basa en Hercules
DJControl Inpulse 500, con tema oscuro, neón cian/violeta y controles de acabado
físico. Dos decks, ocho Hot Cues por deck, Filter/FX central, waveforms y niveles
reales, sincronización y mezcla por fuentes separadas localmente.

**UI de hardware actualizada en fuentes:** chasis negro, jogs metálicos y controles neón
en las fuentes Python. La compilación queda suspendida por petición del usuario;
el EXE existente conserva la UI anterior. [Diseño y capturas reales](docs/design/2026-12-20-hardware-neon.md).
Último [pulido de luces](docs/design/2026-12-20-pulido-luces-fx.md): píldora y EQ
neón, LOOP celeste, SLICER azul violeta y mandos físicos con referencias fijas.
Motor de audio en proceso separado de Qt, diagnóstico/reinicio en SETUP → Audio,
discos/carpetas con análisis y caché, y lista MIX persistente. [Diseño y límites](docs/design/2026-12-20-fluidez-archivos-mix.md).
Biblioteca ampliable con **BIBLIOTECA / Ctrl+L**, sin mover ni encoger los decks;
ondas y transporte siguen visibles. [Plan aprobado y avance](docs/design/2026-12-21-ui-nativa-y-biblioteca.md).
La UI usa servicios de carga/análisis y controles independientes de Qt; el
[contrato JSON local](docs/design/2026-12-21-contrato-ui-local.md) dispone de named
pipe privada, cliente y host opcional sin Qt. Transporte, FX, jogs, Hot Cues y
Filter/FX MIDI se aplican en el coordinador; los bancos y muestras usan servicios
comunes. Catálogo/MIX, importación, metadatos y análisis usan también un servicio
sin Qt con consulta JSON paginada. Navegación MIDI y LEDs siguen en Qt; la UI
nativa continúa pendiente.

## Abrir el proyecto y ejecutar

La aplicación abre maximizada incluso si la geometría guardada era pequeña.
Archivo incluye discos/carpetas, análisis por carpeta, lista MIX y carga A/B.
Los platos ocupan los extremos y las ondas siguen juntas arriba. Cada FX tiene
un selector directo; los Hot Cues guardados se iluminan con paleta por cue de
referencia VirtualDJ. Píldora neón propia en marca, ventana y barra de tareas.

La carpeta canónica es **`D:\PROJECTS\PILLDJ`**.

```powershell
Set-Location D:\PROJECTS\PILLDJ
.\venv\Scripts\python.exe main.py
```

El ejecutable actual se genera como **`dist\PILLDJ.exe`**.
Los entornos ya preparados son `venv` (reproductor) y `.venv-stems` (separación).
No se instalan paquetes ni modelos automáticamente al abrir la aplicación.
Las dependencias están en `requirements*.txt`; los lockfiles registran versiones.

## Qué funciona

| Área | Comportamiento real |
|---|---|
| Reproducción | Dos decks, carga asíncrona, remuestreo, volumen, ganancia, pitch y seek. |
| Mesa | Curvas Suave/Full/Cut/Scratch, inversión Hamster, asignación L/R/Thru. |
| EQ | Tradicional, Isolator con corte total, cuatro bandas; selección por deck. |
| Stems | HTDemucs local: batería, bajo, otros y voz; EZRemix, Modern adaptado y Stems. |
| Performance | Hot Cue persistente, pads Loop Roll, AUTOLOOP separado hasta 32 beats, IN/OUT, Slicer y Sampler local. |
| FX | Cuatro botones reasignables: Delay, Reverb, LPF, HPF, Flanger, Tremolo, Gate y Crusher; cantidad A/B independiente. |
| Jog | Scratch bidireccional, corrección temporal CD/borde y Slip; ratón y MIDI comparten transporte. |
| Inpulse 500 | Perfil MIDI parcial con SYNC, FX y jogs; cuatro FX probados físicamente con audio WASAPI. |
| Análisis | BPM, nota dominante y beats detectados en otro proceso; cola por carpeta y caché SQLite local. |
| SYNC | Ajuste puntual de tempo/fase; solo tempo sin cobertura válida de beats. |
| Biblioteca | Discos/carpetas, búsqueda, carga A/B y lista MIX persistente con arrastrar/reordenar y duplicados. |
| UI | Waveforms, playhead, beats, medidores RMS dBFS y disposición persistida. |

Los Hot Cues se recuperan al cargar de nuevo una pista, también tras reiniciar.
Se identifican por el contenido del archivo y se guardan en LOCALAPPDATA/PILLDJ/hotcues.
Detalles y límites: [persistencia de Hot Cues](docs/design/2026-12-19-hotcues-persistentes.md).
La escucha de un cue pausado usa la ruta normal del deck/master; no es PFL en
una salida de auriculares independiente. Automix y preescucha
independiente siguen pendientes. La Inpulse 500 se prefiere automáticamente por
WASAPI si está conectada; usa master 1–2 y silencio en 3–4. Se han probado funciones
físicas concretas, no la mesa completa ni ASIO. Detalle del perfil y controles
pendientes: [Inpulse 500](docs/inpulse-500.md) y [estado](docs/estado.md).

## Documentación

- [Índice completo](docs/README.md).
- [Uso y controles](docs/uso.md).
- [Arquitectura y audio](docs/arquitectura.md).
- [Todos los parámetros de configuración](docs/configuracion.md).
- [Compilación, pruebas y evidencia](docs/verificacion.md).
- [Renombrado y compatibilidad](docs/renombrado-pilldj.md).
- [Estado y límites](docs/estado.md).
- [Bitácora de decisiones y resultados](memory.md); [deudas](log.md).

## Configuración y datos

`config.json` contiene audio, DSP, análisis, UI, performance y stems.
`branding.json` centraliza el nombre PILLDJ y los alias de migración.

| Variable | Uso |
|---|---|
| `PILLDJ_CONFIG` | JSON de overrides, fusionado con los valores distribuidos. |
| `PILLDJ_MAPPINGS_DIR` | Carpeta alternativa de mappings HID/MIDI JSON. |
| `PILLDJ_DATA_DIR` | Carpeta alternativa de logs; no cambia el modelo/caché de stems. |

Los datos estándar están en `%LOCALAPPDATA%\PILLDJ`; el log tiene rotación y la
separación usa `stems\models` y `stems\cache`. El cambio de nombre copia datos
anteriores que falten y conserva valores nuevos. Las variables heredadas siguen
aceptándose si no existe su equivalente `PILLDJ_*`.
La [guía de migración](docs/renombrado-pilldj.md) explica los accesos antiguos y
los informes históricos, que conservan sus nombres originales.

## Pruebas y compilación

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
ruff check --no-cache main.py audio backend controllers protocol ui utils tests
ruff format --check main.py audio backend controllers protocol ui utils tests
.\venv\Scripts\python.exe -m pip check
.\.venv-stems\Scripts\python.exe -m pip check
.\venv\Scripts\python.exe -m PyInstaller --noconfirm PILLDJ.spec
```

La verificación abre salida física y reproduce señales identificadas como prueba:

```powershell
.\dist\PILLDJ.exe --verify verification\pilldj-runtime.json
.\dist\PILLDJ.exe --verify-fx verification\pilldj-console.json
.\dist\PILLDJ.exe --verify-stems verification\pilldj-stems.json
```

Produce JSON, PNG, WAV de entrada y fragmentos del master, no grabación continua.
El criterio de cierre incluye pruebas, lint, build, ejecución real y revisión
independiente APPROVE. La extracción actual de FX/jogs/pads tiene revisión
 [APPROVE](verification/2026-12-21-gestures-review.md); biblioteca/MIX también tiene
 [APPROVE](verification/2026-12-21-library-review.md). El build permanece suspendido.
No hay CI ni repositorio Git configurado. La evidencia se registra en `memory.md`.
