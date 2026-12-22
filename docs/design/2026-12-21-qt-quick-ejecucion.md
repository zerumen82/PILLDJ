# Ejecución del candidato Qt Quick

## Contexto y autorización

El usuario acepta la recomendación de priorizar C++/Qt Quick mediante «acepto»,
después de la comparación, la propuesta concreta de SDK/builds y la recomendación.
Se continúa el paso 4 aprobado con Qt 6.12.1 MSVC2022 x64 y los módulos detallados
en [la propuesta](2026-12-21-comparacion-qt-rust.md). Rust conserva su lugar como
contraste posterior; no hace falta instalarlo para este primer candidato.

## Cumplimiento e impacto

AGENTS.md exige plan aprobado, autorización de dependencias, LOCAL-FIRST,
NO HARDCODE/NO STUB/NO FAKE y evidencia. El backend existente conserva la autoridad
y la consola PyQt sigue disponible. El SDK queda local al proyecto; no cambiar
los venv ni el DSP. El beneficio buscado es comprobar una consola GPU funcional
antes de comprometer una migración; la muestra añade mantenimiento temporal.
No se garantiza una reducción de consumo antes de medir.

## Pasos y estado

- [x] Descargar/verificar SDK oficial Qt 6.12.1 y registrar sus paquetes/licencias.
- [x] frontend-qt/: CMake, configuración y cliente pipe con permisos limitados;
      prueba real de framing, límites, Unicode, desconexión y adopción de HANDLE.
- [x] Consola QML con recursos/configuración vigentes, ondas QSG reales, decks,
      jog, medidores, pads/FX y biblioteca conectados al mismo backend.
- [~] Verificaci�n sobre host real, capturas, medidas y pruebas de regresi�n;
      lint/build de desarrollo y reviewer independiente APPROVE.
      Hecho el 2026-12-22 (dev): build Release OK, ctest 2/2 PASS, qmllint target OK,
      `frontend-qt/tests/native_check.py --gui --audio` PASS con host real aislado,
      4262 callbacks/0 underflows, geometr�a conservada con overlay, ambos decks
      reproduciendo, reconexi�n al mismo host y audio detenido al limpiar.
      Pendiente: reviewer independiente APPROVE, comparaci�n recursos PyQt/Rust,
      sesi�n larga y validaci�n f�sica MIDI/ASIO.
- [ ] Documentar resultados y límites, manteniendo pendiente el contraste Rust.

La herramienta de tareas/todos del CLI no está disponible en esta sesión; este
registro mantiene el seguimiento de la skill plan.

## Riesgos y límites

Primero comprobar la adopción de un HANDLE abierto con derechos concretos. Los
clientes estándar solicitan derechos genéricos; no relajar la DACL para adaptar
la UI. No simular reproducción ni medidores. No abrir un segundo motor/MIDI.
Las capacidades aún no conectadas se documentarán sin anunciar paridad completa.
Build de distribución suspendido: solo se autorizan builds de desarrollo de la
muestra. No se contratan licencias ni se publica/distribuye el resultado.

## Verificación

CTest del cliente/codec y sus errores, integración con el host sin Qt, parámetros
canónicos y audio físico. Compilación Release limitada de frontend-qt, análisis
estático disponible y reviewer. Capturas del diseño y registro de API gráfica,
CPU/memoria de procesos, intervalos de render y audio con sus límites explícitos.
No usar el temporizador de UI como FPS ni accepted como ACK de aplicación.

## Evidencia 2026-12-22

Build de desarrollo Qt Quick (MSVC 17.14.14, Qt 6.12.1 MSVC2022 x64 local):
- `cmake --build frontend-qt/build --config Release --parallel 4`: OK.
- `ctest --test-dir frontend-qt/build -C Release --output-on-failure`: 2/2 PASS
  (`codec`, `controller`). Log: `verification/2026-12-22-qt-ctest.log`.
- `cmake --build frontend-qt/build --config Release --target pilldj_quick_qmllint`:
  OK. Log: `verification/2026-12-22-qt-qmllint.log`.

Verificaci�n nativa real (host aislado, salida f�sica, sin MIDI):
- `.env\Scripts\python.exe frontend-qt	ests
ative_check.py --gui --audio`
  PASS. Reporte: `verification/2026-12-22-qt-native-check.json` y copia fechada
  `verification/2026-12-22-qt-native-check.log`.
- 4262 callbacks, 0 underflows, GUI exit 0, geometr�a de consola conservada con
  overlay, ambos decks renderizados en reproducci�n, reconexi�n al mismo host y
  audio detenido tras cleanup.
- Audio: bloque 5.805 ms, salida reportada 23.492 ms, callback p95 1.354 ms /
  m�x 1.917 ms, control->callback p95 14.608 ms, ipc->callback p95 11.864 ms,
  bridge p95 3.288 ms. Muestra WAV de bloques (no grabaci�n continua): pico
  0.01461. Pausa UI 358.96 ms con 52 callbacks observados durante la pausa.
- Capturas: `verification/2026-12-22-qt-quick-native.png`,
  `*-overlay.png`, `*-restored.png`, `*-narrow.png`, `*-sampled.wav`.

L�mites: no reviewer independiente APPROVE; no comparaci�n de recursos con
PyQt/Rust; no sesi�n larga; no validaci�n f�sica MIDI/ASIO; no build de
distribuci�n PILLDJ. La muestra no reemplaza la consola PyQt.
