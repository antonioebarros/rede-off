"""Janela principal, ícone de bandeja e ponto de entrada do app."""
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QDir, QTimer, Qt
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu,
    QMessageBox, QPushButton, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from . import tema, textos
from .config import Config
from .lab_client import LabClient
from .telas.aparelhos import TelaAparelhos
from .telas.assistente import TelaAssistente
from .telas.backup import TelaBackup
from .telas.cofres import TelaCofres
from .telas.configuracoes import TelaConfiguracoes
from .telas.diagnostico import TelaDiagnostico
from .telas.inicio import TelaInicio
from .telas.pastas import TelaPastas

INTERVALO_VISIVEL = 5_000      # ms: janela aberta
INTERVALO_ESCONDIDA = 30_000   # ms: só na bandeja


class Janela(QMainWindow):
    def __init__(self, cliente: LabClient, tem_bandeja: bool, config: Config):
        super().__init__()
        self.cliente = cliente
        self.config = config
        self.tem_bandeja = tem_bandeja
        self.pode_fechar = False
        self._avisou_bandeja = False
        self.setWindowTitle("internet_")
        self.setWindowIcon(tema.icone_app())
        self.resize(900, 660)
        self.setMinimumSize(780, 520)

        centro = QWidget()
        col = QVBoxLayout(centro)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)

        cab = QFrame()
        cab.setObjectName("cabecalhoCentral")
        cab_col = QVBoxLayout(cab)
        cab_col.setContentsMargins(24, 14, 24, 10)
        cab_col.setSpacing(10)
        marca = QHBoxLayout()
        logo = QLabel(tema.logo_html(24))
        logo.setFont(tema.fonte_mono(16, True))
        self.pill = QLabel()
        self.pill.hide()
        marca.addWidget(logo)
        marca.addStretch()
        marca.addWidget(self.pill)
        cab_col.addLayout(marca)
        cab_l = QHBoxLayout()
        cab_l.setSpacing(6)
        cab_col.addLayout(cab_l)

        self.pilha = QStackedWidget()
        self.inicio = TelaInicio(cliente)
        self.inicio.atualizar_pedido.connect(self.atualizar)
        self.inicio.abrir_cofres.connect(lambda: self._ir_para(7))
        self.aparelhos = TelaAparelhos(cliente)
        self.diagnostico = TelaDiagnostico(cliente)
        self.backup = TelaBackup(cliente)
        self.assistente = TelaAssistente(cliente)
        self.assistente.abrir_aba.connect(self._ir_para)
        self._sugeriu_assistente = False
        self._ligou_ao_abrir = False
        grupo = QButtonGroup(self)
        telas = [("Serviços", self.inicio), ("Aparelhos", self.aparelhos), ("Diagnóstico", self.diagnostico), ("Backup", self.backup),
                 ("Assistente", self.assistente)]
        for i, (rotulo, tela) in enumerate(telas):
            self.pilha.addWidget(tela)
            b = QPushButton(rotulo)
            b.setObjectName("aba")
            b.setCheckable(True)
            b.setChecked(i == 0)
            grupo.addButton(b, i)
            cab_l.addWidget(b)
        grupo.idClicked.connect(self._mudou_aba)
        self._grupo = grupo

        # Configurações: no canto, junto das abas (índice 5 da pilha)
        self.configuracoes = TelaConfiguracoes(config, tem_bandeja, cliente.lab_path.parent)
        self.pilha.addWidget(self.configuracoes)
        b_conf = QPushButton("⚙ Configurações")
        b_conf.setObjectName("aba")
        b_conf.setCheckable(True)
        grupo.addButton(b_conf, 5)

        # Pastas: índice 6 da pilha (não altera os índices 0..5 usados pelo Assistente)
        self.pastas = TelaPastas(cliente)
        self.pilha.addWidget(self.pastas)
        b_pastas = QPushButton("Pastas")
        b_pastas.setObjectName("aba")
        b_pastas.setCheckable(True)
        grupo.addButton(b_pastas, 6)
        cab_l.addWidget(b_pastas)

        self.cofres = TelaCofres(cliente)
        self.pilha.addWidget(self.cofres)
        b_cofres = QPushButton("Cofres")
        b_cofres.setObjectName("aba")
        b_cofres.setCheckable(True)
        grupo.addButton(b_cofres, 7)
        cab_l.insertWidget(1, b_cofres)

        cab_l.addStretch(1)
        cab_l.addWidget(b_conf)
        col.addWidget(cab)
        col.addWidget(self.pilha, 1)
        self.setCentralWidget(centro)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.atualizar)
        self.timer.start(INTERVALO_VISIVEL)
        cliente.terminou.connect(lambda _r: self.atualizar())
        self.atualizar()

    def _ir_para(self, indice):
        botao = self._grupo.button(indice)
        if botao:
            botao.setChecked(True)
        self._mudou_aba(indice)

    def _ligar_ao_abrir(self, dados):
        """Opção 'Ligar os serviços quando o app abrir': vale uma vez por abertura do app."""
        if self._ligou_ao_abrir:
            return
        self._ligou_ao_abrir = True
        vpn = dados.get("vpn")
        if (self.config.get("ligar_ao_abrir") and dados.get("servicos") and not self.cliente.ocupado
                and not self.inicio.tudo_ligado() and (vpn is None or vpn.get("configurada"))):
            self.inicio.ligar_tudo()

    def _mudou_aba(self, indice):
        self.pilha.setCurrentIndex(indice)
        tela = self.pilha.widget(indice)
        if hasattr(tela, "ao_mostrar"):
            tela.ao_mostrar()

    # ---------- estado ----------
    def atualizar(self):
        self.cliente.status(self._recebeu)

    def _recebeu(self, dados, erro):
        if dados is None:
            self.inicio.mostrar_falha_status(erro)
            self.pill.hide()
            baixo = (erro or "").lower()
            if (not self._sugeriu_assistente
                    and any(k in baixo for k in ("podman-compose", "falta o compose", "não encontrei o podman"))):
                self._sugeriu_assistente = True      # faltam programas: o Assistente instala
                self._ir_para(4)
                if not self.isVisible():
                    self.mostrar()
            return
        self.inicio.mostrar_status(dados)
        self.aparelhos.mostrar_status(dados)
        self.pastas.atualizar_status(dados)
        self.cofres.atualizar_status(dados)
        vpn = dados.get("vpn")
        if vpn is not None and not vpn.get("configurada") and not self._sugeriu_assistente:
            self._sugeriu_assistente = True      # primeira vez (ou depois de formatar): abre o Assistente
            self._ir_para(4)
            if not self.isVisible():
                self.mostrar()
        self._ligar_ao_abrir(dados)
        p = textos.vpn_pill(dados.get("vpn"))
        if p is None:
            self.pill.hide()
            return
        chave, texto = p
        cor = {"ligada": tema.VERDE, "desligada": tema.AMARELO, "nada": tema.CINZA}[chave]
        self.pill.setText(f"<span style='color:{cor}'>●</span>&nbsp; {texto}")
        self.pill.setStyleSheet(
            f"border: 1px solid {tema.BORDA}; border-radius: 12px; padding: 4px 12px; color: {tema.MUDO};")
        self.pill.show()

    # ---------- mostrar / esconder ----------
    def mostrar(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.atualizar()

    def showEvent(self, e):
        self.timer.setInterval(INTERVALO_VISIVEL)
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.setInterval(INTERVALO_ESCONDIDA)
        super().hideEvent(e)

    def closeEvent(self, e):
        if self.tem_bandeja and not self.pode_fechar and not self.config.get("fechar_para_bandeja"):
            e.ignore()
            self.sair()          # a pessoa pediu para encerrar ao fechar a janela
            return
        if self.tem_bandeja and not self.pode_fechar:
            e.ignore()
            self.hide()
            if not self._avisou_bandeja:
                self._avisou_bandeja = True
                self.aviso_bandeja()
            return
        e.accept()

    def aviso_bandeja(self):
        pass  # preenchido por quem cria a bandeja

    def sair(self):
        if self.cliente.ocupado:
            r = QMessageBox.question(
                self, "Sair agora?",
                "Ainda estou ligando ou desligando algo. Se sair agora, isso pode ficar pela metade.\n\nSair mesmo assim?")
            if r != QMessageBox.StandardButton.Yes:
                return
        self.pode_fechar = True
        QApplication.quit()


def _bandeja(app, janela: Janela):
    tray = QSystemTrayIcon(tema.icone_app(), app)
    tray.setToolTip("internet_")
    menu = QMenu()
    menu.addAction("Abrir a janela", janela.mostrar)
    menu.addSeparator()
    menu.addAction("Ligar tudo", janela.inicio.ligar_tudo)
    menu.addAction("Desligar tudo", janela.inicio.desligar_tudo)
    menu.addSeparator()
    menu.addAction("Sair", janela.sair)
    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda motivo: janela.mostrar() if motivo == QSystemTrayIcon.ActivationReason.Trigger else None)
    janela.aviso_bandeja = lambda: tray.showMessage(
        "internet_", "Continuo aqui na bandeja. Para sair de vez, use o menu do ícone.",
        QSystemTrayIcon.MessageIcon.Information, 4000)
    tray.show()
    return tray


def preparar_app(app: QApplication):
    app.setApplicationName("internet-off")
    app.setDesktopFileName("internet-off")   # liga a janela ao atalho do menu (ícone certo no Wayland)
    app.setStyleSheet(tema.QSS)
    app.setWindowIcon(tema.icone_app())


def rodar(app: QApplication, pasta_lab) -> int:
    """pasta_lab: a pasta que contém o arquivo `lab`."""
    lab = Path(pasta_lab) / "lab"

    trava = QLockFile(QDir.temp().filePath("internet-off.lock"))
    trava.setStaleLockTime(0)
    if not trava.tryLock(200):
        QMessageBox.information(
            None, "internet_",
            "O internet_ já está aberto. Procure o ícone dele na bandeja do sistema.")
        return 0

    cliente = LabClient(lab)
    if not cliente.lab_existe():
        QMessageBox.warning(None, "internet_", textos.sem_lab(str(lab)))
        return 1

    tem_bandeja = QSystemTrayIcon.isSystemTrayAvailable()
    app.setQuitOnLastWindowClosed(not tem_bandeja)
    config = Config()
    janela = Janela(cliente, tem_bandeja, config)
    tray = _bandeja(app, janela) if tem_bandeja else None   # noqa: F841 (precisa continuar vivo)
    if tem_bandeja and config.get("iniciar_minimizado"):
        janela.timer.setInterval(INTERVALO_ESCONDIDA)       # só na bandeja: confere com menos pressa
    else:
        janela.show()
    return app.exec()


def main():
    """Uso direto (sem o atalho): python -m internet_off"""
    app = QApplication(sys.argv)
    preparar_app(app)
    pasta_lab = Path(__file__).resolve().parents[2]   # lab/gui/internet_off/app.py -> lab/
    sys.exit(rodar(app, pasta_lab))
