# Muestra de desarrollo Qt Quick

C++20 / Qt 6.12.1 MSVC2022 x64. Usa el mismo backend Python, proceso de audio,
configuración, branding y recursos de PILLDJ. El SDK aprobado vive en
`.tools/qt/6.12.1`; no se instala nada al arrancar. La UI PyQt sigue disponible.

Desde la raíz del proyecto:

```powershell
.\venv\Scripts\python.exe frontend-qt\launch.py
```

El launcher se adhiere al host existente o inicia el host independiente si no
existe. Una conexión visual externa por vez. Cerrar la ventana conserva el host
y puede conservar reproducción; parada explícita del host independiente:

```powershell
.\venv\Scripts\python.exe frontend-qt\launch.py --stop-host
```

Un host integrado en la consola PyQt se cierra desde esa consola. Los fallos de
conexión/timeout se muestran; no se reenvían órdenes automáticamente. Usar la
misma configuración que el host, también mediante `PILLDJ_CONFIG` si procede.

## Alcance de la muestra

Dos decks, ondas de resumen reales autoescaladas, posiciones observadas y RMS
absoluto. GAIN/HIGH/MID/LOW, volumen/pitch, carga/transporte/CUE, jog con tokens,
Vinyl/Slip, loops, bancos/pads y cuatro slots FX sobre el contrato existente.
Biblioteca paginada, búsqueda, importación/análisis y MIX con IDs, duplicados,
orden manual y overlay que conserva el tamaño de la consola.

No equivale a paridad de la aplicación: crossfader/SYNC globales aún sin ruta en
esta muestra, sin configuración avanzada/stems/sampler por diálogo, ni árbol
de discos, arrastre o publicación de contexto para navegación/LOAD MIDI de la
vista nativa. Los pads usan sus servicios reales; los bancos no validados por el
análisis no ejecutan audio. No anuncia validación física nueva de MIDI/ASIO.
La forma de onda es el resumen de pista completa; no añade un detalle temporal
que el API aún no publica. El acabado necesita evaluación visual del usuario.

`settings.json` contiene el orden de bancos aprobado; audio, colores, medidas,
tiempos y límites se leen de la configuración compartida. `Backend` es un
singleton QML con ownership C++; nunca hay audio o disco en el callback visual.
El worker usa una FIFO acotada para órdenes y un mailbox de último estado, con
una sola notificación Qt pendiente. El pipe conserva DACL y derechos concretos.

## Build y checks locales

Solo builds de desarrollo de la muestra; distribución PILLDJ sigue suspendida.

```powershell
cmake -S frontend-qt -B frontend-qt/build -G "Visual Studio 17 2022" -A x64 -DCMAKE_PREFIX_PATH=D:/PROJECTS/PILLDJ/.tools/qt/6.12.1
cmake --build frontend-qt/build --config Release --parallel 4
```

Con el `bin` del SDK en PATH, `ctest --test-dir frontend-qt/build -C Release
--output-on-failure` comprueba codec/controlador. El target
`pilldj_quick_qmllint` revisa QML. Clang-format existente y qmlformat del SDK
formatean las fuentes; C++ propio compila con /W4 /WX. La excepción C4702 se
limita a unidades de registro/AOT generadas por Qt, no al código escrito.

QA aislado (SQLite, Hot Cues y logs en carpeta temporal de verification):

```powershell
.\venv\Scripts\python.exe frontend-qt\tests\native_check.py
.\venv\Scripts\python.exe frontend-qt\tests\native_check.py --gui --audio
```

El segundo abre la salida física y reproduce las fixtures de prueba existentes.
Genera JSON, captura y WAV de bloques muestreados, no una grabación continua.
Los intervalos de frameSwapped no son latencia física de pantalla ni una promesa
de FPS. Comparación de recursos con PyQt/Rust y sesión larga quedan pendientes.
SDK y licencias: `verification/2026-12-21-qt-sdk-install.json` y textos originales
del SDK/SBOM. Antes de redistribuir, revisar obligaciones; no se contratan licencias.
