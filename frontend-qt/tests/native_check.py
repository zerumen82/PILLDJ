"""QA explícito de la muestra nativa; usa datos/SQLite aislados y cero MIDI.

No se ejecuta en producción. --audio abre la salida física configurada y reproduce
las fixtures de prueba ya identificadas del proyecto con sus niveles originales.
"""

import argparse
import json
import multiprocessing
import os
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", action="store_true")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--debug-gui", action="store_true")
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="qt-native-", dir=ROOT / "verification"))
    os.environ["PILLDJ_LIBRARY_DB"] = str(work / "library.sqlite3")
    os.environ["PILLDJ_DATA_DIR"] = str(work / "logs")
    os.environ["PATH"] = str(ROOT / ".tools/qt/6.12.1/bin") + ";" + os.environ["PATH"]
    os.environ["QT_PLUGIN_PATH"] = str(ROOT / ".tools/qt/6.12.1/plugins")
    os.environ["QML_IMPORT_PATH"] = str(ROOT / ".tools/qt/6.12.1/qml")
    from audio.engine import create_audio_engine
    from backend.ipc import BackendServer
    from backend.service import BackendService
    from protocol.client import BackendClient
    from utils.config import get_config
    from utils.hotcues import HotCueStore
    from utils.logging_setup import configure_logging

    configure_logging()
    endpoint = r"\\.\pipe\PILLDJ-qt-qa-" + uuid4().hex
    report_path = ROOT / "verification/2026-12-21-qt-native-check.json"
    report = {
        "isolation": str(work),
        "audio_requested": args.audio,
        "midi_opened": False,
    }
    with ExitStack() as cleanup:
        server = BackendServer(endpoint=endpoint)
        cleanup.callback(server.close)
        engine = create_audio_engine()
        cleanup.callback(engine.stop)
        cues = HotCueStore(work / "cues")
        cleanup.callback(cues.close)
        backend = BackendService(engine, cues)
        cleanup.callback(backend.close)
        backend.host_mode = "standalone"
        server.backend = backend
        if args.audio:
            engine.start()
            if not engine._running:
                raise RuntimeError(engine.last_error or "No arrancó audio real")
        server.start()
        cleanup.callback(server.close)
        commands = [
            {"action": "get_state"},
            {"action": "set_control", "deck": "B", "control": "gain", "value": 0.65},
            {"action": "get_state"},
            {"action": "load_track", "deck": "A", "path": "missing-relative.wav"},
            {"action": "library_query", "scope": "mix"},
        ]
        script = work / "probe-commands.json"
        script.write_text(json.dumps(commands), encoding="utf-8")
        probe_report = work / "probe-report.json"
        probe = subprocess.run(
            [
                str(ROOT / "frontend-qt/build/Release/pilldj_pipe_probe.exe"),
                str(ROOT / "config.json"),
                endpoint,
                str(script),
                str(probe_report),
            ],
            capture_output=True,
            timeout=30,
            cwd=ROOT,
        )
        result = json.loads(probe_report.read_text(encoding="utf-8"))
        assert probe.returncode == 0 and result["transport_completed"], result
        assert result["server_pid"] == os.getpid()
        assert result["hello"]["payload"]["host_mode"] == "standalone"
        replies = [row["response"] for row in result["replies"]]
        assert replies[1]["kind"] == "accepted"
        assert (
            replies[2]["payload"]["decks"]["B"]["requested_controls"]["knobs"]["gain"]
            == 0.65
        )
        assert (
            replies[3]["kind"] == "error"
            and replies[3]["payload"]["code"] == "bad_request"
        )
        report["probe"] = result
        report["limited_handle_real_host"] = True
        if args.gui:
            fixtures = ROOT / "verification/2026-12-21-controller-native-final-files"
            paths = [
                str(fixtures / name)
                for name in ("deck-A.wav", "deck-B.wav", "analysis-C.wav")
            ]
            assert all(Path(path).exists() for path in paths)
            steps = [
                {
                    "at_ms": 0,
                    "operation": "command",
                    "payload": {"action": "load_track", "deck": "A", "path": paths[0]},
                },
                {
                    "at_ms": 0,
                    "operation": "command",
                    "payload": {"action": "load_track", "deck": "B", "path": paths[1]},
                },
                {
                    "at_ms": 0,
                    "operation": "command",
                    "payload": {
                        "action": "library",
                        "operation": "add_files",
                        "paths": paths,
                    },
                },
                {"at_ms": 8000, "operation": "click", "object": "playA"},
                {"at_ms": 8200, "operation": "click", "object": "playB"},
                {
                    "at_ms": 10000,
                    "operation": "command",
                    "payload": {
                        "action": "fx",
                        "operation": "amount",
                        "deck": "A",
                        "value": 0.7,
                    },
                },
                {"at_ms": 10200, "operation": "click", "object": "fx0"},
                {"at_ms": 11000, "operation": "pause_ui", "milliseconds": 350},
                {
                    "at_ms": 12000,
                    "operation": "pad",
                    "deck": "A",
                    "slot": 0,
                    "pressed": True,
                },
                {
                    "at_ms": 12200,
                    "operation": "pad",
                    "deck": "A",
                    "slot": 0,
                    "pressed": False,
                },
                {"at_ms": 14000, "operation": "jog", "deck": "B", "phase": "begin"},
                {
                    "at_ms": 14200,
                    "operation": "jog",
                    "deck": "B",
                    "phase": "move",
                    "turns": -0.02,
                },
                {"at_ms": 14400, "operation": "jog", "deck": "B", "phase": "release"},
                {
                    "at_ms": 16000,
                    "operation": "capture",
                    "name": "screenshot_saved",
                    "path": str(ROOT / "verification/2026-12-21-qt-quick-native.png"),
                },
            ]
            steps.extend(
                [
                    {"at_ms": 16200, "operation": "overlay", "visible": True},
                    {
                        "at_ms": 16500,
                        "operation": "capture",
                        "name": "overlay_saved",
                        "path": str(
                            ROOT / "verification/2026-12-21-qt-quick-overlay.png"
                        ),
                    },
                    {"at_ms": 16800, "operation": "overlay", "visible": False},
                    {
                        "at_ms": 17000,
                        "operation": "capture",
                        "name": "restored_saved",
                        "path": str(
                            ROOT / "verification/2026-12-21-qt-quick-restored.png"
                        ),
                    },
                    {
                        "at_ms": 17200,
                        "operation": "resize",
                        "width": 1280,
                        "height": 720,
                    },
                    {
                        "at_ms": 17600,
                        "operation": "capture",
                        "name": "narrow_saved",
                        "path": str(
                            ROOT / "verification/2026-12-21-qt-quick-narrow.png"
                        ),
                    },
                ]
            )
            qa_file = work / "qa.json"
            gui_report = work / "gui-report.json"
            qa_file.write_text(
                json.dumps(
                    {"duration_ms": 18000, "report": str(gui_report), "steps": steps}
                ),
                encoding="utf-8",
            )
            with (
                (work / "gui-stdout.log").open("wb") as stdout,
                (work / "gui-stderr.log").open("wb") as stderr,
            ):
                gui_command = [
                    str(ROOT / "frontend-qt/build/Release/pilldj_quick.exe"),
                    "--root",
                    str(ROOT),
                    "--config",
                    str(ROOT / "config.json"),
                    "--endpoint",
                    endpoint,
                    "--qa",
                    str(qa_file),
                ]
                if args.debug_gui:
                    gui_command = [
                        r"C:\Program Files (x86)\Windows Kits\10\Debuggers\x64\cdb.exe",
                        "-G",
                        "-c",
                        "sxd eh; g; .ecxr; kb; q",
                        *gui_command,
                    ]
                child = subprocess.Popen(
                    gui_command,
                    cwd=ROOT,
                    stdout=stdout,
                    stderr=stderr,
                )
                began = time.perf_counter()
                snapshots = []
                callback_samples = []
                while child.poll() is None and time.perf_counter() - began < 40:
                    if args.audio:
                        callback_samples.append(
                            {
                                "utc_ms": time.time() * 1000,
                                "callbacks": engine.callback_count,
                            }
                        )
                        snapshot = engine.get_last_output()
                        if snapshot.size:
                            snapshots.append(snapshot.copy())
                    time.sleep(0.05)
                if child.poll() is None:
                    child.kill()
                    child.wait()
                    raise TimeoutError("Ventana nativa no cerró el escenario QA")
            report["gui_exit_code"] = child.returncode
            report["gui_stderr"] = (work / "gui-stderr.log").read_text(
                encoding="utf-8", errors="replace"
            )
            if not gui_report.exists():
                report["passed"] = False
                report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
                raise RuntimeError(report["gui_stderr"] or "No hubo informe GUI")
            gui = json.loads(gui_report.read_text(encoding="utf-8"))
            report["gui"] = gui
            assert child.returncode == 0 and gui.get("screenshot_saved"), report[
                "gui_stderr"
            ]
            assert "missing_control" not in gui, gui.get("missing_control")
            assert not gui["last_error"], gui["last_error"]
            assert gui["steps_attempted"] == len(steps)
            assert (
                gui["overlay_saved"] and gui["restored_saved"] and gui["narrow_saved"]
            )
            assert (
                gui["screenshot_saved_console_geometry"]
                == gui["overlay_saved_console_geometry"]
                == gui["restored_saved_console_geometry"]
            )
            report["console_geometry_preserved_with_overlay"] = True
            assert gui["overlay_below_overview"] and gui["overlay_transport_visible"]
            assert (
                gui["compact_eq_dial_min_pixels"]
                >= get_config()["appearance"]["metrics"]["knob_radius"]
            )
            assert gui["compact_fx_labels_untruncated"]
            report["audio"] = engine.diagnostics()
            report["callbacks"] = engine.callback_count
            report["underflows"] = engine.underflows
            if args.audio:
                import numpy as np
                import soundfile as sf

                assert snapshots and engine.callback_count > 0
                assert engine.underflows == 0
                pause = gui["ui_pause"]
                during = [
                    item["callbacks"]
                    for item in callback_samples
                    if pause["began_utc_ms"] <= item["utc_ms"] <= pause["ended_utc_ms"]
                ]
                assert len(during) >= 2 and during[-1] > during[0], during
                report["callbacks_observed_during_ui_pause"] = during[-1] - during[0]
                report["ui_pause_ms"] = pause["elapsed_ms"]
                captured = np.concatenate(snapshots, axis=1)
                report["sampled_output_peak"] = float(np.max(np.abs(captured)))
                assert report["sampled_output_peak"] > 0
                sf.write(
                    str(ROOT / "verification/2026-12-21-qt-quick-sampled.wav"),
                    captured.T,
                    engine.sample_rate,
                )
                playing = [
                    observation["state"]["decks"] for observation in gui["observations"]
                ]
                assert any(
                    state["A"]["rendered_playing"] and state["B"]["rendered_playing"]
                    for state in playing
                )
                report["both_decks_rendered_playing"] = True
        # GUI/probe disconnect must not close the host or its audio process.
        callbacks = engine.callback_count
        time.sleep(0.15)
        with BackendClient(endpoint) as client:
            client.request("hello")
            assert client.server_pid == os.getpid()
            final = client.request("get_state")
            report["reconnected_same_host"] = True
            if args.audio:
                assert engine.callback_count > callbacks
                assert final["payload"]["audio"]["running"]
        report["passed"] = True
    report["audio_stopped_after_cleanup"] = not engine._running
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                key: value
                for key, value in report.items()
                if key not in ("probe", "gui", "gui_stderr")
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
