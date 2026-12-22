"""Verificación reproducible del mismo runtime en Python y en el EXE."""

import json
import logging
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from PyQt6.QtCore import QTimer

from .config import get_config, resource_path

logger = logging.getLogger(__name__)


def start_verification(
    app, engine, window, report_path: str, include_stems: bool = False
) -> None:
    """La señal generada es una fixture explícita, nunca datos de producción."""
    settings = get_config()["verification"]
    report_path = Path(report_path).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    fixture_path = report_path.with_name(report_path.stem + "_input.wav")
    audio_path = report_path.with_name(report_path.stem + "_snapshots.wav")
    sample_rate = engine.sample_rate
    seconds = np.arange(round(sample_rate * settings["track_seconds"])) / sample_rate
    period = 60.0 / settings["rhythm_bpm"]
    envelope = 0.1 + np.exp(-((seconds % period) / (period / 20)))
    fixture = (
        settings["tone_level"]
        * np.sin(2 * np.pi * settings["tone_hz"] * seconds)
        * envelope
    ).astype(np.float32)
    sf.write(fixture_path, fixture, sample_rate, subtype="FLOAT")
    window.deck_a_widget.load_file(str(fixture_path))
    started = time.monotonic()
    playing_since = None
    callback_start = 0
    underflow_start = 0
    underflows_before_analysis = engine.underflows
    snapshots = []
    errors = []
    separation_requested = False
    tested_stem_modes = []
    timer = QTimer(window)
    timer.setInterval(get_config()["ui"]["refresh_ms"])

    def finish() -> None:
        timer.stop()
        engine.stop()
        error = engine.poll_diagnostics()
        if error:
            errors.append(error)
        captured = (
            np.concatenate(snapshots, axis=1)
            if snapshots
            else np.zeros((engine.channels, 0), np.float32)
        )
        if not captured.size or not np.any(captured):
            errors.append("No se capturaron muestras de salida distintas de cero")
        if captured.size:
            sf.write(audio_path, captured.T, sample_rate, subtype="FLOAT")
        screenshot_path = report_path.with_suffix(".png")
        screenshot_saved = window.grab().save(str(screenshot_path))
        if not screenshot_saved:
            errors.append("No se pudo guardar la captura de la interfaz")
        widget = window.deck_a_widget
        report = {
            "application_name": app.applicationName(),
            "window_title": window.windowTitle(),
            "passed": not errors,
            "errors": errors,
            "audio_device": str(engine._device),
            "sample_rate": sample_rate,
            "block_size": engine.block_size,
            "callbacks_during_playback": engine.callback_count - callback_start,
            "underflows_during_playback": engine.underflows - underflow_start,
            "underflows_during_analysis": underflow_start - underflows_before_analysis,
            "bpm_from_fixture": widget.bpm,
            "dominant_note": widget.key_label.text(),
            "waveform_points": len(widget.waveform.curve.getData()[1])
            if widget.deck.filename
            else 0,
            "captured_peak": float(np.max(np.abs(captured))) if captured.size else 0,
            "snapshots_wav": str(audio_path) if captured.size else None,
            "snapshots_seconds": captured.shape[1] / sample_rate,
            "fixture_wav": str(fixture_path),
            "screenshot": str(screenshot_path) if screenshot_saved else None,
            "mapping_json_in_runtime": resource_path(
                "controllers", "mappings", "hercules_djcontrol_instinct.json"
            ).is_file(),
            "midi_backend_importable": False,
            "hardware_controllers_verified": False,
            "eq_modes_available": list(get_config()["effects"]["eq_modes"]),
            "mixer_curve": engine.mixer.curve,
            "library_rows": window.library.model.rowCount(),
            "theme_bundled": resource_path("themes", "default.qss").is_file(),
            "elapsed_seconds": time.monotonic() - started,
            "stems_requested": include_stems,
            "stems_ready": widget.deck.stems_ready,
            "stem_modes_exercised": tested_stem_modes,
            "external_worker_bundled": resource_path(
                "utils", "stems_worker.py"
            ).is_file(),
        }
        if include_stems:
            if not widget.deck.stems_ready or set(tested_stem_modes) != set(
                get_config()["stems"]["modes"]
            ):
                errors.append("No se verificaron los tres modos por fuentes reales")
            else:
                sources = widget.deck._stem_bank[1].samples
                report["stem_frames"] = sources.shape[-1]
                report["neutral_reconstruction_max_error"] = float(
                    np.max(np.abs(sources.sum(0) - widget.deck.audio_data))
                )
        try:
            import mido.backends.rtmidi  # noqa: F401

            report["midi_backend_importable"] = True
        except ImportError as exc:
            errors.append(f"Backend MIDI ausente: {exc}")
        if not report["mapping_json_in_runtime"]:
            errors.append("Mapping JSON ausente del runtime")
        report["passed"] = not errors
        report_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info("Verificación local: %s; informe=%s", report["passed"], report_path)
        app.exit(0 if report["passed"] else 1)

    def poll() -> None:
        nonlocal playing_since, callback_start, underflow_start, separation_requested
        if engine.last_error or not engine._running:
            errors.append(engine.last_error or "El stream no está activo")
            finish()
            return
        widget = window.deck_a_widget
        if "error" in widget.bpm_label.text().lower():
            errors.append(widget.file_label.toolTip())
            finish()
            return
        if time.monotonic() - started > settings["timeout_seconds"]:
            errors.append("Tiempo de espera de análisis agotado")
            finish()
            return
        if playing_since is None:
            if widget.bpm is None:
                return
            if include_stems and not widget.deck.stems_ready:
                if not separation_requested:
                    window.crossfader.setValue(0)
                    widget.play_btn.click()
                    widget.stems_button.click()
                    separation_requested = True
                return
            if engine.underflows > underflows_before_analysis:
                errors.append("Se detectaron underflows durante el análisis")
            if not window.isVisible():
                errors.append("La ventana no está visible")
            widget._on_jog_press()
            widget._on_jog_turn(1)
            widget._on_jog_release()
            window.crossfader.setValue(0)
            if not widget.deck.playing:
                widget.play_btn.click()
            if include_stems:
                widget.deck.seek(0)
            playing_since = time.monotonic()
            callback_start = engine.callback_count
            underflow_start = engine.underflows
            if include_stems:
                combo = window.mixer_widget.eq_mode_combos["A"]
                combo.setCurrentIndex(combo.findData("ezremix"))
                tested_stem_modes.append("ezremix")
        else:
            snapshots.append(engine.get_last_output())
            if include_stems:
                modes = list(get_config()["stems"]["modes"])
                index = min(
                    len(modes) - 1,
                    int(
                        (time.monotonic() - playing_since)
                        / settings["seconds"]
                        * len(modes)
                    ),
                )
                mode = modes[index]
                if mode not in tested_stem_modes:
                    combo = window.mixer_widget.eq_mode_combos["A"]
                    combo.setCurrentIndex(combo.findData(mode))
                    tested_stem_modes.append(mode)
                    widget.bass_knob.set_value(0.25)
            if time.monotonic() - playing_since >= settings["seconds"]:
                if engine.callback_count <= callback_start:
                    errors.append("No se ejecutaron callbacks de reproducción")
                if engine.underflows > underflow_start:
                    errors.append("Se detectaron underflows durante la reproducción")
                finish()

    timer.timeout.connect(poll)
    timer.start()
