# Botonera FX y sincronización

Petición del usuario: efectos y botones como Hercules para lanzarlos durante la
mezcla. Se conserva el diseño neón aprobado y el plan de beats/SYNC.

Se consultaron el producto y el manual oficial de DJControl Inpulse 500: combinan
una sección de botones FX con controles giratorios y pads retroiluminados. La
adaptación propia usa cuatro botones por deck; no copia su mapping ni afirma
que sea el modelo físico del usuario.

- [Producto oficial Hercules](https://www.hercules.com/en/product/djcontrol-inpulse-500/).
- [Manual oficial](https://ts.hercules.com/download/sound/manuals/DJC_Inpulse500/DJControl_Inpulse_500_User_Manual_EN.pdf).

## Referencia posterior confirmada

El usuario ha elegido expresamente **DJControl Inpulse 500** para la UI. La
consulta del modelo queda resuelta. La botonera genérica descrita aquí es el
estado implementado anterior a la redistribución; no son los ocho pads de
performance del hardware. Dirección vigente: [Inpulse 500](2026-12-19-inpulse-500.md).

## Comportamiento implementado

Cuatro pads visibles por deck: delay, reverb, LPF y HPF. Sus colores, etiquetas,
cortes, intensidad inicial y rampas residen en config.json. Se pueden combinar.
Fijar conmuta con clic; Mantener activa durante la pulsación y libera al soltar,
ocultar o desactivar la ventana. Cambiar modo suelta efectos para evitar estados
retenidos. OFF actúa solo en ese deck. Las luces reflejan el estado real.

La activación del pad quita bypass; el checkbox del mixer se sincroniza. DRY/WET
escala la contribución procesada sobre la mezcla propia de delay/reverb. El EQ
permanece operativo con FX apagados o bypass. Los cuatro efectos empiezan off.
Las rampas por defecto son 5 ms al activar y 15 ms al apagar. El mínimo del nivel
es seco. El release atenúa la contribución, no conserva una cola completa.

El callback conserva filtros/delay/reverb y sus memorias en marcha para evitar
congelar buffers entre activaciones. La UI publica un estado inmutable de
activaciones/nivel. No hay I/O, locks ni llamadas Qt en audio.

## Beats y SYNC

El análisis retiene los beats obtenidos de librosa y su cobertura. Se convierten
a frames del motor al cargar resultados y se dibujan en waveforms reales. El
panel temporal sigue el playhead; el overview conserva toda la duración. No se
inventan beats ni compases fuera del análisis.

SYNC encola las identidades de ambas pistas. El callback consume primero carga/
seek/play de ambos decks y alinea tempo y fase antes de renderizar ese bloque.
Busca la posición con la misma fase más cercana entre beats detectados. Rechaza
órdenes obsoletas, BPM ausentes y velocidades fuera del rango. Sin cobertura de
beats en ambas posiciones solo ajusta tempo y muestra TEMPO. Es una corrección
puntual; no hay bloqueo permanente, preservación tonal ni downbeat sync.

## Verificación

66 unittest (incluida lectura real de prioridad Win32): DSP real, impulso retardado, filtro, pads A/B, ratón Qt,
liberación al desactivar, layout 1280×720, BPM/beats detectados, conversión de
sample rate, fase, límite y cambio de pista. Logs en tests-fx-beatgrid.log.

La prueba nativa de fuente fx-python.json recorrió los cuatro FX, OFF y la
combinación delay+reverb con dos WAV: 86 callbacks, cero underflows y 15/16 beats.
La fase de ambos al inicio del bloque SYNC fue 0.1832303779. Se guardaron PNG y
WAV de fragmentos. El resultado del build y EXE se registra en memory.md.

No se certifican controladora física, escucha musical ni review independiente.

### Comprobación estricta de resolución y carga

La pasada nativa final de fuente fx-python-720.json confirma 1280×720 y siete
etapas completas, 98 callbacks y cero underflows. Se corrigieron diferencias de
altura respecto al backend offscreen y el test espera cada etapa aunque Qt
retrase un repintado. Tras observar underflows en una pasada previa, los hijos
de análisis usan BELOW_NORMAL configurable, comprobado con GetPriorityClass.
La ausencia de underflows corresponde a las pasadas registradas, no a una
certificación para toda carga/sesión. Las evidencias fallidas se conservan.

EXE final: fx-exe.json pasó en 1280×720, 98 callbacks y cero underflows.
Regresión de fuentes del mismo EXE: stems-after-fx.json pasó con 89 callbacks,
cero underflows y tres modos. Huella del binario en final-fx-summary.json.

## Redistribución Inpulse 500 posterior

La implementación vigente pasa de cuatro lanzadores en cada deck a un rack de
cuatro selectores centrales con cantidad A/B independiente. Los decks ahora
contienen ocho pads Hot Cue reales cada uno. El comportamiento descrito al inicio
de este documento corresponde al bloque genérico anterior; la dirección y uso
vigentes están en [Inpulse 500](2026-12-19-inpulse-500.md) y README.
