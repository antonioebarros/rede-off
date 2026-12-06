"""Desenha um QR code na janela (sem salvar nada em arquivo)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget


class QrWidget(QWidget):
    BORDA = 4   # módulos de margem branca (o QR precisa dela para ser lido)

    def __init__(self, texto: str, lado_max: int = 360):
        super().__init__()
        import segno   # só aqui: se faltar, quem chama mostra um aviso
        qr = segno.make(texto, error="m")
        self.matriz = [list(linha) for linha in qr.matrix]
        total = len(self.matriz) + 2 * self.BORDA
        self.mod = max(3, lado_max // total)      # lado de cada quadradinho, em pixels inteiros
        lado = self.mod * total
        self.setFixedSize(lado, lado)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#ffffff"))
        preto = QColor("#000000")
        for y, linha in enumerate(self.matriz):
            for x, v in enumerate(linha):
                if v:
                    p.fillRect((x + self.BORDA) * self.mod, (y + self.BORDA) * self.mod,
                               self.mod, self.mod, preto)
        p.end()
