"""Ejercicio automatizado de bancos reales, archivos y ventana maximizada."""

import json
import time
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf
from PyQt6.QtCore import QPoint, Qt, QTimer
from PyQt6.QtTest import QTest

from .config import get_config


def _capture_eq_modes(app, window, report_path):
    """Compara geometría real al cambiar respuesta sin alterar el panel físico."""
    from ui.controls import Knob

    mixer = window.mixer_widget
    knobs = [
        getattr(widget, attribute)
        for widget in (window.deck_a_widget, window.deck_b_widget)
        for attribute in ("gain_knob", "high_knob", "mid_knob", "bass_knob")
    ]

    def positions():
        return [
            [
                knob.mapTo(window, QPoint()).x(),
                knob.mapTo(window, QPoint()).y(),
                knob.width(),
                knob.height(),
            ]
            for knob in knobs
        ]

    baseline = positions()
    result = {}
    for mode in ("four_band", "isolator", "traditional"):
        for combo in mixer.eq_mode_combos.values():
            combo.setCurrentIndex(combo.findData(mode))
        app.processEvents()
        visible = [
            knob
            for knob in mixer.findChildren(Knob)
            if knob.isVisible()
            and knob.window() is window
            and knob not in mixer.fx_rack.amount_knobs.values()
        ]
        if set(visible) != set(knobs) or positions() != baseline:
            raise AssertionError(f"El modo {mode} altera los mandos físicos")
        screenshot = report_path.with_name(report_path.stem + f"-eq-{mode}.png")
        if not window.grab().save(str(screenshot)):
            raise AssertionError(f"No se guardó EQ {mode}")
        result[mode] = dict(
            physical_knobs=len(visible),
            positions=positions(),
            screenshot=str(screenshot),
        )
    return result


def _capture_lighting(app, window, report_path):
    """Capturas nativas después de cerrar PortAudio, usando transporte/DSP reales."""
    a, b = window.deck_a_widget, window.deck_b_widget
    result = {"audio_stream_running": window.engine._running}

    def capture(name, widget):
        app.processEvents()
        path = report_path.with_name(report_path.stem + f"-{name}.png")
        if not widget.grab().save(str(path)):
            raise AssertionError(f"No se guardó {name}")
        return str(path)

    def states(panel):
        return [pad.illumination_state() for pad in panel.pads]

    a.deck.play()
    a.deck.set_autoloop_beats(32)
    a.deck.seek(int(a.deck.beatgrid.frames[0]))
    a.deck.get_buffer(0)
    a.deck.autoloop_toggle()
    a.deck.get_buffer(window.engine.block_size)
    a._poll()
    result["autoloop_32"] = dict(
        beats=a.deck.loop_length_beats, region=a.deck.loop_region
    )
    if a.deck.loop_length_beats != 32:
        raise AssertionError("AUTOLOOP 32 beats no creó región real")
    result["autoloop_screenshot"] = capture("autoloop-32", window)
    a.deck.loop_exit()
    a.deck.seek(int(a.deck.beatgrid.frames[0]))
    a.deck.get_buffer(0)
    a.performance_pads.set_bank("loop")
    valid = [
        index
        for index, beats in enumerate(get_config()["performance"]["loop_lengths_beats"])
        if a.deck.can_roll(beats)
    ]
    slot = valid[0]
    QTest.mousePress(a.performance_pads.pads[slot], Qt.MouseButton.LeftButton)
    a.deck.get_buffer(window.engine.block_size)
    a.performance_pads.refresh()
    b.deck.seek(int(b.deck.beatgrid.frames[0]))
    b.deck.play()
    b.deck.get_buffer(0)
    b.performance_pads.set_bank("slicer")
    QTest.mousePress(b.performance_pads.pads[2], Qt.MouseButton.LeftButton)
    b.deck.get_buffer(window.engine.block_size)
    b.performance_pads.refresh()
    result["loop"] = states(a.performance_pads)
    result["slicer_active"] = states(b.performance_pads)
    if result["loop"][slot] != "active" or result["slicer_active"][2] != "active":
        raise AssertionError("Pad activo sin iluminación fuerte")
    if "ready" not in result["loop"] or "ready" not in result["slicer_active"]:
        raise AssertionError("Pads disponibles sin luz de reposo")
    result["loop_slicer_screenshot"] = capture("loop-slicer", window)
    QTest.mouseRelease(a.performance_pads.pads[slot], Qt.MouseButton.LeftButton)
    a.deck.get_buffer(0)
    QTest.mouseRelease(b.performance_pads.pads[2], Qt.MouseButton.LeftButton)
    b.deck.get_buffer(0)
    b.performance_pads.refresh()
    result["slicer_ready"] = states(b.performance_pads)
    if set(result["slicer_ready"]) != {"ready"}:
        raise AssertionError("Slicer no recuperó iluminación de reposo al soltar")
    result["slicer_ready_screenshot"] = capture("slicer-ready", b.performance_pads)
    b.deck.pause()
    b.deck.get_buffer(0)
    b.performance_pads.refresh()
    result["slicer_paused"] = states(b.performance_pads)
    if set(result["slicer_paused"]) != {"backlit"} or any(
        pad.isEnabled() for pad in b.performance_pads.pads
    ):
        raise AssertionError("La luz de banco Slicer se confunde con disponibilidad")
    result["slicer_paused_screenshot"] = capture("slicer-paused", b.performance_pads)
    b.performance_pads.set_bank("sampler")
    b.deck.sampler.stop_all()
    b.deck.sampler.get_buffer(0)
    b.performance_pads.refresh()
    result["sampler_ready"] = states(b.performance_pads)
    b.performance_pads.pads[0].click()
    output = b.deck.sampler.get_buffer(window.engine.block_size)
    b.performance_pads.refresh()
    result["sampler_active"] = states(b.performance_pads)
    result["sampler_buffer_peak"] = float(np.max(np.abs(output)))
    if (
        result["sampler_ready"][0] != "ready"
        or result["sampler_active"][0] != "active"
        or result["sampler_buffer_peak"] <= 0
        or any(state != "off" for state in result["sampler_active"][1:])
    ):
        raise AssertionError("Iluminación sampler no coincide con muestras reales")
    result["sampler_screenshot"] = capture("sampler-active", b.performance_pads)
    b.deck.sampler.stop_all()
    b.deck.sampler.get_buffer(0)
    b.performance_pads.refresh()
    result["sampler_stopped"] = states(b.performance_pads)
    if result["sampler_stopped"][0] != "ready":
        raise AssertionError("STOP SAMPLER no recuperó iluminación de reposo")
    return result


def start_verification(app, engine, window, report_path: str) -> None:
    report_path = Path(report_path).resolve()
    root = report_path.with_name(report_path.stem + "-files")
    (root / "samples").mkdir(parents=True, exist_ok=True)
    settings = get_config()["verification"]
    rate = engine.sample_rate
    seconds = np.arange(round(settings["track_seconds"] * rate)) / rate
    period = 60 / settings["rhythm_bpm"]
    envelope = 0.1 + np.exp(-(seconds % period) / (period / 20))
    for widget, frequency in (
        (window.deck_a_widget, settings["tone_hz"]),
        (window.deck_b_widget, settings["tone_hz"] * 1.5),
    ):
        samples = (
            settings["tone_level"] * envelope * np.sin(2 * np.pi * frequency * seconds)
        )
        path = root / f"rhythm-fixture-{widget.deck_name}.wav"
        sf.write(path, samples.astype(np.float32), rate, subtype="FLOAT")
        widget.load_file(str(path))
    sample_path = root / "samples" / "sample-fixture.wav"
    sample_seconds = np.arange(round(settings["bank_sample_seconds"] * rate)) / rate
    sample = settings["tone_level"] * np.sin(
        2 * np.pi * settings["tone_hz"] * sample_seconds
    )
    sf.write(sample_path, sample.astype(np.float32), rate, subtype="FLOAT")
    a, b = window.deck_a_widget, window.deck_b_widget
    b.performance_pads.load_sample(0, str(sample_path))
    window.library.import_folder(str(root))
    timer = QTimer(window)
    timer.setInterval(get_config()["ui"]["refresh_ms"])
    started = time.monotonic()
    phase = "prepare"
    phase_started = started
    baseline = 0
    release_callback = 0
    timeline_at_release = 0
    loop_evidence = None
    selected_roll_slot = None
    captures = []
    observations = []
    errors = []
    finished = False

    def enter(name):
        nonlocal phase, phase_started
        phase = name
        phase_started = time.monotonic()

    def finish():
        nonlocal finished
        if finished:
            return
        finished = True
        timer.stop()
        audio_diagnostics = engine.diagnostics()
        engine.stop()
        a._poll()
        b._poll()
        window._update_audio_status()
        output = (
            np.concatenate(captures, axis=1)
            if captures
            else np.zeros((engine.channels, 0), np.float32)
        )
        if engine.underflows:
            errors.append(f"Underflows: {engine.underflows}")
        if not output.size or not np.any(output):
            errors.append("Sin snapshots reales de salida")
        if not window.isMaximized():
            errors.append("La ventana no está maximizada")
        available = window.screen().availableGeometry()
        if window.width() > available.width() or window.height() > available.height():
            errors.append("La ventana excede el área disponible de su monitor")
        layout_evidence = dict(
            jog_a_x=a.jog.mapTo(window, QPoint()).x(),
            jog_b_x=b.jog.mapTo(window, QPoint()).x(),
            pitch_a_x=a.pitch_slider.mapTo(window, QPoint()).x(),
            pitch_b_x=b.pitch_slider.mapTo(window, QPoint()).x(),
            waveform_a_y=a.waveform.mapTo(window, QPoint()).y(),
            waveform_b_y=b.waveform.mapTo(window, QPoint()).y(),
        )
        if not (
            layout_evidence["jog_a_x"] < layout_evidence["pitch_a_x"]
            and layout_evidence["jog_b_x"] > layout_evidence["pitch_b_x"]
        ):
            errors.append("Platos fuera de los extremos acordados")
        if window.windowIcon().isNull():
            errors.append("Icono de píldora no disponible")
        version_label = window.mixer_widget.version_label
        if (
            not version_label.isVisible()
            or version_label.text() != f"v{app.applicationVersion()}"
        ):
            errors.append("Versión de aplicación ausente o distinta de la UI")
        controls = {}
        for widget in (a, b):
            controls[widget.deck_name] = dict(
                play=[widget.play_btn.width(), widget.play_btn.height()],
                cue=[widget.cue_btn.width(), widget.cue_btn.height()],
                pad_height=widget.performance_pads.pads[0].height(),
                font_pt=widget.play_btn.font().pointSize(),
            )
            if (
                widget.play_btn.width() != widget.play_btn.height()
                or widget.cue_btn.width() != widget.cue_btn.height()
            ):
                errors.append(f"Transporte circular deformado en {widget.deck_name}")
        if phase != "showcase":
            errors.append(f"No se completaron los bancos: {phase}")
        if len(window.library.entries) != 3:
            errors.append(
                "La importación recursiva/deduplicación no produjo tres archivos"
            )
        if engine.last_error:
            errors.append(engine.last_error)
        screenshot = report_path.with_suffix(".png")
        if not window.grab().save(str(screenshot)):
            errors.append("No se guardó captura")
        window.mixer_widget.fx_rack.grab().save(
            str(report_path.with_name(report_path.stem + "-fx-rack.png"))
        )
        a.performance_pads.grab().save(
            str(report_path.with_name(report_path.stem + "-hotcues.png"))
        )
        effect_combo = window.mixer_widget.fx_rack.assignment_combos[0]
        effect_combo.showPopup()
        app.processEvents()
        effect_combo.view().grab().save(
            str(report_path.with_name(report_path.stem + "-fx-menu.png"))
        )
        effect_combo.hidePopup()
        file_menu = window.menuBar().actions()[0].menu()
        file_menu.ensurePolished()
        file_menu.adjustSize()
        file_menu.grab().save(
            str(report_path.with_name(report_path.stem + "-archivo.png"))
        )
        if output.size:
            sf.write(report_path.with_suffix(".wav"), output.T, rate, subtype="FLOAT")
        device = sd.query_devices(engine._device) if engine._device is not None else {}
        lighting = {}
        eq_layout = {}
        try:
            eq_layout = _capture_eq_modes(app, window, report_path)
            lighting = _capture_lighting(app, window, report_path)
        except Exception as exc:
            errors.append(f"Iluminación: {exc}")
        report = dict(
            passed=not errors,
            errors=errors,
            application=app.applicationName(),
            version=app.applicationVersion(),
            visible_version=version_label.text(),
            source="Python/PyQt native Windows",
            fixture_directory=str(root),
            audio_device=device.get("name"),
            physical_channels=engine.output_channels,
            sample_rate=rate,
            playback_callbacks=engine.callback_count - baseline,
            underflows=engine.underflows,
            audio_diagnostics=audio_diagnostics,
            snapshot_seconds=output.shape[1] / rate,
            snapshot_peak=float(np.max(np.abs(output))) if output.size else 0,
            bpm={"A": a.deck.bpm, "B": b.deck.bpm},
            window=[window.width(), window.height()],
            window_maximized=window.isMaximized(),
            available_screen=[available.width(), available.height()],
            control_geometry=controls,
            layout=layout_evidence,
            icon_available=not window.windowIcon().isNull(),
            fx_assignments=list(window.mixer_widget.fx_rack.assignments),
            cue_colors=[pad.property("accentKey") for pad in a.performance_pads.pads],
            banks=list(a.performance_pads.bank_buttons),
            loop=loop_evidence,
            observations=observations,
            lighting=lighting,
            eq_layout=eq_layout,
            library_rows=len(window.library.entries),
            file_actions=list(window.file_actions),
            screenshot=str(screenshot),
            elapsed_seconds=time.monotonic() - started,
        )
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        app.exit(0 if report["passed"] else 1)

    def poll():
        nonlocal \
            baseline, \
            loop_evidence, \
            release_callback, \
            timeline_at_release, \
            selected_roll_slot
        try:
            if time.monotonic() - started > settings["timeout_seconds"]:
                errors.append("Tiempo agotado")
                finish()
                return
            if phase == "prepare":
                if not (
                    a.deck.bpm
                    and b.deck.bpm
                    and b.deck.sampler.samples[0] is not None
                    and len(window.library.entries) == 3
                ):
                    return
                # Todos los rótulos/materiales reales se preparan antes de PortAudio.
                for bank in a.performance_pads.bank_buttons:
                    for widget in (a, b):
                        widget.performance_pads.set_bank(bank)
                    app.processEvents()
                    window.grab()
                for widget in (a, b):
                    widget.performance_pads.set_bank("hotcue")
                    total = widget.deck.get_duration_frames()
                    for slot, pad in enumerate(widget.performance_pads.pads):
                        if widget.deck.hotcues[slot] is not None:
                            widget.deck.hotcue_press(slot, clear=True)
                        widget.deck.seek(
                            round(
                                (slot + 1)
                                * total
                                / (len(widget.performance_pads.pads) + 1)
                            )
                        )
                        pad.click()
                    widget.deck.seek(0)
                a.play_btn.click()
                if not engine.start():
                    errors.append(engine.last_error)
                    finish()
                    return
                baseline = engine.callback_count
                enter("hotcue")
                return
            if not engine._running:
                errors.append(engine.last_error or "Stream detenido")
                finish()
                return
            captures.append(engine.get_last_output())
            elapsed = time.monotonic() - phase_started
            if phase == "hotcue" and elapsed >= settings["bank_stage_seconds"]:
                if any(
                    point is None for widget in (a, b) for point in widget.deck.hotcues
                ):
                    raise AssertionError(
                        "No se registraron 16 Hot Cues por controles reales"
                    )
                observations.append(dict(bank="hotcue", points=16))
                a.deck.seek(int(a.deck.beatgrid.frames[0]))
                release_callback = engine.callback_count
                enter("autoloop_seek")
            elif phase == "autoloop_seek" and engine.callback_count > release_callback:
                a.autoloop_encoder.step_by(
                    len(get_config()["performance"]["autoloop_sizes_beats"])
                )
                QTest.mouseClick(a.autoloop_encoder, Qt.MouseButton.LeftButton)
                enter("autoloop_32")
            elif phase == "autoloop_32" and a.deck.loop_length_beats == 32:
                observations.append(
                    dict(control="autoloop_push", beats=32, region=a.deck.loop_region)
                )
                sizes = get_config()["performance"]["autoloop_sizes_beats"]
                a.autoloop_encoder.step_by(sizes.index(1) - sizes.index(32))
                enter("loop")
            elif phase == "loop":
                region = a.deck.loop_region
                if region is not None and a.deck.loop_length_beats == 1:
                    loop_evidence = dict(
                        start=region[0], end=region[1], beats=a.deck.loop_length_beats
                    )
                    duration = (region[1] - region[0]) / rate
                    if elapsed >= duration * settings["bank_loop_cycles"]:
                        if not region[0] <= a.deck.position < region[1]:
                            raise AssertionError("Posición fuera del loop fijo")
                        observations.append(
                            dict(control="autoloop_resize", region=loop_evidence)
                        )
                        QTest.mouseClick(a.autoloop_encoder, Qt.MouseButton.LeftButton)
                        enter("fixed_loop_exit")
            elif phase == "fixed_loop_exit" and a.deck.loop_region is None:
                a.performance_pads.set_bank("loop")
                app.processEvents()
                valid = [
                    index
                    for index, beats in enumerate(
                        get_config()["performance"]["loop_lengths_beats"]
                    )
                    if a.deck.can_roll(beats) and beats >= 1
                ]
                if not valid:
                    raise AssertionError(
                        "Sin región de loop válida en fixture analizada"
                    )
                selected_roll_slot = valid[0]
                QTest.mousePress(
                    a.performance_pads.pads[selected_roll_slot],
                    Qt.MouseButton.LeftButton,
                )
                enter("roll")
            elif phase == "roll":
                region = a.deck.roll_region
                if region is not None:
                    if a.deck.roll_slot != selected_roll_slot:
                        raise AssertionError(
                            "El gesto no corresponde al pad Roll pulsado"
                        )
                    duration = (region[1] - region[0]) / rate
                    if elapsed >= duration * settings["bank_loop_cycles"]:
                        if not region[0] <= a.deck.position < region[1]:
                            raise AssertionError("Posición fuera del Roll")
                        timeline_at_release = a.deck.gesture_timeline
                        observations.append(
                            dict(
                                bank="loop_roll",
                                region=region,
                                timeline=timeline_at_release,
                            )
                        )
                        release_callback = engine.callback_count
                        QTest.mouseRelease(
                            a.performance_pads.pads[selected_roll_slot],
                            Qt.MouseButton.LeftButton,
                        )
                        enter("roll_release")
            elif (
                phase == "roll_release"
                and not a.deck.rolling
                and engine.callback_count > release_callback
            ):
                if a.deck.position < timeline_at_release:
                    raise AssertionError("Loop Roll no restauró el timeline")
                # El primer beat detectado no tiene por qué estar en el frame cero.
                a.deck.seek(int(a.deck.beatgrid.frames[0]))
                release_callback = engine.callback_count
                enter("slicer_seek")
            elif phase == "slicer_seek" and engine.callback_count > release_callback:
                a.performance_pads.set_bank("slicer")
                app.processEvents()
                observations.append(
                    dict(
                        stage="slicer_press",
                        position=a.deck.position,
                        windows=len(a.deck.slicer_windows),
                        playing=a.deck.playing,
                        enabled=a.performance_pads.pads[2].isEnabled(),
                    )
                )
                QTest.mousePress(a.performance_pads.pads[2], Qt.MouseButton.LeftButton)
                enter("slicer")
            elif phase == "slicer" and elapsed >= settings["bank_stage_seconds"]:
                if not a.deck.slicing:
                    observations.append(
                        dict(
                            stage="slicer_failure",
                            position=a.deck.position,
                            windows=len(a.deck.slicer_windows),
                            playing=a.deck.playing,
                            held={
                                str(slot): kind
                                for slot, (
                                    kind,
                                    token,
                                ) in a.performance_pads._held.items()
                            },
                            roll_slot=a.deck.roll_slot,
                            down=a.performance_pads.pads[2].isDown(),
                            bank=a.performance_pads.bank,
                            active=window.isActiveWindow(),
                        )
                    )
                    raise AssertionError("Slicer no entró en el transporte")
                timeline_at_release = a.deck.gesture_timeline
                observations.append(
                    dict(
                        bank="slicer",
                        slot=a.deck.slicer_slot,
                        timeline=timeline_at_release,
                    )
                )
                release_callback = engine.callback_count
                QTest.mouseRelease(
                    a.performance_pads.pads[2], Qt.MouseButton.LeftButton
                )
                enter("slice_release")
            elif (
                phase == "slice_release"
                and not a.deck.slicing
                and engine.callback_count > release_callback
            ):
                if a.deck.position < timeline_at_release:
                    raise AssertionError("Slicer no restauró el timeline")
                a.deck.pause()
                b.performance_pads.set_bank("sampler")
                b.performance_pads.pads[0].click()
                enter("sampler")
            elif phase == "sampler" and elapsed >= settings["bank_stage_seconds"]:
                if (
                    a.deck.playing
                    or b.deck.playing
                    or not np.any(engine.get_last_output())
                ):
                    raise AssertionError(
                        "Sampler no produjo master independiente de decks pausados"
                    )
                observations.append(
                    dict(
                        bank="sampler",
                        active_slots=sorted(b.deck.sampler.active_slots),
                        master_peak=float(np.max(np.abs(engine.get_last_output()))),
                    )
                )
                b.performance_pads.sampler_stop_button.click()
                enter("sampler_stop")
            elif phase == "sampler_stop" and elapsed >= settings["bank_stage_seconds"]:
                if np.any(engine.get_last_output()):
                    raise AssertionError("STOP SAMPLER no silenció el master")
                a.performance_pads.set_bank("hotcue")
                a.deck.seek(0)
                a.play_btn.click()
                b.performance_pads.pads[0].click()
                b.performance_pads.set_bank("hotcue")
                rack = window.mixer_widget.fx_rack
                combo = rack.assignment_combos[0]
                combo.setCurrentIndex(combo.findData("flanger"))
                rack.slot_buttons[0].click()
                rack.amount_knobs["A"].set_value(1)
                enter("showcase")
            elif phase == "showcase" and elapsed >= settings["bank_stage_seconds"]:
                if not engine.deck_a.effects.is_fx_active("flanger"):
                    raise AssertionError("El selector directo no activó Flanger en DSP")
                observations.append(
                    dict(
                        control="direct_fx_selector",
                        slot=0,
                        effect="flanger",
                        depth=engine.deck_a.effects.fx_depth,
                    )
                )
                finish()
        except Exception as exc:
            errors.append(str(exc))
            finish()

    timer.timeout.connect(poll)
    timer.start()
