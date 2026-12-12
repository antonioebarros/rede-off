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
    app.setWindowIcon(QIcon.fromTheme("accessories-dictionary"))
    here = Path(__file__).resolve().parent
    theme = here / "calma-grafite.qss"
    if not theme.is_file():
        theme = here.parents[1] / "desktop/calma-grafite.qss"
    app.setStyleSheet(theme.read_text(encoding="utf-8") + """
QLabel#mensagem { color: #b5bec5; padding: 1px 3px; }
QSpinBox { background: #191b1c; border: 1px solid #45484a; padding: 5px; }
""")
    window = MainWindow()
    window.show()
    args = sys.argv[1:]
    if args:
        window.open_local_file(args[0])
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
