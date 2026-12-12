"""Senha dos cofres pela central local."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from .. import tema, textos


_ESTADOS = {
    "definido": "Senha configurada",
    "indefinido": "Sem senha",
    "parado": "Serviço parado",
    "env": "Senha definida pelo .env",
    "erro": "Estado indisponível",
}


class _Senha(QDialog):
    def __init__(self, sid, nome, estado, parent):
        super().__init__(parent)
        self.sid = sid
        self.setWindowTitle(f"{'Alterar' if estado == 'definido' else 'Definir'} senha · {nome}")
        self.setMinimumWidth(460)
        self.senha = None

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        dica = "Use de 4 a 12 números." if sid == "legal" else "Use de 6 a 64 caracteres. Prefira uma senha longa."
        efeito = "As sessões abertas do cofre serão encerradas."
        if sid == "tubee":
            efeito = "O Tubee será reiniciado para encerrar as sessões do cofre. A reprodução em andamento será interrompida."
        aviso = QLabel(f"{dica}\n{efeito}")
        aviso.setWordWrap(True)
        layout.addWidget(aviso)

        self.campo = QLineEdit()
        self.confirmacao = QLineEdit()
        formulario = QFormLayout()
        for campo, rotulo in ((self.campo, "Nova senha"), (self.confirmacao, "Confirmar senha")):
            campo.setEchoMode(QLineEdit.EchoMode.Password)
            campo.setInputMethodHints(Qt.InputMethodHint.ImhSensitiveData | Qt.InputMethodHint.ImhNoPredictiveText)
            formulario.addRow(rotulo, campo)
        layout.addLayout(formulario)

        self.erro = QLabel()
        self.erro.setStyleSheet(f"color: {tema.VERMELHO}")
        self.erro.setWordWrap(True)
        self.erro.hide()
        layout.addWidget(self.erro)

        botoes = QHBoxLayout()
        botoes.addStretch()
        cancelar = QPushButton("Cancelar")
        cancelar.clicked.connect(self.reject)
        salvar = QPushButton("Salvar senha")
        salvar.setObjectName("primario")
        salvar.setDefault(True)
        salvar.clicked.connect(self._confirmar)
        botoes.addWidget(cancelar)
        botoes.addWidget(salvar)
        layout.addLayout(botoes)
        self.campo.setFocus()

    def _confirmar(self):
        senha = self.campo.text()
        if senha != self.confirmacao.text():
            msg = "As senhas não conferem."
        elif self.sid == "legal" and not (4 <= len(senha) <= 12 and senha.isascii() and senha.isdigit()):
            msg = "Use de 4 a 12 números."
        elif self.sid != "legal" and (not 6 <= len(senha) <= 64 or not senha.isprintable() or senha != senha.strip()):
            msg = "Use de 6 a 64 caracteres imprimíveis, sem espaços nas pontas."
        else:
            self.senha = senha.encode("utf-8")
            self.accept()
            return
        self.erro.setText(msg)
        self.erro.show()

    def done(self, resultado):
        self.campo.clear()
        self.confirmacao.clear()
        super().done(resultado)


class TelaCofres(QWidget):
    def __init__(self, cliente):
        super().__init__()
        self.cliente = cliente
        self._estados = []
        self._consultando = False
        self._salvando = None
        self._servicos = None

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(24, 18, 24, 20)
        raiz.setSpacing(12)

        cab = QHBoxLayout()
        titulo = QLabel("Cofres")
        titulo.setObjectName("tituloPainel")
        cab.addWidget(titulo, 1)
        self.atualizar = QPushButton("Atualizar estado")
        self.atualizar.clicked.connect(self.ao_mostrar)
        cab.addWidget(self.atualizar)
        raiz.addLayout(cab)

        dica = QLabel("A senha controla o que aparece nos apps. Os arquivos continuam acessíveis pelo sistema de arquivos.")
        dica.setWordWrap(True)
        dica.setStyleSheet(f"color: {tema.MUDO};")
        raiz.addWidget(dica)

        self.lista = QVBoxLayout()
        self.lista.setSpacing(8)
        raiz.addLayout(self.lista)

        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        raiz.addWidget(self.status)
        self.resultado = QLabel()
        self.resultado.setTextFormat(Qt.TextFormat.PlainText)
        self.resultado.setWordWrap(True)
        raiz.addWidget(self.resultado)
        raiz.addStretch(1)
        cliente.terminou.connect(self._fim)
        cliente.ocupado_mudou.connect(self._habilitar)
        self._botoes = []

    def atualizar_status(self, dados):
        servicos = {s["id"]: s.get("estado") for s in dados.get("servicos", []) if s["id"] in {"tubee", "pirata", "legal"}}
        if servicos != self._servicos:
            self._servicos = servicos
            if self.isVisible():
                self.ao_mostrar()

    def ao_mostrar(self):
        if self._consultando:
            return
        self._consultando = True
        self.status.setText("Consultando o estado dos cofres…")
        self._habilitar()
        self.cliente.consultar(["cofre", "status", "--json"], "consultar cofres", self._receber)

    def _receber(self, dados, erro):
        self._consultando = False
        self._estados = dados if isinstance(dados, list) else []
        mensagem = "" if self._estados else (textos.limpar(erro) or "Nenhum cofre disponível nesta instalação.")
        self.status.setText(mensagem)
        while self.lista.count():
            self.lista.takeAt(0).widget().deleteLater()
        self._botoes.clear()
        for item in self._estados:
            sid, nome, estado = item["id"], item["nome"], item["estado"]
            cartao = QFrame()
            cartao.setObjectName("cartao")
            layout = QHBoxLayout(cartao)
            layout.setContentsMargins(14, 10, 14, 10)
            coluna = QVBoxLayout()
            coluna.setSpacing(3)
            titulo = QLabel(nome)
            titulo.setObjectName("tituloCartao")
            coluna.addWidget(titulo)
            etiqueta = QLabel(_ESTADOS.get(estado, "Estado indisponível"))
            etiqueta.setStyleSheet(f"color: {tema.VERDE if estado == 'definido' else tema.MUDO};")
            coluna.addWidget(etiqueta)
            if estado in {"parado", "env", "erro"}:
                ajuda = {
                    "parado": "Ligue o serviço em Serviços para definir a senha.",
                    "env": "O Tubee usa a variável TUBEE_PIN nesta instalação.",
                    "erro": "Confira se o serviço está atualizado e tente consultar de novo.",
                }
                nota = QLabel(ajuda[estado])
                nota.setWordWrap(True)
                coluna.addWidget(nota)
            layout.addLayout(coluna, 1)
            botao = QPushButton("Alterar senha" if estado == "definido" else "Definir senha")
            botao.setAccessibleName(f"{botao.text()} do {nome}")
            botao.clicked.connect(lambda _=False, sid=sid, nome=nome, estado=estado: self._editar(sid, nome, estado))
            layout.addWidget(botao)
            self._botoes.append((botao, estado))
            self.lista.addWidget(cartao)
        self._habilitar()

    def _habilitar(self, *_):
        ocupado = self._consultando or self.cliente.ocupado or self._salvando is not None
        self.atualizar.setEnabled(not ocupado)
        for botao, estado in self._botoes:
            botao.setEnabled(not ocupado and estado in {"definido", "indefinido"})

    def _editar(self, sid, nome, estado):
        dialogo = _Senha(sid, nome, estado, self)
        aceito = dialogo.exec() == QDialog.DialogCode.Accepted
        entrada = dialogo.senha
        dialogo.senha = None
        dialogo.deleteLater()
        if not aceito:
            return
        self._salvando = ["cofre", "definir", sid, "--stdin"]
        self.resultado.setStyleSheet(f"color: {tema.MUDO};")
        self.resultado.setText("Salvando a senha…")
        self.cliente.executar(self._salvando, "salvar senha do cofre", entrada=entrada)

    def _fim(self, resultado):
        if resultado.args != self._salvando:
            return
        self._salvando = None
        self.resultado.setStyleSheet(f"color: {tema.ACENTO if resultado.ok else tema.VERMELHO};")
        mensagem = resultado.saida if resultado.ok else resultado.erro
        self.resultado.setText(textos.limpar(mensagem) or "Não consegui confirmar a alteração da senha.")
        self.ao_mostrar()
