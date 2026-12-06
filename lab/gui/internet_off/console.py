"""Janela para rodar o `lab setup` de um serviço: mostra as perguntas e deixa responder.

Os scripts de configuração são dos próprios serviços e perguntam coisas no terminal. Aqui eles
rodam dentro de um terminal "de mentira" (pty, pelo comando `script`, que existe em qualquer
Linux), então funcionam como sempre; a janela só mostra o texto e envia as suas respostas.
Se algo não funcionar assim, há o botão "Abrir no terminal".
"""
import os
import re
import shlex
import shutil
import subprocess
import sys

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QPushButton, QVBoxLayout,
)

from . import tema

_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][A-Za-z0-9]|\x1b[=>]")

TERMINAIS = [
    ("konsole", ["-e"]), ("gnome-terminal", ["--"]), ("kgx", ["-e"]), ("ptyxis", ["--"]),
    ("xfce4-terminal", ["-x"]), ("alacritty", ["-e"]), ("kitty", []), ("xterm", ["-e"]),
]


def limpar_saida(texto: str) -> str:
    """Tira os códigos de cor/cursor e os retornos de carro do texto de um terminal."""
    texto = _ANSI.sub("", texto)
    return texto.replace("\r\n", "\n").replace("\r", "")


def comando_lab(lab_path, args):
    return [sys.executable, str(lab_path), *args]


def comando_setup(lab_path, sid):
    return comando_lab(lab_path, ["setup", sid])


def abrir_no_terminal(comando, pasta, env=None) -> bool:
    """Abre o comando num programa de terminal que exista no sistema. False se não achou nenhum."""
    cmd = shlex.join(comando) + "; echo; read -r -p 'Terminou. Aperte Enter para fechar. '"
    for nome, pre in TERMINAIS:
        caminho = shutil.which(nome)
        if caminho:
            try:
                subprocess.Popen([caminho, *pre, "bash", "-c", cmd], cwd=pasta, env=env,
                                 start_new_session=True)
                return True
            except OSError:
                continue
    return False


class JanelaConfigurar(QDialog):
    def __init__(self, cliente, sid, nome, parent=None, args=None, titulo=None, intro=None, entrada=True):
        """args: o comando do lab a rodar (padrão: o setup do serviço). entrada=False esconde o campo
        de resposta (para ações que não perguntam nada, como ver registros e atualizar)."""
        super().__init__(parent)
        self.cliente, self.sid, self.nome = cliente, sid, nome
        self.args = list(args) if args else ["setup", sid]
        self.entrada = entrada
        self.setWindowTitle(titulo or f"Configurar {nome}")
        self.resize(680, 540)
        self._rodando = False
        self._com_pty = bool(shutil.which("script"))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)
        intro = QLabel(intro or (
            f"Este é o assistente de configuração do próprio {nome}. Quando ele fizer uma pergunta, "
            "escreva a resposta embaixo e aperte Enter. Para aceitar a sugestão entre colchetes, aperte Enter sem escrever nada."))
        intro.setWordWrap(True)
        intro.setStyleSheet(f"color: {tema.MUDO};")
        lay.addWidget(intro)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(tema.fonte_mono(13))
        lay.addWidget(self.log, 1)

        linha = QHBoxLayout()
        self.campo = QLineEdit()
        self.campo.setPlaceholderText("Sua resposta…")
        self.campo.returnPressed.connect(self._enviar)
        self.enviar = QPushButton("Enviar")
        self.enviar.clicked.connect(self._enviar)
        linha.addWidget(self.campo, 1)
        linha.addWidget(self.enviar)
        lay.addLayout(linha)

        self.senha = QCheckBox("É uma senha (não mostrar o que escrevo)")
        self.senha.toggled.connect(
            lambda on: self.campo.setEchoMode(QLineEdit.EchoMode.Password if on else QLineEdit.EchoMode.Normal))
        lay.addWidget(self.senha)
        if not entrada:
            for w in (self.campo, self.enviar, self.senha):
                w.hide()

        self.resultado = QLabel()
        self.resultado.setWordWrap(True)
        self.resultado.hide()
        lay.addWidget(self.resultado)

        rodape = QHBoxLayout()
        self.btn_terminal = QPushButton("Abrir no terminal")
        self.btn_terminal.setObjectName("link")
        self.btn_terminal.setToolTip("Se algo aqui não funcionar direito, rode a mesma configuração num terminal.")
        self.btn_terminal.clicked.connect(self._no_terminal)
        self.btn_de_novo = QPushButton("Rodar de novo")
        self.btn_de_novo.clicked.connect(self._de_novo)
        self.btn_de_novo.hide()
        self.btn_parar = QPushButton("Parar")
        self.btn_parar.clicked.connect(self._parar)
        self.btn_fechar = QPushButton("Fechar")
        self.btn_fechar.setObjectName("primario")
        self.btn_fechar.clicked.connect(self.reject)
        rodape.addWidget(self.btn_terminal)
        rodape.addStretch(1)
        rodape.addWidget(self.btn_de_novo)
        rodape.addWidget(self.btn_parar)
        rodape.addWidget(self.btn_fechar)
        lay.addLayout(rodape)

        self._iniciar()

    # ---------- processo ----------
    def _iniciar(self):
        penv = QProcessEnvironment(self.cliente.env)     # cópia: o TERM=dumb vale só aqui
        penv.insert("TERM", "dumb")
        self.proc = QProcess(self)
        self.proc.setProcessEnvironment(penv)
        self.proc.setWorkingDirectory(str(self.cliente.lab_path.parent))
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._saida)
        self.proc.finished.connect(self._terminou)
        self.proc.errorOccurred.connect(self._erro)
        cmd = comando_lab(self.cliente.lab_path, self.args)
        if self._com_pty:
            self.proc.setProgram("script")
            self.proc.setArguments(["-qefc", shlex.join(cmd), "/dev/null"])
        else:
            self.proc.setProgram(cmd[0])
            self.proc.setArguments(cmd[1:])
        self._rodando = True
        self.proc.start()
        self.campo.setFocus()

    def _anexar(self, texto):
        if not texto:
            return
        c = self.log.textCursor()
        c.movePosition(QTextCursor.MoveOperation.End)
        c.insertText(texto)
        self.log.setTextCursor(c)
        self.log.ensureCursorVisible()

    def _saida(self):
        self._anexar(limpar_saida(bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")))

    def _enviar(self):
        if not self._rodando:
            return
        texto = self.campo.text()
        self.proc.write((texto + "\n").encode("utf-8"))
        if not self._com_pty and not self.senha.isChecked():
            self._anexar(texto + "\n")          # sem pty ninguém repete o que você escreveu
        self.campo.clear()
        self.senha.setChecked(False)

    def _terminou(self, codigo, _status):
        self._saida()
        self._rodando = False
        self.campo.setEnabled(False)
        self.enviar.setEnabled(False)
        self.senha.setEnabled(False)
        self.btn_parar.setEnabled(False)
        self.btn_de_novo.show()
        self.resultado.show()
        if codigo == 0:
            self.resultado.setStyleSheet(f"color: {tema.ACENTO}; font-weight: 600;")
            self.resultado.setText("Pronto! Terminou.")
        else:
            self.resultado.setStyleSheet(f"color: {tema.AMARELO}; font-weight: 600;")
            self.resultado.setText(
                f"Terminou com um aviso (código {codigo}). Leia o texto acima: "
                "ele costuma explicar o motivo. Você pode usar “Rodar de novo”.")

    def _erro(self, erro):
        if erro == QProcess.ProcessError.FailedToStart:
            self._rodando = False
            self.campo.setEnabled(False)
            self.enviar.setEnabled(False)
            self.btn_parar.setEnabled(False)
            self.resultado.show()
            self.resultado.setStyleSheet(f"color: {tema.VERMELHO}; font-weight: 600;")
            self.resultado.setText("Não consegui iniciar (o HD está aberto?). "
                                   "Tente 'Abrir no terminal'.")

    def _de_novo(self):
        if self._rodando:
            return
        self.log.clear()
        self.resultado.hide()
        self.btn_de_novo.hide()
        self.btn_parar.setEnabled(True)
        if self.entrada:
            self.campo.setEnabled(True)
            self.enviar.setEnabled(True)
            self.senha.setEnabled(True)
        self._iniciar()

    def _parar(self):
        if self._rodando:
            self.proc.terminate()
            self._anexar("\n[Interrompido por você]\n")

    def _no_terminal(self):
        if self._rodando:
            QMessageBox.information(self, "Configurar",
                                    "Pare esta execução antes (botão Parar), para não rodar duas ao mesmo tempo.")
            return
        env = dict(kv.split("=", 1) for kv in self.cliente.env.toStringList() if "=" in kv)
        if not abrir_no_terminal(comando_lab(self.cliente.lab_path, self.args),
                                 str(self.cliente.lab_path.parent), env):
            QMessageBox.information(
                self, "Abrir no terminal",
                "Não achei um programa de terminal neste computador. Abra o seu (ex.: Konsole) e rode:\n\n"
                f"cd {self.cliente.lab_path.parent}\n./lab {' '.join(self.args)}")

    def reject(self):
        if self._rodando:
            r = QMessageBox.question(
                self, "Parar?",
                "Ainda está rodando. Se fechar agora, será interrompido e pode ficar pela metade.\n\nFechar mesmo assim?")
            if r != QMessageBox.StandardButton.Yes:
                return
            self.proc.kill()
            self.proc.waitForFinished(2000)
        super().reject()
