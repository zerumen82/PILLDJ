"""Prueba nativa de dos decks con WAV conocidos; no forma parte del runtime."""

import json
import multiprocessing
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    import numpy as np
    import soundfile as sf
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication

    from audio.engine import AudioEngine
    from ui.main_window import MainWindow
    from utils.config import get_config
    from utils.logging_setup import configure_logging

    os.environ["PILLDJ_DATA_DIR"] = str(ROOT / "verification" / "neon-dual-logs")
    configure_logging()
    app = QApplication([])
    engine = AudioEngine()
    window = MainWindow(engine)
    window.resize(1280, 800)
    report_path = ROOT / "verification" / "neon-dual.json"
    settings = get_config()["verification"]
    samples = np.arange(round(engine.sample_rate * settings["track_seconds"])) / engine.sample_rate
    envelope = .1 + np.exp(-((samples % .5) / .025))
    paths = []
    for deck, frequency in (("A", 440), ("B", 659.25)):
        path = ROOT / "verification" / ("neon-dual-" + deck + ".wav")
        data = (settings["tone_level"] * np.sin(2 * np.pi * frequency * samples) * envelope).astype(np.float32)
        sf.write(path, data, engine.sample_rate, subtype="FLOAT")
        paths.append(path)
    window.deck_a_widget.load_file(str(paths[0]))
    window.deck_b_widget.load_file(str(paths[1]))
    window.show()
    engine.start()
    start = time.monotonic()
    playing = None
    callback_start = 0
    snapshots = []
    timer = QTimer(window)
    timer.setInterval(get_config()["ui"]["refresh_ms"])

    def finish(error=""):
        timer.stop()
        window.grab().save(str(report_path.with_suffix(".png")))
        engine.stop()
        samples = np.concatenate(snapshots, axis=1) if snapshots else np.zeros((2, 0), np.float32)
        if samples.size:
            sf.write(report_path.with_suffix(".wav"), samples.T, engine.sample_rate, subtype="FLOAT")
        error = error or engine.poll_diagnostics()
        report = {
            "passed": not error and engine.underflows == 0 and bool(samples.size and np.any(samples)),
            "error": error, "underflows_total": engine.underflows,
            "playback_callbacks": engine.callback_count - callback_start,
            "bpm_a": window.deck_a_widget.bpm, "bpm_b": window.deck_b_widget.bpm,
            "note_a": window.deck_a_widget.key_label.text(), "note_b": window.deck_b_widget.key_label.text(),
            "library_rows": window.library.model.rowCount(),
            "curve": engine.mixer.curve,
            "captured_peak": float(np.max(np.abs(samples))) if samples.size else 0,
            "window": [window.width(), window.height()],
            "elapsed_seconds": time.monotonic() - start,
            "snapshots_seconds": samples.shape[1] / engine.sample_rate,
        }
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False), flush=True)
        app.exit(0 if report["passed"] else 1)

    def poll():
        nonlocal playing, callback_start
        if engine.last_error or not engine._running:
            finish(engine.last_error or "Stream detenido")
            return
        if time.monotonic() - start > settings["timeout_seconds"]:
            finish("Tiempo de análisis agotado")
            return
        if playing is None:
            if not (window.deck_a_widget.bpm and window.deck_b_widget.bpm):
                return
            window.mixer_widget.curve_combo.setCurrentIndex(window.mixer_widget.curve_combo.findData("full"))
            window.crossfader.setValue(0)
            window.deck_a_widget.play_btn.click()
            window.deck_b_widget.play_btn.click()
            callback_start = engine.callback_count
            playing = time.monotonic()
        else:
            elapsed = time.monotonic() - playing
            window.crossfader.setValue(min(1000, round(elapsed / settings["seconds"] * 1000)))
            snapshots.append(engine.get_last_output())
            if elapsed >= settings["seconds"]:
                finish()

    timer.timeout.connect(poll)
    timer.start()
    try:
        code = app.exec()
    finally:
        window.close()
        engine.stop()
    raise SystemExit(code)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
