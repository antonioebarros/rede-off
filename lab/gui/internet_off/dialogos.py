"""Janelinhas de pergunta e de QR code."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
)

from . import tema, textos


def confirmar(parent, titulo, texto, sim="Continuar", nao="Agora não") -> bool:
    caixa = QMessageBox(parent)
    caixa.setWindowTitle(titulo)
    caixa.setText(texto)
    caixa.setIcon(QMessageBox.Icon.Question)
    b_sim = caixa.addButton(sim, QMessageBox.ButtonRole.AcceptRole)
    caixa.addButton(nao, QMessageBox.ButtonRole.RejectRole)
    caixa.exec()
    return caixa.clickedButton() is b_sim


def pedir_nome(parent, existentes):
    """Pergunta o nome do aparelho. Devolve o nome pronto, ou None se a pessoa cancelou."""
    d = QDialog(parent)
    d.setWindowTitle("Adicionar aparelho")
    d.setMinimumWidth(420)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(22, 20, 22, 20)
    lay.setSpacing(10)
    lay.addWidget(QLabel("Como você quer chamar este aparelho?"))
    campo = QLineEdit()
    campo.setPlaceholderText("celular")
    lay.addWidget(campo)
    dica = QLabel("Ex.: celular, notebook, tablet-da-sala")
    dica.setStyleSheet(f"color: {tema.MUDO}; font-size: 12px;")
    lay.addWidget(dica)
    erro = QLabel()
    erro.setStyleSheet(f"color: {tema.VERMELHO};")
    erro.setWordWrap(True)
    lay.addWidget(erro)
    botoes = QHBoxLayout()
    botoes.addStretch(1)
    cancelar = QPushButton("Cancelar")
    criar = QPushButton("Criar")
    criar.setObjectName("primario")
    botoes.addWidget(cancelar)
    botoes.addWidget(criar)
    lay.addLayout(botoes)

    resultado = {}

    def tentar():
        nome = textos.normalizar_nome(campo.text())
        msg = textos.validar_nome(nome, set(existentes))
        if msg:
            erro.setText(msg)
            return
        resultado["nome"] = nome
        d.accept()

    cancelar.clicked.connect(d.reject)
    criar.clicked.connect(tentar)
    campo.returnPressed.connect(tentar)
    d.exec()
    return resultado.get("nome")


def mostrar_qr(parent, nome, conf):
    d = QDialog(parent)
    d.setWindowTitle(f"Ler no celular: {nome}")
    lay = QVBoxLayout(d)
    lay.setContentsMargins(24, 20, 24, 20)
    lay.setSpacing(12)
    titulo = QLabel(f"Aparelho: <b>{nome}</b>")
    lay.addWidget(titulo)
    try:
        from .qr import QrWidget
        lay.addWidget(QrWidget(conf), 0, Qt.AlignmentFlag.AlignHCenter)
    except ImportError:
        lay.addWidget(QLabel("Não consegui desenhar o QR code (falta o pacote 'segno'). "
                             "Rode de novo o instalar-gui.sh."))
    aviso = QLabel(textos.QR_AVISO)
    aviso.setWordWrap(True)
    aviso.setMaximumWidth(420)
    aviso.setStyleSheet(f"color: {tema.MUDO};")
    lay.addWidget(aviso)
    pronto = QPushButton("Pronto, já li")
    pronto.setObjectName("primario")
    pronto.clicked.connect(d.accept)
    lay.addWidget(pronto)
    d.exec()
