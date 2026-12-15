#!/usr/bin/env python3
"""Ponto de entrada do Lêgal Desktop."""
from pathlib import Path
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from main_window import MainWindow


def main():
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Lêgal")
    app.setOrganizationName("Rede Off")
    app.setDesktopFileName("legal-desktop")
    here = Path(__file__).resolve().parent
    icon_file = here / "icone.png"
    if not icon_file.is_file():
        icon_file = here.parent / "icone.png"
    icon = QIcon(str(icon_file))
    app.setWindowIcon(icon if not icon.isNull() else QIcon.fromTheme("accessories-dictionary"))
    window = MainWindow()
    window.show()
    args = sys.argv[1:]
    if args:
        window.open_local_file(args[0])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
