"""Migración local y aditiva de datos; nunca se ejecuta en el callback."""

import os
import shutil
import stat
from pathlib import Path

from .identity import APP_NAME, LEGACY_NAMES, local_data_base


def migrate_legacy_data(base: Path | None = None) -> dict:
    root = (base if base is not None else local_data_base()).resolve()
    target = root / APP_NAME
    report = {
        "destination": str(target),
        "copied_files": 0,
        "copied_bytes": 0,
        "sources": [],
    }
    for name in LEGACY_NAMES:
        source = root / name
        if not source.is_dir():
            continue
        report["sources"].append(str(source))
        for directory, folders, filenames in os.walk(source, followlinks=False):
            current = Path(directory)
            folders[:] = [
                folder for folder in folders if not _is_link(current / folder)
            ]
            for filename in filenames:
                origin = current / filename
                if _is_link(origin):
                    continue
                destination = target / origin.relative_to(source)
                if destination.exists():
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origin, destination)
                report["copied_files"] += 1
                report["copied_bytes"] += origin.stat().st_size
    return report


def _is_link(path: Path) -> bool:
    attributes = getattr(path.lstat(), "st_file_attributes", 0)
    return path.is_symlink() or bool(
        attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    )
