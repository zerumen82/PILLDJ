import logging
import threading
from typing import Callable

import librosa

logger = logging.getLogger(__name__)


def analyze_bpm(filepath: str, callback: Callable[[float], None]) -> None:
    def _work():
        try:
            y, sr = librosa.load(filepath, sr=None, mono=True)
            tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
            if hasattr(tempo, "__len__"):
                tempo = float(tempo[0]) if len(tempo) > 0 else 0.0
            callback(float(tempo))
        except Exception:
            logger.exception("Error de análisis BPM: archivo=%s", filepath)
            callback(0.0)

    thread = threading.Thread(target=_work, daemon=True)
    thread.start()


def get_bpm_sync(filepath: str) -> float:
    try:
        y, sr = librosa.load(filepath, sr=None, mono=True)
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
        if hasattr(tempo, "__len__"):
            tempo = float(tempo[0]) if len(tempo) > 0 else 0.0
        return float(tempo)
    except Exception:
        logger.exception("Error de análisis BPM síncrono: archivo=%s", filepath)
        return 0.0
