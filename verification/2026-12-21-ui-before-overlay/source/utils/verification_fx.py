"""Prueba explícita de dos decks, beats reales, SYNC y pads con salida física."""

import json
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtTest import QTest

from .config import get_config


def write_fixture(path: Path, audio: np.ndarray, rate: int, reuse: bool) -> None:
    samples = audio.astype("float32")
    if reuse and path.exists():
        existing, observed_rate = sf.read(path, dtype="float32")
        if observed_rate != rate or not np.array_equal(existing, samples):
            raise ValueError(f"Fixture existente incompatible: {path}")
        return
    sf.write(path, samples, rate, subtype="FLOAT")


def start_verification(
    app, engine, window, report_path: str, extended: bool = False
) -> None:
    settings = get_config()["verification"]
    report_path = Path(report_path).resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    rate = engine.sample_rate
    seconds = np.arange(round(settings["track_seconds"] * rate)) / rate
    period = 60 / settings["rhythm_bpm"]
    for widget, offset, frequency in (
        (window.deck_a_widget, 0, settings["tone_hz"]),
        (
            window.deck_b_widget,
            settings["sync_fixture_offset_seconds"],
            settings["tone_hz"] * 1.5,
        ),
    ):
        envelope = 0.1 + np.exp(-((seconds - offset) % period) / (period / 20))
        audio = (
            settings["tone_level"]
            * envelope
            * (
                np.sin(2 * np.pi * frequency * seconds)
                + settings["fx_high_tone_level"]
                * np.sin(2 * np.pi * settings["fx_high_tone_hz"] * seconds)
            )
        )
        path = report_path.with_name(f"{report_path.stem}_{widget.deck_name}.wav")
        write_fixture(path, audio, rate, settings["reuse_fixture_files"])
        widget.load_file(str(path))
    started = time.monotonic()
    playing = None
    callback_start = 0
    stage_index = -1
    stage_started = None
    # Se recorren también OFF y la combinación de efectos desde botones reales.
    stages = ((), ("delay",), ("reverb",), ("lpf",), ("hpf",), (), ("delay", "reverb"))
    if extended:
        stages = (
            (),
            ("delay",),
            ("reverb",),
            ("lpf",),
            ("hpf",),
            ("flanger",),
            ("tremolo",),
            ("gate",),
            ("crusher",),
            (),
            ("delay", "reverb"),
        )
    measured = []
    snapshots = []
    errors = []
    restored_hotcues = {}
    cue_keys = {}
    panel = window.mixer_widget.fx_rack
    jog_phase = -1
    jog_started = None
    jog_releasing = False
    jog_results = []
    timer = QTimer(window)
    timer.setInterval(get_config()["ui"]["refresh_ms"])

    def finish():
        timer.stop()
        diagnostics = engine.diagnostics()
        engine.stop()
        window.deck_a_widget.collect_hotcues()
        window.cue_store.flush()
        cue_errors = window.cue_store.pop_errors()
        errors.extend(cue_errors)
        persisted = {}
        for name, deck in (("A", engine.deck_a), ("B", engine.deck_b)):
            key = deck._track.cue_key if deck._track else None
            if key is not None:
                try:
                    doc = json.loads(
                        (window.cue_store.directory / f"{key}.json").read_text(
                            encoding="utf-8"
                        )
                    )
                    persisted[name] = doc["points_seconds"]
                    expected = [
                        None if point is None else point / rate
                        for point in deck.hotcues
                    ]
                    if persisted[name] != expected:
                        errors.append(f"Hot Cues en disco distintos del deck {name}")
                except (OSError, ValueError, KeyError) as exc:
                    errors.append(f"Persistencia deck {name}: {exc}")
        error = engine.poll_diagnostics()
        if error:
            errors.append(error)
        output = (
            np.concatenate(snapshots, axis=1)
            if snapshots
            else np.zeros((engine.channels, 0), np.float32)
        )
        if not output.size or not np.any(output):
            errors.append("Sin muestras reales de salida")
        if engine.underflows:
            errors.append("Underflows durante análisis o reproducción")
        if engine.callback_count <= callback_start:
            errors.append("Sin callbacks de reproducción")
        evidence = engine.last_sync
        if (
            evidence is None
            or abs(evidence["target_phase"] - evidence["master_phase"])
            > settings["sync_phase_tolerance"]
        ):
            errors.append("SYNC no dejó evidencia de fase alineada")
        if len(measured) != len(stages):
            errors.append("No se recorrieron todos los pads")
        if extended:
            if len(jog_results) != 3:
                errors.append("No se completaron los gestos de jog")
            else:
                reverse, nudge, slip = jog_results
                if not reverse["render"] or reverse["render"]["step"] >= 0:
                    errors.append("El scratch no leyó muestras en sentido inverso")
                if (
                    not nudge["render"]
                    or nudge["render"]["step"] <= nudge["render"]["base_pitch"]
                ):
                    errors.append("El nudge no modificó temporalmente la velocidad")
                release = slip["release"]
                if (
                    not release
                    or release["slip_position"] is None
                    or release["restored_position"] != release["slip_position"]
                ):
                    errors.append("Slip no recuperó su timeline real")
        if engine.deck_b.effects._fx_state.active and engine.deck_b.effects.fx_depth:
            errors.append("Los FX están aplicando cantidad al deck B centrado")
        if any(
            point is None
            for deck in (engine.deck_a, engine.deck_b)
            for point in deck.hotcues
        ):
            errors.append("No se guardaron los ocho Hot Cues de ambos decks")
        dimensions = get_config()["appearance"]["metrics"]
        if window.isMaximized():
            available = window.screen().availableGeometry()
            dimensions = {"width": available.width(), "height": available.height()}
        if (
            window.width() > dimensions["width"]
            or window.height() > dimensions["height"]
        ):
            errors.append("La ventana supera la resolución configurada")
        screenshot = report_path.with_suffix(".png")
        if not window.grab().save(str(screenshot)):
            errors.append("No se guardó captura")
        if output.size:
            sf.write(report_path.with_suffix(".wav"), output.T, rate, subtype="FLOAT")
        report = {
            "application_name": app.applicationName(),
            "window_title": window.windowTitle(),
            "passed": not errors,
            "errors": errors,
            "underflows_total": engine.underflows,
            "audio_diagnostics": diagnostics,
            "playback_callbacks": engine.callback_count - callback_start,
            "sample_rate": rate,
            "audio_device": str(engine._device),
            "physical_output_channels": engine.output_channels,
            "master_channels": list(engine._output_map),
            "bpm": {"A": engine.deck_a.bpm, "B": engine.deck_b.bpm},
            "beat_counts": {
                "A": len(engine.deck_a.beatgrid.frames)
                if engine.deck_a.beatgrid
                else 0,
                "B": len(engine.deck_b.beatgrid.frames)
                if engine.deck_b.beatgrid
                else 0,
            },
            "sync_at_audio_block_start": evidence,
            "pad_states_exercised": measured,
            "hotcue_frames": {"A": engine.deck_a.hotcues, "B": engine.deck_b.hotcues},
            "restored_hotcue_frames": restored_hotcues,
            "hotcue_keys": cue_keys,
            "persisted_hotcue_seconds": persisted,
            "hotcue_directory": str(window.cue_store.directory),
            "central_fx_count": len(panel.pads),
            "fx_depth_b": engine.deck_b.effects.fx_depth,
            "snapshot_seconds": output.shape[1] / rate,
            "snapshot_peak": float(np.max(np.abs(output))) if output.size else 0,
            "window": [window.width(), window.height()],
            "window_maximized": window.isMaximized(),
            "screenshot": str(screenshot),
            "elapsed_seconds": time.monotonic() - started,
            "performance_extended": extended,
            "jog_gestures": jog_results,
        }
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        app.exit(0 if report["passed"] else 1)

    def poll():
        nonlocal \
            playing, \
            callback_start, \
            stage_index, \
            stage_started, \
            jog_phase, \
            jog_started, \
            jog_releasing
        if not engine._running or engine.last_error:
            errors.append(engine.last_error or "Stream detenido")
            finish()
            return
        if time.monotonic() - started > settings["timeout_seconds"]:
            errors.append("Tiempo agotado")
            finish()
            return
        if playing is None:
            if not (engine.deck_a.bpm and engine.deck_b.bpm):
                return
            for name, widget in (
                ("A", window.deck_a_widget),
                ("B", window.deck_b_widget),
            ):
                restored_hotcues[name] = widget.deck.hotcues
                cue_keys[name] = widget.deck._track.cue_key
                # Cada ejecución vuelve a medir desde cero usando el borrado real.
                for pad in widget.performance_pads.pads:
                    widget.performance_pads.shift_button.click()
                    pad.click()
            engine.deck_a.seek(round(settings["sync_fixture_master_seconds"] * rate))
            engine.deck_b.seek(round(settings["sync_fixture_slave_seconds"] * rate))
            window.deck_a_widget.performance_pads.pads[0].click()
            window.deck_b_widget.performance_pads.pads[0].click()
            window.deck_b_widget._poll()
            window.deck_a_widget.play_btn.click()
            window.deck_b_widget.play_btn.click()
            window.deck_b_widget.sync_btn.click()
            playing = time.monotonic()
            callback_start = engine.callback_count
        else:
            now = time.monotonic()
            if extended and jog_phase >= 0:
                widget = window.deck_a_widget
                if jog_releasing:
                    if widget.deck.jogging:
                        return
                    jog_results.append(
                        {
                            "phase": ("reverse", "nudge", "slip")[jog_phase],
                            "render": widget.deck.last_jog_render,
                            "release": widget.deck.last_jog_release,
                        }
                    )
                    jog_phase += 1
                    if jog_phase == 3:
                        finish()
                        return
                    jog_started = None
                    jog_releasing = False
                if jog_started is None:
                    panel.off_button.click()
                    widget.vinyl_button.setChecked(jog_phase != 1)
                    widget.slip_button.setChecked(jog_phase == 2)
                    jog = widget.jog
                    window.activateWindow()
                    app.processEvents()
                    center = jog.rect().center()
                    radius = round(jog.radius * 0.6)
                    QTest.mouseMove(jog, center + QPoint(radius, 0))
                    app.processEvents()
                    QTest.mousePress(
                        jog, Qt.MouseButton.LeftButton, pos=center + QPoint(radius, 0)
                    )
                    QTest.mouseMove(
                        jog, center + QPoint(0, radius if jog_phase == 1 else -radius)
                    )
                    if not widget._jog_active:
                        errors.append("La pulsación Qt del jog no se registró")
                        finish()
                        return
                    jog_started = now
                elif now - jog_started >= settings["jog_stage_seconds"]:
                    QTest.mouseRelease(widget.jog, Qt.MouseButton.LeftButton)
                    jog_releasing = True
                snapshots.append(engine.get_last_output())
                return
            if stage_started is None or now - stage_started >= settings[
                "seconds"
            ] / len(stages):
                if stage_index == len(stages) - 1:
                    if extended:
                        jog_phase = 0
                    else:
                        finish()
                    return
                stage_index += 1
                stage_started = now
                index = stage_index
                panel.off_button.click()
                for slot, effect in enumerate(stages[index]):
                    if effect not in panel.assignments:
                        panel.assign_effect(slot, effect)
                for effect in stages[index]:
                    panel.pads[effect].click()
                if stages[index]:
                    panel.amount_knobs["A"].set_value(1.0)
                if index + 1 < len(engine.deck_a.hotcues):
                    for widget in (window.deck_a_widget, window.deck_b_widget):
                        widget.performance_pads.pads[index + 1].click()
                if index == 3:
                    window.deck_a_widget.performance_pads.pads[0].click()
                active = sorted(engine.deck_a.effects._fx_state.active)
                if active != sorted(stages[index]):
                    errors.append(f"Estado de pad incorrecto: {index}")
                measured.append({"stage": index, "active": active})
            snapshots.append(engine.get_last_output())

    timer.timeout.connect(poll)
    timer.start()
