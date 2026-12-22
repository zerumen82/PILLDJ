from PyQt6.QtWidgets import QApplication

from .theme import apply_theme


def load_skin(app: QApplication, name: str = "default") -> None:
    apply_theme(app, name)
