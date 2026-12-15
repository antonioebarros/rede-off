"""Tela Aparelhos: quem pode entrar na sua VPN. Adicionar (com QR code), mostrar o QR, remover."""
import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .. import dialogos, tema, textos


class CartaoAparelho(QFrame):
    def __init__(self, tela, nome, ip):
        super().__init__()
        self.setObjectName("cartao")
        self.nome = nome
        n = QLabel(nome)
        n.setFont(tema.fonte_mono(15, True))
        i = QLabel(ip)
        i.setStyleSheet(f"color: {tema.MUDO}; font-size: 12px;")
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(n)
        col.addWidget(i)
        self.btn_qr = QPushButton("Mostrar QR")
        self.btn_qr.clicked.connect(lambda: tela.mostrar_qr(nome))
        self.btn_rem = QPushButton("Remover")
        self.btn_rem.clicked.connect(lambda: tela.remover(nome))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.addLayout(col, 1)
        lay.addWidget(self.btn_qr)
        lay.addWidget(self.btn_rem)

    def habilitar(self, sim):
        self.btn_qr.setEnabled(sim)
        self.btn_rem.setEnabled(sim)


class TelaAparelhos(QWidget):
    def __init__(self, cliente):
        super().__init__()
        self.cliente = cliente
        self.vpn = None            # bloco "vpn" do status (None = lab antigo)
        self.lista = None          # [{"nome","ip"}] ou None se ainda não li
        self._n_conhecido = None
        self.pendente = False      # mudou a lista mas a VPN do computador não foi atualizada
        self.ocupado = False
        self.cartoes = []

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(24, 12, 12, 12)
        raiz.setSpacing(14)
        raiz.addWidget(tema.titulo("Aparelhos"))

        topo = QHBoxLayout()
        self.estado = QLabel("Lendo…")
        self.estado.setStyleSheet(f"color: {tema.MUDO};")
        self.btn_vpn = QPushButton("Ligar VPN")
        self.btn_vpn.clicked.connect(self._alternar_vpn)
        topo.addWidget(self.estado, 1)
        topo.addWidget(self.btn_vpn)
        raiz.addLayout(topo)

        # aviso (erro ou pendência)
        self.aviso = QFrame()
        self.aviso.setObjectName("aviso")
        av = QVBoxLayout(self.aviso)
        av.setContentsMargins(16, 12, 16, 12)
        self.aviso_titulo = QLabel()
        self.aviso_titulo.setStyleSheet(f"color: {tema.VERMELHO}; font-weight: 600;")
        self.aviso_texto = QLabel()
        self.aviso_texto.setWordWrap(True)
        self.aviso_texto.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.btn_ativar = QPushButton("Atualizar a VPN agora")
        self.btn_ativar.clicked.connect(self._ativar)
        av.addWidget(self.aviso_titulo)
        av.addWidget(self.aviso_texto)
        av.addWidget(self.btn_ativar, 0, Qt.AlignmentFlag.AlignLeft)
        self.aviso.hide()
        raiz.addWidget(self.aviso)

        # mensagem (VPN não criada / lista vazia)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        self.msg.setStyleSheet(f"color: {tema.MUDO};")
        self.msg.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        raiz.addWidget(self.msg)

        # lista
        self.corpo = QWidget()
        self.col = QVBoxLayout(self.corpo)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(10)
        self.col.addStretch(1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(self.corpo)
        raiz.addWidget(rolagem, 1)

        self.btn_novo = QPushButton("Adicionar aparelho")
        self.btn_novo.setObjectName("primario")
        self.btn_novo.clicked.connect(self.adicionar)
        raiz.addWidget(self.btn_novo, 0, Qt.AlignmentFlag.AlignLeft)

        cliente.ocupado_mudou.connect(self._ocupado_mudou)
        cliente.terminou.connect(self._terminou)

    # ---------- estado vindo do status ----------
    def mostrar_status(self, dados):
        self.vpn = dados.get("vpn")
        if self.vpn and self.vpn.get("configurada"):
            n = self.vpn.get("aparelhos", 0)
            if self.lista is None or n != self._n_conhecido:
                self.refrescar()
        else:
            self.lista = None
            self._n_conhecido = None
        self._redesenhar()

    def refrescar(self):
        def chegou(dados, erro):
            if dados is None:
                self._erro("Não consegui ler a lista de aparelhos", erro)
                return
            self.lista = dados.get("aparelhos", [])
            self._n_conhecido = len(self.lista)
            self._redesenhar()
        self.cliente.consultar(["vpn", "list", "--json"], "ler os aparelhos", chegou)

    # ---------- ações ----------
    def adicionar(self):
        nome = dialogos.pedir_nome(self, [a["nome"] for a in (self.lista or [])])
        if nome:
            self._esconder_aviso()
            self.cliente.executar(["vpn", "add", nome, "--json"], f"criar o aparelho {nome}", silencioso=True)

    def mostrar_qr(self, nome):
        def chegou(dados, erro):
            if dados is None:
                self._erro("Não consegui ler o aparelho", erro)
                return
            dialogos.mostrar_qr(self, dados["nome"], dados["conf"])
        self.cliente.consultar(["vpn", "show", nome, "--json"], "mostrar o QR code", chegou)

    def remover(self, nome):
        if dialogos.confirmar(self, "Remover aparelho", textos.remover_explicacao(nome),
                              sim="Remover", nao="Cancelar"):
            self._esconder_aviso()
            self.cliente.executar(["vpn", "remove", nome], f"remover o aparelho {nome}")

    def _ativar(self):
        if dialogos.confirmar(self, "Atualizar a VPN", textos.ATIVAR_EXPLICACAO):
            self._esconder_aviso()
            self.cliente.executar(["vpn", "apply"], "atualizar a VPN neste computador")
        else:
            self._marcar_pendente()

    def _alternar_vpn(self):
        ligada = bool(self.vpn and self.vpn.get("ativa"))
        if ligada:
            if dialogos.confirmar(self, "Desligar a VPN", textos.DESLIGAR_VPN_EXPLICACAO, sim="Desligar"):
                self._esconder_aviso()
                self.cliente.executar(["vpn", "off"], "desligar a VPN")
        else:
            if dialogos.confirmar(self, "Ligar a VPN", textos.LIGAR_VPN_EXPLICACAO):
                self._esconder_aviso()
                self.cliente.executar(["vpn", "on"], "ligar a VPN")

    # ---------- resultado dos comandos ----------
    def _terminou(self, r):
        if r.args and r.args[0] == "restore" and r.ok:
            self.refrescar()      # a lista de aparelhos mudou por causa do backup restaurado
            return
        if not r.args or r.args[0] != "vpn" or len(r.args) < 2:
            return
        sub = r.args[1]
        if not r.ok:
            titulo, fazer = textos.explicar_erro(r.rotulo or "fazer isso", r.erro or r.saida)
            lab_disse = textos.limpar(r.erro).splitlines()
            self._erro(titulo, ((f"“{lab_disse[-1]}”\n\n" if lab_disse else "") + fazer))
            if sub in ("add", "remove", "apply"):
                self.refrescar()
            if sub == "apply":
                self._marcar_pendente()
            return
        if sub == "add":
            try:
                dados = json.loads(r.saida)
            except ValueError:
                self._erro("O aparelho foi criado, mas não consegui ler o QR code", "Use 'Mostrar QR' na lista.")
                self.refrescar()
                return
            self.refrescar()
            dialogos.mostrar_qr(self, dados["nome"], dados["conf"])
            self._ativar()
        elif sub == "remove":
            self.refrescar()
            self._ativar()
        elif sub == "apply":
            self.pendente = False
            self.refrescar()
            self._redesenhar()

    # ---------- desenho ----------
    def _marcar_pendente(self):
        self.pendente = True
        self.aviso_titulo.setText("Falta atualizar a VPN")
        self.aviso_texto.setText(textos.PENDENTE)
        self.btn_ativar.show()
        self.aviso.show()

    def _erro(self, titulo, texto):
        self.aviso_titulo.setText(titulo)
        self.aviso_texto.setText(textos.limpar(texto) or "O lab não respondeu.")
        self.btn_ativar.setVisible(self.pendente)
        self.aviso.show()

    def _esconder_aviso(self):
        self.aviso.hide()

    def _ocupado_mudou(self, ocupado):
        self.ocupado = ocupado
        self._redesenhar()

    def _redesenhar(self):
        for c in self.cartoes:
            self.col.removeWidget(c)
            c.deleteLater()
        self.cartoes = []

        if self.vpn is None:
            self.estado.setText("Estado da VPN indisponível")
            self._so_mensagem(textos.LAB_ANTIGO)
            return
        if not self.vpn.get("configurada"):
            self.estado.setText("<span style='color:%s'>●</span>&nbsp; VPN ainda não criada" % tema.CINZA)
            self._so_mensagem(textos.VPN_NAO_CRIADA)
            return

        ativa = bool(self.vpn.get("ativa"))
        n = len(self.lista) if self.lista is not None else self.vpn.get("aparelhos", 0)
        cor = tema.ACENTO if ativa else tema.AMARELO
        self.estado.setText(
            f"<span style='color:{cor}'>●</span>&nbsp; VPN {'ligada' if ativa else 'desligada'}"
            f" · {n} aparelho{'s' if n != 1 else ''}")
        self.btn_vpn.setText("Desligar VPN" if ativa else "Ligar VPN")
        self.btn_vpn.show()
        self.btn_vpn.setEnabled(not self.ocupado)
        self.btn_novo.show()
        self.btn_novo.setEnabled(not self.ocupado)

        lista = self.lista or []
        self.msg.setVisible(not lista)
        self.msg.setText("Nenhum aparelho ainda. Clique em “Adicionar aparelho” para criar o primeiro (o celular)."
                         if self.lista is not None else "Lendo a lista…")
        for i, a in enumerate(lista):
            c = CartaoAparelho(self, a["nome"], a["ip"])
            c.habilitar(not self.ocupado)
            self.cartoes.append(c)
            self.col.insertWidget(i, c)

    def _so_mensagem(self, texto):
        self.msg.setText(texto)
        self.msg.show()
        self.btn_vpn.hide()
        self.btn_novo.hide()
