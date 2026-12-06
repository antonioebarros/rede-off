"""Porta de entrada do atalho do menu. Mora em ~/.local/share/internet-off/ (no disco do
computador, não no HD) para funcionar mesmo com o HD criptografado fechado.

Se o HD estiver fechado, mostra uma janela simples pedindo para abri-lo e fica esperando.
Quando o HD aparece, abre o app de verdade.
"""
import json
import sys
from pathlib import Path

CONFIG = Path.home() / ".config" / "internet-off" / "config.json"


def pasta_lab():
    try:
        return Path(json.loads(CONFIG.read_text(encoding="utf-8"))["pasta_lab"])
    except (OSError, ValueError, KeyError):
        return None


def pronto(pasta):
    return bool(pasta) and (pasta / "lab").is_file() and (pasta / "gui" / "internet_off").is_dir()


def main():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget

    app = QApplication(sys.argv)
    pasta = pasta_lab()

    if not pronto(pasta):
        w = QWidget()
        w.setWindowTitle("internet_")
        w.setStyleSheet("background:#0f1113; color:#e8e9eb; font-size:14px;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 24, 28, 24)
        titulo = QLabel("internet<span style='color:#56d28b'>_</span>")
        titulo.setStyleSheet("font-size:24px; font-weight:600; font-family:monospace;")
        msg = QLabel(
            "Não encontrei os seus arquivos.\n\n"
            "Se o seu HD é criptografado, abra-o agora (digite a senha dele).\n"
            "Quando ele abrir, esta janela continua sozinha."
            + (f"\n\nProcurando em:\n{pasta}" if pasta else
               "\n\nO caminho do lab ainda não foi guardado: rode o instalar-gui.sh de dentro da pasta lab/gui."))
        msg.setWordWrap(True)
        sair = QPushButton("Fechar")
        sair.clicked.connect(app.quit)
        for x in (titulo, msg, sair):
            lay.addWidget(x)
        w.resize(460, 300)
        w.show()

        def conferir():
            if pronto(pasta_lab()):
                app.quit()          # o HD apareceu: sai desta espera

        timer = QTimer()
        timer.timeout.connect(conferir)
        timer.start(2000)
        app.exec()
        timer.stop()
        w.hide()
        pasta = pasta_lab()
        if not pronto(pasta):       # a pessoa fechou a janela sem o HD abrir
            sys.exit(0)

    abrir(app, pasta)


def abrir(app, pasta):
    sys.path.insert(0, str(pasta / "gui"))
    from internet_off.app import preparar_app, rodar
    preparar_app(app)
    sys.exit(rodar(app, pasta))


main()
