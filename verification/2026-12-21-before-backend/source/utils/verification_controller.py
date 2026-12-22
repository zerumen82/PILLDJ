"""Prueba explícita de entrada MIDI física y lanzamiento de FX con audio real."""

import json
import time
from pathlib import Path

import mido
import numpy as np
import soundfile as sf
from PyQt6.QtCore import QTimer

from controllers.capture import MidiCapture

from .config import get_config


def start_verification(app, engine, window, controllers, report_path: str) -> None:
    report_path = Path(report_path).resolve()
    settings = get_config()["verification"]
    report_path.parent.mkdir(parents=True, exist_ok=True)
    capture = MidiCapture(report_path.with_suffix(".jsonl"))
    controllers.midi.observer = capture.record
    # Solo en esta prueba explícita se prueban los botones documentados pendientes.
    # No modifica el perfil distribuido ni certifica automáticamente controles.
    for profile_name, mapping in controllers._mappings.items():
        if (
            mapping.get("type") == "midi"
            and any(
                control.get("action") == "fx_button"
                for control in mapping.get("buttons", {}).values()
            )
            and profile_name == settings["controller_profile"]
        ):
            mapping["verified"] = True
            for control in mapping["buttons"].values():
                if control.get("action") == "fx_button":
                    control["verified"] = True
    controllers.discover_midi()
    rate = engine.sample_rate
    seconds = np.arange(round(settings["controller_track_seconds"] * rate)) / rate
    signal = settings["tone_level"] * np.sin(2 * np.pi * settings["tone_hz"] * seconds)
    path = report_path.with_name(report_path.stem + "_input.wav")
    sf.write(path, signal.astype("float32"), rate, subtype="FLOAT")
    window.deck_a_widget.load_file(str(path))
    rack = window.mixer_widget.fx_rack
    rack.restore_assignments(settings["controller_fx_bank"])
    rack.mode_combo.setCurrentIndex(rack.mode_combo.findData("toggle"))
    rack.amount_knobs["A"].set_value(1)
    rack.amount_knobs["B"].set_value(0.5)
    started = time.monotonic()
    ready = False
    events = []
    snapshots = []
    seen = set()
    released = set()
    callback_start = engine.callback_count
    timer = QTimer(window)
    timer.setInterval(get_config()["ui"]["refresh_ms"])

    def action(source, event):
        if event.get("action") == "fx_button":
            events.append(
                {
                    "source": source,
                    "action": dict(event),
                    "selected": sorted(rack.selected),
                    "seconds": time.monotonic() - started,
                }
            )
            if event["pressed"] and rack.assignments[event["slot"]] in rack.selected:
                seen.add(event["slot"])
            elif not event["pressed"]:
                released.add(event["slot"])

    window.controller_action.connect(action)

    def finish(errors):
        timer.stop()
        engine.stop()
        controllers.midi.observer = None
        capture.close()
        output = (
            np.concatenate(snapshots, axis=1)
            if snapshots
            else np.zeros((engine.channels, 0), np.float32)
        )
        if engine.underflows:
            errors.append("Underflows durante prueba física")
        if not output.size or not np.any(output):
            errors.append("No hubo muestras de salida física")
        if seen != set(range(len(rack.assignments))):
            errors.append("Faltan pulsaciones físicas FX")
        levels = dict(engine.deck_a.effects._fx_levels)
        if any(levels[name] <= 0 for name in rack.assignments):
            errors.append("Algún FX no llegó a procesarse en audio")
        if output.size:
            sf.write(report_path.with_suffix(".wav"), output.T, rate, subtype="FLOAT")
        window.grab().save(str(report_path.with_suffix(".png")))
        report = {
            "passed": not errors,
            "errors": errors,
            "physical_input_required": True,
            "button_events": events,
            "slots_seen": sorted(seen),
            "assignments": rack.assignments,
            "fx_levels": levels,
            "midi_events": capture.count,
            "midi_jsonl": str(capture.path),
            "input_ports": mido.get_input_names(),
            "output_ports": mido.get_output_names(),
            "audio_device": str(engine._device),
            "physical_output_channels": engine.output_channels,
            "master_channels": list(engine._output_map),
            "callbacks": engine.callback_count - callback_start,
            "underflows": engine.underflows,
            "snapshot_seconds": output.shape[1] / rate,
            "sample_rate": rate,
            "elapsed_seconds": time.monotonic() - started,
        }
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        app.exit(0 if report["passed"] else 1)

    def poll():
        nonlocal ready
        error = engine.poll_diagnostics()
        if error or not engine._running:
            finish([error or "Stream detenido"])
            return
        if time.monotonic() - started > settings["controller_timeout_seconds"]:
            finish(["Tiempo agotado esperando cuatro botones físicos"])
            return
        if not ready and engine.deck_a.audio_data is not None:
            engine.deck_a.play()
            ready = True
        window.mode_label.setText("Pulsa FX1–FX4" if ready else "Preparando prueba…")
        if ready:
            snapshots.append(engine.get_last_output())
        if seen == released == set(range(len(rack.assignments))) and all(
            engine.deck_a.effects._fx_levels[name] > 0 for name in rack.assignments
        ):
            finish([])

    timer.timeout.connect(poll)
    app.aboutToQuit.connect(capture.close)
    timer.start()
