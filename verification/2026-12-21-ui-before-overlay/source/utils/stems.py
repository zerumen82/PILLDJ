"""Coordinación local fuera de Qt/audio; caché validada y proceso cancelable."""

import hashlib
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np

from audio.stems import SOURCES, StemBank

from .config import get_config, resource_path
from .identity import data_directory
from .stems_worker import fingerprint

_gpu_slot = threading.Lock()


def stems_settings() -> dict:
    settings = get_config()["stems"].copy()
    base = data_directory() / settings["directory"]
    settings["repository"] = str(base / "models")
    settings["cache"] = str(base / "cache")
    root = (
        Path(sys.executable).parent.parent
        if getattr(sys, "frozen", False)
        else resource_path()
    )
    settings["python"] = str(root / settings["environment"] / "Scripts" / "python.exe")
    return settings


def separation_available() -> bool:
    settings = stems_settings()
    return Path(settings["python"]).is_file() and bool(
        list(Path(settings["repository"]).glob("*.th"))
    )


def _read_bank(manifest_path: Path, source_hash: str, deck) -> StemBank:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["source_sha256"] != source_hash or set(manifest["files"]) != set(
        SOURCES
    ):
        raise ValueError("La caché de fuentes no corresponde al archivo")
    arrays = []
    root = manifest_path.parent.resolve()
    for name in SOURCES:
        path = (root / manifest["files"][name]).resolve(strict=True)
        if path.parent != root:
            raise ValueError("Ruta de fuente fuera de la caché")
        if fingerprint(path) != manifest["file_sha256"][name]:
            raise ValueError(f"Fuente dañada en la caché: {name}")
        arrays.append(deck.prepare(str(path)).data)
    samples = np.stack(arrays)
    if samples.shape[1:] != deck.audio_data.shape:
        raise ValueError("Las fuentes no coinciden con la duración/canales de la pista")
    # Igualar la suma al audio del motor también tras remuestrear una fuente
    # de frecuencia distinta: torchaudio y scipy usan filtros diferentes.
    samples[SOURCES.index("other")] += deck.audio_data - samples.sum(0)
    return StemBank(samples)


def prepare_stems(filepath: str, deck, cancel: threading.Event) -> StemBank:
    settings = stems_settings()
    source_hash = fingerprint(Path(filepath))
    identity = {
        key: settings[key]
        for key in ("model", "segment_seconds", "shifts", "overlap", "cache_version")
    }
    key = hashlib.sha256(
        (source_hash + json.dumps(identity, sort_keys=True)).encode()
    ).hexdigest()
    destination = Path(settings["cache"]) / key
    manifest = destination / "manifest.json"
    while not _gpu_slot.acquire(timeout=settings["poll_seconds"]):
        if cancel.is_set():
            raise InterruptedError("Separación cancelada")
    try:
        if cancel.is_set():
            raise InterruptedError("Separación cancelada")
        if not manifest.is_file():
            destination.mkdir(parents=True, exist_ok=True)
            job = {
                "settings": settings,
                "source": str(Path(filepath).resolve()),
                "destination": str(destination),
                "report": str(manifest),
            }
            job_path = destination / "job.json"
            job_path.write_text(json.dumps(job), encoding="utf-8")
            with (destination / "worker.log").open("w", encoding="utf-8") as log:
                process = subprocess.Popen(
                    [
                        settings["python"],
                        str(resource_path("utils", "stems_worker.py")),
                        str(job_path),
                    ],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                try:
                    while process.poll() is None:
                        if cancel.wait(settings["poll_seconds"]):
                            raise InterruptedError("Separación cancelada")
                    if process.returncode:
                        raise RuntimeError(
                            f"Separación fallida; detalles: {destination / 'worker.log'}"
                        )
                finally:
                    if process.poll() is None:
                        process.terminate()
                        try:
                            process.wait(timeout=settings["stop_seconds"])
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()
        if cancel.is_set():
            raise InterruptedError("Separación cancelada")
        return _read_bank(manifest, source_hash, deck)
    finally:
        _gpu_slot.release()
