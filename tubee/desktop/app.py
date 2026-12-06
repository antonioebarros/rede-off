#!/usr/bin/env python3
"""Ponto de entrada do Tubee Player."""
from __future__ import annotations

import locale
import sys
from pathlib import Path

# Obrigatório antes de carregar o libmpv em sistemas pt_BR
locale.setlocale(locale.LC_NUMERIC, "C")

from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from api_client import TubeeClient  # noqa: E402
from main_window import MainWindow  # noqa: E402


def main() -> int:
    app = QApplication(sys.argv)
    # QApplication restaura o locale do sistema; redefinimos para o libmpv
    locale.setlocale(locale.LC_NUMERIC, "C")
    app.setApplicationName("Tubee Player")
    app.setDesktopFileName("tubee-player")
    icon_path = Path(__file__).resolve().parent.parent / "app" / "static" / "img" / "favicon.png"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))

    client = TubeeClient()
    win = MainWindow(client)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
