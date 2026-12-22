"""Exportar el vector de marca a PNG/ICO multirresolución; no compila PILLDJ."""

import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt6.QtCore import QBuffer, QIODevice
from PyQt6.QtWidgets import QApplication

from ui.branding import application_icon
from utils.identity import ICON_SIZES


def main():
    app = QApplication([])
    icon = application_icon()
    identity = json.loads(Path("branding.json").read_text(encoding="utf-8"))
    frames = []
    for side in ICON_SIZES:
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not icon.pixmap(side, side).save(buffer, "PNG"):
            raise RuntimeError(f"No se pudo renderizar icono de {side}px")
        frames.append((side, bytes(buffer.data())))
    offset = 6 + 16 * len(frames)
    entries = []
    for side, png in frames:
        entries.append(struct.pack("<BBBBHHII", side if side < 256 else 0,
                                   side if side < 256 else 0, 0, 0, 1, 32, len(png), offset))
        offset += len(png)
    path = Path(identity["icon_ico"])
    path.write_bytes(struct.pack("<HHH", 0, 1, len(frames)) + b"".join(entries) + b"".join(png for _, png in frames))
    png_path = path.with_suffix(".png")
    icon.pixmap(max(ICON_SIZES), max(ICON_SIZES)).save(str(png_path))
    print(json.dumps({"ico":str(path),"png":str(png_path),"sizes":list(ICON_SIZES)}))
    app.quit()


if __name__ == "__main__":
    main()
