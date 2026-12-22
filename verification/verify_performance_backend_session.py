"""QA nativa de servicios/gestos IPC con salida física y UI real sin abrir MIDI."""

import json
import multiprocessing
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import soundfile as sf
from PyQt6.QtCore import QEvent, QPoint
from PyQt6.QtWidgets import QApplication

from audio.engine import create_audio_engine
from backend.ipc import BackendServer
from protocol.client import BackendClient
from ui.main_window import MainWindow
from utils.hotcues import HotCueStore
from utils.identity import APP_NAME


def main():
    report_path = Path(sys.argv[1]).resolve()
    root = report_path.with_name(report_path.stem + "-files")
    root.mkdir(exist_ok=True)
    os.environ["PILLDJ_LIBRARY_DB"] = str(root / "library.sqlite3")
    os.environ["PILLDJ_DATA_DIR"] = str(root / "logs")
    # La verificación utiliza el plugin Windows real incluso tras ejecutar tests.
    os.environ.pop("QT_QPA_PLATFORM", None)
    app = QApplication([])
    app.setApplicationName(APP_NAME)
    engine = create_audio_engine()
    window = MainWindow(engine, HotCueStore(root / "cues"))
    server = BackendServer(
        window.backend, endpoint="\\\\.\\pipe\\pilldj-gestures-qa-" + uuid4().hex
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
    report = dict(
        passed=False,
        source="Native Windows Qt, separate JSON pipe client, physical output, labeled synthetic audio",
        midi_ports_opened=False,
        checks={},
        errors=[],
    )
    output, rtts = [], []
    last_captured_callback = None

    def exchange(message):
        actor.stdin.write(json.dumps(message) + "\n")
        actor.stdin.flush()
        line = actor.stdout.readline()
        if not line:
            raise RuntimeError("Actor cerrado: " + actor.stderr.read())
        response = json.loads(line)
        if not message.get("qa_gesture_probe"):
            rtts.append(response["elapsed_seconds"])
        return response["reply"]

    def rpc(action, **values):
        reply = exchange(dict(action=action, **values))
        if reply["kind"] == "error":
            raise AssertionError(reply["payload"])
        return reply["payload"]

    def pump():
        nonlocal last_captured_callback
        app.processEvents()
        if engine._running and engine.callback_count != last_captured_callback:
            sample = engine.get_last_output()
            if sample.size:
                output.append(sample.copy())
                last_captured_callback = engine.callback_count
        time.sleep(0.01)

    def wait(predicate, label, timeout=30):
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline:
            result = predicate()
            if result:
                return result
            pump()
        raise TimeoutError(label)

    def rendered():
        return rpc("get_state")["decks"]["A"]["rendered_performance"]

    def geometry():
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
                    *deck.performance_pads.pads,
                ]
            )
        return [
            [
                item.mapTo(window, QPoint()).x(),
                item.mapTo(window, QPoint()).y(),
                item.width(),
                item.height(),
            ]
            for item in widgets
        ]

    try:
        identity = json.loads(actor.stdout.readline())
        assert identity["pid"] != os.getpid() and identity["server_pid"] == os.getpid()
        report["client"] = identity
        report["hello"] = rpc("hello")
        timeline = np.arange(engine.sample_rate * 20) / engine.sample_rate
        path = root / "labeled-qa-pulse-120bpm.wav"
        sf.write(
            path,
            0.01
            * (0.1 + np.exp(-(timeline % 0.5) / 0.025))
            * np.sin(2 * np.pi * 440 * timeline),
            engine.sample_rate,
        )
        sample_path = root / "labeled-qa-sampler.wav"
        sf.write(
            sample_path,
            0.01 * np.sin(2 * np.pi * 660 * timeline[: engine.sample_rate]),
            engine.sample_rate,
        )
        rpc("load_track", deck="A", path=str(path))
        window.showMaximized()
        window.activateWindow()
        wait(lambda: window.isVisible() and window.isMaximized(), "Ventana nativa")
        wait(
            lambda: engine.deck_a.beatgrid is not None
            and len(engine.deck_a.beatgrid.frames) > 8,
            "Análisis real",
        )
        state = rpc("get_state")["decks"]["A"]
        report["analysis"] = dict(
            bpm=state["bpm"],
            detected_beats=(
                engine.deck_a.beatgrid.frames / engine.sample_rate
            ).tolist(),
        )
        scope = dict(
            deck="A", generation=state["generation"], track_id=state["track_id"]
        )
        assert engine.start(), engine.last_error
        rpc("transport", operation="play", **scope)
        wait(
            lambda: rpc("get_state")["decks"]["A"]["rendered_playing"],
            "PLAY renderizado",
        )
        before = geometry()
        for _ in range(10):
            pump()
        # El actor ejecuta todos los flancos mientras Qt permanece sin eventos.
        callbacks = engine.callback_count
        blocked_at = time.perf_counter()
        probe = exchange(dict(qa_gesture_probe=True, scope=scope))
        blocked_seconds = time.perf_counter() - blocked_at
        assert probe["held"]["payload"]["decks"]["A"]["rendered_performance"]["jogging"]
        assert not probe["released"]["payload"]["decks"]["A"]["rendered_performance"][
            "jogging"
        ]
        assert engine.callback_count > callbacks
        report["checks"]["qt_blocked_gesture_probe"] = dict(
            seconds=blocked_seconds,
            callbacks=engine.callback_count - callbacks,
            state=probe,
        )
        rpc("transport", operation="seek", seconds=2, **scope)
        rpc("performance", operation="bank", deck="A", bank="hotcue")
        pressed = rpc(
            "performance", operation="pad_press", bank="hotcue", slot=0, **scope
        )
        rpc(
            "performance",
            operation="pad_release",
            deck="A",
            slot=0,
            gesture_id=pressed["gesture_id"],
        )
        wait(lambda: rendered()["hotcue_seconds"][0] is not None, "Hot Cue renderizado")
        report["checks"]["hotcue"] = rendered()
        for bank, flag in (("loop", "rolling"), ("slicer", "slicing")):
            rpc("performance", operation="bank", deck="A", bank=bank)
            pressed = rpc(
                "performance", operation="pad_press", bank=bank, slot=2, **scope
            )
            assert pressed["gesture_id"]
            wait(lambda: rendered()[flag], bank + " press")
            report["checks"][bank + "_held"] = rendered()
            rpc(
                "performance",
                operation="pad_release",
                deck="A",
                slot=2,
                gesture_id=pressed["gesture_id"],
            )
            wait(lambda: not rendered()[flag], bank + " release")
        rpc(
            "performance",
            operation="load_sample",
            deck="B",
            slot=0,
            path=str(sample_path),
        )
        wait(
            lambda: rpc("get_state")["decks"]["B"]["performance"]["sample_files"][0],
            "Sampler publicado sin pista B",
        )
        rpc("performance", operation="bank", deck="B", bank="sampler")
        rpc("performance", operation="pad_press", deck="B", bank="sampler", slot=0)
        wait(
            lambda: 0 in rpc("get_state")["decks"]["B"]["performance"]["sample_active"],
            "Sampler renderizado",
        )
        report["checks"]["sampler_without_track"] = rpc("get_state")["decks"]["B"]
        rpc("fx", operation="mode", mode="hold")
        rpc("fx", operation="assign", slot=0, effect="flanger")
        rpc("fx", operation="amount", deck="A", value=0.85)
        held = rpc("fx", operation="button", slot=0, pressed=True)
        pump()
        window._update_audio_status()
        assert (
            window.mixer_widget.fx_rack.assignment_combos[0].currentData() == "flanger"
        )
        assert abs(window.deck_a_widget.filter_knob.get_value() - 0.85) < 0.001
        app.sendEvent(window, QEvent(QEvent.Type.WindowDeactivate))
        assert "flanger" in rpc("get_state")["fx"]["selected"]
        report["checks"]["focus_preserves_rpc"] = True
        # Morir con jog y FX momentáneos activos debe terminar ambos.
        rpc("performance", operation="jog_begin", **scope)
        wait(lambda: rendered()["jogging"], "Jog antes de caída")
        exchange(dict(action="get_state", qa_exit_after=True))
        actor.wait(timeout=5)
        with BackendClient(server.endpoint, session_id="native-ipc-qa") as client:
            assert client.request("hello")["kind"] == "result"
            state = client.request("get_state")["payload"]
            assert "flanger" not in state["fx"]["selected"]
            deadline = time.perf_counter() + 5
            while (
                state["decks"]["A"]["rendered_performance"]["jogging"]
                and time.perf_counter() < deadline
            ):
                pump()
                state = client.request("get_state")["payload"]
            assert not state["decks"]["A"]["rendered_performance"]["jogging"]
            assert state["fx"]["amounts"]["A"] == 0.85
            newer = client.request("fx", operation="button", slot=0, pressed=True)[
                "payload"
            ]["gesture_id"]
            client.request(
                "fx",
                operation="button",
                slot=0,
                pressed=False,
                gesture_id=held["gesture_id"],
            )
            assert "flanger" in client.request("get_state")["payload"]["fx"]["selected"]
            client.request(
                "fx", operation="button", slot=0, pressed=False, gesture_id=newer
            )
            report["checks"]["abrupt_disconnect"] = state
            client.request("fx", operation="mode", mode="toggle")
            client.request("fx", operation="button", slot=0, pressed=True)
        with BackendClient(server.endpoint) as client:
            client.request("hello")
            assert "flanger" in client.request("get_state")["payload"]["fx"]["selected"]
            client.request("fx", operation="off")
        report["checks"]["toggle_survives_disconnect"] = True
        for _ in range(20):
            pump()
        after = geometry()
        assert before == after
        report["geometry"] = dict(before=before, after=after, identical=True)
        assert window.isMaximized() and engine._running
        report["checks"]["physical_audio_running"] = True
        report["audio"] = engine.diagnostics()
        report["callbacks"] = engine.callback_count
        report["underflows"] = engine.underflows
        assert engine.underflows == 0
        assert output and np.any(np.concatenate(output, axis=1))
        audio = np.concatenate(output, axis=1)
        sf.write(
            report_path.with_suffix(".wav"),
            audio.T,
            engine.sample_rate,
            subtype="FLOAT",
        )
        report["captured_audio"] = dict(
            format="concatenated distinct master snapshots, not continuous recording",
            seconds=audio.shape[1] / engine.sample_rate,
            peak=float(np.max(np.abs(audio))),
        )
        report["requests"] = server.requests
        report["pipe_rtt_p95_ms"] = float(np.percentile(rtts, 95) * 1000)
        # El probe incluye esperas QA; no se mezcla con RTT de una petición.
        report["pipe_rtt_excludes_probe"] = True
        report["passed"] = True
    except Exception as exc:
        report["errors"].append(repr(exc))
    finally:
        server.close()
        started = time.perf_counter()
        engine.stop()
        report["audio_stop_seconds"] = time.perf_counter() - started
        report["audio_worker_exitcode"] = engine.last_worker_exitcode
        window._update_audio_status()
        window.grab().save(str(report_path.with_suffix(".png")))
        window.close()
        if actor.poll() is None:
            actor.stdin.close()
            actor.wait(timeout=5)
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    print(
        json.dumps(
            {
                key: report.get(key)
                for key in (
                    "passed",
                    "errors",
                    "callbacks",
                    "underflows",
                    "audio_stop_seconds",
                )
            }
        )
    )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
