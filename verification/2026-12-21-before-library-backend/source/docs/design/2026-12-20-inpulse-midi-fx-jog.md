# Inpulse 500 física, FX asignables y jog

Continuación del bloque de vinilo/performance aprobado. El usuario añade como
requisito manejar PILLDJ desde la Hercules DJControl Inpulse 500 y pide SYNC y
más efectos asignables. Autoriza/conecta el dispositivo para probarlo. No se
instalan paquetes, drivers ni modelos.

## Plan de ejecución

1. Comprobar puertos reales y contrastar el protocolo oficial con capturas.
2. Preservar pulsación/liberación, valores MIDI de 14 bits y encoders relativos;
   conservar mapeos JSON y validación individual de controles.
3. Ampliar cuatro slots FX con Flanger, Tremolo, Gate y Crusher; asignación desde
   UI, memoria de efectos continua entre buffers y guardado QSettings.
4. Sustituir cambio permanente de pitch del jog por scratch bidireccional,
   nudge temporal CD/borde y Slip. Compartir comandos entre ratón y MIDI, con
   tokens para proteger cargas y gestos nuevos. No I/O ni locks en audio.
5. Pruebas de interpolación real, límites, liberaciones, estados de fuentes y
   continuidad; captura incremental, salida física, lint y build. Separar lo
   observado en hardware de lo verificado solo por protocolo/regresión.

## Referencias

- [Protocolo MIDI oficial Hercules](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse500/DJControlInpulse500_MIDI_Commands.pdf).
- [Soporte del modelo](https://support.hercules.com/es/product/djcontrolinpulse500-es/).
- [Referencia de interoperabilidad Mixxx, código del jog y su resolución](https://github.com/mixxxdj/mixxx/blob/main/res/controllers/Hercules-DJControl-Inpulse-500-script.js).
- [Referencia de mensajes de touch, con discrepancia respecto a una fila del PDF](https://github.com/mixxxdj/mixxx/blob/main/res/controllers/Hercules_DJControl_Inpulse_500.midi.xml).

El PDF tiene una fila de touch que se solapa con tempo; las capturas reales
contienen note-on de touch y CC de rotación. No inferir el toque del fader de pitch.
No se copia el motor/implementación de Mixxx; los números de protocolo son datos
de interoperabilidad. La sensibilidad y el comportamiento musical son propios.

## Datos y límites de verificación

Windows observó entrada DJControl Inpulse 500 0, salida DJControl Inpulse 500 1
y cuatro canales de salida de audio. SYNC A/B, PLAY, touch/rotación de jogs, varios
pads y controles continuos quedaron registrados. El usuario confirmó visualizar
el encendido de cuatro indicadores FX enviado por MIDI.

La captura diagnóstica inicial reescribía el JSON completo por evento y acumuló
retraso al girar jogs. El registro acabó antes de consumir toda la cola; no prueba
ausencia de mensajes FX en la mesa. Se sustituye por JSONL incremental en worker.
Una regresión escribe y recupera 10000 eventos sin perder el final de la cola.

La validación física se completa con nuevas capturas y comportamiento de PILLDJ.
No marcar controles como verificados por haber leído solamente una tabla. No
afirmar compatibilidad completa ni APPROVE independiente sin esa evidencia.

La primera ruta de audio sigue siendo master estéreo. La existencia de cuatro
canales en el dispositivo no implementa por sí sola el bus PFL/Sandbox. Los
controles de master/auriculares/micrófono/aux de hardware no deben aplicar además
una segunda ganancia software sin necesidad. Loops, bancos extra y preescucha
siguen siendo bloques posteriores; no se muestran como implementados.
