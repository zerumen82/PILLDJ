# Renombrado completo a PILLDJ

Decisión expresa del usuario: «DOCUMENTALO TODO, Y CAMBIEMOS EL NOMBRE AL
PROYECTPO Y ATODO Y ES PILLDJ». Nombre vigente: **PILLDJ**.

## Identidad activa

| Elemento | Nombre/ruta actual |
|---|---|
| Proyecto físico y directorio de trabajo | `D:\PROJECTS\PILLDJ` |
| Ventana, cabecera y nombre Qt | PILLDJ |
| Configuración de identidad | `branding.json` |
| Compilación | `PILLDJ.spec` |
| Binario | `dist\PILLDJ.exe` |
| Datos locales | `%LOCALAPPDATA%\PILLDJ` |
| Preferencias Qt | Organización PILLDJ, aplicación MainWindow. |
| Variables | PILLDJ_CONFIG, PILLDJ_MAPPINGS_DIR, PILLDJ_DATA_DIR. |

## Compatibilidad y datos

Las variables nuevas tienen prioridad; si faltan, se acepta su equivalente
VIRTUALIADJ_CONFIG / VIRTUALIADJ_MAPPINGS_DIR / VIRTUALIADJ_DATA_DIR. Esos nombres
solo quedan como contratos de migración. PILLDJ_DATA_DIR conserva el significado
anterior de carpeta de logs; el modelo/caché usa el directorio local estándar.

Al arrancar se copian archivos antiguos ausentes en el destino. No se sobrescriben
archivos PILLDJ existentes ni se borra el origen. Se conserva el modelo HTDemucs y
sus WAV/manifiestos, sin volver a descargarlos. La migración real copió 46 archivos,
151898507 bytes; el checkpoint conserva SHA256
`8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4`.
Detalle: `verification/pilldj-data-migration.json`.

QSettings copia solo claves ausentes desde la organización anterior, conservando
geometría, splitters y cabecera de tabla y dando prioridad a valores PILLDJ nuevos.
El origen permanece disponible. Las pruebas usan archivos INI reales aislados.

## Carpeta anterior y entornos

Windows mantuvo abierta la carpeta original y rechazó renombrar su raíz. Se
trasladaron sus 28 elementos a la carpeta física PILLDJ. En la ruta anterior se
mantuvieron junctions para directorios y hardlinks de compatibilidad para archivos
superiores; no hay una segunda copia independiente del proyecto.

**Trabajar y editar desde `D:\PROJECTS\PILLDJ`**. La ruta anterior existe para la
sesión abierta, launchers de entornos e informes históricos. Reabrir el proyecto
con el directorio canónico evita editar por la ruta heredada. No se deben borrar
esos accesos mientras se dependan de los launchers anteriores.

Se actualizaron los scripts de activación y pyvenv.cfg. Se reutilizan los paquetes
instalados; se recomienda `python -m pip` y `python -m PyInstaller` del entorno
canónico. La migración de carpetas está registrada en
`verification/pilldj-folder-migration.json`.

## Archivos históricos

Los ejecutables previos conservan su nombre original en el archivo histórico
`verification/legacy-dist/`. Los JSON, capturas, WAV, logs, ZIP y la bitácora previos
conservan identidad/rutas/hashes: son evidencia histórica, no entregas actuales.
El binario activo es únicamente `dist\PILLDJ.exe`. Para recuperar un respaldo,
volver a colocarlo en el nivel dist con su nombre original; no son entregas
actuales ni se garantiza la separación al ejecutarlos desde el archivo histórico.

Las referencias a VirtualDJ, Serato, Hercules y HTDemucs no se renombran: identifican
productos externos y fuentes. Los estudios HTML actualizan la marca propia, pero
siguen siendo propuestas y no sustituyen capturas de la aplicación real.

## Comprobaciones de la migración

Pruebas de identidad visible, prioridad de variables nuevas, alias antiguos,
configuración parcial, copia exacta de bytes sin sobrescritura y QSettings.
Verificación del EXE PILLDJ y separación en el entorno trasladado. Las cifras y
huella finales se registran en `verification/final-pilldj-summary.json` y memory.md.

## Resultado comprobado de esta etapa

86 unittest, lint y build verdes. El EXE se identifica como PILLDJ tanto en Qt
como en los metadatos Windows; su nombre original de archivo es PILLDJ.exe.
La versión técnica 0.0.0.0 de branding no declara un release semántico publicado.
Las cadenas FileVersion/ProductVersion permiten que FileVersionInfo de .NET
resuelva los demás nombres; se comprobó su lectura real en Windows.
[Referencia Microsoft](https://github.com/microsoft/referencesource/blob/main/System/services/monitoring/system/diagnosticts/FileVersionInfo.cs).

pilldj-console.json pasó en 1280×720 con 108 callbacks y cero underflows. El mismo
EXE pasó pilldj-stems.json con 87 callbacks y cero underflows; el worker procesó
una entrada nueva en CUDA desde las rutas PILLDJ, confirmado en pilldj-fresh-worker.json.
Los dos entornos pasan pip check después del traslado. Se copiaron dos claves
QSettings reales y los datos de separación conservan su checksum.
La revisión independiente sigue pendiente; no se presenta como APPROVE.
