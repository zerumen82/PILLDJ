# Muestra de frontend nativo: comparación elegida

El bloque anterior está verificado en fuentes: navegación/carga y feedback fuera
de Qt, 306 pruebas verdes y APPROVE. La UI visible sigue siendo PyQt.

El paso 4 del [plan aprobado](2026-12-21-ui-nativa-y-biblioteca.md) indica:

> Tras aprobar herramientas, dependencias y compilación limitada, implementar C++/QML;
> añadir Rust/Slint si se aprueba el contraste.

Elegir comparación e instalar/compilar mantienen decisiones separadas. La orden
«sigue» permitió cerrar los bloques de backend; no identifica qué comparación
elige el usuario ni levanta la suspensión del EXE de distribución.

## Inventario previo a la aceptación de Qt Quick

- [Qt/PATH](../../verification/2026-12-21-native-sdk-inventory.json): PyQt 6.11.0,
  runtime Qt 6.11.2. La ruta de headers y la de bibliotecas C++ informadas por el
  runtime no existen; no aparece Qt6Core.lib. No se hallaron instalaciones Qt en
  C:/Qt, D:/Qt ni raíces Qt habituales de Program Files. No equivale a una búsqueda
  exhaustiva de todas las unidades del usuario.
- CMake, Cargo y rustc están en PATH. qmake/qml/qtpaths/ninja/cl no están en PATH;
  eso no demuestra que falte MSVC.
- [vswhere](../../verification/2026-12-21-native-msvc-inventory.json) confirma
  Build Tools 2019 y 2022 con componentes C++ instalados.

## Elección recibida el 21/12/2026

El usuario indica «comnpara con rust»: preparar C++/QML frente a Rust/Slint.
La elección ya está resuelta; no volver a pedirla. Investigación, dependencias
exactas, riesgos de interoperabilidad y mediciones propuestas en la
[comparación](2026-12-21-comparacion-qt-rust.md).

Después de la recomendación de priorizar Qt Quick, el usuario responde «acepto».
Se ejecuta ese candidato con SDK Qt 6.12.1 local y build de desarrollo; detalles
en [su plan y evidencia](2026-12-21-qt-quick-ejecucion.md). Rust conserva el lugar
de contraste posterior: no se ha instalado Slint ni otro toolchain Rust.
Rust 1.94 instalado no cumple el mínimo 1.95 declarado por Slint 1.19.1.

La muestra prevista conservará diseño/medidas y usará el mismo backend: dos ondas,
dos decks, RMS real, jog, un conjunto representativo de FX/pads y tabla con datos
reales. La comparación medirá el conjunto de procesos con las mismas fixtures;
no se promete un porcentaje de mejora ni se introduce un segundo motor/MIDI.
