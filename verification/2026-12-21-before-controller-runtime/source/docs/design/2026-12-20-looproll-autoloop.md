# Loop Roll, iluminación de banco y encoder AUTOLOOP

## Alcance confirmado

El usuario corrige la interpretación de luces: los ocho pads LOOP se iluminan
celeste y SLICER azul oscuro al seleccionar el banco, con otro color al mantener
un pad. Esta luz representa el banco, incluso sin una acción de audio disponible.
No equivale a afirmar que hay beatgrid, un loop activo o una muestra reproduciéndose.

Confirma expresamente: «lo quiero como looproll los pads». Se corrige el banco
LOOP existente: mantener repite una región real; al soltar continúa desde el
timeline que avanzó por debajo. Los loops fijos se mantienen separados. No se
altera GAIN/HIGH/MID/LOW ni se añade un mando en la rejilla del mezclador.

## Documentación contrastada

- El manual Hercules distingue encoder AUTOLOOP pulsable, IN/OUT y bancos. Su
  tabla asigna Loop Roll a LOOP en DJUCED; Serato usa otra distribución.
  [Manual, páginas 14–16](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse500/DJControl_Inpulse_500_User_Manual_EN.pdf).
- VirtualDJ para esta mesa asigna LOOP a Roll momentáneo con vuelta al timeline;
  el encoder aparte cambia la longitud y conmuta el loop fijo.
  [Pads](https://virtualdj.com/manuals/hardware/hercules/inpulse500/pads.html),
  [encoder y decks](https://virtualdj.com/manuals/hardware/hercules/inpulse500/decks.html).
- Serato documenta girar a izquierda/derecha para dividir/multiplicar por dos y
  pulsar para conmutar AUTOLOOP. Esto distingue el encoder de los pads.
  [Guía de la Inpulse 500](https://support.serato.com/hc/en-us/articles/10173750138639-Hercules-DJControl-Inpulse-500-Quickstart-Guide).
- MIDI distingue giro incremental de 24 pasos por vuelta, pulsación y mensajes
  de pads por modo. El giro no es un potenciómetro con extremos físicos.
  [Protocolo oficial](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse500/DJControlInpulse500_MIDI_Commands.pdf).

Los colores de banco proceden de la precisión del usuario. El color de pulsación
propuesto para esta UI es blanco azulado en LOOP y azul claro en SLICER, configurable;
no se atribuyen códigos hex obligatorios al hardware. El programa decide los LEDs.
La descarga directa del PDF MIDI devolvió HTTP403; se consultó su texto mediante
web y las páginas HTML oficiales. No se afirma tener un PDF local ni haber
inspeccionado una captura local de sus tablas de colores.

## Corrección de pads aprobada: pasos y verificación

1. Regresiones de audio real y UI: mantener/soltar, cambio entre pads, cambio de
   banco, pérdida de foco, carga/seek/pausa/jog y tokens antiguos.
2. Generalizar gesto temporal Slicer a gesto de pads y añadir Loop Roll en
   `audio/performance.py` / `audio/deck.py`. Audio y timeline avanzan al pitch
   real; no archivos, Qt, locks ni análisis dentro del callback.
3. En `ui/performance_pads.py`, LOOP usa press/release, no toggle. Ocho luces de
   banco aun con acciones deshabilitadas; tooltips/estado explican requisitos.
   `ui/hardware.py` distingue retroiluminación de banco y disponibilidad.
4. Colores base/pulsación en `config.json`, con validación en `utils/config.py`.
   La luz de pulsación no inventa actividad: depende de pulsación o gesto real.
5. SYNC durante Roll solo ajusta tempo, igual que durante Slicer. Loop fijo,
   Slicer y Roll son mutuamente excluyentes; un gesto temporal tiene prioridad.
   Pausa/seek/jog/carga invalidan el gesto. Muestras nuevas nunca mezclan restos
   del gesto anterior. Un soltado antiguo no modifica otra pista/gesto.
6. Regresiones, lint y prueba nativa de audio/bancos; documentar evidencia y
   limitaciones MIDI. Compilación sigue suspendida.

La corrección conserva los ocho tamaños actuales de pads; el encoder AUTOLOOP
es independiente y no convierte el banco Roll en ocho toggles. No se activan
bindings físicas sin evidencia individual. El perfil actual de pads verificados
pertenece a Hot Cue; nuevos modos/LEDs siguen necesitando contraste específico.

## Encoder AUTOLOOP: aprobado por el usuario

Respuesta explícita: «Sí: AUTOLOOP así, hasta 32 beats (recomendado)». Se autoriza
el comportamiento siguiente junto con el banco Loop Roll ya confirmado.

La petición menciona última longitud y «hasta 32». Comportamiento aprobado:

- Encoder siempre accesible en cada deck, separado del banco y del EQ central.
- Giro: mitad/doble, por valores configurables hasta **32 beats**. Esto es un
  límite del software propuesto, no un tope físico del encoder. A 120 BPM son16s.
- Pulsación: iniciar loop fijo en posición actual con la última longitud elegida;
  pulsación siguiente: salir. IN/OUT y salida siguen disponibles.
- Recordar última longitud por deck; cargar otra pista invalida sus puntos, no
  reutiliza posiciones de una pista anterior. Mantener el loop existente anclado
  al cambiar longitud si la rejilla cubre la región nueva.
- Sin beats válidos: no inventar BPM ni regiones; conservar IN/OUT manual.
- Añadir tamaños/estado en `audio/deck.py` y configuración validada; encoder Qt
  incremental con pulsador en `ui/controls.py` / `ui/main_window.py`; acciones
  MIDI declaradas en JSON y activadas únicamente con evidencia real.

Riesgos: pérdida de foco durante gesto, cola de eventos obsoletos, regiones fuera
de la cobertura analizada y diferencias entre programas. Regresiones de extremos,
memoria de tamaño, resize activo, 32 beats reales, nuevo track y mapeo por deck.
Sin dependencias nuevas. El bloque de nuevos FX sigue propuesto, no aprobado por
esta corrección de pads.

## Alcance MIDI encontrado

La captura existente `inpulse500-capture-controls.json` incluye CC14 valores
1/127 en canales 1/2, coincidentes con giro AUTOLOOP documentado. Se habilitan
esos dos encoders en JSON y se prueba su replay hacia los tamaños reales del
deck. No aparece Note44 de pulsación en las capturas revisadas: se declara en
JSON como pendiente, sin activarlo. Perfil actualizado:45bindings activas y29
pendientes. No se atribuye a esa replay una nueva prueba física en vivo ni se
dan por capturados los bancos LOOP/SLICER/RGB.
