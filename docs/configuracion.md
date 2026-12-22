# Configuración de PILLDJ

`config.json` es la fuente de defaults. PILLDJ_CONFIG apunta a un JSON parcial
fusionado recursivamente; un formato de audio inválido falla explícitamente.
PILLDJ_MAPPINGS_DIR cambia los mappings y PILLDJ_DATA_DIR cambia solo los logs.
`branding.json` centraliza identidad y nombres anteriores de migración.

## Grupos y unidades

- `audio`: Hz, frames por callback, canales DSP, canales físicos, ruta master y preferencias por dispositivo/API.
- `transport`: RPM, límite de velocidad de scratch (ratio), transición/timeout en ms, tolerancia en frames y radios relativos de touch.
- `deck`: límites de pitch en semitonos, volumen lineal y puntos de waveform.
- `effects`: Hz, Q, dB, segundos, mezclas/feedback lineales y rampas en ms.
  Los valores iniciales del motor no sustituyen la posición de los mandos de UI:
  el rack inicia sin selección y con los filtros centrados/secos.
- `mixer`: curvas, umbrales, asignación y suavizado en ms; límite de ganancia dB.
- `analysis`: hop en muestras, duración máxima en segundos y prioridad Windows.
- `ui` / `appearance`: periodo Qt en ms, ventana temporal en segundos, paleta y
  métricas de layout en píxeles salvo campos explícitos en dB/RPM/escala.
- `backend`: historia y límites del JSON, cola coordinadora y transporte local.
  `ipc.enabled` abre la named pipe en el arranque normal de la consola; no crea
  un segundo motor. Los modos `--verify*` no reservan el endpoint de producción.
- `performance`: ocho slots, cuatro columnas y carpeta de persistencia del banco Hot Cue.
- `stems`: entorno externo relativo al proyecto o absoluto, nombre de modelo,
  dispositivo auto/cuda/cpu, threads, segundos de segmento, overlap y caché.
- `controllers`: intervalos y tamaños del procesamiento de mensajes genéricos.
- `logging`: nombre, bytes de rotación y número de copias.
- `verification`: fixtures y tolerancias de pruebas; no metadata de pistas reales.

La caché estándar está en LOCALAPPDATA/PILLDJ/stems. Los paths relativos del
entorno se resuelven desde la raíz de fuentes o el padre de dist en el EXE.
El formato/valores disponibles reflejan la implementación; no agregar nombres
de modos o acciones en JSON que carezcan de procesador real.

## Catálogo completo de valores distribuidos

Esta tabla se genera de la configuración real al documentar este cambio.

| Parámetro | Valor distribuido |
|---|---|
| `audio.timer_resolution_ms` | `1` |
| `audio.execution_mode` | `"process"` |
| `audio.process.bridge_period_seconds` | `0.002` |
| `audio.process.state_publish_ms` | `20` |
| `audio.process.start_timeout_seconds` | `20` |
| `audio.process.stop_timeout_seconds` | `3` |
| `audio.process.response_timeout_seconds` | `5` |
| `audio.sample_rate` | `44100` |
| `audio.block_size` | `256` |
| `audio.latency` | `"low"` |
| `audio.python_switch_interval_seconds` | `0.0005` |
| `audio.max_callback_utilization` | `0.85` |
| `audio.prefer_default_wasapi` | `true` |
| `audio.wasapi_auto_convert` | `true` |
| `audio.diagnostic_blocks` | `256` |
| `audio.diagnostic_refresh_ms` | `500` |
| `audio.channels` | `2` |
| `audio.output_device` | `null` |
| `audio.output_channels` | `null` |
| `audio.master_channels` | `null` |
| `audio.preferred_outputs` | `[{"device_contains": "DJControl Inpulse 500", "hostapi_contains": "Windows WASAPI"}]` |
| `deck.pitch_min` | `-12.0` |
| `deck.pitch_max` | `12.0` |
| `deck.volume_max` | `2.0` |
| `deck.waveform_points` | `1000` |
| `effects.eq_frequencies.low` | `200.0` |
| `effects.eq_frequencies.mid` | `2000.0` |
| `effects.eq_frequencies.high` | `10000.0` |
| `effects.eq_q` | `0.7` |
| `effects.eq_limit_db` | `24.0` |
| `effects.lpf_hz` | `20000.0` |
| `effects.hpf_hz` | `20.0` |
| `effects.filter_q` | `0.707` |
| `effects.delay_max_seconds` | `1.0` |
| `effects.delay_seconds` | `0.3` |
| `effects.delay_feedback` | `0.3` |
| `effects.delay_mix` | `0.25` |
| `effects.reverb_seconds` | `1.5` |
| `effects.reverb_decay_seconds` | `0.4` |
| `effects.reverb_mix` | `0.2` |
| `effects.eq_modes.traditional` | `"Tradicional · 3 bandas"` |
| `effects.eq_modes.isolator` | `"Isolator · corte total"` |
| `effects.eq_modes.four_band` | `"EQ · 4 bandas"` |
| `effects.four_band_frequencies.low` | `120.0` |
| `effects.four_band_frequencies.low_mid` | `500.0` |
| `effects.four_band_frequencies.high_mid` | `2500.0` |
| `effects.four_band_frequencies.high` | `10000.0` |
| `effects.isolator_crossover` | `[240.0, 2400.0]` |
| `effects.delay_feedback_max` | `0.95` |
| `effects.launcher.mode` | `"toggle"` |
| `effects.launcher.depth` | `1.0` |
| `effects.launcher.initial_active` | `[]` |
| `effects.launcher.attack_ms` | `5.0` |
| `effects.launcher.release_ms` | `15.0` |
| `effects.launcher.filter_cutoff.lpf` | `1000.0` |
| `effects.launcher.filter_cutoff.hpf` | `500.0` |
| `effects.launcher.catalog.delay.label` | `"Delay"` |
| `effects.launcher.catalog.delay.color` | `"accent_a"` |
| `effects.launcher.catalog.reverb.label` | `"Reverb"` |
| `effects.launcher.catalog.reverb.color` | `"accent_b"` |
| `effects.launcher.catalog.lpf.label` | `"LPF"` |
| `effects.launcher.catalog.lpf.color` | `"warning"` |
| `effects.launcher.catalog.hpf.label` | `"HPF"` |
| `effects.launcher.catalog.hpf.color` | `"danger"` |
| `effects.launcher.catalog.flanger.label` | `"Flanger"` |
| `effects.launcher.catalog.flanger.color` | `"accent_a"` |
| `effects.launcher.catalog.tremolo.label` | `"Tremolo"` |
| `effects.launcher.catalog.tremolo.color` | `"accent_b"` |
| `effects.launcher.catalog.gate.label` | `"Gate"` |
| `effects.launcher.catalog.gate.color` | `"warning"` |
| `effects.launcher.catalog.crusher.label` | `"Crusher"` |
| `effects.launcher.catalog.crusher.color` | `"danger"` |
| `effects.launcher.assignments` | `["delay", "reverb", "lpf", "hpf"]` |
| `effects.modulation.tremolo.rate_hz` | `4.0` |
| `effects.modulation.tremolo.depth` | `0.8` |
| `effects.modulation.gate.rate_hz` | `4.0` |
| `effects.modulation.gate.duty` | `0.5` |
| `effects.modulation.gate.edge_ms` | `2.0` |
| `effects.modulation.crusher.bits` | `8` |
| `effects.modulation.crusher.hold_samples` | `4` |
| `effects.modulation.flanger.rate_hz` | `0.25` |
| `effects.modulation.flanger.delay_ms` | `5.0` |
| `effects.modulation.flanger.depth_ms` | `3.0` |
| `effects.modulation.flanger.stereo_phase` | `0.25` |
| `effects.modulation.flanger.mix` | `0.5` |
| `ui.refresh_ms` | `20` |
| `ui.pitch_steps_per_semitone` | `100` |
| `ui.timeline_seconds` | `12.0` |
| `backend.request_history_size` | `128` |
| `ui.volume_steps_per_unit` | `100` |
| `ui.crossfade_steps` | `1000` |
| `backend.ipc.enabled` | `true` |
| `backend.ipc.io_poll_seconds` | `0.1` |
| `backend.ipc.handshake_seconds` | `5.0` |
| `backend.ipc.idle_seconds` | `60.0` |
| `backend.ipc.session_ttl_seconds` | `120.0` |
| `backend.ipc.max_sessions` | `8` |
| `backend.ipc.request_timeout_seconds` | `12.0` |
| `backend.ipc.close_timeout_seconds` | `12.0` |
| `backend.ipc.startup_timeout_seconds` | `15.0` |
| `backend.coordinator.queue_size` | `256` |
| `backend.coordinator.poll_seconds` | `0.005` |
| `backend.coordinator.call_timeout_seconds` | `10.0` |
| `backend.coordinator.close_timeout_seconds` | `10.0` |
| `backend.protocol.max_message_bytes` | `1048576` |
| `backend.protocol.read_chunk_bytes` | `65536` |
| `backend.protocol.max_depth` | `24` |
| `backend.protocol.identifier_characters` | `128` |
| `analysis.cache_version` | `1` |
| `analysis.hop_length` | `512` |
| `analysis.max_seconds` | `120.0` |
| `analysis.worker_poll_seconds` | `0.05` |
| `analysis.worker_stop_seconds` | `1.0` |
| `analysis.background_priority` | `true` |
| `controllers.poll_seconds` | `0.001` |
| `controllers.feedback_seconds` | `0.02` |
| `controllers.startup_seconds` | `15.0` |
| `controllers.join_seconds` | `1.0` |
| `controllers.report_bytes` | `64` |
| `verification.seconds` | `2.0` |
| `verification.timeout_seconds` | `90.0` |
| `verification.track_seconds` | `20.0` |
| `verification.tone_hz` | `440.0` |
| `verification.tone_level` | `0.02` |
| `verification.rhythm_bpm` | `120.0` |
| `verification.sync_fixture_offset_seconds` | `0.175` |
| `verification.sync_fixture_master_seconds` | `2.1` |
| `verification.sync_fixture_slave_seconds` | `1.27` |
| `verification.fx_high_tone_level` | `0.3` |
| `verification.fx_high_tone_hz` | `10000.0` |
| `verification.sync_phase_tolerance` | `1e-08` |
| `verification.reuse_fixture_files` | `false` |
| `verification.jog_stage_seconds` | `0.4` |
| `verification.controller_track_seconds` | `120.0` |
| `verification.controller_timeout_seconds` | `300.0` |
| `verification.controller_fx_bank` | `["flanger", "tremolo", "gate", "crusher"]` |
| `verification.controller_profile` | `"Hercules DJControl Inpulse 500"` |
| `verification.bank_stage_seconds` | `0.6` |
| `verification.bank_loop_cycles` | `2.5` |
| `verification.bank_sample_seconds` | `2.0` |
| `logging.filename` | `"error.log"` |
| `logging.max_bytes` | `2000000` |
| `logging.backup_count` | `2` |
| `mixer.curve` | `"equal_power"` |
| `mixer.smoothing_ms` | `3.0` |
| `mixer.gain_limit_db` | `12.0` |
| `mixer.assignments.A` | `"left"` |
| `mixer.assignments.B` | `"right"` |
| `mixer.curves.equal_power.label` | `"Suave · potencia constante"` |
| `mixer.curves.equal_power.kind` | `"equal_power"` |
| `mixer.curves.full.label` | `"Full · nivel completo"` |
| `mixer.curves.full.kind` | `"full"` |
| `mixer.curves.cut.label` | `"Cut · corte corto"` |
| `mixer.curves.cut.kind` | `"cut"` |
| `mixer.curves.cut.threshold` | `0.02` |
| `mixer.curves.scratch.label` | `"Scratch · corte progresivo"` |
| `mixer.curves.scratch.kind` | `"cut"` |
| `mixer.curves.scratch.threshold` | `0.08` |
| `appearance.palette.background` | `"#010203"` |
| `appearance.palette.panel` | `"#040608"` |
| `appearance.palette.raised` | `"#101418"` |
| `appearance.palette.text` | `"#DDEAF0"` |
| `appearance.palette.muted` | `"#93A1AA"` |
| `appearance.palette.line` | `"#262E33"` |
| `appearance.palette.accent_a` | `"#00E5FF"` |
| `appearance.palette.accent_b` | `"#B536FF"` |
| `appearance.palette.metal_light` | `"#77858E"` |
| `appearance.palette.metal_mid` | `"#343C42"` |
| `appearance.palette.metal_dark` | `"#0B0E11"` |
| `appearance.palette.screen` | `"#020405"` |
| `appearance.palette.shadow` | `"#000000"` |
| `appearance.palette.warning` | `"#ffd36a"` |
| `appearance.palette.danger` | `"#ff647f"` |
| `appearance.palette.success` | `"#75FF38"` |
| `appearance.palette.platter_highlight` | `"#30383D"` |
| `appearance.palette.platter_dark` | `"#06090B"` |
| `appearance.palette.cue_red` | `"#FF0000"` |
| `appearance.palette.cue_pink` | `"#E69696"` |
| `appearance.palette.cue_blue` | `"#0000FF"` |
| `appearance.palette.cue_yellow` | `"#FFFF00"` |
| `appearance.palette.cue_green` | `"#00FF00"` |
| `appearance.palette.cue_magenta` | `"#FF00FF"` |
| `appearance.palette.cue_cyan` | `"#00FFFF"` |
| `appearance.palette.cue_violet` | `"#9600FF"` |
| `appearance.palette.bank_loop` | `"#39D8FF"` |
| `appearance.palette.bank_slicer` | `"#6545FF"` |
| `appearance.palette.loop_pressed` | `"#DDFBFF"` |
| `appearance.palette.slicer_pressed` | `"#69A1FF"` |
| `appearance.metrics.width` | `1600` |
| `appearance.metrics.height` | `1000` |
| `appearance.metrics.minimum_width` | `1120` |
| `appearance.metrics.jog_radius` | `175` |
| `appearance.metrics.jog_grooves` | `14` |
| `appearance.metrics.knob_radius` | `24` |
| `appearance.metrics.gap` | `8` |
| `appearance.metrics.waveform_height` | `44` |
| `appearance.metrics.overview_height` | `38` |
| `appearance.metrics.mixer_width` | `410` |
| `appearance.metrics.pitch_height` | `215` |
| `appearance.metrics.meter_floor_db` | `-60.0` |
| `appearance.metrics.meter_ceiling_db` | `6.0` |
| `appearance.metrics.meter_segments` | `24` |
| `appearance.metrics.library_height` | `180` |
| `appearance.metrics.font_size` | `11` |
| `appearance.metrics.glow_layers` | `4` |
| `appearance.metrics.knob_drag_scale` | `0.006` |
| `appearance.metrics.beat_grid_alpha` | `85` |
| `appearance.metrics.fx_pad_height` | `44` |
| `appearance.metrics.deck_padding` | `14` |
| `appearance.metrics.deck_spacing` | `3` |
| `appearance.metrics.hotcue_pad_height` | `48` |
| `appearance.metrics.hotcue_gap` | `4` |
| `appearance.metrics.meter_height` | `72` |
| `appearance.metrics.channel_fader_height` | `105` |
| `appearance.metrics.fx_selector_height` | `44` |
| `appearance.metrics.toolbar_control_height` | `26` |
| `appearance.metrics.mixer_spacing` | `3` |
| `appearance.metrics.fx_selector_font_px` | `10` |
| `appearance.metrics.transport_button_size` | `56` |
| `appearance.metrics.bank_controls_height` | `32` |
| `appearance.metrics.brand_icon_size` | `52` |
| `appearance.metrics.fx_assignment_height` | `27` |
| `appearance.hardware.metal_texture` | `"black-anodized.png"` |
| `appearance.hardware.texture_tile_px` | `640` |
| `appearance.hardware.panel_radius` | `10` |
| `appearance.hardware.screw_margin` | `9` |
| `appearance.hardware.screw_radius` | `3.5` |
| `appearance.hardware.emission_layers` | `8` |
| `appearance.hardware.key_radius` | `6` |
| `appearance.hardware.pad_caption_px` | `10` |
| `appearance.hardware.fader_ticks` | `11` |
| `appearance.hardware.reference_width` | `1600` |
| `appearance.hardware.reference_height` | `1100` |
| `appearance.hardware.minimum_font_pt` | `8` |
| `appearance.hardware.meter_strip_width` | `18` |
| `appearance.hardware.dial_ridges` | `32` |
| `appearance.hardware.platter_ridges` | `84` |
| `appearance.hardware.platter_dimples` | `36` |
| `appearance.hardware.engraving_px` | `11` |
| `appearance.hardware.scaled_metrics` | `["jog_radius", "knob_radius", "gap", "waveform_height", "overview_height", "mixer_width", "pitch_height", "library_height", "font_size", "fx_pad_height", "deck_padding", "deck_spacing", "hotcue_pad_height", "hotcue_gap", "meter_height", "channel_fader_height", "fx_selector_height", "toolbar_control_height", "mixer_spacing", "fx_selector_font_px", "transport_button_size", "bank_controls_height", "brand_icon_size", "fx_assignment_height"]` |
| `appearance.hardware.font_family` | `"Bahnschrift"` |
| `appearance.hardware.display_font_family` | `"Consolas"` |
| `appearance.hardware.inactive_key_alpha` | `65` |
| `appearance.hardware.chassis_shade_alpha` | `155` |
| `appearance.hardware.ready_emission_scale` | `0.48` |
| `appearance.hardware.ready_rim_alpha` | `165` |
| `appearance.hardware.label_glow_radius` | `14` |
| `appearance.hardware.label_glow_alpha` | `205` |
| `appearance.hardware.encoder_steps_per_turn` | `24` |
| `appearance.hardware.encoder_drag_step_px` | `10` |
| `appearance.hardware.button_tracking_px` | `0.25` |
| `appearance.hardware.lit_text_luminance` | `0.6` |
| `appearance.hardware.pad_number_px` | `16` |
| `appearance.hardware.fx_number_px` | `14` |
| `appearance.hardware.fx_caption_px` | `10` |
| `appearance.hardware.secondary_font_px` | `11` |
| `appearance.hardware.brand_font_px` | `26` |
| `appearance.hardware.brand_tracking_px` | `3` |
| `appearance.hardware.fx_assignment_font_px` | `12` |
| `appearance.hardware.emission_alpha.key` | `85` |
| `appearance.hardware.emission_alpha.bank` | `190` |
| `appearance.hardware.emission_alpha.pad` | `225` |
| `appearance.hardware.emission_alpha.fx` | `175` |
| `appearance.hardware.emission_alpha.transport` | `145` |
| `appearance.hardware.emission_edge_alpha.key` | `15` |
| `appearance.hardware.emission_edge_alpha.bank` | `85` |
| `appearance.hardware.emission_edge_alpha.pad` | `115` |
| `appearance.hardware.emission_edge_alpha.fx` | `65` |
| `appearance.hardware.emission_edge_alpha.transport` | `20` |
| `stems.environment` | `".venv-stems"` |
| `stems.directory` | `"stems"` |
| `stems.model` | `"htdemucs"` |
| `stems.device` | `"auto"` |
| `stems.cpu_threads` | `2` |
| `stems.segment_seconds` | `7.0` |
| `stems.overlap` | `0.25` |
| `stems.shifts` | `0` |
| `stems.poll_seconds` | `0.1` |
| `stems.stop_seconds` | `2.0` |
| `stems.modern_crossover_hz` | `[240.0, 2400.0]` |
| `stems.gain_max_db` | `6.0` |
| `stems.modes.ezremix` | `"EZRemix"` |
| `stems.modes.modern` | `"Modern · adaptación"` |
| `stems.modes.stems` | `"Stems · 4 fuentes"` |
| `stems.cache_version` | `1` |
| `performance.hotcue_slots` | `8` |
| `performance.pad_columns` | `4` |
| `performance.cue_directory` | `"hotcues"` |
| `performance.loop_lengths_beats` | `[0.125, 0.25, 0.5, 1, 2, 4, 8, 16]` |
| `performance.autoloop_sizes_beats` | `[0.03125, 0.0625, 0.125, 0.25, 0.5, 1, 2, 4, 8, 16, 32]` |
| `performance.autoloop_default_beats` | `4` |
| `performance.loop_edge_ms` | `2.0` |
| `performance.slicer_beats_per_slice` | `1` |
| `performance.sample_max_seconds` | `30.0` |
| `performance.sample_gain` | `0.5` |
| `performance.sample_bank_max_mb` | `128.0` |
| `performance.banks.hotcue.label` | `"HOT CUE"` |
| `performance.banks.hotcue.color` | `"accent_a"` |
| `performance.banks.loop.label` | `"LOOP"` |
| `performance.banks.loop.color` | `"bank_loop"` |
| `performance.banks.loop.active_color` | `"loop_pressed"` |
| `performance.banks.slicer.label` | `"SLICER"` |
| `performance.banks.slicer.color` | `"bank_slicer"` |
| `performance.banks.slicer.active_color` | `"slicer_pressed"` |
| `performance.banks.sampler.label` | `"SAMPLER"` |
| `performance.banks.sampler.color` | `"accent_b"` |
| `performance.sample_edge_ms` | `2.0` |
| `performance.hotcue_colors` | `["cue_red", "cue_pink", "cue_blue", "cue_yellow", "cue_green", "cue_magenta", "cue_cyan", "cue_violet"]` |
| `transport.vinyl_rpm` | `33.333333333333336` |
| `transport.scratch_max_rate` | `8.0` |
| `transport.transition_ms` | `5.0` |
| `transport.nudge_limit` | `0.2` |
| `transport.nudge_per_turn` | `1.0` |
| `transport.nudge_timeout_ms` | `100.0` |
| `transport.touch_radius_ratio` | `0.8` |
| `transport.center_deadzone_ratio` | `0.1` |
| `transport.default_mode` | `"vinyl"` |
| `transport.slip_default` | `false` |
| `transport.settle_frames` | `0.001` |
| `library.database` | `"library.sqlite3"` |
| `library.database_timeout_seconds` | `2.0` |
| `library.tree_initial_width` | `200` |
| `library.table_initial_width` | `900` |
| `library.header_precision` | `50` |
| `library.extensions` | `[".wav", ".mp3", ".flac", ".ogg", ".aiff", ".aif", ".opus"]` |
| `library.scan_batch_size` | `64` |
| `library.job_queue_size` | `64` |
| `library.query_page_size` | `64` |
| `library.follow_symlinks` | `false` |
| `library.minimum_visible_rows` | `3` |
| `library.overlay.shortcut` | `"Ctrl+L"` |
| `library.overlay.close_after_load` | `false` |
| `library.overlay.padding` | `8` |
| `library.overlay.spacing` | `6` |
| `library.overlay.minimum_search_width` | `120` |

`performance.cue_directory` es una carpeta relativa a LOCALAPPDATA/PILLDJ; no
admite rutas absolutas ni `..`. PILLDJ_DATA_DIR sigue cambiando solo los logs.
Los JSON de cues usan esquema versionado, clave del contenido y segundos/`null`
para cada slot. Cambiar el número de slots puede hacer incompatible un registro;
los archivos incompatibles se conservan y se muestra aviso.

`verification.reuse_fixture_files` permite reutilizar WAV de prueba cuyos samples
y rate coincidan exactamente con la fixture esperada. Conserva los bytes de sus
cabeceras para verificar persistencia por contenido entre procesos.

## Audio físico, jog y FX

`audio.timer_resolution_ms=1` solicita resolución de temporizadores de Windows
mientras el motor está abierto, en cada proceso que la necesita. `null` desactiva
esa petición. Se libera al parar, también ante fallos de arranque. No significa
1ms de latencia de audio; Windows puede limitarla si la ventana está oculta y una
resolución mayor puede aumentar consumo. [Contrato de Microsoft](https://learn.microsoft.com/en-us/windows/win32/api/timeapi/nf-timeapi-timebeginperiod).
Las mediciones usan perf_counter/QPC, independientemente de esa petición.

Las colas de transporte y los cambios MIDI/widgets despiertan el puente; el
periodo de2ms es un intervalo solicitado, no una garantía de planificación.
SETUP distingue control encolado→callback e IPC→callback, ambos antes del driver.

Default actual: 256frames/44100, `latency=low`, `execution_mode=process`.
256frames son5,805ms de bloque; la latencia reportada por driver y el coste p95
se muestran en SETUP → Audio y no son una medida extremo a extremo. Se exige
`max_callback_utilization` como margen en QA. `diagnostic_blocks` limita muestras;
`diagnostic_refresh_ms` limita coste de percentiles fuera del callback.

`prefer_default_wasapi` busca la misma salida predeterminada a través de WASAPI;
`wasapi_auto_convert` permite la conversión de frecuencia de Windows compartido.
Un dispositivo explícito prevalece. No se instala ningún driver ni se promete ASIO.

`audio.process.bridge_period_seconds` regula la recogida de comandos;
`state_publish_ms` regula snapshots reales a Qt. Los timeouts acotan arranque y
cierre/comunicación. Si el padre sigue vivo, una demora de su interfaz no corta
el audio; al perder el pipe/propietario el hijo se cierra.
`python_switch_interval_seconds` se aplica al intérprete que abre el stream y se
restaura al detenerlo. `in_process` permite comparación explícita; no es fallback.
SETUP → Audio → Reiniciar audio vuelve a abrir la salida con los parámetros ya
cargados y conserva mandos/posición/Hot Cues; no edita config.json en directo.

`library.database` es relativo a LOCALAPPDATA/PILLDJ. `PILLDJ_LIBRARY_DB` permite
otra ruta para QA/datos locales. Guarda análisis válido y MIX; no audio ni tags.
Cambiar `analysis.cache_version`, hop o duración invalida resultados anteriores.

`audio.output_device` explícito prevalece sobre `preferred_outputs`. El modo
`output_channels=null` prueba el número de canales necesario y luego el máximo
informado por el dispositivo. `master_channels=null` usa los primeros canales
físicos para los canales DSP; una lista permite otra ruta, sin duplicados. Las
salidas sin ruta quedan en silencio. Solo se crea un bus master, no PFL.

`effects.launcher.catalog` define etiquetas/colores de ocho procesadores reales;
`assignments` define los cuatro slots iniciales. QSettings conserva asignaciones
normales del usuario. `effects.modulation` usa Hz, profundidad, milisegundos,
resolución en bits y retención en muestras; sus valores se validan antes del stream.

`transport` define la respuesta del jog. Los radios son proporciones del jog; RPM
rige el movimiento de audio y del dibujo. `nudge_limit` es un ratio temporal, no
semitonos. La sensibilidad MIDI de la Inpulse queda en su mapping JSON
(`ticks_per_turn`), con procedencia documentada y cobertura física acotada.

Compatibilidad: overrides antiguos `effects.launcher.pads` se fusionan al catálogo;
`appearance.metrics.rotation_rpm` se adapta a `transport.vinyl_rpm` si el override
no define el nuevo campo. `ui.jog_semitones_per_unit` queda obsoleto: el jog ya no
escribe pitch persistente.

## Identidad y metadatos de Windows

| Campo de branding.json | Valor |
|---|---|
| `name` | `"PILLDJ"` |
| `window_subtitle` | `"Neon Console"` |
| `legacy_names` | `["VIRTUALIADJ"]` |
| `binary_version` | `[0, 0, 0, 0]` |


## Materiales y escala visual

`appearance.hardware` define textura local, tamaño del mosaico, biseles, tornillos,
capas de luz, estrías, tipografías y dimensiones de referencia. `scaled_metrics`
indica qué medidas se adaptan al tamaño de la ventana; el texto conserva el mínimo
configurado. La paleta controla cian/violeta, negro y tonos metálicos. Los parámetros
visuales no alteran el audio ni habilitan controles MIDI sin evidencia.


## Bancos e importación

`performance.banks` contiene los cuatro bancos implementados, sus etiquetas y
colores. `loop_lengths_beats` debe tener una longitud positiva por pad, ordenada
sin duplicados; la región se calcula desde beats detectados. `loop_edge_ms` y
`sample_edge_ms` son rampas en muestras de tiempo real calculadas desde ms.
`slicer_beats_per_slice` es un entero positivo y exige una ventana completa.

`sample_max_seconds` limita cada archivo antes/después de decodificar;
`sample_bank_max_mb` limita samples publicados por banco (MiB de float32).
`sample_gain` es ganancia lineal de sampler sobre el master. No hereda pitch,
EQ ni crossfader del deck; el clipping final del master se conserva.

`library.extensions` alimenta importación y todos los selectores de archivo.
`scan_batch_size` limita lotes de escaneo, resultados por tick del coordinador y
filas nuevas/cambiadas reflejadas por tick Qt; también acota lotes de rutas/IDs en
la API. `job_queue_size` limita peticiones de escaneo pendientes y cola de
resultados de workers; saturación de peticiones devuelve busy sin mutar estado.
`query_page_size` limita filas solicitables por página JSON; el límite real de
bytes puede acortar más la página. Ambos deben ser enteros positivos. El guardado
de MIX conserva solo su último estado pendiente, no una historia de snapshots.
Con `follow_symlinks=false`
se omiten symlinks y puntos de reanálisis/junctions Windows. El escáner conserva
un conjunto de directorios resueltos para evitar ciclos también al seguir enlaces.

`appearance.metrics.bank_controls_height` mantiene alineados los jogs al cambiar
de banco. `transport_button_size` dimensiona las teclas circulares PLAY/CUE.
La apertura normal se maximiza tras restaurar la geometría guardada.

`library.minimum_visible_rows` reserva espacio de tabla (3 filas por defecto).

`library.overlay` configura el atajo y la presentación de la biblioteca ampliada.
Padding, separación y anchura mínima de búsqueda usan píxeles lógicos Qt.
`close_after_load` fija el valor inicial de «Cerrar al cargar»; la preferencia
guardada por el usuario tiene prioridad. Cierra al enviar la selección al deck,
no espera al análisis ni confirma que el archivo se haya cargado correctamente.
La geometría de consola no se guarda de nuevo al abrir/cerrar la capa.
La referencia de escala actual es 1600×1100 y se adapta al monitor al maximizar.
MainWindow aplica el tema una sola vez: reaplicarlo en el arranque alteraba tamaños
Qt de botones/pads. El verificador registra sus dimensiones reales.


## Paleta iluminada y marca (pulido)

`performance.hotcue_colors` asigna una clave de paleta por slot: rojo, rosa, azul,
amarillo, verde, magenta, cian y violeta de referencia VirtualDJ. Cambia la UI,
no los mensajes RGB físicos. Vacíos apagados; guardados/pulsados emiten color.
`appearance.hardware.emission_alpha` y `emission_edge_alpha` controlan el relleno
por rol (key/bank/pad/fx/transport). `lit_text_luminance` elige contraste del texto.
`button_tracking_px`, `pad_number_px`, `pad_caption_px`, `fx_number_px`,
`fx_caption_px`, `secondary_font_px` y `fx_assignment_font_px` definen jerarquía
legible. Bahnschrift se utiliza desde las fuentes ya instaladas en Windows.

La marca SVG y su ICO están declarados en branding.json mediante `icon_svg`,
`icon_ico` e `icon_sizes` (16,24,32,48,64,128,256). Exportación reproducible:
`venv\Scripts\python.exe verification\export_brand_icon.py`. Esto crea recursos,
no un ejecutable. `brand_icon_size` dimensiona el icono dentro del mezclador.
`mixer_width` reserva espacio para cuatro listas FX legibles con flecha visible;
`fx_assignment_height` regula su altura. Las listas usan las asignaciones
existentes y QSettings, conservando ocho procesadores reales y cuatro slots.

`palette.bank_loop` define el celeste de LOOP y `palette.bank_slicer` su azul
violeta, elegidos según la precisión del usuario sobre su hardware. Los colores
de `performance.banks` gobiernan selector y pads; no modifican LEDs MIDI.
`ready_emission_scale` atenúa relleno y halo de acciones disponibles respecto a
las activas, y `ready_rim_alpha` regula su borde. LOOP/SLICER conservan retroiluminación
de banco aun sin acción disponible; `active_color` identifica la pulsación válida.
Los Hot Cues vacíos y muestras sin cargar quedan apagados.
`label_glow_radius`/`label_glow_alpha` controlan el halo de marca y EQ;
`chassis_shade_alpha` oscurece la textura. Se validan escalas y alphas antes de
construir la UI. `brand_icon_size` es ahora 52 px antes del escalado de pantalla.

## Coordinador y transporte local

`backend.coordinator.queue_size` acota órdenes pendientes; `poll_seconds` controla
el consumo de resultados sin Qt. `call_timeout_seconds` limita la espera del
llamante: si una orden ya empezó, agotar el plazo no demuestra su cancelación.
`close_timeout_seconds` limita el cierre sin ocultar un hilo aún vivo.
`ui.volume_steps_per_unit` y `ui.crossfade_steps` conservan la resolución física
previa de sliders y la cuantización MIDI.

`backend.ipc.io_poll_seconds` acota la espera de I/O y de parada. Se exige hello
por conexión dentro de `handshake_seconds`; `idle_seconds` libera un cliente
inactivo. `max_sessions`, `session_ttl_seconds` y `request_history_size` limitan
el recuerdo de reintentos, sin prometer idempotencia fuera de esa ventana.
`request_timeout_seconds`, `startup_timeout_seconds` y `close_timeout_seconds`
limitan solicitudes/arranque/cierre. Un timeout de orden en ejecución informa
`completion_unknown`; consultar estado o reintentar el mismo ID.

El nombre se deriva de branding, SID de inicio de sesión y versión del protocolo,
sin host/puerto TCP configurable. Solo se admiten nombres locales simples. La
consola actual ofrece una conexión externa a la vez; el callback DSP no hace I/O.
El host separado es opcional: `python -m backend.host`; `--no-audio --no-midi`
es diagnóstico explícito y publica `audio.running=false`. No es el modo de pinchar.
FX/pads/jogs y LEDs aún requieren la consola Qt. Un host ya activo impide abrir
otro propietario en ese endpoint antes de reservar audio o MIDI.

### Runtime de controladoras

`controllers.feedback_seconds` es el intervalo del worker de feedback MIDI,
independiente de refresco Qt y de la cola de control. `startup_seconds` limita la
espera de arranque/discovery y `join_seconds` la de cierre; deben ser positivos y
finitos. Los tiempos no garantizan la respuesta del driver. Un timeout de cierre
se informa y no equivale a afirmar que el puerto se cerró.
