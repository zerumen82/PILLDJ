"""Análisis local sobre las muestras decodificadas; llamar desde un worker."""

import logging
import multiprocessing
import os
import threading
from dataclasses import asdict, dataclass
from sqlite3 import Error as DatabaseError

import numpy as np

from .config import get_config

logger = logging.getLogger(__name__)


def _set_worker_priority(process) -> int | None:
    """Bajar solo nuestro hijo Windows antes de sus imports CPU intensivos."""
    if os.name != "nt" or not get_config()["analysis"]["background_priority"]:
        return None
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.SetPriorityClass.restype = wintypes.BOOL
    kernel.GetPriorityClass.argtypes = [wintypes.HANDLE]
    kernel.GetPriorityClass.restype = wintypes.DWORD
    handle = wintypes.HANDLE(process.sentinel)
    # Constante Win32 BELOW_NORMAL_PRIORITY_CLASS, no una prioridad inventada.
    below_normal = 0x00004000
    if not kernel.SetPriorityClass(handle, below_normal):
        raise ctypes.WinError(ctypes.get_last_error())
    observed = int(kernel.GetPriorityClass(handle))
    if observed != below_normal:
        raise OSError(f"Prioridad inesperada del worker: {observed}")
    return observed


@dataclass(frozen=True)
class TrackFeatures:
    bpm: float | None
    key: str | None
    beat_times: tuple[float, ...] = ()
    analyzed_seconds: float = 0.0


def analyze_samples(data: np.ndarray, sample_rate: int) -> TrackFeatures:
    import librosa

    settings = get_config()["analysis"]
    limit = int(settings["max_seconds"] * sample_rate)
    mono = data[:, :limit].mean(axis=0).astype(np.float32)
    if not mono.size or not np.any(mono):
        return TrackFeatures(None, None)
    tempo, beat_frames = librosa.beat.beat_track(
        y=mono, sr=sample_rate, hop_length=settings["hop_length"]
    )
    bpm = float(np.asarray(tempo).reshape(-1)[0])
    chroma = librosa.feature.chroma_stft(
        y=mono, sr=sample_rate, hop_length=settings["hop_length"]
    )
    # Clase de altura predominante; no implica modo mayor/menor ni certeza tonal.
    notes = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
    key = notes[int(np.argmax(chroma.mean(axis=1)))]
    beat_times = librosa.frames_to_time(
        beat_frames, sr=sample_rate, hop_length=settings["hop_length"]
    )
    return TrackFeatures(
        bpm if bpm > 0 else None,
        key,
        tuple(float(value) for value in beat_times),
        len(mono) / sample_rate,
    )


def extract_waveform(filepath: str, max_points: int = 2000) -> np.ndarray:
    import librosa

    if max_points <= 0:
        raise ValueError("max_points debe ser positivo")
    y, _ = librosa.load(filepath, sr=None, mono=True)
    if len(y) <= max_points:
        return y
    chunks = np.array_split(y, max_points)
    return np.array([float(np.sqrt(np.mean(chunk**2))) for chunk in chunks])


def detect_key(filepath: str) -> str | None:
    import librosa

    y, sample_rate = librosa.load(filepath, sr=None, mono=True)
    return analyze_samples(y[np.newaxis, :], sample_rate).key


def _analyze_file_worker(filepath: str, connection) -> None:
    """El GIL y la compilación JIT de librosa pertenecen a otro proceso."""
    import soundfile as sf

    try:
        with sf.SoundFile(filepath) as source:
            limit = int(get_config()["analysis"]["max_seconds"] * source.samplerate)
            samples = source.read(frames=limit, dtype="float32", always_2d=True)
            sample_rate = source.samplerate
        features = analyze_samples(samples.T, sample_rate)
        connection.send((True, features))
    except Exception as exc:
        connection.send((False, f"{type(exc).__name__}: {exc}"))
    finally:
        connection.close()


def _run_analysis_process(
    filepath: str, cancel: threading.Event
) -> TrackFeatures | None:
    """Coordinador para un hilo de carga; el callback nunca espera al proceso."""
    if cancel.is_set():
        return None
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(
        target=_analyze_file_worker, args=(filepath, sender), daemon=True
    )
    try:
        process.start()
        try:
            priority = _set_worker_priority(process)
            logger.info(
                "Prioridad del análisis: pid=%s clase=%s", process.pid, priority
            )
        except OSError:
            logger.warning(
                "No se pudo bajar prioridad del análisis: pid=%s",
                process.pid,
                exc_info=True,
            )
        sender.close()
        logger.info("Análisis aislado: pid=%s archivo=%s", process.pid, filepath)
        while not cancel.is_set():
            if receiver.poll(get_config()["analysis"]["worker_poll_seconds"]):
                try:
                    success, result = receiver.recv()
                except EOFError as exc:
                    raise RuntimeError(
                        "El proceso de análisis terminó sin resultado"
                    ) from exc
                if not success:
                    raise RuntimeError(result)
                return result
            if not process.is_alive():
                if receiver.poll():
                    continue
                raise RuntimeError(
                    f"El proceso de análisis terminó con código {process.exitcode}"
                )
        return None
    finally:
        receiver.close()
        sender.close()
        if process.pid is not None:
            if cancel.is_set() and process.is_alive():
                process.terminate()
            process.join(timeout=get_config()["analysis"]["worker_stop_seconds"])
            if process.is_alive():
                process.kill()
                process.join(timeout=get_config()["analysis"]["worker_stop_seconds"])
            process.close()


_analysis_slot = threading.Semaphore(1)


def analyze_in_process(filepath: str, cancel: threading.Event) -> TrackFeatures | None:
    """Reutiliza caché y limita el análisis CPU a un proceso para toda la app."""
    from .library_store import (
        analysis_fingerprint,
        database_path,
        read_features,
        write_features,
    )

    if cancel.is_set():
        return None
    store = database_path()
    try:
        cached = read_features(filepath, store)
        if cached is not None:
            return TrackFeatures(
                cached["bpm"],
                cached["key"],
                tuple(cached["beat_times"]),
                cached["analyzed_seconds"],
            )
    except (OSError, ValueError, KeyError, DatabaseError) as exc:
        logger.warning("Caché no disponible para %s: %s", filepath, exc)
    while not _analysis_slot.acquire(
        timeout=get_config()["analysis"]["worker_poll_seconds"]
    ):
        if cancel.is_set():
            return None
    try:
        if cancel.is_set():
            return None
        try:
            signature = analysis_fingerprint(filepath)
        except OSError as exc:
            raise RuntimeError(f"No se puede analizar {filepath}: {exc}") from exc
        result = _run_analysis_process(filepath, cancel)
        if result is not None and not cancel.is_set():
            try:
                write_features(filepath, asdict(result), signature, store)
            except (OSError, ValueError, DatabaseError) as exc:
                logger.warning("No se pudo guardar análisis de %s: %s", filepath, exc)
        return result
    finally:
        _analysis_slot.release()
