# Documentación de PILLDJ

Este índice reúne la documentación vigente. La aplicación antes se llamó
VIRTUALIADJ; los informes y la bitácora anteriores conservan esa identidad histórica.

| Documento | Contenido |
|---|---|
| [Uso](uso.md) | Cargar, reproducir, mezclar, Hot Cues, SHIFT, Filter/FX y stems. |
| [Arquitectura](arquitectura.md) | Módulos, propiedad de estado, workers y callback de audio. |
| [Configuración](configuracion.md) | Variables, rutas, unidades y catálogo completo de parámetros. |
| [Estado](estado.md) | Funciones implementadas y límites que siguen abiertos. |
| [Verificación](verificacion.md) | Entornos, comandos, compilación y significado de la evidencia. |
| [Renombrado](renombrado-pilldj.md) | Carpeta PILLDJ, migración de datos/ajustes y compatibilidad. |
| [Inpulse 500 física](inpulse-500.md) | Conexión, perfil parcial, SYNC, FX, jogs y evidencia de hardware. |
| [Bitácora](../memory.md) | Decisiones, fallos y resultados ejecutados por fecha. |
| [Deudas](../log.md) | Seguimiento de limitaciones. |

## Diseño y decisiones de referencia

- [Candidato Qt Quick aceptado: ejecución y evidencia](design/2026-12-21-qt-quick-ejecucion.md).
- [Comparación C++/QML y Rust/Slint: investigación y propuesta](design/2026-12-21-comparacion-qt-rust.md).
- [Muestra nativa: elección recibida e inventario de SDKs](design/2026-12-21-prototipo-nativo-pendiente.md).

- [UI nativa y biblioteca desplegable: plan aprobado y avance verificado](design/2026-12-21-ui-nativa-y-biblioteca.md).
- [Contrato local: servicios de consola, navegación, runtime MIDI y named pipe](design/2026-12-21-contrato-ui-local.md).
- [Fluidez, discos/carpetas, análisis y MIX: plan aprobado y resultados](design/2026-12-20-fluidez-archivos-mix.md).
- [Aislamiento del motor de audio: plan aprobado](design/2026-12-20-aislamiento-audio.md).
- [Loop Roll, luces de banco y AUTOLOOP](design/2026-12-20-looproll-autoloop.md).
- [Ampliación de FX y mejoras: análisis y propuesta por aprobar](design/2026-12-20-ampliacion-fx-y-mejoras.md).
- [Pulido de luces, letras, FX, espejo B y píldora](design/2026-12-20-pulido-luces-fx.md).
- [Rediseño hardware negro/neón y compilación suspendida](design/2026-12-20-hardware-neon.md).
- [Cuatro bancos y Archivo: plan aprobado e implementación](design/2026-12-20-bancos-y-archivos.md).
- [Inpulse 500: distribución vigente](design/2026-12-19-inpulse-500.md).
- [Integración física, ocho FX y jog](design/2026-12-20-inpulse-midi-fx-jog.md).
- [Hot Cues persistentes](design/2026-12-19-hotcues-persistentes.md).
- [Aprobaciones del usuario](design/2026-12-19-aprobacion.md).
- [Separación local autorizada](design/2026-12-19-separacion-local.md).
- [Catálogo de modos y plan](design/2026-12-19-modos-mezcla.md).
- [Botonera y sincronización](design/2026-12-19-botonera-fx.md).
- [Investigación VirtualDJ/Serato](design/2026-12-19-estudio-ui.md).
- [Referencias oficiales](design/references/README.md).

Las propuestas HTML en `design/` son estudios anteriores; no ejecutan el motor
ni acreditan funciones nuevas. Las capturas identifican si proceden de fuentes
Python o de un EXE; el rediseño actual solo se ha ejecutado desde fuentes.
Las referencias a VirtualDJ, Serato, Hercules y HTDemucs corresponden a esos
productos/modelos y conservan sus nombres propios.
