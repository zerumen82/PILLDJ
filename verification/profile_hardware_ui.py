"""Diagnóstico local de dibujo; no se importa en producción."""

import json
import multiprocessing
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
from audio.engine import AudioEngine
from ui.main_window import MainWindow, DeckWidget
from ui.hardware import HardwarePanel, HardwareButton, HardwareSlider
from ui.jog_wheel import JogWheel
from ui.power_meters import PowerMeterWidget
from utils.verification_fx import start_verification


def main():
    app = QApplication([])
    timings = defaultdict(list)
    for cls, name in [(HardwarePanel, "paintEvent"), (HardwareButton, "paintEvent"),
                      (HardwareSlider, "paintEvent"), (JogWheel, "paintEvent"),
                      (PowerMeterWidget, "paintEvent"), (DeckWidget, "_poll"),
                      (MainWindow, "_update_audio_status")]:
        original = getattr(cls, name)
        def wrap(self, *args, original=original, key=cls.__name__ + "." + name):
            start = time.perf_counter()
            value = original(self, *args)
            timings[key].append((time.perf_counter() - start) * 1000)
            return value
        setattr(cls, name, wrap)
    engine = AudioEngine()
    window = MainWindow(engine)
    window.show()
    app.processEvents()
    engine.start()
    changes = []
    last = -1
    def observe():
        nonlocal last
        if engine.underflows != last:
            changes.append(dict(underflows=engine.underflows, callbacks=engine.callback_count,
                                playing=engine.deck_a.playing, bpm=bool(engine.deck_a.bpm)))
            last = engine.underflows
    timer = QTimer(window)
    timer.timeout.connect(observe)
    timer.start(50)
    start_verification(app, engine, window, "verification/hardware-ui-profile-runtime.json", True)
    app.exec()
    window.close_workers()
    report = {key:dict(count=len(values), total_ms=sum(values), max_ms=max(values))
              for key, values in timings.items()}
    report["underflow_observations"] = changes
    Path("verification/hardware-ui-profile.json").write_text(json.dumps(report,indent=2))


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
