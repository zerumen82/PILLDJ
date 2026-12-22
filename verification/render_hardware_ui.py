"""Vista real de fuentes + verificación DSP; usa fixtures identificadas como prueba."""

import multiprocessing
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt6.QtWidgets import QApplication

from audio.engine import AudioEngine
from ui.main_window import MainWindow
from utils.verification_fx import start_verification
from utils.identity import APP_NAME


def main():
    app = QApplication([])
    app.setApplicationName(APP_NAME)
    engine = AudioEngine()
    window = MainWindow(engine)
    window.setFixedSize(1280, 720)
    window.show()
    app.processEvents()
    engine.start()

    def capture():
        # El verificador ya paró PortAudio. Capturamos el último estado real,
        # sin bloquear el callback con grab/PNG o cambios de geometría.
        window.setFixedSize(1280, 720)
        app.processEvents()
        window.main_splitter.setSizes([520, 160])
        app.processEvents()
        window.grab().save("verification/hardware-ui-playing-1280.png")
        window.setFixedSize(1600, 1000)
        app.processEvents()
        window.main_splitter.setSizes([780, 180])
        app.processEvents()
        window.grab().save("verification/hardware-ui-playing-1600.png")
        print("Native source screenshots saved", flush=True)

    app.aboutToQuit.connect(capture)
    try:
        start_verification(
            app, engine, window, "verification/hardware-ui-performance.json", True
        )
        result = app.exec()
    finally:
        window.close_workers()
    sys.exit(result)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
