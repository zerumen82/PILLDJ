# Suplemento del review — Qt Quick

**APPROVE** técnico del prototipo de desarrollo y de las correcciones revisadas. No acredita paridad ni diseño final.

Checks independientes: CTest 2/2 verde (0,20 s), Ruff check/format verdes, qmllint y build dependencia Quick sin warnings/errores.

Evidencia ampliada inspeccionada: 3230 callbacks/cero underflows; UI detenida 351.1226 ms mientras se observaron 52 callbacks. Overlay/restauración conservan geometría; ondas superiores y transporte del overlay visibles. Ambos decks reproducen; salida muestreada, reconexión al mismo host y cierre de audio correctos; stderr vacío.

Capturas overlay y 1280×720 inspeccionadas. Pendiente visual P2: en 1280×720 los diales EQ quedan muy pequeños y las etiquetas FX se recortan. Registrar esa deuda; no afirmar usabilidad/paridad del diseño compacto.

Código revisado incluye log UTF8 rotativo del launcher, rechazo recursivo de NaN al codificar, alturas acotadas y controles de overlay. Sin nuevos bloqueantes técnicos dentro del alcance documentado. Huellas y límites en qt-review-supplement.json.
