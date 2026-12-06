"""Pedaços de tela usados por mais de uma tela."""
from PySide6.QtWidgets import QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from . import tema


class PainelDetalhes(QWidget):
    """Botão "Ver detalhes" + o texto que o lab mostra enquanto trabalha."""

    def __init__(self, cliente):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.botao = QPushButton("Ver detalhes")
        self.botao.setObjectName("link")
        self.botao.clicked.connect(self.alternar)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(tema.fonte_mono(12))
        self.log.setMaximumBlockCount(2000)
        self.log.setMinimumHeight(130)
        self.log.hide()
        lay.addWidget(self.botao)
        lay.addWidget(self.log)
        cliente.linha.connect(self.log.appendPlainText)

    def alternar(self):
        self.mostrar(not self.log.isVisible())

    def mostrar(self, sim: bool):
        self.log.setVisible(sim)
        self.botao.setText("Esconder detalhes" if sim else "Ver detalhes")
