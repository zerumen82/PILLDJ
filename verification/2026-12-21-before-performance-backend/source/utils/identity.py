"""Identidad y compatibilidad declaradas en branding.json."""

import json
import os
from pathlib import Path

from .resources import resource_path

_branding = json.loads(resource_path("branding.json").read_text(encoding="utf-8"))
APP_NAME: str = _branding["name"]
APP_VERSION: str = ".".join(map(str, _branding["binary_version"]))
WINDOW_SUBTITLE: str = _branding["window_subtitle"]
LEGACY_NAMES: tuple[str, ...] = tuple(_branding["legacy_names"])
APP_ICON_PATH: Path = resource_path(_branding["icon_svg"])
ICON_SIZES: tuple[int, ...] = tuple(_branding["icon_sizes"])


def configure_windows_identity() -> bool:
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    shell = ctypes.WinDLL("shell32", use_last_error=True)
    setter = shell.SetCurrentProcessExplicitAppUserModelID
    setter.argtypes = [wintypes.LPCWSTR]
    setter.restype = ctypes.c_long
    return setter(APP_NAME) == 0


def environment_value(suffix: str, default=None):
    for name in (APP_NAME, *LEGACY_NAMES):
        key = f"{name}_{suffix}"
        if key in os.environ:
            return os.environ[key]
    return default


def local_data_base() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home()))


def data_directory() -> Path:
    return local_data_base() / APP_NAME
