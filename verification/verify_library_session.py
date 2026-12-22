"""Prueba nativa: audio activo, cuatro FX, carpeta, análisis real y MIX persistido."""

import json
import multiprocessing
import os
import subprocess
import sys
import time
from collections import defaultdict, deque
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mido
import numpy as np
import soundfile as sf
from PyQt6.QtCore import QMimeData, QModelIndex, QPoint, QRect, Qt, QTimer, QUrl
from PyQt6.QtWidgets import QApplication

from audio.engine import create_audio_engine
from backend.api import BackendAPI
from backend.controller_runtime import ControllerRuntime
from backend.ipc import BackendServer
from controllers.manager import ControllerManager
from protocol.framing import FrameDecoder, encode_message
from ui.main_window import MainWindow
from utils.hotcues import HotCueStore
from utils.identity import APP_NAME, APP_VERSION
from utils.library_store import read_features, read_mix


class EvidenceMidiOutput(mido.ports.BaseOutput):
    """Puerto sumidero solo QA: bytes mido reales, no LED físico verificado."""

    def _open(self, **kwargs):
        self.messages = []

    def _send(self, message):
        import threading

        self.messages.append(
            dict(
                bytes=message.bytes(),
                thread_id=threading.get_ident(),
                qpc=time.perf_counter(),
            )
        )


def main():
    if os.environ.get("PILLDJ_TIMER_RESOLUTION_MS"):
        import ctypes

        ctypes.WinDLL("winmm").timeBeginPeriod(
            int(os.environ["PILLDJ_TIMER_RESOLUTION_MS"])
        )
    report_path = Path(sys.argv[1]).resolve()
    root = report_path.with_name(report_path.stem + "-files")
    root.mkdir(exist_ok=True)
    os.environ["PILLDJ_LIBRARY_DB"] = str(report_path.with_suffix(".sqlite3"))
    app = QApplication([])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setOrganizationName(APP_NAME)
    engine = create_audio_engine()
    profile = defaultdict(lambda: deque(maxlen=256))
    if os.environ.get("PILLDJ_PROFILE_AUDIO"):

        def instrument(owner, method, name):
            original = getattr(owner, method)

            def measured(*args, **kwargs):
                wall, cpu = time.perf_counter(), time.thread_time()
                try:
                    return original(*args, **kwargs)
                finally:
                    profile[name].append(
                        (time.perf_counter() - wall, time.thread_time() - cpu)
                    )

            setattr(owner, method, measured)

        for name, deck in (("A", engine.deck_a), ("B", engine.deck_b)):
            instrument(deck, "get_buffer", name + ":deck")
            instrument(deck.effects, "process", name + ":effects")
            for fx, processor in deck.effects._processors.items():
                instrument(processor, "process", name + ":" + fx)
        instrument(engine, "_callback", "callback")
    window = MainWindow(engine, cue_store=HotCueStore(root / "cues"))
    work = window.library.workspace
    verify_library_api = "--library-api" in sys.argv[2:]
    verify_controller_runtime = "--controller-runtime" in sys.argv[2:]
    controller_runtime, controller_port = None, None
    controller_checks = dict(physical_midi_ports_opened=False, output_sink_is_qa=True)
    if verify_controller_runtime:
        manager = ControllerManager(lambda source, event: None)
        mapping = next(
            item
            for item in manager._mappings.values()
            if item.get("name") == "Hercules DJControl Inpulse 500"
        )
        controller_port = EvidenceMidiOutput("PILLDJ QA message sink")
        manager.midi._outputs[controller_port.name] = controller_port
        manager._output_routes = [(controller_port.name, mapping)]
        controller_runtime = ControllerRuntime(window.backend, manager=manager)
        controller_runtime.start(discover=False)
    persist_trace = []
    if verify_library_api:
        import backend.library_service as library_module

        original_write_mix = library_module.write_mix

        def measured_write_mix(rows, store):
            persist_trace.append(
                dict(
                    phase="begin",
                    qpc=time.perf_counter(),
                    ids=[row["id"] for row in rows],
                )
            )
            try:
                return original_write_mix(rows, store)
            finally:
                persist_trace.append(dict(phase="end", qpc=time.perf_counter()))

        library_module.write_mix = measured_write_mix
    verify_ipc = "--ipc" in sys.argv[2:] or verify_library_api
    verify_api = "--backend-api" in sys.argv[2:] or verify_ipc
    server, actor = None, None
    if verify_ipc:
        server = BackendServer(
            window.backend, endpoint="\\\\.\\pipe\\pilldj-native-" + uuid4().hex
        )
        server.start()
        actor = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).with_name("ipc_client_worker.py")),
                server.endpoint,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        identity = json.loads(actor.stdout.readline())
        if identity["pid"] == os.getpid() or identity["server_pid"] != os.getpid():
            raise AssertionError("El actor IPC no es un proceso separado del servidor")

    def actor_call(message):
        actor.stdin.write(json.dumps(message) + "\n")
        actor.stdin.flush()
        line = actor.stdout.readline()
        if not line:
            raise RuntimeError("Actor IPC cerrado: " + actor.stderr.read())
        return json.loads(line)

    api = BackendAPI(window.backend, "native-qa") if verify_api else None
    api_requests = 0
    pipe_request_seconds = []
    api_checks = (
        dict(client_identity=identity, endpoint=server.endpoint) if verify_ipc else {}
    )

    def rpc(action, **values):
        nonlocal api_requests
        api_requests += 1
        request = {
            "version": 1,
            "session_id": "native-qa",
            "request_id": str(api_requests),
            "kind": "command",
            "payload": {"action": action, **values},
        }
        if verify_ipc:
            exchange = actor_call(dict(action=action, **values))
            pipe_request_seconds.append(exchange["elapsed_seconds"])
            result = exchange["reply"]
        else:
            decoded = FrameDecoder().feed(encode_message(request))[0]
            reply = api.handle(decoded)
            result = FrameDecoder().feed(encode_message(reply))[0]
        if result["kind"] == "error":
            raise RuntimeError(result["payload"])
        return result

    def play_via_api(name):
        state = rpc("get_state")["payload"]["decks"][name]
        response = rpc(
            "transport",
            deck=name,
            operation="play",
            generation=state["generation"],
            track_id=state["track_id"],
        )
        if response["kind"] != "accepted":
            raise AssertionError("El transporte no respondió accepted")

    if verify_api:
        hello = rpc("hello")["payload"]
        api_checks["commands"] = hello["commands"]
        api_checks["applied_ack"] = hello["applied_ack"]
    seconds = np.arange(engine.sample_rate * 20) / engine.sample_rate
    paths = []
    for name, frequency in (("deck-A", 440), ("deck-B", 660), ("analysis-C", 550)):
        path = root / (name + ".wav")
        samples = (
            0.01
            * (0.1 + np.exp(-(seconds % 0.5) / 0.025))
            * np.sin(2 * np.pi * frequency * seconds)
        )
        sf.write(path, samples.astype(np.float32), engine.sample_rate)
        paths.append(str(path))
    if verify_api:
        rpc("load_track", deck="A", path=paths[0])
        rpc("load_track", deck="B", path=paths[1])
        rpc("set_control", deck="B", control="gain", value=0.65)
    else:
        window.deck_a_widget.load_file(paths[0])
        window.deck_b_widget.load_file(paths[1])
    if verify_library_api:
        rpc("library", operation="browse_folder", path=str(root))
        work.tabs.setCurrentIndex(0)
        window.library._receive()
    else:
        work.browse_folder(str(root))
    window.showMaximized()
    window.activateWindow()
    started = time.perf_counter()
    phase = "prepare"
    playback_started = None
    snapshots, ui_intervals, errors = [], [], []
    last_tick = None
    finished = False
    cache_load_started = None
    cache_load_seconds = None
    reordered = False
    verify_overlay = "--overlay" in sys.argv[2:]
    overlay_checks = {}
    overlay_opened_at = None
    saved_order = []

    def console_geometry():
        widgets = [window.deck_a_widget, window.deck_b_widget, window.mixer_widget]
        for deck in (window.deck_a_widget, window.deck_b_widget):
            widgets.extend(
                [
                    deck.jog,
                    deck.waveform,
                    deck.gain_knob,
                    deck.high_knob,
                    deck.mid_knob,
                    deck.bass_knob,
                ]
            )
            widgets.extend(deck.performance_pads.pads)
        return [
            [
                widget.mapTo(window, QPoint()).x(),
                widget.mapTo(window, QPoint()).y(),
                widget.width(),
                widget.height(),
            ]
            for widget in widgets
        ]

    def visible_capacity(view):
        # Un viewport recién mostrado puede conservar por un evento su tamaño
        # anterior. Contar solo píxeles realmente contenidos en sus ancestros.
        viewport = view.viewport()
        rect = QRect(viewport.mapToGlobal(QPoint()), viewport.size())
        parent = viewport.parentWidget()
        while parent is not None:
            rect = rect.intersected(QRect(parent.mapToGlobal(QPoint()), parent.size()))
            parent = parent.parentWidget()
        return max(0, rect.height()) // view.verticalHeader().defaultSectionSize()

    timer = QTimer(window)
    timer.setTimerType(Qt.TimerType.PreciseTimer)
    timer.setInterval(20)
    if os.environ.get("PILLDJ_STATIC_UI"):
        window.deck_a_widget._timer.stop()
        window.deck_b_widget._timer.stop()
        window._status_timer.stop()
        window.mixer_widget._diagnostic_timer.stop()

    def finish():
        nonlocal finished
        if finished:
            return
        finished = True
        timer.stop()
        if verify_api:
            try:
                api_checks["final_state"] = rpc("get_state")["payload"]
                api_checks["framed_requests"] = (
                    server.requests if verify_ipc else api_requests
                )
                if verify_ipc:
                    api_checks["pipe_request_p95_ms"] = float(
                        np.percentile(pipe_request_seconds, 95) * 1000
                    )
                    api_checks["pipe_request_max_ms"] = max(pipe_request_seconds) * 1000
                api_checks["transport"] = (
                    "Windows named pipe, separate client process"
                    if verify_ipc
                    else "in-process framed JSON, not named pipe"
                )
                b = api_checks["final_state"]["decks"]["B"]
                if not np.isclose(b["requested_controls"]["gain_db"], 3.6):
                    errors.append("La nueva carga perdió GAIN recibido por el API")
                if not np.isclose(window.deck_b_widget.gain_knob.get_value(), 0.65):
                    errors.append("El mando Qt no refleja GAIN del API")
                if not b["rendered_playing"] or not b["position_seconds"]:
                    errors.append(
                        "El motor no confirmó reproducción de la nueva pista B"
                    )
            except Exception as exc:
                errors.append("Backend API: " + str(exc))
        diagnostics = engine.diagnostics()
        if controller_runtime is not None:
            controller_runtime.close()
            controller_checks["runtime"] = controller_runtime.status()
            controller_checks["messages"] = list(controller_port.messages)
            controller_checks["shutdown_off"] = len(
                controller_port.messages
            ) >= 4 and all(
                message["bytes"][2] == 0 for message in controller_port.messages[-4:]
            )
            controller_checks["all_on_io_thread"] = all(
                message["thread_id"] == controller_runtime.thread_id
                for message in controller_port.messages
            )
            if (
                not controller_checks["shutdown_off"]
                or not controller_checks["all_on_io_thread"]
            ):
                errors.append("El feedback no cerró/apagó en su hilo I/O")
        stop_started = time.perf_counter()
        engine.stop()
        stop_seconds = time.perf_counter() - stop_started
        window._update_audio_status()
        deadline = time.perf_counter() + 3
        expected_ids = tuple(row["id"] for row in work.mix_model.rows)
        while (
            getattr(work, "saved_mix_ids", ()) != expected_ids
            and time.perf_counter() < deadline
        ):
            app.processEvents()
            time.sleep(0.01)
        persisted = read_mix()
        if [row["id"] for row in persisted] != list(expected_ids):
            errors.append("MIX no quedó persistido en su orden real")
        if engine.underflows:
            errors.append(f"Underflows: {engine.underflows}")
        from utils.config import get_config

        if (
            diagnostics["callback_p95_ms"] is None
            or diagnostics["callback_p95_ms"]
            >= diagnostics["block_ms"]
            * get_config()["audio"]["max_callback_utilization"]
        ):
            errors.append("El coste p95 del callback no deja margen al bloque")
        if (
            diagnostics["cpu_load"] is not None
            and diagnostics["cpu_load"]
            >= get_config()["audio"]["max_callback_utilization"]
        ):
            errors.append("Carga de audio sin margen suficiente")
        if not window.isMaximized():
            errors.append("Ventana sin maximizar")
        work.tabs.setCurrentIndex(0)
        app.processEvents()
        window.grab().save(str(report_path.with_name(report_path.stem + "-discos.png")))
        work.tabs.setCurrentIndex(2)
        app.processEvents()
        window.grab().save(str(report_path.with_suffix(".png")))
        output = (
            np.concatenate(snapshots, axis=1)
            if snapshots
            else np.zeros((2, 0), np.float32)
        )
        if not output.size or not np.any(output):
            errors.append("No se capturaron muestras reales del master")
        if output.size:
            sf.write(
                report_path.with_suffix(".wav"),
                output.T,
                engine.sample_rate,
                subtype="FLOAT",
            )
        report = dict(
            passed=not errors,
            errors=errors,
            source="Native Windows Qt, physical output, labeled synthetic fixtures",
            analysis_background_priority=get_config()["analysis"][
                "background_priority"
            ],
            audio=diagnostics,
            profile={
                name: dict(
                    wall_p95_ms=float(
                        np.percentile(np.asarray(values)[:, 0], 95) * 1000
                    ),
                    cpu_p95_ms=float(
                        np.percentile(np.asarray(values)[:, 1], 95) * 1000
                    ),
                )
                for name, values in profile.items()
            },
            callbacks=engine.callback_count,
            underflows=engine.underflows,
            snapshot_seconds=output.shape[1] / engine.sample_rate,
            snapshot_peak=float(np.max(np.abs(output))) if output.size else 0,
            mix_order=[row["path"] for row in work.mix_model.rows],
            persisted_order=[row["path"] for row in persisted],
            analyzed_features=read_features(paths[2]),
            loaded_deck_b=engine.deck_b.filename,
            cache_load_seconds=cache_load_seconds,
            audio_stop_seconds=stop_seconds,
            audio_worker_exitcode=getattr(engine, "last_worker_exitcode", None),
            window=[window.width(), window.height()],
            window_maximized=window.isMaximized(),
            window_active=window.isActiveWindow(),
            ui_timer_p95_ms=float(np.percentile(ui_intervals, 95) * 1000)
            if ui_intervals
            else None,
            elapsed_seconds=time.perf_counter() - started,
            overlay=overlay_checks if verify_overlay else None,
            backend_api=api_checks if verify_api else None,
            controller_runtime=controller_checks if verify_controller_runtime else None,
        )
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if actor is not None:
            actor.stdin.close()
            actor.wait(timeout=15)
            if actor.returncode:
                raise RuntimeError(actor.stderr.read())
            server.close()
        window.close_workers()
        app.exit(0 if report["passed"] else 1)

    def poll():
        nonlocal \
            phase, \
            playback_started, \
            last_tick, \
            cache_load_started, \
            reordered, \
            saved_order
        nonlocal cache_load_seconds
        nonlocal overlay_opened_at
        try:
            now = time.perf_counter()
            if os.environ.get("PILLDJ_STATIC_UI"):
                window.deck_a_widget._receive_results()
                window.deck_b_widget._receive_results()
            if now - started > 90:
                raise RuntimeError(f"Tiempo agotado en {phase}")
            if phase == "prepare":
                if not (
                    engine.deck_a.bpm
                    and engine.deck_b.bpm
                    and window.library.proxy.rowCount() == 3
                    and work.mix_ready
                ):
                    return
                mime = QMimeData()
                mime.setUrls(
                    [
                        QUrl.fromLocalFile(path)
                        for path in (paths[0], paths[1], paths[2], paths[0])
                    ]
                )
                if verify_library_api:
                    revision = rpc("get_state")["payload"]["library"]["mix_revision"]
                    rpc(
                        "library",
                        operation="mix_add",
                        paths=[paths[0], paths[1], paths[2], paths[0]],
                        mix_revision=revision,
                    )
                    page = rpc("library_query", scope="mix")["payload"]
                    api_checks["library_initial"] = page
                    window.library._receive()
                    if len({row["id"] for row in page["rows"]}) != 4:
                        raise AssertionError("El API perdió IDs/duplicados de MIX")
                elif not work.mix_model.dropMimeData(
                    mime, Qt.DropAction.CopyAction, -1, 0, QModelIndex()
                ):
                    raise AssertionError("El drag de archivos a MIX no se aceptó")
                rack = window.mixer_widget.fx_rack
                rack.restore_assignments(["delay", "reverb", "flanger", "crusher"])
                for button in rack.slot_buttons:
                    button.click()
                for knob in rack.amount_knobs.values():
                    knob.set_value(0.8)
                work.tabs.setCurrentIndex(2)
                app.processEvents()
                window.grab()
                work.tabs.setCurrentIndex(0)
                app.processEvents()
                window.grab()
                if verify_api:
                    play_via_api("A")
                    play_via_api("B")
                else:
                    engine.deck_a.play()
                    engine.deck_b.play()
                if not engine.start():
                    raise RuntimeError(engine.last_error)
                if verify_ipc:
                    callbacks_before = engine.callback_count
                    blocked_at = time.perf_counter()
                    actor.stdin.write(
                        json.dumps(
                            {
                                "qa_library_probe"
                                if verify_library_api
                                else "qa_block_probe": True
                            }
                        )
                        + "\n"
                    )
                    actor.stdin.flush()
                    if verify_library_api:
                        # Esperar al actor sin procesar Qt mide el checkpoint real;
                        # no presupone que un flush de SQLite termine en 200 ms.
                        probe = json.loads(actor.stdout.readline())
                        resumed_at = time.perf_counter()
                    else:
                        time.sleep(0.35)
                        resumed_at = time.perf_counter()
                        probe = json.loads(actor.stdout.readline())
                    before = probe["reply"]["before"]["payload"]["decks"]["B"]
                    after = probe["reply"]["after"]["payload"]["decks"]["B"]
                    api_checks["blocked_ui_probe"] = dict(
                        blocked_seconds=resumed_at - blocked_at,
                        reply_completed_while_blocked=blocked_at
                        < probe["completed_qpc"]
                        < resumed_at,
                        round_trip_batch_seconds=probe["elapsed_seconds"],
                        callbacks_before=callbacks_before,
                        callbacks_after=engine.callback_count,
                        position_before=before["position_seconds"],
                        position_after=after["position_seconds"],
                        requested_gain_db=after["requested_controls"]["gain_db"],
                    )
                    check = api_checks["blocked_ui_probe"]
                    if verify_library_api:
                        api_checks["library_blocked_probe"] = probe["reply"]
                        import traceback

                        library_service = window.backend.library
                        frames = sys._current_frames()
                        api_checks["library_persist_diagnostics"] = dict(
                            trace=list(persist_trace),
                            raw_persisted=library_service._persisted,
                            save_queue=library_service._saves.qsize(),
                            event_queue=library_service._events.qsize(),
                            tick_error=window.backend.coordinator.tick_error,
                            store=str(library_service.store_path),
                            stacks={
                                thread.name: traceback.format_stack(
                                    frames[thread.ident]
                                )
                                for thread in library_service._threads
                                if thread.is_alive() and thread.ident in frames
                            },
                        )
                        saved = probe["reply"]["saved"]
                        if saved["saved_mix_revision"] != saved["mix_revision"]:
                            raise AssertionError(
                                "MIX no se guardó mientras Qt estaba bloqueado"
                            )
                    if (
                        not check["reply_completed_while_blocked"]
                        or check["callbacks_after"] <= callbacks_before
                    ):
                        raise AssertionError(
                            "IPC o audio dependieron del event loop Qt"
                        )
                    if not after["position_seconds"] or after["position_seconds"] <= (
                        before["position_seconds"] or 0
                    ):
                        raise AssertionError(
                            "No avanzó el audio durante el bloqueo de Qt"
                        )
                playback_started = now
                if verify_library_api:
                    rpc("library", operation="analyze", scope="folder")
                else:
                    work.begin_analysis()
                phase = "analyze"
                return
            if not engine._running:
                raise RuntimeError(engine.last_error or "El audio se detuvo")
            snapshots.append(engine.get_last_output())
            if last_tick is not None:
                ui_intervals.append(now - last_tick)
            last_tick = now
            if not reordered and now - playback_started > 0.3:
                if verify_library_api:
                    page = rpc("library_query", scope="mix")["payload"]
                    rpc(
                        "library",
                        operation="mix_move",
                        ids=[page["rows"][2]["id"]],
                        destination=0,
                        mix_revision=page["mix_revision"],
                    )
                    window.library._receive()
                    api_checks["library_reordered"] = rpc("library_query", scope="mix")[
                        "payload"
                    ]
                else:
                    work.mix_model.move_items([work.mix_model.rows[2]["id"]], 0)
                work.tabs.setCurrentIndex(2)
                saved_order = [row["path"] for row in work.mix_model.rows]
                if saved_order != [paths[2], paths[0], paths[1], paths[0]]:
                    raise AssertionError("Reordenar MIX perdió orden o duplicados")
                reordered = True
                if verify_overlay:
                    # El cambio a MIX debe completar su layout antes de comparar.
                    app.processEvents()
                    overlay_checks["console_before"] = console_geometry()
                    view = work.mix_view
                    overlay_checks["compact_capacity"] = visible_capacity(view)
                    overlay_checks["callbacks_before"] = engine.callback_count
                    window.show_library(2)
                    app.processEvents()
                    overlay_checks["console_expanded"] = console_geometry()
                    overlay_checks["expanded_capacity"] = visible_capacity(view)
                    overlay_checks["expanded_visible"] = (
                        window.library_overlay.isVisible()
                    )
                    overlay_opened_at = now
                    window.grab().save(
                        str(report_path.with_name(report_path.stem + "-overlay.png"))
                    )
            if phase == "analyze" and work.progress.text() == "Análisis terminado":
                entry = window.library.entries[window.library._key(paths[2])]
                if entry.bpm is None or entry.note is None:
                    raise AssertionError("La carpeta no produjo BPM/nota reales")
                work.mix_view.setCurrentIndex(work.mix_proxy.index(0, 1))
                cache_load_started = time.perf_counter()
                if verify_controller_runtime:
                    window.library.sync_navigation()
                    previous = window.backend.decks["B"].generation
                    fixture = json.loads(
                        (
                            Path(__file__).resolve().parents[1]
                            / "tests/fixtures/inpulse500-midi-observed.json"
                        ).read_text(encoding="utf-8")
                    )["messages"]
                    manager = controller_runtime.manager
                    began = time.perf_counter()
                    callbacks = engine.callback_count
                    for key in (
                        "note_0_20_127",
                        "note_0_20_0",
                        "note_2_13_127",
                        "note_2_13_0",
                    ):
                        manager.midi._on_message(
                            mido.Message.from_bytes(fixture[key]),
                            "DJControl Inpulse 500 0",
                        )
                    deadline = time.perf_counter() + 3
                    while time.perf_counter() < deadline:
                        loaded = window.backend.decks["B"].load_request
                        feedback_off = any(
                            event["qpc"] >= began and event["bytes"] == [144, 20, 0]
                            for event in controller_port.messages
                        )
                        if (
                            loaded[0] > previous
                            and feedback_off
                            and engine.callback_count > callbacks
                        ):
                            break
                        time.sleep(0.01)  # Solo QA: no procesar eventos Qt.
                    else:
                        raise TimeoutError("Carga/feedback MIDI dependieron de Qt")
                    controller_checks["qt_blocked_probe"] = dict(
                        seconds=time.perf_counter() - began,
                        callbacks=engine.callback_count - callbacks,
                        load_request=list(loaded),
                        feedback_off=feedback_off,
                        source="Replay captured FX/load bytes; no live MIDI input",
                    )
                    if loaded[1] != paths[2]:
                        raise AssertionError("MIDI cargó otra fila tras cambiar MIX")
                else:
                    window.library.load_selected("B")
                phase = "cached_load"
            elif (
                phase == "cached_load"
                and engine.deck_b.filename == paths[2]
                and engine.deck_b.bpm
            ):
                # El getter puede reflejar la reproducción de la carga anterior
                # hasta que llega el snapshot; pedir PLAY para la nueva identidad.
                if verify_api:
                    play_via_api("B")
                else:
                    engine.deck_b.play()
                cache_load_seconds = time.perf_counter() - cache_load_started
                phase = "complete"
            elif (
                phase == "complete"
                and now - cache_load_started > 1
                and (not verify_overlay or now - overlay_opened_at > 3)
            ):
                if [row["path"] for row in work.mix_model.rows] != saved_order:
                    raise AssertionError("El análisis cambió el orden manual de MIX")
                if verify_overlay:
                    overlay_checks["callbacks_after"] = engine.callback_count
                    overlay_checks["audio_running_while_open"] = engine._running
                    window.hide_library()
                    app.processEvents()
                    overlay_checks["console_closed"] = console_geometry()
                    overlay_checks[
                        "closed_hidden"
                    ] = not window.library_overlay.isVisible()
                    if not (
                        overlay_checks["console_before"]
                        == overlay_checks["console_expanded"]
                        == overlay_checks["console_closed"]
                    ):
                        raise AssertionError(
                            "La biblioteca cambió la geometría de consola"
                        )
                    if (
                        overlay_checks["expanded_capacity"]
                        <= overlay_checks["compact_capacity"]
                    ):
                        raise AssertionError("La capa no aumentó la capacidad visible")
                    if (
                        overlay_checks["callbacks_after"]
                        <= overlay_checks["callbacks_before"]
                    ):
                        raise AssertionError(
                            "No hubo callbacks con la biblioteca abierta"
                        )
                finish()
        except Exception as exc:
            errors.append(str(exc))
            finish()

    timer.timeout.connect(poll)
    timer.start()
    if os.environ.get("PILLDJ_PROFILE_UI"):
        import cProfile

        profiler = cProfile.Profile()
        profiler.enable()
        result = app.exec()
        profiler.disable()
        profiler.dump_stats(str(report_path.with_suffix(".pstats")))
        return result
    return app.exec()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
