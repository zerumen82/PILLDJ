"""Metadatos y MIX locales. Llamar desde workers; nunca desde audio."""

import hashlib
import json
import math
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .config import get_config
from .identity import data_directory, environment_value


def database_path() -> Path:
    return Path(
        environment_value(
            "LIBRARY_DB", data_directory() / get_config()["library"]["database"]
        )
    )


@contextmanager
def _connect(path: Path | None = None):
    path = database_path() if path is None else path
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(
        path, timeout=get_config()["library"]["database_timeout_seconds"]
    )
    try:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS analysis (path TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, features TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS playlists (name TEXT PRIMARY KEY, content TEXT NOT NULL)"
        )
        yield connection
        connection.commit()
    finally:
        connection.close()


def _fingerprint(path: str) -> str:
    stat = Path(path).stat()
    settings = get_config()["analysis"]
    signature = (
        stat.st_size,
        stat.st_mtime_ns,
        settings["hop_length"],
        settings["max_seconds"],
        settings["cache_version"],
    )
    return hashlib.sha256(json.dumps(signature).encode()).hexdigest()


def read_features(path: str, store: Path | None = None) -> dict | None:
    canonical = str(Path(path).resolve())
    fingerprint = _fingerprint(canonical)
    with _connect(store) as db:
        row = db.execute(
            "SELECT features FROM analysis WHERE path=? AND fingerprint=?",
            (canonical, fingerprint),
        ).fetchone()
    if row is None:
        return None
    result = json.loads(row[0])
    if not isinstance(result, dict):
        raise ValueError("Análisis guardado inválido")
    bpm = result.get("bpm")
    duration = result.get("analyzed_seconds")
    beats = result.get("beat_times")
    if (
        (
            bpm is not None
            and (type(bpm) not in (int, float) or not math.isfinite(bpm) or bpm <= 0)
        )
        or type(duration) not in (int, float)
        or not math.isfinite(duration)
        or duration < 0
        or not isinstance(beats, list)
        or any(
            type(beat) not in (int, float)
            or not math.isfinite(beat)
            or not 0 <= beat <= duration
            for beat in beats
        )
        or any(right <= left for left, right in zip(beats, beats[1:]))
        or (result.get("key") is not None and not isinstance(result["key"], str))
    ):
        raise ValueError("Análisis guardado inválido")
    return result


def write_features(
    path: str, features: dict, fingerprint: str | None = None, store: Path | None = None
):
    canonical = str(Path(path).resolve())
    current = _fingerprint(canonical)
    if fingerprint is not None and current != fingerprint:
        return
    with _connect(store) as db:
        db.execute(
            "INSERT OR REPLACE INTO analysis VALUES (?,?,?)",
            (canonical, current, json.dumps(features, allow_nan=False)),
        )


def analysis_fingerprint(path: str) -> str:
    return _fingerprint(path)


def read_mix(store: Path | None = None) -> list[dict]:
    with _connect(store) as db:
        row = db.execute(
            "SELECT content FROM playlists WHERE name=?", ("MIX",)
        ).fetchone()
    if row is None:
        return []
    rows = json.loads(row[0])
    if not isinstance(rows, list) or any(
        not isinstance(item, dict)
        or not isinstance(item.get("id"), str)
        or not isinstance(item.get("path"), str)
        for item in rows
    ):
        raise ValueError("La lista MIX guardada no tiene un formato válido")
    return rows


def write_mix(rows: list[dict], store: Path | None = None) -> None:
    with _connect(store) as db:
        db.execute(
            "INSERT OR REPLACE INTO playlists VALUES (?,?)",
            ("MIX", json.dumps(rows, ensure_ascii=False)),
        )
