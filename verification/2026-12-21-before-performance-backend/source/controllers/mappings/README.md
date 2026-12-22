# Mappings de controladores

Cada JSON define `name`, `type` y `verified`. Solo se abren perfiles verificados;
una binding puede tener además `verified: false` y permanecer desactivada dentro
de un perfil parcial. Registrar la procedencia, captura y cobertura real antes
de activar. Un test de parser no certifica por sí solo un controlador físico.

Instinct es el borrador HID heredado, desactivado. Inpulse 500 tiene su propio
perfil MIDI parcial y evidencia de hardware: [uso/alcance](../../docs/inpulse-500.md).
`validation.enabled_controls` y `pending_controls` enumeran el alcance exacto.

## Identificación y campos comunes

- `port`: nombre MIDI exacto; o `port_prefix`: modelo exacto más sufijo numérico
  opcional de Windows. No es una búsqueda libre por substring.
- `output_port_prefix`: salida MIDI del mismo modelo para feedback.
- `vid`/`pid`: solo HID, enteros o cadenas decimales/hexadecimales con `0x`.
- `buttons`, `faders`, `encoders`: bindings con nombres únicos.
- `action`: acción semántica, `deck`: A/B si corresponde y `args`: parámetros
  declarativos como slot, clear, ticks_per_turn o volume_max. No bytes en Python.
- `verified`: por binding; omitir hereda el estado del perfil. Las bindings
  pendientes del perfil Inpulse lo especifican explícitamente como false.

## MIDI

Canales numerados desde cero, conforme a mido/status MIDI. Una nota usa `type:
"note"`, `code` y `channel`. Por defecto actúa solo al pulsar. `edges: "both"`
conserva pulsación/liberación y elimina repeticiones del mismo estado, para FX
momentáneos, pads y touch. Note-off y note-on de velocidad cero son liberación.

Un continuo de 7 bits usa `type: "cc"`, `code`, `channel` y `range`. Un continuo
`type: "cc14"` añade `lsb`; combina MSB/LSB de la misma fuente/binding y publica
al recibir LSB después de MSB. `range` documenta el rango del protocolo. `center`
y `center_deadband` permiten tratar el detente como 0.5 exacto; fuera se normaliza
por cada mitad. No juntar bytes de otro puerto, canal o control.

Un encoder con `encoding: "twos_complement_7bit"` conserva signo/magnitud como
`delta`: 1/127 son +1/-1, cero se ignora. No normalizarlo como fader absoluto.
La resolución/sensibilidad de jog va en `args`, con procedencia y límites de
cobertura registrados. Touch es una binding separada: no deducirlo de pitch.

Acciones implementadas: play_pause, cue, sync, volume, pitch, crossfade, filter_fx,
eq_low/eq_mid/eq_high/gain, hotcue, load, browse, jog_touch, jog_move, vinyl y slip.
El hecho de existir una acción no activa una binding sin validar.

## Feedback

`feedback` relaciona claves de estado de PILLDJ con mensajes note-on documentados:
`channel`, `code`, `on`, `off` y `verified`. Se envían fuera del callback de audio,
solo al cambiar el valor; al cerrar se apagan los indicadores mapeados. La Inpulse
500 tiene feedback FX confirmado por el usuario; no se atribuye esa confirmación
a todos los LEDs de la mesa.

## HID y límites

Un botón HID requiere `byte` y `mask` reales; se detecta el flanco. Un eje requiere
`byte` y `range`. Los ejes multibyte y Automap/sysex siguen pendientes. No reutilizar
el VID/PID de otro modelo ni activar el borrador Instinct para la Inpulse 500.

## Capturas y activación

Registrar modelo/puerto, mensajes observados, bindings y sus acciones sobre el
deck correcto, incluidos release cuando proceda. Contrastar el protocolo oficial,
añadir regresión y conservar límites de dirección/rango/casos no capturados. Los
rangos de protocolo y los valores efectivamente recorridos son evidencia distinta.

`controllers/capture.py` escribe JSONL en un worker y drena la cola al cerrar. No
reescribir todo el historial por movimiento: una ráfaga de jog puede saturarlo.
`tests/fixtures/inpulse500-midi-observed.json` contiene bytes físicos seleccionados
para replay; no se presentan esos tests como nueva pulsación física.

La prueba explícita `--verify-controller` puede armar provisionalmente botones
FX documentados para contrastarlos; no cambia el perfil distribuido ni certifica
controles automáticamente. Registrar sus resultados antes de actualizar JSON.
