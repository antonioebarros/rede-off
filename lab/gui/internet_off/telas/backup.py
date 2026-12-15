"""Guarda e restaura as chaves da VPN e os dados dos apps."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .. import dialogos, tema, textos


class CartaoBackup(QFrame):
    def __init__(self, tela, b, mais_novo):
        super().__init__()
        self.setObjectName("cartao")
        quando = QLabel(textos.quando_humano(b["quando"]) + ("   · mais recente" if mais_novo else ""))
        quando.setFont(tema.fonte_mono(14, True))
        detalhe = "Backup criptografado" if b.get("criptografado") else textos.lista_nomes(b["aparelhos"])
        quem = QLabel(detalhe if b["valido"] else "Arquivo ilegível")
        quem.setWordWrap(True)
        quem.setStyleSheet(f"color: {tema.MUDO};")
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(quando)
        col.addWidget(quem)
        self.btn = QPushButton("Restaurar")
        self.btn.setEnabled(b["valido"])
        self.btn.clicked.connect(lambda: tela.restaurar(b))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addLayout(col, 1)
        lay.addWidget(self.btn, 0, Qt.AlignmentFlag.AlignVCenter)


class TelaBackup(QWidget):
    def __init__(self, cliente):
        super().__init__()
        self.cliente = cliente
        self.dados = None
        self.ocupado = False
        self._ativando = False
        self.cartoes = []

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(24, 12, 12, 12)
        raiz.setSpacing(12)
        raiz.addWidget(tema.titulo("Backup"))

        topo = QHBoxLayout()
        self.estado = QLabel("Lendo…")
        self.estado.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.btn_fazer = QPushButton("Fazer backup agora")
        self.btn_fazer.setObjectName("primario")
        self.btn_fazer.clicked.connect(self.fazer)
        topo.addWidget(self.estado, 1)
        topo.addWidget(self.btn_fazer)
        raiz.addLayout(topo)

        self.explica = QLabel(textos.BACKUP_EXPLICA)
        self.explica.setWordWrap(True)
        self.explica.setStyleSheet(f"color: {tema.MUDO};")
        raiz.addWidget(self.explica)

        self.aviso = QFrame()
        self.aviso.setObjectName("aviso")
        av = QVBoxLayout(self.aviso)
        av.setContentsMargins(16, 12, 16, 12)
        self.aviso_titulo = QLabel()
        self.aviso_titulo.setStyleSheet(f"color: {tema.VERMELHO}; font-weight: 600;")
        self.aviso_texto = QLabel()
        self.aviso_texto.setWordWrap(True)
        self.aviso_texto.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.btn_ativar = QPushButton("Ativar a VPN agora")
        self.btn_ativar.clicked.connect(self._ativar)
        av.addWidget(self.aviso_titulo)
        av.addWidget(self.aviso_texto)
        av.addWidget(self.btn_ativar, 0, Qt.AlignmentFlag.AlignLeft)
        self.aviso.hide()
        raiz.addWidget(self.aviso)

        self.msg = QLabel()
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet(f"color: {tema.MUDO};")
        raiz.addWidget(self.msg)

        self.corpo = QWidget()
        self.col = QVBoxLayout(self.corpo)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(10)
        self.col.addStretch(1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(self.corpo)
        raiz.addWidget(rolagem, 1)

        self.btn_pasta = QPushButton("Abrir a pasta dos backups")
        self.btn_pasta.setObjectName("link")
        self.btn_pasta.clicked.connect(self._abrir_pasta)
        self.btn_apps = QPushButton("Dados dos apps")
        apps = QMenu(self.btn_apps)
        apps.addAction("Guardar playlists da Rádio Pirata", lambda: self._backup_app("pirata"))
        apps.addAction("Guardar progresso do Tubee", lambda: self._backup_app("tubee"))
        apps.addSeparator()
        apps.addAction("Verificar um backup…", lambda: self._abrir_backup_app(restaurar=False))
        apps.addAction("Restaurar um backup…", lambda: self._abrir_backup_app(restaurar=True))
        self.btn_apps.setMenu(apps)
        rodape = QHBoxLayout()
        rodape.addWidget(self.btn_pasta)
        rodape.addStretch()
        rodape.addWidget(self.btn_apps)
        raiz.addLayout(rodape)
        self.resultado_apps = QLabel()
        self.resultado_apps.setTextFormat(Qt.TextFormat.PlainText)
        self.resultado_apps.setWordWrap(True)
        self.resultado_apps.hide()
        raiz.addWidget(self.resultado_apps)

        cliente.ocupado_mudou.connect(self._ocupado_mudou)
        cliente.terminou.connect(self._terminou)

    # ---------- ler ----------
    def ao_mostrar(self):
        self.refrescar()

    def refrescar(self):
        def chegou(dados, erro):
            if dados is None:
                self._erro("Não consegui ler os backups", erro)
                return
            self.dados = dados
            self._redesenhar()
        self.cliente.consultar(["backup", "--listar", "--json"], "ler os backups", chegou)

    # ---------- ações ----------
    def fazer(self):
        self.aviso.hide()
        self.cliente.executar(["backup", "--json"], "fazer o backup", silencioso=True)

    def restaurar(self, b):
        d = self.dados or {}
        existe = bool(d.get("vpn_existe"))
        if not dialogos.confirmar(self, "Restaurar backup",
                                  textos.restaurar_explicacao(b, d.get("aparelhos_atuais", []), existe),
                                  sim="Restaurar", nao="Cancelar"):
            return
        self.aviso.hide()
        args = ["restore", b["caminho"], "--json"] + (["--forcar"] if existe else [])
        self.cliente.executar(args, "restaurar o backup", silencioso=True)

    def _ativar(self):
        if dialogos.confirmar(self, "Ativar a VPN", textos.ATIVAR_RESTAURADA):
            self.aviso.hide()
            self._ativando = True
            self.cliente.executar(["vpn", "apply"], "ativar a VPN restaurada")
        else:
            self._pendente()

    def _abrir_pasta(self):
        pasta = (self.dados or {}).get("pasta")
        if pasta:
            QDesktopServices.openUrl(QUrl.fromLocalFile(pasta))

    def _backup_app(self, app):
        self.aviso.hide()
        self.resultado_apps.hide()
        self.cliente.executar(["backup", "--dados", app], "guardar dados do app", silencioso=True)

    def _abrir_backup_app(self, restaurar):
        pasta = (self.dados or {}).get("pasta", "")
        arquivo, _ = QFileDialog.getOpenFileName(self, "Backup de dados de app", pasta, "Backup criptografado (dados-*.gpg)")
        if not arquivo:
            return
        if restaurar and not dialogos.confirmar(
            self, "Restaurar dados do app",
            "O backup vai substituir as playlists ou o progresso do app correspondente.",
            sim="Restaurar", nao="Cancelar",
        ):
            return
        self.aviso.hide()
        self.resultado_apps.hide()
        args = ["restore", "--dados", arquivo] + (["--forcar"] if restaurar else [])
        self.cliente.executar(args, "restaurar dados do app" if restaurar else "verificar backup do app", silencioso=True)

    # ---------- resultado ----------
    def _terminou(self, r):
        if not r.args:
            return
        cmd = r.args[0]
        if cmd in ("backup", "restore") and r.args[1:2] == ["--dados"]:
            if r.ok:
                self.resultado_apps.setText(r.saida.strip())
                self.resultado_apps.show()
            else:
                self._falhou(r)
            return
        if cmd == "backup" and "--listar" not in r.args:
            if r.ok:
                self.refrescar()
            else:
                self._falhou(r)
        elif cmd == "restore":
            if r.ok:
                self.refrescar()
                self._ativar()
            else:
                self._falhou(r)
        elif cmd == "vpn" and r.args[1:2] == ["apply"] and self._ativando:
            self._ativando = False
            if r.ok:
                self.aviso.hide()
                self.refrescar()
            else:
                self._falhou(r)
                self._pendente(manter_erro=True)

    def _falhou(self, r):
        titulo, fazer = textos.explicar_erro(r.rotulo or "fazer isso", r.erro or r.saida)
        disse = textos.limpar(r.erro).splitlines()
        self._erro(titulo, (f"“{disse[-1]}”\n\n" if disse else "") + fazer)

    def _pendente(self, manter_erro=False):
        if not manter_erro:
            self.aviso_titulo.setText("Falta ativar a VPN")
            self.aviso_texto.setText(textos.RESTAURADA_FALTA_ATIVAR)
        self.btn_ativar.show()
        self.aviso.show()

    def _erro(self, titulo, texto):
        self.aviso_titulo.setText(titulo)
        self.aviso_texto.setText(textos.limpar(texto) or "O lab não respondeu.")
        self.btn_ativar.hide()
        self.aviso.show()

    # ---------- desenho ----------
    def _ocupado_mudou(self, ocupado):
        self.ocupado = ocupado
        self.btn_apps.setEnabled(not ocupado)
        self._redesenhar()

    def _redesenhar(self):
        for c in self.cartoes:
            self.col.removeWidget(c)
            c.deleteLater()
        self.cartoes = []
        d = self.dados
        if d is None:
            return
        backups = d.get("backups", [])
        existe = bool(d.get("vpn_existe"))
        em_dia = d.get("em_dia")

        if not existe:
            self.estado.setText(f"<span style='color:{tema.CINZA}'>●</span>&nbsp; Sem VPN neste computador")
        elif not backups:
            self.estado.setText(f"<span style='color:{tema.AMARELO}'>●</span>&nbsp; Ainda sem backup")
        elif em_dia:
            self.estado.setText(f"<span style='color:{tema.ACENTO}'>●</span>&nbsp; Backup em dia")
        else:
            self.estado.setText(f"<span style='color:{tema.AMARELO}'>●</span>&nbsp; Os aparelhos mudaram depois do último backup")

        self.btn_fazer.setEnabled(existe and not self.ocupado)
        if not existe:
            self.msg.setText(textos.BACKUP_SEM_VPN)
        elif not backups:
            self.msg.setText("Nenhum backup ainda. Clique em “Fazer backup agora”.")
        else:
            self.msg.setText("Backups guardados:")
        self.msg.show()

        for i, b in enumerate(backups):
            c = CartaoBackup(self, b, i == 0)
            c.btn.setEnabled(b["valido"] and not self.ocupado)
            self.cartoes.append(c)
            self.col.insertWidget(i, c)
