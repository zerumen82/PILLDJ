# Aislamiento del audio de la interfaz — plan aprobado

Aprobación explícita: «Sí, aislar el motor de audio en otro proceso local
(recomendado)». Implementación y verificación en curso; no equivale a certificar
la entrega ni a autorizar un build.

## Motivo medido

El plan aprobado de fluidez/archivos/MIX incluye medir la competencia entre Qt
y audio. En la prueba conjunta, cero underflows del driver no garantiza que el
callback cumpla el presupuesto de 5,805 ms a 256/44100. Se añadieron criterios
de margen: p95 y carga menores que `audio.max_callback_utilization`.

Con UI detenida, la prueba de diagnóstico registró p95 2,799 ms y carga 0,405.
Con animaciones activas, las pasadas conservadas en `verification/files-mix-*.json`
exceden el presupuesto. Cachés de pintura, EQ agrupada e intervalos del intérprete
no han resuelto ese límite. La prueba estática es diagnóstico, no aceptación de UI.

## Decisión solicitada

Separar el motor de audio y la interfaz en dos procesos locales usando
`multiprocessing` y memoria compartida de Python, ya disponibles. Sin instalar
paquetes, drivers ni modelos; sin cambiar el diseño visual ni compilar el EXE.
Es un cambio de arquitectura que requiere aprobación según AGENTS.md.

## Implementación propuesta y límites

1. Proceso propietario de AudioEngine, Deck, DSP y stream físico. Un solo dueño
   del transporte; el callback sigue sin locks, colas IPC, disco, logging ni Qt.
2. Puente de comandos fuera del callback: valida parámetros/identidad de pista y
   publica en las deques existentes del motor. Respuestas y errores explícitos;
   una caída del hijo detiene la sesión y se muestra, sin éxito ficticio.
3. Fachada para Qt con controles actuales y snapshots del estado real. Posición,
   RMS, loops, pads, FX, SYNC y estados de stems llegan del motor. La UI no simula
   avance cuando falta comunicación. Memoria compartida acotada para muestras;
   preparación/lectura/limpieza en workers, nunca en el callback.
4. Conservar todas las acciones actuales: carga con valores de mandos, jog/Slip,
   Hot Cue persistente, Loop Roll/AUTOLOOP, Slicer/Sampler, stems, ocho FX y MIDI.
   Biblioteca, caché y MIX permanecen en el proceso de interfaz.
5. Inicio/cierre/cancelación robustos en Windows spawn; liberar streams, hijos y
   memoria compartida. Pruebas de comandos obsoletos, desconexión y cierre.
6. Primero prototipo medido con UI animada y audio físico; después integración
   por capas y suite completa. Mantener el código de ejecución actual para
   comparar durante la migración, sin cambiar a él silenciosamente ante errores.

## Aceptación

Prueba física conjunta con dos decks, cuatro FX, análisis de carpeta, reordenación
MIX y carga nueva. p95/carga dentro del margen configurado, sin underflows, audio
finito no vacío y UI maximizada. Verificar Roll/AUTOLOOP, transportes y mandos.
Documentar latencia reportada por driver y picos; no prometer latencia cero.
Revisión independiente y futuro build siguen pendientes de sus autorizaciones.

No supone aprobación de ocho FX adicionales ni certificación ASIO/Hercules.

## Código y primera evidencia

`audio/remote_engine.py`, `remote_state.py` y `remote_protocol.py` implementan el
puente y las referencias compartidas; `create_audio_engine()` selecciona el modo.
Hay una copia inicial de muestras en SharedMemory además del array de preparación;
no se reenvían archivos por bloque. Esto aumenta RAM frente al proceso único.
La retirada de mappings y el IPC están fuera del callback.

SETUP → Audio permite reiniciar explícitamente. Se conservan posición, mandos,
Hot Cues, longitud AUTOLOOP y loop fijo; gestos temporales y voces se detienen.
Los snapshots muestran estado real. Una demora del padre vivo no corta el audio;
EOF/caída del propietario cierra el stream. Un fallo del hijo informa error y
silencia niveles; no se cambia a otro motor de forma oculta.

Primera prueba conjunta: `files-mix-process-prototype.json` PASSED, p95 3,337ms,
máximo4,057ms, carga0,463 y cero underflows a256/44100. La validación posterior
incluye bancos, FX/SYNC/jogs, bloqueo del GIL del padre durante6,25s, cierre,
recuperación y dispositivo inexistente. Evidencia final en docs/verificacion.md.
