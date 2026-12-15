"""Tela Início: ligar/desligar tudo, lista de serviços, endereço para o celular."""
from PySide6.QtCore import Qt, QUrl, Signal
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
        self.setObjectName("servico")
        self.cliente, self.tela, self.sid = cliente, tela, sid
        self._url = ""
        self._nome = sid

        self.luz = QLabel("●")
        self.luz.setFixedWidth(16)
        self.luz.setStyleSheet("font-size: 14px;")

        self.nome = QLabel()
        self.nome.setTextFormat(Qt.TextFormat.PlainText)
        self.nome.setFont(tema.fonte_mono(15, True))
        self.desc = QLabel()
        self.desc.setWordWrap(True)
        self.desc.setTextFormat(Qt.TextFormat.PlainText)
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
        self.btn_mais.setAccessibleName("Mais ações")
        self.btn_abrir = QPushButton("Abrir")
        self.btn_abrir.clicked.connect(self._abrir)
        self.btn_ligar = QPushButton("Ligar")
        self.btn_ligar.clicked.connect(self._alternar)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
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
        self.luz.setStyleSheet(f"font-size: 14px; color: {tema.COR_ESTADO[self._chave]};")
        self.estado.setText(texto)
        ligado = self._chave == "ligado"
        self.btn_ligar.setText("Desligar" if ligado else "Ligar")
        self.btn_ligar.setEnabled(not ocupado)
        for botao in (self.btn_ligar, self.btn_abrir, self.btn_conf, self.btn_mais):
            acao = "Mais ações" if botao is self.btn_mais else botao.text()
            botao.setAccessibleName(f"{acao} — {self._nome}")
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
        tem_cofre = self.sid in {"tubee", "pirata", "legal"}
        if tem_cofre:
            outras = [a for a in outras if a["id"] != "pin"]
        chave = (tuple((a["id"], a["titulo"]) for a in outras), self._chave, ocupado)
        if chave == self._menu_chave:
            return              # não recria o menu enquanto ele pode estar aberto
        self._menu_chave = chave
        menu = QMenu(self)
        if tem_cofre:
            menu.addAction("Senha do cofre…", lambda: self.tela.abrir_cofres.emit())
        for a in outras:
            acao = menu.addAction(a["titulo"])
            if a.get("descricao"):
                acao.setToolTip(a["descricao"])
            acao.setEnabled(not ocupado)
            acao.triggered.connect(lambda _=False, a=a: self.tela.executar_acao(self.sid, self._nome, a))
        if outras or tem_cofre:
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
    atualizar_pedido = Signal()
    abrir_cofres = Signal()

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
        raiz.setContentsMargins(24, 12, 12, 12)
        raiz.setSpacing(16)

        controle = QFrame()
        controle.setObjectName("painelCentral")
        painel = QVBoxLayout(controle)
        painel.setContentsMargins(16, 12, 16, 12)
        painel.setSpacing(8)
        topo = QHBoxLayout()
        titulo = QLabel("Serviços da rede")
        titulo.setObjectName("tituloPainel")
        topo.addWidget(titulo, 1)
        self.btn_atualizar = QPushButton("Atualizar estado")
        self.btn_atualizar.clicked.connect(lambda: self.atualizar_pedido.emit())
        topo.addWidget(self.btn_atualizar)
        painel.addLayout(topo)
        acoes = QHBoxLayout()
        self.btn_tudo = QPushButton("Ligar tudo")
        self.btn_tudo.setObjectName("primario")
        self.btn_tudo.clicked.connect(self.ligar_tudo)
        self.btn_desligar = QPushButton("Desligar tudo")
        self.btn_desligar.clicked.connect(self.desligar_tudo)
        self.resumo = QLabel("Lendo o estado…")
        self.resumo.setStyleSheet(f"color: {tema.MUDO};")
        self.resumo.setWordWrap(True)
        self.gateway = QLabel()
        self.gateway.setObjectName("etiquetaEstado")
        self.gateway.hide()
        acoes.addWidget(self.btn_tudo)
        acoes.addWidget(self.btn_desligar)
        acoes.addStretch(1)
        acoes.addWidget(self.gateway)
        painel.addLayout(acoes)
        self.medidor = QHBoxLayout()
        self.medidor.setSpacing(4)
        linha = QHBoxLayout()
        linha.setSpacing(16)
        linha.addWidget(self.resumo)
        linha.addLayout(self.medidor, 1)
        painel.addLayout(linha)
        raiz.addWidget(controle)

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
        self.lista.setSpacing(0)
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
        self.celular_txt.setWordWrap(True)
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
        self._redesenhar()

    # ---------- ações ----------
    def pedir(self, args, rotulo, texto_ocupado):
        self.aviso.hide()
        self._aviso_e_de_status = False
        self.texto_ocupado = texto_ocupado
        self.cliente.executar(args, rotulo)

    def ligar_tudo(self):
        self.pedir(["up"], "ligar tudo", "Ligando tudo…")

    def desligar_tudo(self):
        if self.cliente.ocupado:
            return
        if dialogos.confirmar(self, "Desligar a rede", "Isso vai interromper o acesso aos serviços e as reproduções em andamento.",
                              sim="Desligar tudo", nao="Cancelar"):
            self.pedir(["down"], "desligar tudo", "Desligando tudo…")

    # ---------- ações de um serviço ----------
    def executar_acao(self, sid, nome, acao):
        """Roda uma ação do serviço (lab acao ID NOME) numa janela que mostra as perguntas."""
        args = ["setup", sid] if acao.get("_antigo") else ["acao", sid, acao["id"]]
        if acao["id"] == "pin-remover" and not dialogos.confirmar(
            self, "Remover a senha", f"Remover a senha do cofre do {nome}? As sessões abertas serão encerradas.",
            sim="Remover senha", nao="Cancelar",
        ):
            return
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
        while self.medidor.count():
            self.medidor.takeAt(0).widget().deleteLater()
        for i, s in enumerate(servicos):
            segmento = QFrame()
            segmento.setFixedHeight(6)
            self.medidor.addWidget(segmento, 1)
            c = CartaoServico(self.cliente, self, s["id"])
            self.cartoes[s["id"]] = c
            self.lista.insertWidget(i + 1, c)     # 0 é a mensagem "vazio"
        self._ordem = [s["id"] for s in servicos]

    def _redesenhar(self):
        sv = self._servicos()
        gw = self._gateway_ligado()
        for i, s in enumerate(sv):
            c = self.cartoes.get(s["id"])
            if c:
                c.atualizar(s, gw, self.ocupado)
                segmento = self.medidor.itemAt(i).widget()
                segmento.setToolTip(f"{c.nome.text()} — {c.estado.text()}")
                ativo = c._chave == "ligado"
                if segmento.property("ativo") != ativo:
                    segmento.setProperty("ativo", ativo)
                    cor = "palette(highlight)" if ativo else "#66676a"
                    segmento.setStyleSheet(f"background:{cor}; border-radius:3px;")

        self.vazio.setVisible(self.dados is not None and not sv)
        self.vazio.setText(textos.SEM_SERVICOS)

        n = sum(1 for s in sv if s.get("estado") == "running")
        self.btn_tudo.setEnabled(bool(sv) and not self.ocupado and not self._tudo_ligado())
        self.btn_desligar.setEnabled((gw or n > 0) and not self.ocupado)
        self.gateway.setVisible(self.dados is not None)
        if self.dados is not None:
            self.gateway.setText("Página inicial disponível" if gw else "Página inicial parada")
            self.gateway.setStyleSheet(f"color: {tema.VERDE if gw else tema.AMARELO};")
            self.resumo.setText(
                (self.texto_ocupado or "Operação em andamento…") if self.ocupado else f"{n} de {len(sv)} serviços ligados"
            )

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
