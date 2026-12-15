"""A ÚNICA ponte entre a janela e o `lab`.

Regra do projeto: a janela não tem lógica própria. Tudo que ela faz é rodar um comando
do `lab` e mostrar o resultado. Se um dia a interface mudar, só este arquivo (e as
telas) são trocados; o `lab` continua igual.

- comandos que só leem (status) rodam à parte, a qualquer momento;
- comandos que mudam coisas (up, down...) entram numa FILA, um de cada vez.
"""
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal


_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


@dataclass
class Resultado:
    args: list
    codigo: int          # código de saída (-1 = nem chegou a abrir)
    saida: str
    erro: str
    rotulo: str = ""     # ex.: "ligar tudo" (para as mensagens)

    @property
    def ok(self) -> bool:
        return self.codigo == 0


def _ambiente() -> QProcessEnvironment:
    env = QProcessEnvironment.systemEnvironment()
    env.insert("NO_COLOR", "1")            # o lab não manda cores de terminal
    env.insert("PYTHONUNBUFFERED", "1")    # as linhas chegam na hora, não só no fim
    env.insert("LAB_GUI", "1")             # o lab pode saber que quem chama é a janela
    # Janelas abertas pelo menu nem sempre enxergam o PATH do terminal. O podman-compose
    # instalado pelo Homebrew costuma morar nestas pastas:
    extras = [
        "/home/linuxbrew/.linuxbrew/bin",
        str(Path.home() / ".linuxbrew" / "bin"),
        str(Path.home() / ".local" / "bin"),
        "/usr/local/bin",
    ]
    atual = env.value("PATH", "/usr/bin:/bin").split(":")
    for e in extras:
        if e not in atual and Path(e).is_dir():
            atual.append(e)
    env.insert("PATH", ":".join(atual))
    return env


class _Tarefa:
    """Um comando do lab em andamento."""

    def __init__(self, cliente, args, rotulo, ao_linha=None, ao_fim=None, entrada=None):
        self.args = list(args)
        self.rotulo = rotulo
        self.ao_linha = ao_linha
        self.ao_fim = ao_fim
        self.saida, self.erro = [], []
        self._resto = {"out": "", "err": ""}
        self._acabou = False
        self._entrada = entrada

        p = QProcess(cliente)
        p.setProgram(sys.executable)
        p.setArguments([str(cliente.lab_path)] + self.args)
        p.setWorkingDirectory(str(cliente.lab_path.parent))
        p.setProcessEnvironment(cliente.env)
        if entrada is None:
            p.setStandardInputFile(QProcess.nullDevice())
        else:
            p.started.connect(self._escrever_entrada)
        p.readyReadStandardOutput.connect(lambda: self._ler("out"))
        p.readyReadStandardError.connect(lambda: self._ler("err"))
        p.finished.connect(self._terminou)
        p.errorOccurred.connect(self._deu_erro)
        self.proc = p

    def iniciar(self):
        self.proc.start()

    def _escrever_entrada(self):
        self.proc.write(self._entrada)
        self.proc.closeWriteChannel()
        self._entrada = None

    def _ler(self, canal):
        dados = (self.proc.readAllStandardOutput() if canal == "out"
                 else self.proc.readAllStandardError())
        texto = self._resto[canal] + bytes(dados).decode("utf-8", "replace")
        *linhas, self._resto[canal] = texto.split("\n")
        for ln in linhas:
            ln = _ANSI.sub("", ln.rstrip("\r"))
            (self.saida if canal == "out" else self.erro).append(ln)
            if self.ao_linha:
                self.ao_linha(ln)

    def _fechar(self, codigo):
        if self._acabou:
            return
        self._acabou = True
        self._entrada = None
        for canal in ("out", "err"):          # sobras sem quebra de linha
            self._resto[canal] = _ANSI.sub("", self._resto[canal])
            if self._resto[canal]:
                (self.saida if canal == "out" else self.erro).append(self._resto[canal])
                if self.ao_linha:
                    self.ao_linha(self._resto[canal])
        r = Resultado(self.args, codigo, "\n".join(self.saida), "\n".join(self.erro), self.rotulo)
        if self.ao_fim:
            self.ao_fim(r)
        self.proc.deleteLater()

    def _terminou(self, codigo, _status):
        self._ler("out")
        self._ler("err")
        self._fechar(codigo)

    def _deu_erro(self, erro):
        if erro == QProcess.ProcessError.FailedToStart:
            self.erro.append("Não consegui abrir o programa do lab (o HD está aberto?).")
            self._fechar(-1)


class LabClient(QObject):
    linha = Signal(str)            # cada linha de texto de um comando que muda coisas
    ocupado_mudou = Signal(bool)   # True enquanto há comando rodando/na fila
    terminou = Signal(object)      # Resultado de um comando que mudou coisas

    def __init__(self, lab_path, parent=None):
        super().__init__(parent)
        self.lab_path = Path(lab_path)
        self.env = _ambiente()
        self._fila = []
        self._atual = None
        self._status_rodando = False

    # ---- existência do lab (o HD pode estar fechado) ----
    def lab_existe(self) -> bool:
        return self.lab_path.is_file()

    # ---- só leitura ----
    def consultar(self, args, rotulo, ao_receber):
        """Roda um comando que só lê e devolve JSON. ao_receber(dados_ou_None, texto_de_erro)."""
        def fim(r: Resultado):
            saida = r.saida.strip()
            # Alguns comandos (doctor --json) saem com código 1 quando acham problema, mas
            # o JSON na saída continua valendo: se ele estiver lá, usamos.
            if saida.startswith(("{", "[")):
                try:
                    ao_receber(json.loads(saida), "")
                    return
                except ValueError:
                    pass
            if r.ok:
                ao_receber(None, "O lab devolveu algo que não consegui entender.")
            else:
                ao_receber(None, r.erro or r.saida or "O lab não respondeu.")

        _Tarefa(self, args, rotulo, ao_fim=fim).iniciar()

    def status(self, ao_receber):
        """`lab status --json`, sem empilhar consultas se a anterior ainda não voltou."""
        if self._status_rodando:
            return
        self._status_rodando = True

        def volta(dados, erro):
            self._status_rodando = False
            ao_receber(dados, erro)

        self.consultar(["status", "--json"], "ler o estado", volta)

    # ---- comandos que mudam coisas (em fila) ----
    @property
    def ocupado(self) -> bool:
        return self._atual is not None or bool(self._fila)

    def executar(self, args, rotulo, silencioso=False, *, entrada=None):
        """Põe um comando do lab na fila. O resultado chega em `terminou`.

        silencioso=True: a saída NÃO vai para o "Ver detalhes" (usado quando a saída
        tem segredos, como a chave de um aparelho novo).
        """
        antes = self.ocupado
        self._fila.append((list(args), rotulo, silencioso or entrada is not None, entrada))
        if not antes:
            self.ocupado_mudou.emit(True)
        self._proximo()

    def _proximo(self):
        if self._atual is not None or not self._fila:
            return
        args, rotulo, silencioso, entrada = self._fila.pop(0)
        if not silencioso:
            self.linha.emit(f"$ lab {' '.join(args)}")

        def fim(r: Resultado):
            self._atual = None
            self.terminou.emit(r)
            if self._atual is not None:      # quem recebeu o resultado já pediu outro comando
                return
            if self._fila:
                self._proximo()
            else:
                self.ocupado_mudou.emit(False)

        self._atual = _Tarefa(self, args, rotulo, ao_linha=None if silencioso else self.linha.emit,
                             ao_fim=fim, entrada=entrada)
        self._atual.iniciar()
