"""QA nativa: reinicio, fallo de hijo, fallo de dispositivo y memoria compartida."""

import json
import multiprocessing
import os
import sys
import time
from multiprocessing.shared_memory import SharedMemory
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from audio.deck import AudioTrack
from audio.remote_engine import ProcessAudioEngine
from ui.main_window import MainWindow
from utils.config import get_config


def main():
    report_path = Path(sys.argv[1]).resolve()
    os.environ["PILLDJ_LIBRARY_DB"] = str(report_path.with_suffix(".sqlite3"))
    app = QApplication([])
    app.setOrganizationName("PILLDJ-verification")
    app.setApplicationName("PILLDJ-process-lifecycle")
    engine = ProcessAudioEngine()
    window = MainWindow(engine)
    ticks = np.arange(engine.sample_rate * 20) / engine.sample_rate
    data = np.tile((0.01 * np.sin(2 * np.pi * 997 * ticks)).astype(np.float32), (2, 1))
    data.setflags(write=False)
    deck = engine.deck_a
    deck.load_track(AudioTrack(data, "synthetic-lifecycle-997Hz.wav"))
    deck.bpm = 120
    deck.set_beat_times(np.arange(0, 20, 0.5))
    window.deck_a_widget.gain_knob.set_value(
        0.5 - 6 / (2 * get_config()["mixer"]["gain_limit_db"])
    )
    deck.play()
    window.showMaximized()
    app.processEvents()
    started = time.perf_counter()
    phase = "initial"
    evidence, errors = [], []
    restart_position = 0
    previous_pid = None
    timer = QTimer(window)
    timer.setInterval(20)

    def require(condition, message):
        if not condition:
            raise AssertionError(message)

    def stop_and_check():
        names = [memory.name for memory in engine._channel._memory.values()]
        before = time.perf_counter()
        engine.stop()
        evidence.append(
            dict(
                action="stop",
                exitcode=engine.last_worker_exitcode,
                seconds=time.perf_counter() - before,
            )
        )
        require(
            engine.last_worker_exitcode == 0, "El cierre normal dejó un hijo con fallo"
        )
        for name in names:
            try:
                leaked = SharedMemory(name=name)
            except FileNotFoundError:
                continue
            leaked.close()
            raise AssertionError(
                "Quedó memoria compartida abierta tras cerrar ambos procesos"
            )

    def finish():
        timer.stop()
        engine.stop()
        require(not engine._running, "El motor no terminó")
        window.close_workers()
        report_path.write_text(
            json.dumps(
                dict(
                    passed=not errors,
                    errors=errors,
                    source="Native Windows physical output, labeled synthetic fixture",
                    evidence=evidence,
                    elapsed_seconds=time.perf_counter() - started,
                ),
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        app.exit(1 if errors else 0)

    def poll():
        nonlocal phase, restart_position, previous_pid
        try:
            require(time.perf_counter() - started < 90, f"Tiempo agotado en {phase}")
            if phase == "initial" and engine.callback_count > 80:
                require(np.any(engine.get_last_output()), "No hubo audio real inicial")
                sizes = get_config()["performance"]["autoloop_sizes_beats"]
                window.deck_a_widget.autoloop_encoder.step_by(
                    sizes.index(16) - sizes.index(deck.autoloop_beats)
                )
                window.deck_a_widget._on_autoloop()
                phase = "loop_ready"
            elif phase == "loop_ready" and deck.loop_length_beats == 16:
                deck.hotcue_press(0)
                phase = "cue"
            elif phase == "cue" and deck.hotcues[0] is not None:
                previous_pid, restart_position = engine.worker_pid, deck.position
                evidence.append(
                    dict(
                        action="initial",
                        pid=previous_pid,
                        cue=deck.hotcues[0],
                        position=restart_position,
                        diagnostics=engine.diagnostics(),
                    )
                )
                stop_and_check()
                window.mixer_widget.audio_restart_button.click()
                require(engine._running, engine.last_error)
                require(engine.worker_pid != previous_pid, "No se creó un nuevo motor")
                phase = "restarted"
            elif phase == "restarted" and engine.callback_count > 80:
                require(
                    deck.position > restart_position,
                    "El reinicio perdió posición/reproducción",
                )
                require(deck.hotcues[0] is not None, "El reinicio perdió Hot Cues")
                require(deck.gain_db == -6, "El reinicio no respeta el mando GAIN")
                require(
                    deck.autoloop_beats == 16 and deck.loop_length_beats == 16,
                    "El reinicio perdió AUTOLOOP o el loop fijo",
                )
                require(
                    np.any(engine.get_last_output()),
                    "El motor reiniciado no produce audio",
                )
                evidence.append(
                    dict(
                        action="restarted",
                        pid=engine.worker_pid,
                        position=deck.position,
                        cue=deck.hotcues[0],
                    )
                )
                import ctypes
                from ctypes import wintypes

                # PyDLL conserva el GIL: el puente y Qt quedan detenidos, el hijo no.
                kernel = ctypes.PyDLL("kernel32")
                kernel.Sleep.argtypes = [wintypes.DWORD]
                kernel.Sleep.restype = None
                previous_callbacks = engine.callback_count
                stall_seconds = (
                    get_config()["audio"]["process"]["response_timeout_seconds"] * 1.25
                )
                kernel.Sleep(round(stall_seconds * 1000))
                evidence.append(
                    dict(
                        action="parent_interpreter_stall",
                        seconds=stall_seconds,
                        callbacks_before=previous_callbacks,
                    )
                )
                phase = "after_stall"
            elif (
                phase == "after_stall"
                and engine.callback_count > evidence[-1]["callbacks_before"]
            ):
                require(
                    engine._running and not engine.last_error,
                    "El bloqueo de UI interrumpió el audio",
                )
                evidence.append(
                    dict(
                        action="audio_survived_parent_stall",
                        callbacks=engine.callback_count,
                        diagnostics=engine.diagnostics(),
                    )
                )
                engine._process.terminate()  # Solo nuestro hijo de esta prueba explícita.
                phase = "crashed"
            elif phase == "crashed" and not engine._running:
                require(bool(engine.last_error), "La caída no produjo diagnóstico")
                require(
                    not np.any(engine.get_last_output()),
                    "La caída conserva muestras antiguas como nivel activo",
                )
                evidence.append(dict(action="crash_detected", error=engine.last_error))
                engine.stop()
                require(engine.start(), engine.last_error)
                phase = "recovered"
            elif phase == "recovered" and engine.callback_count > 80:
                require(
                    np.any(engine.get_last_output()),
                    "No se recuperó audio después del fallo",
                )
                evidence.append(
                    dict(
                        action="recovered",
                        pid=engine.worker_pid,
                        diagnostics=engine.diagnostics(),
                    )
                )
                stop_and_check()
                original_config = os.environ.get("PILLDJ_CONFIG")
                invalid_path = report_path.with_name(
                    report_path.stem + "-invalid-config.json"
                )
                invalid_path.write_text(
                    json.dumps(
                        {
                            "audio": {
                                "output_device": "PILLDJ nonexistent verification output"
                            }
                        }
                    ),
                    encoding="utf-8",
                )
                try:
                    os.environ["PILLDJ_CONFIG"] = str(invalid_path)
                    get_config.cache_clear()
                    invalid = ProcessAudioEngine()
                    try:
                        require(
                            not invalid.start(),
                            "Un dispositivo inexistente se anunció abierto",
                        )
                        require(bool(invalid.last_error), "Falta error de apertura")
                        evidence.append(
                            dict(action="invalid_device", error=invalid.last_error)
                        )
                    finally:
                        invalid.stop()
                finally:
                    if original_config is None:
                        os.environ.pop("PILLDJ_CONFIG", None)
                    else:
                        os.environ["PILLDJ_CONFIG"] = original_config
                    get_config.cache_clear()
                finish()
        except Exception as exc:
            errors.append(str(exc))
            finish()

    if not engine.start():
        errors.append(engine.last_error)
        finish()
        return 1
    timer.timeout.connect(poll)
    timer.start()
    return app.exec()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
