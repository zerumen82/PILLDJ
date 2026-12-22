# Hot Cues persistentes — PILLDJ

Continuación del bloque de performance aprobado y del siguiente paso señalado
en el estado del proyecto. El usuario indicó «SIGUE». Sin dependencias nuevas.

## Plan y aceptación

1. Añadir regresiones con WAV/JSON reales: guardar, reabrir, renombrar, cambiar
   frecuencia de audio, borrar, sustituir el contenido y conservar errores.
2. Asociar snapshots y eventos de edición a su pista en `audio/deck.py`.
3. Implementar `utils/hotcues.py`: identidad de contenido, segundos, caché en
   memoria, worker de disco y escrituras atómicas. Ningún I/O/lock en audio.
4. Integrar carga, recogida periódica y cierre en `ui/main_window.py`/`main.py`.
5. Verificar pads Qt, suite, lint, build y dos procesos nativos consecutivos;
   el segundo debe recuperar exactamente los frames guardados por el primero.

El beneficio es conservar preparación musical sin cambiar el transporte ni el
layout aprobado. Se mantiene la protección frente a liberaciones antiguas.

## Formato y ejecución

`performance.cue_directory` elige la subcarpeta local, por defecto `hotcues`.
Un JSON por SHA-256 de los bytes completos del archivo musical:

```json
{"version": 1, "key": "<sha256>", "points_seconds": [null, 12.5, null, null, null, null, null, null]}
```

Es un ejemplo de formato, no puntos introducidos en producción. La carga calcula
la identidad fuera de Qt/audio y comprueba que el archivo no cambió durante
decodificación/hash. El nombre/ruta no participa. Los tiempos se convierten al
rate del motor; se descartan posiciones fuera de la duración. Los valores no
finitos, negativos, tipos y esquemas incompatibles se rechazan con aviso.

El callback conserva tuplas de frames asociadas al objeto de pista y emite solo
ediciones por slot. Qt vacía esas colas, actualiza memoria y encola escrituras.
La carga aceptada relee esa memoria antes de publicar la pista. Nunca llega una
restauración posterior que sustituya puntos creados por el usuario en esa carga.
El worker escribe un temporal en la misma carpeta, confirma sus datos y ejecuta
`os.replace`. El cierre normal detiene el productor de audio y confirma lo pendiente.

## Fallos y límites

Los errores de disco no impiden usar los pads en memoria: quedan en log/barra de
estado. Un fallo de escritura se reintenta con nuevos cambios o al cerrar. Un
registro dañado se protege contra sobrescritura durante la sesión; conservarlo
permite investigar/recuperar sus datos antes de reemplazarlo manualmente.

Los dos decks comparten el almacén, con actualización por slot. Los pads de pistas
ya cargadas no se sincronizan visualmente: recargar para refrescar. En un mismo
slot gana el último evento recogido por Qt, no hay orden global de pulsaciones.
No se coordinan varias instancias; usar una para editar. Modificar etiquetas o
recodificar cambia el hash, aunque la música suene igual. Hash completo añade
lectura al cargar archivos grandes; no hay cuota/limpieza UI de estos metadatos.
Un cierre forzado puede perder lo aún no recogido/confirmado. El reemplazo atómico
no equivale a garantía frente a todos los fallos de disco/alimentación.

## Evidencia

Pruebas, runtime, binario y resultado final se registran en
`verification/final-hotcues-summary.json` y `memory.md`. La revisión independiente
con APPROVE sigue pendiente y no se sustituye por estas comprobaciones.
