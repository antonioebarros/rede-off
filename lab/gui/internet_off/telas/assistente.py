"""Tela Assistente: a instalação passo a passo (primeira vez ou depois de formatar)."""
import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton,
    QRadioButton, QStackedWidget, QVBoxLayout, QWidget,
)

from .. import dialogos, tema, textos
from ..widgets import PainelDetalhes


def _rotulo(texto, mudo=False, negrito=False, grande=False):
    r = QLabel(texto)
    r.setWordWrap(True)
    estilo = []
    if mudo:
        estilo.append(f"color: {tema.MUDO};")
    if negrito:
        estilo.append("font-weight: 600;")
    if grande:
        estilo.append("font-size: 18px;")
    if estilo:
        r.setStyleSheet(" ".join(estilo))
    return r


class TelaAssistente(QWidget):
    abrir_aba = Signal(int)

    def __init__(self, cliente):
        super().__init__()
        self.cliente = cliente
        self.plano = None
        self._estado = None          # None | carregando | pergunta | rodando | fim
        self._passo = None           # o passo mostrado agora
        self._etapa_rodando = ""
        self._acao = None            # função chamada pelo botão principal

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(24, 12, 12, 12)
        raiz.setSpacing(12)
        raiz.addWidget(tema.titulo("Assistente"))
        raiz.addWidget(_rotulo(textos.ASSIST_INTRO, mudo=True))

        # lista dos passos
        self.caixa_lista = QFrame()
        self.caixa_lista.setObjectName("caixa")
        self.lista = QVBoxLayout(self.caixa_lista)
        self.lista.setContentsMargins(16, 10, 16, 10)
        self.lista.setSpacing(2)
        self.itens = []
        raiz.addWidget(self.caixa_lista)

        # painel principal
        self.pilha = QStackedWidget()
        self.pilha.addWidget(self._pagina_carregando())
        self.pilha.addWidget(self._pagina_passo())
        self.pilha.addWidget(self._pagina_rodando())
        self.pilha.addWidget(self._pagina_fim())
        raiz.addWidget(self.pilha, 1)

        self.detalhes = PainelDetalhes(cliente)
        raiz.addWidget(self.detalhes)

        cliente.terminou.connect(self._terminou)

    # ---------- páginas ----------
    def _pagina_carregando(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.addWidget(_rotulo("Conferindo o que já está pronto…", mudo=True))
        l.addStretch(1)
        self.p_carregando = w
        return w

    def _pagina_passo(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(0, 6, 0, 0)
        l.setSpacing(10)
        self.passo_titulo = _rotulo("", negrito=True, grande=True)
        self.passo_texto = _rotulo("")
        self.campos = QWidget()
        self.campos_lay = QVBoxLayout(self.campos)
        self.campos_lay.setContentsMargins(0, 0, 0, 0)
        self.campos_lay.setSpacing(8)
        self.aviso = QFrame()
        self.aviso.setObjectName("aviso")
        av = QVBoxLayout(self.aviso)
        av.setContentsMargins(16, 12, 16, 12)
        self.aviso_titulo = QLabel()
        self.aviso_titulo.setStyleSheet(f"color: {tema.VERMELHO}; font-weight: 600;")
        self.aviso_texto = _rotulo("")
        self.aviso_texto.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        av.addWidget(self.aviso_titulo)
        av.addWidget(self.aviso_texto)
        self.aviso.hide()
        self.btn = QPushButton()
        self.btn.setObjectName("primario")
        self.btn.clicked.connect(lambda: self._acao() if self._acao else None)
        l.addWidget(self.passo_titulo)
        l.addWidget(self.passo_texto)
        l.addWidget(self.campos)
        l.addWidget(self.aviso)
        l.addWidget(self.btn, 0, Qt.AlignmentFlag.AlignLeft)
        l.addStretch(1)
        self.p_passo = w
        return w

    def _pagina_rodando(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setSpacing(12)
        self.rodando_texto = _rotulo("", grande=True)
        barra = QProgressBar()
        barra.setRange(0, 0)        # animação "ocupado"
        barra.setTextVisible(False)
        l.addWidget(self.rodando_texto)
        l.addWidget(barra)
        l.addStretch(1)
        self.p_rodando = w
        return w

    def _pagina_fim(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setSpacing(10)
        self.fim_titulo = _rotulo("", negrito=True, grande=True)
        self.fim_texto = _rotulo("")
        botoes = QHBoxLayout()
        self.btn_diag = QPushButton("Abrir o Diagnóstico")
        self.btn_diag.clicked.connect(lambda: self.abrir_aba.emit(2))
        self.btn_inicio = QPushButton("Ir para o Início")
        self.btn_inicio.setObjectName("primario")
        self.btn_inicio.clicked.connect(lambda: self.abrir_aba.emit(0))
        self.btn_rever = QPushButton("Conferir de novo")
        self.btn_rever.clicked.connect(self.carregar)
        botoes.addWidget(self.btn_inicio)
        botoes.addWidget(self.btn_diag)
        botoes.addWidget(self.btn_rever)
        botoes.addStretch(1)
        l.addWidget(self.fim_titulo)
        l.addWidget(self.fim_texto)
        l.addLayout(botoes)
        l.addStretch(1)
        self.p_fim = w
        return w

    # ---------- fluxo ----------
    def ao_mostrar(self):
        if self._estado in (None, "fim"):
            self.carregar()

    def carregar(self):
        self._estado = "carregando"
        self.pilha.setCurrentWidget(self.p_carregando)
        self.cliente.consultar(["instalar", "--plano", "--json"], "conferir a instalação", self._plano_chegou)

    def _plano_chegou(self, dados, erro):
        if dados is None:
            self._estado = "pergunta"
            self._acao = self.carregar
            self._montar_passo("Não consegui conferir a instalação", textos.limpar(erro) or "O lab não respondeu.",
                               "Tentar de novo")
            return
        self.plano = dados
        self._desenhar_lista()
        self._proximo()

    def _desenhar_lista(self):
        for w in self.itens:
            self.lista.removeWidget(w)
            w.deleteLater()
        self.itens = []
        atual = next((p for p in self.plano["passos"] if p["estado"] != "ok"), None)
        for p in self.plano["passos"]:
            if p["estado"] == "ok":
                simbolo, cor = "✔", tema.ACENTO
            elif atual is not None and p["id"] == atual["id"]:
                simbolo, cor = ("✘", tema.VERMELHO) if p["estado"] == "bloqueado" else ("▶", tema.ACENTO)
            else:
                simbolo, cor = "○", tema.MUDO
            r = QLabel(f"<span style='color:{cor}'>{simbolo}</span>&nbsp; {p['titulo']}")
            self.lista.addWidget(r)
            self.itens.append(r)

    def _proximo(self):
        pend = next((p for p in self.plano["passos"] if p["estado"] != "ok"), None)
        if pend is None:
            self._fim()
        else:
            self._mostrar_passo(pend)

    # ---------- um passo ----------
    def _limpar_campos(self):
        while self.campos_lay.count():
            it = self.campos_lay.takeAt(0)
            if it.widget():
                it.widget().deleteLater()

    def _montar_passo(self, titulo, texto, botao, habilitar=True):
        self.aviso.hide()
        self.passo_titulo.setText(titulo)
        self.passo_texto.setText(texto)
        self.btn.setText(botao)
        self.btn.setEnabled(habilitar)
        self.pilha.setCurrentWidget(self.p_passo)

    def _mostrar_passo(self, p):
        self._estado = "pergunta"
        self._passo = p
        self._limpar_campos()
        pid = p["id"]
        if pid == "ferramentas":
            if p["estado"] == "falta":
                texto = p["detalhe"] + (f"\n\n{textos.ADMIN_PEDE}" if p.get("admin") else "")
                self._montar_passo("Ferramentas", texto, "Instalar o que falta")
                self._acao = lambda: self._rodar(
                    ["instalar", "--etapa", "ferramentas"], "instalar as ferramentas",
                    "Instalando… isso pode levar alguns minutos (precisa de internet"
                    + (" e da sua senha de administrador)." if p.get("admin") else ")."))
            else:
                self._montar_passo("Ferramentas", p["detalhe"], "Conferir de novo")
                self._acao = self.carregar
        elif pid == "chaves":
            self._passo_chaves()
        elif pid == "aparelhos":
            self._passo_aparelho()
        elif pid == "ativar":
            self._montar_passo("Ativar no computador", textos.ATIVAR_EXPLICACAO, "Ativar (vai pedir a senha)")
            self._acao = lambda: self._rodar(
                ["instalar", "--etapa", "ativar"], "ativar a VPN neste computador",
                "Ativando a VPN… o sistema vai pedir a sua senha de administrador.")
        elif pid == "ligar":
            self._montar_passo("Ligar os serviços", textos.ASSIST_LIGAR, "Ligar tudo")
            self._acao = lambda: self._rodar(
                ["instalar", "--etapa", "ligar"], "ligar tudo", "Ligando tudo… pode levar alguns minutos na primeira vez.")
        elif pid == "backup":
            self._montar_passo("Guardar um backup", textos.BACKUP_EXPLICA, "Guardar backup")
            self._acao = lambda: self._rodar(["instalar", "--etapa", "backup"], "fazer o backup", "Guardando o backup…")
        else:
            self._montar_passo(p["titulo"], p["detalhe"], "Conferir de novo")
            self._acao = self.carregar

    def _passo_chaves(self):
        b = self.plano.get("backup")
        texto = textos.ASSIST_CHAVES_BACKUP if b else textos.ASSIST_CHAVES_SEM_BACKUP
        self._montar_passo("Chaves da VPN", texto, "Continuar")

        self._radio_restaurar = self._radio_nova = None
        if b:
            detalhe = "criptografado" if b.get("criptografado") else textos.lista_nomes(b["aparelhos"])
            self._radio_restaurar = QRadioButton(
                f"Restaurar o backup de {textos.quando_humano(b['quando'])} ({detalhe})")
            self._radio_nova = QRadioButton("Criar uma VPN nova (os aparelhos precisarão ler um QR code novo)")
            self._radio_restaurar.setChecked(True)
            self.campos_lay.addWidget(self._radio_restaurar)
            self.campos_lay.addWidget(self._radio_nova)

        self._bloco_ip = QWidget()
        bl = QVBoxLayout(self._bloco_ip)
        bl.setContentsMargins(0, 6, 0, 0)
        bl.setSpacing(6)
        bl.addWidget(_rotulo(textos.ASSIST_IP_PERGUNTA, negrito=True))
        self._combo_ip = QComboBox()
        self._combo_ip.setEditable(True)
        for placa in self.plano.get("ips", []):
            self._combo_ip.addItem(f"{placa['ip']}   ({placa['interface']})")
        sugerido = self.plano.get("ip_sugerido")
        if not self.plano.get("ips"):
            self._combo_ip.setEditText("")
            self._combo_ip.lineEdit().setPlaceholderText("ex.: 10.0.0.101")
        elif sugerido:
            self._combo_ip.setCurrentIndex(0)
        bl.addWidget(self._combo_ip)
        bl.addWidget(_rotulo(textos.ASSIST_IP_AJUDA, mudo=True))
        self.campos_lay.addWidget(self._bloco_ip)

        def atualizar_visibilidade():
            self._bloco_ip.setVisible(not (self._radio_restaurar and self._radio_restaurar.isChecked()))
        if self._radio_restaurar:
            self._radio_restaurar.toggled.connect(atualizar_visibilidade)
        atualizar_visibilidade()
        self._acao = self._confirmar_chaves

    def _confirmar_chaves(self):
        if self._radio_restaurar is not None and self._radio_restaurar.isChecked():
            self._rodar(["instalar", "--etapa", "chaves", "--restaurar"], "restaurar as chaves",
                        "Restaurando as chaves do backup…")
            return
        ip = textos.ip_valido(self._combo_ip.currentText())
        if not ip:
            self._mostrar_erro("Esse endereço não parece certo",
                               "Escreva o endereço do computador na sua rede, como 10.0.0.101 (quatro números separados por ponto).")
            return
        self._rodar(["instalar", "--etapa", "chaves", "--ip", ip], "criar a VPN", "Criando a VPN…")

    def _passo_aparelho(self):
        self._montar_passo("Primeiro aparelho", textos.ASSIST_APARELHO, "Criar e mostrar o QR code")
        self.campos_lay.addWidget(_rotulo("Nome do aparelho:", negrito=True))
        self._campo_nome = QLineEdit(self.plano.get("nome_sugerido", "celular"))
        self._campo_nome.returnPressed.connect(self._confirmar_aparelho)
        self.campos_lay.addWidget(self._campo_nome)
        self._acao = self._confirmar_aparelho

    def _confirmar_aparelho(self):
        nome = textos.normalizar_nome(self._campo_nome.text())
        msg = textos.validar_nome(nome, set())
        if msg:
            self._mostrar_erro("Esse nome não serve", msg)
            return
        self._rodar(["instalar", "--etapa", "aparelhos", "--aparelho", nome, "--json"],
                    f"criar o aparelho {nome}", "Criando o aparelho…", silencioso=True)

    # ---------- rodar uma etapa ----------
    def _mostrar_erro(self, titulo, texto):
        self.aviso_titulo.setText(titulo)
        self.aviso_texto.setText(textos.limpar(texto) or "O lab não respondeu.")
        self.aviso.show()

    def _rodar(self, args, rotulo, texto, silencioso=False):
        self._estado = "rodando"
        self._etapa_rodando = args[2] if len(args) > 2 else ""
        self.rodando_texto.setText(texto)
        self.pilha.setCurrentWidget(self.p_rodando)
        if not silencioso:
            self.detalhes.mostrar(True)
        self.cliente.executar(args, rotulo, silencioso=silencioso)

    def _terminou(self, r):
        if self._estado != "rodando" or r.args[:2] != ["instalar", "--etapa"]:
            return
        if r.ok:
            if self._etapa_rodando == "aparelhos":
                try:
                    d = json.loads(r.saida)
                    dialogos.mostrar_qr(self, d["nome"], d["conf"])
                except (ValueError, KeyError):
                    pass     # o aparelho existe; dá para ver o QR na aba Aparelhos
            self.carregar()
            return
        # falhou: volta para o mesmo passo, com a explicação
        titulo, fazer = textos.explicar_erro(r.rotulo or "fazer isso", r.erro or r.saida)
        disse = textos.limpar(r.erro).splitlines()
        passo = self._passo
        self._mostrar_passo(passo)
        self._mostrar_erro(titulo, (f"“{disse[-1]}”\n\n" if disse else "") + fazer)

    # ---------- fim ----------
    def _fim(self):
        self._estado = "fim"
        self._desenhar_lista()
        self.fim_titulo.setText("Conferindo se está tudo certo…")
        self.fim_texto.setText("")
        self.pilha.setCurrentWidget(self.p_fim)

        def chegou(dados, erro):
            if dados is None:
                self.fim_titulo.setText("Tudo instalado")
                self.fim_texto.setText("Não consegui rodar o diagnóstico agora. Abra a aba Diagnóstico para conferir.")
                return
            erros, avisos = dados.get("erros", 0), dados.get("avisos", 0)
            self.fim_titulo.setText(textos.resumo_diag(erros, avisos))
            self.fim_texto.setText(textos.ASSIST_FIM_OK if not erros and not avisos else textos.ASSIST_FIM_PROBLEMAS)
        self.cliente.consultar(["doctor", "--json"], "conferir o sistema", chegou)
