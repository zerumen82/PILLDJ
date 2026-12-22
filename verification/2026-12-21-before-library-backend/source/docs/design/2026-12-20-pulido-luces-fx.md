# Pulido solicitado: luces, letras, FX e identidad

## Alcance confirmado por el usuario

La UI actual le gusta. Pide pulir luces/letras, hacer intuitivo cambiar los FX,
añadir píldora neón y que el color se ilumine. Añade platos en extremos opuestos.
Confirma expresamente: «Ondas juntas arriba; platos en los extremos» y para Hot
Cues «LOS COLORES QUE TIENE EN VIRTUAL DJ».

Son ajustes solicitados de presentación/usabilidad sobre funciones existentes.
Se conservan los motores, comandos, numeración MIDI, bancos y persistencia de FX.
Compilación suspendida. No instalar paquetes/modelos ni alterar la ventana previa
del usuario mientras pueda contener una sesión en curso.

## Criterios observables

1. A: plato en extremo izquierdo; B: disposición en espejo con plato en extremo
   derecho, datos hacia el interior. Mezclador central, ondas paralelas arriba.
2. Cuatro selectores de efecto visibles, uno por slot. Lista con los ocho FX
   implementados; selección sincronizada al restaurar/intercambiar asignaciones.
   Tecla física separada para activar/mantener. La rueda no reasigna por accidente.
3. Teclas apagadas oscuras y neutras. Banco seleccionado ilumina su superficie,
   no únicamente letras/borde. Luz solo por selección, pulsación o estado real.
4. Hot Cue vacío apagado; guardado con color por slot y texto de contraste legible.
   Borrar vuelve a apagarlo. Se conservan tiempos reales y persistencia existente.
5. Píldora vectorial neón en la marca y como icono de ventana/aplicación. ICO de
   varios tamaños preparado para cuando se vuelva a autorizar una compilación.
6. Letras más legibles, etiquetas y números jerarquizados. Captura nativa con
   geometría y audio reales; actualización de bitácora/documentación.

## Paleta de referencia

VirtualDJ distingue color por deck y por cue; no tiene una única paleta obligatoria
para todos los perfiles. Se aplica aquí la secuencia por cue citada en su foro,
con los valores de su selector Simple oficial: rojo, rosa, azul, amarillo, verde,
magenta, cian y violeta. Valores/orden quedan en configuración local.

- [Selector oficial y valores hex](https://virtualdj.com/manuals/virtualdj/appendix/defaultcolors.html).
- [Hot Cues y nonColoredPOI](https://virtualdj.com/manuals/virtualdj/interface/decks/decksadvanced/pads.html).
- [Secuencia por cue en el foro oficial, enero de 2024](https://virtualdj.com/forums/239436/VirtualDJ_Technical_Support/Help_setting_a_Default_Hotcue_color.html).

No se declara control RGB físico de los pads: cambiar sus luces MIDI requiere
protocolo y validación aparte. Este bloque cambia la UI y reutiliza el mapeo FX.

## Seguimiento

- [x] Preferencias de ondas, platos y paleta confirmadas.
- [x] Regresiones de selección directa, intercambio/restauración y rueda.
- [x] FX, espejo B, luces/tipografía y píldora.
- [x] Prueba nativa de interfaz/audio, lint y documentación.
- [ ] Review independiente APPROVE; compilación suspendida.


## Evidencia de esta revisión

154 tests verdes; después 7 de consola y 4 del selector/cues repetidos tras el
último ajuste tipográfico, también verdes. Icono integrado probado en ventana;
ICO real con siete resoluciones. SVG propio renderizado con Qt, sin instalar
fuentes ni dependencias. PNG/ICO son exportaciones del vector, no un render falso
de la aplicación. La prueba nativa muestra ambos platos en extremos, ondas arriba,
16 cues reales iluminados y Flanger elegido desde su lista y activo en DSP.

- [Captura real maximizada](../../verification/polish-native.png).
- [FX directos](../../verification/polish-native-fx-rack.png) y [lista real](../../verification/polish-native-fx-menu.png).
- [Hot Cues iluminados](../../verification/polish-native-hotcues.png).
- [Reporte ejecutado](../../verification/polish-native.json).
- [Píldora PNG](../../themes/assets/pilldj-neon.png), SVG/ICO en la misma carpeta.

La anchura de FLANGER era53px y su campo48px. Se documentó la medida real y se
usó Flanger (40px), manteniendo las teclas en mayúsculas. Las etiquetas EQ se
situaron fuera del knob, próximas al mando y con anchura para modos de stems.
Compilación e independent review APPROVE siguen pendientes; no atribuir esta UI
al EXE antiguo ni declarar nuevas luces físicas de la Hercules verificadas.

## Ajuste solicitado: neón y mandos fijos

El usuario confirma mantener GAIN/HIGH/MID/LOW como referencias físicas, también
al seleccionar Isolator. Pide píldora más luminosa, chasis más negro, letras EQ
neón y pads iluminados en los demás bancos. Precisa LOOP celeste y SLICER azul
oscuro/morado, siguiendo su mesa. Estos colores se aplican a la UI; no se declara
una nueva verificación de LEDs MIDI.

Criterios del ajuste: conservar valores y referencias de los mandos al cambiar
de modo; mostrar la función del modo aparte; luz tenue para acciones disponibles,
fuerte para activas y apagado para pads no disponibles. Hot Cues vacíos y muestras
sin cargar permanecen apagados. La disponibilidad procede de pista, beatgrid,
transporte y muestras reales. Compilación sigue suspendida.

Aplicado y comprobado: 157 pruebas completas y 19 dirigidas tras corregir también
el refresco de Slicer con jog y de OUT manual sin rejilla. Ruff verde. La prueba
física en Realtek obtuvo 197 callbacks y cero underflows. Las capturas extra se
toman al detener el stream con estados de transporte/DSP reales, no medidores
simulados. [Consola](../../verification/neon-native.png),
[LOOP/SLICER](../../verification/neon-native-loop-slicer.png) y
[reporte de audio y luces](../../verification/neon-native.json).

## Corrección: siempre los mismos cuatro mandos

El usuario señaló que aún aparecía/desaparecía un potenciómetro al cambiar modo.
El ajuste anterior conservaba nombres y valores, pero AUX seguía insertado en la
rejilla y alteraba su geometría. Se corrige el criterio: GAIN/HIGH/MID/LOW son las
únicas cuatro filas permanentes de cada deck. Cambiar modo no añade, oculta ni
recoloca mandos en ese panel.

AUX se traslada a SETUP → EQ adicional. Allí permanece visible y habilitado
solo para medios altos de cuatro bandas u otros de Stems. Su conexión DSP y su
valor se conservan. Se amplía la regresión para contar ocho mandos físicos y
comparar coordenadas/tamaños exactos en seis modos, en ambos decks. La verificación
nativa exporta capturas comparables de cuatro bandas, Isolator y Tradicional.
La compilación continúa suspendida.

Verificado: 25 pruebas dirigidas verdes y Ruff/format verdes (75 archivos).
En ventana nativa maximizada, los tres modos DSP conservan exactamente ocho
mandos de 60×60 px en las mismas coordenadas. La regresión Qt cubre también los
tres modos de fuentes y ambos decks. La prueba física completó 194 callbacks sin
underflows. [Isolator](../../verification/fixed-eq-native-eq-isolator.png),
[cuatro bandas](../../verification/fixed-eq-native-eq-four_band.png) y
[reporte con coordenadas](../../verification/fixed-eq-native.json).
