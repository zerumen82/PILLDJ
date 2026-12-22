# PILLDJ

Consola DJ local para Windows, escrita en Python 3.11+ con PyQt6, con una muestra nativa Qt Quick en desarrollo. Dos decks, mixer real, análisis local, controladores MIDI/HID y backend con named pipe local.

> Estado: proyecto en desarrollo activo. La UI PyQt es la principal; Qt Quick es una muestra conectada al mismo backend. No hay build de distribución autorizado actualmente.

## Capturas

### UI PyQt (principal)

![PILLDJ PyQt](docs/images/pilldj-ui-pyqt.png)

### Muestra Qt Quick (en desarrollo)

![PILLDJ Qt Quick](docs/images/pilldj-ui-qtquick.png)

## Qué hace

- **2 decks** con carga asíncrona, remuestreo, volumen, ganancia, pitch y seek.
- **Mixer real**: crossfader con curvas, EQ por deck (Traditional / Isolator / 4 bandas), Filter/FX.
- **Waveforms y medidores reales** (RMS dBFS), no simulados.
- **Análisis local** en proceso separado: BPM, beats detectados y nota dominante.
- **SYNC** puntual por tempo/fase cuando hay beats válidos.
- **Performance**: 8 Hot Cues por deck (persistentes), Loop Roll, AUTOLOOP, Slicer, Sampler local.
- **FX**: Delay, Reverb, LPF, HPF, Flanger, Tremolo, Gate, Crusher (asignables).
- **Jogs**: scratch/nudge, Vinyl/CD y Slip.
- **Biblioteca**: discos/carpetas, búsqueda, arrastrar a MIX, lista MIX persistente, análisis por carpeta.
- **Controladores**: Hercules DJControl Inpulse 500 (perfil MIDI parcial validado por evidencia; no paridad completa).
- **Backend local**: servicios sin Qt + named pipe local JSON (protocolo acotado) + host opcional sin Qt.
- **Stems locales** (opcional, entorno separado): HTDemucs / EZRemix / Modern / Stems.

## Requisitos

- Windows
- Python 3.11+
- Dependencias instaladas previamente en `venv` (reproductor) y opcionalmente `.venv-stems`

No se instalan paquetes/modelos automáticamente.

## Ejecución (desarrollo)

```powershell
Set-Location D:\PROJECTS\PILLDJ
.\venv\Scripts\python.exe main.py
```

Muestra Qt Quick (desarrollo):

```powershell
Set-Location D:\PROJECTS\PILLDJ
.\venv\Scripts\python.exe frontend-qt\launch.py
```

## Pruebas y calidad

```powershell
.\venv\Scripts\python.exe -m unittest discover -s tests -v
ruff check --no-cache main.py audio backend controllers protocol ui utils tests
ruff format --check main.py audio backend controllers protocol ui utils tests
.\venv\Scripts\python.exe -m pip check
```

## Configuración y datos

- `config.json`: parámetros de audio/DSP/UI/análisis/performance.
- `branding.json`: identidad/versión visible.
- Datos locales: `%LOCALAPPDATA%\PILLDJ` (logs, hotcues, caché de biblioteca/análisis).

Variables útiles:

| Variable | Uso |
|---|---|
| `PILLDJ_CONFIG` | Overrides JSON sobre `config.json` |
| `PILLDJ_MAPPINGS_DIR` | Carpeta alternativa de mappings MIDI/HID |
| `PILLDJ_DATA_DIR` | Carpeta alternativa de logs/datos |

## Documentación

- [Índice de docs](docs/README.md)
- [Uso](docs/uso.md)
- [Arquitectura](docs/arquitectura.md)
- [Configuración](docs/configuracion.md)
- [Verificación](docs/verificacion.md)
- [Estado y límites](docs/estado.md)
- [Renombrado y compatibilidad](docs/renombrado-pilldj.md)

## Límites conocidos

- No se certifica ASIO ni paridad completa de hardware.
- Inpulse 500: validación parcial por evidencia (no toda la mesa).
- Automix y preescucha por salida independiente pendientes.
- Qt Quick es muestra en desarrollo (no reemplazo completo de PyQt).
- Build de distribución suspendido por decisión del usuario.

## Licencia

No se ha definido licencia en este repositorio todavía.
