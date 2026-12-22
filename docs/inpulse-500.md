# Hercules DJControl Inpulse 500 y PILLDJ

Conecta la mesa por USB antes de abrir `dist/PILLDJ.exe` o `main.py`. El perfil
reconoce el nombre del modelo y el sufijo numérico añadido por Windows; no captura
otras mesas por una coincidencia parcial amplia. Cierra otros programas DJ si
ocupan el mismo puerto MIDI.

## Uso comprobado y correspondencia

Desde la extracción del 21/12/2026, carga A/B y demás acciones semánticas se
aplican en el coordinador, sin esperar al event loop Qt. El orden visible y la
selección se publican al backend; LOAD usa la selección de la pestaña activa.
El feedback LED sale de un worker propio y mantiene únicamente las cuatro rutas
FX verificadas del mapping. El encoder físico browse sigue desactivado; extraer
su acción semántica no valida ni activa sus bytes. La prueba nativa nueva usa
replay capturado y un sumidero de mensajes mido, no una nueva sesión física.

| Control | Acción |
|---|---|
| PLAY | Reproducción/pausa del deck correspondiente. |
| SYNC A/B | Ajuste puntual al tempo/fase del otro deck; requiere análisis válido y soltar jogs. |
| FX1–FX4 | Seleccionan los cuatro slots configurados en **Asignar FX**; Fijar/Mantener. |
| FILTER A/B | Filtro bipolar sin FX seleccionado; cantidad del FX asignado cuando está seleccionado. |
| Touch y giro de jogs | Scratch con VINYL, corrección temporal CD y Slip según botones de software. |
| Faders/pitch/EQ capturados | Controles correspondientes con mensajes de 14 bits. Fader físico limita volumen a unidad; el GUI conserva su margen heredado hasta 2. |
| Pads con captura completa | Hot Cue y escucha momentánea con liberación; los no capturados siguen desactivados. |
| Giro AUTOLOOP A/B | CC14 relativo 1/127 capturado: duplica/divide longitud, hasta32beats. |

El perfil es **parcial**. La lista exacta de bindings activas y pendientes está
en `controllers/mappings/hercules_djcontrol_inpulse_500.json`, dentro de
`validation`. No se activan bindings sin evidencia individual. Hay 45 activas y
29 pendientes en esta etapa; no equivalen a 74 controles físicos diferentes.
Entre los pendientes hay combinaciones SHIFT, algunos pads, CUE B, VINYL A,
agudos y navegación. Giro positivo en CC10 del jog B tiene cobertura de protocolo/
decoder, pero aún no una captura física específica en ese sentido.

## Efectos y estados

Los slots comienzan con Delay, Reverb, LPF y HPF. **Asignar FX** añade Flanger,
Tremolo, Gate o Crusher a cualquiera de ellos y conserva la selección al cerrar.
Los botones físicos siguen el número del slot, incluso tras reasignarlo.
Si eliges un efecto que ya estaba en otro slot, ambos se intercambian.

Se validó en vivo que FX1–FX4 lanzan los cuatro efectos nuevos y llegan al DSP.
Se capturaron sus pulsaciones/liberaciones. El usuario confirmó los cuatro LEDs
encendidos por salida MIDI; el feedback FX refleja la selección de software y
se apaga al cerrar. Otros indicadores todavía no están implementados/validados.
Modo Mantener se verificó con bytes físicos capturados y el recorrido Qt/audio;
esto se distingue del recorrido físico en vivo utilizado para Fijar.

Reasignar/FX OFF centra los mandos de software. Los mandos físicos no son
motorizados: céntralos antes de reaplicar. Soft takeover queda pendiente.

## Audio de la mesa

Si `audio.output_device` está vacío, `audio.preferred_outputs` prefiere la Inpulse
500 por Windows WASAPI cuando está disponible. Si no está, se usa el dispositivo
predeterminado. No cambia el dispositivo predeterminado de Windows.

En la máquina probada, WASAPI rechaza streams de dos canales y acepta cuatro.
PILLDJ abre los canales físicos requeridos por el dispositivo, mantiene DSP
estéreo, envía master por 1–2 y deja 3–4 en silencio. No implica bus PFL ni Sandbox.
Master, auriculares, micrófono y auxiliar incluyen controles de hardware que no
se duplican indiscriminadamente en software.

Se probaron 44100 Hz y bloques de 1024. No se certifica ASIO, sesiones prolongadas,
todos los drivers ni conexión/desconexión de audio en caliente. Para cambiar el
dispositivo o reconectar tras un fallo, detén la reproducción y reinicia PILLDJ.

## Evidencia y repetición

Los cuatro bancos nuevos de la UI son funcionales desde ratón. Su evidencia
`verification/banks-native.json` usa salida Realtek, no certifica botones MIDI
de bancos ni loop de la Inpulse. El perfil físico previo sigue siendo parcial;
no se habilitan bindings nuevas sin captura. Hot Cue MIDI conserva su semántica.

- `verification/inpulse-controller-live.json`: prueba física fuente→Qt→DSP→WASAPI;
  cuatro FX activos, 1613 callbacks, cero underflows y JSONL incremental real.
- `verification/inpulse-fx4-release.json`: pulsación/liberación final adicional de FX4.
- `tests/fixtures/inpulse500-midi-observed.json`: subconjunto de bytes físicos para
  regresiones de protocolo; una replay no se etiqueta como nuevo evento físico.
- `verification/inpulse-performance-exe.json`: performance del EXE anterior pasó.
- `verification/inpulse-stems-exe.json`: stems del EXE anterior falló; no certificada
  esa entrega. El rediseño actual se ejecuta desde Python y no está compilado.

`--verify-performance REPORT.json` prueba automáticamente ocho FX, scratch,
nudge y Slip, sin armar entradas MIDI. `--verify-controller REPORT.json` abre una
prueba física explícita de los cuatro FX y graba JSONL; durante esa prueba permite
provisionalmente los botones documentados para contrastarlos, sin cambiar el
perfil distribuido ni marcarlo como certificado. Conservarla conectada y pulsar/
soltar FX1–FX4 cuando la ventana lo indique. Son pruebas con señales identificadas
como fixtures, no análisis musical prefijado en reproducción normal.

Referencia: [protocolo MIDI oficial](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse500/DJControlInpulse500_MIDI_Commands.pdf).

Precisión visual del usuario (20/12): LOOP celeste y SLICER azul oscuro/morado.
La UI aplica celeste/azul violeta a bancos y pads, con luz de disponibilidad y de
actividad. GAIN/HIGH/MID/LOW conservan referencia y valor al elegir Isolator u otro
modo; los cuatro permanecen visibles en la misma posición. AUX está en SETUP →
EQ adicional y no aparece en el panel físico. No se modifican mappings ni se dan por
validadas nuevas salidas RGB físicas.
