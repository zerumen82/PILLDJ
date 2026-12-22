"""Recursos de fuente o de PyInstaller, sin depender de la identidad de la app."""

import sys
from pathlib import Path


def resource_path(*parts: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return root.joinpath(*parts)
