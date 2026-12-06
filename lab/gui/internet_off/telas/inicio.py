"""Tela Início: ligar/desligar tudo, lista de serviços, endereço para o celular."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from .. import dialogos, tema, textos
from ..console import JanelaConfigurar


class CartaoServico(QFrame):
    def __init__(self, cliente, tela, sid):
        super().__init__()
        self.setObjectName("cartao")
        self.cliente, self.tela, self.sid = cliente, tela, sid
        self._url = ""
        self._nome = sid

        self.luz = QLabel("●")
        self.luz.setFixedWidth(22)
        self.luz.setStyleSheet("font-size: 20px;")

        self.nome = QLabel()
        self.nome.setFont(tema.fonte_mono(15, True))
        self.desc = QLabel()
        self.desc.setStyleSheet(f"color: {tema.MUDO};")
        self.estado = QLabel()
        self.estado.setStyleSheet(f"color: {tema.MUDO}; font-size: 12px;")

        texto = QVBoxLayout()
        texto.setSpacing(2)
        texto.addWidget(self.nome)
        texto.addWidget(self.desc)
        texto.addWidget(self.estado)

        self._conf = None            # a ação "configurar" do serviço, se existir
        self.acoes = []
        self._menu_chave = None
        self.btn_conf = QPushButton("Configurar")
        self.btn_conf.clicked.connect(lambda: self.tela.executar_acao(self.sid, self._nome, self._conf))
        self.btn_conf.hide()
        self.btn_mais = QPushButton("⋯")
        self.btn_mais.setObjectName("mais")
        self.btn_mais.setToolTip("Mais ações deste serviço")
        self.btn_abrir = QPushButton("Abrir")
        self.btn_abrir.clicked.connect(self._abrir)
        self.btn_ligar = QPushButton("Ligar")
        self.btn_ligar.clicked.connect(self._alternar)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(12)
        lay.addWidget(self.luz, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(texto, 1)
        lay.addWidget(self.btn_conf, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self.btn_mais, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self.btn_abrir, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self.btn_ligar, 0, Qt.AlignmentFlag.AlignVCenter)
        self._chave = "nunca"

    def atualizar(self, servico, gateway_ligado, ocupado):
        self._nome = servico["nome"]
        self._url = servico.get("url", "")
        self.nome.setText(servico["nome"])
        self.desc.setText(servico.get("descricao", ""))
        self._chave, texto = textos.estado_servico(servico.get("estado"))
        self.luz.setStyleSheet(f"font-size: 20px; color: {tema.COR_ESTADO[self._chave]};")
        self.estado.setText(texto)
        ligado = self._chave == "ligado"
        self.btn_ligar.setText("Desligar" if ligado else "Ligar")
        self.btn_ligar.setEnabled(not ocupado)
        acoes = servico.get("acoes")
        if acoes is None:       # lab antigo: só sabia do setup
            acoes = ([{"id": "configurar", "titulo": "Configurar", "interativo": True, "_antigo": True}]
                     if servico.get("configuravel") else [])
        self.acoes = acoes
        self._conf = next((a for a in acoes if a["id"] == "configurar"), None)
        self.btn_conf.setVisible(self._conf is not None)
        self.btn_conf.setEnabled(not ocupado)
        self._montar_menu(ocupado)
        pode_abrir = ligado and gateway_ligado and not ocupado
        self.btn_abrir.setEnabled(pode_abrir)
        if ligado and not gateway_ligado:
            self.btn_abrir.setToolTip("Os endereços só funcionam com a página inicial no ar. Clique em Ligar tudo.")
        else:
            self.btn_abrir.setToolTip("")

    def _montar_menu(self, ocupado):
        """O menu "⋯": ações do serviço + comandos que valem para qualquer serviço."""
        outras = [a for a in self.acoes if a["id"] not in ("configurar", "atualizar")]   # esses dois têm lugar próprio
        chave = (tuple((a["id"], a["titulo"]) for a in outras), self._chave, ocupado)
        if chave == self._menu_chave:
            return              # não recria o menu enquanto ele pode estar aberto
        self._menu_chave = chave
        menu = QMenu(self)
        for a in outras:
            acao = menu.addAction(a["titulo"])
            if a.get("descricao"):
                acao.setToolTip(a["descricao"])
            acao.setEnabled(not ocupado)
            acao.triggered.connect(lambda _=False, a=a: self.tela.executar_acao(self.sid, self._nome, a))
        if outras:
            menu.addSeparator()
        r = menu.addAction("Reiniciar")
        r.setEnabled(self._chave == "ligado" and not ocupado)
        r.triggered.connect(lambda: self.tela.reiniciar(self.sid, self._nome))
        v = menu.addAction("Ver registros")
        v.setEnabled(self._chave != "nunca")
        v.triggered.connect(lambda: self.tela.ver_registros(self.sid, self._nome))
        u = menu.addAction("Atualizar (baixar a versão nova)")
        u.setEnabled(not ocupado)
        u.triggered.connect(lambda: self.tela.atualizar_servico(self.sid, self._nome))
        antigo = self.btn_mais.menu()
        self.btn_mais.setMenu(menu)
        if antigo is not None:
            antigo.deleteLater()

    def _abrir(self):
        if self._url:
            QDesktopServices.openUrl(QUrl(self._url))

    def _alternar(self):
        if self._chave == "ligado":
            self.tela.pedir(["down", self.sid], f"desligar o {self._nome}", f"Desligando o {self._nome}…")
        else:
            self.tela.pedir(["up", self.sid], f"ligar o {self._nome}", f"Ligando o {self._nome}…")


class TelaInicio(QWidget):
    def __init__(self, cliente):
        super().__init__()
        self.cliente = cliente
        self.dados = None
        self.ocupado = False
        self.texto_ocupado = ""
        self.cartoes = {}
        self._ordem = []
        self._aviso_e_de_status = False

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(28, 20, 28, 20)
        raiz.setSpacing(14)

        # --- topo: botão grande + resumo ---
        topo = QHBoxLayout()
        self.btn_tudo = QPushButton("Ligar tudo")
        self.btn_tudo.setObjectName("primario")
        self.btn_tudo.setMinimumWidth(180)
        self.btn_tudo.clicked.connect(self._tudo)
        self.resumo = QLabel("Lendo o estado…")
        self.resumo.setStyleSheet(f"color: {tema.MUDO};")
        topo.addWidget(self.btn_tudo)
        topo.addSpacing(14)
        topo.addWidget(self.resumo, 1)
        raiz.addLayout(topo)

        # --- aviso de erro (escondido) ---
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

        # --- lista de serviços ---
        self.lista_widget = QWidget()
        self.lista = QVBoxLayout(self.lista_widget)
        self.lista.setContentsMargins(0, 0, 0, 0)
        self.lista.setSpacing(10)
        self.lista.addStretch(1)
        self.vazio = QLabel()
        self.vazio.setWordWrap(True)
        self.vazio.setStyleSheet(f"color: {tema.MUDO};")
        self.vazio.hide()
        self.lista.insertWidget(0, self.vazio)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(self.lista_widget)
        raiz.addWidget(rolagem, 1)

        # --- celular ---
        self.caixa_celular = QFrame()
        self.caixa_celular.setObjectName("caixa")
        cel = QHBoxLayout(self.caixa_celular)
        cel.setContentsMargins(16, 10, 16, 10)
        self.celular_txt = QLabel()
        self.btn_copiar = QPushButton("Copiar")
        self.btn_copiar.clicked.connect(self._copiar)
        cel.addWidget(self.celular_txt, 1)
        cel.addWidget(self.btn_copiar)
        raiz.addWidget(self.caixa_celular)

        # --- detalhes (texto que o lab mostra) ---
        self.btn_detalhes = QPushButton("Ver detalhes")
        self.btn_detalhes.setObjectName("link")
        self.btn_detalhes.clicked.connect(self._alternar_detalhes)
        raiz.addWidget(self.btn_detalhes, 0, Qt.AlignmentFlag.AlignLeft)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(tema.fonte_mono(12))
        self.log.setMaximumBlockCount(2000)
        self.log.setMinimumHeight(140)
        self.log.hide()
        raiz.addWidget(self.log)

        cliente.linha.connect(self.log.appendPlainText)
        cliente.ocupado_mudou.connect(self._ocupado_mudou)
        cliente.terminou.connect(self._terminou)

    # ---------- ações ----------
    def pedir(self, args, rotulo, texto_ocupado):
        self.aviso.hide()
        self._aviso_e_de_status = False
        self.texto_ocupado = texto_ocupado
        self.cliente.executar(args, rotulo)

    def ligar_tudo(self):
        self.pedir(["up"], "ligar tudo", "Ligando tudo…")

    def desligar_tudo(self):
        self.pedir(["down"], "desligar tudo", "Desligando tudo…")

    # ---------- ações de um serviço ----------
    def executar_acao(self, sid, nome, acao):
        """Roda uma ação do serviço (lab acao ID NOME) numa janela que mostra as perguntas."""
        args = ["setup", sid] if acao.get("_antigo") else ["acao", sid, acao["id"]]
        intro = None
        if acao["id"] != "configurar":
            intro = (f"Rodando “{acao['titulo']}” do {nome}. Se ele fizer uma pergunta, escreva a resposta "
                     "embaixo e aperte Enter. Para aceitar a sugestão entre colchetes, aperte Enter sem escrever nada.")
        JanelaConfigurar(self.cliente, sid, nome, self, args=args, intro=intro,
                         titulo=f"{acao['titulo']} · {nome}", entrada=acao.get("interativo", True)).exec()

    def reiniciar(self, sid, nome):
        self.pedir(["restart", sid], f"reiniciar o {nome}", f"Reiniciando o {nome}…")

    def ver_registros(self, sid, nome):
        JanelaConfigurar(
            self.cliente, sid, nome, self, args=["logs", sid, "--linhas", "300", "--sem-seguir"],
            titulo=f"Registros · {nome}", entrada=False,
            intro=f"As últimas linhas que o {nome} escreveu. Use “Rodar de novo” para ler outra vez.").exec()

    def atualizar_servico(self, sid, nome):
        if not dialogos.confirmar(self, "Atualizar", textos.atualizar_explicacao(nome),
                                  sim="Atualizar", nao="Agora não"):
            return
        JanelaConfigurar(
            self.cliente, sid, nome, self, args=["update", sid], titulo=f"Atualizar · {nome}", entrada=False,
            intro=f"Baixando a versão mais nova do {nome}. Se ele estiver ligado, será reiniciado no fim.").exec()

    def tudo_ligado(self) -> bool:
        return self._tudo_ligado()

    def _tudo(self):
        if self._tudo_ligado():
            self.desligar_tudo()
        else:
            self.ligar_tudo()

    def _copiar(self):
        url = (self.dados or {}).get("vpn_url", "")
        if url:
            QGuiApplication.clipboard().setText(url)
            self.btn_copiar.setText("Copiado ✔")

    def _alternar_detalhes(self):
        visivel = not self.log.isVisible()
        self.log.setVisible(visivel)
        self.btn_detalhes.setText("Esconder detalhes" if visivel else "Ver detalhes")

    # ---------- reações ----------
    def _ocupado_mudou(self, ocupado):
        self.ocupado = ocupado
        if not ocupado:
            self.texto_ocupado = ""
        self._redesenhar()

    def _terminou(self, r):
        if r.ok or not r.args or r.args[0] not in ("up", "down", "restart"):
            return      # erros de VPN etc. aparecem na tela de quem pediu
        titulo, fazer = textos.explicar_erro(r.rotulo or "fazer isso", r.erro or r.saida)
        lab_disse = textos.limpar(r.erro).splitlines()
        disse = lab_disse[-1] if lab_disse else ""
        self.aviso_titulo.setText(titulo)
        self.aviso_texto.setText((f"“{disse}”\n\n" if disse else "") + fazer)
        self.aviso.show()
        self.log.show()
        self.btn_detalhes.setText("Esconder detalhes")

    # ---------- estado ----------
    def _servicos(self):
        return (self.dados or {}).get("servicos", [])

    def _gateway_ligado(self):
        return (self.dados or {}).get("gateway") == "running"

    def _tudo_ligado(self):
        sv = self._servicos()
        return bool(sv) and self._gateway_ligado() and all(s.get("estado") == "running" for s in sv)

    def mostrar_status(self, dados):
        self.dados = dados
        if self._aviso_e_de_status:
            self.aviso.hide()
            self._aviso_e_de_status = False
        self.btn_copiar.setText("Copiar")
        sv = self._servicos()
        ids = [s["id"] for s in sv]
        if ids != self._ordem:
            self._reconstruir(sv)
        self._redesenhar()

    def _reconstruir(self, servicos):
        for c in self.cartoes.values():
            self.lista.removeWidget(c)
            c.deleteLater()
        self.cartoes = {}
        for i, s in enumerate(servicos):
            c = CartaoServico(self.cliente, self, s["id"])
            self.cartoes[s["id"]] = c
            self.lista.insertWidget(i + 1, c)     # 0 é a mensagem "vazio"
        self._ordem = [s["id"] for s in servicos]

    def _redesenhar(self):
        sv = self._servicos()
        gw = self._gateway_ligado()
        for s in sv:
            c = self.cartoes.get(s["id"])
            if c:
                c.atualizar(s, gw, self.ocupado)

        self.vazio.setVisible(self.dados is not None and not sv)
        self.vazio.setText(textos.SEM_SERVICOS)

        if self.dados is None:
            self.btn_tudo.setEnabled(False)
        elif self.ocupado:
            self.btn_tudo.setEnabled(False)
            self.btn_tudo.setText(self.texto_ocupado or "Um momento…")
            self.resumo.setText("Pode demorar. Veja 'Ver detalhes' para acompanhar.")
        else:
            ligado = self._tudo_ligado()
            self.btn_tudo.setText("Desligar tudo" if ligado else "Ligar tudo")
            self.btn_tudo.setEnabled(bool(sv))
            n = sum(1 for s in sv if s.get("estado") == "running")
            self.resumo.setText(textos.resumo(n, len(sv)))

        vpn_url = (self.dados or {}).get("vpn_url", "")
        if self.dados is None:
            self.caixa_celular.hide()
        else:
            self.caixa_celular.show()
            if vpn_url:
                self.celular_txt.setText(f"No celular (com a VPN ligada): <b>{vpn_url}</b>")
                self.btn_copiar.show()
            else:
                self.celular_txt.setText(
                    f"<span style='color:{tema.MUDO}'>Acesso pelo celular: ainda não configurado.</span>")
                self.btn_copiar.hide()

    def mostrar_falha_status(self, texto):
        """O lab não conseguiu dizer o estado (ex.: Podman ausente)."""
        self.dados = None
        self._redesenhar()
        self.resumo.setText("Não consegui ler o estado.")
        self.aviso_titulo.setText("Não consegui ler o estado dos serviços")
        self.aviso_texto.setText(textos.limpar(texto) or "O lab não respondeu.")
        self.aviso.show()
        self._aviso_e_de_status = True
