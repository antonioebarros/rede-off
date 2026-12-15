"""Tela Diagnóstico: o que está certo, o que não está e um botão para consertar."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .. import dialogos, tema, textos
from ..widgets import PainelDetalhes

SIMBOLO = {"ok": ("✔", tema.ACENTO), "aviso": ("!", tema.AMARELO),
           "erro": ("✘", tema.VERMELHO), "info": ("·", tema.MUDO)}
ORDEM = {"erro": 0, "aviso": 1, "info": 2, "ok": 3}


class CartaoItem(QFrame):
    def __init__(self, tela, item):
        super().__init__()
        self.setObjectName("cartao")
        titulo, explica, botao = textos.humano(item)
        simbolo, cor = SIMBOLO.get(item["nivel"], ("·", tema.MUDO))

        s = QLabel(simbolo)
        s.setFixedWidth(22)
        s.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {cor};")
        t = QLabel(titulo)
        t.setWordWrap(True)
        t.setStyleSheet("font-weight: 600;")
        col = QVBoxLayout()
        col.setSpacing(3)
        col.addWidget(t)
        if explica:
            e = QLabel(explica)
            e.setWordWrap(True)
            e.setStyleSheet(f"color: {tema.MUDO};")
            col.addWidget(e)
        if botao and item.get("admin"):
            a = QLabel("Pede a senha de administrador.")
            a.setStyleSheet(f"color: {tema.MUDO}; font-size: 12px;")
            col.addWidget(a)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(12)
        lay.addWidget(s, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(col, 1)
        self.btn = None
        if botao:
            self.btn = QPushButton(botao)
            self.btn.clicked.connect(lambda: tela.consertar(item))
            lay.addWidget(self.btn, 0, Qt.AlignmentFlag.AlignVCenter)


class TelaDiagnostico(QWidget):
    def __init__(self, cliente):
        super().__init__()
        self.cliente = cliente
        self.itens = None
        self.ocupado = False
        self._rodando = False
        self._ja_rodou = False
        self._mostrar_ok = False
        self.cartoes = []

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(24, 12, 12, 12)
        raiz.setSpacing(14)
        raiz.addWidget(tema.titulo("Diagnóstico"))

        topo = QHBoxLayout()
        self.resumo = QLabel("Conferindo…")
        self.resumo.setStyleSheet("font-size: 16px; font-weight: 600;")
        self.btn_tudo = QPushButton("Consertar tudo")
        self.btn_tudo.setObjectName("primario")
        self.btn_tudo.clicked.connect(self.consertar_tudo)
        self.btn_tudo.hide()
        self.btn_de_novo = QPushButton("Conferir de novo")
        self.btn_de_novo.clicked.connect(self.conferir)
        topo.addWidget(self.resumo, 1)
        topo.addWidget(self.btn_de_novo)
        topo.addWidget(self.btn_tudo)
        raiz.addLayout(topo)

        self.aviso = QFrame()
        self.aviso.setObjectName("aviso")
        av = QVBoxLayout(self.aviso)
        av.setContentsMargins(16, 12, 16, 12)
        self.aviso_titulo = QLabel()
        self.aviso_titulo.setStyleSheet(f"color: {tema.VERMELHO}; font-weight: 600;")
        self.aviso_texto = QLabel()
        self.aviso_texto.setWordWrap(True)
        self.aviso_texto.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        av.addWidget(self.aviso_titulo)
        av.addWidget(self.aviso_texto)
        self.aviso.hide()
        raiz.addWidget(self.aviso)

        self.corpo = QWidget()
        self.col = QVBoxLayout(self.corpo)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(10)
        self.col.addStretch(1)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(self.corpo)
        raiz.addWidget(rolagem, 1)

        self.btn_ok = QPushButton()
        self.btn_ok.setObjectName("link")
        self.btn_ok.clicked.connect(self._alternar_ok)
        self.btn_ok.hide()
        raiz.addWidget(self.btn_ok, 0, Qt.AlignmentFlag.AlignLeft)

        self.detalhes = PainelDetalhes(cliente)
        raiz.addWidget(self.detalhes)

        cliente.ocupado_mudou.connect(self._ocupado_mudou)
        cliente.terminou.connect(self._terminou)

    # ---------- conferir ----------
    def ao_mostrar(self):
        """Chamado quando a pessoa abre esta aba."""
        if not self._ja_rodou:
            self.conferir()

    def conferir(self, manter_aviso=False):
        if self._rodando:
            return
        if not manter_aviso:
            self.aviso.hide()
        self._rodando = True
        self._ja_rodou = True
        self.btn_de_novo.setEnabled(False)
        self.resumo.setText("Conferindo… (leva alguns segundos)")
        self.cliente.consultar(["doctor", "--json"], "conferir o sistema", self._chegou)

    def _chegou(self, dados, erro):
        self._rodando = False
        self.btn_de_novo.setEnabled(not self.ocupado)
        if dados is None:
            self.itens = None
            self.resumo.setText("Não consegui fazer o diagnóstico")
            self._erro("O diagnóstico não respondeu", erro)
            self._redesenhar()
            return
        self.itens = dados.get("verificacoes", [])
        erros, avisos = dados.get("erros", 0), dados.get("avisos", 0)
        if not self.aviso.isHidden() and not erros and not avisos:
            self.resumo.setText("Conserto incompleto")
        else:
            self.resumo.setText(textos.resumo_diag(erros, avisos))
        self._redesenhar()

    # ---------- consertar ----------
    def consertar(self, item):
        titulo, explica, _ = textos.humano(item)
        if item.get("admin"):
            if not dialogos.confirmar(self, "Consertar", f"{titulo}\n\n{textos.ADMIN_PEDE}", sim="Consertar"):
                return
        self._executar(item["conserto"], f"consertar “{titulo}”")

    def _fixaveis(self):
        return [i for i in (self.itens or []) if i.get("conserto") and i["nivel"] in ("aviso", "erro")]

    def consertar_tudo(self):
        fix = self._fixaveis()
        if not fix:
            return
        lista = "\n".join(f"• {textos.humano(i)[0]}" for i in fix)
        texto = f"Vou consertar:\n\n{lista}"
        if any(i.get("admin") for i in fix):
            texto += f"\n\n{textos.ADMIN_PEDE}"
        if dialogos.confirmar(self, "Consertar tudo", texto, sim="Consertar tudo"):
            self._executar(["consertar"], "consertar tudo")

    def _executar(self, args, rotulo):
        self.aviso.hide()
        self.detalhes.mostrar(True)
        self.cliente.executar(args, rotulo)

    def _terminou(self, r):
        if not r.args or r.args[0] != "consertar":
            return
        if not r.ok:
            titulo, fazer = textos.explicar_erro(r.rotulo or "consertar isso", r.erro or r.saida)
            falhas = [ln for ln in r.erro.splitlines() if ln.startswith("✘")]
            disse = textos.limpar("\n".join(falhas) or r.erro).splitlines()
            self._erro(titulo, (f"“{disse[-1]}”\n\n" if disse else "") + fazer)
        self.conferir(manter_aviso=not r.ok)

    # ---------- desenho ----------
    def _ocupado_mudou(self, ocupado):
        self.ocupado = ocupado
        self._atualizar_botoes()

    def _atualizar_botoes(self):
        self.btn_de_novo.setEnabled(not self.ocupado and not self._rodando)
        self.btn_tudo.setEnabled(not self.ocupado)
        for c in self.cartoes:
            if c.btn:
                c.btn.setEnabled(not self.ocupado)

    def _erro(self, titulo, texto):
        self.aviso_titulo.setText(titulo)
        self.aviso_texto.setText(textos.limpar(texto) or "O lab não respondeu.")
        self.aviso.show()

    def _alternar_ok(self):
        self._mostrar_ok = not self._mostrar_ok
        self._redesenhar()

    def _redesenhar(self):
        for c in self.cartoes:
            self.col.removeWidget(c)
            c.deleteLater()
        self.cartoes = []
        itens = sorted(self.itens or [], key=lambda i: ORDEM.get(i["nivel"], 9))
        certos = [i for i in itens if i["nivel"] == "ok"]
        mostrar = [i for i in itens if i["nivel"] != "ok"] + (certos if self._mostrar_ok else [])
        for n, item in enumerate(mostrar):
            c = CartaoItem(self, item)
            self.cartoes.append(c)
            self.col.insertWidget(n, c)

        self.btn_tudo.setVisible(bool(self._fixaveis()))
        if certos:
            self.btn_ok.setText(("Esconder" if self._mostrar_ok else "Mostrar") + f" o que está certo ({len(certos)})")
            self.btn_ok.show()
        else:
            self.btn_ok.hide()
        self._atualizar_botoes()
