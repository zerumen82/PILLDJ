# Propuesta concreta de separación local

Equipo comprobado: RTX 3060 Ti con 8192 MiB de VRAM y 34302353408 bytes de RAM.
El venv de PILLDJ no tiene torch, torchaudio, demucs ni onnxruntime.

Para obtener stems a partir de una mezcla propongo un entorno Python separado
`.venv-stems`, PyTorch/TorchAudio 2.7.1 compatibles entre sí, Demucs 4.0.1 y el
modelo HTDemucs de cuatro fuentes: voz, batería, bajo y otros. No se modificaría
el entorno de reproducción. La inferencia se ejecutaría fuera de Qt/audio y
guardaría stems reales en caché local para reproducirlos después.

La descarga de paquetes GPU puede ocupar varios GB; reservar hasta 8 GB para
entorno, caché de instalación y modelo es un presupuesto propuesto, no un tamaño
medido. La caché de audio separado crece adicionalmente con las pistas.

El repositorio original de Demucs está archivado. Esta elección se propone como
implementación conocida y aislada; sus versiones y funcionamiento en el equipo
deben comprobarse antes de acreditarla. No se garantiza separación en tiempo real
ni equivalencia algorítmica con VirtualDJ.

HTDemucs proporciona cuatro fuentes. Una versión propia tipo ModernEQ puede
usar esas fuentes y bandas de la batería, identificando esa adaptación; no se
presentaría como un modelo que extrae cinco fuentes instrumentales independientes.
EZRemix agruparía las fuentes reales en voz, instrumentos y ritmo.

Fuentes consultadas el 19/12/2026:

- [Demucs oficial](https://github.com/facebookresearch/demucs).
- [Versiones compatibles de PyTorch/TorchAudio](https://pytorch.org/get-started/previous-versions/).
- [Modelo HTDemucs](https://github.com/facebookresearch/demucs/blob/main/demucs/remote/htdemucs.yaml).

El usuario autorizó explícitamente en esta sesión instalar el entorno separado,
PyTorch/TorchAudio 2.7.1, Demucs 4.0.1 y descargar HTDemucs. Esta autorización
levanta el aplazamiento de IA para este bloque concreto de separación local.
No se amplía a instalar otros modelos o paquetes ajenos al bloque.

## Implementación comprobada

Instalados en `.venv-stems`: torch 2.7.1+cu126, torchaudio 2.7.1+cu126,
Demucs 4.0.1 y sus dependencias. Versiones completas: `requirements-stems-lock.txt`.
El entorno del reproductor sigue sin torch/torchaudio/demucs.

Modelo oficial descargado: `955717e8-8726e21a.th`, 84141911 bytes, SHA256
`8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4`.
Se valida el checksum distribuido por Demucs. La carga mantiene weights_only y
permite explícitamente HTDemucs, Fraction y los tipos NumPy concretos del
checkpoint; no se habilita pickle arbitrario para sortear la compatibilidad.

La prueba GPU produjo cuatro WAV FLOAT de 352800 frames a 44100 Hz desde una
fixture de ocho segundos: 5.359 s de procesamiento medido y 577916416 bytes de
memoria GPU máxima asignada. La suma difiere de la entrada como máximo
2.794e-9 después de asignar el residuo a otros. Evidencia:
`verification/stems-setup.json`, `stems-inference/manifest.json` y sus WAV.
Esto verifica inferencia y reconstrucción; no acredita calidad de aislamiento
sobre voces/instrumentos musicales.

### Controles reales por deck

| Modo | Graves / control inferior | Medios | Agudos | Cuarto control |
|---|---|---|---|---|
| EZRemix | Batería | Voz | Bajo + otros | — |
| Modern, adaptación propia | Bajo + graves de batería | Voz + otros + batería residual | Agudos de batería | — |
| Stems | Bajo | Voz | Batería | Otros |

Modern divide la batería mediante los dos crossovers configurados y conserva
el residuo en el grupo central. No extrae hi-hat/bombo como fuentes IA distintas.
Centro = unidad; mínimo = corte total; máximo = +6 dB configurables. Pitch y seek
se aplican a todas las fuentes en las mismas posiciones. Los filtros y FX siguen
operando después de la mezcla de fuentes; el EQ tradicional se omite en esos
modos. Cambiar de archivo retira las opciones avanzadas hasta tener sus fuentes.

La UI prepara con el botón Stems, añade los tres modos solo al deck preparado y
cancela el trabajo al cambiar pista/cerrar. La GPU procesa un trabajo cada vez
dentro de una instancia. La caché identifica contenido y parámetros, valida los
SHA256 de cada WAV, duración/canales y rutas. Se compensa el residuo tras el
remuestreo para que el neutro coincida con el audio del motor.

Rutas configuradas en `stems.environment` y `stems.directory`; modelo/caché bajo
LOCALAPPDATA/PILLDJ. Para el EXE, el entorno relativo se resuelve respecto a
la carpeta que contiene `dist`. No hay instalaciones ni descargas automáticas
al reproducir una pista. El worker va como recurso en el EXE, sin empaquetar torch.

Prueba UI/fuente: `verification/stems-python.json`, tres modos recorridos,
86 callbacks y cero underflows, también mientras el separador trabajaba con
reproducción activa. Cancelación real: `verification/stems-cancel.json`; sin
proceso huérfano detectado. Build/EXE se registran en memory.md al terminar.
