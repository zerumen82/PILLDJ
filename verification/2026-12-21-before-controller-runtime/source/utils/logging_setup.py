"""Registro local persistente; nunca se llama desde el callback de audio."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import get_config
from .identity import data_directory, environment_value


def configure_logging() -> Path:
    settings = get_config()["logging"]
    base = Path(environment_value("DATA_DIR", data_directory()))
    base.mkdir(parents=True, exist_ok=True)
    path = base / settings["filename"]
    handler = RotatingFileHandler(
        path,
        maxBytes=settings["max_bytes"],
        backupCount=settings["backup_count"],
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    return path
