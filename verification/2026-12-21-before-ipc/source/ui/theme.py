from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication

from utils.config import get_config, resource_path

_density = None


def set_density(width: int, height: int) -> float:
    global _density
    setting = get_config()["appearance"]["hardware"]
    _density = min(
        1.0, width / setting["reference_width"], height / setting["reference_height"]
    )
    return _density


def colors() -> dict[str, str]:
    return get_config()["appearance"]["palette"]


def metrics() -> dict:
    source = get_config()["appearance"]["metrics"]
    setting = get_config()["appearance"]["hardware"]
    scale = (
        _density
        if _density is not None
        else min(
            1.0,
            source["width"] / setting["reference_width"],
            source["height"] / setting["reference_height"],
        )
    )
    result = dict(source)
    for key in setting["scaled_metrics"]:
        result[key] = max(1, round(source[key] * scale))
    result["font_size"] = max(setting["minimum_font_pt"], result["font_size"])
    return result


def color(name: str) -> QColor:
    return QColor(colors()[name])


def accent(deck: str) -> QColor:
    return color("accent_a" if deck == "A" else "accent_b")


def apply_theme(app: QApplication, name: str = "default") -> None:
    from .branding import application_icon

    app.setWindowIcon(application_icon())
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: "background",
        QPalette.ColorRole.WindowText: "text",
        QPalette.ColorRole.Base: "screen",
        QPalette.ColorRole.AlternateBase: "panel",
        QPalette.ColorRole.Text: "text",
        QPalette.ColorRole.Button: "raised",
        QPalette.ColorRole.ButtonText: "text",
        QPalette.ColorRole.ToolTipBase: "panel",
        QPalette.ColorRole.ToolTipText: "text",
        QPalette.ColorRole.Highlight: "line",
        QPalette.ColorRole.HighlightedText: "text",
    }
    for role, name_ in roles.items():
        palette.setColor(role, color(name_))
    app.setStyle("Fusion")
    app.setPalette(palette)
    font = QFont(get_config()["appearance"]["hardware"]["font_family"])
    font.setPointSize(metrics()["font_size"])
    app.setFont(font)
    path = resource_path("themes", f"{name}.qss")
    if path.is_file():
        stylesheet = path.read_text(encoding="utf-8")
        stylesheet = stylesheet.replace(
            "@fx_chevron@",
            resource_path("themes", "assets", "chevron-down.svg").as_posix(),
        )
        for token, value in colors().items():
            stylesheet = stylesheet.replace("@" + token + "@", value)
        for token in (
            "font_family",
            "display_font_family",
            "secondary_font_px",
            "brand_font_px",
            "brand_tracking_px",
            "fx_assignment_font_px",
            "engraving_px",
        ):
            stylesheet = stylesheet.replace(
                "@" + token + "@", str(get_config()["appearance"]["hardware"][token])
            )
        app.setStyleSheet(stylesheet)
