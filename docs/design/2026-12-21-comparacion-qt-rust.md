# Comparación C++/QML frente a Rust/Slint

Fecha: 21/12/2026. El usuario elige comparar ambos mediante «comnpara con rust».
Esto resuelve la elección del paso 4 del [plan](2026-12-21-ui-nativa-y-biblioteca.md).
La instalación de dependencias y los builds limitados siguen por autorizar.

## Resultado de la investigación

Ambos pueden presentar la consola negra/neón con renderizado por GPU y hablar
con el backend local. Mi valoración inicial favorece Qt Quick por continuidad
con el ecosistema actual y sus modelos de tabla. Rust/Slint merece la comparación
para comprobar una UI independiente de Qt. **No hay mediciones de estos dos
prototipos en PILLDJ; no se ha demostrado una ventaja de RAM, CPU o fluidez.**

| Criterio | C++ / Qt Quick / QML | Rust / Slint |
|---|---|---|
| Diseño físico aprobado | Controles propios QML y geometría de scene graph | Controles propios declarativos Slint y renderizador GPU |
| Biblioteca/MIX | TableView reutiliza delegados visibles; modelo C++ con IDs estables | StandardTableView ofrece modelo, columnas y callbacks; demostrar orden manual, duplicados y arrastre |
| Reutilización | Conocimiento de Qt, recursos y reglas; QWidget/QSS/QPainter necesitan portado | Recursos y reglas compartidos; presentación y modelos necesitan portado |
| Memoria del código propio | Requiere disciplina de ownership y vida de objetos | Ownership comprobado por compilador; Win32/FFI y dependencias conservan riesgos |
| Backend/audio | Mismo host Python y proceso de audio existentes | Mismo host Python y proceso de audio existentes |
| Huella y rendimiento | Pendientes de medición completa | Pendientes de medición completa; quitar Qt de la UI no elimina Python del backend |
| Riesgo principal del prototipo | Portar el acabado y evitar repintado CPU de ondas | Validar tabla, accesibilidad, DPI y acabado además de ondas |

Qt documenta GPU/scene graph y geometría personalizada en
[Qt Quick](https://doc.qt.io/qt-6.12/qtquick-visualcanvas-scenegraph.html), y
[TableView](https://doc.qt.io/qt-6.12/qml-qtquick-tableview.html) describe el modelo
de delegados. Slint documenta
[backends y renderizadores](https://docs.slint.dev/latest/docs/slint/guide/backends-and-renderers/backends_and_renderers/),
[features Rust](https://docs.slint.dev/latest/docs/rust/slint/docs/cargo_features/) y
[StandardTableView](https://docs.slint.dev/latest/docs/slint/reference/std-widgets/views/standardtableview/).
Esas capacidades no acreditan todavía paridad visual o funcional de PILLDJ.

## Herramientas y dependencias propuestas

Inventario ejecutado: CMake 4.3.3, rustc/Cargo 1.94.0, rustup, 7-Zip y MSVC 2022
14.44.35207 disponibles. MSVC necesita su entorno de desarrollo, aunque cl no esté
en PATH. PyQt aporta runtime Qt 6.11.2, pero no headers/libs C++ en sus rutas
declaradas; no se localizó otro SDK en las raíces habituales. Slint no estaba
en la caché src consultada. Evidencias:
[Qt/PATH](../../verification/2026-12-21-native-sdk-inventory.json),
[MSVC](../../verification/2026-12-21-native-msvc-inventory.json).

| Candidato | Descarga/instalación propuesta, pendiente |
|---|---|
| Qt | Qt **6.12.1**, MSVC 2022 x64: qtbase, qtdeclarative, qtsvg, herramientas de despliegue qttools y qtshadertools; headers, libs dinámicas, plugins y módulos QML correspondientes |
| Rust | Toolchain **1.100.1-x86_64-pc-windows-msvc**, rustfmt y clippy, seleccionada solo para frontend-slint; conservar el default global |
| Slint | slint y slint-build **=1.19.1**; defaults de slint desactivados; std, compat-1-18, backend-winit, renderer-femtovg-wgpu, accessibility |
| Transporte/JSON Rust | tokio **=1.55.0** (sin defaults; rt, net, io-util, time, sync), serde_json **=1.0.157**, windows-sys **=0.101.0** (Win32_Foundation, Win32_Storage_FileSystem, Win32_System_IO, Win32_System_Pipes, Win32_Security) |

Slint/slint-build 1.19.1 declaran Rust mínimo **1.95**: el compilador 1.94
instalado no cumple. El canal oficial consultado publica 1.100.1. Metadatos de
[crates](../../verification/2026-12-21-rust-package-metadata.json),
[windows-sys](../../verification/2026-12-21-windows-sys-package-metadata.json),
[toolchain](../../verification/2026-12-21-rust-stable-channel.toml) y
[paquetes Qt](../../verification/2026-12-21-qt-sdk-package-metadata.json).
Solo se descargaron metadatos de investigación; ningún SDK/crate instalado.

La autorización solicitada abarcaría esas dependencias directas y las transitivas
necesarias, con Cargo.lock y manifiesto de paquetes Qt fijados para reproducir.
Registrar árbol, licencias y tamaños antes de evaluar distribución. Qt quedaría
aislado bajo .tools/qt/6.12.1; Cargo usa su almacén normal y el toolchain fijado
en frontend-slint/rust-toolchain.toml. No cambiar requirements ni los dos venv.
Usar CMake con Visual Studio 17 2022 x64: no hace falta instalar Ninja.

Licencias por revisar al autorizar: los módulos Qt propuestos tienen opciones
[LGPL/comerciales y obligaciones de redistribución](https://doc.qt.io/qt-6.12/licensing.html).
Las herramientas tienen sus propias condiciones; por ejemplo,
[qsb es GPLv3 y la biblioteca Shader Tools tiene opción LGPL](https://doc.qt.io/qt-6.12/qtshadertools-index.html).
Slint ofrece opciones GPL, royalty-free y comercial; la opción royalty-free de
escritorio exige atribución según sus
[condiciones vigentes](https://www.slint.dev/pricing). Proponer About Slint en el
prototipo y revisar condiciones exactas antes de redistribuir. La elección de
licencia comercial o contratación queda fuera de esta propuesta.

## Primera prueba: interoperabilidad del pipe

El cliente actual abre con FILE_READ_DATA | FILE_WRITE_DATA | SYNCHRONIZE
(0x00100003), sin GENERIC_WRITE, y FILE_FLAG_OVERLAPPED. La DACL y el rechazo
remoto se conservan. Véase [cliente actual](../../protocol/windows_pipe.py).

El [código Qt 6.12.1](https://raw.githubusercontent.com/qt/qtbase/v6.12.1/src/network/socket/qlocalsocket_win.cpp)
solicita GENERIC_READ/GENERIC_WRITE en connectToServer. Las
[opciones Tokio](https://docs.rs/tokio/1.55.0/tokio/net/windows/named_pipe/struct.ClientOptions.html)
también solicitan derechos genéricos. No asumir conexión directa compatible.
Propuesta: abrir con CreateFileW y los derechos concretos actuales, y transferir
ownership a QLocalSocket::setSocketDescriptor o a
[NamedPipeClient::from_raw_handle](https://docs.rs/tokio/1.55.0/tokio/net/windows/named_pipe/struct.NamedPipeClient.html#method.from_raw_handle).
Son vías documentadas/visibles en fuentes, **aún no probadas aquí**. Verificar
adopción, cierre y cancelación sin doble liberación antes de desarrollar la UI.

Probar hello/estado, Unicode, tramas fragmentadas, EOF parcial, límites, token
restringido, timeout y muerte/reconexión del cliente al mismo host. Conservar
framing/validación estricta, rechazo de claves duplicadas y números no finitos;
los defaults de parsers JSON no bastan como prueba de equivalencia. accepted
no significa applied ni guardado. No añadir otro motor, otro puerto o una DACL
permisiva para conseguir que conecte.

## Muestra equivalente y verificación propuesta

1. Crear frontend-qt/ y frontend-slint/ con clientes del
   [contrato actual](2026-12-21-contrato-ui-local.md), pruebas de transporte y
   configuración local. Registrar licencias, lockfiles y toolchains realmente usados.
2. Ejecutar por turno contra el mismo host: dos decks/ondas reales, medidores RMS,
   jog, transporte, los ocho pads por deck y cuatro botones FX centrales. Mostrar
   estado real y conectar un conjunto representativo de sus acciones, explicitado
   en la evidencia; no anunciar paridad de todos los bancos por dibujarlos.
3. Misma tabla de biblioteca/MIX, búsqueda, IDs, duplicados, orden manual y carga;
   mismas pistas/cachés, recursos de branding y parámetros canónicos. Mantener
   mandos GAIN/HIGH/MID/LOW y materiales/disposición aprobados.
4. Qt: ventana Quick completa y geometría QSG para ondas. Slint: Winit/FemtoVG-wgpu,
   sin backend Qt. Registrar API gráfica, GPU y driver elegidos; comparar stacks
   completos, no atribuir toda diferencia al lenguaje si usan Direct3D distintos.
5. Escenarios QA propuestos: reposo, dos pistas con FX y biblioteca 3→22 filas,
   navegación/scroll y análisis en curso. Tres pasadas alternadas por candidato,
   10 s de calentamiento y 60 s de medición, parametrizados en configuración QA.
   Mantener monitor/DPI/tamaño, dispositivo/rate/buffer y energía iguales.
6. Capturar capturas comparables, CPU, bytes privados y memoria privada residente
   por PID; incluir frontend, host, audio y análisis. No sumar working sets
   compartidos como RAM exclusiva. Medir tiempos de render p50/p95/p99, entrada
   a estado observado, RTT y callbacks/underflows. Un timer Qt no mide FPS y un
   callback de render no mide por sí solo presentación física en pantalla.
7. Probar pérdida del cliente y audio continuo, releases/tokens, pistas obsoletas,
   resize/maximizado, foco, teclado, arrastre y DPI. Ejecutar regresiones pertinentes,
   lint, builds de desarrollo y reviewer independiente antes de declarar listo.

Comandos de build previstos, **no ejecutados**, una vez existan los proyectos:

```powershell
cmake -S frontend-qt -B frontend-qt/build -G "Visual Studio 17 2022" -A x64 -DCMAKE_PREFIX_PATH=<SDK_QT_APROBADO>
cmake --build frontend-qt/build --config Release
ctest --test-dir frontend-qt/build -C Release --output-on-failure
cargo +1.100.1 test --manifest-path frontend-slint/Cargo.toml --locked
cargo +1.100.1 clippy --manifest-path frontend-slint/Cargo.toml --locked --all-targets -- -D warnings
cargo +1.100.1 fmt --manifest-path frontend-slint/Cargo.toml --check
cargo +1.100.1 build --manifest-path frontend-slint/Cargo.toml --release --locked
```

## Cumplimiento, impacto y límites

La autorización de comparar ambos ya está recibida. AGENTS.md prohíbe instalar
sin aprobación explícita; el paso 4 exige aprobar herramientas, dependencias y
compilación limitada. Esta propuesta concreta esos elementos. Mantener la
compilación de distribución suspendida y la consola actual disponible.

Beneficio esperado: decidir con evidencia visual/funcional y coste medido antes
de comprometer la migración. El coste real será mantener dos muestras temporales;
elegir una después del informe, sin imponer una segunda UI de producción. No se
ha validado aún ningún prototipo ni una mejora de rendimiento. La aprobación de
builds de desarrollo no levantaría la suspensión del EXE de distribución.
