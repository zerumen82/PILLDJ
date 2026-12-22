# PILLDJ: rediseño visual de hardware negro y neón

## Dirección del usuario

El 20/12/2026 el usuario rechazó la UI anterior y ordenó cancelar la compilación.
Pidió una interfaz mucho más visual, oscura y neón, con todos los controles de
aspecto físico. Se mantiene la Hercules DJControl Inpulse 500 como referencia
de distribución. La prioridad vigente es revisar la UI real antes de compilar.

La compilación anterior había terminado cuando llegó la cancelación. Se conserva
como evidencia histórica; `dist/PILLDJ.exe` no contiene este rediseño y no tiene
aprobación visual. No se ha iniciado otra compilación.

## Diseño aplicado a los widgets funcionales

- Chasis de metal anodizado negro con grano, tornillos, biseles y paneles hundidos.
- Jogs grandes, superficie metálica, estrías, hendiduras, aro cian/violeta y
  pantalla central con BPM detectado. El indicador gira con la posición real.
- EQ visible en el centro: ganancia y bandas de ambos decks, con tres columnas
  LED que muestran RMS real de A, master y B.
- Ocho pads de goma por deck. Solo los Hot Cues guardados y las pulsaciones
  iluminan la superficie; el tiempo procede del punto real.
- Cuatro botones FX centrales, número y nombre del efecto asignado; color por
  procesador. Mandos Filter/FX A/B y faders de canal a sus lados.
- Crossfader con capuchón metálico y escala grabada; pitch con el mismo acabado.
- PLAY verde, VINYL/SLIP con estado luminoso, pantallas y biblioteca tipo OLED.
- SETUP abre los ajustes reales de FX y mezcla. La EQ principal queda accesible.
- Escala de geometría desde referencia configurable 1600×1100 para el área disponible del monitor, con arranque maximizado.

`ui/hardware.py` implementa paneles, teclas y faders con QPainter, conservando las
señales e interacción de los widgets Qt. `ui/controls.py` pinta jogs y perillas.
Los materiales estáticos se cachean; lecturas, posiciones y luces siguen el estado
real. No hay waveforms, BPM ni niveles inventados en producción.

## Recursos y procedencia

[Concepto visual](assets/pilldj-hardware-concept.png): generado con imagegen como
referencia de diseño, con texto y datos ilustrativos; no es una captura ejecutada.
La textura `themes/assets/black-anodized.png` también fue generada con imagegen.
Se distribuye localmente y no necesita red al ejecutar PILLDJ. No se instalaron
dependencias, fuentes ni modelos para este rediseño.

Los colores, métricas y parámetros de acabado están en `appearance.palette`,
`appearance.metrics` y `appearance.hardware`. El spec incorpora la textura para
una futura compilación, que sigue suspendida.

## Evidencia y límites de aceptación

- Capturas reales desde Python/Qt nativo Windows:
  `verification/hardware-ui-playing-1600.png` y
  `verification/hardware-ui-playing-1280.png`.
- Audio de las capturas: WAV de prueba identificados por su nombre, analizados
  con el mismo worker y reproducidos por el motor; no representan una sesión musical.
- `verification/render_hardware_ui.py` ejecuta la verificación de performance y
  captura su último estado real después de parar PortAudio. Así PNG/resize no
  bloquean el audio. Informe: `verification/hardware-ui-performance.json`.
- Regresiones: `verification/hardware-redesign-tests.log`; lint/format registrados
  en la bitácora. Se conserva evidencia de los primeros fallos de render/audio.
- La aprobación visual del usuario, nueva compilación y review independiente
  APPROVE siguen pendientes. No declarar esta UI como una entrega final certificada.

La prueba del EXE anterior de performance pasó; su prueba posterior de stems
falló porque el proceso de análisis terminó sin resultado. Ese fallo queda en
`verification/inpulse-stems-exe.json` y debe resolverse antes de certificar otra
entrega. No se oculta con resultados históricos de stems de otras versiones.


## Continuación aprobada: maximizada, selectores y Archivo

El usuario añadió «SIEMPRE MAXIMIZADA» y aprobó los cuatro bancos y Archivo.
El chasis y los platos se oscurecieron más; PLAY/CUE ahora son circulares.
HOT CUE, LOOP, SLICER y SAMPLER tienen selectores de colores sobre los pads y
funciones reales. La zona auxiliar mantiene ambos jogs alineados al cambiar banco.
La captura primaria actual es [banks-native.png](../../verification/banks-native.png),
con WAV/JSON ejecutados desde fuentes, no el concepto de imagegen ni el EXE viejo.
Detalles y límites: [bancos y Archivo](2026-12-20-bancos-y-archivos.md).
